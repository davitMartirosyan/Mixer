#!/usr/bin/env bash
# Package dist/VocalMixer.app as a drag-to-Applications disk image.
# Usage: installer/build_dmg.sh <version> <output-dir>
set -euo pipefail
VERSION="$1"
OUT="$2"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$(mktemp -d)/Vocal Mixer"
mkdir -p "$STAGE" "$OUT"
cp -R "$ROOT/dist/VocalMixer.app" "$STAGE/Vocal Mixer.app"
ln -s /Applications "$STAGE/Applications"
codesign --force --deep --sign - "$STAGE/Vocal Mixer.app" || true
hdiutil create -volname "Vocal Mixer $VERSION" -srcfolder "$STAGE" -fs HFS+ \
  -format UDZO -imagekey zlib-level=9 -ov "$OUT/VocalMixer-$VERSION-macos-arm64.dmg"
