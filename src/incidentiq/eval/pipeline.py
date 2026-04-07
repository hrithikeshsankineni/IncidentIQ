"""Evaluation pipeline for the investigation agent."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from incidentiq.core.logging import get_logger
from incidentiq.eval.metrics import EvalMetrics, compute_metrics

logger = get_logger(__name__)


@dataclass
class EvalCase:
    """A single evaluation test case."""

    case_id: str
    incident_title: str
    incident_description: str
    incident_severity: str
    expected_root_cause: str
    expected_hypothesis_keywords: list[str] = field(default_factory=list)
    max_steps_allowed: int = 10
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class EvalResult:
    """Result of running a single eval case."""

    case_id: str
    incident_id: str
    hypothesis_count: int
    top_hypothesis: str | None
    top_hypothesis_confidence: float | None
    steps_taken: int
    tokens_used: int
    root_cause_match: bool
    keyword_coverage: float  # fraction of expected keywords found
    metrics: EvalMetrics
    error: str | None = None


class EvalPipeline:
    """
    Evaluation pipeline that:
    1. Loads eval cases from a JSONL fixture file
    2. Runs the investigation agent on each case
    3. Scores results against ground truth
    4. Outputs a report
    """

    def __init__(self, cases_path: Path | None = None) -> None:
        self._cases_path = cases_path or Path("tests/eval/cases.jsonl")

    def load_cases(self) -> list[EvalCase]:
        """Load eval cases from a JSONL file."""
        if not self._cases_path.exists():
            logger.warning("eval_cases_not_found", path=str(self._cases_path))
            return self._default_cases()

        cases = []
        with self._cases_path.open() as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                cases.append(EvalCase(**data))
        logger.info("eval_cases_loaded", count=len(cases))
        return cases

    async def run(self, cases: list[EvalCase] | None = None) -> list[EvalResult]:
        """Run all eval cases and return results."""
        if cases is None:
            cases = self.load_cases()

        results: list[EvalResult] = []
        for case in cases:
            result = await self._run_case(case)
            results.append(result)
            logger.info(
                "eval_case_complete",
                case_id=case.case_id,
                root_cause_match=result.root_cause_match,
                keyword_coverage=result.keyword_coverage,
            )

        self._print_report(results)
        return results

    async def _run_case(self, case: EvalCase) -> EvalResult:
        """Run a single eval case end-to-end."""
        from incidentiq.db.session import get_session_factory
        from incidentiq.schemas.incidents import IncidentCreate
        from incidentiq.services.incident_intake import IncidentIntakeService
        from incidentiq.services.investigation_agent import InvestigationAgentService

        factory = get_session_factory()
        try:
            async with factory() as db:
                from incidentiq.db.models import IncidentSeverity

                intake = IncidentIntakeService(db)
                create_payload = IncidentCreate(
                    title=case.incident_title,
                    description=case.incident_description,
                    severity=IncidentSeverity(case.incident_severity),
                )
                incident = await intake.ingest(create_payload)
                incident_id = incident.id

                svc = InvestigationAgentService(db)
                await svc.run(incident_id)
                summary = await svc.get_summary(incident_id)
                await db.commit()

            # Score
            top_h = None
            root_cause_match = False
            keyword_coverage = 0.0

            async with factory() as db:
                from sqlalchemy import select

                from incidentiq.db.models import Hypothesis

                result = await db.execute(
                    select(Hypothesis)
                    .where(Hypothesis.incident_id == incident_id)
                    .order_by(Hypothesis.confidence_score.desc())
                    .limit(1)
                )
                top_hypothesis = result.scalar_one_or_none()
                if top_hypothesis:
                    top_h = top_hypothesis.description
                    root_cause_match = any(
                        kw.lower() in top_hypothesis.description.lower()
                        for kw in case.expected_hypothesis_keywords
                    )
                    if case.expected_hypothesis_keywords:
                        matched = sum(
                            1
                            for kw in case.expected_hypothesis_keywords
                            if kw.lower() in top_hypothesis.description.lower()
                        )
                        keyword_coverage = matched / len(case.expected_hypothesis_keywords)

            metrics = compute_metrics(
                root_cause_match=root_cause_match,
                keyword_coverage=keyword_coverage,
                steps_taken=summary.total_steps,
                max_steps=case.max_steps_allowed,
                tokens_used=summary.total_tokens_used,
            )

            return EvalResult(
                case_id=case.case_id,
                incident_id=str(incident_id),
                hypothesis_count=summary.hypothesis_count,
                top_hypothesis=top_h,
                top_hypothesis_confidence=summary.top_hypothesis_confidence,
                steps_taken=summary.total_steps,
                tokens_used=summary.total_tokens_used,
                root_cause_match=root_cause_match,
                keyword_coverage=keyword_coverage,
                metrics=metrics,
            )

        except Exception as exc:
            logger.error("eval_case_failed", case_id=case.case_id, error=str(exc))
            return EvalResult(
                case_id=case.case_id,
                incident_id="",
                hypothesis_count=0,
                top_hypothesis=None,
                top_hypothesis_confidence=None,
                steps_taken=0,
                tokens_used=0,
                root_cause_match=False,
                keyword_coverage=0.0,
                metrics=compute_metrics(False, 0.0, 0, 10, 0),
                error=str(exc),
            )

    def _print_report(self, results: list[EvalResult]) -> None:
        total = len(results)
        errors = sum(1 for r in results if r.error)
        root_cause_hits = sum(1 for r in results if r.root_cause_match)
        avg_coverage = sum(r.keyword_coverage for r in results) / max(total, 1)
        avg_steps = sum(r.steps_taken for r in results) / max(total, 1)

        print("\n" + "=" * 60)
        print("INCIDENTIQ EVAL REPORT")
        print("=" * 60)
        print(f"Total cases:       {total}")
        print(f"Errors:            {errors}")
        print(f"Root cause hits:   {root_cause_hits}/{total} ({root_cause_hits/max(total,1)*100:.1f}%)")
        print(f"Avg keyword cov.:  {avg_coverage:.2%}")
        print(f"Avg steps taken:   {avg_steps:.1f}")
        print("=" * 60)

    def _default_cases(self) -> list[EvalCase]:
        return [
            EvalCase(
                case_id="eval-001",
                incident_title="API Gateway 5xx spike",
                incident_description=(
                    "Since 14:32 UTC the API gateway is returning 503 errors at 40% rate. "
                    "Deployment of auth-service v2.3.1 was pushed at 14:28 UTC."
                ),
                incident_severity="sev1",
                expected_root_cause="auth-service deployment",
                expected_hypothesis_keywords=["auth-service", "deployment", "v2.3.1"],
            ),
            EvalCase(
                case_id="eval-002",
                incident_title="Database connection pool exhaustion",
                incident_description=(
                    "postgres connection pool hitting max connections (100/100). "
                    "Slow queries observed in analytics-worker since morning batch job."
                ),
                incident_severity="sev2",
                expected_root_cause="analytics batch job connection leak",
                expected_hypothesis_keywords=["connection", "pool", "analytics"],
            ),
        ]
