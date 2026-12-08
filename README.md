# Plex Radio Player

A radio for your Plex music: genre and decade stations built from your own tags,
a web player and a terminal page, Bluetooth/AirPlay speakers, and separate libraries
(audiobooks, DJ sets, radio shows) that play album by album and continue where
you left off.

## Install

On the Plex server (Ubuntu or Debian):

    sudo apt install ./plex-radio-player_1.0.10_all.deb

apt installs everything the radio needs (mpv, PipeWire, BlueZ, ttyd and so on).
Then, as the user who should run the radio (not with sudo):

    plex-radio-setup

Setup asks about:

- **Plex**: the server address, then sign-in. If the token can't be read from
  the Plex server on this machine, a QR code and a link appear: scan it with
  your phone (or open the link), sign in to Plex and approve.
- **Libraries**: which Plex music libraries to use, and how each one plays.
  *Grouped* libraries are mixed into the stations and search, shuffled.
  *Separate* libraries (audiobooks, DJ sets) get their own tab and play one
  album at a time, in order, continuing where you stopped. Separate is
  suggested when Plex's "Store track progress" setting is on.
- **Stations**: built from the genres and styles in those libraries.
- **Bluetooth speakers** (skippable) and the **web page** settings.

Press Enter at any question to keep the answer in brackets. At the end, setup
starts the radio's services and shows the addresses of the player and terminal
pages, built from this machine's own address, and the ports below.

## Ports

Incoming, on the radio server:

| Port | Used for |
|---|---|
| 7682/tcp | player page (change in setup) |
| 7681/tcp | terminal page (change in setup) |
| 5353/udp | finding AirPlay speakers (mDNS) |
| 6001-6002/udp | AirPlay control and timing, sent back by the speaker |

Bluetooth needs no ports. If ufw is on, setup works out your local network from
this machine's address and prints the commands to open these ports to it. They
look like this, with your own network in place of `<local-network>`:

    sudo ufw allow from <local-network> to any port 7682,7681 proto tcp
    sudo ufw allow from <local-network> to any port 5353,6001:6002 proto udp

PipeWire takes 6001 and 6002 first and moves up one port only if one is already
in use. AirPlay speakers on another network (VLAN) need mDNS passed between the
networks on the router, and that network's range allowed here too.

## Update

    sudo apt install ./plex-radio-player_<new version>_all.deb

Your settings are kept, and the web page restarts with the new version.

## Remove

    plex-radio-uninstall

turns the radio off for your user, asks whether to delete your settings and
track lists (`~/Plex-Radio`), and offers to remove the program. Or remove only
the program with `sudo apt remove plex-radio-player`; your `~/Plex-Radio`
folder then stays, and installing again picks it up.

## On the web page

Open **System details** below the speaker buttons:

- **Schedule**: switch stations, or turn the radio off, at set times.
- **Night mode**: times to lower the bass on the speakers (a low shelf), and how much.
- **Plex playlists**: turn on *Station* to play a Plex playlist as a station
  next to All Music; the heart picks the playlist the Favourites station plays.
- **Speakers**: Bluetooth speakers (scan, pair and add; found speakers you don't
  want can be hidden until the next scan) and AirPlay speakers, which show up
  by themselves when they are on the same network. Rename or remove any of them.
  The radio tests an AirPlay speaker when you add or pick it. If the speaker
  refuses, the radio stays on the speaker in use and says why. Apple devices
  (a Mac with AirPlay Receiver on, Apple TV, HomePod) and some AirPlay 2
  speakers need Apple pairing, which PipeWire 1.6 cannot do, so they refuse.
- **Tools**: restart the radio or the web page, update stations, rebuild caches.

Edit a station with the pencil beside it, or add one with **+ New station** or
**+ New decade**. The terminal page has the same tools under **E**.

## Commands

    plex-radio                            the terminal page, in this terminal
    plex-radio-setup                      the setup again; or one part of it:
                                          libraries, stations, speakers, network
    plex-radio-setup signin               sign in to Plex again (shows the QR code)
    plex-radio-recache                    years, stations and every station's tracks
                                          (also runs daily at 05:00)
    plex-radio-stations                   list the stations
    plex-radio-uninstall                  turn it off and remove it
    systemctl --user restart plex-radio      restart the radio (it keeps its place)
    systemctl --user restart plex-radio-gui  restart the web page

Signal strength for a speaker needs a small sudo rule;
`plex-radio-setup speakers` offers to add it (the web page cannot).

## Stations

Stations are built from a built-in map of genres and styles, keeping a station
only when it has at least `min_tracks` tracks (30 by default). Genres and styles
the map doesn't know are matched by keyword; anything still unmatched is listed.
Your own changes are kept: an edited, added or deleted station stays that way
when stations are updated.

Station entries: a genre name, `style:Name`, `-Name` or `-style:Name` to
exclude, `years:1970-1979` (alone, or to limit a genre station to those years),
`playlist:<Plex playlist id>`.

## Files

    /opt/plex-radio-player/          the program
    /usr/lib/systemd/user/plex-radio-*   the services (one set per user who runs setup)
    /etc/pipewire/, /etc/wireplumber/    audio settings for a server, and AirPlay discovery
    ~/Plex-Radio/config.json         all your settings: Plex, libraries, web page,
                                     schedule, night mode, playlists. Safe to edit
                                     by hand.
    ~/Plex-Radio/stations.json       the stations
    ~/Plex-Radio/speakers.json       the Bluetooth speakers
    ~/Plex-Radio/token               the Plex token (keep it private)
    ~/Plex-Radio/README.md           this guide (copied here by setup and updates)
    ~/Plex-Radio/...                 generated: track lists, years, positions,
                                     the web page certificate

Schedule and night mode changes in `config.json` are picked up by themselves;
other hand edits need `systemctl --user restart plex-radio-gui`.

Plex is a trademark of Plex, Inc. This program is not made by or affiliated with Plex, Inc.
