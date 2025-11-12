"""
Simple rule-augmented classifier for identifying AI workflow adoption evidence.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import yaml
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

LEXICON_DIR = Path(__file__).resolve().parent.parent / "lexicon"
DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "labelled"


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
    matched_terms: List[str]
    evidence_items: List[Dict[str, str]]


class AIWorkflowEvidenceClassifier:
    """
    Rule-augmented TF-IDF + linear model classifier.

    Parameters
    ----------
    ai_terms:
        Optional iterable of AI lexicon entries. Defaults to `lexicon/ai_terms.yaml`.
    throughput_terms:
        Optional iterable of throughput lexicon entries. Defaults to
        `lexicon/throughput_terms.yaml`.
    training_data_filename:
        Optional analyst-supplied JSONL file located under `data/labelled/`.
        When provided, the model trains deterministically on that corpus; otherwise,
        it falls back to the baked-in seed examples.
    """

    def __init__(
        self,
        ai_terms: Sequence[str] | None = None,
        throughput_terms: Sequence[str] | None = None,
        training_data_filename: str | None = None,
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
        self._fit_default_model(training_data_filename)

    def _fit_default_model(self, training_data_filename: str | None) -> None:
        texts: List[str]
        labels: np.ndarray
        if training_data_filename:
            texts, labels = self._load_analyst_corpus(training_data_filename)
        else:
            texts, labels = self._seed_corpus()
        tfidf = self.vectorizer.fit_transform(texts)
        rule_features = self._rule_feature_matrix(texts)
        features = sparse.hstack([tfidf, rule_features])
        self.model.fit(features, labels)

    @staticmethod
    def _seed_corpus() -> Tuple[List[str], np.ndarray]:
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
        return texts, labels

    def _load_analyst_corpus(
        self, training_data_filename: str
    ) -> Tuple[List[str], np.ndarray]:
        path = DATA_DIR / training_data_filename
        if not path.exists():
            raise FileNotFoundError(
                f"Analyst-labelled training data not found: {path}"
            )
        texts: List[str] = []
        labels: List[int] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                text = payload.get("text")
                label = payload.get("label")
                if text is None or label is None:
                    raise ValueError(
                        f"Invalid record in {path}: 'text' and 'label' required."
                    )
                texts.append(str(text))
                labels.append(int(label))
        if not texts:
            raise ValueError(f"No training rows loaded from {path}.")
        return texts, np.array(labels, dtype=int)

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
        for term in sorted(self.ai_terms):
            if term and term in lowered:
                matches["ai_terms"].append(term)
        for term in sorted(self.throughput_terms):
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
            evidence_items = self._serialize_evidence_items(matches, highlights)
            unique_terms = sorted(
                {term for group in matches.values() for term in group if term}
            )
            score = int(np.clip(round(prob * 100), 0, 100))
            results.append(
                ClassifiedEvidence(
                    text=text,
                    score=score,
                    probability=float(prob),
                    highlights=highlights,
                    matched_terms=unique_terms,
                    evidence_items=evidence_items,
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

    def _serialize_evidence_items(
        self,
        matches: Dict[str, List[str]],
        highlights: List[str],
    ) -> List[Dict[str, str]]:
        evidence: List[Dict[str, str]] = []
        for category, terms in matches.items():
            for term in terms:
                evidence.append(
                    {
                        "term": term,
                        "source": "lexicon",
                        "category": category,
                    }
                )
        tfidf_terms = [term for term in highlights if term not in self.ai_terms and term not in self.throughput_terms]
        for term in tfidf_terms:
            evidence.append(
                {
                    "term": term,
                    "source": "tfidf",
                    "category": "n_gram",
                }
            )
        return evidence


_CLASSIFIER: AIWorkflowEvidenceClassifier | None = None


def _get_classifier() -> AIWorkflowEvidenceClassifier:
    global _CLASSIFIER
    if _CLASSIFIER is None:
        _CLASSIFIER = AIWorkflowEvidenceClassifier()
    return _CLASSIFIER


def evidence_score(texts: Sequence[str] | str) -> List[Dict[str, object]]:
    """
    Classify one or multiple texts and return score and explainability metadata.

    Examples
    --------
    >>> evidence_score("We deployed an LLM copilot for workflow automation.")
    [{'score': 78, 'matched_terms': ['workflow automation', 'llm'], 'highlights': ['workflow automation', 'llm', 'copilot'], 'evidence_items': [...], 'probability': 0.78, 'text': 'We deployed an LLM copilot for workflow automation.'}]

    >>> evidence_score([
    ...     "Manual processes continue without AI automation.",
    ...     "Vector DB copilots improved deployment velocity.",
    ... ])
    [{'score': 21, ...}, {'score': 86, ...}]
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
                "evidence_items": item.evidence_items,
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

