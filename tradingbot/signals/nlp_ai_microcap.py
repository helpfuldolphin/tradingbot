"""
Simple rule-augmented classifier for identifying AI workflow adoption evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np
import yaml
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

LEXICON_DIR = Path(__file__).resolve().parent.parent / "lexicon"


def _load_terms(filename: str) -> List[str]:
    path = LEXICON_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing lexicon file: {path}")
    with path.open("r", encoding="utf-8") as stream:
        data = yaml.safe_load(stream) or {}
    # Flatten potential nested structures; tolerate both list and dict formats.
    if isinstance(data, dict):
        values = []
        for value in data.values():
            if isinstance(value, (list, tuple, set)):
                values.extend(value)
            elif isinstance(value, str):
                values.append(value)
        return [term.lower().strip() for term in values if term]
    if isinstance(data, list):
        return [str(term).lower().strip() for term in data if term]
    raise ValueError(f"Unexpected lexicon format in {filename}: {type(data)}")


def finbert_fallback(text: str) -> float:
    """
    Placeholder for FinBERT sentiment scoring. Returns 0.0 until integrated.
    """
    return 0.0


@dataclass
class ClassifiedEvidence:
    text: str
    score: int
    probability: float
    highlights: List[str]
    matched_terms: Dict[str, List[str]]


class AIWorkflowEvidenceClassifier:
    """
    Rule-augmented TF-IDF + linear model classifier.
    """

    def __init__(
        self,
        ai_terms: Sequence[str] | None = None,
        throughput_terms: Sequence[str] | None = None,
    ) -> None:
        self.ai_terms = set(ai_terms or _load_terms("ai_terms.yaml"))
        self.throughput_terms = set(
            throughput_terms or _load_terms("throughput_terms.yaml")
        )
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            lowercase=True,
            stop_words="english",
            min_df=1,
        )
        self.model = LogisticRegression(
            max_iter=1000, solver="liblinear", random_state=13
        )
        self._fit_default_model()

    def _fit_default_model(self) -> None:
        positives = [
            "We rolled out an LLM copilot to automate compliance workflows, "
            "boosting productivity lift across operations.",
            "The team integrated workflow automation and vector database retrieval "
            "to accelerate deployment velocity.",
            "New generative AI workflow automations reduced cycle time by 30%.",
        ]
        negatives = [
            "Manual review processes continue without automation or AI support.",
            "Team attended a general technology webinar without adopting any AI tools.",
            "Financial outlook mentions cost cutting but no workflow automation.",
        ]
        texts = positives + negatives
        labels = np.array([1] * len(positives) + [0] * len(negatives))
        tfidf = self.vectorizer.fit_transform(texts)
        rule_features = self._rule_feature_matrix(texts)
        features = sparse.hstack([tfidf, rule_features])
        self.model.fit(features, labels)

    def _rule_feature_matrix(self, texts: Sequence[str]) -> sparse.csr_matrix:
        rows = []
        for text in texts:
            matches = self._extract_matches(text)
            ai_count = len(matches["ai_terms"])
            throughput_count = len(matches["throughput_terms"])
            sentiment = finbert_fallback(text)
            rows.append([ai_count, throughput_count, sentiment])
        return sparse.csr_matrix(rows)

    def _extract_matches(self, text: str) -> Dict[str, List[str]]:
        lowered = text.lower()
        matches: Dict[str, List[str]] = {
            "ai_terms": [],
            "throughput_terms": [],
        }
        for term in self.ai_terms:
            if term and term in lowered:
                matches["ai_terms"].append(term)
        for term in self.throughput_terms:
            if term and term in lowered:
                matches["throughput_terms"].append(term)
        return matches

    def _tfidf_highlights(
        self, text: str, top_k: int = 3, min_weight: float = 0.1
    ) -> List[str]:
        tfidf_vector = self.vectorizer.transform([text])
        feature_array = np.array(self.vectorizer.get_feature_names_out())
        vector = tfidf_vector.toarray()[0]
        if not np.any(vector):
            return []
        top_indices = np.argsort(vector)[::-1]
        highlights: List[str] = []
        for idx in top_indices[:top_k]:
            weight = vector[idx]
            if weight < min_weight:
                break
            highlights.append(feature_array[idx])
        return highlights

    def predict(self, texts: Sequence[str]) -> List[ClassifiedEvidence]:
        if isinstance(texts, str):
            texts = [texts]
        tfidf = self.vectorizer.transform(texts)
        rule_features = self._rule_feature_matrix(texts)
        features = sparse.hstack([tfidf, rule_features])
        if hasattr(self.model, "predict_proba"):
            probs = self.model.predict_proba(features)[:, 1]
        else:
            decision = self.model.decision_function(features)
            probs = 1.0 / (1.0 + np.exp(-decision))
        results: List[ClassifiedEvidence] = []
        for text, prob in zip(texts, probs):
            matches = self._extract_matches(text)
            highlights = self._build_highlights(text, matches)
            score = int(np.clip(round(prob * 100), 0, 100))
            results.append(
                ClassifiedEvidence(
                    text=text,
                    score=score,
                    probability=float(prob),
                    highlights=highlights,
                    matched_terms=matches,
                )
            )
        return results

    def _build_highlights(
        self,
        text: str,
        matches: Dict[str, List[str]],
        max_highlights: int = 5,
    ) -> List[str]:
        hl_set = []
        for group in ("ai_terms", "throughput_terms"):
            hl_set.extend(matches[group])
        tfidf_terms = self._tfidf_highlights(text)
        for term in tfidf_terms:
            if term not in hl_set:
                hl_set.append(term)
        return hl_set[:max_highlights]


_CLASSIFIER: AIWorkflowEvidenceClassifier | None = None


def _get_classifier() -> AIWorkflowEvidenceClassifier:
    global _CLASSIFIER
    if _CLASSIFIER is None:
        _CLASSIFIER = AIWorkflowEvidenceClassifier()
    return _CLASSIFIER


def evidence_score(texts: Sequence[str] | str) -> List[Dict[str, object]]:
    """
    Classify one or multiple texts and return score and explainability metadata.
    """
    classifier = _get_classifier()
    results = classifier.predict(texts)
    response: List[Dict[str, object]] = []
    for item in results:
        response.append(
            {
                "score": item.score,
                "probability": item.probability,
                "highlights": item.highlights,
                "matched_terms": item.matched_terms,
                "text": item.text,
            }
        )
    return response


__all__ = [
    "AIWorkflowEvidenceClassifier",
    "ClassifiedEvidence",
    "evidence_score",
    "finbert_fallback",
]

