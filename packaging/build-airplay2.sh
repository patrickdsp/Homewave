#!/bin/bash
# Builds the Homewave package with AirPlay 2 for the system this runs on: Ubuntu 26.04 or Debian 13,
# amd64 or arm64. Run as root in a clean container of that system, from the repository folder:
#
#   docker run --rm -v "$PWD:/src" -w /src ubuntu:26.04 bash packaging/build-airplay2.sh
#
# It builds pw-airplay (with Homewave's changes) and OwnTone's AirPlay 2 sender and its PTP clock into
# opt/homewave/airplay2, works out which system packages they need, and calls build.sh, which writes
# dist/homewave_<version>+<system>_<arch>.deb.
set -euo pipefail
cd "$(dirname "$0")/.."

# The source of both comes from vendor/ in this repository, so a build needs neither project online:
#   pw-airplay  https://github.com/superlemon57/pw-airplay at af3f63d119334d9178daf19542a11de2caa26f9f
#   OwnTone     https://github.com/owntone/owntone-server tag 29.3 (the version pw-airplay's engine patch is for)
PWA_TAR=vendor/pw-airplay-af3f63d.tar.gz
PWA_SHA=d74ec47f29d7b77bd32af6067f7753a1d24fa9d4cb0de30ca3a8fccced0fab24
OWNTONE_VERSION=29.3
OWNTONE_TAR=vendor/owntone-29.3.tar.gz
OWNTONE_SHA=b6677812d3535b9aab2889234ecff4b059d33723e94b3fb54e4e01a67a7bdabf
#   linuxptp    https://github.com/richardcochran/linuxptp tag v4.4 (0188667), for AES67 mode's clock
LINUXPTP_TAR=vendor/linuxptp-4.4.tar.gz
LINUXPTP_SHA=80ff7c6391a75da373dcecdf0c1fdcdd0211b0c7f829ba1a66ac14ba8b498dc4
PREFIX=/opt/homewave/airplay2

. /etc/os-release
system="$ID$VERSION_ID"
case "$system" in
  ubuntu26.04|debian13) ;;
  *) echo "Not a supported system for AirPlay 2: $system (Ubuntu 26.04 and Debian 13 are)." >&2; exit 1 ;;
esac

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q --no-install-recommends ca-certificates git build-essential dpkg-dev \
  autoconf automake libtool gettext autopoint gperf bison flex zlib1g-dev libconfuse-dev \
  libcurl4-gnutls-dev libsodium-dev libxml2-dev libsqlite3-dev libevent-dev libjson-c-dev libplist-dev \
  libavcodec-dev libavformat-dev libavfilter-dev libavutil-dev libswscale-dev libgnutls28-dev \
  libwebsockets-dev libavahi-client-dev libasound2-dev libgcrypt20-dev libunistring-dev \
  libpipewire-0.3-dev libsystemd-dev pkg-config

root=$PWD
work=$(mktemp -d)
extra=$(mktemp -d)
trap 'rm -rf "$work" "$extra"' EXIT

echo "$PWA_SHA  $PWA_TAR" | sha256sum -c --quiet
echo "$OWNTONE_SHA  $OWNTONE_TAR" | sha256sum -c --quiet
echo "$LINUXPTP_SHA  $LINUXPTP_TAR" | sha256sum -c --quiet

echo "==> pw-airplay"
mkdir "$work/pw-airplay" "$work/owntone"
tar xzf "$PWA_TAR" -C "$work/pw-airplay" --strip-components=1
(cd "$work/pw-airplay" && git apply "$OLDPWD/src/opt/homewave/airplay2/pw-airplay-homewave.patch")

echo "==> OwnTone $OWNTONE_VERSION"
tar xzf "$OWNTONE_TAR" -C "$work/owntone" --strip-components=1
cd "$work/owntone"
git apply "$work/pw-airplay/engine/owntone-$OWNTONE_VERSION.patch"
# Homewave: count the audio bytes sent to AirPlay 2 speakers, for the upload rate on the web page
git apply "$root/src/opt/homewave/airplay2/owntone-homewave.patch"
# libplist older than 2.4 has no plist_new_unix_date(): give it the same time in Apple's epoch (2001)
if ! grep -q plist_new_unix_date /usr/include/plist/plist.h; then
  sed -i 's/plist_new_unix_date(\([^)]*\))/plist_new_date((int32_t)((\1) - 978307200), 0)/' src/outputs/airplay.c
fi
autoreconf -fi >/dev/null 2>&1
./configure -q --prefix="$PREFIX/owntone" --disable-chromecast --disable-spotify --disable-mpd
(cd src/libairptp && ./configure -q --prefix="$PREFIX/owntone" --enable-daemon)
make -s -j"$(nproc)"
make -s install DESTDIR="$extra"
cd - >/dev/null

echo "==> pw-airplayd"
make -s -C "$work/pw-airplay"
install -Dm755 "$work/pw-airplay/pw-airplayd" "$extra$PREFIX/bin/pw-airplayd"
install -Dm644 "$work/pw-airplay/LICENSE" "$extra$PREFIX/LICENSE.pw-airplay"
install -Dm644 "$work/owntone/COPYING" "$extra$PREFIX/LICENSE.owntone"

# keep what the radio needs: the programs and the web interface files OwnTone loads
rm -rf "$extra$PREFIX/owntone/var" "$extra$PREFIX/owntone/etc" "$extra$PREFIX/owntone/share/man" \
  "$extra$PREFIX/owntone/share/doc"
programs=("$extra$PREFIX/bin/pw-airplayd" "$extra$PREFIX/owntone/sbin/owntone" "$extra$PREFIX/owntone/sbin/airptpd")
for p in "${programs[@]}"; do
  [ -x "$p" ] || { echo "missing after the build: $p" >&2; exit 1; }
  strip --strip-unneeded "$p"
done

echo "==> ptp4l (linuxptp 4.4) for AES67 mode"
mkdir "$work/linuxptp"
tar xzf "$LINUXPTP_TAR" -C "$work/linuxptp" --strip-components=1
(cd "$work/linuxptp" && git apply "$root/src/opt/homewave/ptp/linuxptp-homewave.patch" && make -s ptp4l)
install -Dm755 "$work/linuxptp/ptp4l" "$extra/opt/homewave/ptp/ptp4l"
install -Dm644 "$work/linuxptp/COPYING" "$extra/opt/homewave/ptp/LICENSE.linuxptp"
strip --strip-unneeded "$extra/opt/homewave/ptp/ptp4l"
programs+=("$extra/opt/homewave/ptp/ptp4l")

echo "==> Packages the programs need"
# only the libraries the programs link to directly; apt brings in what those need
deps=$(for p in "${programs[@]}"; do
  needed=$(objdump -p "$p" | awk '$1 == "NEEDED" {print $2}')
  ldd "$p" | awk '$2 == "=>" && $3 ~ /^\// {print $1, $3}' | while read -r soname path; do
    grep -qxF "$soname" <<<"$needed" || continue
    pkg=
    for f in "$path" "$(readlink -f "$path")" "/usr$path" "${path#/usr}"; do
      pkg=$(dpkg -S "$f" 2>/dev/null | grep -v '^diversion' | head -1 | cut -d: -f1) || true
      [ -n "$pkg" ] && break
    done
    if [ -n "$pkg" ]; then echo "$pkg"; else echo "$soname ($path)" >>"$work/unresolved"; fi
  done
done | sort -u | grep -v '^libc6$' | paste -sd, - | sed 's/,/, /g')
if [ -s "$work/unresolved" ]; then
  echo "no package found for:" >&2; cat "$work/unresolved" >&2; exit 1
fi
missing=$(for p in "${programs[@]}"; do ldd "$p"; done | grep 'not found' || true)
[ -z "$missing" ] || { echo "unresolved libraries: $missing" >&2; exit 1; }
echo "$deps"

HW_EXTRA="$extra" HW_SUFFIX="+$system" HW_ARCH="$(dpkg --print-architecture)" \
  HW_DEPENDS="libc6, avahi-utils, $deps" bash ./build.sh
