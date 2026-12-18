import asyncio
from types import SimpleNamespace

import pytest
from clipforge.discovery.transcript import (
    ClipsAIFinder,
    TranscriptValidationError,
    _sentence_ranges,
    validate_transcript,
)


def make_words(sentences: list[str], *, pause: float = 0.3) -> list[dict[str, object]]:
    words: list[dict[str, object]] = []
    timestamp = 0.0
    for sentence in sentences:
        tokens = sentence.split()
        for token in tokens:
            words.append(
                {"text": token, "start": timestamp, "end": timestamp + 0.28, "confidence": 0.9}
            )
            timestamp += 0.31
        timestamp += pause
    return words


EDUCATIONAL = [
    "First we define the problem before choosing a useful solution.",
    "For example the measured result changes when the input doubles.",
    "Next compare both values and explain why the difference matters.",
    "The main lesson is to check each assumption with real evidence.",
    "Finally we can summarize the method and repeat it safely.",
    "This process makes difficult decisions easier to understand.",
]

CONVERSATION = [
    "What changed after you started asking better questions?",
    "I stopped guessing and began listening to the whole answer.",
    "That sounds useful because small details can change the decision.",
    "Exactly and the team began sharing examples with each other.",
    "How did that affect the project over the next few months?",
    "We found a simpler plan and finished the work together.",
]

MONOLOGUE = [
    "Today I want to explain how this system developed over time.",
    "At first the team focused on one narrow technical problem.",
    "Later we learned that the surrounding process mattered just as much.",
    "Each new experiment gave us another piece of useful information.",
    "The most important result was a clearer way to make decisions.",
    "We can now describe the complete approach in a few steps.",
    "That experience changed how I prepare for difficult projects.",
]


def test_validation_rejects_missing_or_empty_timed_words() -> None:
    for value in (None, []):
        with pytest.raises(TranscriptValidationError, match="missing word-level"):
            validate_transcript(value, source_duration=30, language="en")


@pytest.mark.parametrize(
    "word",
    [
        {"text": "bad", "start": -1, "end": 1},
        {"text": "bad", "start": 2, "end": 1},
        {"text": "bad", "start": float("nan"), "end": 2},
    ],
)
def test_validation_rejects_transcripts_with_only_invalid_words(word: dict[str, object]) -> None:
    with pytest.raises(TranscriptValidationError):
        validate_transcript([word], source_duration=30, language="en")


def test_validation_rejects_out_of_order_or_ambiguous_overlaps() -> None:
    out_of_order = [
        {"text": "first", "start": 1.0, "end": 1.5},
        {"text": "second", "start": 0.5, "end": 0.9},
    ]
    with pytest.raises(TranscriptValidationError, match="out of order"):
        validate_transcript(out_of_order, source_duration=10, language="en")

    overlap = [
        {"text": "first", "start": 1.0, "end": 1.7},
        {"text": "second", "start": 1.5, "end": 2.0},
    ]
    with pytest.raises(TranscriptValidationError, match="overlap"):
        validate_transcript(overlap, source_duration=10, language="en")


def test_validation_only_trims_small_overlap_and_preserves_warning() -> None:
    words = [
        {"text": "first", "start": 0.0, "end": 0.52, "confidence": 0.8},
        {"text": "word", "start": 0.50, "end": 0.9, "confidence": 0.7},
    ]
    result = validate_transcript(words, source_duration=10, language="en")
    assert result.words[0]["end"] == 0.5
    assert any("overlap" in warning for warning in result.warnings)
    assert words[0]["end"] == 0.52  # Canonical transcript input was not mutated.


def test_validation_skips_small_number_of_bad_words_and_warns_on_missing_quality_data() -> None:
    words = make_words(EDUCATIONAL[:2])
    for word in words:
        word.pop("confidence")
    words.insert(2, {"text": "lost", "start": 5, "end": 4})
    result = validate_transcript(words, source_duration=30, language="en")
    assert len(result.words) == len(words) - 1
    assert any("confidence is missing" in warning for warning in result.warnings)
    assert any("skipped" in warning for warning in result.warnings)
    assert any(
        "segment-level comparison is unavailable" in warning.casefold()
        for warning in result.warnings
    )


def test_validation_handles_source_edge_and_unsupported_language() -> None:
    words = [
        {"text": "hola", "start": 0.0, "end": 0.2},
        {"text": "mundo.", "start": 0.21, "end": 1.02},
    ]
    result = validate_transcript(words, source_duration=1.0, language="es")
    assert result.words[-1]["end"] == 1.0
    assert any("ClipsAI" in warning for warning in result.warnings)
    with pytest.raises(TranscriptValidationError, match="too many invalid"):
        validate_transcript(words, source_duration=0.5, language="es")


def test_hindi_danda_and_double_danda_mark_sentence_boundaries() -> None:
    words = [
        {"text": "पहला।", "start": 0.0, "end": 0.5},
        {"text": "दूसरा", "start": 0.6, "end": 1.0},
        {"text": "वाक्य॥", "start": 1.1, "end": 1.6},
    ]

    assert _sentence_ranges(words) == [(0, 1), (1, 3)]


@pytest.mark.parametrize("sentences", [EDUCATIONAL, CONVERSATION, MONOLOGUE])
def test_local_discovery_returns_bounded_complete_ranges_for_speech_types(
    sentences: list[str],
) -> None:
    words = make_words(sentences, pause=0.4)

    def use_local(*_args, **_kwargs):
        raise ImportError("ClipsAI not installed")

    finder = ClipsAIFinder()
    finder._find_with_clipsai = use_local  # type: ignore[method-assign]
    result = asyncio.run(
        finder.find_candidates(
            words,
            minimum_duration=4,
            maximum_duration=20,
            target_duration=10,
            source_duration=40,
            language="en",
        )
    )
    assert result.provider == "local-transcript"
    assert result.candidates
    assert all(4 <= candidate.duration <= 20 for candidate in result.candidates)
    assert all(candidate.start >= 0 and candidate.end <= 40 for candidate in result.candidates)
    assert result.raw_candidate_count <= 160


def test_short_speech_and_long_silence_do_not_create_ranges_across_silence() -> None:
    words = make_words(["This is one short statement."], pause=0)
    finder = ClipsAIFinder()
    finder._find_with_clipsai = lambda *_args, **_kwargs: (_ for _ in ()).throw(ImportError())  # type: ignore[method-assign]
    short = asyncio.run(
        finder.find_candidates(
            words, minimum_duration=20, maximum_duration=60, source_duration=90, language="en"
        )
    )
    assert not short.candidates
    assert short.rejected_reasons["speech_shorter_than_minimum"] == 1

    separated = make_words(EDUCATIONAL[:2], pause=10)
    separated_result = asyncio.run(
        finder.find_candidates(
            separated,
            minimum_duration=5,
            maximum_duration=30,
            target_duration=10,
            source_duration=60,
            language="en",
        )
    )
    assert all(candidate.duration < 20 for candidate in separated_result.candidates)


def test_hindi_zero_candidate_diagnostics_capture_every_pause_fragmented_start() -> None:
    # Timing-only shape reproduced from the original aligned Hindi run: 812 words,
    # 30 pause/punctuation groups, 276 seconds, and no group-joined span reaches 20s.
    group_word_counts = [
        6,
        75,
        62,
        93,
        23,
        13,
        12,
        12,
        7,
        4,
        9,
        70,
        16,
        19,
        5,
        5,
        9,
        3,
        19,
        11,
        9,
        6,
        12,
        25,
        75,
        85,
        34,
        87,
        3,
        3,
    ]
    group_durations = [
        2.46,
        16.02,
        14.91,
        19.31,
        4.52,
        2.40,
        2.40,
        1.84,
        1.54,
        1.16,
        1.58,
        13.19,
        3.80,
        3.62,
        1.14,
        0.58,
        2.36,
        0.74,
        4.08,
        1.34,
        1.68,
        2.32,
        3.80,
        7.60,
        13.71,
        16.47,
        9.24,
        18.18,
        1.59,
        1.43,
    ]
    inter_group_gaps = [
        14.38,
        5.16,
        7.36,
        7.00,
        0.02,
        0.02,
        4.84,
        0.04,
        0.02,
        0.06,
        0.08,
        6.79,
        0.04,
        0.06,
        0.06,
        0.02,
        0.04,
        0.12,
        0.04,
        10.65,
        0.08,
        0.20,
        0.06,
        5.03,
        14.93,
        11.67,
        2.83,
        8.74,
        0.02,
    ]
    words: list[dict[str, object]] = []
    timestamp = 0.0
    for group_index, (word_count, group_duration) in enumerate(
        zip(group_word_counts, group_durations, strict=True)
    ):
        step = (group_duration - 0.05) / (word_count - 1)
        for word_index in range(word_count):
            token = "कहानी"
            if word_index == word_count - 1:
                token += "।"
            start = timestamp + word_index * step
            words.append({"text": token, "start": start, "end": start + 0.05})
        timestamp += group_duration
        if group_index < len(inter_group_gaps):
            timestamp += inter_group_gaps[group_index]

    finder = ClipsAIFinder()
    finder._find_with_clipsai = lambda *_args: (_ for _ in ()).throw(ImportError())  # type: ignore[method-assign]
    result = asyncio.run(
        finder.find_candidates(
            words,
            minimum_duration=20,
            maximum_duration=60,
            target_duration=38,
            source_duration=276.108,
            language="hi",
        )
    )

    assert not result.candidates
    assert result.rejected_reasons["no_complete_range_within_duration"] == 30
    assert len(result.rejection_details) == 30
    assert all(item["language"] == "hi" for item in result.rejection_details)
    assert all(item["duration_seconds"] < 20 for item in result.rejection_details)
    assert sum(group_word_counts) == 812
    assert max(item["duration_seconds"] for item in result.rejection_details) == pytest.approx(
        19.516, abs=0.1
    )
    assert all(item["blocking_pause_seconds"] >= 2.5 for item in result.rejection_details[:-2])
    assert all(item["blocking_pause_seconds"] is None for item in result.rejection_details[-2:])
    assert all(
        item["duration_constraints"] == {"minimum": 20, "maximum": 60}
        for item in result.rejection_details
    )
    assert any(len(item["group_boundaries"]) > 1 for item in result.rejection_details)


def test_clipsai_adapter_refines_complete_words_and_retains_provider_bounds(monkeypatch) -> None:
    words = make_words(EDUCATIONAL, pause=0.3)
    monkeypatch.setattr(
        ClipsAIFinder,
        "_find_with_clipsai",
        staticmethod(lambda *_args: [SimpleNamespace(start_time=0.13, end_time=8.9)]),
    )
    result = asyncio.run(
        ClipsAIFinder().find_candidates(
            words,
            minimum_duration=4,
            maximum_duration=20,
            target_duration=10,
            source_duration=30,
            language="en",
        )
    )
    assert result.provider == "clipsai-texttiling"
    assert result.candidates
    candidate = result.candidates[0]
    assert candidate.original_start == pytest.approx(0.13)
    assert candidate.original_end == pytest.approx(8.9)
    assert candidate.start == words[0]["start"]
    assert candidate.end <= 30
    assert any("word timings" in item for item in candidate.diagnostics)


def test_refinement_rejects_unsafe_and_overlong_boundaries(monkeypatch) -> None:
    words = make_words(EDUCATIONAL)
    monkeypatch.setattr(
        ClipsAIFinder,
        "_find_with_clipsai",
        staticmethod(
            lambda *_args: [
                SimpleNamespace(start_time=-1, end_time=8),
                SimpleNamespace(start_time=0, end_time=100),
            ]
        ),
    )
    result = asyncio.run(
        ClipsAIFinder().find_candidates(
            words,
            minimum_duration=4,
            maximum_duration=10,
            target_duration=8,
            source_duration=30,
            language="en",
        )
    )
    assert result.refined_candidate_count == 0
    assert result.rejected_reasons["unsafe_or_out_of_bounds"] == 2
