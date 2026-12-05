<p align="center">
  <img src="7kl.svg" alt="7KL Audiobook TTS logo" width="112">
</p>

<h1 align="center">7KL Audiobook TTS</h1>

<p align="center"><strong>Turn your books into audiobooks — in your own language, on your own computer.</strong></p>

<p align="center">
  <a href="https://github.com/img2vid/7KL-Audiobook-TTS/releases"><img alt="Download" src="https://img.shields.io/badge/Download-Releases-287f70?style=for-the-badge"></a>
  <img alt="Windows and Linux" src="https://img.shields.io/badge/Windows%20%26%20Linux-x64-173f67?style=for-the-badge">
  <img alt="GPL-3.0-only" src="https://img.shields.io/badge/License-GPL--3.0-blue?style=for-the-badge">
</p>

## 📥 Download

Go to **[Releases](https://github.com/img2vid/7KL-Audiobook-TTS/releases)**, open the newest preview release, and choose the file for your computer. You do **not** need to download the source-code ZIP or compile the software yourself.

| Your computer | Choose this file |
|---|---|
| Windows 10/11, most PCs and older graphics cards | **CPU-Online-Setup.exe** |
| Windows with a modern compatible NVIDIA CUDA GPU | **CUDA-Online-Setup.exe** |
| Ubuntu, Debian, Linux Mint | **.deb** |
| Fedora and compatible distributions | **.rpm** |
| Other Linux distributions | **.AppImage** |
| Linux with Flatpak | **.flatpak** |

> **Preview release:** Package builds are automated, but actual narration on every computer and every language has not been verified. The first setup still needs internet access for remaining dependencies. Core speech models and selected dependencies are included. Allow at least 15–30 GB of free disk space for installation, caches and temporary files.

## 🎧 What can I do with it?

- Turn long books into speech, even books with thousands of pages.
- Import TXT, PDF (text-based), EPUB, DOCX, HTML, Markdown, FB2 and subtitle files.
- Pick from over 7,000 upstream language entries; accuracy varies by language.
- Choose an accent, adjust speaking speed and pitch, or use a reference voice with permission.
- Pause an audiobook and continue later without starting over.
- Edit individual sentences and regenerate just the affected audio.
- Export MP3, WAV, M4B, FLAC, Ogg Vorbis or Opus.
- Add book titles, author and narrator information, part titles, playlists and timed transcripts.
- Review your work and back up complete projects.
- Download additional speech models from inside the application.

## 🚀 Make your first audiobook

1. Install 7KL Audiobook TTS and launch it from your application menu.
2. Open **Models & tools** and download the **Speaker encoder** if it is not already available. Other models can be downloaded individually as needed.
3. Go to **Speech & batch**. Pick a language and the default voice. On older computers, start with CPU, two threads and about 150–250 characters per segment.
4. Open **Audiobook Studio**. Choose your book, create a project folder, enter its title and select an output format.
5. Click **Import only** to check the text, or start generation immediately.
6. Use **Pause after segment** if you want to stop safely. Open the same project and click Resume later.
7. Use **Publishing** to export the completed parts or merge them into a chapter-marked M4B.

The program keeps individual audio segments on disk, so it does not need to hold an entire book in memory. A long audiobook can take many hours on older hardware.

## 🐧 Linux quick start

| Format | Install or launch |
|---|---|
| DEB | Open in your software manager, or run `sudo apt install ./your-download.deb` |
| RPM | Open in your software manager, or run `sudo dnf install ./your-download.rpm` |
| AppImage | Right-click → Properties → allow execution, then open it. Alternatively use `chmod +x your-download.AppImage`. Host audio and eSpeak libraries are required. |
| Flatpak | Install the Freedesktop 25.08 runtime from Flathub if needed; run `flatpak install --user ./your-download.flatpak` |

Linux packages are x86-64 and CPU-first. Native Linux CUDA is experimental; the Flatpak is CPU-only. See [Linux setup details](docs/BUILDING.md) for host library requirements and troubleshooting.

## 💾 Internet, storage and privacy

- The primary Toucan TTS model, vocoder, artificial-voice GAN and language mappings are included in release packages.
- The expanded package contains the original IMS-Toucan source, a private Python runtime where its notices are available, uv, and selected redistributable Python wheels. The installer prefers compatible local wheels. Remaining dependencies (especially PyTorch, Qt, FFmpeg and CUDA) may still be downloaded from their original providers.
- Extra speech models can be downloaded in **Models & tools**. SpeechBrain's speaker encoder is required for engine initialization.
- Once required assets are cached, narration runs locally. Some upstream features may still need the internet; verify offline mode before relying on it.
- Audio and model files can be large. Intermediate WAVs use around 173 MB per hour of narration. Keep your projects on a drive with enough free space.

The installer is unsigned. Only download from this project's GitHub Releases; do not disable your security software.

## 🛠 Troubleshooting

| Problem | Try this |
|---|---|
| CUDA unavailable | Use the CPU edition or select CPU. |
| A model download fails | Disable offline mode, then retry the individual model in Models & tools. |
| Windows symbolic-link permission error | Upgrade to v3.3.1 or later; the worker includes a regular-file copy fallback. |
| Generation stops | Open the existing project, then Resume. Do not import the same book again. |
| PDF produces no text | Scanned pages require OCR first. |
| Setup fails | Save the build/setup log and open a [GitHub issue](https://github.com/img2vid/7KL-Audiobook-TTS/issues). |

## 🗑 Uninstall

Windows: Settings → Apps → Installed apps → 7KL Audiobook TTS → Uninstall, or use the Start menu uninstaller. Linux: remove the DEB/RPM package with your software manager, uninstall the Flatpak, or delete the AppImage.

Your audiobook projects and model caches are kept by default. Back up your work before manually deleting user data.

## ❤️ Credits and license

7KL Audiobook TTS is an independent open-source application powered by [IMS-Toucan](https://github.com/DigitalPhonetics/IMS-Toucan). It is not an official University of Stuttgart release. The wrapper is **GPL-3.0-only**; the original Toucan engine and primary model pack remain **Apache-2.0**. Original copyrights, license notices and third-party terms are preserved. Use books and reference recordings you have the right to use.

<p>Made with &#10084;&#65039; by Aishik Dutta</p>

- [License](LICENSE) · [Attribution](NOTICE.md) · [Third-party licensing](THIRD_PARTY.md)
- [Developer and build instructions](docs/BUILDING.md) · [Release packages](https://github.com/img2vid/7KL-Audiobook-TTS/releases) · [Report a problem](https://github.com/img2vid/7KL-Audiobook-TTS/issues)



# Attribution and modifications

7KL Audiobook TTS is an independent GUI and audiobook production application, not an official IMS-Toucan release or an endorsement by the University of Stuttgart.

Engine: [IMS-Toucan](https://github.com/DigitalPhonetics/IMS-Toucan), pinned revision `3cc2094d9c7123336eda7e299ac0bc90319ca9ff`. Original copyright: most PyTorch modules © 2017 Johns Hopkins University (Shinji Watanabe); other upstream code © 2021 University of Stuttgart (Florian Lux), as stated in the upstream LICENSE. Upstream is Apache-2.0. The builder fetches the complete original source with its LICENSE, README, acknowledgements and citations intact. No upstream file is edited on disk by this project. Runtime compatibility overrides in worker.py are part of the wrapper, not changes to the upstream source.

New wrapper files: GPL-3.0-only, chosen for compatibility with GPL-licensed PyQt5; upstream Apache-2.0 components remain under their original license. Modified wrapper features include installer fixes, rebranding, GUI changes, audiobook project tools, editing, review, publishing, backups and tests. See CHANGELOG.md and THIRD_PARTY.md.

Official model repository: https://huggingface.co/Flux9665/ToucanTTS (Apache-2.0 per repository card; check specific assets and auxiliary model terms). Model files are fetched separately, not redistributed here.

No original attribution or citation is removed by the new name. Use only source books and reference recordings for which you have the necessary rights and permission.


# Third-party dependencies and distribution policy

The GitHub-ready source archive contains the new wrapper code, tests and build scripts only, plus license and attribution files. It does not ship dependency wheels, third-party binaries, model weights, or upstream code. The build downloads them for local installation.

| Component | Source / licensing information |
|---|---|
| IMS-Toucan | https://github.com/DigitalPhonetics/IMS-Toucan — Apache-2.0; original license and notices included in local build |
| PyQt5 | https://www.riverbankcomputing.com/software/pyqt/license — GPLv3/commercial; this wrapper uses GPLv3 |
| Qt | https://www.qt.io/licensing/ — terms depend on modules/distribution |
| eSpeak NG | https://github.com/espeak-ng/espeak-ng/tree/1.52.0 — GPL-3.0-or-later; pinned official MSI; retain licenses |
| FFmpeg via imageio-ffmpeg | https://github.com/imageio/imageio-ffmpeg and https://ffmpeg.org/legal.html — exact binary configuration determines obligations (may include GPL components) |
| PyTorch / torchaudio | https://github.com/pytorch/pytorch and https://github.com/pytorch/audio — original notices and third-party terms |
| uv | https://github.com/astral-sh/uv — Apache-2.0/MIT |
| CPython | https://www.python.org/downloads/ and https://github.com/astral-sh/python-build-standalone — original Python and bundled dependency terms |
| Inno Setup | https://jrsoftware.org/files/is/license.txt — compiler terms and runtime notices |
| Toucan models | https://huggingface.co/Flux9665/ToucanTTS — model card Apache-2.0; auxiliary assets have separate terms |
| SpeechBrain model | https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb — consult model card |
| Silero VAD | https://github.com/snakers4/silero-vad — consult pinned/current code and model license |

## Public binary releases: required manual review

Do not upload the generated EXE to a public GitHub Release merely because the source is GPL-compatible. The local installer contains many third-party wheels and binaries. Before redistributing it, inventory the actual installed versions (`dependencies.json` in stage), retain all required license and copyright notices, inspect the FFmpeg binary build configuration and license, provide complete corresponding source (including build scripts and modifications) for GPL components where required, satisfy applicable LGPL relinking/source obligations and other dependency-specific terms, and check the NVIDIA CUDA runtime redistribution conditions if using CUDA. Preserve third-party license files and the original upstream README/LICENSE. This is not a completed binary license audit. The source package is the recommended GitHub distribution until that review is complete. Model files are downloaded separately; do not upload model caches or recordings. The Windows online installer workflow publishes Actions artifacts containing only the wrapper source, its installation scripts and the Inno Setup-generated installer engine (not third-party wheels, runtime binaries or models). See the Inno Setup terms for the generated installer and compiler; the online installer downloads dependencies on the user's PC. This is distinct from redistributing the locally built full installer. The full installer remains subject to the audit above. Online Windows packages are now published to GitHub preview releases. Linux DEB/RPM packages contain wrapper scripts and source only and use system libraries; AppImage also embeds the official type2 runtime 20251108 (MIT and static dependency licenses; see its LICENSE and BUILD.md, supplied source archive and upstream build instructions). Flatpak includes eSpeak NG 1.52.0 and PortAudio 19.7.0 built from source, and depends on the separately distributed Freedesktop runtime. Exact source archives used by the Flatpak build and runtime source archive are attached alongside the packages; the manifest and build scripts are in the corresponding tagged source. Runtime dependencies downloaded to users' machines are not bundled. This is not a blanket legal audit of third-party runtime binaries; review the Inno Setup and AppImage runtime terms, including statically linked LGPL dependency source/relinking obligations, before treating the preview as a fully audited distribution.

## Version 3.2 bundled subset

Release package staging uses packaging/prepare_vendor.py. It includes the complete pinned unmodified IMS-Toucan source and upstream license, plus the original universal pypdf 5.9.0 (BSD-3-Clause), einops 0.7.0 (MIT), rich 13.4.2 (MIT) wheels and their original license notices. PyPI SHA-256 values are verified; source URLs and checksums are recorded in vendor/manifest.json. No other wheel is automatically approved.

Flatpak eSpeak NG builds use the exact Sonic source revision fbf75c3d6d846bad3bb3d456cbc5d07d9fd8c104 requested by upstream (Sonic upstream license retained). The eSpeak test-target guard and build settings are in linux/flatpak.json; source archives for eSpeak, Sonic and PortAudio accompany the published bundle. The Freedesktop SDK/runtime remains separately distributed.

The optional first-party Toucan core model pack is pinned to 8c2c37a4e6023508d26f2ca382b1585f7ba10fd9 and contains the original model card (Apache-2.0), applicable license and attribution, original files and SHA-256 records. No other model repository or datasets are bundled. This does not establish that all runtime dependencies or all model training data have been audited. Full bundled Windows installers remain local-build only until exact binary redistribution obligations can be satisfied.

## Version 3.3 embedded primary models

The same verified model pack now ships inside the six platform packages, with its original card, Apache-2.0 terms, attribution and per-file checksums. Optional model repositories (including SpeechBrain, Transphone and Silero) are fetched through the application's model manager rather than redistributed. Release assets are size-checked before upload. This is a selective redistribution policy, not an audit of the complete PyTorch, CUDA, Qt and FFmpeg binary stacks. PortAudio is configured with CMAKE_POLICY_VERSION_MINIMUM=3.5 to accommodate the Flatpak SDK; the exact source remains attached.

The original 7KL book-and-wave icon (7kl.svg and generated 7kl.ico) and icon generator are part of the GPL-3.0-only wrapper, not IMS-Toucan branding.

## 3.4.0 — expanded redistributable payload

The release builder uses an explicit version allowlist in packaging/prepare_vendor.py, verifies PyPI SHA-256 values, chooses compatible CPython 3.10 wheels, preserves their original archives and embedded notices, and records file-level origin, hash, version and size. Matching source archives are included for approved GPL/MPL packages. A native-code gate defers wheels that contain unreviewed binary components; this includes the major numerical/BLAS/LLVM stacks, Qt, FFmpeg and PyTorch/CUDA. The report not-bundled.json records skipped candidates. Local wheel candidates are supplied to the dependency resolver rather than forcibly installing incompatible versions. The original uv 0.8.22 and CPython 3.10.18 standalone archives are pinned by official release hashes, with original notices and links to exact upstream source/build trees. Python is not bundled if the archive lacks its license notices. Retain the full original archives and notices; review the exact runtime's embedded dependency and platform redistributable terms before treating the distribution as comprehensively audited. The package may be much smaller than the 2 GB ceiling; no padding or unapproved binaries are added. All release assets retain the size gate.
