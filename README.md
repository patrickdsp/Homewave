# Plex Radio Player

**Turn your personal Plex music library into your own radio station.**

Plex Radio Player creates genre and decade-based radio stations from your Plex music library, with a web player, terminal interface and support for Bluetooth and AirPlay speakers.

Listen to your music the way you want: discover music through automatically generated stations, create your own stations, play Plex playlists, or enjoy separate libraries such as audiobooks, DJ sets and radio shows.

## Features

- **Genre and style stations** – Automatically generated from the genres and styles in your Plex music library.
- **Decade stations** – Discover music by year and decade.
- **Custom stations** – Create, edit and customize your own stations.
- **Plex playlists** – Play Plex playlists as stations, including a dedicated Favourites station.
- **Separate libraries** – Keep audiobooks, DJ sets and radio shows separate from regular music, with album-by-album playback.
- **Playback memory** – Separate libraries remember where you stopped listening.
- **Web player** – Control playback, stations and speakers from your browser.
- **Terminal interface** – Access the radio and its tools directly from a terminal.
- **Bluetooth speakers** – Discover, pair and manage Bluetooth speakers.
- **AirPlay speakers** – Automatically discover compatible AirPlay speakers on your network.
- **Playback scheduling** – Automatically change stations or turn the radio off at scheduled times.
- **Night mode** – Reduce bass levels during specified hours.
- **Automatic cache updates** – Refresh years, stations and track lists daily.

---

## Installation

Plex Radio Player runs on Ubuntu and Debian.

### 1. Install the package

On your Plex server, install the downloaded `.deb` package:

```bash
sudo apt install ./plex-radio-player_1.0.10_all.deb
```

APT installs the dependencies required by the radio, including mpv, PipeWire, BlueZ, ttyd and other components.

### 2. Run the setup wizard

Run setup as the Linux user who will operate the radio.

**Do not run setup with sudo.**

```bash
plex-radio-setup
```

The interactive setup wizard guides you through the configuration.

### 3. Configure Plex

Enter your Plex server address and authenticate with your Plex account.

If the Plex token cannot be read directly from the server, setup displays a QR code and a link.

Scan the QR code with your phone, or open the link in a browser, sign in to Plex and approve access.

### 4. Select your music libraries

Choose which Plex libraries the radio should use and how each library should behave.

**Grouped libraries**

Music is combined into the radio stations and search, with tracks shuffled.

**Separate libraries**

Libraries such as audiobooks, DJ sets and radio shows get their own tab.

Playback is album by album, in order, and remembers where you stopped.

Separate playback is recommended when Plex's **Store track progress** setting is enabled.

### 5. Configure stations and speakers

Setup generates stations from the genres and styles found in your selected libraries.

You can also configure Bluetooth speakers and web player settings.

Bluetooth configuration can be skipped and completed later.

Press Enter at any question to accept the suggested value shown in brackets.

When setup finishes, it starts the radio services and displays the player and terminal page addresses, using the server's own network address and configured ports.

---

## Accessing the radio

The installation provides two interfaces:

| Interface | Default port | Description |
|---|---:|---|
| Web player | 7682 | Browser-based radio player and controls |
| Terminal page | 7681 | Terminal-based interface and tools |

Open the addresses displayed at the end of setup from another device on your local network.

The ports can be changed during setup.

---

## Network and firewall configuration

The following incoming ports are used on the radio server:

| Port | Protocol | Purpose |
|---|---|---|
| 7682 | TCP | Web player |
| 7681 | TCP | Terminal page |
| 5353 | UDP | AirPlay speaker discovery (mDNS) |
| 6001–6002 | UDP | AirPlay control and timing |

Bluetooth does not require additional network ports.

### UFW firewall

If UFW is enabled, setup determines the local network from the server's address and prints the appropriate firewall commands.

They look like this:

```bash
sudo ufw allow from <local-network> to any port 7682,7681 proto tcp

sudo ufw allow from <local-network> to any port 5353,6001:6002 proto udp
```

Replace `<local-network>` with your actual local network range.

### AirPlay across VLANs

AirPlay speakers on another network or VLAN require mDNS traffic to be forwarded between networks by your router.

The corresponding network range must also be allowed through the firewall.

PipeWire uses UDP ports 6001 and 6002 first, moving to the next port only when one is already occupied.

---

## Using the web player

Open **System details**, below the speaker buttons, to access additional settings and tools.

### Schedule

Schedule station changes or automatically turn the radio off at specified times.

### Night mode

Configure times when bass levels should be reduced on your speakers.

Night mode uses a low-shelf filter, with an adjustable reduction level.

### Plex playlists

Enable **Station** for a Plex playlist to make it available as a station alongside All Music.

Use the heart icon to select which playlist the Favourites station plays.

### Speakers

Manage your Bluetooth and AirPlay speakers.

**Bluetooth**
- Scan for nearby speakers.
- Pair and add speakers.
- Hide unwanted devices until the next scan.
- Rename or remove configured speakers.

**AirPlay**
- Speakers appear automatically when available on the same network.
- Rename or remove speakers.
- The radio tests an AirPlay speaker when you add or select it.
- If a speaker refuses the connection, the radio stays on the current speaker and explains why.

**AirPlay compatibility note**

Apple devices such as Macs with AirPlay Receiver enabled, Apple TV and HomePod, along with some AirPlay 2 speakers, require Apple pairing.

PipeWire 1.6 cannot perform this pairing, so these devices may refuse the connection.

### Tools

The Tools section provides options to:

- Restart the radio.
- Restart the web page.
- Update stations.
- Rebuild caches.

### Custom stations

Use the pencil icon beside a station to edit it.

You can also create stations using:

- **+ New station**
- **+ New decade**

The terminal interface provides the same tools under **E**.

---

## Stations

Stations are generated from a built-in map of music genres and styles.

A station is only created when it contains at least `min_tracks` tracks. The default minimum is 30.

Genres and styles not recognized by the built-in map are matched using keywords. Any remaining unmatched genres and styles are listed.

Your own station changes are preserved when stations are updated. Edited, added and deleted stations remain that way.

### Station entries

Station definitions support the following entries:

| Entry | Description |
|---|---|
| `Genre name` | Include a genre |
| `style:Name` | Include a specific style |
| `-Name` | Exclude a genre |
| `-style:Name` | Exclude a style |
| `years:1970-1979` | Limit a station to a year range |
| `playlist:<Plex playlist id>` | Use a Plex playlist |

Year ranges can be used on their own or to limit a genre station to a particular period.

---

## Commands

All commands are run as the Linux user operating Plex Radio Player, unless otherwise indicated.

| Command | Description |
|---|---|
| `plex-radio` | Open the terminal interface in the current terminal |
| `plex-radio-setup` | Run the full setup wizard |
| `plex-radio-setup signin` | Authenticate with Plex again (displays QR code) |
| `plex-radio-setup libraries` | Configure Plex libraries |
| `plex-radio-setup stations` | Configure stations |
| `plex-radio-setup speakers` | Configure speakers |
| `plex-radio-setup network` | Configure network settings |
| `plex-radio-recache` | Rebuild years, stations and station track lists |
| `plex-radio-stations` | List available stations |
| `plex-radio-uninstall` | Turn off and uninstall the radio |

### Restart services

Restart the radio while preserving its playback position:

```bash
systemctl --user restart plex-radio
```

Restart the web player:

```bash
systemctl --user restart plex-radio-gui
```

### Rebuild caches

Rebuild years, stations and all station track lists:

```bash
plex-radio-recache
```

This also runs automatically every day at 05:00.

### Speaker signal strength

Displaying speaker signal strength requires a small sudo rule.

Run:

```bash
plex-radio-setup speakers
```

The setup wizard offers to add the required rule. This cannot be configured from the web player.

---

## Updating

Download the new `.deb` package and install it using:

```bash
sudo apt install ./plex-radio-player_<new-version>_all.deb
```

For example:

```bash
sudo apt install ./plex-radio-player_1.0.11_all.deb
```

Your existing configuration and settings are preserved.

The web player automatically restarts with the new version.

There is no need to run the full setup wizard after a normal update.

---

## Configuration and files

Plex Radio Player stores its program files, services and user configuration in the following locations.

### Program files

| Location | Description |
|---|---|
| `/opt/plex-radio-player/` | Application program files |
| `/usr/lib/systemd/user/plex-radio-*` | User systemd services |
| `/etc/pipewire/` | Server audio configuration |
| `/etc/wireplumber/` | Audio and AirPlay discovery configuration |

### User configuration

All user settings are stored in:

```bash
~/Plex-Radio/
```

| File | Description |
|---|---|
| `config.json` | Plex, libraries, web player, schedule, night mode and playlists |
| `stations.json` | Station definitions |
| `speakers.json` | Bluetooth speaker configuration |
| `token` | Plex authentication token |
| `README.md` | This guide |

Other generated files include track lists, years, playback positions and the web page certificate.

**Important:** Keep your Plex token private.

### Editing configuration manually

`config.json` is safe to edit by hand.

Schedule and night mode changes are picked up automatically.

Other manual changes require restarting the web player:

```bash
systemctl --user restart plex-radio-gui
```

---

## Uninstallation

To remove Plex Radio Player, run:

```bash
plex-radio-uninstall
```

The uninstaller:

1. Turns off the radio for your user.
2. Asks whether you want to delete your settings and track lists in `~/Plex-Radio`.
3. Offers to remove the program.

Alternatively, remove only the installed package:

```bash
sudo apt remove plex-radio-player
```

This leaves your `~/Plex-Radio` directory intact.

If you install the package again later, the existing configuration is picked up.

---

## Troubleshooting

### Setup command not found

Make sure the package is installed:

```bash
dpkg -l | grep plex-radio-player
```

### Plex authentication

Run the Plex sign-in setup again:

```bash
plex-radio-setup signin
```

Follow the QR code or link to authorize access.

### Restart the radio

```bash
systemctl --user restart plex-radio
```

### Restart the web player

```bash
systemctl --user restart plex-radio-gui
```

### Check service status

```bash
systemctl --user status plex-radio
systemctl --user status plex-radio-gui
```

### View radio logs

```bash
journalctl --user -u plex-radio -n 100 --no-pager
```

### View web player logs

```bash
journalctl --user -u plex-radio-gui -n 100 --no-pager
```

### Rebuild station caches

```bash
plex-radio-recache
```

---

## Disclaimer

Plex is a trademark of Plex, Inc.

Plex Radio Player is an independent project and is not made by, affiliated with, or endorsed by Plex, Inc.
