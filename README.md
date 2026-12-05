# 7KL Audiobook TTS

An independent, locally running Windows and Linux audiobook production studio based on the IMS-Toucan multilingual text-to-speech engine. The catalog exposes over 7,000 upstream ISO 639-3 language entries; not all are equally trained or equally accurate. No cloud TTS subscription is required. Models are fetched on first use.

## Get started (Windows 10/11 x64)

1. Extract the source archive to a writable short path (e.g. `C:\7KL`). Use a separate folder from v2; copy only the old `.build-cache` folder if you want to reuse downloads. Keep old projects backed up.
2. Double-click **BUILD_INSTALLER.cmd** for CPU (GT 730, old NVIDIA or no GPU), or **BUILD_CUDA_INSTALLER.cmd** for a modern compatible NVIDIA card (CUDA 12.1, appropriate driver). No Vulkan is required. CPU synthesis is slow on old hardware. Training generally requires CUDA.
3. Internet and substantial free space are required for the build (at least 15–30 GB recommended). The builder downloads exact IMS-Toucan revision, uv, Python 3.10, dependency wheels, official eSpeak 1.52.0 MSI, and Inno Setup as needed; it uses a private copied Python runtime, performs checks and compiles a single setup EXE.
4. Successful outputs: `dist\7KL-Audiobook-TTS-CPU-Setup.exe` or `dist\7KL-Audiobook-TTS-CUDA-Setup.exe`, plus SHA256 sidecar and build.log. Run the installer and use Start menu. The installer is unsigned; do not disable system security. No manual Python or CUDA install is intended for CPU. The installer excludes model weights.
5. Model loading fetches official weights and auxiliary assets; the Models & tools panel can download model repository and speaker encoder in advance. The offline switch only blocks Hugging Face requests; other upstream libraries may still try network access. Test offline after caching assets.

## Build fixes

- uv executable conflict: `uv python install 3.10 --no-bin`, with private cache and bin paths. No user-level Python executable is overwritten.
- uv externally managed environment: `--break-system-packages` on pip installs targeting the **private copied stage runtime only**.
- eSpeak error: `espeak-ng.msi` is the official x64 asset for 1.52.0. The old filename filter was wrong. The builder now downloads the exact URL and checks SHA256 `7F673C709EA5DD579D3B5EBB98688CC575328A6AB7438D2BC405B88CEDAEAFB9` from [Microsoft's WinGet manifest](https://github.com/microsoft/winget-pkgs/blob/master/manifests/e/eSpeak-NG/eSpeak-NG/1.52.0/eSpeak-NG.eSpeak-NG.installer.yaml). It extracts the MSI and checks the phonemizer DLL. If it fails, retain build.log; do not disable the hash check.

## Workflow

### 1. Configure narration in Speech & batch
Select text language, separate accent, default/artificial/reference voice, duration, pause, pitch/energy variance, prosody creativity, loudness, gap, chunk length, seed and six GAN controls. Save or load reusable voice presets. Optional trusted custom TTS/vocoder/GAN checkpoints. Choose 2 CPU threads, 150–250 characters per segment and default voice on low-memory systems. Voice cloning requires permission to use the reference recording. Only load trusted checkpoints (PyTorch 2.4 model loading can execute code).

### 2. Import and render in Audiobook studio
Supported files: TXT, Markdown, DOCX, EPUB, text PDF, HTML, FB2, basic SRT/VTT. Extracted text can differ from complex layouts; no DRM/password unlocking or scanned-page OCR. Check the script before rendering. Choose project folder, metadata, input encoding, format, bitrate and characters per numbered part. Set session limit 0 for continuous processing or a positive count to stop after that many new segments. Import only lets you review/edit first. The source is no longer needed once imported. Voice settings are saved to the project. Existing v2 database schema is retained, with additive review and title tables. Default data directory `~/ToucanDesktopData` and `TOUCAN_DATA` override are intentionally preserved for access to existing projects and models.

### 3. Control long jobs
Model is loaded once per run. Segments are saved individually as 24 kHz mono PCM WAVs and tracked in SQLite. Pause after segment allows the active chunk to finish; cancel forcibly stops the worker. Resume existing project reconciles missing/invalid/unrecorded WAVs and continues; an incomplete import must be restarted. Keep custom checkpoints and voice references unchanged. No fixed page count; speed, disk space, extraction quality and memory are practical limits. Intermediate WAVs use ~173 MB per audio hour; 64 kbps MP3 adds ~29 MB per hour. A 200-hour book needs roughly 40 GB plus temporary space and backups. Extremely long individual exports may reach format/container limits; use smaller parts.

### 4. Library and script editing
Remember project folders, open existing projects and remove shortcuts without deleting files. Search and filter text by render state; browse 100 rows at a time, jump to a segment ID, edit text, listen to individual WAVs, mark approved/needs correction and save notes. Regenerate any individual segment. Bulk find/replace supports literal text and regular expressions; preview match counts before applying. This can be used for pronunciation substitutions. Search/replace changes narration text, not a separate pronunciation layer. Edits discard affected audio and exports; untouched segments are retained. Back up before editing. Regex should be used with care, particularly pathological patterns. Stop active jobs before making changes.

### 5. Publishing
Load project metadata before editing; save title, author, album, narrator (composer tag), description, genre, year, gap, bitrate and format. Export WAV, MP3, M4B, FLAC, Ogg Vorbis or Opus. WAV contains PCM audio only; metadata support varies by format and player. Name numbered parts manually (these are not automatically detected literary chapters). Re-export completed parts from cached WAVs without loading TTS. Merge all completed parts to chapter-marked M4B, with title and author and custom part titles. Encoder padding can cause small timing differences in merged audio. Changing publishing settings invalidates previous exports, not underlying segment WAVs; save a separate copy of any finished exports you want to keep. Playlist generation and media player access are included.

### 6. Quality and backup
Inspect counts, approved segments, synthesized duration, project size and available disk. Export a CSV audit of missing/corrupt WAVs, missing outputs, replacement/control characters, URLs, unusually long or punctuation-only segments. It does not judge pronunciation or audio quality. Export plain text or CSV; after full synthesis export SRT or WebVTT using raw segment timing (compressed exports may drift slightly). Back up full project with audio or database only; choose a destination outside the project. Restore by extracting a trusted backup into a new folder and opening it via Library. Database-only backups need audio regeneration. External checkpoints, reference recordings and model caches are not included in backups.

### 7. Research tools retained
Exact prosody cloning, IPA/phoneme conversion, single/batch WAV synthesis, upstream interactive duration/pitch editor, pretrained model downloader, diagnostics, dataset scoring and cleaning, custom CSV dataset preparation and fine-tuning, 14 upstream training recipes, zero-shot language embedding injection and upstream run-script launcher. Upstream research recipes may require original datasets, Linux-specific infrastructure or CUDA. Complete parity and actual Windows training remain unverified.

## GitHub distribution

Create a GitHub repository named `7KL-Audiobook-TTS` and commit the contents of this source folder (including `.github`, `.gitignore`, `LICENSE`, `NOTICE.md`, `UPSTREAM-LICENSE.txt`, `THIRD_PARTY.md`). Do not commit .build-cache, stage, dist, model weights, project data, reference recordings or audiobook files. Source CI runs lightweight tests. The Windows online installer workflow automatically builds CPU and CUDA single-EXE download installers on pushes to main and version tags, and on manual runs. Download the artifact from the Actions run and extract the EXE. The online installer fetches dependencies, prepares a private runtime, and checks it on the target PC; internet and substantial disk space are required. It does not contain the third-party runtime or model weights. The separate manually triggered full Windows workflow validates the bundled installer build and uploads only logs. The cross-platform workflow publishes the two Windows online EXEs and Linux packages to a per-commit preview release, with checksums and relevant source archives. The fully bundled Windows installer is still not automatically published. See THIRD_PARTY.md before distributing an installer: third-party wheel/binary redistribution obligations must be reviewed and satisfied. See NOTICE.md for original author credit and the pinned revision. The wrapper uses GPL-3.0-only; IMS-Toucan retains Apache-2.0.

## Testing

Run `python -m unittest test_worker test_audiobook test_production` (numpy and imageio-ffmpeg required). 19 unit tests passed with synthetic audio in Linux, including large book import, interruption recovery, targeted edits, pause, format export, subtitle transcripts, backup, quality checks and EPUB/DOCX/FB2/SRT extraction. Python compilation passes. The builder includes Windows smoke checks; the Windows build, GUI runtime, actual IMS-Toucan inference, and all language outputs are not verified here. No precompiled installer is included.

## Linux (x86-64 preview)

Download packages from GitHub Releases. These are online-runtime packages, not offline all-in-one distributions. The first launch downloads the pinned upstream engine, private Python 3.10, CPU PyTorch and dependencies, then checks imports. The models download separately. Data and logs live in `~/.local/share/7kl-audiobook-tts` (Flatpak: its XDG app data directory). Do not run the launcher as root.

- Debian/Ubuntu: `sudo apt install ./7kl-audiobook-tts_3.3.0_amd64.deb`
- Fedora: `sudo dnf install ./7kl-audiobook-tts-3.3.0-1.x86_64.rpm`
- AppImage: `chmod +x 7KL-Audiobook-TTS-3.3.0-x86_64.AppImage` then run it in a terminal. Install host eSpeak NG, PortAudio, libsndfile, FFmpeg, curl, unzip, and Qt XCB/OpenGL dependencies first (see linux/build-native.sh package dependency list). If FUSE is unavailable, set APPIMAGE_EXTRACT_AND_RUN=1.
- Flatpak: add Flathub if missing, install `org.freedesktop.Platform//25.08`, then `flatpak install --user ./7KL-Audiobook-TTS-3.3.0-x86_64.flatpak` and `flatpak run io.github.img2vid.SevenKLAudiobookTTS`. It uses network, home access for book files, display and sound. First launch may take substantial time; inspect `~/.var/app/io.github.img2vid.SevenKLAudiobookTTS/data/7kl-audiobook-tts/setup.log` if necessary.

Native Linux defaults to CPU; advanced users with a compatible NVIDIA driver may launch with `SEVENKL_COMPUTE=cuda 7kl-audiobook-tts` (untested). Select the compute device in the GUI accordingly. Flatpak defaults to CPU and does not support CUDA in this release. Linux package creation does not verify installation or actual model synthesis. Initial Linux support is experimental.

## Bundled components (3.2 preview)

All published packages now include the original pinned IMS-Toucan source archive (including upstream licenses) and selected universal Python wheels for pypdf, einops and rich with original license notices and a SHA-256 manifest. These are installed locally before resolving remaining dependencies. The full Python runtime, PyTorch, Qt, CUDA, FFmpeg and auxiliary models still download separately or use system packages; their full binary redistribution audit is not complete. Flatpak additionally includes source-built eSpeak NG, Sonic and PortAudio, with source archives attached to the release. Sonic is prefetched at the exact revision requested by eSpeak's CMake file; the sandbox build does not need to clone it.

Optional core model pack: download `7KL-Toucan-Core-ModelPack.zip` from the same release and extract its **ModelPack** directory into the application's data directory: Windows default `~/ToucanDesktopData`; native Linux `~/.local/share/7kl-audiobook-tts/data`; Flatpak `~/.var/app/io.github.img2vid.SevenKLAudiobookTTS/data/7kl-audiobook-tts/data`. If you use TOUCAN_DATA, extract there instead. The worker uses these exact primary weights before requesting them from Hugging Face. This is not a complete offline runtime: the speaker encoder, phonemization assets and other models may still be fetched. The pack is unmodified and includes the pinned model card, Apache-2.0 terms and per-file checksums. Do not replace its files with untrusted checkpoints.

## Version 3.3: embedded models and optional downloads

The release workflow embeds the verified primary Toucan model pack inside all six platform packages (approximately 328 MB uncompressed); no separate core model download is needed for these builds. The original weights, model card, Apache-2.0 terms and checksums are retained. The standalone pack remains available for local source builds. Every individual release asset is rejected at 2,000,000,000 bytes, below GitHub's 2 GiB per-file limit. There is no promise that all six packages combined total under 2.5 GB.

Open **Models & tools** to download/check the core weights, required speaker encoder, prosody aligner, Transphone phonemizer, Silero VAD or remaining research assets individually. The download job displays progress in the GUI log; choose CPU for model downloads. These assets remain separate because their respective redistribution and source obligations have not been comprehensively verified. Other runtime packages still install from their original providers. In particular the CUDA PyTorch runtime can be large; the release is not a completely offline installation. Flatpak's eSpeak build uses prefetched Sonic and PortAudio uses CMake 4 compatibility policy. 

## 3.3.1 Windows privilege fix and branding

SpeechBrain 0.5 uses pathlib to create file symlinks; Python 3.10 may bypass os.symlink. The worker now falls back to copying regular cached model files on WinError 1314, without requiring administrator rights or Developer Mode. Existing project folders and model caches are retained. The CPU edition limits compute selection to CPU; CUDA editions continue to expose device choices. Windows setup and desktop shortcuts use the original 7KL book-and-wave logo, and Windows installs register an uninstaller in Settings > Apps > Installed apps and in the Start menu. Uninstall removes installed application/runtime files, but retains user projects and model data. Linux DEB/RPM and Flatpak use their package manager uninstall mechanisms; AppImage can simply be deleted, with user data retained. The compatibility tests simulate Windows errors; real Windows inference still needs verification.
