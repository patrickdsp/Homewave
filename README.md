# Homewave for Plex 1.2.35

**[Download the latest version](https://github.com/patrickdsp/Homewave/releases/latest)** · **[Installation](#download--installation)** · **[Building from source](#building-from-source)**

Homewave is a headless radio player for your Plex music. It runs on your Plex server with no screen or app of
its own, finds your Bluetooth and AirPlay speakers and starts playing by itself: no app to open, no album or
playlist to choose, no Play button. Your phone, tablet and computer stay free for everything else.

Stations are built from the genres, styles and decades in your own libraries. A web player, and the `homewave`
command in a terminal, are there for when you do want to change something.

Plexamp is a music player, for browsing and choosing your music. Homewave is a radio station: switch it
on and let it play. They are not competing products, and they work side by side.

<img src="docs/images/player.png" alt="The web player" width="600">

## Features

### Plays by itself
- Turn on a Bluetooth or AirPlay speaker and the radio connects and starts playing. After setup there is no app
  to open, no web page to visit and no Play button to press.
- Turn the speaker off and the music pauses on a silent output ("Homewave-no-speaker"); it never moves to
  another speaker. After 10 seconds the radio stops and saves its place, and the same song carries on when the
  speaker is back.
- Schedule: switch stations or turn the radio off at set times.
- Night mode: lowers the bass at set times with a low shelf filter, by an amount you choose.

### Stations
- Generated from a built-in map of music genres and styles. Genres and styles the map does not know are
  matched by keyword; anything still unmatched is listed.
- A station is kept when it has at least `min_tracks` tracks (30 by default).
- Decade and year-range stations, on their own or combined with a genre.
- Create stations with **+ New station** or **+ New decade**, and edit one with the pencil icon beside it. Your
  edited, added and deleted stations stay as you set them when stations are updated.
- The station track lists are rebuilt automatically every day at 05:00.

### More like this
- **Similar songs**, **Similar albums** and **Same genre** each start a new radio from the song playing.
- Tap the album of the song playing to carry on with the whole album, in order, from that song (the playlist
  reads, for example, "Track 7 of 10"). An album picked anywhere else starts at its first track, or shuffled
  with shuffle on.
- Lyrics for the song playing.

### Plex playlists
- Switch on **Station** to play a Plex playlist as a station alongside All Music.
- The heart picks which playlist the Favourites station plays.
- **Add to Plex playlists** in the station editor turns a genre, style or decade station into a Plex smart
  playlist named "Station (Hw)", one per music library. It is updated when you change or rename the station,
  removed when you delete it, and hidden from the playlist list on the player. Smart playlists use the album
  year in Plex, while decade stations use the year in each file's tags, so track counts can differ.

### Ratings
- Rate the playing song from 0 to 5 stars, half stars included, on the web player (tap the left or right half of
  a star) or in the terminal screen (+ and -). Tap left of the first star to clear the rating, or right of the
  last star for 5 stars. Ratings are saved in Plex, so Plex and Plexamp show them too.
- The heart is a one-tap 5 stars. Tapping it again brings back the rating the song had before.
- Ratings changed in Plex or Plexamp show in Homewave within a minute.

### Multiple libraries
- **Grouped:** libraries are mixed into stations and search, and played in shuffle mode.
- **Separate:** libraries such as audiobooks and DJ sets get their own tab. Albums play one at a time, in order,
  and continue where you left off. Recommended when Plex's "Store track progress" setting is on.
- One search across all your selected libraries.

### Switching speakers
- One job per button: a speaker button plays on that speaker, the browser icon plays in the browser you are
  using, and **Radio** turns the radio on and off. A speaker button also brings the music back from a browser.
- The button in blue shows where the music plays, in every open player.
- Switching moves the music without restarting the radio. Bluetooth speakers stay connected, so switching back
  is instant.
- While a browser plays, the status line names that browser (other players show "other"), and the speaker's
  battery, codec and signal are not shown.

### Speakers
- **Bluetooth:** scan, pair and add speakers from the web page. Speakers you do not want can be hidden until the
  next scan. Speakers stay connected until you disconnect them, and are never blocked.
- **AirPlay:** speakers on the same network appear by themselves.
- **AirPlay 2:** HomePods, a Mac's AirPlay Receiver and other AirPlay 2 speakers, in the packages for Ubuntu
  26.04 and Debian 13 (see [AirPlay 2 speakers](#airplay-2-speakers)). A speaker that asks to be paired gets a
  password or PIN field in the speaker list. Only the AirPlay 2 speakers you added are ever played to.
- The radio tests an AirPlay speaker when you add or select it. If the speaker refuses the connection, playback
  stays on the speaker already in use and the reason is shown.
- In the speaker list, tap a name to rename it, the broken-link icon to disconnect a speaker, and **×** to remove
  and forget it: a Bluetooth speaker is unpaired, an AirPlay 2 speaker loses its pairing and saved password.
  Removing the speaker in use moves the radio to another speaker.

### Steady sound
- The audio runs with real-time priority, so a busy processor (Plex analysing a library, for example) does not
  break it up. Installing or updating sets this up; it takes effect after the next restart of the server.
- Bluetooth speakers get the best codec they offer (for example SBC-XQ), set before the music moves to them. On a
  very weak signal (-16 or weaker) a speaker moves to standard SBC, which keeps the music playing, and back once
  the signal is above -15 for about a minute.
- Signal strength for every Bluetooth speaker, read with `hcitool` (no sudo). Where `hcitool` is missing, a
  narrow sudo rule that only lets the radio's user read a connection's signal (`btmgmt conn-info`) is used
  instead; installing or updating sets it up, and removing Homewave removes it.

### Web player and terminal screen
- The web player, on port 7682 (can be changed in setup), works in any browser at home, on a phone too.
- **System details** below the speaker buttons holds the schedule, night mode, playlists, speakers and tools
  (restart the radio or the web page, update stations, rebuild caches).
- The terminal screen (the `homewave` command, for example over SSH) is laid out like the web player, with the
  same rows, buttons and station groups. Click with the mouse or use the keys listed at the bottom; **System
  details** (or E) opens the schedule, night mode, speakers and tools. Searching, editing stations, Plex
  playlists and the library tabs are on the web player only.
- `homewave-report` gathers the radio's state and recent logs into one report to paste when asking for help,
  with passwords and pairing keys left out.

<table>
  <tr>
    <td><img src="docs/images/player-full.png" alt="The full player with Track details, speakers and System details"></td>
    <td><img src="docs/images/stations.png" alt="Radio stations"></td>
    <td><img src="docs/images/system.png" alt="Speaker management"></td>
    <td><img src="docs/images/edit-stations.png" alt="Editing a station"></td>
    <td><img src="docs/images/terminal.png" alt="Terminal screen"></td>
    <td><img src="docs/images/phone.png" alt="Phone display"></td>
  </tr>
  <tr>
    <td align="center">Full player</td>
    <td align="center">Radio stations</td>
    <td align="center">Speaker management</td>
    <td align="center">Editing a station</td>
    <td align="center">Terminal screen</td>
    <td align="center">Phone display</td>
  </tr>
</table>

## Known limits
- AirPlay 2 comes with the packages for Ubuntu 26.04 and Debian 13. With the `_all` package (any other system),
  Apple devices (a Mac with AirPlay Receiver switched on, Apple TV and HomePod) and some AirPlay 2 speakers refuse
  the connection: they require Apple pairing, which PipeWire cannot provide.
- AirPlay 2 has been tested with a Mac's AirPlay Receiver (macOS 27). pw-airplay, which it is built on, is tested
  by its author with HomePods. Other AirPlay 2 speakers are expected to work but are not tested yet.
- AirPlay speakers on another network or VLAN need mDNS forwarded between the networks by your router, and that
  network range allowed through the firewall.

## Changes

- **1.2.33 to 1.2.35** (2026-12-10): the terminal page (the terminal screen in a browser, port 7681) is
  removed, as it repeated the web player; the `homewave` command still shows the terminal screen, for example
  over SSH. Updating turns the terminal page off; if you opened port 7681 in your firewall, you can close it.
  While a browser plays, the browser button is blue in every open player and the speaker buttons are grey, the
  other players' status line says "other", and the speaker's battery, codec and signal are hidden.
- **1.2.1 to 1.2.32** (2026-12-10): AirPlay 2 and speaker handling.
  - AirPlay 2 is built into the packages for Ubuntu 26.04 and Debian 13 (amd64 and arm64), with nothing to
    compile. Speakers that ask to be paired get a password or PIN field in the speaker list, and **Password**
    shows or changes it later. A pairing the engine has dropped is renewed with the saved password.
  - Removed is removed: only the AirPlay 2 speakers you added get a sound output, so nothing plays to a speaker
    you never added or removed. Removing one forgets its pairing and password, also while it is off.
  - One job per button: a speaker button plays on that speaker (also coming back from the browser), the
    browser icon plays in this browser and names it (Chrome, Safari, Firefox, Edge or Opera), and **Radio**
    turns the radio on and off.
  - Switching speakers moves the music without restarting the radio. Bluetooth speakers stay connected, so
    switching back is instant; they are never blocked and never disconnected automatically.
  - Speaker list: tap a name to rename it, the broken-link icon to disconnect a speaker (Bluetooth or AirPlay),
    and **×** to remove and forget it (a Bluetooth speaker is unpaired too).
  - When the speaker in use turns off, the music waits, paused, on a silent output and never moves to another
    speaker.
  - Steadier sound: real-time priority for the audio, set up by installing or updating (it takes effect after
    the next restart of the server). A Bluetooth speaker gets its best codec before the music moves to it, moves
    to standard SBC on a very weak signal (-16 or weaker) and back once the signal is above -15 for about a
    minute. Signal strength shows for every Bluetooth speaker, read without sudo.
  - Tapping the album of the song playing switches to that album and carries on with the same song ("Track 7
    of 10"). Picking an album elsewhere starts at its first track, or shuffled with shuffle on.
  - AirPlay 2 status shows the codec (ALAC) and the data actually sent to the speaker (a small patch to OwnTone).
  - Phones: tapping a text box no longer zooms the page in, the browser and speaker buttons share the row
    equally, and AirPlay details go on their own line. The message line at the bottom is larger and green.
  - The terminal screen has one button per speaker, like the web player, and C picks the next speaker.
  - New command `homewave-report`, to paste when asking for help.
  - An update restarts the radio too, so the new version runs straight away; the radio carries on where it was.
- **1.2.0** (2026-12-10): AirPlay 2 speakers, as an add-on compiled on the server (built in from 1.2.1).
- **1.1.0 to 1.1.6** (2026-12-08 to 2026-12-10): renamed from Plex Radio Player to Homewave; installing it
  replaces Plex Radio Player, moves your settings from `~/Plex-Radio` to `~/Homewave` and turns the radio back
  on. Ratings from 0 to 5 stars, half stars included, saved in Plex. **Add to Plex playlists** in the station
  editor. The version and a link to the website under System details, and the Homewave icon in the browser tab.
- **1.0.11 to 1.0.14** (2026-12-08): first release on GitHub. The terminal screen follows the web player's
  layout and can be used with the mouse. Works with Python older than 3.12 (Ubuntu 22.04, Debian 12).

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
- **Libraries:** which Plex music libraries to use, and whether each one is Grouped or Separate.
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
| 5353/udp | finding AirPlay speakers (mDNS) |
| 6001-6002/udp | AirPlay control and timing, sent back by the speaker |
| 319-320/udp | AirPlay 2 clock (PTP), in the packages with AirPlay 2 |
| 6011-6012/udp | AirPlay 2 control and timing, sent back by speakers that use NTP timing (a Mac) |

Bluetooth needs no network ports. PipeWire uses ports 6001 and 6002 first, and moves up one port only if one is
already in use.

If UFW is enabled, setup works out your local network from the server's address and prints the commands to open
the ports for it. They look like this, with `<local-network>` replaced by your own network:

```bash
sudo ufw allow from <local-network> to any port 7682 proto tcp
sudo ufw allow from <local-network> to any port 5353,6001:6002,319,320,6011,6012 proto udp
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
| `homewave-setup` | run setup again, or one part of it: `libraries`, `stations`, `speakers` or `network` |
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
| `years:1970-1979` | include tracks from a decade or year range |
| `playlist:<Plex playlist id>` | use a Plex playlist |

A year range works on its own, or combined with a genre to limit that station to those years.

## Configuration and files

| location | contents |
|---|---|
| `/opt/homewave/` | the program |
| `/usr/lib/systemd/user/homewave-*` | user services (one set per user who runs setup) |
| `/etc/pipewire/` | audio settings |
| `/etc/wireplumber/` | audio settings and AirPlay discovery |
| `~/Homewave/config.json` | settings for Plex, libraries, web page, schedule, night mode and playlists |
| `~/Homewave/stations.json` | station definitions |
| `~/Homewave/speakers.json` | Bluetooth speaker settings |
| `~/Homewave/token` | Plex sign-in token: keep this file private |
| `~/Homewave/airplay2.conf` | AirPlay 2 settings, including saved speaker passwords: keep it private |
| `~/Homewave/README.md` | this guide, copied here by setup and updates |
| `~/Homewave/...` | generated track lists, years, playback positions and the web page certificate |

`config.json` is safe to edit by hand. Schedule and night mode changes are picked up automatically. Other changes
need a restart of the web player (`systemctl --user restart homewave-gui`).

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
- `packaging/build-airplay2.sh` - builds a package with AirPlay 2 for one system
- `vendor/` - the source of pw-airplay and OwnTone that the AirPlay 2 programs are built from, so builds do not
  depend on those projects being online
- `.github/workflows/release.yml` - builds all packages and attaches them when a release is published
- `src/DEBIAN/` - package information and the install and remove scripts
- `docs/images/` - the screenshots in this guide

## Licence
[`LICENSE`](LICENSE) - GNU General Public License v3.

The packages with AirPlay 2 include pw-airplay and OwnTone (in `/opt/homewave/airplay2`), both under the GNU
General Public License v2 or later; their licences are included there, and their source is in `vendor/`.

Homewave works with Plex. Plex is a trademark of Plex, Inc. This program is not made by or affiliated with
Plex, Inc.
