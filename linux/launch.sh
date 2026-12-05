#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -Eeuo pipefail
source_dir="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)"
base="${XDG_DATA_HOME:-$HOME/.local/share}/7kl-audiobook-tts"
mkdir -p "$base"
export TOUCAN_DATA="${TOUCAN_DATA:-$base/data}"
export UV_PYTHON_INSTALL_DIR="$base/python"
export UV_CACHE_DIR="$base/uv-cache"
export UV_LINK_MODE=copy UV_PYTHON_INSTALL_BIN=0
export PYTHONUTF8=1 PYTHONUNBUFFERED=1
export PATH="$base/tools:$PATH"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
if [[ -n "${FLATPAK_ID:-}" ]]; then
  export PHONEMIZER_ESPEAK_LIBRARY=/app/lib/libespeak-ng.so.1
  export ESPEAK_DATA_PATH=/app/share
fi
if [[ "$(uname -m)" != x86_64 ]]; then echo "Only x86_64 is supported." >&2; exit 1; fi
mkdir -p "$base/tools"
log="$base/setup.log"
# Preserve the user's terminal and keep a setup log even for desktop launches.
exec > >(tee -a "$log") 2>&1
trap 'echo "Setup failed. See $log"; if command -v zenity >/dev/null 2>&1; then zenity --error --text="7KL setup failed. See $log" 2>/dev/null || true; fi' ERR
exec 9>"$base/setup.lock"
flock 9
commit=3cc2094d9c7123336eda7e299ac0bc90319ca9ff
# Use a content-specific application directory; the AppImage mount is read-only.
revision="$(cd "$source_dir" && { sha256sum ./*.py launch.sh; if [[ -f vendor/manifest.json ]]; then sha256sum vendor/manifest.json; fi; } | sha256sum | cut -c1-16)"
app="$base/app-$revision"
mkdir -p "$app"
cp -f "$source_dir"/*.py "$source_dir/7kl.svg" "$source_dir"/LICENSE "$source_dir"/NOTICE.md "$source_dir"/THIRD_PARTY.md "$source_dir"/UPSTREAM-LICENSE.txt "$app/"
if [[ ! -x "$base/tools/uv" ]]; then
  t="$(mktemp -d)"
  if [[ -f "$source_dir/vendor/runtime/uv-x86_64-unknown-linux-gnu.tar.gz" ]]; then
    cp "$source_dir/vendor/runtime/uv-x86_64-unknown-linux-gnu.tar.gz" "$t/uv.tar.gz"
  else
    curl --fail --location --retry 3 -o "$t/uv.tar.gz" https://github.com/astral-sh/uv/releases/download/0.8.22/uv-x86_64-unknown-linux-gnu.tar.gz
  fi
  tar -xzf "$t/uv.tar.gz" -C "$t"
  install -m 755 "$t/uv-x86_64-unknown-linux-gnu/uv" "$base/tools/uv"
  rm -rf "$t"
fi
if [[ ! -f "$app/upstream/Utility/language_list.md" ]]; then
  t="$(mktemp -d)"
  if [[ -f "$source_dir/vendor/IMS-Toucan-$commit.tar.gz" ]]; then
    cp "$source_dir/vendor/IMS-Toucan-$commit.tar.gz" "$t/upstream.tar.gz"
  else
    curl --fail --location --retry 3 -o "$t/upstream.tar.gz" "https://codeload.github.com/DigitalPhonetics/IMS-Toucan/tar.gz/$commit"
  fi
  tar -xzf "$t/upstream.tar.gz" -C "$t"
  rm -rf "$app/upstream"
  mv "$t/IMS-Toucan-$commit" "$app/upstream"
  rm -rf "$t"
fi
compute="${SEVENKL_COMPUTE:-cpu}"
case "$compute" in cpu) index=https://download.pytorch.org/whl/cpu;; cuda) index=https://download.pytorch.org/whl/cu121;; *) echo 'SEVENKL_COMPUTE must be cpu or cuda'; exit 2;; esac
if [[ -n "${FLATPAK_ID:-}" && "$compute" == cuda ]]; then echo 'Flatpak is CPU-only in this release'; exit 2; fi
printf "%s\n" "$compute" > "$app/compute.txt"
venv="$base/venv-$compute-$revision"
if [[ ! -f "$venv/.ready" ]]; then
  echo "Preparing 7KL $compute Python environment (internet required)."
  wheel_args=()
  if [[ -d "$source_dir/vendor/wheels" ]]; then wheel_args=(--find-links "$source_dir/vendor/wheels"); fi
  if [[ -f "$source_dir/vendor/runtime/python.tar.gz" ]]; then
    pyroot="$base/python-bundled-$revision"
    if [[ ! -x "$pyroot/python/bin/python3.10" ]]; then
      mkdir -p "$pyroot"
      tar -xzf "$source_dir/vendor/runtime/python.tar.gz" -C "$pyroot"
    fi
    uv venv --python "$pyroot/python/bin/python3.10" "$venv"
  else
    uv python install 3.10 --no-bin
    uv venv --python 3.10 --managed-python "$venv"
  fi
  uv pip install --python "$venv/bin/python" torch==2.4.0 torchaudio==2.4.0 --index-url "$index" "${wheel_args[@]}"
  grep -Ev '^(torch|torchaudio|huggingface-hub)[~=<>!]' "$app/upstream/requirements.txt" > "$app/requirements-linux.txt"
  printf '%s\n' 'huggingface-hub==0.30.2' 'pyarrow==14.0.2' 'fsspec==2024.12.0' 'setuptools<81' 'pypdf==5.9.0' 'imageio-ffmpeg==0.6.0' >> "$app/requirements-linux.txt"
  uv pip install --python "$venv/bin/python" -r "$app/requirements-linux.txt" "${wheel_args[@]}"
  if [[ -d "$source_dir/vendor/licenses" ]]; then
    cp -a "$source_dir/vendor/licenses" "$app/ThirdPartyLicenses"
    cp "$source_dir/vendor/manifest.json" "$source_dir/vendor/not-bundled.json" "$app/"
  fi
  uv pip check --python "$venv/bin/python"
  (
    cd "$app/upstream"
    "$venv/bin/python" -c 'import torch, torchaudio, soundfile, speechbrain, gradio, transphone; from phonemizer.backend import EspeakBackend; assert EspeakBackend.is_available(), "Install eSpeak NG shared library"; from InferenceInterfaces.ToucanTTSInterface import ToucanTTSInterface'
  )
  (cd "$app"; QT_QPA_PLATFORM=offscreen "$venv/bin/python" -c 'from PyQt5.QtWidgets import QApplication;from desktop import Window; a=QApplication([]);w=Window();assert len(w.langs)>7000')
  touch "$venv/.ready"
fi
if [[ -f "$source_dir/vendor/core-models.zip" && ! -f "$app/ModelPack/manifest.json" ]]; then
  echo 'Extracting bundled speech models (no model download)'
  "$venv/bin/python" -m zipfile -e "$source_dir/vendor/core-models.zip" "$app"
fi
if command -v ffmpeg >/dev/null 2>&1; then export IMAGEIO_FFMPEG_EXE="$(command -v ffmpeg)"; fi
flock -u 9
exec 9>&-
cd "$app"
exec "$venv/bin/python" desktop.py "$@"
