#!/usr/bin/env bash
# Put the VTherm Dashboard's released frontend into .tools/vtherm_dashboard/<version>/, to render
# the plugin in the real dashboard locally (the owner's consent of
# 2026-12-25): its release asset `vtherm_dashboard.zip` (Apache-2.0)
# from GitHub, checked against the SHA-256 written here — the one published with the release — so a
# changed download is refused, then unpacked into an empty folder. Only the browser tests run its
# files (frontend/e2e/), in the headless browser; nothing else runs them. Nothing outside the
# project is touched; a second run with the files in place does nothing.
#
# Usage: scripts/env.sh scripts/bootstrap_dashboard.sh
set -euo pipefail

VERSION="0.5.2"
SHA256="6c9de9504a8988089bd1d9622895b59cd3f8c97b58bf48b42913622151f5f7ea"
URL="https://github.com/bontiv/vtherm_dashboard/releases/download/v$VERSION/vtherm_dashboard.zip"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/.tools/vtherm_dashboard/$VERSION"
MARK="$DEST/.sha256" # written last: the folder is complete only with it

if [ -f "$MARK" ] && [ "$(cat "$MARK")" = "$SHA256" ]; then
    echo "The VTherm Dashboard $VERSION is already in .tools/vtherm_dashboard/$VERSION"
    exit 0
fi

mkdir -p "$ROOT/.tmp"
WORK="$(mktemp -d "$ROOT/.tmp/dashboard.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

curl -fsSL "$URL" -o "$WORK/vtherm_dashboard.zip"
if command -v sha256sum >/dev/null; then
    GOT="$(sha256sum "$WORK/vtherm_dashboard.zip" | cut -d' ' -f1)"
else
    GOT="$(shasum -a 256 "$WORK/vtherm_dashboard.zip" | cut -d' ' -f1)"
fi
if [ "$GOT" != "$SHA256" ]; then
    echo "The download's SHA-256 is $GOT, not $SHA256: refused" >&2
    exit 1
fi

# Unpacked into a new, empty folder, then moved into place whole; unzip keeps every file inside it.
mkdir "$WORK/unpacked"
unzip -q "$WORK/vtherm_dashboard.zip" -d "$WORK/unpacked"
rm -rf "$DEST"
mkdir -p "$(dirname "$DEST")"
mv "$WORK/unpacked" "$DEST"
echo "$SHA256" >"$MARK"
echo "The VTherm Dashboard $VERSION is in .tools/vtherm_dashboard/$VERSION"
