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
- Follow-up v5 lowers completeness to at most 0.30 and ending to at most 0.05 when a transcript ends with a comma, colon, semicolon, dash, or ellipsis. It records a possible-cutoff diagnostic and does not change weights. A focused synthetic regression test verifies the score ordering. Historical scores are unchanged; the stored real-media pool has not been reranked under v5.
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

As a transcript-only high-score investigation, v4 reranking of the original persisted pool lowered the previously POOR education range 1161.440-1187.430 to 0.7331, but it was not reviewed again. The previously POOR conversation range 4083.824-4114.884 remained at 0.8717 under v4. Its stored transcript says "This is a 2024 number." (terminal period), while the historical transcript-only review notes described it as ending at "number,". V5 likewise leaves it at 0.8717 because the transcript has complete terminal punctuation. The missing promised explanation remains a semantic/context issue that this heuristic cannot detect. The later v5 full-pipeline results are recorded below; audio-quality agreement is still pending human listening.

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
| v5 weak-terminal-punctuation score change | Focused scoring suite: 11 passed, including the weak-ending regression. Read-only v5 rescoring and the later full v5 media pipeline are recorded below; the actual known poor conversation example remains 0.8717 because its transcript ends in a period. Human audio agreement remains pending. |
| Current worker/API suites after v5 | Worker: 42 passed. API: 26 passed, one upstream Starlette/httpx deprecation warning. Tests used workspace-local pytest basetemp after the default user-profile temp path was denied by the sandbox. |
| Current changed-file Ruff checks | Ruff check passed; Ruff format check passed for all six changed Python files. |

## Acceptance status

**PARTIALLY COMPLETE.** Regression coverage, rejection diagnosis, bounded ranking updates, deterministic same-transcript comparison, backend tests, frontend checks and E2E tests are complete for this follow-up. Phase 4.1 is not complete because the Hindi content remains at zero candidates, actual audio playback review is outstanding, and the changed rankings have not been reassessed by listening. The three full media jobs and real-media worker restart/cancellation behavior were not rerun for this follow-up. No acceptance checklist item is represented as complete solely from synthetic tests.

## Final acceptance attempt (2026-12-18)

The completed audio-review labels were not present in the repository or database. To make the requested listening review actionable, a kit was generated at `.clipforge-data/media/phase4-review/` from the three local source recordings and persisted transcripts. It contains 20 candidate excerpts and 30 Hindi rejected-window excerpts, with blank audio-label fields. All 20 candidate IDs/timestamps match persisted candidate rows. All 30 Hindi windows match deterministic discovery replay over the persisted transcript; excerpts include the full blocking pause and up to two seconds of following speech where available. SHA-256 and FFprobe duration checks passed for all 50 excerpts. The ten earlier transcript/timing observations remain separately identified in the candidate label CSV and are not treated as audio judgments. Database review state remains `PENDING` for all 20 candidates.

After the user said they could not listen and label the files, two supplemental machine-triage CSVs were generated without filling or changing either human-label CSV. `automated-candidate-triage.csv` flags transcript openings, weak endings, nested time ranges, and mean ASR confidence. `automated-hindi-triage.csv` estimates whether a 20-second span could be reached under a hypothetical three-second maximum word gap. It marks one Hindi window as a bounded-bridge test, nine as shorter-minimum tests based on 15–20 seconds of pre-pause speech, and 20 as no automated decision. These suggestions are heuristics, not audio judgments: for example, the GOOD transcript/timing example beginning “So there is…” is flagged as a context risk. The automated outputs cannot assess natural prosody, semantic completeness, visual context, or whether a pause sounds acceptable. They do not validate v5 independently because they reuse transcript/timing cues. Human label columns remain blank and Phase 4 acceptance remains partial.

The existing label distribution is **GOOD 2, ACCEPTABLE 2, POOR 4, DUPLICATE 2** across the top five from each English recording; there are no monologue candidates. The record set has no separate `INCOMPLETE` or `CONTEXT_DEPENDENT` label values. The notes identify four poor candidates with clear standalone/context concerns: education 1161.440–1187.430 (visual demonstration and promised result not shown); conversation 4083.824–4114.884 (malformed company name and promised explanation not present); conversation 5097.097–5134.704 (dependent “Because”/“that” opening); and education 7706.105–7743.782 (unclear ASR span and unrelated aside). These judgments remain transcript/timing-only.

Scoring v5 was applied without mutating stored rows. Historical candidate scores and `transcript-heuristics-v3` metadata remain intact. On the reviewed POOR ranges, v5 scores are 0.7331 (education 1161.440–1187.430), 0.8717 (conversation 4083.824–4114.884), 0.7068 (conversation 5097.097–5134.704), and 0.7191 (education 7706.105–7743.782). Thus v5 lowers three of four known POOR examples but still ranks the malformed conversation example highly. The known GOOD examples score 0.8755 and 0.8902; the known ACCEPTABLE examples score 0.7108 and 0.8869. The two DUPLICATE examples score 0.7094 and 0.7255. This small, transcript-only set does not justify automatic weight fitting or another scoring change. The generated kit must be filled by a human reviewer before v5 can be accepted against listening judgments.

Complete discovery and v5 ranking replay on the three persisted transcripts, using the unchanged defaults (20–60 seconds, target 38 seconds, score threshold 0.65, at most 10 candidates):

| Recording | Words | Raw / refined / ranked | Nested suppressions | Replay discovery + ranking (s) | Historical v3 full pipeline (s) | Fresh v5 full pipeline (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Education | 56,121 | 149 / 148 / 10 | 3 | 4.6877 | 460.98 | 512.615 |
| Conversation | 24,852 | 144 / 141 / 10 | 5 | 2.3590 | 250.11 | 248.205 |
| Hindi monologue | 812 | 0 / 0 / 0 | 0 | 0.0047 | 17.90 | 228.060 |

Each reported suppression was a fully contained range with transcript containment. The fresh v5 jobs persisted 10, 10, and 0 candidates respectively, all English candidates marked `transcript-heuristics-v5`. The new jobs did not update historical v3 candidate rows. No intersecting pair remained among either English fresh top-ten set; the worker regression `test_nested_duplicate_is_suppressed_but_distinct_partial_overlap_is_preserved` confirms that a distinct partial overlap is retained by the ranking rule. The historical v3 candidate pool had zero duplicate suppressions and remains unchanged. Replay timings cover discovery and ranking only and are not comparable to end-to-end totals.

The new persistent-worker job IDs are education `83097efa-d73f-4d42-9add-35e09423fc31`, conversation `65221a8c-a5ca-465a-a0b6-a45d53a111ee`, and Hindi `da0c2841-d072-431a-9007-4d695988df52`. All three completed with v5 diagnostics. The Hindi job persisted 812 words and again found 30 rejected starts and no candidate. It logged blocked Hugging Face retries for uncached Hindi alignment files, then completed through the available fallback. No network fetch or algorithm change was made. Three earlier attempts after the initial restart failed because `HF_HOME` was not set; those failed jobs remain preserved, and the final jobs succeeded after restarting with the project-local cache configured.

Hindi replay again produced 30 rejected starts, all `no_complete_range_within_duration`; the longest reachable span before a blocking pause or transcript end was 19.516 seconds. No candidate reached the 20-second minimum. This supports investigating a shorter minimum if listening confirms useful complete thoughts under 20 seconds; it does not support bridging pauses without hearing the audio. No duration or pause rule was changed in this pass. The choice among shorter clips, bounded pause bridging, or no algorithm change remains UNDECIDED until a human fills the Hindi labels in the generated kit.

The full regression run passed: API 26 tests, worker 42 tests, Ruff check and formatting (143 files), web lint, typecheck, production build, and 5 E2E tests. The API suite emitted one upstream Starlette/httpx deprecation warning. The idle worker was restarted after confirming there were no active jobs; the fresh jobs above were claimed by the current source worker. A real worker cancellation check moved job `15f089e4-ab2f-4f3c-bda7-eb642ca7ba92` from `RUNNING/ANALYZING` to `CANCELLED`. E2E covered candidate review persistence across reload; API tests cover review/idempotent upsert preservation and worker recovery. Historical v3 candidates and scores were checked after the new runs and remain intact. Candidate rows from fresh English runs persisted as v5; all review states remain pending because no human audio labels have been submitted.

During the full v5 run, the worker Python process reached a sampled working set of 3,372,814,336 bytes (3.14 GiB). Device-wide GPU snapshots reached 2,682 MiB / 6,141 MiB used; `nvidia-smi` listed both the worker and Brave, so this is not an isolated worker VRAM value. Coarse stage timing from job progress timestamps: analysis/probe/full decode/audio extraction reached transcribing progress 35 in 64.1 s (education), 33.7 s (conversation), and 1.8 s (Hindi). Conversation then took about 210.7 s to the discovery transition and 3.8 s through completion. Education's remaining 448.6 s combines transcription and later stages because the intermediate transition was not sampled. Hindi's remaining 226.2 s includes transcription/alignment retries and final discovery/persistence; discovery was too brief to capture separately. The worker does not persist per-stage timers, so these are observed intervals rather than instrumented stage metrics. The Hindi wall time includes blocked model-cache requests; continuous RAM/VRAM peaks were not collected.

**Final status remains PARTIALLY COMPLETE.** The kit is ready, but its audio labels are blank. Audio label-vs-v5 agreement, auditory Hindi window assessment, and an evidence-based duration/pause decision are pending. The complete persistent-worker pipeline now passes for all three recordings under v5. ClipsAI runtime compatibility also remains unverified.

## Next work before Phase 5

1. Play and review the Hindi recording and representative old/new English candidates, recording individual labels and boundary observations.
2. Decide from the Hindi audio whether suitable 18-to-20-second clips exist or whether a bounded pause-bridging rule is appropriate; then replay discovery on the same transcript.
3. After labels and any evidence-based algorithm decision, rerun the full backend/API, worker, frontend, migration and E2E suites.
4. Add persisted per-stage timing instrumentation and collect isolated continuous GPU memory peaks if those metrics are required for release acceptance.
5. Keep Phase 5 rendering out of this milestone.
