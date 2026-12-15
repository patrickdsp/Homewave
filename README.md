# Homewave for Plex 1.4.0

**[Download the latest version](https://github.com/patrickdsp/Homewave/releases/latest)** · **[Installation](#download--installation)** · **[Website](https://patrickdsp.github.io/Homewave/)** · **[Home Assistant](https://github.com/patrickdsp/homewave-ha)**

Homewave turns your Plex server into a radio for the whole house. Turn on a Bluetooth or AirPlay speaker and
the music starts: stations built from your own genres, styles and decades, with no app to open and no Play
button. Anyone at home can change the station from a phone or computer.

<img src="docs/images/player.png" alt="The web player" width="600">

## Features

### Plays by itself
- Starts when a Bluetooth or AirPlay speaker turns on.
- Pauses when the speaker turns off, and never jumps to another speaker.
- Carries on with the same song when the speaker is back.
- Schedule: change stations or switch off at set times.
- Night mode: gently cuts the bass at set times.

### Stations
- Built from the genres, styles and decades in your libraries.
- Create, edit and delete stations; your changes stay when stations are updated.
- Filter by genre, style and mood, and by year and rating rules like Plex's smart playlists.
- Plex playlists and your Favourites as stations.
- Turn a station into a Plex smart playlist.
- Tap Playlist to see what's coming up and jump to any song.

### More like this
- Similar songs, Similar albums and Same genre start a new radio from the song playing.
- Tap the album to carry on with the whole album from the song playing.
- Lyrics for the song playing.

### Ratings and search
- 0 to 5 stars, half stars included, saved in Plex.
- Plays count in Plex: a song that has played to 5% gets its play count and last played. Change the % or turn
  it off in Tools.
- The heart gives 5 stars in one tap.
- One search across all your libraries.

### Libraries and resume
- Each station picks its libraries: All, or only the ones you choose.
- Play shuffled, or in order: album by album, track by track.
- Resume carries on where you left off, in every album you started.
- Saved spots are forgotten when an album ends, or after 60 days (set in Tools).
- Ideal for audiobooks and DJ sets: one station per library, in order, with Resume on.

### Speakers
- One tap to switch between speakers, or to the browser you are using. Blue shows where it plays.
- Bluetooth speakers stay connected, so switching back is instant.
- AirPlay 2 (HomePod, a Mac and other AirPlay 2 speakers) built in, with pairing in the speaker list.
- Only the speakers you add are ever played to.
- Rename, disconnect, or remove and forget a speaker in the speaker list.
- A Bluetooth speaker the server lost its pairing with shows **Pair** in the speaker list.
- Drag the handles in the speaker list to set the order of the speaker buttons.
- Groups: drag AirPlay 2 speakers into a group and they play in sync, as one speaker.
- AES67: one 2-channel stream to AES67 and RAVENNA gear, at 44.1 to 192 kHz. It follows your network's rate
  and PTP clock by itself, and never becomes the clock master. See [AES67](#aes67).
- Line out: the server's own audio outputs (line out, HDMI, a USB interface) as speakers.

### Steady sound
- Real-time priority, so a busy Plex scan does not break up the music.
- The best Bluetooth codec, a lighter one on a weak signal, and back once the signal is strong.
- Signal strength for every Bluetooth speaker.

### Web player and terminal
- The web player works in any browser at home, phones included.
- The `homewave` command shows the same layout in a terminal, for example over SSH, with every key listed at the
  bottom.
- `homewave-report` gathers what is needed when asking for help, with passwords left out.

### Home Assistant
- Homewave as a media player in Home Assistant, with the [Homewave integration](https://github.com/patrickdsp/homewave-ha):
  what plays, the controls, volume, stations, the speaker or group, night mode and the More like this buttons.
- Home Assistant finds Homewave on the network by itself. Turn that off in **Tools**.
- Through Home Assistant's HomeKit Bridge it can show in Apple Home too.

<table>
  <tr>
    <td><img src="docs/images/player-full.png" alt="The full player with Track details, speakers and System details"></td>
    <td><img src="docs/images/stations.png" alt="Radio stations"></td>
    <td><img src="docs/images/system.png" alt="Speaker management"></td>
    <td><img src="docs/images/edit-stations.png" alt="Editing a station"></td>
    <td><img src="docs/images/terminal.png" alt="Terminal screen"></td>
    <td><img src="docs/images/phone.png" alt="Phone display"></td>
    <td><img src="docs/images/lock.png" alt="Lock screen controls"></td>
  </tr>
  <tr>
    <td align="center">Full player</td>
    <td align="center">Radio stations</td>
    <td align="center">Speaker management</td>
    <td align="center">Editing a station</td>
    <td align="center">Terminal screen</td>
    <td align="center">Phone display</td>
    <td align="center">Lock screen</td>
  </tr>
</table>

## Good to know
- Homewave plays to one speaker, or one group of AirPlay 2 speakers in sync, at a time.
- AirPlay 2 comes with the packages for Ubuntu 26.04 and Debian 13. It is tested with a Mac's AirPlay Receiver;
  other AirPlay 2 speakers are expected to work.
- AirPlay speakers on another network (VLAN) need mDNS forwarded by your router.
- AirPlay 2 and AES67 both use the PTP ports, so one of them runs at a time. AirPlay is the default; switch in
  **Tools**. AES67 is tested on a RAVENNA network; other AES67 gear is expected to work.

## Changelog
- **1.4.0** (2026-12-15): AES67 output for AES67 and RAVENNA gear, 44.1 to 192 kHz, following the network's rate
  and clock. The server's own line out as a speaker. Check ports in Tools.
- **1.3.11 to 1.3.13** (2026-12-15): Groups of AirPlay 2 speakers that play in sync; drag speakers to order
  them or into a group. Moods, and year and rating rules like Plex's, for stations and decades. Plays count in
  Plex. Home Assistant finds Homewave by itself. Terminal keys match the buttons.
- **1.3.8 to 1.3.10** (2026-12-12): Lock screen controls on iPhone and iPad: Next, Back, Play, Pause and scrubbing,
  with the stream still lossless. Bluetooth pairings are saved on every server, and a speaker that lost its pairing
  gets a **Pair** button. The speaker list keeps up with connections.
- **1.3.0 to 1.3.7** (2026-12-11): Stations pick their libraries, play shuffled or in order, and resume in every
  album you started. Separate libraries became stations. Tap Playlist to see what's coming up and jump to any song.
- **1.2.33 to 1.2.35** (2026-12-10): The browser terminal page is removed; the `homewave` command stays.
- **1.2.1 to 1.2.32** (2026-12-10): AirPlay 2 built in, with pairing. One tap to switch speakers, steadier
  Bluetooth sound and `homewave-report`.
- **1.2.0** (2026-12-10): AirPlay 2 speakers, as an add-on.
- **1.1.0 to 1.1.6** (2026-12-08 to 2026-12-10): Renamed from Plex Radio Player to Homewave. Star ratings and Plex
  smart playlists from stations.
- **1.0.11 to 1.0.14** (2026-12-08): First release on GitHub.

## Download & installation

### 1. Install the package
1. Download the package for your server from the
   [latest release](https://github.com/patrickdsp/Homewave/releases/latest):

   | your server | package |
   |---|---|
   | Ubuntu 26.04, PC (amd64) | `homewave_<version>+ubuntu26.04_amd64.deb` |
   | Ubuntu 26.04, ARM such as a Raspberry Pi 4 or 5 (arm64) | `homewave_<version>+ubuntu26.04_arm64.deb` |
   | Debian 13, PC (amd64) | `homewave_<version>+debian13_amd64.deb` |
   | Debian 13, ARM (arm64) | `homewave_<version>+debian13_arm64.deb` |
   | any other Debian or Ubuntu (no AirPlay 2) | `homewave_<version>_all.deb` |

   To see which one fits: `. /etc/os-release; echo "$ID $VERSION_ID $(dpkg --print-architecture)"`
2. On your Plex server, in the folder you downloaded it to, run (with the file name you downloaded):

   ```bash
   sudo apt install ./homewave_<version>+ubuntu26.04_amd64.deb
   ```

   APT installs everything the radio needs, including mpv, PipeWire and BlueZ.

### 2. Run setup
Run setup as the Linux user who should run the radio. **Do not use sudo.**

```bash
homewave-setup
```

The wizard asks about:
- **Plex:** your server address and sign-in. If the Plex token cannot be read from the server on this machine,
  it shows a QR code and a link: scan the code with your phone or open the link, sign in to Plex and approve access.
- **Libraries:** which Plex music libraries to use. Each station then picks its own on the player page.
- **Stations:** created from the genres and styles in your libraries.
- **Bluetooth speakers:** optional.
- **Web page:** the web player's network and port.
- **Real-time priority** for the sound (needs your password), so busy programs such as Plex cannot break it up.
  It takes effect after the next restart of the server. Updating sets it up by itself for existing users.

Press Enter at any question to accept the suggested answer in brackets. At the end, setup starts the radio
services and shows the address of the web player, using this machine's network address.

### 3. Open the ports
Incoming ports on the radio server:

| port | used for |
|---|---|
| 7682/tcp | web player page (can be changed in setup) |
| 5353/udp | finding AirPlay speakers, AES67 (RAVENNA) streams and Home Assistant (mDNS) |
| 6001-6002/udp | AirPlay control and timing, sent back by the speaker |
| 319-320/udp | AirPlay 2 or AES67 clock (PTP) |
| 6011-6012/udp | AirPlay 2 control and timing, sent back by speakers that use NTP timing (a Mac) |
| 9875/udp | AES67: other streams' announcements (SAP), for the Auto rate |

The AES67 stream itself only goes out (multicast, UDP 5004), so it needs no open port.

Bluetooth needs no network ports. PipeWire uses ports 6001 and 6002 first, and moves up one port only if one is
already in use.

If UFW is enabled, setup offers to open them for your local network; `homewave-setup ports` does it again at any
time, and **Tools > Check ports** shows which are open. By hand, with `<local-network>` replaced by your own
network:

```bash
sudo ufw allow from <local-network> to any port 7682 proto tcp
sudo ufw allow from <local-network> to any port 5353,6001:6002,319,320,9875,6011,6012 proto udp
```

### AirPlay 2 speakers
The packages for Ubuntu 26.04 and Debian 13 include AirPlay 2 support, ready to use. It is built on
[pw-airplay](https://github.com/superlemon57/pw-airplay) and the AirPlay 2 sender of
[OwnTone](https://github.com/owntone/owntone-server), with Homewave's changes. AirPlay 2 speakers on your network
appear by themselves; nothing else needs installing.

Open **System details > Speakers** on the web player. AirPlay 2 speakers are listed as "AirPlay 2". Add one: the
radio sends it a few seconds of a tone too quiet to hear, to test it. If it asks to be paired, a field for its
password or PIN appears next to it. Enter it and press **Pair**, and accept on the speaker if it asks. This is
needed once per speaker, and only for speakers that ask. To see or change a saved password or PIN later, press
**Password** next to the speaker.
- **A Mac:** in System Settings > General > AirDrop & Handoff, turn on AirPlay Receiver, set "Allow AirPlay for"
  to "Anyone on the same network" or "Everyone", turn on **Require password** and enter that password in
  Homewave. A Mac is set to NTP timing automatically.
- **Other speakers:** enter the PIN the speaker shows, if it shows one.

The settings, including saved speaker passwords, are in `~/Homewave/airplay2.conf`. To check on it:

```bash
systemctl --user status homewave-airplay2 homewave-airplay2-engine
```

### AES67
For AES67 and RAVENNA gear (Dante gear with AES67 turned on too). In **Tools**, set **Output for network
speakers** to **AES67**. AirPlay is switched off completely, and **AES67** is added to the speakers. Switching
back to AirPlay unloads AES67 the same way.

- **The stream:** 2 channels (Left and Right), 24-bit, multicast, announced on the network (SAP) as
  "Homewave on" and the server's name. Subscribe to it on your receiver or in your network manager.
- **Rate:** **Auto** follows the rest of the network. When another stream changes rate, Homewave follows at once,
  so it never holds the network back. A fixed rate from 44.1 to 192 kHz can be picked in **Tools** instead. At
  176.4 and 192 kHz, songs above 48 kHz are converted down to 48 kHz first (a PipeWire limit).
- **Clock:** follows your network's PTP master (domain 0) and never becomes the master. **Tools** shows whether
  it is following. The packages for Ubuntu 26.04 and Debian 13 include a ptp4l that also follows masters that
  announce the lowest rank (class 255), as some RAVENNA gear does; the `_all` package uses the system's ptp4l,
  which ignores those masters.
- **Network card:** the one multicast goes out of. To pick another, add `"aes67_iface": "<card>"` to
  `config.json`.

To check on it:

```bash
systemctl --user status homewave-aes67; systemctl status homewave-ptp
```

### Updating
Download the newer package from the [latest release](https://github.com/patrickdsp/Homewave/releases/latest)
and install it the same way:

```bash
sudo apt install ./homewave_<new-version>+ubuntu26.04_amd64.deb
```

Use the same kind of package as before (see the table above). Your settings are kept. The update restarts the web page and the radio, which carries on from where it was, so
the new version is running straight away.

Coming from Plex Radio Player (the old name)? Install Homewave the same way. APT removes Plex Radio Player,
your settings move from `~/Plex-Radio` to `~/Homewave`, and the radio turns back on by itself. If you were not
logged in to the server at the time, run `homewave-setup` once afterwards.

### Uninstalling
```bash
homewave-uninstall
```

This turns off the radio for your user, asks whether to delete your settings and track lists in `~/Homewave`,
and offers to remove the program.

To remove only the program and keep `~/Homewave`:

```bash
sudo apt remove homewave
```

If you install the program again, it can use the existing settings.

## Commands

| command | what it does |
|---|---|
| `homewave` | show the radio in the current terminal, for example over SSH |
| `homewave-setup` | run setup again, or one part of it: `libraries`, `stations`, `speakers`, `network` or `ports` |
| `homewave-setup signin` | sign in to Plex again (shows the QR code) |
| `homewave-recache` | rebuild years, stations and all station track lists |
| `homewave-stations` | list the stations |
| `homewave-report` | one report of the radio's state and recent logs, to paste when asking for help (passwords and pairing keys left out); `homewave-report 60` covers the last 60 minutes |
| `homewave-uninstall` | turn off the radio and run the uninstall |

Restart the radio, keeping its current playback position:

```bash
systemctl --user restart homewave
```

Restart the web player:

```bash
systemctl --user restart homewave-gui
```

## Station entries

| entry | meaning |
|---|---|
| `Rock` | include a genre |
| `style:Name` | include a style |
| `-Name` | exclude a genre |
| `-style:Name` | exclude a style |
| `mood:Name` | include a mood (of the track, its album or its artist) |
| `-mood:Name` | exclude a mood |
| `years:1970-1979` | year is between 1970 and 1979 |
| `year:=1975`, `year:!=1975`, `year:>1975`, `year:<1975` | year is, is not, is greater than, is less than |
| `rating:=4`, `rating:!=4`, `rating:>2`, `rating:<5` | rating is, is not, is greater than, is less than, in stars (half stars allowed) |
| `playlist:<Plex playlist id>` | use a Plex playlist |

Year and rating rules work on their own, or combined with genres, styles and moods. A station matches all its
rules. Unrated tracks match no rating rule.

## Configuration and files

| location | contents |
|---|---|
| `/opt/homewave/` | the program |
| `/usr/lib/systemd/user/homewave-*` | user services (one set per user who runs setup) |
| `/etc/pipewire/` | audio settings |
| `/etc/wireplumber/` | audio settings and AirPlay discovery |
| `~/Homewave/config.json` | settings for Plex, libraries, web page, schedule, night mode and playlists |
| `~/Homewave/stations.json` | station definitions |
| `~/Homewave/station-opts.json` | each station's libraries, order and resume |
| `~/Homewave/spots.json` | saved spots in albums, for In order stations with Resume on |
| `~/Homewave/speakers.json` | the speakers, in the order of the speaker buttons |
| `~/Homewave/token` | Plex sign-in token: keep this file private |
| `~/Homewave/airplay2.conf` | AirPlay 2 settings, including saved speaker passwords: keep it private |
| `~/Homewave/aes67.conf` | the AES67 stream, written by Homewave while AES67 is on |
| `/etc/linuxptp/homewave-ptp4l.conf` | the AES67 clock (PTP), follower only |
| `~/Homewave/README.md` | this guide, copied here by setup and updates |
| `~/Homewave/...` | generated track lists, years, playback positions and the web page certificate |

`config.json` is safe to edit by hand. Schedule and night mode changes are picked up automatically. Other changes
need a restart of the web player (`systemctl --user restart homewave-gui`). To stop counting plays in Plex, add
`"plex_plays": false`.

## Building from source

The program is Python, shell and systemd files under `src/`. To build the package on Debian or Ubuntu (needs
`dpkg-deb`):

```bash
./build.sh
```

The package is written to `dist/` and the script prints its SHA-256 checksum. The version comes from
`src/DEBIAN/control`, and the guide inside the package is this README. This builds the `_all` package, without
AirPlay 2.

A package with AirPlay 2 is built for one system at a time, in a clean container of that system (with Docker):

```bash
docker run --rm -v "$PWD:/src" -w /src ubuntu:26.04 bash packaging/build-airplay2.sh
```

On GitHub, publishing a release builds all packages and attaches them to the release by itself.

### Layout
- `src/opt/homewave/` - the program
- `src/usr/lib/systemd/user/` - user services and timers
- `src/etc/pipewire/`, `src/etc/wireplumber/` - audio and Bluetooth settings
- `src/usr/bin/` - the commands (links to the program)
- `src/opt/homewave/airplay2/` - Homewave's changes to pw-airplay and the default AirPlay 2 settings
- `src/opt/homewave/ptp/` - Homewave's change to linuxptp's ptp4l, for AES67
- `src/etc/linuxptp/` - the AES67 clock settings
- `packaging/build-airplay2.sh` - builds a package with AirPlay 2 for one system
- `vendor/` - the source of pw-airplay, OwnTone and linuxptp that the AirPlay 2 and AES67 programs are built
  from, so builds do not depend on those projects being online
- `.github/workflows/release.yml` - builds all packages and attaches them when a release is published
- `src/DEBIAN/` - package information and the install and remove scripts
- `docs/images/` - the screenshots in this guide

## Licence
[`LICENSE`](LICENSE) - GNU General Public License v3.

The packages with AirPlay 2 include pw-airplay and OwnTone (in `/opt/homewave/airplay2`), both under the GNU
General Public License v2 or later; their licences are included there, and their source is in `vendor/`. They also include ptp4l from linuxptp (in
`/opt/homewave/ptp`), under the GNU General Public License v2 or later, with its licence and source likewise.

Homewave works with Plex. Plex is a trademark of Plex, Inc. This program is not made by or affiliated with
Plex, Inc.
