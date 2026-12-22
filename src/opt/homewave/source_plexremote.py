"""A Plex server somewhere else, as a source: your own in another place, or one that is shared with you.

The Plex this Homewave runs next to is built in; its songs are files on this server. Songs of another Plex are streamed, so
they have an address of Homewave's own (sources.py): homewave://SOURCE/ALBUM/SONG, each by its number at that Plex.

Signing in happens at plex.tv: Homewave asks for a code, the user approves it there, and Homewave never sees a password.
What Plex gives in return stays in ~/Homewave/secrets, for this user only. A server is reached the way plex.tv says it can be:
near, over the internet, or through Plex's relay, and always encrypted unless it is on the home network.

The songs of the chosen libraries are kept in a list (cache/remote-SOURCE.json), read in the background, so search,
artists, stations and voice control are as quick as with your own."""
import ipaddress, json, os, re, secrets as _secrets, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, uuid
import xml.etree.ElementTree as ET
sys.path.insert(0, '/opt/homewave')
import radiocfg, sources

TITLE = 'Plex server'
CAN = ('search', 'library', 'play', 'mix')
FIELDS = []  # connected in steps, see below, and not with a form
STEPS = True
KIND = 'plexremote'
PLEXTV = os.environ.get('RADIO_PLEXTV', 'https://plex.tv')  # another one only for testing


def _index(sid):
    return f'{radiocfg.CFG}/cache/remote-{sid}.json'


def _headers(token='', accept='application/json'):
    c = radiocfg.fresh()  # another device to Plex than the one the built-in Plex was signed in with, so that stays as it is
    if not c.get('remote_client_id'):
        c = radiocfg.load()
        c['remote_client_id'] = str(uuid.uuid4())
        radiocfg.save(c)
        radiocfg.fresh()
    h = {'Accept': accept, 'X-Plex-Product': 'Homewave', 'X-Plex-Client-Identifier': c['remote_client_id']}
    return dict(h, **{'X-Plex-Token': token}) if token else h


def _tv(method, path, token='', data=None):
    r = urllib.request.Request(PLEXTV + path, urllib.parse.urlencode(data).encode() if data is not None else None, _headers(token), method=method)
    return json.load(urllib.request.urlopen(r, timeout=15))


# ---------------------------------------------------------------- signing in, step by step

_open = {}  # number -> {when, pin, token, servers}: sign-ins under way, gone after a quarter of an hour
_lock = threading.Lock()


def _signing(n):
    with _lock:
        for k in [k for k, v in _open.items() if time.time() - v['when'] > 900]:
            del _open[k]
        if n not in _open:
            raise ValueError('This sign-in has expired. Start again')
        return _open[n]


def sign_in():
    """Ask plex.tv for a code. {sign: the number of this sign-in, url: the page where it is approved}"""
    pin = _tv('POST', '/api/v2/pins', data={'strong': 'true'})
    n = _secrets.token_urlsafe(12)
    with _lock:
        _open[n] = {'when': time.time(), 'pin': pin, 'token': '', 'servers': []}
    return {'sign': n, 'url': 'https://app.plex.tv/auth#?' + urllib.parse.urlencode(
        {'clientID': _headers()['X-Plex-Client-Identifier'], 'code': pin['code'], 'context[device][product]': 'Homewave'})}


def servers(n):
    """After it was approved: [{i, name, owned, by}]; None while it was not. Without this server itself and those connected already."""
    s = _signing(n)
    if not s['token']:
        d = _tv('GET', f"/api/v2/pins/{s['pin']['id']}?code={urllib.parse.quote(s['pin']['code'])}")
        if not d.get('authToken'):
            return None
        s['token'] = d['authToken']
    if not s['servers']:
        here = {x['settings'].get('machine') for x in sources.load().values() if x.get('kind') == KIND} | {_own()}
        s['servers'] = [r for r in _resources(s['token']) if r['machine'] not in here]
    return [{'i': i, 'name': r['name'], 'owned': r['owned'], 'by': r['by']} for i, r in enumerate(s['servers'])]


def _own():
    """The Plex that is built in: it is not a remote one."""
    try:
        return ET.fromstring(urllib.request.urlopen(f'{radiocfg.plex()}/identity', timeout=5).read()).get('machineIdentifier')
    except Exception:
        return None


def _resources(token):
    out = []
    for r in _tv('GET', '/api/v2/resources?includeHttps=1&includeRelay=1', token):
        if 'server' in str(r.get('provides') or '').split(',') and r.get('accessToken'):
            out.append({'name': str(r.get('name') or 'Plex')[:40], 'machine': r.get('clientIdentifier'), 'owned': bool(r.get('owned')), 'by': r.get('sourceTitle') or '',
                        'token': r['accessToken'], 'ways': _ways(r.get('connections') or [])})
    return sorted(out, key=lambda r: (not r['owned'], r['name'].lower()))


def _ways(cs):
    """The addresses to try, the nearest first. Unencrypted only within a home network."""
    def ok(c):
        u = urllib.parse.urlsplit(str(c.get('uri') or ''))
        if u.scheme == 'https':
            return True
        try:
            return u.scheme == 'http' and bool(c.get('local')) and ipaddress.ip_address(u.hostname).is_private
        except ValueError:
            return False
    return [c['uri'].rstrip('/') for c in sorted(filter(ok, cs), key=lambda c: (bool(c.get('relay')), not c.get('local'), not c['uri'].startswith('https')))][:12]


def _reach(ways, token, machine):
    """The first address where this server answers, or None. All are tried at once: some never answer."""
    good, done = [None] * len(ways), threading.Semaphore(0)

    def test(i, w):
        try:
            r = urllib.request.Request(w + '/identity', headers=_headers(token, 'application/xml'))
            good[i] = ET.fromstring(urllib.request.urlopen(r, timeout=8).read()).get('machineIdentifier') == machine
        except Exception:
            good[i] = False
        done.release()
    for i, w in enumerate(ways):
        threading.Thread(target=test, args=(i, w), daemon=True).start()
    for _ in ways:
        done.acquire()
        first = next((i for i, g in enumerate(good) if g is not False), None)
        if first is not None and good[first]:
            return ways[first]
    return next((ways[i] for i, g in enumerate(good) if g), None)


def libraries(n, i):
    """The music libraries of the server that was picked: [{id, title}]."""
    s = _signing(n)
    try:
        r = s['servers'][int(i)]
    except (ValueError, IndexError):
        raise ValueError('That server is not in the list any more')
    r['uri'] = _reach(r['ways'], r['token'], r['machine'])
    if not r['uri']:
        raise ValueError(f"{r['name']} cannot be reached from here")
    r['libs'] = [{'id': d.get('key'), 'title': d.get('title') or 'Music'} for d in _get(r['uri'], r['token'], '/library/sections') if d.get('type') == 'artist']
    return r['libs']


def connect_to(n, i, libs):
    """Keep it: the server and these of its libraries. The id of the new source."""
    s = _signing(n)
    r = s['servers'][int(i)]
    chosen = [x for x in r.get('libs') or [] if x['id'] in libs]
    if not chosen:
        raise ValueError('Pick a library first')

    def put(d):
        k = 1
        while (sid := KIND if k == 1 else f'{KIND}{k}') in d:
            k += 1
        d[sid] = {'kind': KIND, 'name': r['name'], 'settings': {'machine': r['machine'], 'uri': r['uri'], 'libs': chosen}}
        sources._write(f'{sources.SECRETS}/{sid}.json', {'token': r['token'], 'account': s['token']})
        return sid
    sid = sources._change(put)
    with _lock:
        _open.pop(n, None)
    return sid


def all_libraries(sid):
    """Every music library of a connected server, and whether it is used: [{id, title, on}]."""
    st = sources.load()[sid]['settings']
    on = {x['id'] for x in st.get('libs') or []}
    return [{'id': d.get('key'), 'title': d.get('title') or 'Music', 'on': d.get('key') in on}
            for d in _ask(st, sources.secrets(sid), '/library/sections', 15) if d.get('type') == 'artist']


def use(sid, libs):
    """Play from these libraries of a connected server from now on."""
    chosen = [{'id': x['id'], 'title': x['title']} for x in all_libraries(sid) if x['id'] in libs]
    if not chosen:
        raise ValueError('Pick at least one library')

    def put(d):
        if sid in d:
            d[sid]['settings']['libs'] = chosen
    sources._change(put)


# ---------------------------------------------------------------- talking to the server

def _get(uri, token, path, timeout=20):
    r = urllib.request.Request(uri + path, headers=_headers(token, 'application/xml'))
    try:
        return ET.fromstring(urllib.request.urlopen(r, timeout=timeout).read())
    except urllib.error.HTTPError as e:
        raise sources.SignIn if e.code == 401 else e


def _ask(st, sec, path, timeout=20):
    """Ask the server; when its address has changed, find the new one and keep that."""
    try:
        return _get(st['uri'], sec['token'], path, timeout)
    except (urllib.error.HTTPError, sources.SignIn):
        raise
    except OSError:
        r = next((r for r in _resources(sec.get('account') or '') if r['machine'] == st['machine']), None)
        uri = r and _reach(r['ways'], r['token'], r['machine'])
        if not uri or uri == st['uri']:
            raise

        def put(d):
            for sid, s in d.items():
                if s.get('kind') == KIND and s['settings'].get('machine') == st['machine']:
                    s['settings']['uri'] = uri
        sources._change(put)
        st['uri'] = uri
        return _get(uri, sec['token'], path, timeout)


def check(st, sec):
    _get(st['uri'], sec['token'], '/library/sections', 6)


def count(st):
    sid = next((k for k, s in sources.load().items() if s.get('settings') == st), '')
    n, l = len(index(sid)['files']), len(st.get('libs') or [])
    return f"{l} librar{'y' if l == 1 else 'ies'} \u00b7 " + (f'{n:,} songs' if n else 'reading its songs\u2026')


def _song(st, sec, item):
    if not re.fullmatch(r'\d+', item):
        raise LookupError('not a song')
    t = _ask(st, sec, f'/library/metadata/{item}', 10).find('Track')
    if t is None:
        raise LookupError('that song is not there any more')
    return t


def track(st, sec, group, item):
    t = _song(st, sec, item)
    return {'title': t.get('title') or '', 'artist': t.get('originalTitle') or t.get('grandparentTitle') or '', 'album': t.get('parentTitle') or '',
            'year': t.get('parentYear') or '', 'duration': int(t.get('duration') or 0) // 1000}


def stream(st, sec, group, item):
    p = next((p.get('key') for p in _song(st, sec, item).iter('Part') if p.get('key')), None)
    if not p or not p.startswith('/'):
        raise LookupError('that song has no file')
    return st['uri'] + p, {'X-Plex-Token': sec['token']}


def art(st, sec, group, item=None):
    """The cover of an album or a song: (type, picture)."""
    k = group if re.fullmatch(r'\d+', group) else item
    d = next(iter(_ask(st, sec, f'/library/metadata/{k}', 10)), None)
    th = d is not None and (d.get('thumb') or d.get('parentThumb'))
    if not th or not th.startswith('/'):
        return None
    q = urllib.parse.urlencode({'url': th, 'width': 600, 'height': 600, 'minSize': 1})
    r = urllib.request.urlopen(urllib.request.Request(f"{st['uri']}/photo/:/transcode?{q}", headers=_headers(sec['token'], 'image/*')), timeout=10)
    kind = r.headers.get('Content-Type', '').split(';')[0]
    return (kind, r.read(8 << 20)) if kind in ('image/jpeg', 'image/png', 'image/webp') else None


def gain_of(st, sec, group, item):
    """How much Plex says to turn a song up or down, kept from clipping, as with your own (radio.py)."""
    import math
    for s in _song(st, sec, item).iter('Stream'):
        if s.get('streamType') == '2' and s.get('gain'):
            g, pk = float(s.get('gain')), float(s.get('peak') or 0)
            return min(g, -20 * math.log10(pk)) if pk > 0 else min(g, 0)
    return 0.0


# ---------------------------------------------------------------- the list of its songs

_kept = {}


def ids():
    return [k for k, s in sources.load().items() if s.get('kind') == KIND]


def index(sid):
    """{files: [address], titles: {address: 'Artist - Title'}, albums: {number: [title, artist, year, library, [addresses]]}}"""
    try:
        s = os.stat(_index(sid))
        if _kept.get(sid, (0,))[0] != s.st_mtime_ns:
            _kept[sid] = (s.st_mtime_ns, json.load(open(_index(sid))))
        return _kept[sid][1]
    except (OSError, ValueError):
        return {'files': [], 'titles': {}, 'albums': {}, 'libs': {}}


def version():
    """Changes when any list does."""
    out = []
    for sid in ids():
        try:
            out.append((sid, os.stat(_index(sid)).st_mtime_ns))
        except OSError:
            pass
    return tuple(out)


def _n(x):
    return int(x) if str(x or '').isdigit() else 0


def read(sid):
    """Read all songs of a source's libraries and keep them. A server that is away leaves the last list."""
    s = sources.load().get(sid)
    if not s:
        return
    st, sec = s['settings'], sources.secrets(sid)
    titles, albums, libs = {}, {}, {}
    for l in st['libs']:
        at, rows = 0, []
        while True:
            r = _ask(st, sec, f"/library/sections/{l['id']}/all?type=10&X-Plex-Container-Start={at}&X-Plex-Container-Size=1000", 90)
            rows += r.iter('Track')
            at += 1000
            if len(r) < 1000:
                break
        rows.sort(key=lambda t: ((t.get('grandparentTitle') or '').lower(), _n(t.get('parentYear')), (t.get('parentTitle') or '').lower(), _n(t.get('parentIndex')), _n(t.get('index'))))
        libs[l['id']] = []
        for t in rows:
            k, al = t.get('ratingKey'), t.get('parentRatingKey') or '0'
            a = sources.address(sid, al, k)
            who = t.get('originalTitle') or t.get('grandparentTitle') or ''
            titles[a] = (who + ' - ' if who else '') + (t.get('title') or '')
            albums.setdefault(al, [t.get('parentTitle') or '', t.get('grandparentTitle') or '', t.get('parentYear') or '', l['id'], []])[4].append(a)
            libs[l['id']].append(a)
    os.makedirs(os.path.dirname(_index(sid)), exist_ok=True)
    tmp = _index(sid) + '.tmp'
    with open(tmp, 'w') as f:
        json.dump({'files': list(titles), 'titles': titles, 'albums': albums, 'libs': libs}, f)
    os.replace(tmp, _index(sid))


def sign_out(account):
    """Hand the sign-in back to Plex, unless another connected server still uses it."""
    if account and not any(sources.secrets(k).get('account') == account for k in ids()):
        try:
            r = urllib.request.Request(PLEXTV + '/api/v2/users/signout', headers=_headers(account), method='DELETE')
            urllib.request.urlopen(r, timeout=10).read()
            return True
        except Exception:
            pass
    return False


def forget(sid):
    try:
        os.remove(_index(sid))
    except OSError:
        pass
    _kept.pop(sid, None)


def read_apart(sid):
    """Read its songs in a program of its own: with a large library that takes a while, and memory."""
    return subprocess.Popen(['nice', '-n', '15', sys.executable, os.path.realpath(__file__), 'read', sid], stdin=subprocess.DEVNULL)


# ---------------------------------------------------------------- as libraries: r-SOURCE-LIBRARY, and albums r-SOURCE-ALBUM

def libs():
    """[{id, title, n}] of every library that is connected."""
    out = []
    for sid, s in sources.load().items():
        if s.get('kind') == KIND:
            have = index(sid).get('libs') or {}
            out += [{'id': f"r-{sid}-{l['id']}", 'title': l['title'], 'server': s.get('name') or 'Plex', 'n': len(have.get(l['id']) or [])} for l in s['settings'].get('libs') or []]
    return out


def split(i):
    m = re.fullmatch(r'r-([a-z]+\d*)-(\d+)', str(i or ''))
    return m.groups() if m and m[1] in ids() else (None, None)


def albums(i=None):
    """The albums of one library, or of all: [{k, title, artist, year, lib}]."""
    only, lid = split(i) if i else (None, None)
    names = {x['id']: f"{x['title']} ({x['server']})" for x in libs()}
    return [{'k': f'r-{sid}-{k}', 'title': a[0], 'artist': a[1], 'year': a[2], 'lib': names.get(f'r-{sid}-{a[3]}', '')}
            for sid in ([only] if only else [] if i else ids()) for k, a in index(sid)['albums'].items() if not lid or a[3] == lid]


def album(i):
    """(title, artist, [addresses], {address: 'Artist - Title'}) of an album, or None."""
    sid, k = split(i)
    a = index(sid)['albums'].get(k) if sid else None
    return (a[0], a[1], a[4], {f: index(sid)['titles'][f] for f in a[4]}) if a else None


def songs(i):
    """{address: 'Artist - Title'} of a library, for a station; {} when it is not (or no longer) connected."""
    sid, lid = split(i)
    d = index(sid) if sid else None
    return {f: d['titles'][f] for f in (d.get('libs') or {}).get(lid) or []} if d else {}


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'read':
        try:
            read(sys.argv[2])
        except Exception as e:  # the kind only: its text could hold an address or a sign-in
            sys.exit(f'remote Plex: {type(e).__name__}')
