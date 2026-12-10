#!/bin/bash
# Builds the Homewave package from src/.
# Run on Debian or Ubuntu (needs dpkg-deb). The package is written to dist/.
#
# Without settings it builds homewave_<version>_all.deb, which runs anywhere but has no AirPlay 2.
# packaging/build-airplay2.sh builds the AirPlay 2 programs for one system and calls this script with:
#   HW_EXTRA    a folder laid over the package (the AirPlay 2 programs in opt/homewave/airplay2)
#   HW_SUFFIX   added to the version, e.g. +ubuntu26.04
#   HW_ARCH     the architecture, e.g. amd64
#   HW_DEPENDS  packages the AirPlay 2 programs need, added to Depends
set -euo pipefail
cd "$(dirname "$0")"

command -v dpkg-deb >/dev/null || { echo "dpkg-deb not found. Run this on Debian or Ubuntu." >&2; exit 1; }

version=$(sed -n 's/^Version: //p' src/DEBIAN/control)
[ -n "$version" ] || { echo "No Version line in src/DEBIAN/control." >&2; exit 1; }
version="$version${HW_SUFFIX:-}"
arch="${HW_ARCH:-all}"

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -a src/. "$stage/"
[ -n "${HW_EXTRA:-}" ] && cp -a "$HW_EXTRA/." "$stage/"
find "$stage" \( -name .DS_Store -o -name '*.pyc' \) -delete
find "$stage" -name __pycache__ -type d -prune -exec rm -rf {} +

# the guide inside the package is this repository's README
mkdir -p "$stage/usr/share/doc/homewave"
cp README.md "$stage/usr/share/doc/homewave/README.md"

sed -i "s/^Version: .*/Version: $version/; s/^Architecture: .*/Architecture: $arch/" "$stage/DEBIAN/control"
if [ -n "${HW_DEPENDS:-}" ]; then
  sed -i "s/^Depends: .*/&, $HW_DEPENDS/" "$stage/DEBIAN/control"
fi

# standard permissions: everything readable, scripts and programs executable
find "$stage" -type d -exec chmod 755 {} +
find "$stage" -type f -exec chmod 644 {} +
find "$stage/opt/homewave" -type f | while read -r f; do
  case "$(head -c 4 "$f" | od -An -c | tr -d ' ')" in
    \#!*|177ELF) chmod 755 "$f" ;;
  esac
done
for s in postinst postrm prerm; do chmod 755 "$stage/DEBIAN/$s"; done

mkdir -p dist
out="dist/homewave_${version}_${arch}.deb"
dpkg-deb --root-owner-group -b "$stage" "$out"
echo
echo "Built $out"
( cd dist && sha256sum "$(basename "$out")" )
