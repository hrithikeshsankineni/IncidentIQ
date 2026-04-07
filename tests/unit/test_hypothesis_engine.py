"""Unit tests for HypothesisEngine."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from incidentiq.eval.metrics import EvalMetrics, compute_metrics
from incidentiq.services.hypothesis_engine import HypothesisEngine


class TestHypothesisParser:
    """Test the LLM output parser independently of DB."""

    def _engine(self) -> HypothesisEngine:
        db = MagicMock()
        return HypothesisEngine(db)

    def test_parse_well_formed_output(self) -> None:
        engine = self._engine()
        raw = (
            "HYPOTHESIS [1]:\n"
            "Description: Auth service rollback needed\n"
            "Rationale: Timing aligns with deployment\n"
            "Confidence: 0.9\n\n"
            "HYPOTHESIS [2]:\n"
            "Description: Database saturation\n"
            "Rationale: Connection pool metrics spiked\n"
            "Confidence: 0.4\n"
        )
        incident_id = uuid.uuid4()
        hypotheses = engine._parse_hypotheses(raw, incident_id)

        assert len(hypotheses) == 2
        # Sorted by confidence descending
        assert hypotheses[0].confidence_score == 0.9
        assert hypotheses[1].confidence_score == 0.4
        assert hypotheses[0].incident_id == incident_id

    def test_parse_clamps_confidence_above_one(self) -> None:
        engine = self._engine()
        raw = (
            "HYPOTHESIS [1]:\n"
            "Description: Something\n"
            "Rationale: Because reasons\n"
            "Confidence: 1.5\n"
        )
        hypotheses = engine._parse_hypotheses(raw, uuid.uuid4())
        assert hypotheses[0].confidence_score == 1.0

    def test_parse_raises_on_empty_output(self) -> None:
        from incidentiq.core.exceptions import HypothesisError

        engine = self._engine()
        with pytest.raises(HypothesisError):
            engine._parse_hypotheses("No hypotheses here", uuid.uuid4())

    def test_parse_missing_confidence_defaults_to_half(self) -> None:
        engine = self._engine()
        raw = (
            "HYPOTHESIS [1]:\n"
            "Description: Something\n"
            "Rationale: Because reasons\n"
        )
        hypotheses = engine._parse_hypotheses(raw, uuid.uuid4())
        assert hypotheses[0].confidence_score == 0.5


class TestEvalMetrics:
    """Unit tests for evaluation metric computation."""

    def test_perfect_score(self) -> None:
        m = compute_metrics(
            root_cause_match=True,
            keyword_coverage=1.0,
            steps_taken=1,
            max_steps=10,
            tokens_used=0,
        )
        assert m.root_cause_accuracy == 1.0
        assert m.keyword_coverage == 1.0
        assert m.composite_score > 0.8

    def test_zero_score(self) -> None:
        m = compute_metrics(
            root_cause_match=False,
            keyword_coverage=0.0,
            steps_taken=10,
            max_steps=10,
            tokens_used=50_000,
        )
        assert m.root_cause_accuracy == 0.0
        assert m.composite_score < 0.2

    def test_composite_weights(self) -> None:
        m = EvalMetrics(
            root_cause_accuracy=1.0,
            keyword_coverage=0.0,
            step_efficiency=0.5,
            token_efficiency=0.5,
        )
        expected = 0.5 * 1.0 + 0.3 * 0.0 + 0.1 * (1 - 0.5) + 0.1 * 0.5
        assert abs(m.composite_score - expected) < 1e-9

    def test_keyword_coverage_clamped(self) -> None:
        m = compute_metrics(
            root_cause_match=True,
            keyword_coverage=2.0,  # should be clamped to 1.0
            steps_taken=5,
            max_steps=10,
            tokens_used=1000,
        )
        assert m.keyword_coverage == 1.0
