# Homewave for Plex 1.2.33

**[Download the latest version](https://github.com/patrickdsp/Homewave/releases/latest)** · **[Installation](#download--installation)** · **[Building from source](#building-from-source)**

Homewave is a headless radio player for your Plex music. It runs on your Plex server with no screen or app of
its own, finds your Bluetooth and AirPlay speakers and starts playing by itself: no app to open, no album or
playlist to choose, no Play button. Your phone, tablet and computer stay free for everything else.

Stations are built from the genres, styles and decades in your own libraries. A web player, and the `homewave` command in a
terminal, are there for when you do want to change something.

Plexamp is a music player, for browsing and choosing your music. Homewave is a radio station: switch it
on and let it play. They are not competing products, and they work side by side.

<img src="docs/images/player.png" alt="The web player" width="600">

## Features

### Automatic playback
- Detects supported Bluetooth and AirPlay speakers when they become available, connects and starts playing.
- After setup, there is no need to open the app, visit the web page or press Play.

### Stations
- Generated from a built-in map of music genres and styles.
- Genres and styles the map does not know are matched by keyword. Anything still unmatched is listed.
- A station is kept when it has at least `min_tracks` tracks (30 by default).
- Decade and year-range stations, on their own or combined with a genre.
- Create stations with **+ New station** or **+ New decade**, and edit one with the pencil icon beside it.
- Your edited, added and deleted stations stay as you set them when stations are updated.

### Plex playlists
- Switch on **Station** to play a Plex playlist as a station alongside All Music.
- The heart picks which playlist the Favourites station plays.
- **Add to Plex playlists** in the station editor turns a genre, style or decade station into a Plex smart
  playlist named "Station (Hw)", one per music library. It is updated when you change or rename the station,
  removed when you delete it, and hidden from the playlist list on the player. Smart playlists use the album
  year in Plex, while decade stations use the year in each file's tags, so track counts can differ.

### Ratings
- Rate the playing song from 0 to 5 stars, half stars included, on the web player (tap the left or right half of
  a star) or in the terminal screen (+ and -). Tap left of the first star to clear the rating, or right of the last
  star for 5 stars. Ratings are saved in Plex, so Plex and Plexamp show them too.
- The heart is a one-tap 5 stars. Tapping it again brings back the rating the song had before.
- Ratings changed in Plex or Plexamp show in Homewave within a minute.

### Multiple libraries
- **Grouped:** libraries are mixed into stations and search, and played in shuffle mode.
- **Separate:** libraries such as audiobooks and DJ sets get their own tab. Albums play one at a time, in order,
  and continue where you left off. Recommended when Plex's "Store track progress" setting is on.
- One search across all your selected libraries.

### Speakers
- Bluetooth: scan, pair and add speakers from the web page. Speakers you do not want can be hidden until the next scan.
- AirPlay: speakers on the same network appear automatically.
- AirPlay 2: HomePods, a Mac's AirPlay Receiver and other AirPlay 2 speakers, in the packages for Ubuntu 26.04
  and Debian 13 (see [AirPlay 2 speakers](#airplay-2-speakers)). A speaker that asks to be paired gets a password
  or PIN field in the speaker list.
- The radio tests an AirPlay speaker when you add or select it. If the speaker refuses the connection, playback
  stays on the speaker already in use and the reason is shown.
- One job per button: the browser icon plays in this browser, a speaker button plays on that speaker (also
  coming back from the browser), and **Radio** turns the radio on and off.
- A Bluetooth speaker the radio moves away from stays connected, so switching back is instant. Speakers stay
  connected until you disconnect them with the broken-link icon in the speaker list; they are never blocked.
- In the speaker list, tap a name to rename it, the broken-link icon to disconnect a speaker, and **×** to
  remove and forget it (a Bluetooth speaker is unpaired too). Removing the speaker in use moves the radio to
  another speaker. Removing an AirPlay 2 speaker forgets its pairing and saved password, also while the
  speaker is off, and other AirPlay speakers keep playing.
- Bluetooth sound: the best codec the speaker offers (for example SBC-XQ), chosen before the music starts so
  connecting does not break it up. When the signal stays very weak, the speaker moves to a lower data rate
  (standard SBC), which keeps the music playing; it moves back once the signal is strong again.
- When the speaker in use turns off, the music waits, paused, on a silent output ("Homewave-no-speaker") and
  never moves to another speaker. After 10 seconds the radio stops and saves its place.
- Signal strength display, for every Bluetooth speaker, including ones added later on the web page. It uses a
  narrow sudo rule that only lets the radio's user read a connection's signal (`btmgmt conn-info`); installing
  or updating Homewave sets it up, and `homewave-setup` offers it on a new install. Removing Homewave removes it.

### Schedule and night mode
- Schedule: switch stations or turn the radio off at set times.
- Night mode: lower the bass at set times with a low shelf filter, by an amount you choose.

### Web player and terminal screen
- The web player, on port 7682 (can be changed in setup).
- Open **System details** below the speaker buttons for the schedule, night mode, playlists, speakers and tools.
- Tools: restart the radio or the web page, update stations and rebuild caches.
- The terminal screen (the `homewave` command, for example over SSH) is laid out like the web player, with the same rows, buttons and station groups. Click any
  button, row or station with the mouse, or use the keys listed at the bottom. Scroll with the mouse wheel or
  Page Up and Page Down. The key list at the bottom wraps onto more lines in a narrow window.
- In the terminal screen, **System details** (or E) opens the schedule, night mode, speakers and tools.
- Searching, editing stations, Plex playlists and the library tabs are on the web player only.
- The caches are also rebuilt automatically every day at 05:00.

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

- **1.2.33** (2026-12-10): the terminal page (the browser version of the terminal screen, port 7681) is removed: it repeated what the web player does. The `homewave` command still shows the terminal screen, for example over SSH. Updating turns the terminal page off; if you opened port 7681 in your firewall, you can close it again. On phones, the outline of the selected browser button keeps its rounded corners.
- **1.2.32** (2026-12-10): the message line at the bottom of the player uses the same green as the rest of the page.
- **1.2.31** (2026-12-10): the terminal page matches the web player: one button per speaker picks it (the speaker in use is highlighted), Radio turns the radio on and off, and C picks the next speaker. The Bluetooth on/off button and the B key are gone; disconnecting a speaker is done in the speaker list on the web page.
- **1.2.30** (2026-12-10): the Bluetooth signal is read with hcitool, without sudo, so the system log is no longer filled with three sudo lines every few seconds (the sudo rule stays as a fallback). `homewave-report` leaves sudo lines out of its log section.
- **1.2.29** (2026-12-10): tapping the album of the song playing switches to that album and carries on with the same song, at its place in the album: the playlist reads, for example, "Track 7 of 10". Picking an album elsewhere still starts at its first track. A restarted album also keeps its order.
- **1.2.28** (2026-12-10): the speaker buttons' help text no longer says "tap again to disconnect"; it says where to disconnect a speaker (the speaker list).
- **1.2.27** (2026-12-10): Bluetooth speakers are no longer disconnected automatically (after 10 minutes unused, or with the radio off): a speaker left alone may not answer again until it is switched off and on. They stay connected until you disconnect them in the speaker list.
- **1.2.26** (2026-12-10): picking an album plays it from its first track, instead of carrying on where it was last played; with shuffle left on while an album plays, albums picked later play shuffled. A restart of the radio still carries on where it was.
- **1.2.25** (2026-12-10): when a speaker's output disappears for a moment (it turns off, or its Bluetooth codec changes), the music no longer lands on another speaker in between, such as a Mac, which then asked to accept Homewave: the silent output is now the sound system's fallback. A Bluetooth speaker switched away from is no longer disconnected straight away when it had been in use for less than half a minute; the 10 minutes count from the switch.
- **1.2.24** (2026-12-10): on phones, tapping a text box (a station name, a speaker name, a search) no longer zooms the page in, so genres and styles stay easy to pick: text boxes use 16 px text on touch screens, the size below which iPhones zoom.
- **1.2.23** (2026-12-10): new command `homewave-report`: the speakers, sound outputs, Bluetooth and AirPlay state, audio priority, processor heat and recent logs in one report, with passwords and pairing keys left out.
- **1.2.22** (2026-12-10): with the radio off, the Bluetooth speaker it is set to is disconnected after 10 minutes, like speakers not in use, so Radio off is all it takes to free a speaker; turning the radio on connects it again first.
- **1.2.21** (2026-12-10): AirPlay speakers on the network get the disconnect icon in the speaker list too, like Bluetooth speakers, not only the one in use.
- **1.2.20** (2026-12-10): speaker list: tap a name to rename it (the Rename button is gone), a broken-link icon disconnects a connected speaker (the speaker in use too, which stops the radio until you tap the speaker again), and × removes and forgets a speaker, unpairing a Bluetooth one from the server. Pressing one speaker button no longer brightens all of them. On phones, a speaker's AirPlay details go on their own line so the name stays readable.
- **1.2.19** (2026-12-10): switching Bluetooth speakers only moves the sound: the speaker switched away from stays connected, so switching back is instant, and is disconnected after 10 minutes unused. The speaker icon beside the browser icon is gone: a speaker button also brings the sound back from the browser.
- **1.2.18** (2026-12-10): removed is removed. Only the AirPlay 2 speakers added in Homewave get a sound output, so nothing can play to a speaker that was never added or was removed (a Mac no longer asks to accept Homewave when, for example, the Bluetooth speaker in use turns off). Speakers not added are still listed for adding, and a speaker gets its output within a few seconds of being added, without restarting AirPlay. The output playing to all AirPlay 2 speakers at once is gone. Updating changes existing AirPlay 2 settings accordingly.
- **1.2.17** (2026-12-10): Bluetooth speakers are never blocked any more. Switching away from one only disconnects it, and updating unblocks the speakers an older version left blocked. One job per button: tapping the speaker in use no longer turns it off (it reconnects it if it dropped), and tapping the browser button while playing in the browser no longer sends the sound back; Radio is the on and off switch. Removing the speaker in use moves the radio to another speaker, or, with none left, the radio waits, paused. The message line at the bottom of the player is larger and easier to read.
- **1.2.16** (2026-12-10): switching from the browser back to an AirPlay speaker no longer turns the radio off (only Bluetooth speakers were looked for). If the speaker is not there at that moment, the radio waits, paused, until it is, as when a speaker turns off.
- **1.2.15** (2026-12-10): on phones, the browser and speaker buttons share their half of the row equally, with the icons centred, and a tapped button no longer stays shaded.
- **1.2.14** (2026-12-10): the Speaker button beside the browser button shows only its icon, like the browser button.
- **1.2.13** (2026-12-10): playing in the browser is shown with a browser icon instead of the headphones and the word "Here", so it is not mistaken for an AirPlay speaker; its tooltip and the status line name the browser (Chrome, Safari, Firefox, Edge or Opera).
- **1.2.12** (2026-12-10): a Bluetooth speaker that moved to standard SBC on a weak signal (-16 or weaker) goes back to its best codec once the signal is above -15 for about a minute (it waited for -8).
- **1.2.11** (2026-12-10): signal strength works for every Bluetooth speaker, also ones added later on the web page, without running setup again: installing or updating sets up the sudo rule itself, now for any speaker address (it still only allows reading a connection's signal). Removing Homewave removes the rule.
- **1.2.10** (2026-12-10): the Bluetooth speaker the radio is set to can no longer stay blocked. A speaker the radio moves away from is blocked (so it does not take the sound back); switching back unblocks it, now checking that this worked and trying again if not. As a safety net, the speaker watcher unblocks the speaker the radio is set to whenever it finds it blocked. Speaker switches from the web page and the terminal page no longer run at the same time, and each switch is logged.
- **1.2.9** (2026-12-10): an update restarts the radio too, so the new version runs straight away and Ubuntu no longer reports the radio as running outdated programs after an update. The radio saves its place whenever it stops and carries on from there.
- **1.2.8** (2026-12-10): the sound gets real-time priority, so a busy processor (Plex analysing a library, for example) no longer breaks up Bluetooth playback; set up by updating or by `homewave-setup`, it takes effect after the next restart of the server. A Bluetooth speaker gets its codec before the music moves to it, so connecting no longer starts with a burst of glitches; on a very weak signal it moves to standard SBC and back once the signal is strong again. Removing an AirPlay 2 speaker forgets its pairing too, also while the speaker is off, without stopping AirPlay for other speakers. When the AirPlay engine has dropped a speaker's pairing, Homewave pairs again with the saved password, and after pairing it tries playback a second time before reporting a failure. The AirPlay engine waits for the AirPlay clock at boot, which AirPlay 2 speakers other than Macs need. The speaker list shows AirPlay addresses again.
- **1.2.7** (2026-12-10): the AirPlay 2 status shows only the codec (ALAC), like Bluetooth.
- **1.2.6** (2026-12-10): the upload rate on an AirPlay 2 speaker is now what is actually sent to it. It showed a few kbps: the engine sends the audio in a way the process counters Homewave read do not see, so the engine now counts it itself (a small patch to OwnTone, in the source). The AirPlay status no longer shows the speaker icon twice, and reads "ALAC 44.1 kHz/16-bit".
- **1.2.5** (2026-12-10): a paired AirPlay 2 speaker that asks for a password (a Mac with "Require password") no longer asks to be paired again: Homewave took the speaker's "asks for pairing" flag, which stays on after pairing, for a missing pairing. AirPlay speakers that announce AirPlay 2 are no longer offered over AirPlay 1, even while AirPlay 2 is stopped. The speaker list no longer shows AirPlay addresses or marks an AirPlay speaker as connected while the radio plays elsewhere.
- **1.2.4** (2026-12-10): when the speaker in use turns off, the music now waits, paused, on a silent output instead of moving to another speaker (an AirPlay speaker, even a removed one, was asked to play). Switching speakers no longer restarts the radio: the music moves to the new speaker and keeps playing. Removing a speaker takes one tap and forgets its AirPlay password. Scanning shows its progress, and renaming a speaker while scanning works. A wrong AirPlay password is reported as such. The status bar shows what is sent to an AirPlay 2 speaker and no longer its network address.
- **1.2.3** (2026-12-10): AirPlay 2 speakers have a Password button to see or change the saved password or PIN, and the field has Show and Hide. Switching from an AirPlay 2 speaker stops it at once (it played on for a few seconds), and switching to a Bluetooth speaker tries to connect up to three times and waits for it, so one tap is enough. The status line shows the AirPlay 2 sound format.
- **1.2.2** (2026-12-10): the password or PIN field appears for every AirPlay 2 speaker that did not start playing, including a Mac with "Require password" on, which 1.2.1 reported as "did not start playing" without offering the field.
- **1.2.1** (2026-12-10): AirPlay 2 is built in: the packages for Ubuntu 26.04 and Debian 13 (amd64 and arm64) include it ready-built, so there is nothing to install or compile. Adding an AirPlay 2 speaker now reaches it (the 1.2.0 test sent pure silence, which the speaker never received), so speakers that ask to be paired get their password field. The separate `homewave-airplay2` command is gone.
- **1.2.0** (2026-12-10): AirPlay 2 speakers, with an optional add-on that was compiled on the server: HomePods, a Mac's AirPlay Receiver and other AirPlay 2 speakers, with pairing from the speaker list.
- **1.1.6** (2026-12-10): bigger tap areas for clearing a rating (left of the first star) and for 5 stars (right of the last star). The stars fit the space next to the heart.
- **1.1.5** (2026-12-10): rate songs from 0 to 5 stars, half stars included, on the web player and the terminal page. Ratings are saved in Plex.
- **1.1.4** (2026-12-10): **Add to Plex playlists** in the station editor makes a Plex smart playlist from a genre, style or decade station.
- **1.1.3** (2026-12-09): the version line under System details on the web player links to the Homewave website.
- **1.1.2** (2026-12-09): the version number shows in small print under System details, on the web player and the
  terminal page.
- **1.1.1** (2026-12-09): the web player's browser tab shows the Homewave icon. This guide describes Homewave as a
  headless radio player.
- **1.1.0** (2026-12-08): renamed from Plex Radio Player to Homewave. Installing it replaces Plex Radio Player,
  moves your settings from `~/Plex-Radio` to `~/Homewave` and turns the radio back on. The commands now start
  with `homewave` (for example `homewave-setup`).
- **1.0.14** (2026-12-08): terminal page: Track details always shown, and the key list at the bottom wraps instead
  of being cut off.
- **1.0.13** (2026-12-08): the terminal page now follows the web player: the same layout and names, Track
  details, Previous and Next up, a seek bar, the web player's buttons, and stations grouped into Playlists, Decades
  and Stations. Everything can be clicked with the mouse, and the page scrolls. New key: H for Night.
- **1.0.12** (2026-12-08): the terminal interface (`plex-radio`) no longer stops with a syntax error on Python
  versions older than 3.12 (such as Ubuntu 22.04 and Debian 12). Small code clean-ups, and this guide rewritten.
- **1.0.11** (2026-12-08): first release on GitHub. This guide is included in the package and copied to
  `~/Plex-Radio/README.md`.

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
sudo apt install ./homewave_<new-version>_all.deb
```

Your settings are kept. The update restarts the web page and the radio, which carries on from where it was, so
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
