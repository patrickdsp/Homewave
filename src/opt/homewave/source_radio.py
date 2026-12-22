"""Internet radio for Homewave: live stations from all over the world, without an account.

Stations are found in Radio Browser (radio-browser.info), a free directory kept by its users, which gets the words,
country and genre searched for. Only an added station, or one being tried, is kept, in sources.json. It plays
straight from the station's own server, as a station of its own in stations.json: ['live:ID']."""
import json, os, re, subprocess, threading, time, urllib.parse, urllib.request
import radiocfg, radiogenres, sources
from source_podcasts import ART, ART_MAX, _checked, _get, _id

TITLE = 'Internet Radio'
CAN = ('search', 'library', 'play', 'mix')
FIELDS = []
LIVE = True  # it has no end: see homewave.lua and live_id() in sources.py
SID = 'radio'
DIRECTORY = ('https://all.api.radio-browser.info/json', 'https://de1.api.radio-browser.info/json')
AGENT = 'Homewave'
LEVEL = -18  # LUFS, where Plex brings songs to; most stations are louder
UNKNOWN = -14  # what a station is taken for until it has been measured
PAGE = 30
POOL = 500  # of the most popular ones, put in another order
SORTS = {'name': 'Name', 'recent': 'Recently played', 'popular': 'Popularity', 'country': 'Country'}  # the stations followed
PLAYED = radiocfg.CFG + '/radio-played.json'  # {station: when it last played}


def _ask(path, **args):
    """One question to the directory, at the next server when the first is away."""
    err = None
    for base in DIRECTORY:
        try:
            return json.loads(_get(f'{base}/{path}?{urllib.parse.urlencode(args)}', 16 << 20))
        except ValueError:
            raise
        except OSError as e:
            err = e
    raise err


# ---------------------------------------------------------------- what sources.py asks

def connect(answers):
    return {'stations': {}}, {}


def check(settings, secrets):
    pass  # no account


def count(settings):
    st = settings.get('stations') or {}
    n = len((sources.live_used() | sources.live_mixed() | {g for g in st if st[g].get('fol')}) & set(st))
    return f"{n} station{'' if n == 1 else 's'}"


def track(settings, secrets, gid, item):
    s = settings['stations'][gid]
    return {'title': s['name'], 'artist': '', 'album': s['name'], 'duration': 0, 'year': '', 'live': True,
            'about': about(s), 'tags': s.get('tags') or ''}


def stream(settings, secrets, gid, item):
    return _checked(settings['stations'][gid]['url'], False), {'User-Agent': AGENT}


def art(settings, secrets, gid, item=None):
    """(type, picture) of a station. Many have none, or only a tiny icon of a kind that is not shown."""
    link = settings['stations'][gid].get('art')
    if link and gid not in _art:
        try:
            b = _get(link, ART_MAX)
            kind = next((t for start, t in ART if b.startswith(start)), None)
            if b[:4] == b'\0\0\1\0' and any(b[i] in (0, *range(48, 256)) for i in range(6, 6 + 16 * b[4], 16)):
                kind = 'image/x-icon'  # with a picture in it that is large enough to show
            _art[gid] = (kind, b) if kind and len(b) > 400 else None
        except ValueError:
            _art[gid] = None
        except OSError:
            return None
    return _art.get(gid)


_art = {}


# ---------------------------------------------------------------- the directory

def about(s):
    """Where a station is and how it sounds, in a few words."""
    codec = s.get('codec') if s.get('codec') not in (None, '', 'UNKNOWN') else ''
    return ' \u00b7 '.join(x for x in (s.get('country'), ' '.join(x for x in (codec, f"{s['bitrate']} kbps" if s.get('bitrate') else '') if x)) if x)


def _name(t):
    """A station's name without the decoration some put around it to be first in lists."""
    t = ' '.join(re.sub(r'[\x00-\x1f_]+', ' ', str(t or '')).split())
    t = re.sub(r'^[^\w(]+|[\s#*|~=<>.-]+$', '', t)
    return t if len(t) <= 40 else t[:40].rsplit(' ', 1)[0].rstrip(' -,(|')


def _row(x):
    https = lambda u: u if re.match(r'https?://', u or '') else ''
    place = {'The United States Of America': 'United States', 'The United Kingdom Of Great Britain And Northern Ireland': 'United Kingdom',
             'The Netherlands': 'Netherlands', 'The Russian Federation': 'Russia'}
    return {'id': x['stationuuid'], 'name': _name(x.get('name')), 'country': place.get(x.get('country'), x.get('country') or ''),
            'codec': str(x.get('codec') or '')[:12], 'bitrate': int(x.get('bitrate') or 0), 'clicks': int(x.get('clickcount') or 0), 'art': https(x.get('favicon')),
            'site': sources.web_address(x.get('homepage')),
            'tags': ', '.join([t.strip() for t in str(x.get('tags') or '').split(',') if t.strip()][:3])}


# places that show even when only one station gives them: small ones would go missing otherwise
PLACES = {'CA': {'Alberta', 'British Columbia', 'Manitoba', 'New Brunswick', 'Newfoundland and Labrador', 'Northwest Territories', 'Nova Scotia',
                 'Nunavut', 'Ontario', 'Prince Edward Island', 'Quebec', 'Saskatchewan', 'Yukon'}}
_countries = {}  # country -> (when, its stations)


def _country(cc):
    """The stations of a country, the most listened to first, with their genres and places; kept for a day."""
    if cc not in _countries or time.time() - _countries[cc][0] > 86400:
        got = _ask('stations/search', countrycode=cc, hidebroken='true', order='clickcount', reverse='true', limit=8000)
        rows = [(_row(x), radiogenres.of(x.get('tags')), ' '.join(str(x.get('state') or '').split()), _where(x)) for x in got]
        while len(_countries) > 7:
            _countries.pop(min(_countries, key=lambda c: _countries[c][0]), None)
        _countries[cc] = (time.time(), rows)
    return _countries[cc][1]


def _where(x):
    return (x.get('url_resolved') or x.get('url') or '').split('?')[0]


def menus(country=''):
    """What there is to pick from: {genres, places}. With a country: the genres and the states or provinces that its own
    stations give."""
    if not re.fullmatch(r'[A-Za-z]{2}', country or ''):
        return {'genres': list(radiogenres.GENRES), 'places': []}
    rows, genres, places = _country(country.upper()), {}, {}
    for _, gs, p, _ in rows:
        places[p] = places.get(p, 0) + 1
        for g in gs:
            genres[g] = genres.get(g, 0) + 1
    few = 2 if len(rows) >= 100 else 1  # the odd one is often a mistake
    known = PLACES.get(country.upper(), ())
    places = sorted(p for p, n in places.items() if p and len(p) <= 60 and (n > 2 or p in known))
    return {'genres': [g for g in radiogenres.GENRES if genres.get(g, 0) >= few], 'places': places if len(places) > 1 else []}


def _by_name(name):
    n = radiogenres.fold(name)
    return re.sub(r'^\W+', '', n) or n


def _ordered(rows, order):
    """Search results in another order: name, quality or popular; with ~ at the end the other way round."""
    o, flip = order.rstrip('~'), order.endswith('~')
    rows.sort(key=lambda r: -r['clicks'])  # the most popular first where the rest is the same
    if o == 'name':
        rows.sort(key=lambda r: _by_name(r['name']), reverse=flip)
    elif o == 'quality':  # what is not known comes last, both ways; more than 3000 is a mistake
        rate = lambda r: r['bitrate'] if 0 < r['bitrate'] <= 3000 else 0
        rows.sort(key=lambda r: (not rate(r), rate(r) if flip else -rate(r)))
    elif flip:
        rows.reverse()


_pools = {}  # question -> (when, the answer)


def _pool(text, genre, args):
    """The most popular stations for a question, to put in another order; kept for ten minutes, for the next pages."""
    k = json.dumps([text, genre, args], sort_keys=True)
    if k not in _pools or time.time() - _pools[k][0] > 600:
        args = dict(args, limit=POOL, offset=0)
        got = _ask('stations/search', **args, **({'name': text} if text else {}))
        if text and not genre and len(got) < PAGE:
            got += _ask('stations/search', **args, tag=text.lower())
        while len(_pools) > 7:
            _pools.pop(min(_pools, key=lambda x: _pools[x][0]), None)
        _pools[k] = (time.time(), [(_row(x), _where(x)) for x in got])
    return _pools[k][1]


def find(text='', country='', genre='', skip=0, place='', order=''):
    """Stations by name or genre: {rows, more}. The most popular first, or in an order of _ordered()."""
    text, genre = ' '.join(text.split())[:100], genre.strip()[:40]
    cc = country.upper() if re.fullmatch(r'[A-Za-z]{2}', country or '') else ''
    if not (text or cc or genre):
        return {'rows': [], 'more': False}
    rows, seen = [], set()
    fol = {s['uuid'] for s in stations().values() if s.get('fol')}

    def show(r, at):
        if r['name'] and at not in seen:
            seen.add(at)
            rows.append(dict(r, about=about(r), fol=r['id'] in fol))
    if cc and genre in radiogenres.GENRES:  # however the stations spell it
        want = radiogenres.fold(text)
        for r, gs, p, at in _country(cc):
            if genre in gs and place in ('', p) and want in radiogenres.fold(r['name']):
                show(r, at)
        if order:
            _ordered(rows, order)
        skip = max(0, int(skip))
        return {'rows': rows[skip:skip + PAGE], 'more': len(rows) > skip + PAGE}
    genre = radiogenres.ASK.get(genre, genre.lower())
    args = dict(hidebroken='true', order='clickcount', reverse='true', limit=PAGE, offset=max(0, int(skip)))
    if cc:
        args['countrycode'] = cc
    if genre:
        args['tag'] = genre.lstrip('=')
        if genre[0] == '=':
            args['tagExact'] = 'true'
    if cc and place:
        args.update(state=place[:60], stateExact='true')
    if order == 'popular~':
        args['reverse'] = 'false'
    elif order.rstrip('~') in ('name', 'quality'):
        got = _pool(text, genre, {k: v for k, v in args.items() if k not in ('limit', 'offset')})
        for r, at in got:
            show(r, at)
        _ordered(rows, order)
        skip = max(0, int(skip))
        more = len(rows) > skip + PAGE
        return {'rows': rows[skip:skip + PAGE], 'more': more, **({'most': POOL} if len(got) >= POOL and not more else {})}
    got = _ask('stations/search', **args, **({'name': text} if text else {}))
    more = len(got) == PAGE
    if text and not genre and not skip and len(got) < PAGE:  # 'jazz' is a name and a genre
        got += _ask('stations/search', **args, tag=text.lower())
    for x in got:
        show(_row(x), _where(x))
    return {'rows': rows, 'more': more}


def stations():
    return ((sources.load().get(SID) or {}).get('settings') or {}).get('stations') or {}


def _link(x):
    """The address to keep. A station's own address lasts; what the directory found behind it can be for one
    visit only, but is needed when the first is a little file with the address in it."""
    own, behind = x.get('url') or '', x.get('url_resolved') or ''
    if own != behind and re.match(r'https?://', own):
        try:
            r = urllib.request.Request(_checked(own, False), headers={'User-Agent': AGENT})
            with urllib.request.urlopen(r, timeout=6) as f:
                if re.match(r'(audio/(?!.*(url|scpls))|application/(ogg|vnd\.apple\.mpegurl))', f.headers.get_content_type()):
                    return own
        except Exception:
            pass
    return _checked(behind or own, False)


def keep(uuid):
    """Remember a station of the directory, so it can play; returns its id here."""
    if not re.fullmatch(r'[0-9a-fA-F-]{36}', uuid or ''):
        raise ValueError('That station is not there any more')
    gid = _id(uuid.lower(), 10)
    if gid in stations():
        return gid
    got = _ask('stations/byuuid/' + uuid)
    if not got:
        raise ValueError('That station is not there any more')
    s = _row(got[0])
    s.pop('clicks')  # another number tomorrow
    s = {'uuid': s.pop('id'), 'url': _link(got[0]), **s}
    s['name'] = s['name'] or 'Radio'
    put_all({gid: s})
    threading.Thread(target=measure, args=(gid,), daemon=True).start()
    return gid


_asked = set()


def site(settings, gid):
    """The station's website, from the directory. Stations kept before 2.3.2 did not note it: it is asked for once."""
    s = (settings.get('stations') or {}).get(gid) or {}
    if 'site' not in s and s.get('uuid') and gid not in _asked:
        _asked.add(gid)
        threading.Thread(target=_learn_site, args=(gid, s['uuid']), daemon=True).start()
    return s.get('site') or ''


def _learn_site(gid, uuid):
    try:
        got = _ask('stations/byuuid/' + urllib.parse.quote(uuid, safe=''))
    except (OSError, ValueError):
        return
    def note(d):
        s = ((d.get(SID) or {}).get('settings') or {}).get('stations', {}).get(gid)
        if s is not None:
            s['site'] = sources.web_address(got[0].get('homepage')) if got else ''
    sources._change(note)


def followed():
    return {g for g, s in stations().items() if s.get('fol')}


def _played():
    """{station: when it last played}, also from the list of what played before this was noted."""
    out = {}
    try:
        for x in json.load(open(radiocfg.CFG + '/recent.json')):
            if sources.live(x['path']):
                out[sources.parts(x['path'])[1]] = x['ts']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        for g, t in json.load(open(PLAYED)).items():
            out[g] = max(t, out.get(g, 0))
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return out


def played(gid):
    have = stations()
    d = {g: t for g, t in _played().items() if g in have}
    d[gid] = time.time()
    with open(PLAYED + '.tmp', 'w') as f:
        json.dump(d, f)
    os.replace(PLAYED + '.tmp', PLAYED)


_heard = {'t': 0, 'ids': None, 'n': {}}


def _listens(ids):
    """{id in the directory: how often it was listened to in the last day}, asked for once a day."""
    ids = sorted(ids)
    if ids and (_heard['ids'] != ids or time.time() - _heard['t'] > 86400):
        _heard.update(ids=ids, t=time.time())
        try:
            _heard['n'] = {x['stationuuid']: int(x.get('clickcount') or 0) for x in _ask('stations/byuuid', uuids=','.join(ids))}
        except (OSError, ValueError, KeyError, TypeError):
            _heard['t'] -= 86400 - 600  # away: again in ten minutes
    return _heard['n']


def order():
    """How the stations followed are sorted: one of SORTS, with ~ at the end the other way round."""
    o = str(radiocfg.fresh().get('radio_sort') or '')
    return o if re.fullmatch('(%s)~?' % '|'.join(SORTS), o) else 'name'


def sort_by(o):
    c = radiocfg.load()
    c['radio_sort'] = o if re.fullmatch('(%s)~?' % '|'.join(SORTS), o) else 'name'
    radiocfg.save(c)
    return 'Internet radio sorted by ' + SORTS[c['radio_sort'].rstrip('~')].lower()


def mine():
    """The stations that are followed, for the Search and Stations pages, in the order picked."""
    st, o = {g: s for g, s in stations().items() if s.get('fol')}, order()
    o, flip = o.rstrip('~'), o.endswith('~')
    gs = sorted(st, key=lambda g: _by_name(st[g]['name']), reverse=flip and o == 'name')
    if o == 'recent':
        t = _played()
        gs.sort(key=lambda g: t.get(g, 0), reverse=not flip)
    elif o == 'popular':
        n = _listens([st[g]['uuid'] for g in gs])
        gs.sort(key=lambda g: n.get(st[g]['uuid'], 0), reverse=not flip)
    elif o == 'country':
        gs.sort(key=lambda g: st[g].get('country') or '', reverse=flip)
        gs.sort(key=lambda g: not st[g].get('country'))  # not known: last
    return [{'id': s['uuid'], 'name': s['name'], 'about': about(s), 'fol': True, 'p': sources.live_address(g)} for g, s in ((g, st[g]) for g in gs)]


def follow(uuid, on=True):
    """Follow a station, or stop. What Homewave does not play any more either is forgotten then."""
    if on:
        gid = keep(uuid)
    else:
        gid = next((g for g, s in stations().items() if s.get('uuid') == uuid), None)
    if not gid or gid not in stations():
        raise ValueError('That station is not there any more')
    name = stations()[gid]['name']

    def put(d):
        s = d[SID]['settings']['stations'].get(gid)
        if s is not None:
            s.pop('fol', None)
            if on:
                s['fol'] = int(time.time())
    sources._change(put)
    if not on:
        prune()
    return name


def put_all(new, exact=False):
    def put(d):
        st = d.setdefault(SID, {'kind': 'radio', 'name': TITLE, 'settings': {}}).setdefault('settings', {})
        st['stations'] = dict(new) if exact else {**(st.get('stations') or {}), **new}
    sources._change(put)


def prune():
    """Forget the stations that no station of Homewave plays any more."""
    used = sources.live_used(True) | sources.live_mixed() | followed()
    def drop(d):
        st = ((d.get(SID) or {}).get('settings') or {}).get('stations') or {}
        for g in [g for g in st if g not in used]:
            del st[g]
            _art.pop(g, None)
    if set(stations()) - used:
        sources._change(drop)


# ---------------------------------------------------------------- loudness

def measure(gid, item=None):
    """Listen to half a minute of a station, on the side, and keep how loud it is; how much to turn it down, or None."""
    s = stations().get(gid)
    if not s or s.get('lufs') is not None:
        return
    try:
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-user_agent', AGENT, '-rw_timeout', '15000000', '-t', '30', '-i', s['url'],
                            '-vn', '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True, errors='replace', timeout=90).stderr
    except (OSError, subprocess.SubprocessError):
        return
    v = re.findall(r'I:\s+(-?[\d.]+) LUFS', r)
    if not v or not -45 < float(v[-1]) < 0:
        return
    def put(d):
        st = ((d.get(SID) or {}).get('settings') or {}).get('stations') or {}
        if gid in st:
            st[gid]['lufs'] = float(v[-1])
    sources._change(put)
    return level(float(v[-1]))


def level(v):
    return round(max(-15, min(0, LEVEL - v)), 1)


def gain(gid, item=None):
    """(how much to turn a station down, so it is as loud as the music, whether that was measured). It is never turned up:
    what comes next on it is not known."""
    v = (stations().get(gid) or {}).get('lufs')
    return level(UNKNOWN if v is None else v), v is not None
