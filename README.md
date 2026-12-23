# Homewave 2.6

**[Download the latest version](https://github.com/patrickdsp/Homewave/releases/latest)** · **[Installation](#download--installation)** · **[Website](https://patrickdsp.github.io/Homewave/)** · **[Home Assistant](https://github.com/patrickdsp/homewave-ha)**

*Music should be part of the home, not another task on someone's phone.*

Homewave turns your Plex server into a radio for the whole house. Turn on a Bluetooth or AirPlay speaker and
the music starts: stations you make from your own genres and styles, with no app to open and no Play
button. Anyone at home can change the station from a phone or computer.

<img src="docs/images/player.png" alt="The web player" width="600">

## Features
The [wiki](https://github.com/patrickdsp/Homewave/wiki) is the manual, with every button and setting explained.

### Plays by itself
- Starts when a Bluetooth or AirPlay speaker turns on, pauses when it turns off, and carries on with the same song when it
  is back.
- A schedule changes stations or switches off at set times, and night mode cuts the bass.
- Crossfades between songs, or gapless playback with crossfade off.

### Stations
- Made from your own genres, styles, moods, artists, albums, years and ratings, with rules like Plex's smart playlists.
- Mix music from Plex, [folders on the server](https://github.com/patrickdsp/Homewave/wiki/Folder-Stations), [podcasts](https://github.com/patrickdsp/Homewave/wiki/Podcasts) and
  [internet radio](https://github.com/patrickdsp/Homewave/wiki/Internet-Radio) in one station.
- Play from [another Plex server](https://github.com/patrickdsp/Homewave/wiki/Another-Plex-Server) too, your own or one shared with you.
- Plex playlists as stations, and stations as Plex smart playlists.
- Each station picks its libraries, plays shuffled or in order, and can resume: good for audiobooks and DJ sets.
- Groups of your own, one for each person at home if you like.
- Save anything that plays as a station.

### Find music
- One search for artists, albums, songs, podcasts and internet radio. Podcasts and radio need no account.
- **Guest DJ:** six DJs, as in Plexamp, that slip songs between the station's songs.
- **Mix builder:** play the artists and albums you pick, alone or with similar artists.
- **Sonic Adventure:** a path of songs from one to another.
- **Similar albums** and **Similar songs** from what is playing.
- Lyrics, star ratings saved in Plex, and plays that count in Plex.

### Voice control
- Hold the microphone and say it: "Play something by Miles Davis", "Turn it down a bit", "What song is this?"
- Works with the microphone button of a Bluetooth speaker or headset too, so you need no phone.
- Understood on your own server, with nothing sent to anyone. [Voice control](https://github.com/patrickdsp/Homewave/wiki/Voice-Control) is an
  extra you install with one button.

### Speakers
- One tap to switch between speakers, or to the browser you are using. Only the speakers you add are ever played to.
- **Bluetooth**, with the best codec and a lighter one on a weak signal.
- **AirPlay 2**, with pairing, and groups that play in sync.
- **[AES67](https://github.com/patrickdsp/Homewave/wiki/AES67)** and RAVENNA gear, at 44.1 to 192 kHz.
- **Line out:** the server's own outputs, at each song's rate or one you pick.
- **Google Cast** (new, not tested on a real speaker yet): Chromecast, Nest and other speakers with Cast built in, lossless.

### Use it anywhere
- The web player works in any browser at home, phones included, in a light, dark or automatic look with colours you can
  edit. It has controls on the iPhone lock screen.
- The `homewave` command shows the same pages in a terminal, for example over SSH.
- [Home Assistant](https://github.com/patrickdsp/homewave-ha) finds Homewave by itself, and can pass it on to Apple Home.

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

It picks the package for your system, installs it with everything the radio needs, including mpv, PipeWire and BlueZ, and
starts the setup. The [script](docs/install.sh) is short, if you want to read it first. By hand works as well:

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
It signs in to Plex, asks which libraries to use, sets up the web player and shows its address. Bluetooth speakers and
voice control are **now or skip**: what you skip can be done later in the web player. Press Enter at any question to
accept the suggested answer. `homewave-setup` runs it again.

### 3. Open the ports
If UFW is enabled, setup opens the ports for your network. For another firewall, see the
[list of ports](https://github.com/patrickdsp/Homewave/wiki/Installation#3-open-the-ports).

### 4. Add your speakers
Open the web player and go to **Settings > Speakers**. See [Speakers](https://github.com/patrickdsp/Homewave/wiki/Speakers) for Bluetooth, AirPlay 2, a Mac as a
speaker and line outs.

### 5. Make your stations
Homewave starts without stations. Open **Stations** in the web player, tap **+ New station** and pick what it plays:
genres, styles, moods, artists, albums, years or ratings. See
[Stations](https://github.com/patrickdsp/Homewave/wiki/Stations-and-Playlists).

### Updating
Run the same line again, or install the newer package by hand. Your settings are kept, and the radio carries on where it
was.

### Uninstalling
`homewave-uninstall` turns off the radio, asks whether to delete your settings in `~/Homewave`, and offers to remove the
program. `sudo apt remove homewave` removes only the program.

## Good to know
- Homewave plays to one speaker, or one group of AirPlay 2 speakers in sync, at a time.
- AirPlay 2 comes with the packages for Ubuntu 26.04 and Debian 13. It is tested with a Mac's AirPlay Receiver; other
  AirPlay 2 speakers are expected to work. AES67 is tested on a RAVENNA network.
- Google Cast is new and was only tested with a simulated speaker so far. Songs are sent as 24-bit FLAC at 44.1 kHz; pausing
  is immediate, and other changes are heard after the few seconds a Cast speaker keeps ready. The speaker fetches the music
  from port 7683, which `homewave-setup ports` opens once a Cast speaker is added.
- AirPlay 2 and AES67 both use the PTP ports, so one of them runs at a time.
- Homewave talks to your Plex server and your speakers. It contacts plex.tv to sign in, to show your account's name and for
  another Plex server you connect, and
  [outside services](https://github.com/patrickdsp/Homewave/wiki#good-to-know) only for podcasts and internet radio.
- Everyone on your network can open the web player, unless you give it a
  [password](https://github.com/patrickdsp/Homewave/wiki/Web-Player#password). An optional
  [PIN](https://github.com/patrickdsp/Homewave/wiki/Web-Player#pin-lock) keeps others from changing settings and stations.
  It is made for your own network: do not open it to the internet, with or without a password.

## Plex Pass
Homewave works with a free Plex account. Plex Pass adds Plex's sonic analysis, which a few features use.

| without Plex Pass | with Plex Pass, also |
|---|---|
| stations from genres, styles, moods, years and ratings | Similar songs and Similar albums |
| your Plex playlists, the schedule and night mode | Sonic Adventure |
| every speaker, crossfade and the line out rates | Guest DJs Stretch, Freeze and Gemini |
| search, browse, star ratings and the mix builder | sound-based picks for **With similar artists** |
| Guest DJs Contempo, Groupie and Twofer | |

Without Plex Pass, **With similar artists** in the mix builder uses Plex's list of similar artists instead.
Lyrics from Plex's online service need Plex Pass; lyric files (`.lrc`) next to your songs show without it.

## Commands

| command | what it does |
|---|---|
| `homewave` | show the radio in the terminal |
| `homewave-setup` | run setup again, or one part of it: `libraries`, `speakers`, `network`, `password`, `ports`, `schedule`, `night`, `folders`, `servers`, `voice` or `signin` |
| `homewave-recache` | read Plex again and rebuild every station's track list |
| `homewave-report` | a report to paste when asking for help, with passwords left out |
| `homewave-uninstall` | turn off the radio and uninstall |

Your settings are in `~/Homewave`. See [Files and Settings](https://github.com/patrickdsp/Homewave/wiki/Files-and-Settings) for every file, and
[Troubleshooting](https://github.com/patrickdsp/Homewave/wiki/Troubleshooting) when something does not work.

## Changelog

**2.6** (2026-12-23)

*Added*
- Google Cast speakers: the ones on your network are listed in Settings > Speakers. Lossless, with the volume the same in
  Homewave and on the speaker. Not tested on a real speaker yet
- One line installs Homewave with everything it needs and starts the setup. The same line updates it
- A password for the web player, if you want one. Set it in the setup or in Settings > Security: then nobody can open the page
  without it. The PIN lock is still there to lock parts of it, and each works without the other

*Changed*
- Play, pause, next and the other buttons act a tenth of a second sooner
- Rebuilding the track lists takes less than half the time, and less memory
- Artists, albums, genres, styles and moods open at once, also right after an update
- Setup is shorter: Bluetooth speakers, a password for the web player and voice control are "set up now or skip". What the
  web player needs is always done, with your password once, and setup checks at the end that the web player answers
- Homewave makes no stations by itself any more, and changes none: a new server starts without any, and you make your own.
  The ones you have stay as they are
- As long as no speaker is set up, what you start plays in the browser you are using
- In Settings, "Schedule and night" is called "Schedules" now
- Home Assistant shows at once what each button did, and can sign in with the password. For this, update the integration to 1.5.0

*Fixed*
- Talking to Homewave on an iPhone, iPad or Android device that also plays the music: while the microphone is open, these play
  everything as in a phone call, louder and thin. The music there is now silent for that moment, and the answer waits for the
  normal sound. On a computer, the music in the browser goes down at once, and the answer is as loud as the music
- On Ubuntu 24.04 and Debian 12, music plays: they have an older version of mpv. The sound also goes before other programs
  there, after the next restart of the server
- On a new server, the radio starts without a station picked first, and AirPlay 2 and the nightly rebuild no longer wait
  for a restart of the server
- On a new server, the buttons of a Bluetooth speaker and the AES67 clock work without extra steps
- Without a Bluetooth adapter, setup and the list of speakers no longer wait for Bluetooth
- Rebuilding says again which genres and styles of a station are not in Plex
- The waveform in the bar is the one of the player, made to fit. They could look like two different songs
- Uninstalling stops the radio on Ubuntu 24.04 too, where it went on until the next restart

**2.5.6** (2026-12-22)

*Added*
- Crossfade on / off in the speaker pop-up; the seconds stay as set in Settings > Playback
- On an iPhone or iPad, text, rows and buttons follow the text size chosen in Settings > Accessibility, also while the page is open

*Changed*
- With crossfade on, every song crossfades, also songs of the same album; only audiobooks and spoken shows stay out. With crossfade off, songs play gapless
- A button that is on is blue, without a dot under it
- The button for the speaker and volume in the bar has a speaker as its icon on every screen

*Fixed*
- A Mac that asks whether to accept AirPlay is now told the name Homewave, instead of an empty name
- A button that is on stays blue while the pointer is on it

**2.5.5** (2026-12-22)

*Changed*
- Listening in the browser: each of the two players has a stream of its own, so every song arrives at its own sample rate and the browser blends them in a crossfade
- Chrome gets the sound uncompressed, as Safari does; it is still lossless, but can use more network data

*Fixed*
- Listening in the browser with crossfade on: no pause any more after a crossfade between songs of different sample rates
- The first song in the browser after the server starts is no longer silent

**2.5.4** (2026-12-22)

*Fixed*
- The station editor shows the right number of songs: a song with several of the station's genres or styles was counted more than once

**2.5.3** (2026-12-22)

*Added*
- Stations can include or leave out artists and albums, next to genres, styles and moods

**2.5.2** (2026-12-22)

*Added*
- Pick the music libraries that Homewave uses, of your Plex server and of others, and change them later (Settings > Audio Sources)

*Changed*
- Local folders are in the list of audio sources, with a window of their own to add and remove them
- Playlist stations are now called Plex playlists as stations

**2.5.1** (2026-12-22)

*Added*
- Sort by, for internet radio: popularity, name or sound quality in Search, and name, recently played, popularity or country for the stations you follow, either way round
- Your radio stations are in the player while internet radio plays: tap one to switch

*Changed*
- Previous and Next are back for internet radio, and go through the stations you follow
- The player shows the country, sound quality, genre and website of a radio station
- Radio stations you search for show how often they are listened to

*Fixed*
- Small station logos are sharp, and nothing shows behind see-through ones

**2.5.0** (2026-12-22)

*Added*
- Voice control: hold the microphone and say what you want, understood on your own server (Settings > Voice control)
- The microphone button on Bluetooth speakers and headsets works too, without a phone
- Spoken answers, on the speaker or on your device, with natural and fast voices
- Play from another Plex server: your own somewhere else, or one shared with you
- Local folders in the menu at the side, to look through, search and play
- Clear cache, in Settings > Maintenance
- The previous song in the player, next to Next up
- Details shows which library, folder and file a song comes from
- More buttons on Bluetooth speakers and headsets: stop, forward and rewind

*Changed*
- Artists, genres, styles and moods with many songs start within seconds
- The web player loads faster and uses less of the server
- Podcasts play as loud as your music
- Buttons and rows that belong together are joined into one block
- Settings are in a better order, and each section shows how it is set
- The player bar stays while the player is open, on computers and tablets
- Settings shows which Plex account is signed in
- Every cover fades into the next, also from and to the Homewave logo
- Messages say what a button did, instead of Done
- Internet radio shows only the buttons that do something there

*Fixed*
- Changing stations quickly no longer leaves a Bluetooth speaker silent
- A player that hangs is started again by itself
- The queue keeps the playing song in view and follows every change, such as shuffle
- The dots for shuffle and repeat are inside their buttons, and in the player bar too
- On a phone, the label for internet radio and podcasts no longer covers a long title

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

The tests run against a made-up Plex server and a throwaway copy of the program, never the radio you are using:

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
- `vendor/` - the source of pw-airplay, OwnTone and linuxptp that the AirPlay 2 and AES67 programs are built
  from, so builds do not depend on those projects being online
- `.github/workflows/release.yml` - builds all packages and attaches them when a release is published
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
