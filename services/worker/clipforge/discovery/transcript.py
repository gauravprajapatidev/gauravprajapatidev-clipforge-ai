"""Transcript validation, ClipsAI adaptation, and local boundary fallback."""

import asyncio
import importlib
import logging
import math
import re
from datetime import UTC, datetime
from typing import Any

from clipforge.discovery.base import ClipCandidate

logger = logging.getLogger(__name__)
_SENTENCE_END = re.compile(r"[.!?][\"')\]]*$")
_NO_SPACE_BEFORE = set(",.!?;:%)]}'\"")


def _join_words(words: list[dict[str, Any]]) -> str:
    text = ""
    for word in words:
        token = word["text"]
        if text and token[:1] not in _NO_SPACE_BEFORE:
            text += " "
        text += token
    return text


def validate_words(words: list[dict[str, Any]], duration: float | None = None) -> list[dict[str, Any]]:
    """Keep valid word timings in order and reject unusable transcripts."""
    valid: list[dict[str, Any]] = []
    previous_start = -1.0
    for item in words:
        text = str(item.get("text", "")).strip()
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if not text or not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start or start < previous_start:
            continue
        if duration is not None and start >= duration:
            continue
        valid.append({"text": text, "start": start, "end": min(end, duration) if duration else end})
        previous_start = start
    if not valid:
        raise ValueError("Transcript has no valid word-level timestamps; clip discovery cannot continue")
    return valid


def _sentence_ranges(words: list[dict[str, Any]]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    begin = 0
    for index, word in enumerate(words):
        pause = index + 1 < len(words) and words[index + 1]["start"] - word["end"] >= 0.65
        if _SENTENCE_END.search(word["text"]) or pause or index == len(words) - 1:
            ranges.append((begin, index + 1))
            begin = index + 1
    return ranges


def _local_candidates(words: list[dict[str, Any]], minimum: int, maximum: int) -> list[ClipCandidate]:
    """Use sentence and pause boundaries to form useful, speech-complete ranges."""
    sentences = _sentence_ranges(words)
    found: list[ClipCandidate] = []
    stride = max(1, (len(sentences) + 99) // 100)
    for first in range(0, len(sentences), stride):
        start_index = sentences[first][0]
        for last in range(first, len(sentences)):
            end_index = sentences[last][1]
            start, end = words[start_index]["start"], words[end_index - 1]["end"]
            length = end - start
            if length > maximum:
                break
            if length < minimum:
                continue
            part = words[start_index:end_index]
            found.append(ClipCandidate(
                start=start, end=end,
                transcript=_join_words(part),
                source="local-transcript",
            ))
    return found


class ClipsAIFinder:
    """Use ClipsAI TextTiling when installed; retain a local fallback on incompatibility."""

    async def find_candidates(
        self, words: list[dict[str, Any]], *, minimum_duration: int, maximum_duration: int, language: str | None = None
    ) -> list[ClipCandidate]:
        valid = validate_words(words)
        try:
            clips = await asyncio.to_thread(self._find_with_clipsai, valid, minimum_duration, maximum_duration, language)
            if clips:
                return self._refine(clips, valid, minimum_duration, maximum_duration)
        except Exception as error:  # Optional dependency and its model stack vary by platform.
            logger.warning("ClipsAI unavailable for this transcript; using local boundaries: %s", error)
        return _local_candidates(valid, minimum_duration, maximum_duration)

    @staticmethod
    def _find_with_clipsai(words: list[dict[str, Any]], minimum: int, maximum: int, language: str | None) -> list[Any]:
        module = importlib.import_module("clipsai")
        finder_type = getattr(module, "ClipFinder")
        transcription_type = getattr(importlib.import_module("clipsai.transcribe.transcription"), "Transcription")
        # ClipsAI consumes its own WhisperX-shaped char stream. Rebuild this from the
        # already aligned Phase 3 words, avoiding a second transcription pass.
        chars: list[dict[str, Any]] = []
        for index, word in enumerate(words):
            text, start, end = word["text"], word["start"], word["end"]
            if index and text[:1] not in _NO_SPACE_BEFORE:
                chars.append({"char": " ", "start_time": None, "end_time": None, "speaker": None})
            for offset, char in enumerate(text):
                char_start = start + (end - start) * offset / max(len(text), 1)
                char_end = start + (end - start) * (offset + 1) / max(len(text), 1)
                chars.append({"char": char, "start_time": char_start, "end_time": char_end, "speaker": None})
        transcript = transcription_type({
            "source_software": "ClipForge WhisperX",
            "time_created": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f"),
            "language": language or "en",
            "num_speakers": None,
            "char_info": chars,
        })
        finder = finder_type(min_clip_duration=minimum, max_clip_duration=maximum)
        return finder.find_clips(transcription=transcript)

    @staticmethod
    def _refine(clips: list[Any], words: list[dict[str, Any]], minimum: int, maximum: int) -> list[ClipCandidate]:
        result: list[ClipCandidate] = []
        for clip in clips:
            start_time = float(clip.start_time)
            end_time = float(clip.end_time)
            first = min(range(len(words)), key=lambda i: abs(words[i]["start"] - start_time))
            last = min(range(len(words)), key=lambda i: abs(words[i]["end"] - end_time))
            start, end = words[first]["start"], words[last]["end"]
            while end - start > maximum and last > first:
                last -= 1
                end = words[last]["end"]
            if end - start < minimum or last < first:
                continue
            result.append(ClipCandidate(start=start, end=end,
                transcript=_join_words(words[first:last + 1]), source="clipsai-texttiling"))
        return result

