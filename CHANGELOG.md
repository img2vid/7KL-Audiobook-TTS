# 3.0.0 — 7KL Audiobook TTS
- Independent rebrand; retain upstream authors and license, wrapper GPL-3.0-only.
- Audiobook-first workspace with library, paginated script editor, publishing, quality and backup panels.
- Edit individual segments, regenerate selected audio, search/filter, review status/notes, bulk literal/regex replacement with preview.
- Graceful pause at segment boundary, project recovery, export-only jobs, named part titles, extended metadata.
- FLAC, Ogg Vorbis, Opus plus existing WAV/MP3/M4B; SRT, VTT, CSV, text exports; FB2 and basic subtitle import.
- Project integrity report, size/free-space statistics, full/database-only ZIP backups.
- Pin eSpeak 1.52.0 MSI and validate SHA256; retain uv --no-bin and private-runtime --break-system-packages fixes.
- Existing project database schema retained with additive tables for review and part titles. Retain original data directory for backward access.
