"""Validate aligned words and adapt them to ClipsAI or local topic segmentation."""

import asyncio
import importlib
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from clipforge.discovery.base import ClipCandidate, DiscoveryOutput

logger = logging.getLogger(__name__)
SCORE_VERSION = "transcript-heuristics-v3"
_SENTENCE_END = re.compile(r"[.!?।॥][\"')\]]*$")
_NO_SPACE_BEFORE = set(",.!?;:%)]}'\"")
_SUPPORTED_CLIPSAI_LANGUAGES = {"en", "eng"}
_MAX_SMALL_OVERLAP = 0.04
_MAX_BOUNDARY_DRIFT = 3.0


class TranscriptValidationError(ValueError):
    """The aligned transcript cannot be used safely for time-based discovery."""


@dataclass(frozen=True)
class TranscriptValidation:
    words: list[dict[str, Any]]
    warnings: list[str]


def _join_words(words: list[dict[str, Any]]) -> str:
    text = ""
    for word in words:
        token = word["text"]
        if text and token[:1] not in _NO_SPACE_BEFORE:
            text += " "
        text += token
    return text


def validate_transcript(
    words: list[dict[str, Any]] | None,
    *,
    source_duration: float,
    language: str | None,
) -> TranscriptValidation:
    """Preserve a safe aligned view; reject ambiguous chronology and severe corruption."""
    if not isinstance(words, list) or not words:
        raise TranscriptValidationError("Transcript is missing word-level timestamps")
    if not math.isfinite(source_duration) or source_duration <= 0:
        raise TranscriptValidationError("Source duration is invalid")

    warnings: list[str] = []
    usable: list[dict[str, Any]] = []
    invalid_count = 0
    confidence_missing = False
    previous_start = -1.0

    for index, item in enumerate(words):
        if not isinstance(item, dict):
            invalid_count += 1
            warnings.append(f"word_{index}: entry is not an object and was skipped")
            continue
        text = str(item.get("text", "")).strip()
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            invalid_count += 1
            warnings.append(f"word_{index}: missing or invalid timestamps and was skipped")
            continue
        if not text or not math.isfinite(start) or not math.isfinite(end):
            invalid_count += 1
            warnings.append(f"word_{index}: empty text or non-finite timestamp and was skipped")
            continue
        if start < 0 or end <= start:
            invalid_count += 1
            warnings.append(f"word_{index}: invalid timestamp range and was skipped")
            continue
        if start < previous_start:
            raise TranscriptValidationError(f"Word timestamps are out of order at word {index}")
        if start >= source_duration:
            invalid_count += 1
            warnings.append(f"word_{index}: starts beyond source duration and was skipped")
            continue
        if end > source_duration:
            if end - source_duration <= _MAX_SMALL_OVERLAP:
                end = source_duration
                warnings.append(f"word_{index}: end clamped to source duration (<=40 ms)")
            else:
                invalid_count += 1
                warnings.append(f"word_{index}: ends beyond source duration and was skipped")
                continue

        cleaned: dict[str, Any] = {"text": text, "start": start, "end": end}
        if item.get("speaker_id") is not None:
            cleaned["speaker_id"] = str(item["speaker_id"])
        confidence = item.get("confidence", item.get("score"))
        if confidence is None:
            confidence_missing = True
        else:
            try:
                numeric_confidence = float(confidence)
            except (TypeError, ValueError):
                confidence_missing = True
            else:
                if math.isfinite(numeric_confidence) and 0 <= numeric_confidence <= 1:
                    cleaned["confidence"] = numeric_confidence
                else:
                    confidence_missing = True
        usable.append(cleaned)
        previous_start = start

    if not usable:
        raise TranscriptValidationError("Transcript contains no valid word-level timestamps")
    if invalid_count / len(words) > 0.10:
        raise TranscriptValidationError(
            f"Transcript has too many invalid words ({invalid_count}/{len(words)}); "
            "refusing discovery"
        )

    for previous, current in zip(usable, usable[1:], strict=False):
        overlap = previous["end"] - current["start"]
        if overlap > 0:
            if overlap <= _MAX_SMALL_OVERLAP:
                if current["start"] <= 0 or current["start"] <= previous["start"]:
                    raise TranscriptValidationError("Small-overlap correction would erase a word")
                previous["end"] = current["start"]
                warnings.append("A word overlap of at most 40 ms was trimmed at the boundary")
            else:
                raise TranscriptValidationError(
                    f"Word timings overlap by {overlap:.3f}s; refusing ambiguous discovery"
                )

    text = _join_words(usable)
    if text and not re.search(r"[.!?]", text):
        warnings.append("Transcript has no sentence punctuation; pause boundaries will be used")
    normalized = [
        word.casefold().strip(".,!?;:()[]{}\"'") for word in (item["text"] for item in usable)
    ]
    if any(left and left == right for left, right in zip(normalized, normalized[1:], strict=False)):
        warnings.append("Repeated adjacent words were retained as transcribed")
    if confidence_missing:
        warnings.append("Word confidence is missing; ranking does not use ASR confidence")
    warnings.append("Segment-level comparison is unavailable; Phase 3 persists aligned words only")
    if (language or "").casefold() not in _SUPPORTED_CLIPSAI_LANGUAGES:
        warnings.append(
            "ClipsAI topic segmentation and English lexical cues are disabled for this language"
        )
    return TranscriptValidation(words=usable, warnings=list(dict.fromkeys(warnings)))


def validate_words(
    words: list[dict[str, Any]], duration: float | None = None
) -> list[dict[str, Any]]:
    """Compatibility wrapper retained for callers that only need the normalized words."""
    if duration is None:
        duration = max((float(item.get("end", 0)) for item in words), default=0.0)
    return validate_transcript(words, source_duration=duration, language="en").words


def _sentence_ranges(words: list[dict[str, Any]]) -> list[tuple[int, int]]:
    """Return utterance ranges at punctuation or a meaningful pause, not every breath."""
    ranges: list[tuple[int, int]] = []
    begin = 0
    for index, word in enumerate(words):
        gap = words[index + 1]["start"] - word["end"] if index + 1 < len(words) else 0.0
        pause = index + 1 < len(words) and gap >= 1.0
        hard_silence = index + 1 < len(words) and gap >= 2.5
        if _SENTENCE_END.search(word["text"]) or pause or hard_silence or index == len(words) - 1:
            ranges.append((begin, index + 1))
            begin = index + 1
    return ranges


def _refine_boundary(
    start: float,
    end: float,
    words: list[dict[str, Any]],
    *,
    source_duration: float,
    minimum: float,
    maximum: float,
) -> tuple[float, float, list[str]] | None:
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
        return None
    if start >= source_duration or end > source_duration + _MAX_SMALL_OVERLAP:
        return None
    end = min(end, source_duration)

    first = next((i for i, word in enumerate(words) if word["end"] > start), None)
    if first is None:
        return None
    last = next((i for i in range(len(words) - 1, -1, -1) if words[i]["start"] < end), None)
    if last is None or last < first:
        return None

    aligned_start, aligned_end = words[first]["start"], words[last]["end"]
    diagnostics = ["Candidate edges aligned to complete word timings"]
    if aligned_end - aligned_start < minimum or aligned_end - aligned_start > maximum:
        return None

    ranges = _sentence_ranges(words)
    start_options = [
        words[a]["start"]
        for a, _ in ranges
        if a <= first and words[first]["start"] - words[a]["start"] <= _MAX_BOUNDARY_DRIFT
    ]
    end_options = [
        words[b - 1]["end"]
        for a, b in ranges
        if b - 1 >= last and words[b - 1]["end"] - words[last]["end"] <= _MAX_BOUNDARY_DRIFT
    ]
    refined_start = max(start_options) if start_options else aligned_start
    refined_end = min(end_options) if end_options else aligned_end
    if refined_start != aligned_start or refined_end != aligned_end:
        diagnostics.append("Nearest sentence or meaningful-pause boundaries considered")

    if refined_end - refined_start < minimum or refined_end - refined_start > maximum:
        diagnostics.append(
            "Sentence refinement violated duration limits; retained word-aligned range"
        )
        return aligned_start, aligned_end, diagnostics
    if refined_end - refined_start > 0 and refined_start >= 0 and refined_end <= source_duration:
        return refined_start, refined_end, diagnostics
    return aligned_start, aligned_end, diagnostics


def _local_candidates(
    words: list[dict[str, Any]],
    *,
    minimum: int,
    maximum: int,
    target: int,
    duration: float,
    language: str | None,
) -> tuple[list[ClipCandidate], int, dict[str, int], list[dict[str, object]]]:
    ranges = _sentence_ranges(words)
    rejection_counts: Counter[str] = Counter()
    candidates: list[ClipCandidate] = []
    rejection_details: list[dict[str, object]] = []
    considered = 0
    if words[-1]["end"] - words[0]["start"] < minimum:
        return [], 0, {"speech_shorter_than_minimum": 1}, rejection_details

    stride = max(1, (len(ranges) + 79) // 80)
    for range_index in range(0, len(ranges), stride):
        first_word = ranges[range_index][0]
        start = words[first_word]["start"]
        possible: list[tuple[int, float]] = []
        last_reachable: tuple[int, float, int] | None = None
        stop_reason = "transcript_end"
        blocking_pause: float | None = None
        for later_index in range(range_index, len(ranges)):
            last_word = ranges[later_index][1] - 1
            end = words[last_word]["end"]
            span = end - start
            if span > maximum + _MAX_BOUNDARY_DRIFT:
                stop_reason = "maximum_duration"
                break
            if later_index > range_index:
                preceding_end = words[ranges[later_index - 1][1] - 1]["end"]
                if words[ranges[later_index][0]]["start"] - preceding_end >= 2.5:
                    stop_reason = "long_pause"
                    blocking_pause = words[ranges[later_index][0]]["start"] - preceding_end
                    break
            last_reachable = (last_word, span, later_index)
            if span >= minimum:
                possible.append((last_word, span))
        if not possible:
            rejection_counts["no_complete_range_within_duration"] += 1
            if last_reachable is not None:
                last_word, span, last_group = last_reachable
                part = words[first_word : last_word + 1]
                internal_pauses = [
                    max(0.0, part[index + 1]["start"] - part[index]["end"])
                    for index in range(len(part) - 1)
                ]
                rejection_details.append(
                    {
                        "start_seconds": round(start, 3),
                        "end_seconds": round(words[last_word]["end"], 3),
                        "duration_seconds": round(span, 3),
                        "word_count": len(part),
                        "language": language,
                        "group_boundaries": [
                            {
                                "start_seconds": round(words[a]["start"], 3),
                                "end_seconds": round(words[b - 1]["end"], 3),
                            }
                            for a, b in ranges[range_index : last_group + 1]
                        ],
                        "longest_internal_pause_seconds": round(max(internal_pauses, default=0), 3),
                        "blocking_pause_seconds": (
                            round(blocking_pause, 3) if blocking_pause is not None else None
                        ),
                        "rejection_reason": "no_complete_range_within_duration",
                        "stop_reason": stop_reason,
                        "duration_constraints": {"minimum": minimum, "maximum": maximum},
                    }
                )
            continue

        # Offer at most a target-length choice and a materially different alternative.
        chosen = sorted(possible, key=lambda item: (abs(item[1] - target), item[1]))
        selected = [chosen[0]]
        alternative = next((item for item in chosen[1:] if abs(item[1] - chosen[0][1]) >= 12), None)
        if alternative:
            selected.append(alternative)
        for last_word, _span in selected:
            considered += 1
            end = words[last_word]["end"]
            if end - start > maximum:
                rejection_counts["maximum_duration"] += 1
                continue
            part = words[first_word : last_word + 1]
            text = _join_words(part)
            if not text.strip():
                rejection_counts["empty_text"] += 1
                continue
            if part[-1]["text"].casefold().strip(".,!?;:") in {
                "and",
                "or",
                "but",
                "because",
                "to",
                "with",
                "of",
                "for",
                "if",
                "when",
            }:
                rejection_counts["incomplete_ending"] += 1
                continue
            if end > duration:
                rejection_counts["source_duration"] += 1
                continue
            candidates.append(
                ClipCandidate(
                    start=start,
                    end=end,
                    original_start=start,
                    original_end=end,
                    transcript=text,
                    source="local-transcript",
                    diagnostics=["Boundary selected from sentence and >=1s pause units"],
                )
            )
    return candidates, considered, dict(rejection_counts), rejection_details


class ClipsAIFinder:
    """Use optional ClipsAI TextTiling; fall back to bounded local sentence ranges."""

    async def find_candidates(
        self,
        words: list[dict[str, Any]],
        *,
        minimum_duration: int,
        maximum_duration: int,
        target_duration: int = 38,
        source_duration: float | None = None,
        language: str | None = None,
    ) -> DiscoveryOutput:
        duration = source_duration or max(word["end"] for word in words)
        valid = validate_transcript(words, source_duration=duration, language=language).words
        provider = "clipsai-texttiling"
        warnings: list[str] = []
        rejected: dict[str, int] = {}
        rejection_details: list[dict[str, object]] = []
        try:
            if (language or "").casefold() not in _SUPPORTED_CLIPSAI_LANGUAGES:
                raise RuntimeError("ClipsAI TextTiling is only enabled for English transcripts")
            raw = await asyncio.to_thread(
                self._find_with_clipsai, valid, minimum_duration, maximum_duration, language
            )
        except Exception as error:  # Optional package/model stack is platform-specific.
            logger.warning("ClipsAI unavailable; using local discovery: %s", error)
            warnings.append(f"ClipsAI unavailable: {type(error).__name__}")
            raw, considered, rejected, rejection_details = _local_candidates(
                valid,
                minimum=minimum_duration,
                maximum=maximum_duration,
                target=target_duration,
                duration=duration,
                language=language,
            )
            raw_count = considered
            provider = "local-transcript"
        else:
            raw_count = len(raw)
            raw = [
                ClipCandidate(
                    start=float(item.start_time),
                    end=float(item.end_time),
                    original_start=float(item.start_time),
                    original_end=float(item.end_time),
                    transcript="",
                    source="clipsai-texttiling",
                )
                for item in raw
            ]

        refined: list[ClipCandidate] = []
        for candidate in raw:
            result = _refine_boundary(
                candidate.start,
                candidate.end,
                valid,
                source_duration=duration,
                minimum=minimum_duration,
                maximum=maximum_duration,
            )
            if result is None:
                rejected["unsafe_or_out_of_bounds"] = rejected.get("unsafe_or_out_of_bounds", 0) + 1
                continue
            start, end, diagnostics = result
            text_words = [word for word in valid if word["start"] >= start and word["end"] <= end]
            if not text_words:
                rejected["no_complete_words"] = rejected.get("no_complete_words", 0) + 1
                continue
            refined.append(
                candidate.model_copy(
                    update={
                        "start": start,
                        "end": end,
                        "original_start": candidate.original_start
                        if candidate.original_start is not None
                        else candidate.start,
                        "original_end": candidate.original_end
                        if candidate.original_end is not None
                        else candidate.end,
                        "transcript": _join_words(text_words),
                        "diagnostics": [*candidate.diagnostics, *diagnostics],
                    }
                )
            )
        if not refined:
            warnings.append("No safe candidate ranges met the configured duration limits")
        return DiscoveryOutput(
            candidates=refined,
            raw_candidate_count=raw_count,
            refined_candidate_count=len(refined),
            rejected_reasons=rejected,
            rejection_details=rejection_details,
            warnings=warnings,
            provider=provider,
        )

    @staticmethod
    def _find_with_clipsai(
        words: list[dict[str, Any]], minimum: int, maximum: int, language: str | None
    ) -> list[Any]:
        module = importlib.import_module("clipsai")
        finder_type = module.ClipFinder
        transcription_module = importlib.import_module("clipsai.transcribe.transcription")
        transcription_type = transcription_module.Transcription
        chars: list[dict[str, Any]] = []
        for index, word in enumerate(words):
            text, start, end = word["text"], word["start"], word["end"]
            if index and text[:1] not in _NO_SPACE_BEFORE:
                chars.append({"char": " ", "start_time": None, "end_time": None, "speaker": None})
            for offset, char in enumerate(text):
                char_start = start + (end - start) * offset / max(len(text), 1)
                char_end = start + (end - start) * (offset + 1) / max(len(text), 1)
                chars.append(
                    {"char": char, "start_time": char_start, "end_time": char_end, "speaker": None}
                )
        transcript = transcription_type(
            {
                "source_software": "ClipForge WhisperX",
                "time_created": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f"),
                "language": language or "en",
                "num_speakers": None,
                "char_info": chars,
            }
        )
        finder = finder_type(min_clip_duration=minimum, max_clip_duration=maximum)
        return finder.find_clips(transcription=transcript)
