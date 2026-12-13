from dataclasses import dataclass
import re

from clipforge.discovery.base import ClipCandidate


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


_HOOKS = {"why", "how", "what", "here", "this", "never", "secret", "mistake", "because", "imagine"}
_EMPHASIS = {"actually", "amazing", "terrible", "important", "incredible", "wrong", "right", "problem", "solution", "surprising"}
_ENDING = {"therefore", "finally", "remember", "lesson", "result", "so", "that's", "that’s"}


def evaluate_candidate(candidate: ClipCandidate, weights: RankingWeights | None = None) -> ClipCandidate:
    """Score speech structure and language signals, without cloud inference."""
    weights = weights or RankingWeights()
    words = re.findall(r"[\w’'-]+", candidate.transcript.casefold())
    first_sentence = candidate.transcript.strip().split(".", 1)[0]
    first_words = set(re.findall(r"[\w’'-]+", first_sentence.casefold()))
    duration = max(candidate.duration, 0.01)
    wpm = len(words) * 60 / duration
    signals = {
        "hook": min(1.0, 0.48 + 0.22 * bool(first_words & _HOOKS) + 0.12 * ("?" in first_sentence) + 0.12 * ("!" in first_sentence)),
        "completeness": min(1.0, 0.52 + 0.24 * bool(re.search(r"[.!?][\"')\]]*$", candidate.transcript.strip())) + 0.12 * (len(words) >= 8) + 0.12 * (len(words) >= 18)),
        "information_value": min(1.0, 0.45 + 0.35 * len(set(words)) / max(len(words), 1) + 0.20 * bool(re.search(r"\b(because|but|therefore|means|result|example)\b", candidate.transcript.casefold()))),
        "intensity": min(1.0, 0.42 + 0.25 * bool(set(words) & _EMPHASIS) + 0.15 * ("!" in candidate.transcript) + 0.18 * min(wpm / 180, 1)),
        "standalone_context": min(1.0, 0.40 + 0.28 * (len(words) >= 12) + 0.20 * (len(words) >= 28) + 0.12 * bool(first_words & _HOOKS)),
        "ending": min(1.0, 0.48 + 0.22 * bool(set(words[-8:]) & _ENDING) + 0.18 * bool(re.search(r"[.!?][\"')\]]*$", candidate.transcript.strip())) + 0.12 * (len(words) >= 12)),
    }
    return candidate.model_copy(update={"signals": signals, "score": round(weighted_score(signals, weights), 4)})


def rank_candidates(
    candidates: list[ClipCandidate], *, threshold: float, maximum: int
) -> list[ClipCandidate]:
    """Score, suppress substantially overlapping proposals, and return ranked clips."""
    ranked = sorted((evaluate_candidate(item) for item in candidates), key=lambda item: item.score, reverse=True)
    eligible = [item for item in ranked if item.score >= threshold] or ranked
    selected: list[ClipCandidate] = []
    for item in eligible:
        duplicates = False
        for existing in selected:
            overlap = max(0.0, min(item.end, existing.end) - max(item.start, existing.start))
            union = max(item.end, existing.end) - min(item.start, existing.start)
            if union and overlap / union >= 0.5:
                duplicates = True
                break
        if not duplicates:
            selected.append(item)
        if len(selected) >= maximum:
            break
    return selected
