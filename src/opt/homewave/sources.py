#!/usr/bin/python3
"""Homewave: where music comes from.

Plex is the built-in source, and its songs are known by their file, as always. A song from any other source is
known by an address of its own that never changes and holds no link or sign-in:

    homewave://SOURCE/GROUP/ITEM      SOURCE: one of sources.json; GROUP: its album or show; ITEM: the song

Playlists, saved places and the queue carry that address like any file name. Only when the player opens it does
homewave.lua ask this module for the real link ('sources.py open ADDRESS').

A kind of source is one file, source_KIND.py, next to this one, with:
    TITLE                         its name, as shown
    CAN                           what it can do, from the list below; only what has been shown to work
    FIELDS                        what connecting asks: [(key, label, secret?)]
    connect(answers)              tries them: (settings, secrets) to save; ValueError says what is wrong
    check(settings, secrets)      raises SignIn when a new sign-in is needed, any other error when out of reach
    track(settings, secrets, group, item)    {title, artist, album, duration, art, year}, whatever it knows
    stream(settings, secrets, group, item)   (link, {header: value})
and, where it makes sense:
    items(settings, secrets, group)          [(item, 'Artist - Title')] of a show or album, in playing order
    art(settings, secrets, group, item)      (type, picture), or None
    count(settings)                          what it holds, in words, for Settings
    PLACES = True                            every item keeps its place (podcasts): see places() below
    LIVE = True                              what it plays has no end (internet radio): see live_id() below

Settings are in ~/Homewave/sources.json. Secrets are apart, in ~/Homewave/secrets/ID.json, for this user only;
nothing here prints them or hands them to the web page."""
import fcntl, glob, importlib, itertools, json, os, re, sys, time, urllib.parse
sys.path.insert(0, '/opt/homewave')
import radiocfg

SCHEME = 'homewave://'
PATH = radiocfg.CFG + '/sources.json'
SECRETS = radiocfg.CFG + '/secrets'
# search: find songs; library: the account's own music; playlists: its playlists; play: songs play in the
# radio's own player, unattended; mix: the service allows its songs between those of other sources
ABILITIES = ('search', 'library', 'playlists', 'play', 'mix')


class SignIn(Exception):
    """The source needs a new sign-in."""


# ---------------------------------------------------------------- addresses

def address(source, group, item):
    return SCHEME + '/'.join(urllib.parse.quote(str(x), safe='') for x in (source, group, item))


def parts(path):
    """(source, group, item) of an address; None for a file, which is Plex's."""
    if not isinstance(path, str) or not path.startswith(SCHEME):
        return None
    p = [urllib.parse.unquote(x) for x in path[len(SCHEME):].split('/')]
    return tuple(p) if len(p) == 3 and all(p) else None


# ---------------------------------------------------------------- kinds and connected sources

def kinds():
    """The kinds of source this Homewave can connect: {kind: module}."""
    out = {}
    for f in sorted(glob.glob(os.path.dirname(os.path.abspath(__file__)) + '/source_*.py')):
        k = os.path.basename(f)[7:-3]
        try:
            out[k] = importlib.import_module('source_' + k)
        except Exception as e:  # one broken kind does not take the others along
            print(f'source {k}: {type(e).__name__}', file=sys.stderr, flush=True)
    return out


def load():
    try:
        d = json.load(open(PATH))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def secrets(sid):
    try:
        return json.load(open(f'{SECRETS}/{sid}.json'))
    except (OSError, ValueError):
        return {}


def _write(path, data):
    tmp = path + '.tmp'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _change(fn):
    """Change sources.json, one program at a time."""
    os.makedirs(SECRETS, mode=0o700, exist_ok=True)
    os.chmod(SECRETS, 0o700)
    with open(SECRETS + '/.lock', 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = load()
        r = fn(d)
        _write(PATH, d)
        return r


def add(kind, answers, name='', sid=None):
    """Connect a source, or sign in again to one (sid). Saved only when the sign-in works; returns its id."""
    m = kinds().get(kind)
    if not m:
        raise ValueError('Homewave cannot connect this kind of source')
    settings, sec = m.connect({k: str(answers.get(k) or '').strip() for k, _, _ in m.FIELDS})
    def put(d):
        i = sid
        if i:
            if d.get(i, {}).get('kind') != kind:
                raise ValueError('That source is no longer there')
        else:
            n = 1
            while (i := kind if n == 1 else f'{kind}{n}') in d:
                n += 1
        d[i] = {'kind': kind, 'name': ' '.join(str(name or '').split())[:40] or d.get(i, {}).get('name') or m.TITLE,
                'settings': settings}
        _write(f'{SECRETS}/{i}.json', sec)
        return i
    i = _change(put)
    _seen.pop(i, None)
    return i


def remove(sid):
    """Disconnect a source and forget its sign-in."""
    def drop(d):
        if sid in d:
            del d[sid]
            try:
                os.remove(f'{SECRETS}/{sid}.json')
            except OSError:
                pass
    _change(drop)
    _seen.pop(sid, None)


def _of(path):
    """What an address needs: (module, settings, secrets, group, item)."""
    p = parts(path)
    s = load().get(p[0]) if p else None
    m = kinds().get(s.get('kind')) if s else None
    if not m:
        raise LookupError('its source is not connected')
    return m, s.get('settings') or {}, secrets(p[0]), p[1], p[2]


# ---------------------------------------------------------------- songs

_info = {}


def track(path):
    """What is known of a song of another source, remembered for an hour; {} when the source does not answer."""
    c = _info.get(path)
    if not c or time.time() - c[0] > (3600 if c[1] else 60):
        try:
            m, st, sec, g, i = _of(path)
            c = (time.time(), m.track(st, sec, g, i) or {})
        except Exception:
            c = (time.time(), {})
        if len(_info) > 500:
            _info.clear()
        _info[path] = c
    return c[1]


def name_of(path):
    """The source a song comes from, as shown."""
    p = parts(path)
    if not p:
        return 'Plex'
    return (load().get(p[0]) or {}).get('name') or 'Not connected'


def stream(path):
    """The real link to play, and the headers to send along."""
    m, st, sec, g, i = _of(path)
    link, headers = m.stream(st, sec, g, i)
    if not re.match(r'https?://', link):
        raise ValueError('not a web address')
    return link, {k: v for k, v in (headers or {}).items() if not re.search(r'[\r\n]', f'{k}{v}')}


def gain(path):
    """How much to turn a song of another source up or down, when that source knows."""
    m, st, sec, g, i = _of(path)
    return m.gain_of(st, sec, g, i) if hasattr(m, 'gain_of') else 0.0


def art(path):
    m, st, sec, g, i = _of(path)
    return m.art(st, sec, g, i) if hasattr(m, 'art') else None


def book(key):
    """A show to play as a whole, like an audiobook: its list as the player keeps them. KEY is SOURCE~GROUP.
    Items heard to the end are left out, unless that is all there is."""
    sid, group = key.split('~', 1)
    m, st, sec, g, _ = _of(address(sid, group, '-'))
    rows = [(address(sid, g, i), t) for i, t in m.items(st, sec, g)]
    seen = places()
    rows = [x for x in rows if not (seen.get(x[0]) or {}).get('done')] or rows
    return {'files': [p for p, _ in rows], 'titles': dict(rows), 'rk': {}}


# ---------------------------------------------------------------- mixed stations and lists

ENTRY = 'source:'  # in a station: source:SOURCE~GROUP, a show whose items play between the songs
EVERY = (3, 5, 10, 20)  # songs between two of them
RADIO = ENTRY + 'radio~'  # in a station: source:radio~ID, an internet radio station that plays between the songs, until Next


def breaks(eps, radios):
    """What comes between the songs: an episode and a radio station in turn. Radio has no end, so each keeps coming back."""
    eps, radios = iter(eps), itertools.cycle(radios)
    while True:
        e, r = next(eps, None), next(radios, None)
        if not e and not r:
            return
        yield from (x for x in (e, r) if x)
LISTS = radiocfg.CFG + '/lists'  # saved lists with songs of several sources, which Plex could not keep


def items_of(shows):
    """({address: title}, [shows that are gone]) of these shows, taking turns; what was heard is left out."""
    rows, gone, seen = [], [], places()
    for k in shows:
        try:
            d = book(k)
            rows.append([(p, d['titles'][p]) for p in d['files'] if not (seen.get(p) or {}).get('done')])
        except Exception:
            gone.append(k)
    return dict(x for turn in itertools.zip_longest(*rows) for x in turn if x), gone


def mix(songs, items, every, albums=False):
    """One item after every so many songs; with ALBUMS only where an album ends."""
    if not songs:
        return list(items)  # these must have an end
    out, rest, n = [], iter(items), 0
    for i, f in enumerate(songs):
        if n >= every and not (albums and os.path.dirname(f) == os.path.dirname(songs[i - 1])):
            x = next(rest, None)
            if x:
                out.append(x)
                n = 0
        out.append(f)
        n += 1
    x = next(rest, None) if n >= every or len(out) == len(songs) else None
    return out + [x] if x else out


def list_path(i):
    """The file of a saved list, for the id in its station's entry (hw-...); None for a Plex playlist."""
    return f'{LISTS}/{i}.json' if re.fullmatch(r'hw-[0-9a-f]{12}', str(i)) else None


def list_keep(files, titles, rk):
    i = 'hw-' + os.urandom(6).hex()
    os.makedirs(LISTS, exist_ok=True)
    _write(list_path(i), {'files': files, 'titles': titles, 'rk': rk})
    return i


# ---------------------------------------------------------------- live: internet radio

LIVE = 'live:'  # a station that plays one live stream: ['live:ID'], with ID from source_radio.py
TRY = '_radio'  # the station a live stream plays as before it is added


def live_id(spec):
    """Which live stream a station plays, or None."""
    return spec[0][len(LIVE):] if isinstance(spec, list) and len(spec) == 1 and str(spec[0]).startswith(LIVE) else None


def live_address(gid):
    return address('radio', gid, 'live')


_cased = [0, {}]


def live_names():
    """{name: Name}: the names of internet radio stations as they write them themselves."""
    try:
        m = os.stat(PATH).st_mtime
        if m != _cased[0]:
            st = ((load().get('radio') or {}).get('settings') or {}).get('stations') or {}
            _cased[:] = [m, {s['name'].lower(): s['name'] for s in st.values()}]
    except (OSError, KeyError, AttributeError):
        return {}
    return _cased[1]


def live(path):
    """Is this the address of a live stream?"""
    return (parts(path) or ('',))[0] == 'radio'


def web_address(text):
    """A website's address as a station, feed or stream gives it, when it can be linked to; else ''."""
    t = str(text or '').strip()
    if re.match(r'www\.[\w-]+\.', t, re.I):
        t = 'http://' + t
    if len(t) > 300 or not re.match(r'https?://', t, re.I) or re.search(r'[\s"\'<>`\\\x00-\x1f]', t):
        return ''
    try:
        u = urllib.parse.urlsplit(t)
        host, _ = u.hostname or '', u.port
    except ValueError:
        return ''
    # a name on the internet, not a number, a machine at home or the sound itself
    if '@' in u.netloc or not re.fullmatch(r'([\w-]+\.)+[^\W\d_][\w-]+', host) or host.endswith(('.local', '.lan', '.home', '.internal', '.localdomain')):
        return ''
    return '' if re.search(r'\.(mp3|aac|ogg|m3u8?|pls|xspf)$', u.path, re.I) else t


def site(path, said=''):
    """The website of the station or podcast being played: {url, name}, or None. said is what the stream itself gives."""
    url = ''
    try:
        m, st, _, g, _ = _of(path)
        url = web_address(m.site(st, g)) if hasattr(m, 'site') else ''
    except Exception:
        pass
    if not url:  # some servers give the address of their software instead
        url = web_address(said)
        if re.search(r'//(www\.)?(icecast\.org|shoutcast\.com|example\.\w+|localhost)\b', url, re.I):
            url = ''
    return {'url': url, 'name': re.sub(r'^www\.', '', urllib.parse.urlsplit(url).hostname)} if url else None


def live_used(tried=False):
    """The live streams that stations play; with tried, also the one that is only being tried."""
    try:
        st = json.load(open(radiocfg.CFG + '/stations.json'))
    except (OSError, ValueError):
        return set()
    return {live_id(v) for k, v in st.items() if tried or k != TRY} - {None}


def live_mixed():
    """The live streams that play between the songs of a station."""
    try:
        st = json.load(open(radiocfg.CFG + '/stations.json'))
    except (OSError, ValueError):
        return set()
    return {x[len(RADIO):] for v in st.values() if isinstance(v, list) for x in v if str(x).startswith(RADIO)}


def on_air(text):
    """(artist, title) from what a station says it plays; ('', '') when that is nothing useful."""
    t = str(text or '').strip()
    m = re.match(r'(.*?)\s*-?\s*text="([^"]*)"', t)  # some put a whole record of the song in it
    if m:
        t = f'{m.group(1)} - {m.group(2)}' if m.group(1) else m.group(2)
    t = ' '.join(t.split()).strip(' -')
    if len(t) < 3 or re.search(r'https?://|^[\W\d_]*$|\badvert|^(unknown|untitled|no (title|metadata|name))', t, re.I):
        return '', ''
    a, dash, b = t.partition(' - ')
    return (a.strip(), b.strip()[:200]) if dash and a.strip() and b.strip() else ('', t[:200])


# ---------------------------------------------------------------- places: how far each item was played

PLACE = radiocfg.CFG + '/places.json'


def places():
    """{address: {pos, dur, ts, done}} for the sources whose items keep their place."""
    try:
        d = json.load(open(PLACE))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _places(fn):
    with open(PLACE + '.lock', 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = places()
        fn(d)
        if len(d) > 5000:
            d = dict(sorted(d.items(), key=lambda x: x[1].get('ts', 0))[-5000:])
        _write(PLACE, d)


def keeps_place(path):
    try:
        return bool(getattr(_of(path)[0], 'PLACES', False))
    except LookupError:
        return False


def place(path, pos, dur):
    """Note how far an item was played. Near its end it counts as heard."""
    left = (dur or 0) - pos
    _places(lambda d: d.__setitem__(path, {'pos': round(pos, 1), 'dur': round(dur or 0), 'ts': time.time(),
                                           'done': bool(dur) and left < min(60, dur * .05)}))


def mark(path, done):
    """Mark an item as heard, or as not played."""
    _places(lambda d: d.__setitem__(path, dict(d.get(path) or {'dur': 0}, pos=0, ts=time.time(), done=True)) if done else d.pop(path, None))


def forget_places(prefix):
    _places(lambda d: [d.pop(k) for k in list(d) if k.startswith(prefix)])


def start_at(path):
    """Where an item starts: at its place, a moment back to pick up the thread."""
    s = places().get(path) or {}
    return max(0, s['pos'] - 3) if not s.get('done') and s.get('pos', 0) > 15 else 0


# ---------------------------------------------------------------- for the web page

_seen = {}  # source -> (when, state)


def _state(sid, test):
    c = _seen.get(sid)
    if not c or time.time() - c[0] > 60:
        try:
            test()
            st = 'connected'
        except SignIn:
            st = 'signin'
        except Exception:
            st = 'unreachable'
        c = _seen[sid] = (time.time(), st)
    return c[1]


def _plex_test():
    import urllib.error, urllib.request
    if not radiocfg.token():
        raise SignIn
    try:
        urllib.request.urlopen(f'{radiocfg.plex()}/library/sections?X-Plex-Token={radiocfg.token()}', timeout=4).read()
    except urllib.error.HTTPError as e:
        raise SignIn if e.code == 401 else OSError


_who = {}  # sign-in -> (when, name)


def account(token, client):
    """The name of the Plex account a sign-in belongs to, for Settings; '' when Plex does not say. Never its email address."""
    import hashlib, urllib.request
    k = hashlib.sha256((token or '').encode()).hexdigest()
    c = _who.get(k)
    if token and (not c or time.time() - c[0] > (86400 if c[1] else 3600)):
        try:
            r = urllib.request.Request(os.environ.get('RADIO_PLEXTV', 'https://plex.tv') + '/api/v2/user',
                                       headers={'Accept': 'application/json', 'X-Plex-Token': token, 'X-Plex-Product': 'Homewave', 'X-Plex-Client-Identifier': client or 'homewave'})
            d = json.load(urllib.request.urlopen(r, timeout=5))
            n = next((str(d[x]) for x in ('friendlyName', 'title', 'username') if d.get(x) and '@' not in str(d[x])), '')
        except Exception:
            n = c[1] if c else ''
        c = _who[k] = (time.time(), n[:40])
    return c[1] if c else ''


def listing():
    """Every source with its state, and the kinds that can be added. Never a setting, link or sign-in."""
    out = [{'id': 'plex', 'kind': 'plex', 'name': 'Plex', 'builtin': True, 'can': list(ABILITIES),
            'state': _state('plex', _plex_test), 'libraries': len(radiocfg.fresh().get('libraries') or []), 'account': account(radiocfg.token(), radiocfg.fresh().get('client_id'))}]
    ks = kinds()
    for sid, s in load().items():
        m = ks.get(s.get('kind'))
        out.append({'id': sid, 'kind': s.get('kind'), 'name': s.get('name'), 'builtin': False,
                    'can': [a for a in ABILITIES if m and a in m.CAN],
                    'count': m.count(s.get('settings') or {}) if m and hasattr(m, 'count') else '',
                    'account': account(secrets(sid).get('account'), radiocfg.fresh().get('remote_client_id')),
                    'state': _state(sid, lambda: m.check(s.get('settings') or {}, secrets(sid))) if m else 'unsupported'})
    for k, m in ks.items():  # needs no sign-in: it is there from the start
        if not m.FIELDS and not hasattr(m, 'STEPS') and not any(x['kind'] == k for x in out):
            out.append({'id': k, 'kind': k, 'name': m.TITLE, 'builtin': False, 'can': [a for a in ABILITIES if a in m.CAN],
                        'count': m.count({}) if hasattr(m, 'count') else '', 'state': 'ready'})
    import folders
    tops = len(folders.roots())
    n = sum(x['n'] for x in folders.listing(600) if '/' not in x['rel']) if tops else 0
    out.append({'id': 'folders', 'kind': 'folders', 'name': 'Local Folders', 'builtin': True, 'can': ['search', 'library', 'play', 'mix'],
                'count': f"{tops} folder{'' if tops == 1 else 's'}" + (f" \u00b7 {n:,} song{'' if n == 1 else 's'}" if tops else ''),
                'state': 'ready' if n or not tops else 'unreachable'})
    out.sort(key=lambda x: str(x['name'] or '').lower())
    return {'sources': out, 'kinds': [{'kind': k, 'title': m.TITLE, 'can': [a for a in ABILITIES if a in m.CAN],
                                       'fields': [{'key': a, 'label': b, 'secret': bool(c)} for a, b, c in m.FIELDS]}
                                      for k, m in ks.items() if m.FIELDS]}


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != 'open':
        sys.exit('usage: sources.py open ADDRESS')
    try:
        link, headers = stream(sys.argv[2])
    except Exception as e:  # the kind of error only: its text could hold the link
        print(f"could not open {sys.argv[2]}: {e if isinstance(e, LookupError) else type(e).__name__}", file=sys.stderr, flush=True)
        sys.exit(1)
    print(json.dumps({'link': link, 'start': start_at(sys.argv[2]), 'headers': [f'{k}: {v}' for k, v in headers.items()]}))
