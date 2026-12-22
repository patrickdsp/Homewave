#!/usr/bin/python3
"""Back up and restore the settings: stations and groups, schedule, playback, speakers, podcasts, internet radio and colours.

A backup holds only what is listed here, so it never holds the Plex token, a password or a sign-in, nor what
belongs to one server: its address, network, libraries and Plex playlists. Podcast addresses that carry a
personal key are left out too. What a backup says is checked before any of it is used.

    backup.py restore     pick a backup from ~/Homewave/backups in the terminal
"""
import json, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, '/opt/homewave')
import radiocfg, sources
import pinlock

CFG = radiocfg.CFG
DIR = CFG + '/backups'
UNDO = DIR + '/before-restore.json'
LIMIT = 8 << 20
DJS = ('off', 'stretch', 'freeze', 'gemini', 'contempo', 'groupie', 'twofer')
PRIVATE = re.compile(r'auth|token|key|secret|sig|pass|user|uid|mail|access|member', re.I)
DEV = re.compile(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}|aes67|(?:airplay|line):[^\x00-\x1f"\\\[\]]{1,200}')


def _text(v, n=200):
    return isinstance(v, str) and 0 < len(v) <= n and not re.search(r'[\x00-\x1f\x7f]', v)


def _number(lo, hi):
    return lambda v: type(v) in (int, float) and lo <= v <= hi


def _yes_no(v):
    return isinstance(v, bool)


def _texts(v):
    return isinstance(v, list) and all(_text(x) for x in v)


def _time(v):
    try:
        radiocfg.hm(v)
        return isinstance(v, str)
    except (ValueError, TypeError, AttributeError):
        return False


def _night(v):
    return isinstance(v, dict) and set(v) <= {'windows', 'gain', 'freq'} and _number(-24, 0)(v.get('gain', 0)) \
        and _number(40, 500)(v.get('freq', 150)) and isinstance(v.get('windows', []), list) \
        and all(isinstance(w, list) and len(w) == 2 and all(map(_time, w)) for w in v.get('windows', []))


# the settings in config.json that go into a backup, and what each may be
KEEP = {
    'schedule': lambda v: isinstance(v, list) and all(isinstance(x, list) and len(x) == 2 and _time(x[0]) and _text(x[1]) for x in v),
    'groups': lambda v: isinstance(v, list) and len(v) < 100 and all(x is None or x == '' or _text(x, 30) for x in v),
    'st_groups': lambda v: isinstance(v, dict) and all(_text(k) and type(x) is int and 0 <= x < 100 for k, x in v.items()),
    'pinned': _texts,
    'playlist_stations': lambda v: isinstance(v, list) and all(str(x).isdigit() for x in v),
    'min_tracks': _number(0, 100000),
    'crossfade': _number(1, 12), 'crossfade_on': _yes_no,
    'spot_days': _number(1, 9999), 'spot_forget': _yes_no,
    'voice_answers': _yes_no, 'voice_where': lambda v: v in ('speaker', 'device'), 'voice': lambda v: _text(v, 60), 'plex_plays': _yes_no, 'plex_plays_pct': _number(1, 100),
    'night': _night,
    'dj': lambda v: v in DJS,
    'colours': lambda v: v in ('default', 'user'),
}


def _read(path, empty):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return empty


def _write(path, text):
    with open(os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        f.write(text)
    os.replace(path + '.tmp', path)


def private(url):
    """Whether a feed's address carries somebody's own key, as those of paid podcasts do."""
    u = urllib.parse.urlsplit(url)
    return '@' in u.netloc or any(PRIVATE.search(k) for k, _ in urllib.parse.parse_qsl(u.query, keep_blank_values=True))


def _shows():
    return ((sources.load().get('podcasts') or {}).get('settings') or {}).get('shows') or {}


def _radio():
    return ((sources.load().get('radio') or {}).get('settings') or {}).get('stations') or {}


def make(every=False):
    """The settings as they are now. every: for the undo copy, which stays on this server: no podcast left out."""
    c = radiocfg.load()
    stations = _read(CFG + '/stations.json', {})
    ids = [p[7:] if p.startswith('source:') else p.split(':', 1)[-1] for spec in stations.values() for p in spec if isinstance(p, str)]
    lists = {i: _read(sources.list_path(i), None) for i in ids if sources.list_path(i)}
    shows = [{k: s.get(k) or '' for k in ('url', 'title', 'art')} for s in _shows().values()]
    out = {
        'homewave-settings': 1,
        'made': time.strftime('%Y-%m-%d %H:%M'),
        'libraries': {str(l['id']): l['title'] for l in c['libraries']},
        'config': {k: c[k] for k in KEEP if k in c and KEEP[k](c[k])},
        'stations': stations,
        'station-opts': _read(CFG + '/station-opts.json', {}),
        'stations-generated': _read(CFG + '/stations-generated.json', {}),
        'lists': {k: v for k, v in lists.items() if v},
        'speakers': _read(CFG + '/speakers.json', {}),
        'podcasts': [s for s in shows if every or not private(s['url'])],
        'radio': _radio(),
        'left_out': 0 if every else sum(private(s['url']) for s in shows),
    }
    try:
        out['colours'] = open(CFG + '/colours-user.css', encoding='utf-8').read()
    except (OSError, UnicodeDecodeError):
        pass
    return out


def text(d):
    return json.dumps(d, indent=1, ensure_ascii=False)


def keep():
    """Save a backup on the server itself; the newest ten stay. Returns its path."""
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    path = f"{DIR}/homewave-settings-{time.strftime('%Y-%m-%d-%H%M%S')}.json"
    _write(path, text(make()))
    for old in saved()[10:]:
        os.remove(old)
    return path


def saved():
    """The backups kept on the server, newest first."""
    try:
        return [f'{DIR}/{f}' for f in sorted(os.listdir(DIR), reverse=True) if re.fullmatch(r'homewave-settings-[\d-]+\.json', f)]
    except OSError:
        return []


def load(raw):
    """A backup's text, checked. Only what is known here is taken from it; ValueError says what is wrong."""
    try:
        d = json.loads(raw)
    except ValueError:
        raise ValueError('This is not a Homewave backup')
    if not isinstance(d, dict) or 'homewave-settings' not in d:
        raise ValueError('This is not a Homewave backup')
    if d['homewave-settings'] != 1:
        raise ValueError('This backup is from a newer Homewave: update first')
    bad = ValueError('This backup is damaged')
    conf, st, opts, gen, sp, pods, lists, libs = (d.get(k, e) for k, e in (
        ('config', {}), ('stations', None), ('station-opts', {}), ('stations-generated', {}), ('speakers', {}), ('podcasts', []),
        ('lists', {}), ('libraries', {})))
    if not all(isinstance(x, dict) for x in (conf, st, opts, gen, sp, lists, libs)) or not isinstance(pods, list) or not st:
        raise bad
    for x in (st, gen):
        if not all(_text(k) and _texts(v) for k, v in x.items()):
            raise bad
    if not all(k not in KEEP or KEEP[k](v) for k, v in conf.items()):
        raise bad
    for o in opts.values():
        if not isinstance(o, dict) or not _texts(o.get('libs') or []) \
                or not all(isinstance(v, (bool, int, float)) or v is None or _text(v) or _texts(v) for v in o.values()):
            raise bad
    if not all(_text(k, 24) and not re.search(r'["\\\[\]]', k) and isinstance(v, str) and DEV.fullmatch(v) for k, v in sp.items()):
        raise bad
    shows = []
    for s in pods:
        if not isinstance(s, dict) or not _text(s.get('url'), 2000) or not re.match(r'https?://[^/]', s['url']):
            raise bad
        art = s.get('art') if _text(s.get('art'), 2000) and re.match(r'https?://', s['art']) else ''
        shows.append({'url': s['url'], 'title': str(s.get('title') or '')[:300], 'art': art})
    for i, v in lists.items():
        if not sources.list_path(i) or not isinstance(v, dict) or not _texts_long(v.get('files')) \
                or not all(isinstance(v.get(k, {}), dict) for k in ('titles', 'rk')):
            raise bad
    radio = d.get('radio') or {}
    if not isinstance(radio, dict):
        raise bad
    for i, s in radio.items():
        if not re.fullmatch(r'[0-9a-f]{10}', i) or not isinstance(s, dict) or not all(_text(s.get(k), 2000) for k in ('url', 'name', 'uuid')) \
                or not re.match(r'https?://[^/]', s['url']) \
                or not all(v is None or isinstance(v, (int, float)) or isinstance(v, str) and len(v) <= 2000 for v in s.values()):
            raise bad
    css = d.get('colours')
    if css is not None and (not isinstance(css, str) or len(css) > 500000):
        raise bad
    return {'made': d['made'] if _text(d.get('made'), 20) else '', 'config': {k: v for k, v in conf.items() if k in KEEP},
            'stations': st, 'station-opts': opts, 'stations-generated': gen, 'speakers': sp, 'podcasts': shows, 'radio': radio,
            'lists': lists, 'libraries': libs, 'colours': css}


def _texts_long(v):
    return isinstance(v, list) and all(_text(x, 4096) for x in v)


def look(d):
    """What a backup holds, for the page to show before it is restored."""
    now = _read(CFG + '/stations.json', {})
    own = lambda x: {k for k in x if not k.startswith('_')}
    return {'made': d['made'], 'stations': len(own(d['stations'])), 'speakers': len(d['speakers']), 'podcasts': len(d['podcasts']),
            'gone': sorted(radiocfg.title(radiocfg.st_name(k)) for k in own(now) - own(d['stations']))}


def restore(d, exact=False):
    """Put the settings of a checked backup in place. Speakers and podcasts that were added since are kept, unless
    exact (undoing a restore). A copy of the settings as they were is kept first, for Undo."""
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    if not exact:
        _write(UNDO, text(make(True)))
    st, c = d['stations'], radiocfg.load()
    # libraries have other numbers on another Plex server: they are found again by name
    here = {l['title'].lower(): str(l['id']) for l in c['libraries']}
    ids = {str(l['id']) for l in c['libraries']}
    lib = {i: here.get(str(t).lower()) or (i if i in ids and not d['libraries'] else None) for i, t in d['libraries'].items()}
    opts = {}
    for k, o in d['station-opts'].items():
        if k in st:
            o = dict(o)
            if o.get('libs'):
                o['libs'] = [lib[x] for x in o['libs'] if lib.get(x)]
            opts[k] = o
    for i, v in d['lists'].items():
        os.makedirs(sources.LISTS, exist_ok=True)
        _write(sources.list_path(i), json.dumps(v, ensure_ascii=False))
    for name, v in (('stations', st), ('station-opts', opts), ('stations-generated', d['stations-generated'])):
        _write(f'{CFG}/{name}.json', json.dumps(v, indent=1, ensure_ascii=False))
    if d['colours']:
        _write(CFG + '/colours-user.css', d['colours'])
    for k in KEEP:
        if k in d['config']:
            c[k] = d['config'][k]
        elif k in c:
            del c[k]
    c['schedule'] = [x for x in c.get('schedule') or [] if x[1] == 'off' or x[1] in st]
    c['st_groups'] = {k: v for k, v in (c.get('st_groups') or {}).items() if k in st}
    if c.get('colours') == 'user' and not os.path.exists(CFG + '/colours-user.css'):
        c['colours'] = 'default'
    radiocfg.save(c)
    radiocfg.fresh()

    def put(all_):
        s = all_.setdefault('podcasts', {'kind': 'podcasts', 'name': 'Podcasts', 'settings': {}})
        old = s.setdefault('settings', {}).get('shows') or {}
        new = {sources.kinds()['podcasts']._id(x['url'], 10): x for x in d['podcasts']}
        s['settings']['shows'] = new if exact else {**new, **old}
    if d['podcasts'] or exact and _shows():
        sources._change(put)
    if d['radio'] or exact and _radio():
        sources.kinds()['radio'].put_all(d['radio'], exact)


def speakers(d, exact=False):
    """The speaker list after a restore: the backup's names and order, then speakers added since."""
    out = dict(d['speakers'])
    if not exact:
        for k, v in _read(CFG + '/speakers.json', {}).items():
            if v not in out.values():
                n, i = k, 2
                while n in out:
                    n, i = f'{k[:20]} ({i})', i + 1
                out[n] = v
    return out


def pick():
    """homewave's Settings in the terminal: choose a backup kept on this server."""
    fs = saved()
    if not fs:
        print('\nNo backups here yet. Back up first, or put a backup file in ' + DIR)
        return
    print('\nBackups on this server:\n')
    for i, f in enumerate(fs, 1):
        print(f'  {i}  {os.path.basename(f)}')
    n = input('\nRestore which one? (number, Enter to leave) ').strip()
    if not n.isdigit() or not 1 <= int(n) <= len(fs):
        return
    raw = open(fs[int(n) - 1]).read()
    s = look(load(raw))
    print(f"\n{s['made']}: {s['stations']} stations, {s['speakers']} speakers, {s['podcasts']} podcasts.")
    if s['gone']:
        print('Stations made since then go away: ' + ', '.join(s['gone']))
    if input('Stations, groups, schedule and playback go back to this backup, and the radio restarts. Go on? [y/N] ').strip().lower() != 'y':
        return
    r = urllib.request.Request(radiocfg.web_url() + 'restore', raw.encode(), {'Content-Type': 'application/json', 'X-Homewave-Key': pinlock.local_key()}, method='POST')
    import ssl
    print(json.loads(urllib.request.urlopen(r, timeout=120, context=ssl._create_unverified_context()).read())['status'])


if __name__ == '__main__' and sys.argv[1:2] == ['restore']:
    try:
        pick()
    except (OSError, ValueError) as e:
        print(f'That did not work: {e}')
