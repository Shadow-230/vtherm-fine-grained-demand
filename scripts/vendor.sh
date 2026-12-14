#!/usr/bin/env bash
# Fetch a released VT's sources into vendor/ by the full commit its release tag points at, and
# link its integration into vendor/custom_components/ (the tests' path). The same script runs in
# CI and on the developer's machine (through scripts/env.sh); a tag moved later changes nothing.
#
# Usage: scripts/vendor.sh <owner/repository> <full commit> <folder under vendor/> <component>
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
repo="$1" commit="$2" folder="$3" component="$4"

case "$commit" in
    [0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]*) ;;
    *) echo "not a commit: '$commit'" >&2; exit 2 ;;
esac

target="$ROOT/vendor/$folder"
rm -rf "$target"
mkdir -p "$target" "$ROOT/vendor/custom_components"
curl -fsSL "https://github.com/$repo/archive/$commit.tar.gz" \
    | tar -xz -C "$target" --strip-components=1
ln -sfn "../$folder/custom_components/$component" "$ROOT/vendor/custom_components/$component"
test -f "$ROOT/vendor/custom_components/$component/manifest.json"
echo "$repo $commit -> vendor/$folder"
