# 3.0.0 — 7KL Audiobook TTS

## Unreleased

- Keep original books and earlier exports safe when a transcript or audit fails. Project backups include committed SQLite edits, including edits in the write-ahead log.
- Preserve numeric subtitle dialogue, FB2 verse and UTF-16 EPUB chapters. Large text batches read one source at a time and avoid duplicate output names.
- Support Piper-only desktop startup, eSpeak installations with older pitch controls, regional eSpeak voices and Unicode Piper voice IDs. Interrupted voice installations resume from complete staged files.
- Show paused audiobook jobs accurately, test a new voice before replacing a project's narration, and keep finished parts in the playlist. Audit and repair use the project's silence limit and verification records.

## 4.3.1
- CPU-only eSpeak humanization profiles, native prosody, adaptive de-essing, warmth, dynamic leveling and peak protection.
- Adjustable strength and original eSpeak/optional Klatt variants; applies to fallback and direct narration.
- Retain duplicate checks and verify enhancement settings in saved audio records.

## 4.3.0
- Independent duplicate synthesis (2–4 takes), bounded acoustic alignment, agreement voting and targeted phrase retries.
- Additional waveform checks for gross clipping, DC offset and sustained narrow-band buzzing; controlled boundary fades and isolated impulse repair. Higher verification modes also compare an independently split reference.
- Per-segment verification records, text/settings binding and SHA-256 tamper checks; automatic verification of old projects on resume.

## 4.2.2
- Always-on phrase, saved WAV and pre-export silence checks; repeat failed phrases and regenerate affected segments automatically on Resume.
- Adjustable silence limit and retry budget; retain checkpoints on persistent failure.
- Compare decoded exports with original PCM to catch introduced silence and retry failed encoding; keep intentional gaps.

## 4.2.1
- Adjustable CPU threads up to detected logical processors; remembered setting and All CPU threads shortcut.
- Remove obsolete CUDA builder, retired Toucan pack generator and training example; reuse a single source logo.
- Remove duplicate installed binary payloads after successful Windows setup while retaining corresponding sources and required license notices.

## 4.2.0
- Preserve every extracted non-whitespace character and record source/script integrity.
- Render short clauses with signal checks and bounded retries; optional matching eSpeak backup.
- Scan and repair suspect audio, verify source text, reject corrupt/truncated encoded output.
- Stream PCM exports and M4B merge to reduce temporary storage.
- Regression tests for the Moby-Dick opening passage and audio repair.

## 4.1.0
- Restore 7,988 ISO language entries, including all 7,225 original Toucan entries.
- Native, hybrid, experimental Transphone and custom IPA pronunciation modes.
- Optional original Transphone model download and CPU-only NumPy inference; no PyTorch or GPU.
- Related language selection, custom pronunciation rules, explicit approximation warnings and additional tests.
- Independent rebrand; retain upstream authors and license, wrapper GPL-3.0-only.
- Audiobook-first workspace with library, paginated script editor, publishing, quality and backup panels.
- Edit individual segments, regenerate selected audio, search/filter, review status/notes, bulk literal/regex replacement with preview.
- Graceful pause at segment boundary, project recovery, export-only jobs, named part titles, extended metadata.
- FLAC, Ogg Vorbis, Opus plus existing WAV/MP3/M4B; SRT, VTT, CSV, text exports; FB2 and basic subtitle import.
- Project integrity report, size/free-space statistics, full/database-only ZIP backups.
- Pin eSpeak 1.52.0 MSI and validate SHA256; retain uv --no-bin and private-runtime --break-system-packages fixes.
- Existing project database schema retained with additive tables for review and part titles. Retain original data directory for backward access.

- Explicit lowest-confidence script/region fallback for entries without related trained tags. Real model checks found 239 trained tags and 5,212 related/direct catalog entries.
