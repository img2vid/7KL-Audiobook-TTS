#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
cd "$(dirname "$0")/.."
repo="$PWD"
dist="$repo/dist-linux"
mkdir -p "$dist"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
version=4.2.1
id=io.github.img2vid.SevenKLAudiobookTTS
stage="$work/root"
app="$stage/usr/share/7kl-audiobook-tts"
mkdir -p "$app" "$stage/usr/bin" "$stage/usr/share/applications" "$stage/usr/share/icons/hicolor/scalable/apps"
cp ./*.py requirements-cpu.txt 7kl.svg LICENSE NOTICE.md THIRD_PARTY.md UPSTREAM-LICENSE.txt README.md "$app/"
python3 packaging/prepare_vendor.py "$app/vendor"
install -m 755 linux/launch.sh "$app/launch.sh"
printf '#!/bin/sh\nexec /usr/share/7kl-audiobook-tts/launch.sh "$@"\n' > "$stage/usr/bin/7kl-audiobook-tts"
chmod 755 "$stage/usr/bin/7kl-audiobook-tts"
install -m 644 linux/7kl-audiobook-tts.desktop "$stage/usr/share/applications/7kl-audiobook-tts.desktop"
install -m 644 "7kl.svg" "$stage/usr/share/icons/hicolor/scalable/apps/$id.svg"
mkdir -p "$stage/DEBIAN"
cat > "$stage/DEBIAN/control" <<EOF
Package: 7kl-audiobook-tts
Version: $version
Section: sound
Priority: optional
Architecture: amd64
Maintainer: 7KL Audiobook TTS contributors <noreply@github.com>
Depends: bash, curl, ca-certificates, tar, gzip, coreutils, util-linux, espeak-ng, libespeak-ng1, libgl1, libegl1, libxkbcommon-x11-0, libxcb-xinerama0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-xkb1, ffmpeg
Recommends: zenity
Description: Multilingual audiobook maker (online runtime setup)
 Installs the application and includes Piper and a starter voice; installs remaining CPU libraries on first launch.
EOF
dpkg-deb --root-owner-group --build "$stage" "$dist/7kl-audiobook-tts_${version}_amd64.deb"
dpkg-deb -I "$dist/7kl-audiobook-tts_${version}_amd64.deb"
rm -rf "$stage/DEBIAN"
rpmroot="$work/rpm"
mkdir -p "$rpmroot"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
cat > "$rpmroot/SPECS/7kl.spec" <<EOF
Name: 7kl-audiobook-tts
Version: $version
Release: 1
Summary: Multilingual audiobook maker (online runtime setup)
License: GPL-3.0-only AND GPL-3.0-or-later AND Apache-2.0 AND CC-BY-4.0 AND MIT AND BSD-3-Clause AND PSF-2.0
BuildArch: x86_64
AutoReqProv: no
Requires: bash, curl, ca-certificates, tar, gzip, coreutils, util-linux, espeak-ng, libglvnd-glx, libglvnd-egl, libxkbcommon-x11, xcb-util-wm, xcb-util-image, xcb-util-keysyms, xcb-util-renderutil
%description
Installs the application and fetches the CPU speech runtime on first launch.
%install
mkdir -p %{buildroot}
cp -a "$stage/usr" %{buildroot}/
%files
/usr/bin/7kl-audiobook-tts
/usr/share/7kl-audiobook-tts
/usr/share/applications/7kl-audiobook-tts.desktop
/usr/share/icons/hicolor/scalable/apps/$id.svg
EOF
rpmbuild --define "_topdir $rpmroot" --define '_build_id_links none' -bb "$rpmroot/SPECS/7kl.spec"
find "$rpmroot/RPMS" -name '*.rpm' -exec cp {} "$dist/" \;
rpm -qip "$dist/"*.rpm
# AppImage packages the same bundled wheelhouse and online runtime launcher.
appdir="$work/7KL.AppDir"
mkdir -p "$appdir"
cp -a "$stage/usr" "$appdir/"
cp "7kl.svg" "$appdir/$id.svg"
cp linux/7kl-audiobook-tts.desktop "$appdir/7kl-audiobook-tts.desktop"
cat > "$appdir/AppRun" <<'EOF'
#!/usr/bin/env bash
set -e
root="$(cd "$(dirname "$0")" && pwd)"
exec "$root/usr/share/7kl-audiobook-tts/launch.sh" "$@"
EOF
chmod 755 "$appdir/AppRun"
curl -fL --retry 3 https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage -o "$work/appimagetool"
curl -fL --retry 3 https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64 -o "$work/runtime"
curl -fL --retry 3 https://codeload.github.com/AppImage/type2-runtime/tar.gz/refs/tags/20251108 -o "$dist/type2-runtime-20251108-source.tar.gz"
tar -xOf "$dist/type2-runtime-20251108-source.tar.gz" type2-runtime-20251108/LICENSE > "$appdir/usr/share/7kl-audiobook-tts/APPIMAGE-RUNTIME-LICENSE"
chmod 755 "$work/appimagetool" "$work/runtime"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$work/appimagetool" --runtime-file "$work/runtime" "$appdir" "$dist/7KL-Audiobook-TTS-$version-x86_64.AppImage"
chmod 755 "$dist/"*.AppImage
(cd "$dist"; sha256sum ./*.deb ./*.rpm ./*.AppImage ./*.tar.gz > SHA256SUMS-linux.txt)
