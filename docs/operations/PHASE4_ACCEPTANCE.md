# Phase 4 verification and acceptance

**Run date:** 2026-12-18 (Asia/Calcutta)  
**Result:** PARTIALLY COMPLETE

## Audit summary

Implemented: transcript input validation with warnings, local sentence/pause candidate discovery, optional ClipsAI adapter, word-aligned boundary refinement, six deterministic score signals, conservative overlap/text deduplication, SQLite persistence, review API, and dashboard controls.

Defects found and corrected during acceptance: incomplete frontend candidate typing did not expose API score explanations/version; E2E candidate seeding did not flush parent rows before trigger-guarded candidate inserts; legacy databases had no ownership triggers; Ruff issues were present in Phase 4 Python changes. The seed now flushes parents, TypeScript matches the API response, Alembic `0006_candidate_ownership` installs ownership checks on upgraded databases, and lint/formatting passes. An integration test now exercises worker-to-candidate persistence with deterministic fake media/transcription.

## Follow-up implementation audit

Audited the current discovery, transcript validation, refinement, scoring/deduplication, worker persistence, API, and dashboard code against the behavior documented in [Clip Discovery](../architecture/CLIP_DISCOVERY.md). The code matches the documented six normalized deterministic signals and weights, language-specific neutral/fallback behavior, complete-word boundary refinement, bounded local sentence/pause discovery, conservative temporal-plus-text deduplication, idempotent candidate upserts, and review-state preservation. Dashboard candidate retrieval and review use the candidate API; the E2E fixture is explicitly synthetic.

The audit found inaccurate explanations for unsupported-language scoring: hook, information, intensity, and ending text described English cues that those calculations do not use. The explanations now state the actual language-specific calculation and limitations. Scoring metadata is versioned as `transcript-heuristics-v3`; the numeric calculations, weights, and thresholds did not change, so no before/after score differences are expected. A targeted regression test covers the Spanish explanation path. Existing persisted v2 candidates retain their original version metadata.

One operational gap is now stated explicitly in the architecture: the worker does not look up or reuse an already persisted valid transcript before processing. It extracts audio and runs transcription for each claimed job, including retries. This does not change the persisted transcript on a failed run because transcript and candidate writes occur after discovery/ranking; interrupted jobs are marked failed at worker restart. Existing transcript-reuse acceptance therefore remains NOT VERIFIED, and repeated processing can incur a fresh transcription.

No dedicated project test-media directory was present. The only project-local media specifically identified by the existing acceptance record was checked with FFprobe: `services/transcriber/.venv/runtime-media/sources/speech.mp4`, 11.0 seconds, 320x240 MPEG-4 Part 2 video with mono AAC audio, 144,992 bytes. It is a generated Phase 3 smoke fixture, not a real recording, and is shorter than the default 20-second candidate minimum. It was not run through Phase 4 again because doing so cannot establish the requested real-media quality evidence. No personal media was accessed and no public media was downloaded.

**Follow-up result:** PARTIALLY COMPLETE; real-media quality acceptance is BLOCKED pending suitable user-supplied recordings. No candidate quality labels, real-media pipeline counts, or real pipeline performance measurements are claimed by this audit. ClipsAI runtime remains UNVERIFIED.

Security checks covered UUID parsing, bounded pagination, allowlisted sorting, project/job binding, terminal review transitions, foreign keys, candidate ownership triggers, local-path non-disclosure in source APIs, and project deletion cascades. No cross-project candidate access was found in tested routes. Candidate review uses conditional state updates to handle concurrent requests. Broader security penetration testing was not performed.

Dependency and architecture risks: ClipsAI is resolved only in the optional root worker lock extra, absent from the API environment and separate transcriber lock, and was not installed. Its Windows/CUDA import/runtime, conversion against the installed package, and implicit model download behavior were not executed. Mocking replaces the provider call and verifies candidate boundary/refinement only. No ClipsAI compatibility claim is made. The CUDA/WhisperX environment and `services/transcriber/uv.lock` were not modified.

## Automated checks

| Command | Result |
| --- | --- |
| `uv --cache-dir .uv-cache run pytest --basetemp .pytest_cache/phase4-final-2` | Passed: 64 tests (full API and worker suites); one upstream Starlette `httpx` deprecation warning. |
| `uv --cache-dir .uv-cache run ruff check .` | Passed: all checks passed. |
| `uv --cache-dir .uv-cache run ruff format --check .` | Passed: all 136 Python files already formatted. |
| `pnpm.cmd --filter @clipforge/web lint` | Passed. |
| `pnpm.cmd --filter @clipforge/web typecheck` | Initially found missing candidate response fields in TypeScript; fields were added and rerun passed. |
| `pnpm.cmd --filter @clipforge/web build` | Passed: optimized Next.js build and TypeScript stage. |
| `pnpm.cmd --filter @clipforge/web test:e2e` | Passed: 5 Playwright tests, including candidate display, Keep/Discard persistence across reload, filter, sort, empty/error state, project/job flow, and source intake. Initial seed run found insert ordering; fixed and rerun passed. |
| `git diff --check` | Passed; Git emitted line-ending advisory messages only. |

Fresh SQLite schema creation and a Phase 3 database with transcript/candidate rows upgrading through head passed. Existing records were retained. The new insert/update triggers rejected a candidate whose source did not match its job/project. Model-level checks cover bounds, score, and status; API tests cover review state, query limits, sorting/filtering, project binding, idempotent upsert, and cascade deletion.

## Synthetic and pre-URL acceptance evidence

The following local-media availability statement describes the earlier acceptance pass before the user supplied public URLs. The subsequent real-media pipeline results are recorded in the next section.

Deterministic unit inputs cover educational/tutorial, conversation/podcast, and long-monologue speech, plus short frequent-pause speech, long silence, little speech, missing punctuation, repeated words, missing confidence, invalid chronology/ranges, and boundary refinement. These are synthetic aligned transcript fixtures, not recordings.

A local 712-second synthetic transcript benchmark (2,560 words) measured 0.0441 seconds for fallback candidate generation and 0.0690 seconds for scoring/deduplication, with 0.84 MiB Python traced peak allocation. It considered 155 ranges, returned 155 pre-rank candidates and 10 ranked, and rejected two starts with no complete duration-bounded range. This measures in-memory synthetic transcript work only; it excludes ASR, FFmpeg, SQLite, and Windows process overhead.

The only suitable local source found is the project-generated `services/transcriber/.venv/runtime-media/sources/speech.mp4`, an 11-second Phase 3 smoke fixture. It is shorter than the default 20-second candidate minimum. FFmpeg/FFprobe are installed and the RTX 4050/CUDA WhisperX environment is present, but Windows `System.Speech` has no installed voice for generating longer locally spoken test media. No user video files were accessed. The Phase 3 fixture has prior Phase 3 real transcription evidence, but a new Phase 4 full discovery/API/dashboard run on three suitable real recordings was not completed. Real-world boundary/content quality remains UNVERIFIED; no quality claim is based on returning candidates from the synthetic tests.

The worker integration test uses fake media probing/audio extraction and deterministic fake word timings to verify discovery, ranking, transcript/candidate persistence, diagnostics, and job completion. It is an integration test of the application pipeline, not real-media acceptance.

## Supplied YouTube real-media run

**Run date:** 2026-12-18. The user supplied three public URLs for education, conversation, and monologue coverage. yt-dlp metadata extraction succeeded for each. Audio-only Opus/WebM formats were available; downloads used combined format 18 at 360p so the actual video files could pass FFprobe, full decode, audio extraction, and the persistent worker. The downloaded MP4 audio is AAC, 44.1 kHz stereo. All three files were FFprobed, registered as ready sources, and processed by the current Phase 4 worker in project `Phase 4 YouTube Real Media Acceptance - 2026-12-18` (`d0f99534-a928-4bfd-8ca3-5839e3d98391`). WhisperX `base` ran on the RTX 4050/CUDA. Local transcript discovery was used because ClipsAI is not installed.

| Category | yt-dlp title / ID | Availability and duration | Best audio-only format | Download / FFprobe | Transcript and Phase 4 result / job ID |
|---|---|---|---|---|---|
| Educational/tutorial | CLAUDE CODE FULL COURSE 4 HOURS: Build & Sell (2026) / `QoQBzR1NIqI` | Public; 15,042.676 s (4:10:43) | `251-3`, WebM/Opus, 170.1 kb/s | `QoQBzR1NIqI-educational-course.mp4`, 496,041,959 bytes; 640×360 H.264/AAC | English, 56,121 words; raw 149, refined 148, final ranked/deduplicated 10; 1 below threshold; 460.98 s; job `f96119e8-1120-49a7-bc1a-9344599a02b1` |
| Conversation/podcast | Corporate Is Becoming The Villain For The Youth \| Sandeep Das \| FO595 Raj Shamani / `R3a6Ds5fjbw` | Public; 8,116.953 s (2:15:17) | `251-0`, WebM/Opus, 145.4 kb/s | `R3a6Ds5fjbw-conversation-podcast.mp4`, 295,982,481 bytes; 640×360 H.264/AAC | English, 24,852 words; raw 144, refined 141, final ranked/deduplicated 10; 4 below threshold; 250.11 s; job `9924ed7c-8f90-42f8-99d5-12ac15190f77` |
| Presentation/monologue | Bad vs Good Monologue Feat. Bollywood / `gAUpVhftR-g` | Public; 276.108 s (4:36) | `251`, WebM/Opus, 131.8 kb/s | `gAUpVhftR-g.mp4`, 11,885,311 bytes; 640×360 H.264/AAC | Detected `hi`, 812 words; raw/refined/final candidates 0; 30 starts rejected as `no_complete_range_within_duration`; 17.90 s; job `0ac72c23-9cdd-4b7b-9877-e2232e5a64c9` |

All three files contained audio and substantial speech. The monologue transcript spans 812 aligned words over 276 seconds, but discovery found no complete range meeting duration limits. This is a candidate-discovery coverage issue, not a download, decode, or transcription failure. With no candidates, there was no output to assign manual quality labels to.

The final candidate score ranges were 0.8817–0.8981 for the educational course and 0.8580–0.8758 for the conversation; the monologue had no scores. The narrow, high ranges included context-dependent and incomplete candidates, so these scores should be treated only as ordering heuristics.

### Manual candidate review

Candidates were retrieved from the actual `GET /api/v1/jobs/{job_id}/clips` endpoint, sorted by score, and the top five from each job with candidates were reviewed against persisted transcript and word timings. All ten reviewed candidates start and end exactly on persisted word boundaries; their maximum internal word gaps were 1.86 seconds or less. This review did not include audio playback, so auditory cut-ins, speaker overlap, and nonverbal context remain unverified.

| Recording | Candidate range (s) | Score | Label | Manual observation |
|---|---:|---:|---|---|
| Conversation | 3837.685–3875.355 | 0.876 | ACCEPTABLE | Coherent exchange and complete ending question; opens with “And” and contains a garbled ASR phrase (“It is absolute. It is done off your…”). |
| Conversation | 95.320–116.711 | 0.876 | GOOD | Self-contained price-to-income explanation with a natural question-to-answer opening and complete numerical comparison. |
| Conversation | 5097.097–5117.834 | 0.874 | DUPLICATE | Begins “Because we don't have that enough surplus”; this shorter range is contained in the next reviewed range and loses context. |
| Conversation | 5097.097–5134.704 | 0.872 | POOR | Longer alternative still opens with a dependent “Because”/“that” reference and assumes prior context. |
| Conversation | 4083.824–4114.884 | 0.872 | POOR | Opens with malformed company-name transcription (“We have of this company called Methwan”) and ends at “This is a 2024 number,” before the promised explanation. |
| Educational | 1161.440–1187.430 | 0.898 | POOR | Demonstration-dependent opening (“this in real time”) and a visual reference; ends with the speaker saying they will ask for a change, before showing its result. |
| Educational | 7706.105–7730.293 | 0.891 | DUPLICATE | Shorter version of the next reviewed context-tab candidate; it starts with a visual “this” reference and omits the continuation. |
| Educational | 808.228–834.216 | 0.890 | GOOD | Clear Visual Studio Code comparison, explains the distinction, and ends with a complete thought. |
| Educational | 8799.663–8826.122 | 0.887 | ACCEPTABLE | Explains auto-compaction and its benefit; “They've” depends mildly on prior context and “bills you less” needs audio confirmation. |
| Educational | 7706.105–7743.782 | 0.884 | POOR | Longer overlapping context-tab alternative includes an unclear “My literally…” ASR span and jumps into a commit/Netlify aside. |

Manual totals: **Educational:** GOOD 1, ACCEPTABLE 1, POOR 2, DUPLICATE 1, REJECT 0. **Conversation:** GOOD 1, ACCEPTABLE 1, POOR 2, DUPLICATE 1, REJECT 0. **Monologue:** no candidates, no labels. Both candidate-bearing jobs returned ten candidates but suppressed zero as duplicates; the two nested pairs identified manually were not removed by the text-similarity threshold. Both samples also contain high-scoring poor candidates (up to 0.898), confirming that scores do not establish standalone quality.

### Failures separate from candidate-quality findings

| Stage | Failure or warning | Resolution / status |
|---|---|---|
| yt-dlp | Initial format selection failed because current YouTube extraction needed a JavaScript runtime. | Retried with installed Node 24 (`--js-runtimes node`); all metadata and downloads succeeded. |
| Worker/model setup | Initial sandboxed runs could not find uncached Hugging Face model snapshots; all three failed before discovery. | Started the worker with network access and a project-local Hugging Face cache; all current-source jobs completed. No lockfile or Python environment changed. |
| Worker code resolution | The transcriber venv's installed `app.worker` was stale and completed a transcript-only job. | Excluded that run from Phase 4 results; relaunched with current `services/api` and `services/worker` on `PYTHONPATH`. |
| Worker restart | A course job in the stale-worker attempt was interrupted during transcription. | The next worker startup marked it FAILED with a recovery message; a new current-source course job then completed and persisted its transcript/candidates. |
| Local source registration | A PowerShell upload stalled before sending bytes; that source record was cancelled. | Re-registered the same file using a streaming transfer. The accepted source and job completed normally. |
| Optional provider / decoder | ClipsAI was unavailable; TorchCodec emitted its known Windows DLL warning. | Local discovery completed all three runs. ASR/alignment succeeded; ClipsAI and TorchCodec-backed diarization remain UNVERIFIED. |

Worker diagnostics report pipeline totals of 17.90, 250.11, and 460.98 seconds. They do not break out FFprobe, full decode, audio extraction, ASR, validation, discovery, ranking, or persistence individually. Intermittent samples reached about 2.9 GiB worker RSS and 4.2 GiB GPU memory; these are observations, not measured peaks. No stage-specific peak RAM/VRAM or full timing profile is claimed.

## Classification

The baseline above is retained as originally recorded. Phase 4.1's transcript-only replay, exact Hindi rejected-window diagnostics, v4/v5 scoring and nested suppression results are documented separately in [Phase 4.1 quality validation](PHASE4_1_QUALITY_VALIDATION.md). The final acceptance pass validated the ten legacy transcript/timing review windows and replayed complete discovery/ranking v5 from the three persisted transcripts. A 20-candidate/30-Hindi-window listening kit is now available at `.clipforge-data/media/phase4-review/`; human labels are still pending. Historical scores and acceptance results were not mutated.

| Area | Status | Evidence / remaining work |
| --- | --- | --- |
| Automated backend/frontend checks | COMPLETE | Test/lint/typecheck/build/E2E commands listed above pass. |
| Transcript validation and deterministic logic | COMPLETE | Tests cover structural rejection, conservative correction, warnings, fallback, and refinement. Segment-level comparison is unavailable in current Phase 3 storage. |
| Candidate quality on real recordings | PARTIALLY COMPLETE | Three supplied recordings ran through v3 end-to-end; v5 discovery/ranking replay passed from preserved transcripts. The listening kit contains 20 ID-validated candidate excerpts and 30 Hindi windows; audio labels and Hindi listening decision are pending. |
| Fresh and Phase 3 database migration | COMPLETE | Revisions through `0006`; no tested rows lost; ownership trigger enforced. |
| API/frontend review persistence | COMPLETE | API tests and browser reload persistence pass. |
| Worker/persistence reliability | PARTIALLY COMPLETE | Current-source worker restart completed all three fresh v5 jobs and persisted 20 v5 candidate rows; a real running job cancellation reached `CANCELLED`. API/E2E checks cover review-state persistence/idempotent upsert. Historical v3 rows remain unchanged. Full human label preservation cannot yet be checked because no audio labels have been entered. |
| ClipsAI Windows/runtime compatibility | UNVERIFIED | Mocked adapter only; package was not installed. Model/cache/network behavior not tested. |
| Performance | PARTIALLY COMPLETE | Historical v3 and fresh v5 full-pipeline totals and sampled worker RSS are recorded in the Phase 4.1 report. Stage intervals are coarse; instrumented stage timers, isolated VRAM, and continuous memory peaks remain unavailable. |
| Existing Phases 1–3 regression | PARTIALLY COMPLETE | Full automated suite passes and Phase 3 environment was unchanged; separate Phase 3 CUDA smoke was not rerun during this acceptance pass. |
| Phase 4 overall | PARTIALLY COMPLETE | Fresh v5 full pipelines completed on all three recordings; Hindi still returns zero candidates and historical POOR candidates still score as high as 0.8717. Human listening labels, the Hindi duration/pause decision, and ClipsAI runtime verification remain open. |

No Phase 5 rendering, crop editing, subtitles, diarization, or upload features were added.
