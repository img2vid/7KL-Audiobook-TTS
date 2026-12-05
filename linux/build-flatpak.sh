#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
cd "$(dirname "$0")/.."
repo="$PWD"; dist="$repo/dist-flatpak"; work="$(mktemp -d)"
mkdir -p "$dist" "$work/app-source"
trap 'rm -rf "$work"' EXIT
id=io.github.img2vid.SevenKLAudiobookTTS
python3 packaging/prepare_vendor.py "$work/app-source/vendor"
cp ./*.py requirements-cpu.txt 7kl.svg LICENSE NOTICE.md THIRD_PARTY.md UPSTREAM-LICENSE.txt README.md linux/launch.sh "linux/$id.svg" "$work/app-source/"
sed 's/Terminal=true/Terminal=false/' linux/7kl-audiobook-tts.desktop > "$work/app-source/$id.desktop"
curl -fL --retry 3 https://codeload.github.com/espeak-ng/espeak-ng/tar.gz/refs/tags/1.52.0 -o "$work/espeak-ng-1.52.0-source.tar.gz"
curl -fL --retry 3 https://codeload.github.com/PortAudio/portaudio/tar.gz/refs/tags/v19.7.0 -o "$work/portaudio-19.7.0-source.tar.gz"
curl -fL --retry 3 https://codeload.github.com/waywardgeek/sonic/tar.gz/fbf75c3d6d846bad3bb3d456cbc5d07d9fd8c104 -o "$work/sonic-fbf75c3-source.tar.gz"
cp "$work/"*.tar.gz "$dist/"
espeak="$(sha256sum "$work/espeak-ng-1.52.0-source.tar.gz" | cut -d' ' -f1)"
portaudio="$(sha256sum "$work/portaudio-19.7.0-source.tar.gz" | cut -d' ' -f1)"
sonic="$(sha256sum "$work/sonic-fbf75c3-source.tar.gz" | cut -d' ' -f1)"
sed -e "s/SONIC_HASH/$sonic/g" -e "s/ESPEAK_HASH/$espeak/g" -e "s/PORTAUDIO_HASH/$portaudio/g" linux/flatpak.json > "$work/$id.json"
flatpak remote-add --user --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user --noninteractive -y flathub org.freedesktop.Platform//25.08 org.freedesktop.Sdk//25.08
cd "$work"
flatpak-builder --user --force-clean --disable-rofiles-fuse --repo="$work/repo" "$work/build" "$id.json"
flatpak build-bundle "$work/repo" "$dist/7KL-Audiobook-TTS-4.0.0-x86_64.flatpak" "$id" master --runtime-repo=https://flathub.org/repo/flathub.flatpakrepo
(cd "$dist"; sha256sum ./*.flatpak ./*.tar.gz > SHA256SUMS-flatpak.txt)
