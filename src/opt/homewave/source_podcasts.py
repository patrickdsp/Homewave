"""Podcasts for Homewave: shows are followed by their feed (RSS), without an account.

Shows are found by name in Apple's podcast directory, which only gets the words searched for, or by the address
of their feed. What a feed says is kept in ~/Homewave/cache/podcasts, so lists open at once and work while a
feed is out of reach. Episodes play straight from the podcast's own server."""
import email.utils, hashlib, html, ipaddress, json, math, os, re, socket, subprocess, threading, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
import radiocfg, sources

TITLE = 'Podcasts'
CAN = ('search', 'library', 'play', 'mix')
FIELDS = []
PLACES = True  # each episode keeps its place, see sources.py
SID = 'podcasts'
CACHE = radiocfg.CFG + '/cache/podcasts'
DIRECTORY = 'https://itunes.apple.com/search'
AGENT = 'Mozilla/5.0 (compatible; podcast player)'
IT = '{http://www.itunes.com/dtds/podcast-1.0.dtd}'
FEED_MAX, ART_MAX, EPISODES = 40 << 20, 12 << 20, 3000
ART = ((b'\xff\xd8\xff', 'image/jpeg'), (b'\x89PNG', 'image/png'), (b'GIF8', 'image/gif'), (b'RIFF', 'image/webp'))


# ---------------------------------------------------------------- fetching

def _inside(link):
    """Is this address on the home network (or this computer)? Feeds come from strangers: one on the internet
    does not get to point Homewave at devices at home."""
    try:
        found = socket.getaddrinfo(urllib.parse.urlsplit(link).hostname, None, type=socket.SOCK_STREAM)
        return any(not ipaddress.ip_address(x[4][0].split('%')[0]).is_global for x in found)
    except (OSError, ValueError, UnicodeError):
        return False  # no such place: opening it fails by itself


def _checked(link, home):
    if not re.match(r'https?://[^/]', link or ''):
        raise ValueError('Not a web address')
    if not home and _inside(link):
        raise ValueError('The address points into the home network')
    return link


class _Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, home):
        self.home = home

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _checked(newurl, self.home)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(link, most, home=False, timeout=12):
    r = urllib.request.Request(_checked(link, home), headers={'User-Agent': AGENT})
    with urllib.request.build_opener(_Redirects(home)).open(r, timeout=timeout) as f:
        b = f.read(most + 1)
    if len(b) > most:
        raise ValueError('Too large')
    return b


# ---------------------------------------------------------------- feeds

def _id(text, n):
    return hashlib.sha256(text.encode()).hexdigest()[:n]


def _text(e, *tags):
    for t in tags:
        v = (e.findtext(t) or '').strip()
        if v:
            return v
    return ''


def _plain(t, most):
    t = ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', t)).split())
    return t if len(t) <= most else t[:most].rsplit(' ', 1)[0] + '…'


def _secs(t):
    try:
        n = 0
        for x in t.split(':'):
            n = n * 60 + float(x)
        return int(n)
    except ValueError:
        return 0


def parse(data):
    """What Homewave keeps of a feed. Newest first; a serial, told from start to end, oldest first."""
    try:
        ch = ET.fromstring(data).find('channel')
    except ET.ParseError:
        ch = None
    if ch is None:
        raise ValueError('This address is not a podcast feed')
    img = ch.find(IT + 'image')
    out = {'title': _plain(_text(ch, 'title'), 200) or 'Podcast', 'author': _plain(_text(ch, IT + 'author'), 200),
           'art': (img.get('href') if img is not None else '') or _text(ch, 'image/url'), 'about': _plain(_text(ch, 'description', IT + 'summary'), 600),
           'site': _text(ch, 'link')[:300]}
    eps = {}
    for it in ch.iter('item'):
        enc = next((e for e in it.findall('enclosure') if re.match(r'https?://', e.get('url') or '')
                    and not (e.get('type') or '').startswith(('image/', 'text/'))), None)
        if enc is None:
            continue
        try:
            when = int(email.utils.parsedate_to_datetime(_text(it, 'pubDate')).timestamp())
        except (TypeError, ValueError, OverflowError):
            when = 0
        im = it.find(IT + 'image')
        eps.setdefault(_id(_text(it, 'guid') or enc.get('url'), 12), {
            'title': _plain(_text(it, 'title', IT + 'title'), 300) or 'Episode', 'when': when, 'dur': _secs(_text(it, IT + 'duration')),
            'link': enc.get('url'), 'art': im.get('href') if im is not None else '',
            'about': _plain(_text(it, 'description', IT + 'summary'), 400)})
    rows = sorted(({'id': k, **v} for k, v in eps.items()), key=lambda e: -e['when'])[:EPISODES]
    if _text(ch, IT + 'type').lower() == 'serial':
        rows.reverse()
    out['episodes'] = rows
    return out


_mem = {}
_lock = threading.Lock()


def _cached(gid):
    p = f'{CACHE}/{gid}.json'
    try:
        m = os.stat(p).st_mtime_ns
        if _mem.get(gid, (0,))[0] != m:
            _mem[gid] = (m, json.load(open(p)))
        return _mem[gid][1]
    except (OSError, ValueError):
        return None


def _keep(gid, link, d):
    os.makedirs(CACHE, exist_ok=True)
    tmp = f'{CACHE}/{gid}.{os.getpid()}.{threading.get_ident()}.tmp'
    with open(tmp, 'w') as f:
        json.dump(dict(d, read=time.time(), home=_inside(link)), f, ensure_ascii=False)
    os.replace(tmp, f'{CACHE}/{gid}.json')


def feed(shows, gid, old=3600):
    """A followed show's feed, read again when older than this many seconds; the last one when that fails."""
    s = shows.get(gid)
    if not s:
        raise LookupError('this podcast is not followed')
    d = _cached(gid)
    if d and time.time() - max(d.get('read', 0), _tried.get(gid, 0)) < old:
        return d
    _tried[gid] = time.time()
    try:
        _keep(gid, s['url'], parse(_get(s['url'], FEED_MAX, home=True)))
    except Exception:
        if not d:
            raise
    return _cached(gid) or d


_tried = {}


# ---------------------------------------------------------------- what sources.py asks

def connect(answers):
    return {'shows': {}}, {}


def check(settings, secrets):
    pass  # no account, and a feed that does not answer says nothing of the others


def count(settings):
    n = len(settings.get('shows') or {})
    return f"{n} podcast{'' if n == 1 else 's'}"


def _episode(settings, gid, item):
    d = feed(settings.get('shows') or {}, gid, 1e9)
    e = next((x for x in d['episodes'] if x['id'] == item), None)
    if not e:  # a feed may have changed since
        d = feed(settings.get('shows') or {}, gid, 60)
        e = next((x for x in d['episodes'] if x['id'] == item), None)
    if not e:
        raise LookupError('this episode is no longer in the feed')
    return d, e


def track(settings, secrets, gid, item):
    d, e = _episode(settings, gid, item)
    return {'title': e['title'], 'artist': d['title'], 'album': d['title'], 'duration': e['dur'],
            'year': time.strftime('%Y', time.gmtime(e['when'])) if e['when'] else ''}


def site(settings, gid):
    return (_cached(gid) or {}).get('site') or ''


def stream(settings, secrets, gid, item):
    d, e = _episode(settings, gid, item)
    return _checked(e['link'], d.get('home')), {'User-Agent': AGENT}


def items(settings, secrets, gid):
    """A show's episodes, in the order they play."""
    d = feed(settings.get('shows') or {}, gid, 1e9)
    return [(e['id'], f"{d['title']} - {e['title']}") for e in d['episodes']]


def art(settings, secrets, gid, item=None):
    """(type, picture) of an episode, else of its show. Kept on disk."""
    d = feed(settings.get('shows') or {}, gid, 1e9)
    mine = next((x['art'] for x in d['episodes'] if x['id'] == item), '') if item else ''
    for link in (mine, (settings['shows'][gid] or {}).get('art'), d['art']):
        if not link:
            continue
        p = f'{CACHE}/{gid}-{_id(link, 12)}.img'
        try:
            b = open(p, 'rb').read()
        except OSError:
            try:
                b = _get(link, ART_MAX, d.get('home'))
            except Exception:
                continue
        kind = next((t for start, t in ART if b.startswith(start)), None)
        if kind:
            if not os.path.exists(p):
                with open(p + '.tmp', 'wb') as f:
                    f.write(b)
                os.replace(p + '.tmp', p)
            return kind, b
    return None


# ---------------------------------------------------------------- for the web page

def shows():
    return ((sources.load().get(SID) or {}).get('settings') or {}).get('shows') or {}


def find(text):
    """Podcasts by name, or the one at an address."""
    text = text.strip()
    mine = {s['url'] for s in shows().values()}
    if re.match(r'https?://', text):
        d = parse(_get(text, FEED_MAX, home=True))
        return [{'url': text, 'title': d['title'], 'author': d['author'], 'art': d['art'], 'n': len(d['episodes']), 'mine': text in mine}]
    q = urllib.parse.urlencode({'media': 'podcast', 'limit': 25, 'term': text[:200]})
    return [{'url': x['feedUrl'], 'title': x.get('collectionName') or '', 'author': x.get('artistName') or '',
             'art': x.get('artworkUrl600') or x.get('artworkUrl100') or '', 'n': x.get('trackCount') or 0, 'mine': x['feedUrl'] in mine}
            for x in json.loads(_get(DIRECTORY + '?' + q, 4 << 20)).get('results', []) if x.get('feedUrl')]


def follow(url, art=''):
    """Follow a show; its feed is read first, so only a podcast can be added. Returns its title."""
    url = url.strip()
    d = parse(_get(url, FEED_MAX, home=True))
    if not d['episodes']:
        raise ValueError('This feed has no episodes to play')
    gid = _id(url, 10)
    _keep(gid, url, d)

    def put(all_):
        s = all_.setdefault(SID, {'kind': 'podcasts', 'name': TITLE, 'settings': {}})
        s['settings'].setdefault('shows', {})[gid] = {'url': url, 'title': d['title'], 'art': art if re.match(r'https?://', art) else ''}
    sources._change(put)
    return d['title']


def unfollow(gid):
    def drop(all_):
        return ((all_.get(SID) or {}).get('settings') or {}).get('shows', {}).pop(gid, None)
    s = sources._change(drop)
    if not s:
        return None
    for f in os.listdir(CACHE) if os.path.isdir(CACHE) else ():
        if f.startswith((gid + '.', gid + '-')):
            os.remove(f'{CACHE}/{f}')
    _mem.pop(gid, None)
    sources.forget_places(f'{sources.SCHEME}{SID}/{gid}/')
    return s['title']


def mine():
    """The followed shows, the one with the newest episode first."""
    out, seen = [], sources.places()
    for gid, s in shows().items():
        d = _cached(gid) or {'title': s['title'], 'author': '', 'episodes': []}
        fresh = [e for e in d['episodes'] if e['when'] > time.time() - 14 * 86400 and sources.address(SID, gid, e['id']) not in seen]
        out.append({'id': gid, 'title': d['title'], 'author': d['author'], 'n': len(d['episodes']), 'new': len(fresh),
                    'when': max([e['when'] for e in d['episodes']] or [0])})
    return sorted(out, key=lambda x: -x['when'])


def show(gid):
    """One show with its episodes and how far each was played."""
    d, seen = feed(shows(), gid, 900), sources.places()
    eps = []
    for e in d['episodes']:
        p = sources.address(SID, gid, e['id'])
        s = seen.get(p) or {}
        eps.append({'p': p, 't': e['title'], 'when': e['when'], 'dur': e['dur'] or int(s.get('dur') or 0), 'about': e['about'],
                    'pos': 0 if s.get('done') else int(s.get('pos') or 0), 'done': bool(s.get('done'))})
    return {'id': gid, 'title': d['title'], 'author': d['author'], 'about': d['about'], 'episodes': eps}


def refresh_watch():
    """Read the followed feeds every hour, so new episodes are there when the page opens."""
    while True:
        for gid in list(shows()):
            try:
                feed(shows(), gid, 3500)
            except Exception as e:
                print('podcast feed:', type(e).__name__, flush=True)
            time.sleep(2)
        time.sleep(600)


# ---------------------------------------------------------------- loudness
LEVEL = -18    # LUFS, where Plex brings songs to
UNKNOWN = -16  # what most podcasts are made at: used until an episode has been measured
LOUD = CACHE + '-loudness.json'  # show -> episode -> [LUFS, loudest peak in dB]


def _loudness():
    try:
        return json.load(open(LOUD))
    except (OSError, ValueError):
        return {}


def _hear(link, at):
    """(LUFS, peak) of half a minute from this second on, or None."""
    try:
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin'] + (['-user_agent', AGENT, '-rw_timeout', '15000000'] if link.startswith('http') else [])
                           + ['-ss', str(at), '-t', '30', '-i', link, '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                           capture_output=True, text=True, errors='replace', timeout=60).stderr.rpartition('Summary:')[2]
    except (OSError, subprocess.SubprocessError):
        return None
    v, p = re.search(r'I:\s+(-?[\d.]+) LUFS', r), re.search(r'Peak:\s+(-?[\d.]+) dBFS', r)
    return (float(v[1]), float(p[1]) if p else 0.0) if v and -45 < float(v[1]) < 0 else None


def loudness(link, dur):
    """[LUFS, peak] of an episode, from two pieces well inside it, where there is no opening music."""
    got = [x for x in (_hear(link, int(dur * f)) for f in ((.25, .6) if dur and dur > 120 else (0,))) if x]
    if not got:
        return None
    return [round(10 * math.log10(sum(10 ** (v / 10) for v, _ in got) / len(got)), 1), max(p for _, p in got)]


def level(l):
    """How much to turn an episode up or down, so it is as loud as the music: up by 6 dB at most, and never into clipping."""
    return round(max(-15, min(6, LEVEL - l[0], max(0, -1.5 - l[1]))), 1)


def gain(gid, item):
    """(how much to turn it up or down, whether that was measured). Until it is measured: like the show's other episodes."""
    d = _loudness().get(gid) or {}
    if item in d:
        return level(d[item]), True
    if d:
        return level([sum(x[0] for x in d.values()) / len(d), max(x[1] for x in d.values())]), False
    return float(LEVEL - UNKNOWN), False


def measure(gid, item):
    """Listen to an episode on the side and keep how loud it is; how much to turn it up or down, or None."""
    settings = (sources.load().get(SID) or {}).get('settings') or {}
    d, e = _episode(settings, gid, item)
    l = loudness(_checked(e['link'], d.get('home')), e.get('dur'))
    if not l:
        return None
    with _loud:
        a = _loudness()
        s = a.setdefault(gid, {})
        s[item] = l
        while len(s) > 50:
            s.pop(next(iter(s)))
        os.makedirs(os.path.dirname(LOUD), exist_ok=True)
        with open(LOUD + '.tmp', 'w') as f:
            json.dump(a, f)
        os.replace(LOUD + '.tmp', LOUD)
    return level(l)


_loud = threading.Lock()
