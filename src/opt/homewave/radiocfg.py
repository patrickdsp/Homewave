"""Shared settings for Homewave.

Everything that depends on the server it runs on lives in
~/Homewave/config.json, written by homewave-setup. This module reads it
and fills in safe defaults, so the other scripts never hardcode a setup.
"""
import json, os, re, subprocess, threading, time, urllib.parse

HOME = os.path.expanduser('~')
APP = os.path.dirname(os.path.realpath(__file__))   # the program (/opt/homewave)
CFG = HOME + '/Homewave'                          # this user's settings, stations and track lists
SYSD = HOME + '/.config/systemd/user'               # only the generated schedule timer goes here
PATH = CFG + '/config.json'

DEFAULTS = {
    'plex_url': 'http://localhost:32400',
    # Each source: {"type": "section" or "playlist", "id": "8", "title": "Music",
    #               "role": "grouped" or "separate", "paths": ["/media/Music/"]}
    # grouped: mixed into the stations and search; separate: its own tab, album by album, resuming
    'libraries': [],
    # names: other names the web player is reached by over plain http, e.g. behind a reverse proxy
    'web': {'host': '0.0.0.0', 'port': 7682},
    'iface': '',
    # the networks homewave-setup opened the firewall to; empty: the local network, as found
    'lan_nets': [],
    'schedule': [],
    'pinned': [],
    # names of the station groups, in order (empty: Playlists, Decades, Stations); null: a group taken away, as the
    # setup does with Decades on a new server
    'groups': ['', '', ''],
    # stations pinned to the top before 2.0.1; moved into st_groups (group 0) on load
    'pins': [],
    # the group each station is shown in (its place in groups), set with Group in the station editor; stations not
    # listed go by their kind: decades in group 1, the rest in group 2
    'st_groups': {},
    # the web page's colours: 'default' (colours-default.css) or 'user' (colours-user.css in ~/Homewave)
    'colours': 'default',
    # a salted hash of the password of the web page; empty: it opens without one (see pinlock.py)
    'password': '',
    # a salted hash of the web page's PIN; empty: no PIN (that is also how to get back in when it is forgotten)
    'pin': '',
    # what stays open to everyone with a PIN set (see AREAS in pinlock.py)
    'pin_open': ['volume', 'night', 'radio'],
    'min_tracks': 30,
    # songs overlap by this many seconds, also on one album; with crossfade off they are gapless
    'crossfade': 4,
    'crossfade_on': False,
    # voice control: the answers spoken (when Piper is there), not only shown; on the 'speaker' or the 'device' asked on
    'voice_answers': True,
    'voice_where': 'speaker',
    'voice_button': False,  # the microphone button of a Bluetooth speaker, see handsfree.py
    'voice': 'en_GB-alba-medium',  # which voice (VOICES in voice.py)
    # saved spots in albums (In order stations with Resume on) are forgotten after this many days
    'spot_days': 60,
    # night mode: low shelf on the speakers during these windows [[from, to], ...]
    'night': {'windows': [['22:00', '08:00']], 'gain': -6, 'freq': 150},
}


# older configs used music/listen
ROLES = {'music': 'grouped', 'radio': 'grouped', 'listen': 'separate', 'resumable': 'separate'}


class Config(dict):
    """The settings, with a copy of how they were read: save() writes only what was changed since."""
    base = None


def load():
    try:
        c = json.load(open(PATH))
    except (OSError, ValueError):
        c = {}
    out = json.loads(json.dumps(DEFAULTS))
    for k, v in c.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    for l in out['libraries']:
        l['role'] = ROLES.get(l.get('role'), l.get('role'))
    w = out['web']
    if not isinstance(w.get('host'), str) or not re.fullmatch(r'[A-Za-z0-9.:\-\[\]]*', w['host'].strip()):
        w['host'] = '0.0.0.0'  # something that cannot be an address (e.g. pasted text): listen everywhere
    # All Music and Favourites used to be pinned by Homewave itself; they are now ordinary stations,
    # pinned by the listener
    for k in ('favourites', 'all music'):
        if k in out['pinned']:
            out['pinned'] = [p for p in out['pinned'] if p != k]
            out['pins'] = [k] + [p for p in out.get('pins', []) if p != k]
    # pins (2.0.0) are the first group now
    if out.get('pins'):
        g = dict(out.get('st_groups') or {})
        for k in out['pins']:
            g.setdefault(k, 0)
        out['st_groups'], out['pins'] = g, []
    n = out['night']
    if 'start' in n or 'end' in n:  # older configs: one window in whole hours
        if 'windows' not in c.get('night', {}):
            n['windows'] = [[f"{int(n.get('start', 22)):02d}:00", f"{int(n.get('end', 8)):02d}:00"]]
        n.pop('start', None)
        n.pop('end', None)
    out = Config(out)
    out.base = json.loads(json.dumps(out))
    return out


def _merge(now, base, new):
    """Put what changed from base to new into now; groups of settings ({...}) are compared one by one."""
    for k in [k for k in base if k not in new]:
        now.pop(k, None)
    for k, v in new.items():
        if k in base and base[k] == v:
            continue
        if isinstance(v, dict) and isinstance(base.get(k), dict) and isinstance(now.get(k), dict):
            _merge(now[k], base[k], v)
        else:
            now[k] = v


def save(c):
    """Save the settings that were changed since load(). The web page, setup and background jobs all save
    them, each from its own copy: what another one saved in the meantime is kept."""
    import fcntl
    os.makedirs(CFG, exist_ok=True)
    new = json.loads(json.dumps(c))
    with open(CFG + '/.config-lock', 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)  # one at a time, between programs and between threads
        out = new
        if getattr(c, 'base', None) is not None:
            out = load()
            _merge(out, c.base, new)
        with open(PATH + '.tmp', 'w') as f:
            os.fchmod(f.fileno(), 0o600)  # it can hold the hashes of the password and the PIN
            json.dump(out, f, indent=2)
        os.replace(PATH + '.tmp', PATH)
    if isinstance(c, Config):
        c.base = new


C = load()


def token():
    try:
        return open(CFG + '/token').read().strip()
    except OSError:
        return ''


def plex():
    return C['plex_url'].rstrip('/')


def music():
    """Music sections: they feed the stations, search and tag lists."""
    return [l for l in C['libraries'] if l.get('role') == 'grouped' and l.get('type', 'section') == 'section']


def listen():
    """Separate sources: their own tab, played album by album, resuming where you left off."""
    return [l for l in C['libraries'] if l.get('role') == 'separate']


# ---- station options: which libraries a station plays from, whether it resumes, and its order
OPTS = CFG + '/station-opts.json'
OPT_DEFAULT = {'libs': 'all', 'resume': False, 'order': 'shuffle'}
EVERY = 10  # songs between two episodes, in a station with podcasts ('every' in its options)


def st_opts_all():
    try:
        d = json.load(open(OPTS))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def st_opts(name):
    """A station's options: libs ("all" or a list of library ids), resume (True/False), order ("shuffle"
    or "album": album by album, track by track)."""
    o = dict(OPT_DEFAULT, every=EVERY)
    o.update(st_opts_all().get(name) or {})
    if o['libs'] != 'all':
        ids = {str(l['id']) for l in music()}
        o['libs'] = [str(x) for x in (o['libs'] or []) if str(x) in ids] or 'all'
    return o


def st_opts_write(d):
    os.makedirs(CFG, exist_ok=True)
    json.dump(d, open(OPTS + '.tmp', 'w'), indent=1, ensure_ascii=False)
    os.replace(OPTS + '.tmp', OPTS)


GROUPS = ('Playlists', 'Decades', 'Stations')  # the standard station groups; the last one cannot go
GROUPS_MAX = 20


def st_groups(c=None):
    """The station groups there are, as [(id, name)]. An id is a place in the settings' list and never moves."""
    g = list((c if c is not None else fresh()).get('groups') or [])
    g += [''] * (len(GROUPS) - len(g))
    g[2] = g[2] or ''
    return [(i, str(n or (GROUPS[i] if i < 3 else 'Group'))) for i, n in enumerate(g[:GROUPS_MAX]) if n is not None]


def st_group(k, c=None):
    """The group a station is shown in: the one picked in the station editor, else decades in the second and
    the rest in the third. Stations Homewave always keeps first stay in the first. The third takes over
    from groups that were taken away."""
    c = c if c is not None else fresh()
    have = {i for i, _ in st_groups(c)}
    g = (c.get('st_groups') or {}).get(k)
    want = 0 if k in c.get('pinned', []) else g if g in have else 1 if re.fullmatch(r'\d{4}s|\d{4}(-\d{4})?', st_name(k)) else 2
    return want if want in have else 2


SPOTS = CFG + '/spots.json'


def spots_load():
    try:
        d = json.load(open(SPOTS))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def spots_write(d):
    """Save the spots in albums; those older than the set days are forgotten, unless forgetting is off."""
    c = fresh()
    try:
        cut = time.time() - float(c.get('spot_days', 60)) * 86400 if c.get('spot_forget', True) is not False else 0
    except (TypeError, ValueError):
        cut = 0
    d = {k: v for k, v in d.items() if k == '_last' or (isinstance(v, dict) and v.get('ts', 0) >= cut)}
    if d.get('_last', {}).get('key') not in d:
        d.pop('_last', None)
    json.dump(d, open(SPOTS + '.tmp', 'w'), ensure_ascii=False)
    os.replace(SPOTS + '.tmp', SPOTS)
    return d


def spot_wanted(station):
    """Stations that keep a spot in every album: In order with Resume on."""
    o = st_opts(station)
    return bool(o['resume']) and o['order'] == 'album'


WEB = ('radio_web', 'radio_web_b')  # the outputs for listening in a browser: one for each deck, at the rate of its own song
SAME = '@@same'  # in a station's key: funk@@same2 is another station called Funk, shown in another group


def st_name(k):
    """The name of a station, from its key."""
    return str(k).split(SAME, 1)[0]


def st_names_in(g, stations, but=()):
    """The names taken in a station group."""
    c = fresh()
    return {st_name(k) for k in stations if not k.startswith('_') and k not in but and st_group(k, c) == g}


def st_key(name, stations):
    """The key for a new station of this name: the name itself, marked when another group has one too."""
    n, k = 2, name
    while k in stations:
        k, n = f'{name}{SAME}{n}', n + 1
    return k


def title(s):
    """Every word with a capital, as on a record: ann's 80s mix is Ann's 80s Mix."""
    s = re.sub(r"(?<=\w)(['\u2019](?:S|T|D|M|Ll|Re|Ve))\b", lambda m: m.group(1).lower(), s.title())
    s = re.sub(r'\b(?:Mpb|Idm|Otr|Fm|Dj)\b', lambda m: m.group().upper(), s)
    return s.replace('0S', '0s')


def st_label(k, stations, show=str):
    """A station's name for lists without groups: with its group, when another has the same name. The group
    is written as it was typed, whatever show makes of the name."""
    name = st_name(k)
    if name == k and not any(x.startswith(name + SAME) for x in stations) or sum(st_name(x) == name for x in stations) < 2:
        return show(name)
    return f'{show(name)} ({dict(st_groups())[st_group(k)]})'


def st_slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def migrate_separate():
    """Homewave 1.3: libraries are no longer Grouped or Separate; each station picks its libraries. A
    Separate library becomes a station of its own (that library, in order, resuming), and the stations
    there were keep playing only from the libraries they used before."""
    global C
    if not any(l.get('role') == 'separate' for l in C['libraries']):
        return
    import fcntl, glob, shutil
    os.makedirs(CFG, exist_ok=True)
    with open(CFG + '/.migrate-lock', 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        c = load()
        seps = [l for l in c['libraries'] if l.get('role') == 'separate']
        if not seps:
            C = c
            return
        for f in (PATH, CFG + '/stations.json', OPTS):
            if os.path.exists(f) and not os.path.exists(f + '.pre-1.3'):
                shutil.copyfile(f, f + '.pre-1.3')
        try:
            st = json.load(open(CFG + '/stations.json'))
        except (OSError, ValueError):
            st = {}
        opts = st_opts_all()
        grouped = [str(l['id']) for l in c['libraries'] if l.get('role') == 'grouped' and l.get('type', 'section') == 'section']
        if grouped and any(l.get('type', 'section') == 'section' for l in seps):
            # the stations there were: only the libraries they played from before
            for name, spec in st.items():
                if name.startswith('_') or name in opts or any(x.startswith(('playlist:', 'ordered:')) for x in spec):
                    continue
                opts[name] = {'libs': grouped}
        try:
            cur = open(CFG + '/station').read().strip()
        except OSError:
            cur = ''
        sched = c.get('schedule', [])
        keep = []
        for l in c['libraries']:
            if l.get('role') != 'separate':
                keep.append(l)
                continue
            base = ' '.join(l['title'].lower().split())[:40] or 'library'
            sec = l.get('type', 'section') == 'section'
            spec = ['*'] if sec else ['playlist:' + str(l['id'])]
            name, i = base, 2
            while name in st and (st[name] != spec or (opts.get(name) or {}).get('libs') not in (None, 'all', [str(l['id'])])):
                name, i = f"{base} {i}", i + 1
            st[name] = spec
            opts[name] = {'libs': [str(l['id'])] if sec else 'all', 'resume': True, 'order': 'album'}
            # carry on where the library last was
            paths = tuple(l.get('paths', []))
            best = None
            for f in glob.glob(CFG + '/resume-book-*.json'):
                try:
                    r = json.load(open(f))
                except (OSError, ValueError):
                    continue
                if r.get('path') and (not sec or r['path'].startswith(paths)) and (best is None or r.get('ts', 0) > best.get('ts', 0)):
                    best = r
            if best and sec:
                best['station'] = name
                json.dump(best, open(CFG + '/resume-' + st_slug(name) + '.json', 'w'))
            old = '_' + l['title'].lower()
            st.pop(old, None)
            if cur == old:
                open(CFG + '/station', 'w').write(name)
            sched = [[t, name if s == old else s] for t, s in sched]
            if sec:
                l = dict(l, role='grouped')
                l.pop('shuffle', None)
                keep.append(l)
        c['libraries'] = keep
        c['schedule'] = sched
        json.dump(st, open(CFG + '/stations.json.tmp', 'w'), indent=1, ensure_ascii=False)
        os.replace(CFG + '/stations.json.tmp', CFG + '/stations.json')
        st_opts_write(opts)
        save(c)
        C = c
        try:
            write_schedule_timer(c['schedule'])
        except Exception:
            pass


def hm(t):
    """Schedule time to minutes after midnight: 6, "6", "06:30", "630" all work."""
    t = str(t).strip()
    m = re.fullmatch(r'(\d{1,2})(?::?(\d{2}))?', t)
    if not m:
        raise ValueError(t)
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        raise ValueError(t)
    return h * 60 + mi


def hhmm(mins):
    return f"{mins // 60:02d}:{mins % 60:02d}"


def schedule():
    """Sorted [(minutes after midnight, station)], one per time."""
    d = {}
    for t, st in C.get('schedule', []):
        try:
            d[hm(t)] = st
        except ValueError:
            pass
    return sorted(d.items())


_mt, _reading = [None], threading.Lock()


def crossfade():
    """Seconds of crossfade between songs now, 0 when off (read again when config.json changes)."""
    c = fresh()
    if c.get('crossfade_on') is not True:
        return 0
    try:
        return min(max(float(c.get('crossfade') or 0), 0), 12)
    except (TypeError, ValueError):
        return 0


def fresh():
    """C, re-read when config.json has changed (the web page and setup both edit it)."""
    with _reading:  # the page asks for several things at once: all wait for the new settings, none gets the old ones
        try:
            m = os.path.getmtime(PATH)
        except OSError:
            m = None
        if m != _mt[0]:
            new = load()
            C.update(new)  # in place, without a moment where keys are missing (other threads read C)
            for k in [k for k in C if k not in new]:
                del C[k]
            _mt[0] = m
    return C


def live_schedule():
    fresh()
    return schedule()


def night_windows():
    """Sorted [(from, to)] in minutes after midnight; a window may run past midnight."""
    out = []
    for w in fresh()['night'].get('windows', []):
        try:
            out.append((hm(w[0]), hm(w[1])))
        except (ValueError, IndexError, TypeError):
            pass
    return sorted(set(out))


def in_night(mins=None):
    if mins is None:
        t = time.localtime()
        mins = t.tm_hour * 60 + t.tm_min
    for a, b in night_windows():
        if (a <= mins < b) if a < b else (mins >= a or mins < b):
            return True
    return False


def write_schedule_timer(sched):
    """Write this user's homewave-schedule.timer for these [[time, station]] entries and (re)enable it."""
    times = sorted({hm(t) for t, _ in sched})
    cal = '\n'.join(f"OnCalendar=*-*-* {hhmm(t)}:00" for t in times)
    os.makedirs(SYSD, exist_ok=True)
    open(SYSD + '/homewave-schedule.timer', 'w').write(f"""[Unit]
Description=Homewave: schedule

[Timer]
Unit=homewave-schedule.service
{cal}
OnBootSec=1min

[Install]
WantedBy=timers.target
""")
    run = lambda *a: subprocess.run(['systemctl', '--user', *a], capture_output=True)
    try:
        run('daemon-reload')
        if times:
            run('enable', '--now', 'homewave-schedule.timer')
            run('restart', 'homewave-schedule.timer')
        else:
            run('disable', '--now', 'homewave-schedule.timer')
    except OSError:
        pass


# ---------------------------------------------------------------- speakers
# A speaker in speakers.json is a Bluetooth address, or "airplay:<key>" for an AirPlay speaker
# that PipeWire found on the network (its raop sink). In the Homewave packages built for a system,
# AirPlay 2 support (pw-airplay, which runs OwnTone) gives AirPlay 2 speakers their own outputs; their
# key is "2:<output>", so such a speaker is "airplay:2:<output>".

def raop_addr(sink_name, props):
    """(ip, port) of an AirPlay sink: from its properties, or from its name
    (PipeWire names them raop_sink.<host>.<ip>.<port>)."""
    ip, port = props.get('raop.ip'), props.get('raop.port')
    m = re.search(r'\.(\d{1,3}(?:\.\d{1,3}){3})\.(\d+)$', sink_name or '')
    if m:
        ip, port = ip or m.group(1), port or m.group(2)
    try:
        return ip or '', int(port or 7000)
    except ValueError:
        return ip or '', 7000


def airplay_sinks(ips=False):
    """AirPlay speakers PipeWire has found: [{'sink', 'name', 'key'}]."""
    try:
        out = subprocess.run(['pactl', '-f', 'json', 'list', 'sinks'], capture_output=True, text=True, timeout=5).stdout
        sinks = json.loads(out or '[]')
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    res = []
    found = None
    for s in sinks:
        n = s.get('name') or ''
        if n.startswith(A2_SINK):
            name = s.get('description') or n[len(A2_SINK):]
            if ips and found is None:  # asks the network (avahi): only for the web page, not for playback
                found = airplay2_found()
            res.append({'sink': n, 'name': name, 'key': '2:' + n[len(A2_SINK):],
                        'ip': (found or {}).get(name, {}).get('ip', ''), 'v2': True})
            continue
        if not n.startswith('raop_sink'):
            continue
        p = s.get('properties') or {}
        name = s.get('description') or p.get('raop.name') or n
        res.append({'sink': n, 'name': name, 'key': p.get('raop.hostname') or name, 'ip': raop_addr(n, p)[0]})
    return res


def airplay_sink(key):
    return next((s['sink'] for s in airplay_sinks() if s['key'] == key), None)


def airplay_addr(key):
    """(ip, port) of an AirPlay speaker as PipeWire found it, or None."""
    if is_a2(key):
        return None
    try:
        sinks = json.loads(subprocess.run(['pactl', '-f', 'json', 'list', 'sinks'], capture_output=True,
                                          text=True, timeout=5).stdout or '[]')
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    for x in sinks:
        p = x.get('properties') or {}
        if str(x.get('name', '')).startswith('raop_sink') and key in (p.get('raop.hostname'), x.get('description')):
            return raop_addr(x.get('name'), p)
    return None


REFUSED = CFG + '/airplay-check.json'


def airplay_probe(key, timeout=5):
    """Ask an AirPlay speaker whether it will take audio from this server, the way PipeWire starts:
    OPTIONS, then ANNOUNCE. Returns the speaker's answer to ANNOUNCE (200 accepted, 401 wants a
    password, 403 refused), or None when it could not be asked. The result is saved for the web page.
    AirPlay 2 speakers are asked through AirPlay 2 support instead (airplay2_check)."""
    import socket, random
    if is_a2(key):
        return airplay2_check(key)
    addr = airplay_addr(key)
    if not addr or not addr[0]:
        return None
    ip, port = addr

    def req(so, cseq, method, url, extra='', body=''):
        so.sendall((f"{method} {url} RTSP/1.0\r\nCSeq: {cseq}\r\nUser-Agent: PipeWire\r\n"
                    f"Client-Instance: {cid}\r\nDACP-ID: {cid}\r\n{extra}"
                    f"Content-Length: {len(body)}\r\n\r\n{body}").encode())
        data = b''
        while b'\r\n\r\n' not in data:
            chunk = so.recv(4096)
            if not chunk:
                break
            data += chunk
        m = re.match(rb'RTSP/1\.0 (\d+)', data)
        return int(m.group(1)) if m else None

    cid = '%016X' % random.getrandbits(64)
    sid = str(random.getrandbits(31))
    status = None
    try:
        with socket.create_connection((ip, port), timeout=timeout) as so:
            local = so.getsockname()[0]
            v = 6 if ':' in local else 4
            status = req(so, 1, 'OPTIONS', '*')
            if status == 200:
                url = f"rtsp://{local}/{sid}"
                sdp = (f"v=0\r\no=iTunes {sid} 0 IN IP{v} {local}\r\ns=iTunes\r\nc=IN IP{v} {ip}\r\nt=0 0\r\n"
                       "m=audio 0 RTP/AVP 96\r\na=rtpmap:96 AppleLossless\r\n"
                       "a=fmtp:96 352 0 16 40 10 14 2 255 0 0 44100\r\n")
                status = req(so, 2, 'ANNOUNCE', url, 'Content-Type: application/sdp\r\n', sdp)
                if status == 200:  # accepted: end the test session so PipeWire's own one is not disturbed
                    try:
                        req(so, 3, 'TEARDOWN', url)
                    except OSError:
                        pass
    except (OSError, ValueError):
        return None
    return _save_check(key, status)


def _save_check(key, status):
    try:
        d = json.load(open(REFUSED))
    except (OSError, ValueError):
        d = {}
    d[key] = {'status': status, 'time': int(time.time())}
    try:
        json.dump(d, open(REFUSED, 'w'))
    except OSError:
        pass
    return status


def airplay_checked(key):
    """Last saved answer of an AirPlay speaker: {'status', 'time'} or None."""
    try:
        return json.load(open(REFUSED)).get(key)
    except (OSError, ValueError, AttributeError):
        return None


def airplay_refusal(status, short=False):
    """Plain words for a refused AirPlay speaker, or '' when it accepted or was not asked."""
    if short and status and status != 200:
        return {403: 'refused: needs Apple pairing', 401: 'refused: wants a password', A2_PAIR: 'needs pairing',
                A2_SILENT: 'did not start playing', A2_BADPW: 'wrong password'}.get(status, f'refused ({status})')
    if status == A2_PAIR:
        return 'needs pairing: enter its AirPlay password or PIN in the speaker list'
    if status == A2_BADPW:
        return 'did not accept the password: check it with the Password button'
    if status == A2_SILENT:
        return 'did not start playing (details: journalctl --user -u homewave-airplay2-engine)'
    if status == 403 and airplay2_installed():
        return 'refused the radio over AirPlay 1: use its AirPlay 2 entry in the speaker list'
    if status == 403:
        return 'refused the radio: it needs Apple pairing, which PipeWire on this server cannot do yet'
    if status == 401:
        return 'refused the radio: it asks for a password'
    if status and status != 200:
        return f'refused the radio (answer {status})'
    return ''


# ---- station entries, shared by the station builder (radio.py) and the web page ----
# 'Genre', 'style:X', 'mood:X', exclusions '-Genre', '-style:X', '-mood:X', and rules like Plex's smart
# playlists: 'years:1970-1979' (between), 'year:=1975', 'year:!=1975', 'year:>1975', 'year:<1975', and
# 'rating:=4', 'rating:!=4', 'rating:>2', 'rating:<5' (stars, half stars allowed). A station matches all its
# rules; unrated tracks match no rating rule.
LIMITS = ('years:', 'year:', 'rating:')
# a mood counts through the track, its album or its artist (libraries mostly tag artists and albums)
MOOD_FIELDS = ('track.mood', 'album.mood', 'artist.mood')
RULE_OPS = {'=': lambda v, a: v == a, '!=': lambda v, a: v != a, '>': lambda v, a: v > a, '<': lambda v, a: v < a}


# 'artist:Name' and 'album:Title~Artist' (and '-artist:', '-album:'): by name, so a station outlives a new Plex server
NAMED = ('artist:', 'album:')


def named(entry):
    """(kind, name, by) of an artist or album entry, without its minus sign; by: the artist of an album."""
    kind, _, v = entry.lstrip('-').partition(':')
    if kind == 'album' and '~' in v:
        return (kind, *v.rsplit('~', 1))
    return kind, v, ''


def _part(name):
    """What to ask Plex for: a comma would separate two names, so the longest part between commas; the longest whole
    word when one is inside a word, as in 10,000."""
    parts = [w for w in name.split() if ',' not in w.rstrip(',')] if re.search(r',\S', name) else name.split(',')
    return urllib.parse.quote(max(parts or name.split(','), key=len).strip(' ,'), safe='')


def named_filter(entry, ask):
    """'artist.id=1,2' for an artist or album of one library section, or '' when it has none.
    ask(path): Plex's answer for a path below the section."""
    kind, name, by = named(entry)
    same = lambda a, b: (a or '').strip().lower() == b.strip().lower()
    ids = [d.get('ratingKey') for d in ask(f"/all?type={8 if kind == 'artist' else 9}&title={_part(name)}").iter('Directory')
           if d.get('ratingKey') and same(d.get('title'), name) and (not by or same(d.get('parentTitle'), by))]
    return f"{kind}.id={','.join(ids)}" if ids else ''


def named_guest(entry):
    """The question for songs of an artist on albums of others, such as compilations, and the test for each answer."""
    _, name, _ = named(entry)
    n = name.strip().lower()
    ends = tuple(n + x for x in (' feat', ' ft', ' &', ' and ', ', ', ' x ', ' vs', ' with '))
    return f'/all?type=10&track.originalTitle={_part(name)}', lambda t: (t.get('originalTitle') or '').strip().lower() == n or (t.get('originalTitle') or '').lower().startswith(ends)


def spec_rule(entry):
    """A station's year or rating rule as (kind, op, a, b): ('year', '..', 1970, 1979) for 'years:1970-1979'
    (the oldest decade is 'years:0-1949'), ('year', '>', 1975, None), ('rating', '>', 3.5, None).
    None for any other entry, or a malformed rule."""
    e = str(entry)
    m = re.fullmatch(r'years:(\d{1,4})-(\d{4})', e)
    if m:
        return ('year', '..', int(m.group(1)), int(m.group(2)))
    m = re.fullmatch(r'year:(=|!=|>|<)(\d{4})', e)
    if m:
        return ('year', m.group(1), int(m.group(2)), None)
    m = re.fullmatch(r'rating:(=|!=|>|<)(\d(?:\.5)?)', e)
    if m:
        return ('rating', m.group(1), float(m.group(2)), None)
    return None


def rule_ok(rule, v):
    """Does a value (a year, or a rating in stars) match this rule?"""
    _, op, a, b = rule
    return a <= v <= b if op == '..' else RULE_OPS[op](v, a)


HOLD = 'homewave_hold'


def hold_sink():
    """A silent output that is preferred over every speaker: when the speaker in use goes away, PipeWire
    moves the music here, never onto another speaker (an AirPlay speaker would be asked to play)."""
    out = subprocess.run(['pactl', 'list', 'short', 'sinks'], capture_output=True, text=True, timeout=5).stdout
    if '\t' + HOLD + '\t' not in out:
        subprocess.run(['pactl', 'load-module', 'module-null-sink', 'sink_name=' + HOLD, 'channels=2',
                        'sink_properties="device.description=Homewave-no-speaker priority.session=5000"'],
                       capture_output=True, timeout=5)
        subprocess.run(['pactl', 'set-default-sink', HOLD], capture_output=True, timeout=5)


def is_airplay(dev):
    return str(dev).startswith('airplay:')


# ---- AirPlay 2 (pw-airplay + OwnTone, in /opt/homewave/airplay2 of the packages built for a system) ----

A2_SINK = 'airplay2_sink.'
A2_API = 'http://127.0.0.1:3689/api'
A2_CONF = CFG + '/airplay2.conf'
A2_BIN = APP + '/airplay2/bin/pw-airplayd'
A2_UNITS = ('homewave-airplay2-engine', 'homewave-airplay2')
A2_DB = HOME + '/.local/share/pw-airplay/cache/songs3.db'  # the engine's database (pairing keys)
A2_PAIR = 470    # status saved when an AirPlay 2 speaker asks to be paired
A2_SILENT = 471  # status saved when it was asked to play and did not
A2_BADPW = 472   # status saved when it did not accept the saved password


def is_a2(key):
    return str(key).startswith('2:')


def airplay2_installed():
    return os.path.exists(A2_BIN)


def _a2_api(path, method='GET', body=None, timeout=5):
    import urllib.request
    req = urllib.request.Request(A2_API + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw.strip() else {}


def airplay2_output(key):
    """AirPlay 2's record of an AirPlay 2 speaker: {'id', 'name', 'selected', 'requires_auth', ...} or None."""
    oid = str(key)[2:] if is_a2(key) else str(key)
    try:
        return next((o for o in _a2_api('/outputs').get('outputs', []) if o.get('id') == oid), None)
    except Exception:
        return None


_FOUND = [0, {}]


def airplay2_found(max_age=60):
    """AirPlay 2 speakers announced on the network: {name: {'ip', 'model', 'computer'}}, from avahi."""
    if time.time() - _FOUND[0] < max_age:
        return _FOUND[1]
    found = {}
    try:
        out = subprocess.run(['avahi-browse', '-rpt', '_airplay._tcp'], capture_output=True, text=True, timeout=8).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ''
    for line in out.splitlines():
        f = line.split(';')
        if len(f) < 10 or f[0] != '=':
            continue
        name = re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), f[3])
        model = (re.search(r'"model=([^"]*)"', f[9]) or re.search(r'"am=([^"]*)"', f[9]) or [None, ''])[1]
        d = found.setdefault(name, {'ip': '', 'model': model, 'computer': model.startswith(('Mac', 'iMac'))})
        if f[2] == 'IPv4' and not d['ip']:
            d['ip'] = f[7]
    _FOUND[0], _FOUND[1] = time.time(), found
    return found


def _play_silence(sink, seconds=4):
    """A few seconds of near silence to an AirPlay 2 output, so it connects to the speaker. Pure silence
    would not do: pw-airplay only connects for sound above -72 dB. This is a 20 Hz tone at -60 dB."""
    try:
        return subprocess.Popen(['mpv', '--no-config', '--no-video', '--really-quiet', '--audio-device=pulse/' + sink,
                                 f'av://lavfi:sine=frequency=20:sample_rate=44100:duration={seconds},volume=0.01'],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


A2_LOG = HOME + '/.local/share/pw-airplay/log/owntone.log'


def _a2_wants_password(name, since):
    """What the AirPlay 2 engine logged after `since` about this speaker's password: A2_BADPW when it
    refused the saved one, A2_PAIR when it wants one or a PIN, else None."""
    try:
        with open(A2_LOG, 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 16384))
            lines = f.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return None
    stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(since - 1))
    found = None
    for l in lines:
        if l[1:20] < stamp or f"'{name}'" not in l:
            continue
        if 'Bad or missing password' in l:
            return A2_BADPW
        if 'requires password' in l or 'requires a valid PIN' in l or 'enter PIN' in l:
            found = A2_PAIR
    return found


def airplay2_check(key, test=False):
    """Can the radio play on this AirPlay 2 speaker? From what AirPlay 2 knows, or, with test=True,
    by sending it a few seconds of near silence. Returns 200, A2_PAIR, A2_SILENT, or None (AirPlay 2 not running)."""
    if is_group(key):
        # a group: each of its speakers is checked (and paired again with its saved password if the engine
        # lost the pairing); the first that can't play decides
        members = group_of(key)[1]
        for m in members:
            st = airplay2_check(m[8:] if is_airplay(m) else m, test)
            if st not in (200, None):
                return st
        return 200 if members else None
    sink = airplay_sink(key)
    if not sink:
        return None
    o = airplay2_output(key)
    if o is None:
        return None
    if o.get('needs_auth_key'):
        o = _a2_repair(key, o)
    if test and not o.get('needs_auth_key'):
        name, start = o.get('name', ''), time.time()
        p = _play_silence(sink)
        status = A2_SILENT
        for _ in range(12):
            time.sleep(1)
            o = airplay2_output(key) or {}
            if o.get('needs_auth_key'):
                status = A2_PAIR
                break
            if o.get('selected'):
                status = 200
                break
        if p:
            p.wait(timeout=15)
        if status == A2_SILENT:
            # e.g. a Mac with "Require password" on: the engine stops before asking
            status = _a2_wants_password(name, start) or A2_SILENT
        return _save_check(key, status)
    # requires_auth stays true for a speaker that asks for pairing even once it is paired;
    # needs_auth_key is what says the pairing is missing
    return _save_check(key, A2_PAIR if o.get('needs_auth_key') else 200)


def _a2_repair(key, o):
    """The engine dropped a speaker's pairing (it does after a refused connection): pair again with the
    saved password, so the speaker is not left asking to be paired. Returns the speaker's new record."""
    pw = airplay2_password(key)
    if not pw:
        return o
    try:
        _a2_api('/outputs/' + o['id'], 'PUT', {'pin': pw})
    except Exception:
        return o
    for _ in range(10):
        time.sleep(1)
        n = airplay2_output(key) or {}
        if not n.get('needs_auth_key'):
            return n
    return airplay2_output(key) or o


def airplay_forget(dev):
    """A removed AirPlay speaker: drop its last test result and, for AirPlay 2, its saved password."""
    if not is_airplay(dev):
        return
    key = dev[8:]
    try:
        d = json.load(open(REFUSED))
        if d.pop(key, None) is not None:
            json.dump(d, open(REFUSED, 'w'))
    except (OSError, ValueError):
        pass
    if is_a2(key):
        # the engine keeps running, so other AirPlay speakers keep playing
        name = _a2_name(key)
        try:
            _a2_api('/outputs/' + key[2:], 'PUT', {'forget': True})  # the engine's running copy of the key
        except Exception:
            pass
        try:
            # its stored copy, also for a speaker the engine does not list right now (switched off)
            import sqlite3
            c = sqlite3.connect(A2_DB, timeout=5)
            try:
                c.execute('UPDATE speakers SET auth_key = NULL WHERE id = ?', (_a2_id(key),))
                c.commit()
            finally:
                c.close()
        except Exception:
            pass
        if name:
            _a2_conf_speaker(name, '', False)  # the saved password


A2_ONLY = CFG + '/airplay2-speakers'  # the only AirPlay 2 speakers that get an output (see airplay2.conf)


def a2_conf_upgrade():
    """Settings from before 1.2.18 gave every AirPlay 2 speaker on the network an output, removed ones
    too. Add only_file (and turn the all-speakers output off). Returns True when the file changed."""
    try:
        txt = open(A2_CONF).read()
    except OSError:
        return False
    if re.search(r'(?m)^\s*only_file\s*=', txt):
        return False
    txt = re.sub(r'(?m)^\s*all_speakers_sink\s*=.*$', 'all_speakers_sink = false', txt)
    if not re.search(r'(?m)^\s*all_speakers_sink\s*=', txt):
        txt = 'all_speakers_sink = false\n' + txt
    txt = ('# Only the AirPlay 2 speakers added in Homewave get an output (Homewave keeps this file up to date)\n'
           'only_file = airplay2-speakers\n\n' + txt)
    with open(A2_CONF + '.tmp', 'w') as f:
        f.write(txt)
    os.chmod(A2_CONF + '.tmp', 0o600)
    os.replace(A2_CONF + '.tmp', A2_CONF)
    return True


A2_GROUP = '2:group-'


def is_group(dev):
    """An AirPlay 2 group: several speakers played in sync, as one speaker."""
    return str(dev).replace('airplay:', '', 1).startswith(A2_GROUP)


def group_key(name):
    """The key of a group's output (the engine names it airplay2_sink.group-<name>, other characters as _)."""
    return A2_GROUP + re.sub(r'[^A-Za-z0-9-]', '_', name)


def groups():
    """The AirPlay 2 groups: {name: [speaker keys]}."""
    try:
        return dict(fresh().get('airplay_groups') or {})
    except Exception:
        return {}


def group_of(dev):
    """A group's name and speakers, from its key ('airplay:2:group-...' or '2:group-...'): (name, [keys]),
    or ('', []) when there is no such group."""
    k = 'airplay:' + str(dev).replace('airplay:', '', 1)
    return next(((n, ks) for n, ks in groups().items() if 'airplay:' + group_key(n) == k), ('', []))


def group_members():
    """Speakers that are in a group: they play through the group, so they get no button of their own."""
    return {k for ks in groups().values() for k in ks}


def empty_groups():
    """Groups with no speakers: kept in the speaker list, but without a button until they have one."""
    return {'airplay:' + group_key(n) for n, ks in groups().items() if not ks}


def a2_groups_write(groups):
    """Write the groups ({name: [the engine's speaker names]}) to the AirPlay 2 settings, replacing the ones
    there, and restart the AirPlay 2 outputs so they read them (playback on AirPlay pauses a moment)."""
    try:
        txt = open(A2_CONF).read()
    except OSError:
        return False
    txt = re.sub(r'(?m)^\[group "[^"]*"\]\n(?:[^\[\n].*\n|\n)*', '', txt).rstrip('\n') + '\n'
    for n, members in groups.items():
        if members:  # an empty group has no output
            txt += f'\n[group "{n}"]\nmembers = {", ".join(members)}\n'
    with open(A2_CONF + '.tmp', 'w') as f:
        f.write(txt)
    os.chmod(A2_CONF + '.tmp', 0o600)
    os.replace(A2_CONF + '.tmp', A2_CONF)
    subprocess.run(['systemctl', '--user', 'try-restart', 'homewave-airplay2'], capture_output=True, timeout=30)
    return True


def a2_sync_offered():
    """Write the names of the AirPlay 2 speakers added in Homewave to the file the AirPlay outputs read:
    only those get an output, so nothing can play to a speaker that is not added (or was removed).
    The outputs follow the file within a few seconds, without a restart."""
    try:
        sp = json.load(open(CFG + '/speakers.json'))
    except (OSError, ValueError):
        sp = {}
    try:
        known = json.load(open(A2_ONLY + '.json'))  # names seen before, for when the engine is not up yet
    except (OSError, ValueError):
        known = {}
    names, keep = set(), {}
    for v in sp.values():
        if is_airplay(v) and is_a2(v[8:]) and not is_group(v):
            n = _a2_name(v[8:]) or known.get(v[8:], '')
            if n:
                names.add(n)
                keep[v[8:]] = n
    if keep != known:
        json.dump(keep, open(A2_ONLY + '.json', 'w'))
    new = ''.join(n + '\n' for n in sorted(names))
    try:
        if open(A2_ONLY).read() == new:
            return False
    except OSError:
        pass
    with open(A2_ONLY + '.tmp', 'w') as f:
        f.write(new)
    os.replace(A2_ONLY + '.tmp', A2_ONLY)
    return True


def airplay2_available():
    """AirPlay 2 speakers the engine has found on the network, added or not:
    [{'key', 'name', 'ip', 'v2'}]. Speakers that are not added have no output, so they are listed from
    the engine."""
    try:
        outs = _a2_api('/outputs', timeout=3).get('outputs', [])
    except Exception:
        return []
    found = airplay2_found()
    return [{'key': '2:' + str(o['id']), 'name': o.get('name', ''), 'ip': found.get(o.get('name', ''), {}).get('ip', ''),
             'v2': True} for o in outs if str(o.get('type', '')).startswith('AirPlay')]


def _a2_id(key):
    """The engine's id for an AirPlay 2 speaker key, as its database stores it (a signed 64-bit number)."""
    v = int(str(key)[2:]) if str(key)[2:].isdigit() else 0
    return v - (1 << 64) if v >= 1 << 63 else v


def _a2_name(key):
    """The engine's name for an AirPlay 2 speaker: from the engine, or, while the speaker is off the
    network, from the engine's database. '' when unknown."""
    o = airplay2_output(key)
    if o:
        return o.get('name', '')
    try:
        import sqlite3
        c = sqlite3.connect(f'file:{A2_DB}?mode=ro', uri=True, timeout=5)
        try:
            r = c.execute('SELECT name FROM speakers WHERE id = ?', (_a2_id(key),)).fetchone()
        finally:
            c.close()
        return (r and r[0]) or ''
    except Exception:
        return ''


def airplay2_password(key):
    """The password saved for an AirPlay 2 speaker, or ''."""
    name = _a2_name(key)
    if not name:
        return ''
    try:
        lines = open(A2_CONF).read().splitlines()
    except OSError:
        return ''
    inside = False
    for l in lines:
        t = l.strip()
        if t.startswith('['):
            inside = t == f'[speaker "{name}"]'
        elif inside and t.startswith('password') and '=' in t:
            return t.split('=', 1)[1].strip()
    return ''


def _a2_conf_speaker(name, password, ntp):
    """Write the AirPlay 2 [speaker "name"] section. Returns True when the file changed."""
    try:
        lines = open(A2_CONF).read().split('\n')
    except OSError:
        return False
    head = f'[speaker "{name}"]'
    out, skip = [], False
    for l in lines:
        t = l.strip()
        if t.startswith('['):
            skip = t == head
        if not skip:
            out.append(l)
    while out and not out[-1].strip():
        out.pop()
    sec = [head] + ([f'password = {password}'] if password else []) + (['ptp = no'] if ntp else [])
    new = '\n'.join(out + ([''] + sec if len(sec) > 1 else [])) + '\n'
    if new == '\n'.join(lines):
        return False
    with open(A2_CONF + '.tmp', 'w') as f:
        f.write(new)
    os.chmod(A2_CONF + '.tmp', 0o600)  # holds speaker passwords
    os.replace(A2_CONF + '.tmp', A2_CONF)
    return True


def airplay2_pair(key, password):
    """Pair with an AirPlay 2 speaker. The password is a Mac's AirPlay password or the speaker's PIN; a
    Mac asks for it again when playback starts, so it is kept in the AirPlay 2 settings. Returns a message."""
    password = (password or '').strip()
    if any(c in password for c in '"\\\n'):
        return 'The password cannot contain quotes or backslashes'
    o = airplay2_output(key)
    if o is None:
        return 'AirPlay 2 is not running (systemctl --user status homewave-airplay2)'
    name = o['name']
    computer = airplay2_found(0).get(name, {}).get('computer', False)  # a Mac takes NTP timing, not PTP
    if _a2_conf_speaker(name, password, computer):
        subprocess.run(['systemctl', '--user', 'restart', *A2_UNITS], capture_output=True, timeout=30)
        for _ in range(20):
            time.sleep(1)
            o = airplay2_output(key)
            if o and airplay_sink(key):
                break
        else:
            return 'AirPlay 2 did not come back after saving the password'
    sink = airplay_sink(key)
    p = None
    if not o.get('needs_auth_key'):
        p = _play_silence(sink, 6)  # the speaker asks to pair when something starts playing
        for _ in range(10):
            time.sleep(1)
            o = airplay2_output(key) or {}
            if o.get('needs_auth_key') or o.get('selected'):
                break
    if not o.get('needs_auth_key'):
        # with the password saved, the engine pairs by itself (a Mac with "Require password")
        if p:
            p.wait(timeout=15)
        st = 200 if o.get('selected') else airplay2_check(key, test=True)
        if st != 200:
            time.sleep(3)  # right after pairing, a speaker's first start can fail; the next one plays
            st = airplay2_check(key, test=True)
        if st == 200:
            _save_check(key, 200)
            return f'Paired with {name}'
        return f'{name} did not play: ' + (
            'it did not accept the password' if st in (A2_PAIR, A2_BADPW) else airplay_refusal(st))
    try:
        _a2_api('/outputs/' + o['id'], 'PUT', {'pin': password})
    except Exception as e:
        return f'Pairing failed ({type(e).__name__})'
    for _ in range(10):
        time.sleep(1)
        o = airplay2_output(key) or {}
        if not o.get('needs_auth_key'):
            break
    if p:
        p.wait(timeout=15)
    if o.get('needs_auth_key'):
        _save_check(key, A2_PAIR)
        return f'{name} did not accept the password or PIN'
    st = airplay2_check(key, test=True)
    if st != 200:
        time.sleep(3)  # right after pairing, a speaker's first start can fail; the next one plays
        st = airplay2_check(key, test=True)
    return f'Paired with {name}' + ('' if st == 200 else ', but it ' + airplay_refusal(st))


# Bluetooth codec: the best sound the speaker offers, except on a link that is nearly gone, where a
# lower data rate keeps the music playing (it needs less of the link).
BT_PREF = ['LDAC', 'aptX HD', 'aptX', 'SBC-XQ', 'AAC', 'SBC']
BT_PREF_WEAK = ['SBC', 'AAC', 'aptX', 'SBC-XQ', 'aptX HD', 'LDAC']
BT_WEAK_AT, BT_WEAK_N = -16, 2      # weak: this many signal readings in a row at or below this
BT_GOOD_AT, BT_GOOD_N = -14, 6      # strong again: this many readings in a row at or above this (about a minute)
BT_WEAK = CFG + '/bt-weak'          # speakers (addresses) on a weak link right now
_BT_TRY, _BT_SIG = {}, {}


def bt_weak():
    try:
        return set(open(BT_WEAK).read().split())
    except OSError:
        return set()


def bt_signal(mac, rssi):
    """Record a signal reading for a connected speaker (dB from the ideal range; 0 is ideal). Returns
    True when the speaker changed between a weak and a strong link."""
    mac = mac.upper()
    h = (_BT_SIG.get(mac, []) + [rssi])[-max(BT_WEAK_N, BT_GOOD_N):]
    _BT_SIG[mac] = h
    weak = bt_weak()
    was = mac in weak
    now = was
    if not was and len(h) >= BT_WEAK_N and all(r <= BT_WEAK_AT for r in h[-BT_WEAK_N:]):
        now = True
    elif was and len(h) >= BT_GOOD_N and all(r >= BT_GOOD_AT for r in h[-BT_GOOD_N:]):
        now = False
    if now == was:
        return False
    weak = (weak | {mac}) if now else (weak - {mac})
    try:
        open(BT_WEAK, 'w').write('\n'.join(sorted(weak)) + '\n')
    except OSError:
        pass
    print(f'bt link {mac}:', 'weak, lower data rate' if now else 'strong again, best sound', flush=True)
    return True


def bt_set_best(mac=None):
    """Put connected Bluetooth speakers (or only this one) on the codec they should use now. Returns True
    when it switched one (its sound output is then replaced, which takes a moment)."""
    out = subprocess.run(['pactl', 'list', 'cards'], capture_output=True, text=True, timeout=5).stdout
    weak, done = bt_weak(), False
    for card in out.split('\nCard #'):
        m = re.search(r'Name: (bluez_card\.(\S+))', card)
        if not m:
            continue
        name, cmac = m.group(1), m.group(2).replace('_', ':').upper()
        if mac and cmac != mac.upper():
            continue
        prof = re.search(r'Active Profile: (\S+)', card)
        prof = prof.group(1) if prof else ''
        av, cur = {}, None
        for line in card.splitlines():
            mm = re.match(r'\s+(a2dp-sink[\w-]*): .*codec ([^)]+)\)', line)
            if not mm:
                continue
            if mm.group(1) == prof:
                cur = mm.group(2)
            if 'available: yes' in line or 'available: unknown' in line:
                av.setdefault(mm.group(2), mm.group(1))
        best = next((c for c in (BT_PREF_WEAK if cmac in weak else BT_PREF) if c in av), None)
        if not best or best == cur:
            continue
        k = (name, best)
        if time.time() - _BT_TRY.get(k, 0) < 60:
            continue
        _BT_TRY[k] = time.time()
        subprocess.run(['pactl', 'set-card-profile', name, av[best]], capture_output=True, timeout=5)
        print('bt codec:', name, cur, '->', best, flush=True)
        done = True
    return done


class speaker_switch:
    """Held while the radio switches speakers, by the web page and the terminal screen alike, so two
    switches never run together. `with speaker_switch() as ok:` ok is False when one is running."""
    def __enter__(self):
        import fcntl
        self.f = open(CFG + '/.speaker-switch', 'w')
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.f.close()
            self.f = None
            return False

    def __exit__(self, *a):
        if self.f:
            self.f.close()  # closing releases the lock


def bt_adapter():
    """Has this server a Bluetooth adapter? Without one its Bluetooth service does not run, and bluetoothctl would wait for that."""
    try:
        return any(x.startswith('hci') for x in os.listdir('/sys/class/bluetooth'))
    except OSError:
        return False


def bt_blocked(mac):
    """True when the server is refusing this Bluetooth speaker, None when that cannot be read."""
    try:
        out = subprocess.run(['bluetoothctl', 'info', mac], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return 'Blocked: yes' in out if 'Blocked:' in out else None


def bt_bonded(mac, info=None):
    """True when the server has a saved pairing with this Bluetooth speaker. A pairing BlueZ did not save
    (Paired but not Bonded) is lost when the speaker disconnects. Older BlueZ has no Bonded field."""
    if info is None:
        try:
            info = subprocess.run(['bluetoothctl', 'info', mac], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return False
    return 'Bonded: yes' in info if 'Bonded:' in info else 'Paired: yes' in info


BT_ERR = {}  # the last connect error per speaker, for bt_why


def bt_why(mac, out=None):
    """Why a Bluetooth speaker did not connect, in plain words, when it can be told; '' otherwise."""
    try:
        info = subprocess.run(['bluetoothctl', 'info', mac], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''
    if 'Paired:' not in info:  # 'Device ... not available'
        return 'is not known to the server. Put it in pairing mode and press Pair in the speaker list'
    if not bt_bonded(mac, info):
        return 'is not paired with the server. Put it in pairing mode and press Pair in the speaker list'
    if 'connection-refused' in (out if out is not None else BT_ERR.get(mac, '')):
        return 'refused the connection. If a phone or computer is connected to it, disconnect that and try again'
    return ''


def bt_release(mac):
    """Disconnect a Bluetooth speaker the radio moves away from, so it is free for phones. It is never
    blocked: the radio sends its sound only to the speaker it is set to, so a speaker that connects
    back cannot take the sound."""
    subprocess.run(['bluetoothctl', 'disconnect', mac], capture_output=True, timeout=30)
    print('bt: disconnected', mac, flush=True)


def bt_unblock(mac, tries=3):
    """Unblock a Bluetooth speaker and check that it took. Returns True when it is no longer blocked."""
    for i in range(tries):
        if i:
            time.sleep(1)
        subprocess.run(['bluetoothctl', 'unblock', mac], capture_output=True, timeout=10)
        if bt_blocked(mac) is not True:
            if i:
                print('bt: unblocked', mac, 'after', i + 1, 'tries', flush=True)
            return True
    print('bt: could not unblock', mac, flush=True)
    return False


def bt_connect(mac, tries=3):
    """Unblock and connect a Bluetooth speaker, trying again a few times: right after being unblocked
    (when the radio moves away from it, it is blocked) the first attempt often fails. Then wait for its
    sound output to appear. Returns True when connected."""
    bt_unblock(mac)
    ok = False
    for i in range(tries):
        if i:
            time.sleep(3)
        try:
            r = subprocess.run(['bluetoothctl', 'connect', mac], capture_output=True, text=True, timeout=30)
            ok = 'success' in (r.stdout + r.stderr).lower()
            BT_ERR[mac] = r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            ok = False
        if not ok:
            try:
                ok = 'Connected: yes' in subprocess.run(['bluetoothctl', 'info', mac], capture_output=True,
                                                        text=True, timeout=5).stdout
            except (OSError, subprocess.TimeoutExpired):
                ok = False
        if ok:
            break
    if ok:
        want = 'bluez_output.' + mac.replace(':', '_')
        for _ in range(16):
            try:
                if want in subprocess.run(['pactl', 'list', 'short', 'sinks'], capture_output=True, text=True,
                                          timeout=5).stdout:
                    break
            except (OSError, subprocess.TimeoutExpired):
                pass
            time.sleep(0.5)
    return ok


def airplay_leave(dev):
    """Moving away from an AirPlay 2 speaker: stop it now. It holds about 2.4 s of sound and would play
    on while the next speaker starts."""
    if is_airplay(dev) and is_a2(dev[8:]):
        try:
            _a2_api('/player/stop', 'PUT', timeout=3)
        except Exception:
            pass


def speaker_up(dev):
    """Is this speaker there to play on: the browser always, AirPlay when found, Bluetooth when connected."""
    if dev == 'web' or os.path.exists(CFG + '/listen'):
        return True
    if is_airplay(dev):
        return airplay_sink(dev[8:]) is not None
    if is_aes67(dev):
        return aes67_sink() is not None
    if is_line(dev):
        return line_sink(dev[5:]) is not None
    if is_cast(dev):
        return cast_sink(dev[5:]) is not None
    try:
        r = subprocess.run(['bluetoothctl', 'info', dev], capture_output=True, text=True, timeout=5)
        return 'Connected: yes' in r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


# ---- the server's own audio outputs: line out, headphones, HDMI, a USB interface ----
# In speakers.json as 'line:<PipeWire sink name>'. Like AirPlay they need no connecting.

def is_line(dev):
    return str(dev).startswith('line:')


# ---- Google Cast speakers: in speakers.json as 'cast:<the device's id>' (googlecast.py) ----

CAST_SINK = 'cast_sink.'
CAST_PORT = 7683  # where a Cast speaker gets the music


def is_cast(dev):
    return str(dev).startswith('cast:')


def cast_sink(key):
    """The output of a Cast speaker; it is there while the speaker is on the network."""
    return line_sink(CAST_SINK + key)


def not_bt(dev):
    """A speaker that is not Bluetooth: nothing to pair or connect."""
    return is_airplay(dev) or is_aes67(dev) or is_line(dev) or is_cast(dev)


def line_outputs():
    """The server's own audio outputs PipeWire has: [{'key': sink name, 'name': short name, 'desc'}]."""
    try:
        out = subprocess.run(['pactl', 'list', 'sinks'], capture_output=True, text=True, timeout=5,
                             env={**os.environ, 'LC_ALL': 'C'}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    res = []
    for blk in out.split('\nSink #'):
        n, d = re.search(r'^\s*Name: (alsa_output\.\S+)', blk, re.M), re.search(r'^\s*Description: (.+)$', blk, re.M)
        if not n:
            continue
        key, desc = n.group(1), d.group(1).strip() if d else n.group(1)
        name = 'HDMI' if 'hdmi' in key else 'Line out' if 'analog' in key and 'usb' not in key else desc
        res.append({'key': key, 'name': name, 'desc': desc})
    return res


# Each line out plays every song at the song's own rate (Auto), as far as the hardware and PipeWire's
# allowed rates (/etc/pipewire/pipewire.conf.d/10-homewave-rates.conf) let it, or at one rate set for it.
# Which rates an output takes is asked of its hardware (ALSA) once, while the output is idle, and kept.
STD_RATES = (32000, 44100, 48000, 88200, 96000, 176400, 192000, 352800, 384000, 705600, 768000)
LINE_RATES = CFG + '/cache/line-rates.json'


def _alsa_hw(key):
    """The ALSA device behind a PipeWire output, as 'hw:card,device', or None."""
    try:
        dump = json.loads(subprocess.run(['pw-dump'], capture_output=True, text=True, timeout=8).stdout or '[]')
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    for o in dump:
        p = (o.get('info') or {}).get('props') or {}
        if p.get('node.name') == key:
            card = p.get('alsa.card', p.get('api.alsa.pcm.card'))
            dev = p.get('alsa.device', p.get('api.alsa.pcm.device'))
            if card is not None and dev is not None:
                return f'hw:{card},{dev}'
    return None


def _probe_rates(hw):
    """The rates the hardware takes, from ALSA itself; None while the output is in use."""
    import ctypes
    try:
        a = ctypes.CDLL('libasound.so.2')
    except OSError:
        return None
    pcm, hp = ctypes.c_void_p(), ctypes.c_void_p()
    if a.snd_pcm_open(ctypes.byref(pcm), hw.encode(), 0, 1) < 0:  # playback, non-blocking: busy means in use
        return None
    try:
        if a.snd_pcm_hw_params_malloc(ctypes.byref(hp)) < 0:
            return None
        try:
            if a.snd_pcm_hw_params_any(pcm, hp) < 0:
                return None
            return [r for r in STD_RATES if a.snd_pcm_hw_params_test_rate(pcm, hp, ctypes.c_uint(r), 0) == 0]
        finally:
            a.snd_pcm_hw_params_free(hp)
    finally:
        a.snd_pcm_close(pcm)


def line_rates(key):
    """The rates a line out takes, or None until they are known (the output was busy every time it was asked)."""
    try:
        known = json.load(open(LINE_RATES))
    except (OSError, ValueError):
        known = {}
    if known.get(key):
        return known[key]
    try:
        st = subprocess.run(['pactl', 'list', 'short', 'sinks'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    if not any(l.split('\t')[1:2] == [key] and l.rstrip().endswith('SUSPENDED') for l in st.splitlines()):
        return None  # playing or about to: never take the output away from PipeWire
    hw = _alsa_hw(key)
    rates = _probe_rates(hw) if hw else None
    if rates:
        known[key] = rates
        os.makedirs(os.path.dirname(LINE_RATES), exist_ok=True)
        json.dump(known, open(LINE_RATES + '.tmp', 'w'))
        os.replace(LINE_RATES + '.tmp', LINE_RATES)
    return rates


def line_rate(dev):
    """The rate set for a line out: 0 is Auto (each song at its own rate)."""
    if not is_line(dev):
        return 0
    try:
        return int(fresh().get('line_rate', {}).get(dev[5:]) or 0)
    except (TypeError, ValueError):
        return 0


def set_line_rate(dev, rate):
    c = load()
    lr = dict(c.get('line_rate') or {})
    if rate:
        lr[dev[5:]] = int(rate)
    else:
        lr.pop(dev[5:], None)
    c['line_rate'] = lr
    save(c)


def line_sink(key):
    try:
        out = subprocess.run(['pactl', 'list', 'short', 'sinks'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return key if '\t' + key + '\t' in out else None


# ---- AES67: one 2-channel stream from PipeWire's RTP sender, clocked by ptp4l (PTP domain 0) ----
# Only one of AirPlay 2 and AES67 runs at a time: both need the PTP ports (UDP 319 and 320).

AES67_DEV = 'aes67'                       # the speaker entry in speakers.json
AES67_SINK = 'homewave_aes67'             # its PipeWire output
AES67_CONF = CFG + '/aes67.conf'
AES67_HELPER = APP + '/homewave-aes67'    # the root part (ptp4l, firewall), through a sudo rule
AES67_RATES = (44100, 48000, 88200, 96000, 176400, 192000)
AES67_STANDARD = (44100, 48000, 96000)    # in the AES67 standard; the others are RAVENNA rates
# Homewave follows every rate the network uses: a receiver's sink holds the receiver at the sink's rate, so
# a stream that stayed behind would stop the whole network changing rate. PipeWire's RTP sender (1.6) works
# out packet timestamps as clock position x rate / rate in 64 bits, which with PTP time (seconds since 1970)
# overflows when its clock runs above 96 kHz; for 176.4 and 192 kHz its clock is held at 44.1 or 48 kHz
# (the stream still goes out at the full rate). AES67_DIRECT is the highest rate sent without that.
AES67_MAX = 192000
AES67_DIRECT = 96000


def is_aes67(dev):
    return dev == AES67_DEV


def output_mode():
    return 'aes67' if fresh().get('output_mode') == 'aes67' else 'airplay'


def other_mode(dev):
    """A speaker of the output that is switched off: AES67 in AirPlay mode, AirPlay in AES67 mode."""
    return is_aes67(dev) if output_mode() == 'airplay' else is_airplay(dev)


def aes67_sink():
    try:
        out = subprocess.run(['pactl', 'list', 'short', 'sinks'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return AES67_SINK if '\t' + AES67_SINK + '\t' in out else None


def aes67_iface():
    """The network card for AES67: the one set in config.json, else the one multicast goes out of."""
    i = fresh().get('aes67_iface')
    if i and os.path.isdir('/sys/class/net/' + i):
        return i
    try:
        out = subprocess.run(['ip', '-o', 'route', 'get', '239.69.0.1'], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'\bdev (\S+)', out)
        return m.group(1) if m else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def aes67_phc(iface):
    """The PTP hardware clock of a network card (/dev/ptpN), or None. AES67 mode needs one."""
    try:
        return '/dev/' + sorted(os.listdir(f'/sys/class/net/{iface}/device/ptp'))[0]
    except (OSError, IndexError):
        return None


def aes67_rate():
    """The stream's rate: the one set in System details > Speakers, or with Auto (the default) the rate the network uses."""
    c = fresh()
    r = c.get('aes67_rate', 'auto')
    if r == 'auto':
        r = c.get('aes67_found', {}).get('rate', 48000)
        if not isinstance(r, int) or r > AES67_MAX:  # the network runs faster than Homewave can send: keep the last rate that worked
            r = c.get('aes67_last', 48000)
    try:
        r = int(r)
    except (TypeError, ValueError):
        r = 48000
    return r if r in AES67_RATES and r <= AES67_MAX else 48000


def _rtsp_sdp(ip, port, path, timeout=3):
    """A RAVENNA stream's description (SDP), asked for over RTSP, or ''."""
    import socket
    try:
        with socket.create_connection((ip, port), timeout) as so:
            so.sendall(f'DESCRIBE rtsp://{ip}:{port}{path} RTSP/1.0\r\nCSeq: 1\r\nAccept: application/sdp\r\n\r\n'.encode())
            so.settimeout(timeout)
            d = b''
            while len(d) < 65536:
                c = so.recv(4096)
                if not c:
                    break
                d += c
                m = re.search(rb'Content-Length:\s*(\d+)', d, re.I)
                if m and b'\r\n\r\n' in d and len(d.split(b'\r\n\r\n', 1)[1]) >= int(m.group(1)):
                    break
        return d.decode(errors='replace') if d.startswith(b'RTSP/1.0 200') else ''
    except OSError:
        return ''


def _frames(sdp, rate):
    """Samples per packet in a stream's description: a=framecount, else a=ptime times the rate."""
    m = re.search(r'a=framecount:(\d+)', sdp)
    if m:
        return int(m.group(1))
    m = re.search(r'a=ptime:([\d.]+)', sdp)
    return round(float(m.group(1)) * rate / 1000) if m else None


def aes67_frames():
    """Samples per packet: what the network's streams at this rate use, else 48 per 48 kHz or 44.1 kHz
    (48, 96, 192), as RAVENNA and AES67 gear expect."""
    rate, f = aes67_rate(), fresh().get('aes67_found') or {}
    if f.get('rate') == rate and f.get('frames'):
        return int(f['frames'])
    return 48 * (rate // 44100 if rate % 44100 == 0 else rate // 48000)


_RAV = {'t': 0, 'svc': {}, 'ok': {}, 'miss': {}}


def _neighbours():
    """IPv4 addresses the server has talked to on its network (its neighbour table)."""
    try:
        out = subprocess.run(['ip', '-4', 'neigh'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [l.split()[0] for l in out.splitlines() if 'lladdr' in l and 'FAILED' not in l][:64]


def _host_addresses():
    """Every IPv4 address mDNS knows per host name: a device can announce one address and answer on another
    (a Mac with two network ports does)."""
    try:
        out = subprocess.run(['avahi-browse', '-aprt'], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ''
    hosts = {}
    for line in out.splitlines():
        f = line.split(';')
        if len(f) > 8 and f[0] == '=' and f[2] == 'IPv4':
            hosts.setdefault(f[6], []).append(f[7])
    for h in list(hosts):  # and what the system's own name lookup gives (mDNS can resolve to all of them)
        try:
            out = subprocess.run(['getent', 'ahostsv4', h], capture_output=True, text=True, timeout=5).stdout
            hosts[h] += [l.split()[0] for l in out.splitlines() if l.split()]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {h: list(dict.fromkeys(a)) for h, a in hosts.items()}


def _ravenna_streams():
    """RAVENNA streams (announced over mDNS, described over RTSP): [{'name', 'rate', 'frames', 'from'}].
    The list of streams is read again every 30 s; the address and path that answered are kept, so the
    every-2-seconds check is one quick RTSP question per stream."""
    import urllib.parse
    if time.time() - _RAV['t'] > 30 or not _RAV['svc']:
        try:
            out = subprocess.run(['avahi-browse', '-rpt', '_ravenna_session._sub._rtsp._tcp'], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ''
        svc, more = {}, None
        for line in out.splitlines():
            f = line.split(';')
            if len(f) < 9 or f[0] != '=' or f[2] != 'IPv4':
                continue
            name = re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), f[3])
            if name in svc:
                continue
            ips = [f[7]]
            if name not in _RAV['ok']:
                if more is None:
                    more = _host_addresses()
                ips += [a for a in more.get(f[6], []) if a != f[7]]
            svc[name] = (ips, int(f[8] or 0))
        _RAV['svc'], _RAV['t'] = svc, time.time()
        _RAV['ok'] = {k: v for k, v in _RAV['ok'].items() if k in svc}
    found = []
    for name, (ips, port) in _RAV['svc'].items():
        paths = ['/by-name/' + urllib.parse.quote(n, safe=q) for n in (name, name.split('_', 1)[-1]) for q in ('()', '')]
        if name in _RAV['ok']:
            tries = [_RAV['ok'][name]]
        elif time.time() - _RAV['miss'].get(name, 0) < 30:
            continue  # not reached lately: asked again every 30 s, not every check
        else:
            # the announced addresses first; then, as a device can announce an address it does not answer on
            # (a Mac announcing its Wi-Fi address while its audio runs on the wired port), the other devices
            # the server knows, asked for this stream by its exact name: only the one that has it answers
            tries = [(ip, port, pa) for ip in ips for pa in paths] + \
                [(ip, port, pa) for ip in _neighbours() if ip not in ips for pa in paths[:1]]
        for ip, prt, path in tries:
            sdp = _rtsp_sdp(ip, prt, path, timeout=0.7)
            m = re.search(r'rtpmap:\d+ L\d+/(\d+)', sdp)
            if m:
                _RAV['ok'][name] = (ip, prt, path)
                _RAV['miss'].pop(name, None)
                found.append({'name': name, 'rate': int(m.group(1)), 'frames': _frames(sdp, int(m.group(1))), 'from': 'RAVENNA', 'ip': ip})
                break
        else:
            if _RAV['ok'].pop(name, None) is None:
                _RAV['miss'][name] = time.time()  # a stream reached before is searched for again at the next check
    return found


def ravenna_endpoints():
    """RAVENNA streams on the network and where each answers: {name: (ip, port, path)}. Found once (the
    announced address, else the devices the server knows); after that only the stream list is read again.
    Homewave then keeps one connection open per stream and the device announces changes over it."""
    import urllib.parse
    try:
        out = subprocess.run(['avahi-browse', '-rpt', '_ravenna_session._sub._rtsp._tcp'], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return dict(_RAV['ok'])
    names, more = set(), None
    for line in out.splitlines():
        f = line.split(';')
        if len(f) < 9 or f[0] != '=' or f[2] != 'IPv4':
            continue
        name = re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), f[3])
        if name in names:
            continue
        names.add(name)
        if name in _RAV['ok'] or time.time() - _RAV['miss'].get(name, 0) < 300:
            continue
        port = int(f[8] or 0)
        paths = ['/by-name/' + urllib.parse.quote(n, safe=q) for n in (name, name.split('_', 1)[-1]) for q in ('()', '')]
        if more is None:
            more = _host_addresses()
        ips = list(dict.fromkeys([f[7]] + more.get(f[6], [])))
        tries = [(ip, port, pa) for ip in ips for pa in paths] + [(ip, port, paths[0]) for ip in _neighbours() if ip not in ips]
        for ip, prt, path in tries:
            if re.search(r'rtpmap:\d+ L\d+/\d+', _rtsp_sdp(ip, prt, path, timeout=0.7)):
                _RAV['ok'][name] = (ip, prt, path)
                break
        else:
            _RAV['miss'][name] = time.time()  # asked again in 5 minutes, not sooner
    _RAV['ok'] = {k: v for k, v in _RAV['ok'].items() if k in names}
    return dict(_RAV['ok'])


def aes67_event(name, rate, frames):
    """A stream on the network was seen at a rate (an RTSP ANNOUNCE, a SAP announcement). A stream that
    changes rate leads: Homewave follows it at once, before the rest of the network has changed."""
    if name == aes67_name() or rate not in AES67_RATES:
        return
    c = load()
    seen = c.get('aes67_seen') or {}
    old = seen.get(name)
    if old == rate:
        return
    seen[name] = rate
    c['aes67_seen'] = seen
    if old is not None or not c.get('aes67_found'):
        c['aes67_found'] = {'rate': rate, 'frames': frames, 'from': name}
        if rate <= AES67_MAX:
            c['aes67_last'] = rate
    save(c)
    fresh()


def aes67_streams(sap_secs=6):
    """Other AES67 and RAVENNA streams on the network and their rates: [{'name', 'rate', 'frames', 'from'}].
    RAVENNA streams are announced over mDNS and described over RTSP; AES67 (Dante and others) over SAP."""
    import socket, struct
    found = _ravenna_streams()
    me = aes67_name()
    if sap_secs:
        try:
            so = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            so.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            so.bind(('', 9875))
            so.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack('4s4s', socket.inet_aton('239.255.255.255'), socket.inet_aton('0.0.0.0')))
            so.settimeout(1)
            end, names = time.time() + sap_secs, {x['name'] for x in found}
            while time.time() < end:
                try:
                    d = so.recv(4096)
                except OSError:
                    continue
                t = d[d.find(b'v=0'):].decode(errors='replace')
                n, m = re.search(r'^s=(.*?)\r?$', t, re.M), re.search(r'rtpmap:\d+ L\d+/(\d+)', t)
                if n and m and n.group(1) != me and n.group(1) not in names:
                    names.add(n.group(1))
                    found.append({'name': n.group(1), 'rate': int(m.group(1)), 'frames': _frames(t, int(m.group(1))), 'from': 'SAP'})
            so.close()
        except OSError:
            pass
    return [x for x in found if x['rate'] in AES67_RATES]


def _ptp_master_ip():
    """The IPv4 address of the PTP master: its clock ID holds its hardware address (EUI-64, ff:fe in the
    middle), which the server's neighbour table maps to an address."""
    gm = aes67_status().get('gm', '').replace('.', '')
    if len(gm) != 16 or gm[6:10] != 'fffe':
        return None
    mac = ':'.join((gm[:6] + gm[10:])[i:i + 2] for i in range(0, 12, 2))
    try:
        out = subprocess.run(['ip', 'neigh'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'^(\d+\.\d+\.\d+\.\d+) .*lladdr ' + mac + r'\b', out, re.M | re.I)
    return m.group(1) if m else None


def aes67_detect(sap_secs=6):
    """Auto rate: follow the network. The stream that changed rate last leads (the device the rate was
    changed on, e.g. the computer that sets it, ahead of the interfaces that follow it); with no change
    seen yet, the rate most streams use. Saves it; True when it changed."""
    st = aes67_streams(sap_secs)
    if not st:
        return False
    c = load()
    seen = c.get('aes67_seen') or {}
    now = {x['name']: x['rate'] for x in st}
    moved = [x for x in st if seen.get(x['name']) not in (None, x['rate'])]
    old = c.get('aes67_found') or {}
    if moved:
        lead = moved
    elif old.get('rate') in now.values():
        lead = [x for x in st if x['rate'] == old['rate']]
    else:
        gm = _ptp_master_ip()
        lead = [x for x in st if gm and x.get('ip') == gm] or st
    rates = [x['rate'] for x in lead]
    rate = max(set(rates), key=rates.count)
    frames = [x['frames'] for x in lead if x['rate'] == rate and x.get('frames')] \
        or [x['frames'] for x in st if x['rate'] == rate and x.get('frames')]
    new = {'rate': rate, 'frames': max(set(frames), key=frames.count) if frames else None,
           'from': next(x['name'] for x in lead if x['rate'] == rate)}
    if new == old and now == seen and (rate > AES67_MAX or c.get('aes67_last') == rate):
        return False  # nothing changed: config.json is not written (this runs every 2 s)
    if rate <= AES67_MAX:
        c['aes67_last'] = rate
    c['aes67_found'], c['aes67_seen'] = new, now
    save(c)
    fresh()
    return (old.get('rate'), old.get('frames')) != (rate, new['frames'])


def aes67_address():
    """This server's own multicast address in 239.69.x.y, the range AES67 gear uses, from its name."""
    import zlib
    h = zlib.crc32(os.uname().nodename.encode())
    return f"239.69.{(h >> 8) % 254 + 1}.{h % 254 + 1}"


def aes67_session():
    """This server's AES67 session ID: fixed, from its name."""
    import zlib
    return zlib.crc32(('homewave-aes67:' + os.uname().nodename).encode()) & 0x7fffffff


def aes67_name():
    return fresh().get('aes67_name') or 'Homewave on ' + os.uname().nodename.split('.')[0]


def aes67_write():
    """PipeWire's settings for the AES67 output (run by the homewave-aes67 user service)."""
    iface, rate = aes67_iface(), aes67_rate()
    if not iface:
        raise OSError('no network card found for AES67')
    name = aes67_name().replace('"', "'")
    conf = f"""# Homewave: the AES67 output. Written by Homewave; changes here are replaced.
context.properties = {{ default.clock.quantum-limit = 8192 }}
context.spa-libs = {{ support.* = support/libspa-support }}
context.objects = [
    {{ factory = spa-node-factory
        args = {{
            factory.name = support.node.driver
            node.name = Homewave-PTP-Driver
            node.group = homewave.ptp
            priority.driver = 100000
            clock.name = "clock.system.ptp"
            clock.interface = "{iface}"
            resync.ms = 1.5
            object.export = true
        }}
    }}
]
context.modules = [
    {{ name = libpipewire-module-rt args = {{ nice.level = -11 }} flags = [ ifexists nofail ] }}
    {{ name = libpipewire-module-protocol-native }}
    {{ name = libpipewire-module-client-node }}
    {{ name = libpipewire-module-spa-node-factory }}
    {{ name = libpipewire-module-adapter }}
    {{ name = libpipewire-module-rtp-sap
        args = {{
            local.ifname = "{iface}"
            sap.ip = 239.255.255.255
            sap.port = 9875
            net.ttl = 32
            net.loop = true
            ptp.management-socket = "/run/ptp4lro"
            stream.rules = [
                {{ matches = [ {{ sess.sap.announce = true }} ] actions = {{ announce-stream = {{}} }} }}
            ]
        }}
    }}
    {{ name = libpipewire-module-rtp-sink
        args = {{
            local.ifname = "{iface}"
            destination.ip = {aes67_address()}
            destination.port = 5004
            net.mtu = 1280
            net.ttl = 32
            net.loop = false
            sess.min-ptime = 0.1
            sess.max-ptime = 10
            sess.name = "{name}"
            # one session that keeps its ID: a rate change is a new version of it (as SDP intends), so
            # receivers update their existing subscription instead of seeing a new stream
            sess.id = {aes67_session()}
            sess.version = {int(time.time())}
            sess.media = "audio"
            sess.ts-refclk = "ptp=traceable"
            sess.ts-offset = 0
            sess.latency.msec = 3
            audio.format = "S24BE"
            audio.rate = {rate}
            audio.channels = 2
            audio.position = [ FL FR ]
            node.channel-names = [ "Left", "Right" ]
            stream.props = {{
                node.name = "{AES67_SINK}"
                node.description = "AES67"
                node.channel-names = [ "Left", "Right" ]
                media.class = "Audio/Sink"
                node.virtual = false
                device.api = aes67
                sess.sap.announce = true
                node.always-process = true{f'''
                # above 96 kHz PipeWire's clock runs at {44100 if rate % 44100 == 0 else 48000} Hz (see AES67_DIRECT)
                node.force-rate = {44100 if rate % 44100 == 0 else 48000}''' if rate > AES67_DIRECT else ''}
                # samples per packet: read by PipeWire from here, not from the settings above
                rtp.framecount = {aes67_frames()}
                node.group = homewave.ptp
                rtp.ntp = 0
                rtp.fetch-ts-refclk = true
            }}
        }}
    }}
]
"""
    open(AES67_CONF + '.tmp', 'w').write(conf)
    os.replace(AES67_CONF + '.tmp', AES67_CONF)
    return iface


def aes67_helper(*args, timeout=60):
    """Run the root part (sudo rule from the package): (exit code, output)."""
    try:
        r = subprocess.run(['sudo', '-n', AES67_HELPER, *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, type(e).__name__


PTP_STATES = {1: 'INITIALIZING', 2: 'FAULTY', 3: 'DISABLED', 4: 'LISTENING', 5: 'PRE_MASTER', 6: 'MASTER',
              7: 'PASSIVE', 8: 'UNCALIBRATED', 9: 'SLAVE'}


def aes67_status(sock='/run/ptp4lro'):
    """The PTP clock as ptp4l sees it: {'state', 'gm', 'offset'}; state is '' when ptp4l is not running.
    Asked over ptp4l's read-only management socket (IEEE 1588 management GET), so no sudo is needed."""
    import socket, struct
    def get(so, seq, mid):
        hdr = struct.pack('!BBHBBH8sI10sHBb', 0x0D, 2, 0, 0, 0, 0, b'\0' * 8, 0, b'\0' * 8 + struct.pack('!H', os.getpid() & 0xffff), seq, 4, 0x7f)
        body = b'\xff' * 10 + bytes([0, 0, 0, 0]) + struct.pack('!HHH', 1, 2, mid)
        msg = bytearray(hdr + body)
        struct.pack_into('!H', msg, 2, len(msg))
        so.sendto(bytes(msg), sock)
        for _ in range(4):
            d = so.recv(1024)
            if len(d) > 54 and struct.unpack('!H', d[30:32])[0] == seq and struct.unpack('!H', d[52:54])[0] == mid:
                return d[54:]
        return b''
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as so:
            so.bind(f'\0homewave-ptp-{os.getpid()}-{time.monotonic_ns()}')
            so.settimeout(1)
            port, cur, par = get(so, 1, 0x2004), get(so, 2, 0x2001), get(so, 3, 0x2002)
    except OSError:
        return {'state': ''}
    st = PTP_STATES.get(port[10], '') if len(port) > 10 else ''
    off = struct.unpack('!q', cur[2:10])[0] // 65536 if len(cur) >= 10 else None
    gm = par[24:32].hex() if len(par) >= 32 else ''
    gm = f'{gm[:6]}.{gm[6:10]}.{gm[10:]}' if gm else ''
    return {'state': st, 'gm': gm, 'offset': off}


def set_output_mode(mode, rate=None):
    """Switch between AirPlay 2 and AES67. Returns a message for the page."""
    c = load()
    if rate is not None:
        c['aes67_rate'] = 'auto' if rate == 'auto' else int(rate)
    if mode == 'aes67':
        save(c)
        fresh()
        if fresh().get('aes67_rate', 'auto') == 'auto':
            aes67_detect()
        iface = aes67_write()
        if not aes67_phc(iface):
            return f'{iface} has no PTP hardware clock, which AES67 needs'
        rc, out = aes67_helper('mode', 'aes67', iface)
        if rc:
            return 'AES67 could not start: ' + out
        c = load()
        c['output_mode'] = 'aes67'
        save(c)
        fresh()
        for cmd in (['disable', '--now', *A2_UNITS], ['enable', 'homewave-aes67'], ['restart', 'homewave-aes67']):
            subprocess.run(['systemctl', '--user', *cmd], capture_output=True, timeout=60)
        sp = json.load(open(CFG + '/speakers.json')) if os.path.exists(CFG + '/speakers.json') else {}
        if AES67_DEV not in sp.values():
            sp['AES67'] = AES67_DEV
            json.dump(sp, open(CFG + '/speakers.json', 'w'), indent=2)
        if is_airplay(speaker_dev()):  # the radio was on an AirPlay speaker, which is off now: it moves to AES67
            try:
                c = load()
                c['speaker_before_aes67'] = open(CFG + '/speaker').read().strip()
                save(c)
            except OSError:
                pass
            open(CFG + '/speaker', 'w').write(next(k for k, v in sp.items() if v == AES67_DEV))
        return 'AES67 on'
    c['output_mode'] = 'airplay'
    save(c)
    fresh()
    # AES67 fully unloaded: the stream and its announcement stop (receivers drop it), its settings file
    # goes, and the PTP clock hands its ports back to AirPlay 2; the choices in System details are kept for next time
    subprocess.run(['systemctl', '--user', 'disable', '--now', 'homewave-aes67'], capture_output=True, timeout=60)
    try:
        os.remove(AES67_CONF)
    except FileNotFoundError:
        pass
    if is_aes67(speaker_dev()):
        # the radio was on AES67, which is off now: back to the speaker it used before, else the first one
        try:
            sp = json.load(open(CFG + '/speakers.json'))
        except (OSError, ValueError):
            sp = {}
        back = c.get('speaker_before_aes67')
        if back not in sp or is_aes67(sp[back]):
            back = next((k for k, v in sp.items() if not is_aes67(v)), None)
        if back:
            open(CFG + '/speaker', 'w').write(back)
    rc, out = aes67_helper('mode', 'airplay')
    if airplay2_installed():
        subprocess.run(['systemctl', '--user', 'enable', '--now', *A2_UNITS], capture_output=True, timeout=60)
    return 'AirPlay on' if rc == 0 else 'AirPlay on, but the PTP clock could not be handed back: ' + out


def music_paths():
    return tuple(p for l in music() for p in l.get('paths', []))


def section_url(l):
    return f"{plex()}/library/sections/{l['id']}"


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'library'


def listen_station(l):
    return '_' + l['title'].lower()


_IFACE = [0, 'lo']


def iface():
    """Network card to measure data use on: the one set in setup, else the one that reaches the internet
    (looked up once a minute, not on every reading)."""
    if C.get('iface'):
        return C['iface']
    if time.time() - _IFACE[0] > 60:
        _IFACE[0] = time.time()
        try:
            out = subprocess.run(['ip', 'route', 'get', '1.1.1.1'], capture_output=True, text=True, timeout=3).stdout
            m = re.search(r'\bdev (\S+)', out)
            _IFACE[1] = m.group(1) if m else 'lo'
        except Exception:
            _IFACE[1] = 'lo'
    return _IFACE[1]


def speakers():
    try:
        return json.load(open(CFG + '/speakers.json'))
    except (OSError, ValueError):
        return {}


def speaker_dev():
    """The picked speaker: a Bluetooth address, 'airplay:<name>', or 'web' when none is set up."""
    sp = speakers()
    try:
        return sp[open(CFG + '/speaker').read().strip()]
    except (OSError, KeyError):
        return next(iter(sp.values()), 'web')


def web_url():
    h = C['web']['host']
    if h in ('0.0.0.0', '', '::'):
        h = '127.0.0.1'
    return f"https://{h}:{C['web']['port']}/api/"
