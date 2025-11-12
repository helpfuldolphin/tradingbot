import math

import pytest

from tradingbot.signals.nlp_ai_microcap import (
    AIWorkflowEvidenceClassifier,
    evidence_score,
    finbert_fallback,
)


@pytest.fixture(scope="module")
def classifier():
    return AIWorkflowEvidenceClassifier()


def test_positive_ai_workflow_signal(classifier):
    text = (
        "Operations deployed an LLM copilot backed by a vector database to "
        "drive workflow automation and cut cycle time."
    )
    results = classifier.predict([text])
    assert results[0].score >= 60
    assert "llm" in results[0].matched_terms
    assert "workflow automation" in results[0].matched_terms
    assert any(
        item["term"] == "workflow automation" and item["source"] == "lexicon"
        for item in results[0].evidence_items
    )


def test_negative_signal(classifier):
    text = "The team continues manual spreadsheet tracking with no AI or automation."
    results = classifier.predict([text])
    assert results[0].score <= 40
    assert not results[0].matched_terms
    assert not results[0].evidence_items


def test_evidence_score_wrapper():
    texts = [
        "We invested in workflow automation copilots to increase productivity lift.",
        "No changes to our processes this quarter.",
    ]
    outputs = evidence_score(texts)
    assert len(outputs) == 2
    assert outputs[0]["score"] > outputs[1]["score"]
    assert "copilot" in outputs[0]["highlights"]
    assert outputs[0]["matched_terms"]
    assert outputs[0]["evidence_items"]


def test_finbert_stub_returns_zero():
    assert math.isclose(finbert_fallback("any text"), 0.0)


def test_borderline_signal_midscore(classifier):
    text = (
        "We are piloting document automation with limited AI support to streamline reviews."
    )
    result = classifier.predict([text])[0]
    assert 40 <= result.score <= 70


def test_score_monotonicity_with_additional_ai_terms(classifier):
    base_text = "Exploring automation opportunities without specific AI tooling."
    enriched_text = (
        "We deployed workflow automation copilots alongside an LLM and vector database "
        "to boost deployment velocity."
    )
    base_score = classifier.predict([base_text])[0].score
    enriched_score = classifier.predict([enriched_text])[0].score
    repeat_score = classifier.predict([enriched_text])[0].score
    assert enriched_score > base_score
    assert enriched_score == repeat_score

