#!/usr/bin/env bash
# Wrap the PyInstaller output (dist/VocalMixer) into a single-file AppImage.
# Usage: installer/build_appimage.sh <version> <output-dir>
set -euo pipefail
VERSION="$1"
OUT="$2"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
APPDIR="$WORK/VocalMixer.AppDir"

mkdir -p "$APPDIR/usr/lib/vocalmixer" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/512x512/apps"
cp -a "$ROOT/dist/VocalMixer/." "$APPDIR/usr/lib/vocalmixer/"

cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/vocalmixer/VocalMixer" "$@"
RUN
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/vocalmixer.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Vocal Mixer
Comment=Split songs into vocals and instrumental and mix them live
Exec=VocalMixer %F
Icon=vocalmixer
Categories=AudioVideo;Audio;Music;
MimeType=audio/mpeg;audio/x-wav;audio/flac;audio/ogg;audio/mp4;
Terminal=false
X-AppImage-Version=$VERSION
DESK
cp "$APPDIR/vocalmixer.desktop" "$APPDIR/usr/share/applications/"
cp "$ROOT/assets/icon.png" "$APPDIR/vocalmixer.png"
cp "$ROOT/assets/icon.png" "$APPDIR/usr/share/icons/hicolor/512x512/apps/vocalmixer.png"
ln -sf vocalmixer.png "$APPDIR/.DirIcon"

TOOL="$WORK/appimagetool"
curl -fsSL -o "$TOOL" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
chmod +x "$TOOL"
mkdir -p "$OUT"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$OUT/VocalMixer-$VERSION-linux-x86_64.AppImage"
rm -rf "$WORK"
