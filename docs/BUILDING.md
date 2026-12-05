# Build 7KL Audiobook TTS (current Piper CPU edition)

The supported release pipeline is [windows-online.yml](../.github/workflows/windows-online.yml). It gates Windows and Linux packages on real CPU inference and regression tests. See the [README](../README.md) for installation and usage. The retired Toucan/CUDA documentation is preserved in [NEURAL-EDITION-HISTORY.md](NEURAL-EDITION-HISTORY.md).

## Windows x64

Install Python 3.10 with pip and use a writable source folder. Run BUILD_INSTALLER.cmd (or run the following in PowerShell from the source folder):

```powershell
python packaging/prepare_vendor.py vendor
powershell -ExecutionPolicy Bypass -File build.ps1 -Compute CPU
```

The local full installer is generated in dist. The public release workflow instead uses online-installer.iss with the bundled provider payload and installs remaining dependencies on the target PC. Do not publicly redistribute a full locally built runtime until its additional binary licensing obligations have been reviewed. See THIRD_PARTY.md. Original source archives and licenses must be retained.

## Linux x86-64

Install Python 3 with pip, curl, rpm, dpkg-deb and normal build utilities, then run:

```bash
bash linux/build-native.sh
```

For Flatpak install flatpak and flatpak-builder, then run:

```bash
bash linux/build-flatpak.sh
```

AppImage and native packages need host eSpeak NG, FFmpeg, XCB and Qt/OpenGL runtime libraries; the Flatpak includes eSpeak and needs the Freedesktop 25.08 runtime. See linux/build-native.sh for DEB/RPM dependencies. The release workflow checks every asset is below 2 GB.

## Tests

Install requirements-cpu.txt, eSpeak NG and any required host Qt libraries. Run:

```bash
python -m unittest test_worker test_audiobook test_production test_wide_languages test_narration_quality
```

The real voice tests require the starter voice in voices/ or the user's voice cache. The original optional pronunciation-model test uses SEVENKL_TEST_G2P=1; the real Piper phoneme bridge test additionally uses SEVENKL_TEST_PIPER_BRIDGE=1. No GPU is necessary.
