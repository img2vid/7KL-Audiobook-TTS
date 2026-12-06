<p align="center"><img src="7kl.svg" width="112" alt="7KL logo"></p>
<h1 align="center">7KL Audiobook TTS — Piper CPU Edition</h1>
<p align="center">Make audiobooks on ordinary computers, without a powerful graphics card.</p>

[![Download](https://img.shields.io/badge/Download-GitHub%20Releases-287f70?style=for-the-badge)](https://github.com/img2vid/7KL-Audiobook-TTS/releases)

## Download

| System | File |
|---|---|
| Windows 10/11 x64 | **7KL-Audiobook-TTS-Piper-Setup.exe** |
| Debian, Ubuntu, Mint | .deb |
| Fedora | .rpm |
| Other Linux | .AppImage or .flatpak |

Choose the **4.3.1 Piper CPU** preview. The older Toucan/CUDA releases are historical versions. No GPU, Vulkan, CUDA, PyTorch or neural training is required.

## Make an audiobook

1. Install the program and launch it.
2. In **Speech & batch**, choose **piper** (default), select the included English voice and generate a short sample. Piper and its CPU inference engine are included; eSpeak is the optional backup.
3. In **Audiobook studio**, select your book and project folder. Use 150-character segments, 1–2 CPU threads, MP3 at 64 kbps, and a drive with enough free space.
4. Start narration, pause after a segment, and resume later. Use Script editor to correct individual segments and Publishing to export or merge parts.

You can use **Import / prepare only** before installing a voice. The desktop app, script editor and native Piper narration work without the optional eSpeak executable. When you choose **Change voice / regenerate project**, the worker tests the new settings on a passage from your book before discarding existing audio.

For other languages, open **Models & tools**, disable offline mode, refresh the online voice catalog, enter a voice ID and download it. Or select a local .onnx voice with its matching .onnx.json configuration. Voice licenses vary; read the downloaded model card. Piper supports only its available voice models; eSpeak has its own broader voice list. The extended catalog restores all 7,225 original entries and adds Glottolog entries, for a total of 7,988 ISO codes. These are not 7,988 native speech voices.

## 🌍 Extended language support

Choose a target language in **Speech & batch**. Search 7,988 language entries, including all 7,225 original Toucan entries. Piper is still the default engine. The actual optional checkpoint has 239 trained tags; tests found 5,212 catalog entries with a direct or related G2P tag (not native speech voices).

| Pronunciation mode | How it works |
|---|---|
| **native** | Matching Piper voice or native eSpeak pronunciation |
| **hybrid** | eSpeak pronunciation through Piper, or an explicitly selected surrogate language |
| **transphone** | Experimental pronunciation through the optional CPU-only G2P model, then Piper |
| **transphone-wide** | Additionally permit script/region-based unrelated surrogates when no related tag exists; lowest confidence |
| **custom** | Your own IPA pronunciation dictionary/rules, or raw IPA input |

For Transphone, disable offline mode and click **Download extended pronunciation model** under Models & tools. It downloads the original approximately 80 MiB model directly from the author's GitHub release. The NumPy inference reader does not need PyTorch. For untrained languages, the app selects a related trained tag using Glottolog ancestry, or accepts a manually selected trained tag. This is a simplified approximation, not the original ten-model Transphone ensemble or native TTS. If no related tag is available, supply one yourself, explicitly choose transphone-wide (script/region fallback, potentially unintelligible), or use custom rules. Unknown phonemes may require a different Piper voice or custom corrections. Try a short sample before rendering a book.

The catalog also includes languages without usable written text or acoustic resources. Inclusion is not a claim of validated speech, intelligibility or native pronunciation. Additional voice downloads retain their own model cards. Save an example JSON rules file from Models & tools; custom mode uses raw IPA when no file is supplied. Extended pronunciation is optional and may be slower than native Piper on old PCs.

## CPU speed and thread settings

Use the **CPU threads** control at the top of the application. The default is 2 (or 1 on a single-thread CPU). Select any count up to the logical processors detected by the operating system, or click **All CPU threads**. The setting is remembered and applies to the next job, including resumed audiobooks. Piper's ONNX CPU session uses the selected budget; extended pronunciation uses the NumPy thread environment. eSpeak still renders one phrase at a time. More threads may increase memory usage or reduce performance on some computers. On a 2-core/4-thread i3-3220, compare 2 and 4 threads.

## Older PCs

Piper uses CPU ONNX Runtime, with adjustable inference threads and bounded segments. eSpeak uses a very small CPU speech synthesizer with a more robotic sound. No automatic engine switching occurs. If existing audio is bad, open the project, select the desired engine and voice in Speech & batch, then click **Change voice / regenerate project**. This deletes old audio only after confirmation, retains imported text and makes all segments pending again. Back up first.

The installer still fetches smaller dependencies such as Qt, NumPy and FFmpeg if needed. Piper, CPU ONNX Runtime and one English voice are bundled. Linux may need host libraries or the Flatpak runtime. Keep at least a few GB of free space; rendering pauses if space becomes too low. Intermediate WAV files require roughly 173 MB per hour. Actual performance on older PCs varies.

## Features

TXT, text PDF, EPUB, DOCX, HTML, Markdown, FB2 and subtitle import; resumable long-book generation; segment editor; replacements; review notes; MP3/WAV/M4B/FLAC/Ogg/Opus; chapter titles; transcripts; backups; project integrity checks.

Uninstall Windows through Settings → Apps → Installed apps. Existing audiobook projects and model caches are kept. Linux uses the package manager, Flatpak uninstall or deleting the AppImage. The new Windows edition installs separately from older Toucan editions.

## License

GPL-3.0-only wrapper; Piper GPL-3.0-or-later; ONNX Runtime MIT; eSpeak NG GPL-3.0-or-later. Original notices and Piper/eSpeak source archives accompany the bundled components; ONNX Runtime's exact source revision is linked. See [NOTICE](NOTICE.md), [third-party terms](THIRD_PARTY.md), [historical engine attribution](docs/NEURAL-EDITION-HISTORY.md) and [issues](https://github.com/img2vid/7KL-Audiobook-TTS/issues). This is a preview, not a guarantee of hardware compatibility or a complete third-party legal audit.

## Whole-sentence narration

New projects store one detected sentence per segment, including sentences longer than the old character limit. The importer carries unfinished text across extraction blocks and pages. Commas, semicolons and dashes no longer create artificial narration boundaries; common abbreviations, decimal points and quoted dialogue are recognized heuristically. Native Piper and eSpeak retry entire sentences rather than concatenating fragment recordings. Long-sentence comparisons use adaptive acoustic frame sizes. If a sentence cannot be verified within the retry budget, it stays pending. Existing projects retain their stored segment boundaries; create a new project from the original source to obtain sentence-aligned segments. Back up any edits first. Headings, unpunctuated text, ambiguous abbreviations and extremely long sentences may need manual review.

## Fix missing words or long silent gaps

Current narration uses whole sentences, checks for empty or unusually short speech, retries complete sentences and retains existing silence checks. Native eSpeak backup is optional; enable it in Speech & batch if you accept a change in voice on failed phrases. An unrecoverable phrase stops the job instead of silently skipping it. These are conservative waveform checks, not speech recognition or a guarantee that every spoken word is correct.

For an existing project:
1. Back up the database/project. Open the original project.
2. In Quality & backup, use **Verify imported script against original book** to compare non-whitespace source characters to the stored narration text. Empty PDF pages or deliberate edits may need manual attention.
3. Use **Generate integrity / text quality report** to review suspect WAVs, missing audio or corrupt exports.
4. Use **Repair suspicious audio (then Resume)** to mark suspect segments pending and regenerate only those. The script is retained. For a known omitted word that the waveform checks cannot detect, reset that segment in Script editor, or use **Change voice / regenerate project** to redo the entire book.
5. Resume and check a short sample. The export now streams ordered original audio into the encoder and verifies decoded duration; M4B merges encode original segments once.

The exact opening paragraph of *Moby-Dick* by Herman Melville is included as a public-domain regression fixture. The checks cannot verify spoken words or guarantee flawless pronunciation, especially with experimental extended languages.

## Continuous silence repair (4.3.1)

The silence detector is always on for Piper and eSpeak narration. In Speech & batch, set **Unexpected silence limit** (default 1.0 seconds; range 0.6–2.0) and **Automatic retries per phrase** (default 5; range 1–20). The engine retries a defective sentence in full, and retries the whole saved segment if its final WAV still fails. Resume automatically scans existing segments, keeps healthy ones, and regenerates suspect ones. Each part is scanned again before export. The decoded output is compared to the original PCM to detect new silent gaps; intentionally configured inter-segment pauses are retained. Failed exports are retried up to three times. If the repair budget is exhausted, the job stops and the affected segment stays pending; Resume retries it. No failed segment is counted as complete. More aggressive thresholds may flag natural pauses or slow speech; the checks do not verify individual spoken words. Optional eSpeak backup remains opt-in. Existing projects use the current quality preferences when resumed, while keeping their saved voice settings.

## Duplicate-verified speech (4.3)

In Speech & batch choose **Independent speech takes per phrase**: 2 (default), 3, or 4. Every spoken phrase is synthesized independently multiple times, with absolute waveform checks on each take and time-warped comparisons of short-window acoustic spectra and speech activity. If the takes disagree, the program generates additional candidates and seeks an agreeing group. If agreement cannot be obtained, it retries the complete sentence, and optionally uses a matching eSpeak backup if explicitly enabled. It never mixes unrelated audio snippets or saves an incomplete candidate.

With 3 or 4 takes, stricter alignment is used. Native Piper also compares independently rendered short word groups, strictly as verification references; they are never substituted for a whole sentence in finished audio. This can catch some errors shared by identical full-phrase renders, but increases processing time. The stricter checks include long silence, unusually short speech, DC offset, sustained flat-top clipping, persistent narrow-band tones, unmatched acoustic intervals and extreme timing differences. Small boundary fades and short controlled gaps reduce clicks and pause accumulation. Isolated digital impulses and minor DC bias are repaired without removing quiet words. The earlier WAV/MP3/M4B integrity checks remain active.

Only one accepted waveform is written. Quality verification records bind each saved WAV's hash to its exact script and quality settings. On Resume, old unverified or changed segments are regenerated; previously verified segments are reused. Back up older projects before the first resume, because the old narration is replaced as it is checked. Changing the verification settings can invalidate earlier records. This will be slower than single-pass generation, especially on older CPUs, but uses only CPU memory for a few short takes at a time.

**Native Piper word-coverage verification:** Even at the default two takes, native Piper also renders balanced groups of at most four whitespace-delimited words independently, verifies each group twice and compares their complete sequence to the whole phrase. If the two contexts disagree, the entire sentence is retried; short word groups are never joined into the finished narration. Native rendering uses Piper's ordinary text-to-WAV API where the voice inventory supports the text. Previously saved segments are reverified on Resume because the verification revision changed. This adds CPU time and may change phrasing.

**Limit:** Agreement between acoustic takes is not speech recognition. Even different input contexts can repeat a missing word or incorrect pronunciation, especially for scripts without whitespace word boundaries. Deterministic eSpeak takes may be identical. A stubborn passage remains pending after bounded retries rather than looping forever.

## More natural eSpeak narration (4.3.1)

Piper remains the default. eSpeak now uses a built-in CPU-only enhancement layer by default (Natural, 65% strength), including gentle equalization, adaptive de-essing, bounded dynamic leveling, peak protection and modest native pitch variation for selected non-tonal languages. It does not use a neural voice conversion model, add artificial breaths or reverb, or remove quiet consonants. The post-processing preserves sample count; native prosody can change original synthesis timing slightly.

In **Speech & batch**, choose eSpeak and select **Natural**, **Warm**, **Clear**, **Expressive** or **Original**. Adjust strength from 0–100%; select an optional eSpeak voice variant (including Klatt) if desired. Original with default variant gives the original eSpeak synthesis controls, with the existing safety and verification checks still active. The same settings apply when Piper's explicitly enabled eSpeak backup is used. Language-specific pronunciation is not replaced, and native intonation changes are restricted to a small allowlist to protect tonal languages. This improves the acoustic presentation but cannot make rule-based eSpeak indistinguishable from natural human speech.

For existing projects use **Change voice / regenerate project** to apply new voice settings. Existing eSpeak or fallback projects without a matching enhancement verification record are regenerated on Resume, so back up old narration first. Piper-only projects do not require a new verification record for this change.
