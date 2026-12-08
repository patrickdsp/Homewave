# Plex Radio Player

**Your own personal FM radio station, playing all your own music!**

**[Download the latest version](https://github.com/patrickdsp/Plex-Radio/releases/latest)** · [Installation](#download-and-installation) · [Building from source](#building-from-source)

Turn your Plex music libraries into one fully automatic radio station, bringing all your music together in one place.

Just like a traditional FM radio, it plays continuously without needing you to choose albums, playlists or press Play.

**And best of all, you don't need your phone, tablet or computer to play music.** Plex Radio runs independently on your Plex server, so your devices remain completely free to use as normal.

It automatically detects and connects to supported speakers, starting playback without you needing to open an app or do anything.

Create stations from your own music genres and decades, listen through Bluetooth and AirPlay speakers, and control everything through a simple web player or terminal.

It's your music, your stations, your speakers – your very own radio station.

## Screenshots

<table>
  <tr>
    <td><img src="docs/images/player.png" alt="Web Player"></td>
    <td><img src="docs/images/stations.png" alt="Stations"></td>
    <td><img src="docs/images/system.png" alt="Speaker Management"></td>
    <td><img src="docs/images/terminal.png" alt="Terminal"></td>
    <td><img src="docs/images/phone.png" alt="Phone"></td>
  </tr>
  <tr>
    <td align="center">Web Player</td>
    <td align="center">Radio Stations</td>
    <td align="center">Speaker Management</td>
    <td align="center">Terminal</td>
    <td align="center">Phone Display</td>
  </tr>
</table>

## Why Plex Radio?

Think of it as having your own personal FM radio station, but instead of broadcasting music chosen by someone else, it plays music from your own Plex libraries.

- **Always ready:** Automatically starts playing when a supported speaker is detected.
- **No device required:** Your phone, tablet and computer aren't needed for playback. They remain free for normal use.
- **Your music:** Plays your own Plex collection, organised into stations by genre and decade.
- **Multiple libraries:** Combines music from different Plex libraries into one radio experience, with the option to keep selected libraries separate.
- **Your speakers:** Connects to supported Bluetooth and AirPlay speakers.
- **No constant interaction:** Set it up once and let it take care of the music.

It's like having a radio station dedicated entirely to your music collection.

## Automatic playback

Once Plex Radio Player is set up, it takes care of playback for you.

- Automatically detects supported speakers when they become available.
- Connects to the detected speaker and starts playing music.
- No need to open the application, visit the web page or press Play.
- No interaction with the application is needed for normal playback after setup.

Set it up once and let the music play.

## Plex Radio vs Plexamp: What's the difference?

Plexamp is a fantastic music player, designed for people who want to browse their music, discover new music, build mixes and control what they're listening to.

**Plex Radio is designed for people who want their music to play automatically, like having their own personal FM radio station!**

Think of the difference between using a music player and switching on a traditional FM radio.

With Plex Radio:

- **No phone or computer needed for playback:** It runs independently on your Plex server. Your phone, tablet and computer remain free for everyday use.
- **Automatic speaker detection:** It detects supported Bluetooth and AirPlay speakers and starts playing without you having to open an app or press Play.
- **Real radio-style stations:** Automatically creates stations from your own music collection, organised by genres, styles and decades.
- **Multiple Plex libraries:** Combine music from multiple Plex libraries into one unified radio experience. You can also keep selected libraries separate, which is ideal for audiobooks, DJ sets and other collections.
- **Unified music search:** Search across your selected Plex libraries from one place instead of having to search each library individually.
- **Server-powered playback:** Your Plex Radio server handles playback independently, without requiring your phone or computer to act as the music player.
- **Always ready:** Set it up once and let it run in the background. No need to keep selecting albums, building queues or managing playback.
- **Simple control:** When you do want to make changes, use the web player or terminal interface from any suitable device.

Plexamp is brilliant when you want to actively choose and explore your music.

Plex Radio is for when you want to switch on your own personal radio station and let it take care of the music, while bringing your different Plex libraries together.

**They're not competing products. They offer two different ways to enjoy your Plex music collection.**

**Plexamp is a music player. Plex Radio is your own radio station, bringing all your music together.**

## Download and installation

Download the latest `.deb` package from the [Releases page](https://github.com/patrickdsp/Plex-Radio/releases/latest). On your Plex server (Ubuntu or Debian), in the folder you downloaded it to, install the package (replace `<version>` with the number in the file name):

```bash
sudo apt install ./plex-radio-player_<version>_all.deb
```

APT installs everything the radio needs, including mpv, PipeWire, BlueZ and ttyd.

Then run the setup as the Linux user who should run the radio — **do not use sudo**:

```bash
plex-radio-setup
```

The setup wizard asks about:

- **Plex:** Enter your server address and sign in. If the Plex token cannot be read from the server on this machine, a QR code and link are provided. Scan the code with your phone, or open the link, sign in to Plex and approve access.
- **Libraries:** Choose which Plex music libraries to use and how each one should play.
  - **Grouped:** Libraries are mixed into stations and search, and played in shuffle mode.
  - **Separate:** Libraries such as audiobooks and DJ sets get their own tab. Albums play one at a time, in order, and continue where you left off. This is recommended when Plex's "Store track progress" setting is enabled.
- **Stations:** Stations are created from the genres and styles in your libraries.
- **Bluetooth speakers:** Optional speaker configuration.
- **Web page:** Configure the web player and terminal page.

Press Enter at any question to accept the suggested answer in brackets.

At the end, setup starts the radio services and displays the addresses for the player and terminal pages, using this machine's network address and the ports listed below.

## Network ports

The following incoming ports are used on the radio server:

| Port | Used for |
|---|---|
| 7682/tcp | Web player page (configurable in setup) |
| 7681/tcp | Terminal page (configurable in setup) |
| 5353/udp | Finding AirPlay speakers (mDNS) |
| 6001-6002/udp | AirPlay control and timing, sent back by the speaker |

Bluetooth does not require any network ports.

If UFW is enabled, setup works out your local network from the server's address and prints the commands needed to open the ports for that network.

The commands look like this. Replace `<local-network>` with your own network:

```bash
sudo ufw allow from <local-network> to any port 7682,7681 proto tcp
sudo ufw allow from <local-network> to any port 5353,6001:6002 proto udp
```

PipeWire uses ports 6001 and 6002 first, and moves up one port only if one is already in use.

For AirPlay speakers on another network or VLAN, mDNS must be forwarded between the networks by your router. The relevant network range must also be allowed through the firewall.

## Using the web player

Open the web player using the address displayed at the end of setup.

The player lets you manage stations, playback and speakers. Normal playback is automatic after setup; you do not need to use the web player to start music.

### System details

Open **System details** below the speaker buttons to access the following features:

- **Schedule:** Automatically switch stations or turn the radio off at specified times.
- **Night mode:** Set times to lower the bass on your speakers using a low shelf filter, and choose how much to reduce it.
- **Plex playlists:** Enable **Station** to play a Plex playlist as a station alongside All Music. Use the heart to choose which playlist the Favourites station plays.
- **Speakers:**
  - Bluetooth speakers can be scanned for, paired and added. Speakers you do not want can be hidden until the next scan.
  - AirPlay speakers appear automatically when they are on the same network.
  - Rename or remove speakers as needed.
  - The radio tests an AirPlay speaker when you add or select it. If the speaker refuses the connection, playback stays on the speaker already in use and the reason is displayed.
  - Apple devices (a Mac with AirPlay Receiver enabled, Apple TV and HomePod) and some AirPlay 2 speakers require Apple pairing, which PipeWire 1.6 cannot provide. These devices may refuse the connection.
- **Tools:** Restart the radio or web page, update stations and rebuild caches.

### Managing stations

Use the pencil icon beside a station to edit it.

You can also create stations using **+ New station** or **+ New decade**.

The terminal page provides the same tools under **E**.

## Commands

The following commands are available from the terminal:

| Command | Description |
|---|---|
| `plex-radio` | Open the terminal interface in the current terminal |
| `plex-radio-setup` | Run setup again, or configure one part: `libraries`, `stations`, `speakers` or `network` |
| `plex-radio-setup signin` | Sign in to Plex again (displays the QR code) |
| `plex-radio-recache` | Rebuild years, stations and all station track lists |
| `plex-radio-stations` | List the stations |
| `plex-radio-uninstall` | Turn off the radio and run the uninstall process |

Restart the radio while keeping its current playback position:

```bash
systemctl --user restart plex-radio
```

Restart the web player:

```bash
systemctl --user restart plex-radio-gui
```

The cache rebuild also runs automatically every day at 05:00.

**Speaker signal strength:** Displaying signal strength for a speaker requires a small sudo rule. Run `plex-radio-setup speakers` to be offered the option to add it. This cannot be configured from the web page.

## Stations

Stations are generated from a built-in map of music genres and styles.

A station is kept when it contains at least `min_tracks` tracks (30 by default).

Genres and styles not recognised by the built-in map are matched by keyword. Anything that still cannot be matched is listed.

Your changes are preserved when stations are updated. Edited, added and deleted stations remain as you configured them.

### Station entries

Station definitions support:

| Entry | Description |
|---|---|
| `Rock` | Include a genre |
| `style:Name` | Include a specific style |
| `-Name` | Exclude a genre |
| `-style:Name` | Exclude a style |
| `years:1970-1979` | Include tracks from a decade or year range |
| `playlist:<Plex playlist id>` | Use a Plex playlist |

A year range can be used by itself or combined with a genre station to limit that station to specific years.

## Updating

Download the newer Debian package from the [Releases page](https://github.com/patrickdsp/Plex-Radio/releases/latest) and install it the same way:

```bash
sudo apt install ./plex-radio-player_<new-version>_all.deb
```

Your settings are retained during updates, and the web page restarts with the new version.

## Configuration and files

The program and its configuration are stored in the following locations:

| Location | Contents |
|---|---|
| `/opt/plex-radio-player/` | The program |
| `/usr/lib/systemd/user/plex-radio-*` | User services (one set per user who runs setup) |
| `/etc/pipewire/` | Audio settings |
| `/etc/wireplumber/` | Audio settings and AirPlay discovery |
| `~/Plex-Radio/config.json` | Settings for Plex, libraries, web page, schedule, night mode and playlists |
| `~/Plex-Radio/stations.json` | Station definitions |
| `~/Plex-Radio/speakers.json` | Bluetooth speaker settings |
| `~/Plex-Radio/token` | Plex authentication token |
| `~/Plex-Radio/README.md` | This guide, copied here by setup and updates |
| `~/Plex-Radio/...` | Generated track lists, years, playback positions and web page certificate |

`config.json` is safe to edit by hand.

Schedule and night mode changes are detected automatically. Other manual changes require restarting the web player:

```bash
systemctl --user restart plex-radio-gui
```

**Important:** Keep the Plex token file private.

## Uninstalling

To uninstall using the supplied command:

```bash
plex-radio-uninstall
```

This turns off the radio for your user, asks whether you want to delete your settings and track lists in `~/Plex-Radio`, and offers to remove the program.

Alternatively, remove only the program using APT:

```bash
sudo apt remove plex-radio-player
```

This leaves your `~/Plex-Radio` folder and settings intact. If you install the program again, it can use the existing configuration.

## Building from source

The program is Python, shell and systemd files under `src/`. To build the package yourself on Debian or Ubuntu (needs `dpkg-deb`):

```bash
./build.sh
```

The package is written to `dist/` and the script prints its SHA-256 checksum. The version comes from `src/DEBIAN/control`, and the guide inside the package is this README.

| Path | Contents |
|---|---|
| `src/opt/plex-radio-player/` | The program |
| `src/usr/lib/systemd/user/` | User services and timers |
| `src/etc/pipewire/`, `src/etc/wireplumber/` | Audio and Bluetooth settings |
| `src/usr/bin/` | The commands (links to the program) |
| `src/DEBIAN/` | Package information and the install and remove scripts |
| `docs/images/` | Screenshots used in this README |

## Licence

Plex Radio Player is free software, released under the [GNU General Public License v3.0](LICENSE).

## Disclaimer

Plex is a trademark of Plex, Inc. This program is not made by or affiliated with Plex, Inc.
