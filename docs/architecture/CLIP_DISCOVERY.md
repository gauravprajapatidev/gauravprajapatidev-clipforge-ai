# Clip discovery and ranking

Phase 4 takes the persisted WhisperX word timings and produces reviewable candidate ranges. It does not render video. Discovery is local-first; ClipsAI 0.2.1 is an optional worker extra and is not installed in the validated Phase 3 transcriber environment.

## Transcript validation

The worker preserves the canonical aligned word list in `transcripts.words_json`. A separate candidate input view drops malformed isolated words (up to 10%), rejects missing/empty transcripts, invalid source duration, chronology regressions, substantial word overlap, or a transcript with no usable words, and clamps only an end overrun of at most 40 ms. A small adjacent-word overlap of at most 40 ms is trimmed only when this preserves both words. Missing confidence, punctuation, repeated words, unsupported ClipsAI language, and unavailable segment-level comparison are recorded as warnings. The validator never synthesizes word timings.

## Candidate discovery and boundary refinement

When optional ClipsAI imports and runs, its `ClipFinder` receives a character-level projection of the existing aligned words. Otherwise the local fallback groups words at sentence punctuation and pauses of at least one second; a silence of 2.5 seconds ends a range. It searches bounded spans around the target duration, caps sampled starts at 80, offers at most two materially different ranges per start, and rejects spans below/above duration limits or ending in a likely incomplete connector. Very long silence is not bridged.

Refinement maps provider timestamps to complete words. It may move to the nearest sentence/pause boundary within three seconds if the configured duration still holds; otherwise it retains the complete-word range and records why. It rejects negative, non-finite, out-of-source, too-short, and too-long ranges. Both provider/original and refined timestamps are persisted.

## Six scoring signals

Every signal is normalized to `[0, 1]`; configured weights are finite, non-negative, and must sum to 1.0. The default weighted sum is deterministic and is stored with `transcript-heuristics-v5` plus per-signal explanations. Version 3 corrected language-specific explanations. Version 4 adds dependent-opening penalties. Version 5 caps completeness at 0.30 and ending at 0.05 for weak terminal punctuation (comma, colon, semicolon, dash, or ellipsis), which can indicate a cutoff. Weights remain unchanged. Historical candidates retain their persisted score and version until rediscovered.

| Signal | Weight | Inputs and calculation | Missing data and limitation |
| --- | ---: | --- | --- |
| Hook | 0.20 | English opening cue adds 0.35 and an opening question adds 0.20 to a 0.45 baseline. A dependent opening reference (for example “because”, “this”, “that”, “it”, “they”) removes the cue credit and subtracts 0.25, with a 0.10 floor. | Empty text is zero; non-English neutral 0.5. Lexical pattern only; no engagement prediction. |
| Completeness | 0.20 | 0.15 baseline, up to 0.45 for word count (10-word normalization), 0.40 for terminal punctuation; weak terminal punctuation caps the signal at 0.30, and a connector in the English list is 0.10. | Empty text is zero. The English connector list and punctuation cannot prove a complete thought, especially for other languages. |
| Information value | 0.20 | English: 0.20 baseline, 0.60 lexical diversity among non-stop words, 0.20 English explanation cue. Other languages: 0.20 baseline plus 0.80 diversity. | Empty text is zero. The stop-word list is English; neither branch assesses factuality or usefulness. |
| Intensity | 0.15 | English: 0.25 baseline, 0.55 speech-rate proxy normalized at 180 words/minute, 0.20 for `!`. Other languages: 0.25 baseline plus 0.75 speech-rate proxy. | Empty text is zero. This is not emotion, emphasis, or audience response. |
| Standalone context | 0.15 | Non-stop content-word count normalized at 35 words, minus 0.30 for a dependent English opening reference. | Empty text is zero. The stop-word list is English; this does not understand surrounding video or references. |
| Ending | 0.10 | 0.20 baseline, 0.55 terminal punctuation, 0.25 English closure cue (English only); weak terminal punctuation caps the signal at 0.05. | Empty text is zero; punctuation and an English closure cue cannot prove a natural ending. |

All six inputs are required by the weighted scorer; absent signals are errors rather than silent positive credit. These are transparent transcript heuristics, not optional AI assessments, viral scores, or semantic quality guarantees.

## Overlap and duplicate removal

Candidates are ordered by score, then start/end/text for stable ties. Candidates below the configured quality threshold are omitted, and the number omitted is recorded. A candidate is a duplicate when timestamps are within 50 ms at both ends, when the intersection divided by the shorter candidate duration meets the configured threshold (default 0.85) **and** normalized transcript similarity meets its configured threshold (default 0.88), or when it is a substantially shorter, fully contained range whose transcript is substantially present in the longer transcript. The nested rule requires at least 98% temporal coverage, a duration ratio no greater than 0.80, and at least 80% shorter-transcript token containment. Similarity for other overlaps combines token sequence ratio (0.65) and token Jaccard (0.35). Shared time alone or generic shared phrases do not remove alternatives. The higher-ranked candidate remains; decisions preserve both fingerprints, overlap, similarity, and reason. The result is capped at the configured maximum.

## Persistence and review

Candidates are unique per job/fingerprint. A repeated discovery updates candidate analysis fields while preserving the user's `KEEP`/`DISCARD` state. The API lists candidates by score or start time, accepts status filtering and bounded pagination, checks optional project/job binding, and only permits a pending review to transition once to `KEEP` or `DISCARD` (idempotent repeat of the same choice is accepted). SQLite constraints enforce valid bounds, scores, and status; SQLite triggers ensure candidate job/source/project ownership. Alembic `0006_candidate_ownership` adds the triggers to existing databases.

## Known limitations

- Discovery and scoring use transcript words only; there is no visual/audio event, speaker, emotion, factuality, or story-context analysis.
- Aligned word persistence does not retain WhisperX segment boundaries, so segment/word disagreement cannot be independently checked.
- A 2026-12-18 real-media run evaluated an educational course, a conversation, and a monologue. The first two yielded ten final candidates each; the monologue yielded none because no discovered range met duration limits. Manual transcript/timing review found high-scoring context-dependent and nested candidates that deduplication retained. This evidence is partial: the monologue recall gap, language coverage, and audio-playback review remain open.
- ClipsAI import/runtime, Windows compatibility, model cache behavior, and download behavior are unverified; keep its extra isolated and optional.
- The worker does not check for a previously persisted valid transcript before processing; every claimed job extracts audio and transcribes again, including retries. Transcript and candidate writes occur after discovery/ranking, so a failed run does not replace existing persisted transcript/candidate data. Transcript reuse is not implemented or acceptance-verified.
- SQLite and the lock file support one persistent worker process; this is a local single-user design.

## Phase 4.1 follow-up

On 2026-12-18 the exact persisted Hindi transcript was replayed with the default 20–60-second bounds. All 30 sampled starts ended at a ≥2.5-second pause or transcript end before reaching 20 seconds; the longest pre-pause span was 19.516 seconds. The minimum was not lowered and pauses were not bridged without audio review. Rejection diagnostics now include each proposed range, word count, language, sentence/pause group boundaries, longest internal pause, blocking pause, stop reason, and duration limits. Devanagari `।` and `॥` are recognized as sentence endings alongside `.?!`.

Scoring metadata is `transcript-heuristics-v5`. English dependent openings reduce hook and standalone-context signals, and weak terminal punctuation lowers completeness and ending. These remain transcript heuristics; they cannot assess visual references, prosody, or complete semantic context. A complete v5 replay on the exact persisted transcripts kept English raw/refined counts at 149/148 and 144/141, returned ten ranked candidates per English recording, and suppressed three education and five conversation nested ranges. Fresh v5 persistent-worker jobs also completed on all three recordings, persisted 10/10/0 candidates, and left historical v3 rows unchanged. Hindi again returned no candidates (30 rejected starts; longest reachable pre-pause span 19.516 seconds). The ID-validated listening kit has 20 English candidate excerpts and 30 Hindi rejected-window excerpts; audio labels and the Hindi duration/pause decision remain open pending human review. Details, measurements, and blockers are in [Phase 4.1 quality validation](../operations/PHASE4_1_QUALITY_VALIDATION.md).
