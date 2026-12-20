# Homewave for Plex 2.3.3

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
- Create, edit, duplicate and delete stations; your changes stay when stations are updated.
- Mix music from Plex, folders on the server, podcasts and internet radio in one station.
- Filter by genre, style and mood, and by year and rating rules like Plex's smart playlists.
- Plex playlists as stations, and any station as a Plex smart playlist.
- Station groups: add your own (one for each person at home, say), click a name to rename or remove it, and move any
  station to any group in the station editor. Each group folds away with its arrow; every phone or computer
  remembers for itself which ones are folded. Removing a group keeps its stations.
- Stations in different groups can have the same name. Where no groups are shown, such as the schedule and Home
  Assistant, the group is added to the name.
- Save anything that plays as a station: a mix, a Sonic Adventure, an album, an artist, a genre.
- Tap **Queue** to see what's coming up and jump to any song. A song that can't be played is skipped, and the page says
  which one and why.

### Discover
- **Guest DJ:** six DJs, as in Plexamp, that slip songs between the station's songs: the closest sounding song,
  more from the artist, songs from the same years, or a short path to the next song.
- **Mix builder:** pick artists and albums and play them together, alone or with similar artists.
- **Sonic Adventure:** pick a start and an end song, and hear a path of songs from one to the other.
- **Similar albums** and **Similar songs** start a new radio from what's playing. Tap the album to carry on with
  the whole album.
- Lyrics for the song playing.

### Pages
- **Home:** the whole player with its large cover; the last 4 stations you used; go on where you left off (stations with
  Resume on; the × takes one off the list and keeps its place); and the songs played last. **Search**, **Stations** and
  **Settings** have pages of their own.
- On the other pages, and on Home once you scroll down, a bar at the top shows what plays. Click or drag its blue line to
  move through the song. Tap the bar for **Now Playing** (tap its top to close it), the same player as on Home: the waveform, volume, speakers, repeat, Guest DJ, similar
  music, queue, lyrics and night mode. Year, genre, label and your rating are by the title; **Details** has the
  styles, moods, critic rating and file. A song without a cover shows its own sound as a moving wave, flat when
  paused.

### Ratings, search and browse
- 0 to 5 stars, half stars included, saved in Plex. The heart gives 5 stars in one tap.
- Plays count in Plex: a song that has played to 5% gets its play count and last played. Change the % or turn it
  off in **Settings > Connections**.
- One search across all your libraries: everything at once, or only artists, albums or songs, grouped by library.
- Browse genres, styles, moods, and each library by artist, album and song.

### Libraries and resume
- Each station picks its libraries: All, or only the ones you choose.
- Play shuffled, or in order: album by album, track by track.
- Resume carries on where you left off, in every album you started.
- Saved spots are forgotten when an album ends, or after 60 days (set in **Settings > Playback**).
- Ideal for audiobooks and DJ sets: one station per library, in order, with Resume on.

### Local Folders
- Stations can play folders of music on the server, also when that music is not in Plex: DJ sets, old recordings,
  a friend's collection.
- First add your music folders in **Settings > Audio Sources > Music folders**: pick a drive or mount of the server, then
  the folder. Add as many as you like, on any drive. In a terminal, `homewave-setup folders` does the same and takes any
  path.
- Then turn on **Local Folders** under **Music** when you make or edit a station. With **Plex** on as well, songs from both are
  mixed: the genres, years, ratings and libraries you pick go for the songs from Plex. **Choose folders** opens a browser where you
  tick one folder or more. What is in their subfolders plays too. Files you add later play the next time the station
  starts.
- Shuffle, In order (by folder and file name, 2 before 10), Resume, crossfade, podcasts or internet radio between the songs, the schedule
  and Home Assistant work as for other stations.
- Titles, artists and covers come from the files. Without tags the file name is used, such as `03 - Artist - Song.mp3`,
  and a picture called cover, folder, front or album in the same folder.
- Songs play as loud as the rest: by their ReplayGain tag, or else measured from a few pieces of the song.
- What Plex also has keeps its rating, play count and similar music. Without Plex a song has none of these, and those
  buttons are off while it plays.
- Only mp3, flac, m4a, aac, ogg, opus, wav, alac, aiff and wma files in your music folders can play. Links and hidden files
  are left out. Anyone who can open the web page can add or remove a music folder, and sees the names of the folders on
  the drives. Removing one leaves the music itself alone.
- The user that runs Homewave needs read access to the folders.

### Podcasts

- The search box on the **Search** page finds music and podcasts. Type a name and press Enter to look for new
  podcasts, or paste the address of a feed, and follow them. No account is needed. Names are looked up in Apple's
  podcast directory, which gets the words you search for, but only when you press Enter or tap **Find**.
- Every episode keeps its place. Episodes you started show on Home under Continue listening, and one heard to the
  end counts as played. The next in the list follows by itself: newest first, or from the start for a serial.
- While a podcast plays, two more buttons jump 10 seconds back or ahead.
- **Mixed stations:** in the station editor, pick podcasts to play between the songs: one episode after every 3, 5,
  10 or 20. For podcasts only, turn **Plex** and **Local Folders** off. Episodes heard to the end are left out.
- **Mixed lists:** **Play next** and **Add to queue** put an episode between the songs that play. Saved as a station,
  such a queue keeps its order; Homewave keeps it itself, as Plex cannot hold podcasts.
- Feeds are read every hour. Episodes play straight from the podcast's own server and are not downloaded.

### Internet radio
- Live stations from all over the world, without an account. Pick **Radio** on the **Search** page and type a name or a
  genre, or pick a country or genre: the menu has the genres that country's stations give, such as MPB for Brazil. For
  many countries you can pick a state or province too. For a city, pick the country and type its name.
- The play button plays a station straight away. **Follow** keeps it on the **Search** page and at the bottom of
  the **Stations** page, next to your podcasts, and **Add** puts it in your stations. The × on a followed station stops following it.
- Stations are looked up in the free directory [Radio Browser](https://www.radio-browser.info), which gets the words you
  search for, but only when you press Enter, tap **Find** or pick a country or genre.
- An added station is a station like any other: it has a group (**Internet Radio** to start with), and works in the
  schedule, in Home Assistant and in the terminal. Rename, move or delete it in the station editor.
- **Now Playing** shows **Live** in place of the waveform, with the artist and song for stations that send them. Tap the
  artist to play what you have of them.
- Previous and next go to your other internet radio stations. Stop, and play again: you hear what is on air then.
- A station that drops is opened again by itself. Loud stations are turned down to the level of your music; this is
  measured once, so the first time can be louder.
- **Between the songs:** in the station editor, pick internet radio stations you follow or added to play between the
  songs, after every 3, 5, 10 or 20, for 5, 15, 30 or 60 minutes at a time. **Next** goes back to the music sooner, and a
  station that does not answer is passed over.
- Live radio has nothing to wind through, rate or repeat, so Guest DJ, similar music and Lyrics are off while it plays.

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
- Line out: the server's own audio outputs (line out, HDMI, a USB interface) as speakers. Each song plays at
  its own rate, or pick one rate the output supports.

### Steady sound
- Crossfade between songs: two players take turns, so one song flows into the next. Songs of one album stay
  gapless. Set the length, or turn it off.
- Real-time priority, so a busy Plex scan does not break up the music.
- The best Bluetooth codec, a lighter one on a weak signal, and back once the signal is strong.
- Signal strength for every Bluetooth speaker.

### Web player and terminal
- The web player works in any browser at home, phones included, in a light, dark or automatic look. Every
  button explains itself when you hover over it.
- Your own colours: every colour of the web player is in one file you can copy and edit.
- **Settings > Maintenance** backs up your settings to a file and puts them back: stations, groups, schedule, playback,
  speakers, podcasts, internet radio and colours. Passwords and the Plex sign-in are never in it, nor are podcast addresses that hold a
  personal key. **Undo** takes the last restore back.
- The `homewave` command shows the same pages in a terminal, for example over SSH: Home, Search, Stations and
  Settings, with the Queue, Lyrics and Details tabs under the player. Everything can be clicked, and every key is
  listed at the bottom.
- `homewave-report` gathers what is needed when asking for help, with passwords left out.

### Home Assistant
- Homewave as a media player in Home Assistant, with the [Homewave integration](https://github.com/patrickdsp/homewave-ha):
  what plays, the controls, volume, stations, the speaker or group, night mode, and the Favourite, Similar
  albums and Similar songs buttons. Version 1.2 of the integration also shows covers for podcasts, internet radio and
  folder stations.
- Home Assistant finds Homewave on the network by itself. Turn that off in **Settings > Connections**.
- Through Home Assistant's HomeKit Bridge it can show in Apple Home too.

<table>
  <tr>
    <td><img src="docs/images/player-light.png" alt="The web player in the light look" width="300"></td>
    <td><img src="docs/images/home.png" alt="Home: the player, recent stations, where you left off and what played last" width="300"></td>
    <td><img src="docs/images/stations.png" alt="Radio stations" width="300"></td>
    <td><img src="docs/images/system.png" alt="Speaker management" width="300"></td>
    <td><img src="docs/images/edit-stations.png" alt="Editing a station" width="300"></td>
    <td><img src="docs/images/mix.png" alt="Search and the mix builder" width="300"></td>
    <td><img src="docs/images/podcasts.png" alt="A podcast and its episodes" width="300"></td>
    <td><img src="docs/images/terminal.png" alt="Terminal screen"></td>
    <td><img src="docs/images/phone.png" alt="Phone display"></td>
    <td><img src="docs/images/lock.png" alt="Lock screen controls"></td>
  </tr>
  <tr>
    <td align="center">Light look</td>
    <td align="center">Home</td>
    <td align="center">Radio stations</td>
    <td align="center">Speaker management</td>
    <td align="center">Editing a station</td>
    <td align="center">Search and mix</td>
    <td align="center">Podcasts</td>
    <td align="center">Terminal screen</td>
    <td align="center">Phone display</td>
    <td align="center">Lock screen</td>
  </tr>
</table>

## Good to know
- Homewave talks to your Plex server and your speakers. Signing in to Plex at setup is the one time it talks to
  plex.tv. Outside services are used only for podcasts and internet radio. Searching for a podcast asks Apple's
  podcast directory, and the feeds, pictures and episodes of those you follow come from their own servers. Searching
  for a radio station asks radio-browser.info, which sees the words and your server's internet address; a station and
  the server its logo is on see that address too when you listen or its logo is shown.
- Homewave plays to one speaker, or one group of AirPlay 2 speakers in sync, at a time.
- AirPlay 2 comes with the packages for Ubuntu 26.04 and Debian 13. It is tested with a Mac's AirPlay Receiver;
  other AirPlay 2 speakers are expected to work.
- AirPlay speakers on another network (VLAN) need mDNS forwarded by your router.
- AirPlay 2 and AES67 both use the PTP ports, so one of them runs at a time. AirPlay is the default; switch in
  **Settings > Speakers**. AES67 is tested on a RAVENNA network; other AES67 gear is expected to work.

## Plex Pass
Homewave works with a free Plex account. Plex Pass adds Plex's sonic analysis, which a few features use.

| without Plex Pass | with Plex Pass, also |
|---|---|
| stations from genres, styles, moods, decades and ratings | Similar songs and Similar albums |
| your Plex playlists, the schedule and night mode | Sonic Adventure |
| every speaker, crossfade and the line out rates | Guest DJs Stretch, Freeze and Gemini |
| search, browse, star ratings and the mix builder | sound-based picks for **With similar artists** |
| Guest DJs Contempo, Groupie and Twofer | |

Without Plex Pass, **With similar artists** in the mix builder uses Plex's list of similar artists instead.
Lyrics from Plex's online service need Plex Pass; lyric files (`.lrc`) next to your songs show without it.

## Changelog
- **2.3.3** (2026-12-20):
  - **Menu:** the page you opened the player from stays highlighted while the player is open.
  - **Stations:** the internet radio stations and podcasts you follow show at the bottom of the page, also in the terminal.
- **2.3.2** (2026-12-20):
  - **Terminal:** text pasted into the terminal screen by accident is ignored, so a command meant for the shell can't press
    its keys. The search box still takes pasted text.
  - **Mixed stations:** one station can now play music from Plex, folders, podcasts and internet radio together. In the
    station editor, turn on **Plex**, **Local Folders** or both, and pick internet radio stations to play between the
    songs for 5, 15, 30 or 60 minutes at a time.
  - **Station editor:** podcasts and internet radio stations that are picked show their names, each with its own **×**, and
    one **×** removes them all.
  - **Schedule:** type over a time to change it; its station stays. `homewave-setup schedule` can do so too.
  - **Folders** are called **Local Folders** everywhere, and audio sources are listed in alphabetical order.
    **Internet Radio** there has a button that opens its search.
  - **Home** has the whole player at the top, with the large cover and all controls, on phones and computers. Below it are
    the last 4 stations as **Recent stations** (it was called Your stations), Continue listening and Recently played.
    When you scroll down, the small player comes in at the top.
  - **Follow internet radio:** stations you follow have an area of their own on the **Search** page, as podcasts do, also
    in the terminal. They can be mixed into other stations without being stations themselves.
  - **Details** links to the website of the internet radio station or podcast that plays, when it has one.
- **2.3.1** (2026-12-20):
  - **Station editor:** **Include** and **Exclude** are back next to the search box, so a genre, style or mood can be left
    out of a station straight away. Names in the station show **+** or **−**: tap one to switch it.
  - **Internet radio:** the red **Live** notice shows everywhere a live stream is playing: the player at the top, the
    station's button and the list of stations found, and in the terminal.
  - **Queue, Lyrics, Details and Night** press in like the other buttons, and sit below Guest DJ on every page.
  - Buttons that belong together are joined in more places, and **Your stations** takes less room on a phone.
  - **Internet radio:** Canada's list has every province and territory, Nunavut too.
- **2.3.0** (2026-12-20):
  - **Folder stations:** play folders of music on the server, from any drive or mount, also when it is not in Plex. Add
    music folders in **Settings > Audio Sources**.
  - **Station editor:** a tidier layout, with everything a station plays in one list. Tap a genre, style or mood in it to
    leave it out instead.
  - **Internet radio:** a play button on every station found, to listen without adding it. Genres
    come from the stations of the country you pick, in any spelling, and many countries have a menu of states or provinces.
- **2.2.0** (2026-12-20):
  - **Internet radio:** find live stations by name, genre or country, try them, and add them to your stations. They show
    the song on air when the station sends it, come back by themselves after a drop, and play at the level of your music.
- **2.1.0** (2026-12-20):
  - **Pages:** Home, Search, Stations, Settings and Now Playing are separate pages, with a bar at the top that shows
    what plays. Home has the player's controls, the stations you used last, where you left off and the songs
    played last. The bar's blue line can be dragged to move through the song.
  - **Podcasts:** find, follow and play them, with every episode's place kept. Stations and queues can mix podcasts
    with your music.
  - **One search box** for artists, albums, songs and podcasts at once.
  - **Stations:** duplicate one, add and remove groups and fold each one, and use the same name in two groups.
    Stations that play in order keep their year rules, and saved lists play in their own order.
  - **Now Playing:** year, genre, label and rating by the title, repeat with the player's buttons, and a song that
    can't be played is named with the reason. A song without a cover shows its sound as a moving wave.
  - **The logo:** the wave is now shaped like a W, and moves while music plays.
  - **Settings backup**, with restore and undo. Passwords and the Plex sign-in are never in it.
  - **The terminal** shows the same pages as the web player. Its **Count as played** switch changed the resume spots
    setting instead; that is fixed.
  - **Steadier:** a sound output that hangs is opened again by itself.
  - **Safer:** other websites cannot control the player, a saved AirPlay password is never shown, and
    `homewave-setup ports` opens the firewall for the networks you pick, changing no other rules.
- **2.0.1** (2026-12-17): A sample rate menu for line outs: Auto plays each song at its own rate, or pick one
  rate from those the output supports. Similar songs is back in place of Similar artists, with up to 300 songs.
  The station playing shows in blue again, Playback is tidier, the night bass cut saves by itself, and the
  volume shows straight away on Bluetooth speakers.
- **2.0.0** (2026-12-17): A redesigned web player: light, dark and automatic looks, one set of colours you can
  edit, joined buttons and tooltips everywhere. Crossfade between albums with two players. Guest DJ, the mix
  builder and Sonic Adventure. Save anything that plays as a station, and sort stations into three groups you
  can rename and fold away. Browse each library down to the songs. System details is now Schedule, Playback,
  Speakers, Connections and Maintenance. Same genre is replaced by Guest DJ
  and the mix builder; All Music and Favourites are no longer made by Homewave.
- **1.4.0** (2026-12-15): AES67 output for AES67 and RAVENNA gear, following the network's rate and clock. The
  server's own line out as a speaker. Check ports.
- **1.3.0 to 1.3.13** (2026-12-11 to 2026-12-15): Groups of AirPlay 2 speakers that play in sync, speakers in
  any order. Moods, and year and rating rules for stations. Plays count in Plex. Home Assistant finds Homewave by
  itself. Lock screen controls on iPhone and iPad. Stations pick their libraries, play shuffled or in order, and
  resume.
- **1.2.0 to 1.2.35** (2026-12-10): AirPlay 2 built in, with pairing. One tap to switch speakers, steadier
  Bluetooth sound and `homewave-report`.
- **1.1.0 to 1.1.6** (2026-12-08 to 2026-12-10): Renamed from Plex Radio Player to Homewave. Star ratings and
  Plex smart playlists from stations.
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

If UFW is enabled, setup shows the networks this server is on and asks which ones to let in. Press Enter for your
local network, or type others, such as a VLAN with speakers or a VPN, separated by commas. It then adds only the
rules that are missing and says which; your other rules are never changed or removed. `homewave-setup ports` does
it again at any time, and **Settings > Maintenance > Check ports** shows which ports those networks can
reach. By hand, with `<local-network>` replaced by your own network:

```bash
sudo ufw allow from <local-network> to any port 7682 proto tcp
sudo ufw allow from <local-network> to any port 5353,6001:6002,319:320,9875,6011:6012 proto udp
```

Homewave uses IPv4 only, so it needs no IPv6 rules.

The web player has no login: anyone on the networks you let in can use it, so do not open it to the internet. Other
websites open in a browser on your network cannot control it.

**Other names:** over plain `http`, the player answers to addresses and to names on a home network (`plex`,
`plex.local`, `plex.lan`). If you reach it by a name of your own, for example through a reverse proxy, add that name
to `web` in `~/Homewave/config.json`: `"names": ["radio.example.com"]`. Over `https` any name works.

### AirPlay 2 speakers
The packages for Ubuntu 26.04 and Debian 13 include AirPlay 2 support, ready to use. It is built on
[pw-airplay](https://github.com/superlemon57/pw-airplay) and the AirPlay 2 sender of
[OwnTone](https://github.com/owntone/owntone-server), with Homewave's changes. AirPlay 2 speakers on your network
appear by themselves; nothing else needs installing.

Open **Settings > Speakers** on the web player. AirPlay 2 speakers are listed as "AirPlay 2". Add one: the
radio sends it a few seconds of a tone too quiet to hear, to test it. If it asks to be paired, a field for its
password or PIN appears next to it. Enter it and press **Pair**, and accept on the speaker if it asks. This is
needed once per speaker, and only for speakers that ask. To change a saved password or PIN later, press
**Password** next to the speaker; the saved one is not shown. To clear it, remove the speaker and add it again.
- **A Mac:** in System Settings > General > AirDrop & Handoff, turn on AirPlay Receiver, set "Allow AirPlay for"
  to "Anyone on the same network" or "Everyone", turn on **Require password** and enter that password in
  Homewave. A Mac is set to NTP timing automatically.
- **Other speakers:** enter the PIN the speaker shows, if it shows one.

The settings, including saved speaker passwords, are in `~/Homewave/airplay2.conf`. To check on it:

```bash
systemctl --user status homewave-airplay2 homewave-airplay2-engine
```

### AES67
For AES67 and RAVENNA gear (Dante gear with AES67 turned on too). In **Settings > Speakers**, set
**Network speakers play through** to **AES67**. AirPlay is switched off completely, and **AES67** is added to the speakers. Switching
back to AirPlay unloads AES67 the same way.

- **The stream:** 2 channels (Left and Right), 24-bit, multicast, announced on the network (SAP) as
  "Homewave on" and the server's name. Subscribe to it on your receiver or in your network manager.
- **Rate:** **Auto** follows the rest of the network. When another stream changes rate, Homewave follows at once,
  so it never holds the network back. A fixed rate from 44.1 to 192 kHz can be picked in **Settings > Speakers** instead. At
  176.4 and 192 kHz, songs above 48 kHz are converted down to 48 kHz first (a PipeWire limit).
- **Clock:** follows your network's PTP master (domain 0) and never becomes the master. **Settings > Speakers** shows whether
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
| `homewave-setup folders` | add or remove music folders, for stations from folders of music |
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
| `source:podcasts~<podcast id>` | play this podcast's episodes between the songs |
| `source:radio~<station id>` | play this internet radio station for a while between the songs |
| `folder:<folder id>` | play this folder and its subfolders; made in the station editor |
| `live:<station id>` | play this internet radio station; made with **Add** on the Search page |

Year and rating rules work on their own, or combined with genres, styles and moods. A station matches all its
rules. Unrated tracks match no rating rule.

## Configuration and files

| location | contents |
|---|---|
| `/opt/homewave/` | the program |
| `/opt/homewave/colours-default.css` | the web player's colours, each one explained |
| `/usr/lib/systemd/user/homewave-*` | user services (one set per user who runs setup) |
| `/etc/pipewire/` | audio settings |
| `/etc/wireplumber/` | audio settings and AirPlay discovery |
| `~/Homewave/config.json` | settings for Plex, libraries, web player, schedule, night mode, playlists, crossfade, Guest DJ, station groups, line out rates and colours |
| `~/Homewave/stations.json` | station definitions |
| `~/Homewave/station-opts.json` | each station's libraries, order and resume |
| `~/Homewave/spots.json` | saved spots in albums, for In order stations with Resume on |
| `~/Homewave/recent.json` | the last 60 songs played, for the Home page |
| `~/Homewave/sources.json` | the podcasts you follow, and your internet radio stations |
| `~/Homewave/places.json` | how far each podcast episode was played |
| `~/Homewave/lists/` | saved lists with podcasts in them |
| `~/Homewave/backups/` | settings backups made in the terminal, and the copy **Undo** uses |
| `~/Homewave/secrets/` | sign-ins of other sources, if any: keep this folder private |
| `~/Homewave/speakers.json` | the speakers, in the order of the speaker buttons |
| `~/Homewave/token` | Plex sign-in token: keep this file private |
| `~/Homewave/airplay2.conf` | AirPlay 2 settings, including saved speaker passwords: keep it private |
| `~/Homewave/aes67.conf` | the AES67 stream, written by Homewave while AES67 is on |
| `/etc/linuxptp/homewave-ptp4l.conf` | the AES67 clock (PTP), follower only |
| `~/Homewave/colours-user.css` | your own colours, made when you pick **User** colours in **Settings > Maintenance** |
| `~/Homewave/tls/` | the web player's certificate, for `https` |
| `~/Homewave/cache/library.json` | every song in your music libraries, for song search, rebuilt every six hours |
| `~/Homewave/cache/folders.json` | titles of the songs in folder stations; `folder-gain.json` has their loudness |
| `~/Homewave/cache/podcasts/` | the feeds of the podcasts you follow |
| `~/Homewave/cache/line-rates.json` | the rates each line out supports |
| `~/Homewave/README.md` | this guide, copied here by setup and updates |
| `~/Homewave/...` | generated track lists, years and playback positions |

`config.json` is safe to edit by hand. Schedule and night mode changes are picked up automatically. Other changes
need a restart of the web player (`systemctl --user restart homewave-gui`). Counting plays in Plex is set in
**Settings > Connections**.

To use your own colours, pick **User** under Colours in **Settings > Maintenance**. Homewave copies its
colour file to `~/Homewave/colours-user.css`; edit that copy and reload the page. **Default** goes back to the
built-in colours, and your file is kept.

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
- `tests/` - the tests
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
