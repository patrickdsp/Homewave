# Homewave 2.6

**[Download the latest version](https://github.com/patrickdsp/Homewave/releases/latest)** · **[Installation](#download--installation)** · **[Website](https://patrickdsp.github.io/Homewave/)** · **[Home Assistant](https://github.com/patrickdsp/homewave-ha)**

*Music should be part of the home, not another task on someone's phone.*

Homewave turns your Plex server into a radio for the whole house. Turn on a speaker and the music starts: stations from your
own genres and styles, with no app to open. Anyone at home can change the station from a phone or computer.

<img src="docs/images/player.png" alt="The web player" width="600">

## Features
The [wiki](https://github.com/patrickdsp/Homewave/wiki) is the manual.

### Plays by itself
- Starts when a Bluetooth or AirPlay speaker turns on, pauses when it turns off, and picks up the same song next time.
- Changes stations or switches off at set times. Night mode cuts the bass.
- Crossfades between songs, or plays gapless.

### Stations
- Made from your genres, styles, moods, artists, albums, years and ratings, with rules like Plex's smart playlists.
- Plex, [folders](https://github.com/patrickdsp/Homewave/wiki/Folder-Stations), [podcasts](https://github.com/patrickdsp/Homewave/wiki/Podcasts) and [internet radio](https://github.com/patrickdsp/Homewave/wiki/Internet-Radio) in one station.
- [Another Plex server](https://github.com/patrickdsp/Homewave/wiki/Another-Plex-Server) too, your own or one shared with you.
- Plex playlists as stations, and stations as Plex smart playlists.
- Shuffled or in order, and picked up where you left off: good for audiobooks and DJ sets.
- Groups, such as one for each person at home.
- Save anything that plays as a station.

### Find music
- One search for artists, albums, songs, podcasts and internet radio.
- **Guest DJ:** six DJs, as in Plexamp, that slip songs between the station's own.
- **Mix builder:** the artists and albums you pick, alone or with similar artists.
- **Sonic Adventure:** a path of songs from one to another.
- **Similar albums** and **Similar songs** from what is playing.
- Lyrics, and star ratings and plays that count in Plex.

### Voice control
- Hold the microphone and say it: "Play something by Miles Davis", "Turn it down a bit", "What song is this?"
- Works with the button of a Bluetooth speaker or headset too.
- Understood on your own server. [Voice control](https://github.com/patrickdsp/Homewave/wiki/Voice-Control) is an extra you install with one button.

### Speakers
- One tap to switch between speakers, or to your browser. Only speakers you add are ever played to.
- **Bluetooth**, with the best codec, and a lighter one on a weak signal.
- **AirPlay 2**, with pairing, and groups in sync.
- **[AES67](https://github.com/patrickdsp/Homewave/wiki/AES67)** and RAVENNA gear, at 44.1 to 192 kHz.
- **Line out**, at each song's rate or one you pick.
- **Google Cast**, lossless. New, and not tested on a real speaker yet.

### Use it anywhere
- In any browser at home, phones included, light or dark, with colours you can edit and lock screen controls.
- In a terminal, with the `homewave` command.
- In [Home Assistant](https://github.com/patrickdsp/homewave-ha), which finds it by itself and can pass it on to Apple Home.

<table>
  <tr>
    <td><img src="docs/images/player-light.png" alt="The web player in the light look" width="300"></td>
    <td><img src="docs/images/home.png" alt="Home: recent stations, where you left off and what played last" width="300"></td>
    <td><img src="docs/images/stations.png" alt="Stations, each with its own picture" width="300"></td>
  </tr>
  <tr>
    <td align="center">Light look</td>
    <td align="center">Home</td>
    <td align="center">Stations</td>
  </tr>
  <tr>
    <td><img src="docs/images/edit-stations.png" alt="Editing a station" width="300"></td>
    <td><img src="docs/images/mix.png" alt="Search and the mix builder" width="300"></td>
    <td><img src="docs/images/podcasts.png" alt="A podcast and its episodes" width="300"></td>
  </tr>
  <tr>
    <td align="center">Station editor</td>
    <td align="center">Search and mix builder</td>
    <td align="center">Podcasts</td>
  </tr>
  <tr>
    <td><img src="docs/images/settings.png" alt="The schedule and night mode in Settings" width="300"></td>
    <td><img src="docs/images/system.png" alt="Speakers in Settings" width="300"></td>
    <td><img src="docs/images/security.png" alt="The PIN lock and what it locks" width="300"></td>
  </tr>
  <tr>
    <td align="center">Settings</td>
    <td align="center">Speakers</td>
    <td align="center">Security</td>
  </tr>
  <tr>
    <td><img src="docs/images/terminal.png" alt="The terminal screen" width="300"></td>
    <td><img src="docs/images/phone.png" alt="The player on a phone" width="300"></td>
    <td><img src="docs/images/lock.png" alt="Lock screen controls" width="300"></td>
  </tr>
  <tr>
    <td align="center">Terminal</td>
    <td align="center">Phone</td>
    <td align="center">Lock screen</td>
  </tr>
</table>

## Download & installation

### 1. Install
On your Plex server, as the user who should run the radio:

```bash
curl -fsSL https://patrickdsp.github.io/Homewave/install.sh | bash
```

It installs the package for your system with all it needs, and starts the setup. You can read [the script](docs/install.sh)
first.

<details>
<summary>Install by hand</summary>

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
2. In the folder you downloaded it to, run (with the file name you downloaded):

   ```bash
   sudo apt install ./homewave_<version>+ubuntu26.04_amd64.deb
   ```
3. Run setup as the user who should run the radio. **Do not use sudo.**

   ```bash
   homewave-setup
   ```

</details>

### 2. Setup
It signs in to Plex, asks which libraries to use and sets up the web player. The rest is **now or skip**, and can be done later
in the web player. Enter accepts the suggested answer. `homewave-setup` runs it again.

### 3. Open the ports
If UFW is on, setup opens them for your network. For another firewall, see the
[list of ports](https://github.com/patrickdsp/Homewave/wiki/Installation#3-open-the-ports).

### 4. Add your speakers
In the web player: **Settings > Speakers**. More about Bluetooth, AirPlay 2, a Mac and line outs in [Speakers](https://github.com/patrickdsp/Homewave/wiki/Speakers).

### 5. Make your stations
Homewave starts without any. In the web player: **Stations > + New station**. More in [Stations](https://github.com/patrickdsp/Homewave/wiki/Stations-and-Playlists).

### Updating
Run the same line again, or install the newer package by hand. Your settings are kept, and the radio carries on.

### Uninstalling
`homewave-uninstall` turns off the radio, asks whether to delete your settings, and offers to remove the program.
`sudo apt remove homewave` removes only the program.

## Good to know
- It plays to one speaker at a time, or to one group of AirPlay 2 speakers in sync.
- AirPlay 2 comes with the packages for Ubuntu 26.04 and Debian 13. It is tested with a Mac, and AES67 on a RAVENNA network.
- AirPlay 2 and AES67 share the PTP ports, so one of them runs at a time.
- Google Cast is only tested with a simulated speaker. Songs go out as 24-bit FLAC at 44.1 kHz. Pausing is immediate, other
  changes are heard a few seconds later. It needs port 7683, which `homewave-setup ports` opens.
- Homewave talks to your Plex server and your speakers. It contacts plex.tv to sign in, for your account's name and for another
  Plex server, and [outside services](https://github.com/patrickdsp/Homewave/wiki#good-to-know) only for podcasts and internet radio.
- Everyone on your network can open the web player, unless you set a [password](https://github.com/patrickdsp/Homewave/wiki/Web-Player#password). A
  [PIN](https://github.com/patrickdsp/Homewave/wiki/Web-Player#pin-lock) locks settings and stations. Do not open it to the internet, with or without a password.

## Plex Pass
Homewave works with a free Plex account. Plex Pass adds Plex's sonic analysis, which a few features use.

| without Plex Pass | with Plex Pass, also |
|---|---|
| stations from genres, styles, moods, years and ratings | Similar songs and Similar albums |
| your Plex playlists, the schedule and night mode | Sonic Adventure |
| every speaker, crossfade and the line out rates | Guest DJs Stretch, Freeze and Gemini |
| search, browse, star ratings and the mix builder | sound-based picks for **With similar artists** |
| Guest DJs Contempo, Groupie and Twofer | |

Without Plex Pass, **With similar artists** uses Plex's list of similar artists, and lyrics come only from files (`.lrc`) next to
your songs.

## Commands

| command | what it does |
|---|---|
| `homewave` | show the radio in the terminal |
| `homewave-setup` | run setup again, or one part: `libraries`, `speakers`, `network`, `password`, `ports`, `schedule`, `night`, `folders`, `servers`, `voice` or `signin` |
| `homewave-recache` | read Plex again and rebuild every station |
| `homewave-report` | a report for asking for help, without passwords |
| `homewave-uninstall` | turn off the radio and uninstall |

Your settings are in `~/Homewave`: see [Files and Settings](https://github.com/patrickdsp/Homewave/wiki/Files-and-Settings). When something does not work, see
[Troubleshooting](https://github.com/patrickdsp/Homewave/wiki/Troubleshooting).

## Changelog

**2.6** (2026-12-23)

*Added*
- Google Cast speakers, lossless (Settings > Speakers). Not tested on a real one yet
- One line installs, sets up and updates Homewave
- An optional password for the web player, in the setup or in Settings > Security. The PIN still locks parts of it

*Changed*
- Buttons act faster, lists open at once, and rebuilding takes less than half the time
- Shorter setup: Bluetooth speakers, the password and voice control are "now or skip"
- Homewave makes no stations by itself any more. The ones you have stay as they are
- Without a speaker, music plays in your browser
- In Settings, night mode is under Sound, and the schedule under Schedules
- Home Assistant shows changes at once, and can sign in with the password (update the integration to 1.5.0)

*Fixed*
- Voice control on a phone, tablet or computer that plays the music itself: the music goes quiet while you speak, and the answer
  is no longer too loud
- Over http, the web player opens under any name your network has for the server
- In the browser, a pause right after a song starts is no longer lost
- A change in Settings always shows right away
- A speaker that only drops out for a moment no longer turns the radio on
- Music plays on Ubuntu 24.04 and Debian 12
- On a new server, AirPlay 2, AES67, speaker buttons and the nightly rebuild work without a restart
- No waiting for Bluetooth on servers without it
- Rebuilding says again which genres and styles are not in Plex
- The small waveform matches the one in the player
- Uninstalling stops the radio on Ubuntu 24.04 too

**2.5.6** (2026-12-22)

*Added*
- Crossfade on / off in the speaker pop-up
- On an iPhone or iPad, the page follows the text size set in Settings > Accessibility

*Changed*
- With crossfade on, every song crossfades, also within an album. Audiobooks and spoken shows do not
- A button that is on is blue, without a dot under it
- The speaker and volume button in the bar has a speaker as its icon

*Fixed*
- A Mac that asks whether to accept AirPlay shows the name Homewave
- A button that is on stays blue under the pointer

**2.5.5** (2026-12-22)

*Changed*
- In the browser, every song arrives at its own sample rate, also in a crossfade
- Chrome gets the sound uncompressed, as Safari does, which can use more network data

*Fixed*
- In the browser, no pause after a crossfade between songs of different sample rates
- The first song in the browser after the server starts is no longer silent

**2.5.4** (2026-12-22)

*Fixed*
- The station editor shows the right number of songs

**2.5.3** (2026-12-22)

*Added*
- Stations can include or leave out artists and albums

**2.5.2** (2026-12-22)

*Added*
- Pick the music libraries Homewave uses, and change them later (Settings > Audio Sources)

*Changed*
- Local folders are in the list of audio sources, with a window of their own
- Playlist stations are now called Plex playlists as stations

**2.5.1** (2026-12-22)

*Added*
- Sort internet radio by popularity, name, sound quality, country or recently played
- Your radio stations are in the player while internet radio plays: tap one to switch

*Changed*
- Previous and Next go through the radio stations you follow
- The player shows a radio station's country, sound quality, genre and website
- Radio stations in Search show how often they are listened to

*Fixed*
- Small station logos are sharp, and nothing shows behind see-through ones

**2.5.0** (2026-12-22)

*Added*
- Voice control, understood on your own server, with spoken answers (Settings > Voice control)
- The microphone button on Bluetooth speakers and headsets works too, and so do stop, forward and rewind
- Play from another Plex server: your own, or one shared with you
- Local folders in the menu, to look through, search and play
- Clear cache, in Settings > Maintenance
- The previous song in the player, next to Next up
- Details shows which library, folder and file a song comes from

*Changed*
- Artists, genres, styles and moods with many songs start within seconds
- The web player loads faster and uses less of the server
- Podcasts play as loud as your music
- Settings are in a better order, and show how each section is set and which Plex account is signed in
- Buttons and rows that belong together are joined into one block
- The player bar stays while the player is open, on computers and tablets
- Every cover fades into the next
- Messages say what a button did, instead of Done
- Internet radio shows only the buttons that do something there

*Fixed*
- Changing stations quickly no longer leaves a Bluetooth speaker silent
- A player that hangs is started again by itself
- The queue keeps the playing song in view and follows every change
- The dots for shuffle and repeat are inside their buttons
- On a phone, the label for internet radio and podcasts no longer covers a long title

## Building from source

The program is Python, shell and systemd files under `src/`. This builds the `_all` package, without AirPlay 2, in `dist/`:

```bash
./build.sh
```

It needs `dpkg-deb`. The version comes from `src/DEBIAN/control`, and the guide inside the package is this README.

A package with AirPlay 2 is built for one system at a time, in a clean container of it:

```bash
docker run --rm -v "$PWD:/src" -w /src ubuntu:26.04 bash packaging/build-airplay2.sh
```

On GitHub, publishing a release builds all packages and attaches them.

The tests use a made-up Plex server and a copy of the program, never the radio you are using:

```bash
python3 -W ignore::ResourceWarning -m unittest discover -s tests
```

### Layout
- `src/opt/homewave/` - the program
- `src/usr/lib/systemd/user/` - user services and timers
- `src/etc/pipewire/`, `src/etc/wireplumber/` - audio and Bluetooth settings
- `src/usr/bin/` - the commands (links to the program)
- `src/opt/homewave/airplay2/` - Homewave's changes to pw-airplay and the default AirPlay 2 settings
- `src/opt/homewave/ptp/` - Homewave's change to linuxptp's ptp4l, for AES67
- `src/etc/linuxptp/` - the AES67 clock settings
- `docs/` - the website, with the script that installs Homewave (`install.sh`)
- `tests/` - the tests
- `packaging/build-airplay2.sh` - builds a package with AirPlay 2 for one system
- `packaging/check-install.py` - installs a package on a clean system, sets it up and plays a song
- `vendor/` - the source of pw-airplay, OwnTone and linuxptp, so builds do not depend on those projects being online
- `.github/workflows/release.yml` - builds all packages when a release is published
- `src/DEBIAN/` - package information and the install and remove scripts
- `docs/images/` - the screenshots in this guide

## Licence
[`LICENSE`](LICENSE) - GNU General Public License v3.

The packages with AirPlay 2 include pw-airplay and OwnTone (in `/opt/homewave/airplay2`), both under the GNU
General Public License v2 or later; their licences are included there, and their source is in `vendor/`. They also
include ptp4l from linuxptp (in `/opt/homewave/ptp`), under the GNU General Public License v2 or later, with its
licence and source likewise.

Homewave works with Plex. Plex is a trademark of Plex, Inc. This program is not made by or affiliated with
Plex, Inc.
