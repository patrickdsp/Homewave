#!/bin/bash
# Builds the Homewave package from src/.
# Run on Debian or Ubuntu (needs dpkg-deb). The package is written to dist/.
set -euo pipefail
cd "$(dirname "$0")"

command -v dpkg-deb >/dev/null || { echo "dpkg-deb not found. Run this on Debian or Ubuntu." >&2; exit 1; }

version=$(sed -n 's/^Version: //p' src/DEBIAN/control)
[ -n "$version" ] || { echo "No Version line in src/DEBIAN/control." >&2; exit 1; }

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -a src/. "$stage/"
find "$stage" \( -name .DS_Store -o -name '*.pyc' \) -delete
find "$stage" -name __pycache__ -type d -prune -exec rm -rf {} +

# the guide inside the package is this repository's README
mkdir -p "$stage/usr/share/doc/homewave"
cp README.md "$stage/usr/share/doc/homewave/README.md"

# standard permissions: everything readable, scripts executable
find "$stage" -type d -exec chmod 755 {} +
find "$stage" -type f -exec chmod 644 {} +
find "$stage/opt/homewave" -type f | while read -r f; do
  if [ "$(head -c 2 "$f")" = "#!" ]; then chmod 755 "$f"; fi
done
for s in postinst postrm prerm; do chmod 755 "$stage/DEBIAN/$s"; done

mkdir -p dist
out="dist/homewave_${version}_all.deb"
dpkg-deb --root-owner-group -b "$stage" "$out"
echo
echo "Built $out"
( cd dist && sha256sum "homewave_${version}_all.deb" )
