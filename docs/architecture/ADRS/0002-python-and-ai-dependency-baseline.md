# ADR 0002: Python and AI Dependency Baseline

## Status

Accepted for the initial feasibility and foundation phases; inference versions remain provisional.

## Context

The application targets Windows, Python, and local NVIDIA inference. yt-dlp currently requires Python 3.11 or newer, while the inspected WhisperX package metadata supports Python 3.10 through 3.13 and pins a Torch 2.8 family. ClipsAI declares a broad set of overlapping media and AI requirements that have not been proven compatible with WhisperX on Windows.

## Decision

Use Python 3.11 as the initial project baseline. Keep the AI dependencies optional and behind worker adapters. Do not claim CUDA or ClipsAI runtime support until the combined environment resolves and passes real inference smoke tests.

## Alternatives

- Python 3.12: possible based on declared version ranges, but not currently installed or tested in this workspace.
- Install the full AI stack into the main workspace immediately: rejected because the dependency interaction and CUDA build have not been resolved, and the environment's default uv cache is inaccessible.
- Replace ClipsAI before testing it: rejected because the prompt requires a compatibility investigation before architectural changes.

## Consequences

- The project can build its API, persistence, and worker interfaces without coupling them to a fragile model environment.
- A dedicated Windows dependency check must select and lock exact package versions before inference work is marked complete.
- The first packaged inference environment may need a documented Torch/CUDA and FFmpeg setup path.
