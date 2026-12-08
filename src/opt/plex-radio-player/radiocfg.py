"""Shared settings for Plex Radio Player.

Everything that depends on the server it runs on lives in
~/Plex-Radio/config.json, written by plex-radio-setup. This module reads it
and fills in safe defaults, so the other scripts never hardcode a setup.
"""
import json, os, re, subprocess, time

HOME = os.path.expanduser('~')
APP = os.path.dirname(os.path.realpath(__file__))   # the program (/opt/plex-radio-player)
CFG = HOME + '/Plex-Radio'                          # this user's settings, stations and track lists
SYSD = HOME + '/.config/systemd/user'               # only the generated schedule timer goes here
PATH = CFG + '/config.json'

DEFAULTS = {
    'plex_url': 'http://localhost:32400',
    # Each source: {"type": "section" or "playlist", "id": "8", "title": "Music",
    #               "role": "grouped" or "separate", "paths": ["/media/Music/"]}
    # grouped: mixed into the stations and search; separate: its own tab, album by album, resuming
    'libraries': [],
    'web': {'host': '0.0.0.0', 'port': 7682, 'terminal_port': 7681},
    'iface': '',
    'schedule': [],
    'pinned': ['all music', 'favourites'],
    'min_tracks': 30,
    # night mode: low shelf on the speakers during these windows [[from, to], ...]
    'night': {'windows': [['22:00', '08:00']], 'gain': -6, 'freq': 150},
}


# older configs used music/listen
ROLES = {'music': 'grouped', 'radio': 'grouped', 'listen': 'separate', 'resumable': 'separate'}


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
    n = out['night']
    if 'start' in n or 'end' in n:  # older configs: one window in whole hours
        if 'windows' not in c.get('night', {}):
            n['windows'] = [[f"{int(n.get('start', 22)):02d}:00", f"{int(n.get('end', 8)):02d}:00"]]
        n.pop('start', None)
        n.pop('end', None)
    return out


def save(c):
    os.makedirs(CFG, exist_ok=True)
    json.dump(c, open(PATH + '.tmp', 'w'), indent=2)
    os.replace(PATH + '.tmp', PATH)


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


_mt = [None]


def fresh():
    """C, re-read when config.json has changed (the web page and setup both edit it)."""
    try:
        m = os.path.getmtime(PATH)
    except OSError:
        m = None
    if m != _mt[0]:
        _mt[0] = m
        new = load()
        C.update(new)  # in place, without a moment where keys are missing (other threads read C)
        for k in [k for k in C if k not in new]:
            del C[k]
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
    """Write this user's plex-radio-schedule.timer for these [[time, station]] entries and (re)enable it."""
    times = sorted({hm(t) for t, _ in sched})
    cal = '\n'.join(f"OnCalendar=*-*-* {hhmm(t)}:00" for t in times)
    os.makedirs(SYSD, exist_ok=True)
    open(SYSD + '/plex-radio-schedule.timer', 'w').write(f"""[Unit]
Description=Plex Radio Player: schedule

[Timer]
Unit=plex-radio-schedule.service
{cal}
OnBootSec=1min

[Install]
WantedBy=timers.target
""")
    run = lambda *a: subprocess.run(['systemctl', '--user', *a], capture_output=True)
    try:
        run('daemon-reload')
        if times:
            run('enable', '--now', 'plex-radio-schedule.timer')
            run('restart', 'plex-radio-schedule.timer')
        else:
            run('disable', '--now', 'plex-radio-schedule.timer')
    except OSError:
        pass


# ---------------------------------------------------------------- speakers
# A speaker in speakers.json is a Bluetooth address, or "airplay:<key>" for an AirPlay speaker
# that PipeWire found on the network (its raop sink).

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


def airplay_sinks():
    """AirPlay speakers PipeWire has found: [{'sink', 'name', 'key'}]."""
    try:
        out = subprocess.run(['pactl', '-f', 'json', 'list', 'sinks'], capture_output=True, text=True, timeout=5).stdout
        sinks = json.loads(out or '[]')
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    res = []
    for s in sinks:
        n = s.get('name') or ''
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
    password, 403 refused), or None when it could not be asked. The result is saved for the web page."""
    import socket, random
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
        return {403: 'refused: needs Apple pairing', 401: 'refused: wants a password'}.get(status, f'refused ({status})')
    if status == 403:
        return 'refused the radio: it needs Apple pairing, which PipeWire on this server cannot do yet'
    if status == 401:
        return 'refused the radio: it asks for a password'
    if status and status != 200:
        return f'refused the radio (answer {status})'
    return ''


def is_airplay(dev):
    return str(dev).startswith('airplay:')


def speaker_up(dev):
    """Is this speaker there to play on: the browser always, AirPlay when found, Bluetooth when connected."""
    if dev == 'web' or os.path.exists(CFG + '/listen'):
        return True
    if is_airplay(dev):
        return airplay_sink(dev[8:]) is not None
    try:
        r = subprocess.run(['bluetoothctl', 'info', dev], capture_output=True, text=True, timeout=5)
        return 'Connected: yes' in r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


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


def speaker_dev():
    """The picked speaker: a Bluetooth address, 'airplay:<name>', or 'web' when none is set up."""
    try:
        sp = json.load(open(CFG + '/speakers.json'))
    except (OSError, ValueError):
        sp = {}
    try:
        return sp[open(CFG + '/speaker').read().strip()]
    except (OSError, KeyError):
        return next(iter(sp.values()), 'web')


def web_url():
    h = C['web']['host']
    if h in ('0.0.0.0', '', '::'):
        h = '127.0.0.1'
    return f"https://{h}:{C['web']['port']}/api/"
