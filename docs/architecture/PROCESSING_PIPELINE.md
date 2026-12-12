# Processing Pipeline

Planned stages:

1. Acquire source.
2. Probe media metadata.
3. Extract audio.
4. Transcribe and align words.
5. Discover candidate segments.
6. Rank and deduplicate candidates.
7. Analyze speakers and crop windows.
8. Generate captions.
9. Render vertical MP4.
10. Validate outputs.

Each stage must persist its result and be restartable. A failed render must not trigger transcription again.
