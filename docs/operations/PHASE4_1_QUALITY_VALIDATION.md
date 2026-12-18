# Phase 4.1 quality validation

**Run date:** 2026-12-18 (Asia/Calcutta)  
**Status:** PARTIALLY COMPLETE; actual-audio acceptance BLOCKED.  
**Baseline:** The original findings and counts in [Phase 4 acceptance](PHASE4_ACCEPTANCE.md) remain unchanged. This report records a transcript-only replay of the same persisted inputs after focused ranking and diagnostics changes. No ASR was rerun and no media was replaced.

## Initial diagnosis

- The Hindi source (`gAUpVhftR-g`, job `0ac72c23-9cdd-4b7b-9877-e2232e5a64c9`) has 812 aligned words over 276.108 seconds. Transcript validation succeeded; the worker used local discovery because ClipsAI is English-only in this adapter.
- Defaults were minimum 20 seconds, maximum 60 seconds, target 38 seconds. The fallback starts at sentence/pause groups, joins forward until a pause of 2.5 seconds or longer, and requires a complete range of at least 20 seconds.
- Exact replay produced 30 sampled starts and 30 `no_complete_range_within_duration` rejections. Every reachable window ended before the 20-second minimum; the longest was 19.516 seconds. Each was stopped at a pause of 2.5 seconds or longer or at transcript end. This is a range-assembly/minimum-duration interaction, not a transcription or timestamp-validation failure.
- Lowering the minimum or bridging the pauses would create ranges without evidence that they are suitable standalone clips. The source needs audio review before choosing either behavior. Neither was changed.
- English manual review had 4 POOR and 2 DUPLICATE labels among the ten reviewed persisted candidates. The reviewed clips included dependent openings, unresolved visual references and premature endings. The prior deduper suppressed none because nested alternatives often had lower whole-transcript similarity than 0.88.

## Hindi rejected-window diagnostic

The following is generated from the exact persisted aligned transcript using the new structured diagnostics. Group ranges are start/end seconds for every sentence or pause unit in the proposed window. `Blocking pause` is the next pause of 2.5 seconds or longer; a dash marks transcript end. All rows use language `hi` and duration constraints 20-60 seconds.

| # | Start (s) | End (s) | Duration (s) | Words | Language | Group boundaries (s) | Longest internal pause (s) | Blocking pause (s) | Rejection reason | Constraints |
|---:|---:|---:|---:|---:|:---:|:---|---:|---:|:---|:---:|
| 1 | 0.432 | 2.895 | 2.463 | 6 | hi | 0.432-2.895 | 0.080 | 14.378 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 2 | 17.273 | 33.290 | 16.017 | 75 | hi | 17.273-33.290 | 0.340 | 5.165 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 3 | 38.455 | 53.365 | 14.910 | 62 | hi | 38.455-53.365 | 0.200 | 7.358 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 4 | 60.723 | 80.029 | 19.306 | 93 | hi | 60.723-80.029 | 0.520 | 7.002 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 5 | 87.031 | 96.398 | 9.367 | 48 | hi | 87.031-91.555; 91.575-93.977; 93.997-96.398 | 0.320 | 4.842 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 6 | 91.575 | 96.398 | 4.823 | 25 | hi | 91.575-93.977; 93.997-96.398 | 0.320 | 4.842 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 7 | 93.997 | 96.398 | 2.401 | 12 | hi | 93.997-96.398 | 0.240 | 4.842 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 8 | 101.240 | 120.756 | 19.516 | 102 | hi | 101.240-103.082; 103.122-104.663; 104.683-105.844; 105.904-107.485; 107.565-120.756 | 0.380 | 6.786 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 9 | 103.122 | 120.756 | 17.634 | 90 | hi | 103.122-104.663; 104.683-105.844; 105.904-107.485; 107.565-120.756 | 0.380 | 6.786 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 10 | 104.683 | 120.756 | 16.073 | 83 | hi | 104.683-105.844; 105.904-107.485; 107.565-120.756 | 0.380 | 6.786 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 11 | 105.904 | 120.756 | 14.852 | 79 | hi | 105.904-107.485; 107.565-120.756 | 0.380 | 6.786 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 12 | 107.565 | 120.756 | 13.191 | 70 | hi | 107.565-120.756 | 0.380 | 6.786 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 13 | 127.542 | 145.597 | 18.055 | 87 | hi | 127.542-131.345; 131.385-135.008; 135.068-136.209; 136.269-136.850; 136.870-139.231; 139.271-140.012; 140.132-144.215; 144.255-145.597 | 0.200 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 14 | 131.385 | 145.597 | 14.212 | 71 | hi | 131.385-135.008; 135.068-136.209; 136.269-136.850; 136.870-139.231; 139.271-140.012; 140.132-144.215; 144.255-145.597 | 0.120 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 15 | 135.068 | 145.597 | 10.529 | 52 | hi | 135.068-136.209; 136.269-136.850; 136.870-139.231; 139.271-140.012; 140.132-144.215; 144.255-145.597 | 0.120 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 16 | 136.269 | 145.597 | 9.328 | 47 | hi | 136.269-136.850; 136.870-139.231; 139.271-140.012; 140.132-144.215; 144.255-145.597 | 0.120 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 17 | 136.870 | 145.597 | 8.727 | 42 | hi | 136.870-139.231; 139.271-140.012; 140.132-144.215; 144.255-145.597 | 0.120 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 18 | 139.271 | 145.597 | 6.326 | 33 | hi | 139.271-140.012; 140.132-144.215; 144.255-145.597 | 0.120 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 19 | 140.132 | 145.597 | 5.465 | 30 | hi | 140.132-144.215; 144.255-145.597 | 0.120 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 20 | 144.255 | 145.597 | 1.342 | 11 | hi | 144.255-145.597 | 0.060 | 10.648 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 21 | 156.245 | 171.992 | 15.747 | 52 | hi | 156.245-157.926; 158.006-160.327; 160.527-164.329; 164.389-171.992 | 0.260 | 5.030 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 22 | 158.006 | 171.992 | 13.986 | 43 | hi | 158.006-160.327; 160.527-164.329; 164.389-171.992 | 0.260 | 5.030 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 23 | 160.527 | 171.992 | 11.465 | 37 | hi | 160.527-164.329; 164.389-171.992 | 0.260 | 5.030 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 24 | 164.389 | 171.992 | 7.603 | 25 | hi | 164.389-171.992 | 0.260 | 5.030 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 25 | 177.022 | 190.733 | 13.711 | 75 | hi | 177.022-190.733 | 0.440 | 14.932 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 26 | 205.665 | 222.133 | 16.468 | 85 | hi | 205.665-222.133 | 0.320 | 11.666 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 27 | 233.799 | 243.043 | 9.244 | 34 | hi | 233.799-243.043 | 0.400 | 2.832 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 28 | 245.875 | 264.058 | 18.183 | 87 | hi | 245.875-264.058 | 0.220 | 8.743 | no_complete_range_within_duration (long_pause) | 20-60 s |
| 29 | 272.801 | 275.841 | 3.040 | 6 | hi | 272.801-274.391; 274.412-275.841 | 0.041 | none | no_complete_range_within_duration (transcript_end) | 20-60 s |
| 30 | 274.412 | 275.841 | 1.429 | 3 | hi | 274.412-275.841 | 0.041 | none | no_complete_range_within_duration (transcript_end) | 20-60 s |

## Focused changes

- Hindi/Devanagari danda and double-danda sentence endings are recognized alongside `.?!`. Romanized and punctuation-free text still relies on timing pauses.
- Local discovery now stores each pre-minimum rejected window in job diagnostics, including proposed timestamps, duration, word count, language, internal group boundaries, longest internal pause, blocking pause, stop reason and configured duration limits. The original Hindi run predates this field; its report rows above are a deterministic replay of the preserved transcript.
- English dependent opening references such as "because", "this", "that", and pronouns reduce the hook and standalone-context signals. Scoring metadata is now `transcript-heuristics-v4`; earlier persisted scores remain unchanged.
- A nested range is suppressed when it is temporally contained and its shorter transcript is substantially present in the longer transcript. Similarity of 0.88 continues to govern other overlaps. Distinct partial overlaps remain available.
- No database migration, dependency change, ClipsAI install, transcription change or media rewrite was made.

## Same-transcript replay benchmark

The replay reused the exact persisted word timings. Baseline pipeline is the historical end-to-end job total (includes media work and WhisperX); replay timings cover only discovery and ranking and are not directly comparable to those totals.

| Recording | Words | Baseline raw/refined/final | Replay raw/refined/final | Baseline duplicate suppressions | Replay nested suppressions | Baseline full pipeline (s) | Replay discovery + ranking (s) |
|:---|---:|:---:|:---:|---:|---:|---:|---:|
| Education (en) | 56,121 | 149 / 148 / 10 | 149 / 148 / 10 | 0 | 3 | 460.98 | 4.7265 |
| Conversation (en) | 24,852 | 144 / 141 / 10 | 144 / 141 / 10 | 0 | 5 | 250.11 | 2.7416 |
| Monologue (hi) | 812 | 0 / 0 / 0 | 0 / 0 / 0 | 0 | 0 | 17.90 | 0.0071 |

Replay score spans were 0.8776-0.8902 (education) and 0.8105-0.8755 (conversation); the monologue had no candidate scores. These values still cluster high and do not establish content quality. A rerank of the original persisted ten-candidate pools suppressed one nested education pair and four nested conversation pairs. Reprocessing the full persisted transcript candidate sets suppressed three and five, respectively.

The discovery counts are unchanged for the two English sources. The improvement is fewer redundant ranked selections and more actionable rejection evidence, not increased candidate quantity. The Hindi issue remains unresolved pending listening review.

## Candidate review and audio limitation

The existing reproducible transcript/timing review remains the only review evidence: 2 GOOD, 2 ACCEPTABLE, 4 POOR and 2 DUPLICATE across the original top five from each English recording; no candidates existed for the monologue. No audio playback review was performed in this milestone. The available tool session has no audio playback/listening interface, so cut-ins, prosody, silence acceptability, speaker overlap and whether the Hindi windows are genuinely useful cannot be assessed. No new quality labels are assigned.

As a transcript-only high-score investigation, v4 reranking of the original persisted pool lowered the previously POOR education range 1161.440-1187.430 to 0.7331, but it was not reviewed again. The previously POOR conversation range 4083.824-4114.884 remained at 0.8717 because its malformed company-name transcription and premature comma ending are not detected by the new opening-reference feature. It remains a known high-scoring poor example; the scoring change is partial and not a semantic quality solution.

## Resource measurements

- Replay used persisted transcripts; WhisperX, FFmpeg, media decode and GPU were not run.
- CPU time measured for discovery + ranking: 4.7265 s (education), 2.7416 s (conversation), 0.0071 s (monologue).
- RSS and GPU memory were not measured during replay. Historical intermittent observations remain about 2.9 GiB worker RSS and 4.2 GiB GPU memory; they are not continuous peaks. This report makes no new peak-memory claim.

## Verification

| Check | Result |
|:---|:---|
| Worker discovery and scoring tests | 26 passed |
| Ruff check on changed Python files | Passed |
| Ruff formatting check on changed Python files | Passed |
| Full API suite | 26 passed, 1 upstream Starlette/httpx deprecation warning |
| Full worker suite | 41 passed |
| Ruff check / format check | Passed across all 143 Python files |
| `git diff --check` | Passed; Git printed line-ending advisory messages |
| Frontend lint / typecheck / production build | Passed |
| Frontend E2E | 5 passed |
| `uv run` test invocation | The initial sandboxed invocation tried to fetch `setuptools` and was blocked by network policy; no dependency was installed or lock changed. Full suites then passed with the already-installed project Python, run from each service directory with workspace-local pytest basetemp paths. |
| Full pipeline on three recordings | Not rerun; same persisted transcripts were replayed through discovery/ranking only. |

## Acceptance status

**PARTIALLY COMPLETE.** Regression coverage, rejection diagnosis, bounded ranking updates, deterministic same-transcript comparison, backend tests, frontend checks and E2E tests are complete for this follow-up. Phase 4.1 is not complete because the Hindi content remains at zero candidates, actual audio playback review is outstanding, and the changed rankings have not been reassessed by listening. The three full media jobs and real-media worker restart/cancellation behavior were not rerun for this follow-up. No acceptance checklist item is represented as complete solely from synthetic tests.

## Next work before Phase 5

1. Play and review the Hindi recording and representative old/new English candidates, recording individual labels and boundary observations.
2. Decide from the Hindi audio whether suitable 18-to-20-second clips exist or whether a bounded pause-bridging rule is appropriate; then replay discovery on the same transcript.
3. Rerun the full backend/API, worker restart/cancellation, frontend, migration and E2E suites after those decisions.
4. Measure full-stage timings and continuous worker RSS/GPU memory during an actual-media run.
5. Keep Phase 5 rendering out of this milestone.
