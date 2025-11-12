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
    assert "llm" in results[0].matched_terms["ai_terms"]
    assert "workflow automation" in results[0].matched_terms["ai_terms"]


def test_negative_signal(classifier):
    text = "The team continues manual spreadsheet tracking with no AI or automation."
    results = classifier.predict([text])
    assert results[0].score <= 40
    assert not results[0].matched_terms["throughput_terms"]


def test_evidence_score_wrapper():
    texts = [
        "We invested in workflow automation copilots to increase productivity lift.",
        "No changes to our processes this quarter.",
    ]
    outputs = evidence_score(texts)
    assert len(outputs) == 2
    assert outputs[0]["score"] > outputs[1]["score"]
    assert "copilot" in outputs[0]["highlights"]


def test_finbert_stub_returns_zero():
    assert math.isclose(finbert_fallback("any text"), 0.0)

