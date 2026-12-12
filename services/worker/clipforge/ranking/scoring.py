from dataclasses import dataclass


@dataclass(frozen=True)
class RankingWeights:
    hook: float = 0.20
    completeness: float = 0.20
    information_value: float = 0.20
    intensity: float = 0.15
    standalone_context: float = 0.15
    ending: float = 0.10

    def validate(self) -> None:
        values = vars(self).values()
        if any(value < 0 for value in values) or abs(sum(values) - 1.0) > 1e-9:
            raise ValueError("Ranking weights must be non-negative and sum to 1.0")


def weighted_score(signals: dict[str, float], weights: RankingWeights) -> float:
    """Deterministic scoring primitive; signal extraction is a later milestone."""
    weights.validate()
    keys = {
        "hook": weights.hook,
        "completeness": weights.completeness,
        "information_value": weights.information_value,
        "intensity": weights.intensity,
        "standalone_context": weights.standalone_context,
        "ending": weights.ending,
    }
    if any(not 0 <= signals.get(key, 0) <= 1 for key in keys):
        raise ValueError("Ranking signals must be between 0 and 1")
    return sum(signals.get(key, 0) * weight for key, weight in keys.items())
