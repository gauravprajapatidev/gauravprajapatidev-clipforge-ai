"""Deterministic, transcript-only candidate scoring and conservative deduplication."""

import hashlib
import math
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from clipforge.discovery.base import ClipCandidate

SCORING_VERSION = "transcript-heuristics-v5"
SIGNAL_NAMES = (
    "hook",
    "completeness",
    "information_value",
    "intensity",
    "standalone_context",
    "ending",
)
_HOOKS = {"why", "how", "what", "here", "this", "never", "secret", "mistake", "because", "imagine"}
_EMPHASIS = {
    "actually",
    "amazing",
    "terrible",
    "important",
    "incredible",
    "wrong",
    "right",
    "problem",
    "solution",
    "surprising",
}
_ENDING = {"therefore", "finally", "remember", "lesson", "result", "so"}
_INCOMPLETE_ENDINGS = {"and", "or", "but", "because", "to", "with", "of", "for", "if", "when"}
_DEPENDENT_OPENINGS = {
    "and",
    "because",
    "but",
    "he",
    "it",
    "she",
    "that",
    "they",
    "this",
    "these",
    "those",
    "which",
}
_STOP_WORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "but",
    "to",
    "of",
    "in",
    "on",
    "at",
    "is",
    "are",
    "was",
    "were",
    "it",
    "this",
    "that",
    "you",
    "i",
    "we",
    "they",
}


@dataclass(frozen=True)
class RankingWeights:
    hook: float = 0.20
    completeness: float = 0.20
    information_value: float = 0.20
    intensity: float = 0.15
    standalone_context: float = 0.15
    ending: float = 0.10

    def validate(self) -> None:
        values = [getattr(self, name) for name in SIGNAL_NAMES]
        if any(not math.isfinite(value) or value < 0 for value in values):
            raise ValueError("Ranking weights must be finite and non-negative")
        if abs(sum(values) - 1.0) > 1e-9:
            raise ValueError("Ranking weights must sum to 1.0")

    def as_dict(self) -> dict[str, float]:
        return {name: float(getattr(self, name)) for name in SIGNAL_NAMES}


@dataclass(frozen=True)
class DeduplicationDecision:
    kept_fingerprint: str
    suppressed_fingerprint: str
    overlap_ratio: float
    transcript_similarity: float
    reason: str


@dataclass(frozen=True)
class RankingResult:
    candidates: list[ClipCandidate]
    decisions: list[DeduplicationDecision]
    below_threshold: int


def weighted_score(signals: dict[str, float], weights: RankingWeights) -> float:
    """Require every declared signal so missing input cannot receive implicit credit."""
    weights.validate()
    if set(signals) != set(SIGNAL_NAMES):
        missing = sorted(set(SIGNAL_NAMES) - set(signals))
        extra = sorted(set(signals) - set(SIGNAL_NAMES))
        raise ValueError(
            f"Ranking signals must contain exactly {SIGNAL_NAMES}; missing={missing}, extra={extra}"
        )
    if any(not math.isfinite(value) or not 0 <= value <= 1 for value in signals.values()):
        raise ValueError("Ranking signals must be finite and between 0 and 1")
    return sum(signals[name] * weights.as_dict()[name] for name in SIGNAL_NAMES)


def evaluate_candidate(
    candidate: ClipCandidate,
    weights: RankingWeights | None = None,
    *,
    language: str | None = "en",
) -> ClipCandidate:
    """Calculate six bounded, transparent heuristics; no virality claim is made."""
    weights = weights or RankingWeights()
    weights.validate()
    words = re.findall(r"[\w’'-]+", candidate.transcript.casefold())
    content_words = [word for word in words if word not in _STOP_WORDS]
    first_sentence = re.split(r"[.!?]", candidate.transcript.strip(), maxsplit=1)[0]
    first_words = set(re.findall(r"[\w’'-]+", first_sentence.casefold()))
    final_word = words[-1].strip("’'-") if words else ""
    opening_word = words[0].strip("’'-") if words else ""
    complete_punctuation = bool(re.search(r"[.!?][\"')\]]*$", candidate.transcript.strip()))
    weak_terminal_punctuation = bool(
        re.search(r"(?:[,;:—–…-]|\.\.\.)[\"')\]]*$", candidate.transcript.strip())
    )
    supported_english = (language or "").casefold() in {"en", "eng"}
    duration = max(candidate.duration, 0.01)
    words_per_minute = len(words) * 60 / duration

    if not words:
        signals = {name: 0.0 for name in SIGNAL_NAMES}
        explanations = {
            name: "No transcript tokens; signal is unavailable." for name in SIGNAL_NAMES
        }
    else:
        dependent_opening = supported_english and opening_word in _DEPENDENT_OPENINGS
        hook_cue = (
            bool(first_words & _HOOKS) and not dependent_opening if supported_english else False
        )
        question = "?" in first_sentence
        lexical_diversity = len(set(content_words)) / max(len(content_words), 1)
        explanatory_cue = (
            bool(
                re.search(
                    r"\b(because|therefore|means|result|example)\b", candidate.transcript.casefold()
                )
            )
            if supported_english
            else False
        )
        terminal_closure = final_word not in _INCOMPLETE_ENDINGS
        signals = {
            "hook": min(1.0, 0.45 + 0.35 * hook_cue + 0.20 * question)
            if supported_english
            else 0.5,
            "completeness": (
                min(
                    0.15 + 0.45 * min(len(words) / 10, 1.0) + 0.40 * complete_punctuation,
                    0.30,
                )
                if weak_terminal_punctuation
                else 0.15 + 0.45 * min(len(words) / 10, 1.0) + 0.40 * complete_punctuation
            )
            if terminal_closure
            else 0.10,
            "information_value": min(1.0, 0.20 + 0.60 * lexical_diversity + 0.20 * explanatory_cue)
            if supported_english
            else 0.20 + 0.80 * lexical_diversity,
            "intensity": min(
                1.0,
                0.25
                + 0.55 * min(words_per_minute / 180, 1.0)
                + 0.20 * ("!" in candidate.transcript),
            )
            if supported_english
            else min(1.0, 0.25 + 0.75 * min(words_per_minute / 180, 1.0)),
            "standalone_context": max(
                0.0,
                min(1.0, len(content_words) / 35) - (0.30 if dependent_opening else 0.0),
            ),
            "ending": (
                min(
                    0.05,
                    0.20
                    + 0.55 * complete_punctuation
                    + 0.25 * (final_word in _ENDING if supported_english else 0),
                )
                if weak_terminal_punctuation
                else min(
                    1.0,
                    0.20
                    + 0.55 * complete_punctuation
                    + 0.25 * (final_word in _ENDING if supported_english else 0),
                )
            ),
        }
        if dependent_opening:
            signals["hook"] = max(0.10, signals["hook"] - 0.25)
        explanations = {
            "hook": (
                "Heuristic: English opening cue (0.35) and opening question (0.20), "
                "with a 0.45 baseline; dependent opening reference penalty (0.25); "
                "not engagement prediction."
                if supported_english
                else "Neutral 0.50; English opening cues are not evaluated for this language."
            ),
            "completeness": (
                "Heuristic: 0.45 length credit up to 10 words plus 0.40 terminal punctuation; "
                "weak terminal punctuation caps this signal at 0.30; the English connector list "
                "sets incomplete endings to 0.10 for all languages."
            ),
            "information_value": (
                "Heuristic: content-word lexical diversity (0.60) and English explanation cue "
                "(0.20); not factuality or usefulness detection."
                if supported_english
                else "Heuristic: 0.20 baseline plus lexical diversity (0.80) using the English "
                "stop-word list; no English explanation cue; not usefulness detection."
            ),
            "intensity": (
                "Heuristic: speech rate proxy (0.55) and exclamation marker (0.20); "
                "does not measure emotion or audience response."
                if supported_english
                else "Heuristic: speech rate proxy (0.75); exclamation markers are not used and "
                "this does not measure emotion or audience response."
            ),
            "standalone_context": (
                "Heuristic: content-word count normalized to 35 words, minus 0.30 for an "
                "English dependent opening reference; uses the English stop-word list and "
                "does not understand surrounding video context."
            ),
            "ending": (
                "Heuristic: terminal punctuation (0.55) and English closure cue (0.25); "
                "trailing comma, colon, semicolon, dash, or ellipsis caps this signal at 0.05; "
                "absence is not proof of an unfinished thought."
                if supported_english
                else "Heuristic: terminal punctuation (0.55); weak trailing punctuation caps "
                "this signal at 0.05; English closure cues are not used."
            ),
        }

    score = weighted_score(signals, weights)
    diagnostics = list(candidate.diagnostics)
    if not supported_english:
        diagnostics.append(
            "English-only lexical cues were replaced with neutral values for this language"
        )
    if weak_terminal_punctuation:
        diagnostics.append(
            "Weak terminal punctuation suggests a possible cutoff; transcript evidence only"
        )
    return candidate.model_copy(
        update={
            "score": score,
            "signals": signals,
            "signal_explanations": explanations,
            "score_version": SCORING_VERSION,
            "diagnostics": diagnostics,
        }
    )


def _tokens(text: str) -> list[str]:
    return re.findall(r"[\w’'-]+", text.casefold())


def _transcript_similarity(left: str, right: str) -> float:
    left_tokens, right_tokens = _tokens(left), _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    sequence = SequenceMatcher(None, left_tokens, right_tokens, autojunk=False).ratio()
    union = set(left_tokens) | set(right_tokens)
    jaccard = len(set(left_tokens) & set(right_tokens)) / max(len(union), 1)
    return 0.65 * sequence + 0.35 * jaccard


def _nested_text_coverage(left: str, right: str) -> float:
    """Return how much of the shorter transcript appears in the longer transcript."""
    left_tokens, right_tokens = _tokens(left), _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    shorter, longer = (
        (left_tokens, right_tokens)
        if len(left_tokens) <= len(right_tokens)
        else (right_tokens, left_tokens)
    )
    return SequenceMatcher(None, shorter, longer, autojunk=False).find_longest_match().size / len(
        shorter
    )


def rank_candidates(
    candidates: list[ClipCandidate],
    *,
    threshold: float,
    maximum: int,
    overlap_threshold: float = 0.85,
    transcript_similarity_threshold: float = 0.88,
    language: str | None = "en",
    weights: RankingWeights | None = None,
) -> RankingResult:
    """Rank deterministically and suppress only near-identical time+text candidates."""
    if not 0 <= threshold <= 1 or not 1 <= maximum <= 100:
        raise ValueError("Invalid candidate threshold or maximum count")
    if not 0.5 <= overlap_threshold <= 1 or not 0.5 <= transcript_similarity_threshold <= 1:
        raise ValueError("Deduplication thresholds must be between 0.5 and 1.0")
    ranked = sorted(
        (evaluate_candidate(item, weights, language=language) for item in candidates),
        key=lambda item: (-item.score, item.start, item.end, item.transcript.casefold()),
    )
    eligible = [item for item in ranked if item.score >= threshold]
    below_threshold = len(ranked) - len(eligible)

    selected: list[ClipCandidate] = []
    decisions: list[DeduplicationDecision] = []
    for candidate in eligible:
        duplicate_index = None
        duplicate_overlap = 0.0
        duplicate_similarity = 0.0
        nested_duplicate = False
        for index, existing in enumerate(selected):
            intersection = max(
                0.0, min(candidate.end, existing.end) - max(candidate.start, existing.start)
            )
            shorter = min(candidate.duration, existing.duration)
            overlap_ratio = intersection / shorter if shorter > 0 else 0.0
            similarity = _transcript_similarity(candidate.transcript, existing.transcript)
            exact_time = (
                abs(candidate.start - existing.start) <= 0.05
                and abs(candidate.end - existing.end) <= 0.05
            )
            nested_duplicate = (
                overlap_ratio >= 0.98
                and min(candidate.duration, existing.duration)
                / max(candidate.duration, existing.duration)
                <= 0.80
                and _nested_text_coverage(candidate.transcript, existing.transcript) >= 0.80
            )
            if (
                exact_time
                or (
                    overlap_ratio >= overlap_threshold
                    and similarity >= transcript_similarity_threshold
                )
                or nested_duplicate
            ):
                duplicate_index = index
                duplicate_overlap = overlap_ratio
                duplicate_similarity = similarity
                break
        if duplicate_index is not None:
            keeper = selected[duplicate_index]
            reason = (
                "nested range with transcript containment"
                if nested_duplicate
                else "same time range"
                if duplicate_overlap >= 0.99
                else "high temporal coverage and transcript similarity"
            )
            decisions.append(
                DeduplicationDecision(
                    kept_fingerprint=_candidate_fingerprint(keeper),
                    suppressed_fingerprint=_candidate_fingerprint(candidate),
                    overlap_ratio=round(duplicate_overlap, 4),
                    transcript_similarity=round(duplicate_similarity, 4),
                    reason=reason,
                )
            )
            selected[duplicate_index] = keeper.model_copy(
                update={
                    "diagnostics": [
                        *keeper.diagnostics,
                        f"Suppressed a duplicate candidate: {reason}",
                    ]
                }
            )
            continue
        selected.append(candidate)
        if len(selected) >= maximum:
            break
    return RankingResult(candidates=selected, decisions=decisions, below_threshold=below_threshold)


def _candidate_fingerprint(candidate: ClipCandidate) -> str:
    normalized = " ".join(_tokens(candidate.transcript))
    raw = f"{candidate.start:.3f}:{candidate.end:.3f}:{normalized}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
