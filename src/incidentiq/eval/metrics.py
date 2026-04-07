"""Evaluation metrics for the investigation agent."""

from dataclasses import dataclass


@dataclass
class EvalMetrics:
    root_cause_accuracy: float  # 0.0 or 1.0
    keyword_coverage: float  # 0.0–1.0
    step_efficiency: float  # steps_taken / max_steps (lower is better — inverted for score)
    token_efficiency: float  # normalized tokens metric

    @property
    def composite_score(self) -> float:
        """
        Weighted composite score:
          - 50% root cause accuracy
          - 30% keyword coverage
          - 10% step efficiency (inverted — fewer steps = higher score)
          - 10% token efficiency
        """
        return (
            0.5 * self.root_cause_accuracy
            + 0.3 * self.keyword_coverage
            + 0.1 * (1.0 - self.step_efficiency)
            + 0.1 * self.token_efficiency
        )


def compute_metrics(
    root_cause_match: bool,
    keyword_coverage: float,
    steps_taken: int,
    max_steps: int,
    tokens_used: int,
    token_budget: int = 50_000,
) -> EvalMetrics:
    """Compute standardized eval metrics from raw values."""
    step_efficiency = min(steps_taken / max(max_steps, 1), 1.0)
    token_efficiency = max(0.0, 1.0 - (tokens_used / max(token_budget, 1)))

    return EvalMetrics(
        root_cause_accuracy=1.0 if root_cause_match else 0.0,
        keyword_coverage=min(keyword_coverage, 1.0),
        step_efficiency=step_efficiency,
        token_efficiency=token_efficiency,
    )
