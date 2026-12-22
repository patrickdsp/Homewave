#!/bin/bash
# Installs Homewave on this server, or updates it, and starts the setup:
#
#   curl -fsSL https://patrickdsp.github.io/Homewave/install.sh | bash
#
# It picks the package made for this system from the latest release (https://github.com/patrickdsp/Homewave/releases),
# checks it, and lets apt install it with everything it needs. Run it as the user who should run the radio.
set -euo pipefail

REPO=${HOMEWAVE_REPO:-https://github.com/patrickdsp/Homewave}

say() { printf '%s\n' "$@"; }
stop() { printf 'Homewave: %s\n' "$*" >&2; exit 1; }

get() {  # get URL FILE
  if command -v curl >/dev/null; then curl -fsSL --retry 3 -o "$2" "$1"; else wget -q -O "$2" "$1"; fi
}

latest() {  # the newest version, from where GitHub sends "the latest release" to
  if command -v curl >/dev/null; then
    curl -fsSLI --retry 3 -o /dev/null -w '%{url_effective}' "$REPO/releases/latest"
  else
    wget -q -S --spider "$REPO/releases/latest" 2>&1 | sed -n 's/^ *[Ll]ocation: *\([^ ]*\).*/\1/p' | tail -1
  fi | sed -n 's|.*/releases/tag/v||p' | tr -d '\r'
}

package() {  # the package for this system: AirPlay 2 is made for each one, and the general package has none
  local arch system=
  arch=$(dpkg --print-architecture)
  . "${OS_RELEASE:-/etc/os-release}"
  case "${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}" in  # also for systems made from these two
    resolute) system=ubuntu26.04 ;;
    trixie) system=debian13 ;;
  esac
  case "$arch" in amd64|arm64) ;; *) system= ;; esac
  if [ -n "$system" ]; then say "homewave_$1+${system}_$arch.deb"; else say "homewave_$1_all.deb"; fi
}

main() {
  local me version deb as_root=()
  command -v dpkg >/dev/null && command -v apt-get >/dev/null || stop "this works on Debian, Ubuntu and systems made from them."
  command -v curl >/dev/null || command -v wget >/dev/null || stop "curl or wget is needed: apt install curl"
  me=$(id -un)
  if [ "$(id -u)" = 0 ]; then
    me=${SUDO_USER:-}  # who runs the radio, when this was started with sudo
  else
    command -v sudo >/dev/null || stop "sudo is needed. Or run this as root, and then homewave-setup as the user who should run the radio."
    as_root=(sudo)
  fi

  # what comes in goes to a folder of its own, gone at the end; apt has to be able to read it
  dir=$(mktemp -d)
  trap 'rm -rf "$dir"' EXIT
  chmod 755 "$dir"

  version=${HOMEWAVE_VERSION:-$(latest)}
  [ -n "$version" ] || stop "the latest version could not be found. Is this server on the internet?"
  deb=$(package "$version")
  say "Homewave $version: $deb"
  case "$deb" in *_all.deb) say "There is no package with AirPlay 2 for this system, so this one is without. Everything else is the same." ;; esac
  get "$REPO/releases/download/v$version/$deb" "$dir/$deb" || stop "$deb could not be downloaded from $REPO/releases"
  get "$REPO/releases/download/v$version/SHA256SUMS" "$dir/SHA256SUMS" || stop "the list of checksums could not be downloaded."
  (cd "$dir" && grep -F "  $deb" SHA256SUMS | sha256sum -c --quiet) || stop "the package is not what it should be, so it was not installed. Try again."
  chmod 644 "$dir/$deb"

  say "Installing it with everything it needs (apt)..."
  "${as_root[@]}" apt-get update -q >/dev/null || say "The lists of packages could not be refreshed; going on with what is there."
  # stdin is this script when it comes from curl, so apt must not read it
  "${as_root[@]}" env HOMEWAVE_INSTALLER=1 DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$dir/$deb" </dev/null

  if [ -z "$me" ] || [ "$me" = root ]; then
    say "" "Homewave $version is installed. Now run, as the user who should run the radio (not root):" "    homewave-setup"
  elif [ -f "$(getent passwd "$me" | cut -d: -f6)/Homewave/config.json" ]; then
    say "" "Homewave $version is installed. Your settings are kept."
  elif [ "$(id -u)" != 0 ] && { : </dev/tty; } 2>/dev/null; then
    say ""
    homewave-setup </dev/tty
  else
    say "" "Homewave $version is installed. Now run, as $me (not with sudo):" "    homewave-setup"
  fi
}

main "$@"
