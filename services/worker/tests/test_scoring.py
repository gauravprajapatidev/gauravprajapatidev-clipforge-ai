import pytest
from clipforge.discovery.base import ClipCandidate
from clipforge.ranking.scoring import (
    SCORING_VERSION,
    RankingWeights,
    evaluate_candidate,
    rank_candidates,
    weighted_score,
)


def test_weighted_score() -> None:
    signals = {
        "hook": 1.0,
        "completeness": 1.0,
        "information_value": 1.0,
        "intensity": 1.0,
        "standalone_context": 1.0,
        "ending": 1.0,
    }
    assert weighted_score(signals, RankingWeights()) == pytest.approx(1.0)


def test_invalid_weights_fail() -> None:
    with pytest.raises(ValueError):
        weighted_score({}, RankingWeights(hook=0.5))


def test_scoring_is_normalized_deterministic_and_explained() -> None:
    candidate = ClipCandidate(
        start=0,
        end=20,
        transcript="Why does the result change? Because the measured input doubled.",
    )
    first = evaluate_candidate(candidate)
    second = evaluate_candidate(candidate)
    assert first.score == second.score
    assert first.signals == second.signals
    assert set(first.signals) == set(first.signal_explanations)
    assert all(0 <= signal <= 1 for signal in first.signals.values())
    assert first.score == weighted_score(first.signals, RankingWeights())
    assert first.score_version == SCORING_VERSION
    assert "does not measure emotion" in first.signal_explanations["intensity"]


def test_missing_or_nonfinite_signals_do_not_receive_implicit_credit() -> None:
    with pytest.raises(ValueError, match="exactly"):
        weighted_score({}, RankingWeights())
    complete = {
        name: 0.5
        for name in (
            "hook",
            "completeness",
            "information_value",
            "intensity",
            "standalone_context",
            "ending",
        )
    }
    complete["hook"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        weighted_score(complete, RankingWeights())


def test_non_english_candidates_do_not_claim_english_keyword_cues() -> None:
    candidate = ClipCandidate(
        start=0, end=12, transcript="¿Por qué cambió el resultado? La respuesta es diferente."
    )
    scored = evaluate_candidate(candidate, language="es")
    assert scored.signals["hook"] == 0.5
    assert any("English-only lexical cues" in diagnostic for diagnostic in scored.diagnostics)
    assert scored.score_version == "transcript-heuristics-v5"
    assert "Neutral 0.50" in scored.signal_explanations["hook"]
    assert "no English explanation cue" in scored.signal_explanations["information_value"]
    assert "exclamation markers are not used" in scored.signal_explanations["intensity"]
    assert "English closure cues are not used" in scored.signal_explanations["ending"]


def test_exact_and_near_duplicate_candidates_keep_the_higher_score() -> None:
    preferred = ClipCandidate(
        start=10,
        end=30,
        transcript="Why does the result change? Because the measured input doubled.",
    )
    duplicate = ClipCandidate(
        start=10,
        end=30,
        transcript="Why does the result change because measured input doubled.",
    )
    result = rank_candidates([duplicate, preferred], threshold=0, maximum=10)
    assert len(result.candidates) == 1
    assert result.candidates[0].transcript == preferred.transcript
    assert len(result.decisions) == 1

    near = ClipCandidate(
        start=10.1,
        end=29.9,
        transcript="Why does the result change? Because the measured input doubled.",
    )
    near_result = rank_candidates([preferred, near], threshold=0, maximum=10)
    assert len(near_result.candidates) == 1


def test_nested_duplicate_is_suppressed_but_distinct_partial_overlap_is_preserved() -> None:
    long = ClipCandidate(
        start=0,
        end=60,
        transcript="The team began with careful planning and measured the first result. "
        "Later the second experiment revealed a different cause and a safer solution.",
    )
    nested = ClipCandidate(
        start=15,
        end=40,
        transcript="The second experiment revealed a different cause and a safer solution.",
    )
    partial = ClipCandidate(
        start=35,
        end=65,
        transcript="What changed after launch? A customer explained the unexpected failure.",
    )
    result = rank_candidates([long, nested, partial], threshold=0, maximum=10)
    assert len(result.candidates) == 2
    assert any(candidate.transcript == partial.transcript for candidate in result.candidates)
    assert len(result.decisions) == 1
    assert result.decisions[0].reason == "nested range with transcript containment"


def test_dependent_opening_reduces_hook_and_standalone_scores() -> None:
    dependent = evaluate_candidate(
        ClipCandidate(start=0, end=25, transcript="Because that number changed after launch.")
    )
    self_contained = evaluate_candidate(
        ClipCandidate(start=0, end=25, transcript="The number changed after launch.")
    )
    assert dependent.signals["hook"] < self_contained.signals["hook"]
    assert dependent.signals["standalone_context"] < self_contained.signals["standalone_context"]
    assert dependent.score_version == "transcript-heuristics-v5"


def test_weak_terminal_punctuation_penalizes_possible_cutoffs() -> None:
    complete = evaluate_candidate(
        ClipCandidate(start=0, end=30, transcript="This is a 2024 number.")
    )
    cutoff = evaluate_candidate(ClipCandidate(start=0, end=30, transcript="This is a 2024 number,"))
    assert cutoff.signals["completeness"] < complete.signals["completeness"]
    assert cutoff.signals["ending"] == 0.05
    assert cutoff.score < complete.score
    assert any("possible cutoff" in item for item in cutoff.diagnostics)
    assert "caps this signal at 0.30" in cutoff.signal_explanations["completeness"]
    assert "caps this signal at 0.05" in cutoff.signal_explanations["ending"]
    assert cutoff.score_version == "transcript-heuristics-v5"


def test_rank_threshold_and_deduplication_thresholds_are_validated() -> None:
    candidate = ClipCandidate(start=0, end=10, transcript="A useful explanation ends here.")
    with pytest.raises(ValueError, match="threshold"):
        rank_candidates([candidate], threshold=0, maximum=0)
    with pytest.raises(ValueError, match="Deduplication"):
        rank_candidates([candidate], threshold=0, maximum=1, overlap_threshold=0.1)


def test_candidates_below_quality_threshold_are_not_returned() -> None:
    candidate = ClipCandidate(start=0, end=10, transcript="")
    result = rank_candidates([candidate], threshold=0.65, maximum=10)
    assert result.candidates == []
    assert result.below_threshold == 1
