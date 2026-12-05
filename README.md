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

**Not sure? Choose CPU.** No Vulkan is required. An NVIDIA GT 730 is not supported by the CUDA edition.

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

- [License](LICENSE) · [Attribution](NOTICE.md) · [Third-party licensing](THIRD_PARTY.md)
- [Developer and build instructions](docs/BUILDING.md) · [Release packages](https://github.com/img2vid/7KL-Audiobook-TTS/releases) · [Report a problem](https://github.com/img2vid/7KL-Audiobook-TTS/issues)

