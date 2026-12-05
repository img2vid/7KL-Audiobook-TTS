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

Choose the **4.0.0 Piper CPU** preview. The older Toucan/CUDA releases are historical versions. No GPU, Vulkan, CUDA, PyTorch or neural training is required in 4.0.

## Make an audiobook

1. Install the program and launch it.
2. In **Speech & batch**, choose **piper** (default), select the included English voice and generate a short sample. Piper and its CPU inference engine are included; eSpeak is the optional backup.
3. In **Audiobook studio**, select your book and project folder. Use 150-character segments, 1–2 CPU threads, MP3 at 64 kbps, and a drive with enough free space.
4. Start narration, pause after a segment, and resume later. Use Script editor to correct individual segments and Publishing to export or merge parts.

For other languages, open **Models & tools**, disable offline mode, refresh the online voice catalog, enter a voice ID and download it. Or select a local .onnx voice with its matching .onnx.json configuration. Voice licenses vary; read the downloaded model card. Piper supports only its available voice models; eSpeak has its own broader voice list. The former 7,000-language Toucan catalog is no longer provided.

## Older PCs

Piper uses CPU ONNX Runtime, with a maximum of two inference threads and bounded segments. eSpeak uses a very small CPU speech synthesizer with a more robotic sound. No automatic engine switching occurs. If existing audio is bad, open the project, select the desired engine and voice in Speech & batch, then click **Change voice / regenerate project**. This deletes old audio only after confirmation, retains imported text and makes all segments pending again. Back up first.

The installer still fetches smaller dependencies such as Qt, NumPy and FFmpeg if needed. Piper, CPU ONNX Runtime and one English voice are bundled. Linux may need host libraries or the Flatpak runtime. Keep at least a few GB of free space; rendering pauses if space becomes too low. Intermediate WAV files require roughly 173 MB per hour. Actual performance on older PCs varies.

## Features

TXT, text PDF, EPUB, DOCX, HTML, Markdown, FB2 and subtitle import; resumable long-book generation; segment editor; replacements; review notes; MP3/WAV/M4B/FLAC/Ogg/Opus; chapter titles; transcripts; backups; project integrity checks.

Uninstall Windows through Settings → Apps → Installed apps. Existing audiobook projects and model caches are kept. Linux uses the package manager, Flatpak uninstall or deleting the AppImage. The new Windows edition installs separately from older Toucan editions.

## License

GPL-3.0-only wrapper; Piper GPL-3.0-or-later; ONNX Runtime MIT; eSpeak NG GPL-3.0-or-later. Original notices and Piper/eSpeak source archives accompany the bundled components; ONNX Runtime's exact source revision is linked. See [NOTICE](NOTICE.md), [third-party terms](THIRD_PARTY.md), [historical engine attribution](docs/NEURAL-EDITION-HISTORY.md) and [issues](https://github.com/img2vid/7KL-Audiobook-TTS/issues). This is a preview, not a guarantee of hardware compatibility or a complete third-party legal audit.
