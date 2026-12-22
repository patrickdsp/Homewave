import glob, json, math, os, random, re, socket, struct, subprocess, sys, threading, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

SOCK = '/tmp/radio-mpv.sock'
MAC = '' if os.environ.get('RADIO_WARM') else subprocess.run(['/opt/homewave/radio-speaker'], capture_output=True, text=True).stdout.strip()

def sink_for(mac):
    if mac.startswith(('airplay:', 'line:', 'cast:')) or mac == 'aes67':
        sys.path.insert(0, '/opt/homewave')
        import radiocfg
        return radiocfg.aes67_sink() if mac == 'aes67' else radiocfg.line_sink(mac[5:]) if mac.startswith('line:') else radiocfg.cast_sink(mac[5:]) if mac.startswith('cast:') else radiocfg.airplay_sink(mac[8:])
    a, b = mac.replace(':', '_').lower(), mac.lower()
    out = subprocess.run(['pactl', 'list', 'short', 'sinks'], capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = line.split('\t')
        n = parts[1] if len(parts) > 1 else ''
        if n.startswith('bluez_output') and (a in n.lower() or b in n.lower()):
            return n
    return None

def web_sink(create=True):
    sys.path.insert(0, '/opt/homewave')
    import radiocfg
    out = subprocess.run(['pactl', 'list', 'short', 'sinks'], capture_output=True, text=True).stdout
    for one in radiocfg.WEB if create else ():
        if f'\t{one}\t' in out:
            continue
        try:
            rate = int(open(os.path.expanduser('~/Homewave/web-rate')).read())
        except (OSError, ValueError):
            rate = 44100
        subprocess.run(['pactl', 'load-module', 'module-null-sink', 'sink_name=' + one, 'rate=' + str(rate), 'channels=2', 'sink_properties=device.description=Radio-Browser'], capture_output=True)
    return radiocfg.WEB[0]


def web_place(inputs):
    """{input: output} for listening in a browser: the second deck has an output of its own."""
    out = {}
    for x in json.loads(subprocess.run(['pactl', '-f', 'json', 'list', 'sink-inputs'], capture_output=True, text=True, timeout=5).stdout or '[]'):
        try:
            with open('/proc/%s/cmdline' % x['properties']['application.process.id'], 'rb') as f:
                second = f'--input-ipc-server={SOCK}.b'.encode() in f.read().split(b'\0')
        except (OSError, KeyError):
            second = False
        out[str(x['index'])] = radiocfg.WEB[second]
    return {p: out.get(p, radiocfg.WEB[0]) for p in inputs}

SINK = None
if (MAC == 'web' or os.path.exists(os.path.expanduser('~/Homewave/listen'))) and not os.environ.get('RADIO_WARM'):
    SINK = 'pulse/' + web_sink()
for _ in range(0 if os.environ.get('RADIO_WARM') or SINK else 20):
    n = sink_for(MAC)
    if n:
        SINK = 'pulse/' + n
        break
    time.sleep(1)
if not SINK and not os.environ.get('RADIO_WARM'):
    sys.exit("speaker output not found for " + MAC)
# the media buttons of a Bluetooth speaker or headset (AVRCP), as Linux names them. A speaker does not always know whether
# music plays, so its play and its pause both do the other of the two
_PP, _STOP = ["cycle", "pause"], ["set_property", "pause", True]
KEYS = {163: ["playlist-next"], 165: ["playlist-prev"], 164: _PP, 200: _PP, 201: _PP, 207: _PP, 119: _PP, 166: _STOP, 128: _STOP,
        208: ["seek", 10, "relative"], 159: ["seek", 10, "relative"], 168: ["seek", -10, "relative"], 158: ["seek", -10, "relative"]}
CFG = os.path.expanduser('~/Homewave')
sys.path.insert(0, '/opt/homewave')
import radiocfg
if not os.environ.get('RADIO_WARM'):
    import deck
    deck.ask_mpv()
radiocfg.migrate_separate()
PLEX = radiocfg.plex()
SECTIONS = [(radiocfg.section_url(l), tuple(l.get('paths', []))) for l in radiocfg.music()]
BASE = SECTIONS[0][0] if SECTIONS else PLEX + '/library/sections/0'

tok = open(CFG + '/token').read().strip()
stations = json.load(open(CFG + '/stations.json'))


def picked():
    """The station that was picked. On a new server nobody has done that yet: then the one at the top of the list."""
    try:
        return open(CFG + '/station').read().strip()
    except FileNotFoundError:
        pass
    import sources
    n = min((k for k in stations if not k.startswith('_')), key=lambda k: (bool(sources.live_id(stations[k])), radiocfg.st_group(k), k), default='')
    if not n:
        print("there are no stations yet", flush=True)
        sys.exit(78)  # the service does not try again (RestartPreventExitStatus)
    try:
        with open(CFG + '/station', 'x') as f:
            f.write(n)
    except FileExistsError:  # someone picked one just now
        n = open(CFG + '/station').read().strip() or n
    return n


name = os.environ.get('RADIO_STATION') or picked()
if name not in stations:
    sys.exit("unknown station: " + name)
# the station's own options: its libraries, resume, order
OPT = radiocfg.st_opts(name)
LIBPATHS = ()
if OPT['libs'] != 'all':
    _sel = [(radiocfg.section_url(l), tuple(l.get('paths', []))) for l in radiocfg.music() if str(l['id']) in OPT['libs']]
    if _sel:
        SECTIONS = _sel
        BASE = SECTIONS[0][0]
        LIBPATHS = tuple(p for _, ps in SECTIONS for p in ps)
if not os.environ.get('RADIO_WARM'):
    try:  # which station is playing, for radio-save (the station file already names the next one while switching)
        open(CFG + '/.playing', 'w').write(name)
    except OSError:
        pass

USED = ('ratingKey', 'title', 'originalTitle', 'grandparentTitle', 'parentTitle', 'parentIndex', 'index', 'userRating')


def slim(root):
    """Only what is used of each song. Plex tells ten times as much, which adds up with a whole library."""
    for t in root.iter('Track'):
        inside = [ET.Element('Part', {'file': p.get('file')}) for p in t.iter('Part') if p.get('file')]
        if t.find('Genre') is not None:
            inside.append(ET.Element('Genre'))
        t.attrib = {k: t.get(k) for k in USED if t.get(k) is not None}
        t[:] = inside
    return root


def get(path, base=BASE):
    sep = '&' if '?' in path else '?'
    return slim(ET.parse(urllib.request.urlopen(f"{base}{path}{sep}X-Plex-Token={tok}")).getroot())

def sections():
    return [b for b, _ in SECTIONS]

def join(roots):
    out = None
    for r in roots:
        if out is None:
            out = r
        else:
            out.extend(list(r))
    return out

def get_all(path, page=1000, base=BASE):
    out, start = None, 0
    while True:
        r = get(f"{path}&X-Plex-Container-Start={start}&X-Plex-Container-Size={page}", base)
        n = int(r.get('size') or 0)
        if out is None:
            out = r
        else:
            out.extend(list(r))
        if n < page:
            return out
        start += page

def chosen(fn, msg):
    try:
        return open(CFG + '/' + fn).read().strip()
    except OSError:
        sys.exit(msg)

spec = stations[name]
RADIOS = [x[13:] for x in spec if x.startswith('source:radio~')]  # internet radio that plays between the songs
SHOWS = [x[7:] for x in spec if x.startswith('source:') and not x.startswith('source:radio~')]  # shows of other sources, the same
spec = [x for x in spec if not x.startswith('source:')]
if len(RADIOS) == 1 and not SHOWS and not spec:
    spec, RADIOS = ['live:' + RADIOS[0]], []  # one radio station and nothing else: just that stream
genremode = spec == ['genre']
if genremode:
    spec = [chosen('genre', "no genre selected")]
if spec == ['year']:
    _y = chosen('year', "no year selected")
    spec = ['years:' + _y + '-' + _y]
stylemode = spec == ['style']
moodmode = spec == ['mood']
tagname = chosen('style', "no style selected") if stylemode else chosen('mood', "no mood selected") if moodmode else spec[0] if genremode else None
ordered = len(spec) == 1 and spec[0].startswith('ordered:')
listmode = spec == ['list']
_lst = None
if listmode:
    try:
        _lst = json.load(open(CFG + '/list.json'))
    except (OSError, ValueError):
        sys.exit("no list")
    ordered = True
labelmode = spec == ['label']
lab = chosen('label', "no label selected") if labelmode else None
artistmode = spec == ['artist']
ak = chosen('artist', "no artist selected") if artistmode else None
albummode = spec == ['album']
alk = chosen('album', "no album selected") if albummode else None
if albummode:
    ordered = True
bookmode = spec == ['book']
bk = None
if bookmode:
    try:
        bk = open(CFG + '/book').read().strip()
    except OSError:
        rs = sorted(glob.glob(CFG + '/resume-book-*.json'), key=os.path.getmtime)
        if rs:
            bk = rs[-1].rsplit('resume-book-', 1)[1][:-5]
        else:
            sys.exit("nothing selected")
        open(CFG + '/book', 'w').write(bk)
    ordered = True
if OPT['order'] == 'album':
    ordered = True
os.makedirs(CFG + '/cache', exist_ok=True)
cache = CFG + '/cache/' + re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') + '.json'
ttl = 86400
cached = None
try:
    if not os.environ.get('RADIO_FORCE') and time.time() - os.path.getmtime(cache) < ttl:
        cached = json.load(open(cache))
except (OSError, ValueError):
    cached = None
if cached and 'rk' not in cached:
    cached = None
if bookmode or artistmode or albummode or labelmode or genremode or stylemode or moodmode:
    cached = None
if listmode:
    cached = _lst
if len(spec) == 1 and spec[0].startswith('ordered:hw-'):  # a list kept by Homewave: see sources.py
    import sources
    try:
        cached = json.load(open(sources.list_path(spec[0][8:])))
    except (OSError, ValueError, TypeError):
        sys.exit("this list is not there any more")
LIVE = spec[0][5:] if len(spec) == 1 and spec[0].startswith('live:') else None  # internet radio: one stream, without an end
if LIVE:
    import sources
    _a = sources.live_address(LIVE)
    if not sources.track(_a):
        sys.exit("this radio station is not there any more")
    ordered, cached = True, {'files': [_a], 'titles': {_a: sources.track(_a)['title']}, 'rk': {}}
FOLDERS = [x[7:] for x in spec if x.startswith('folder:')]  # music in folders on this server: see folders.py
FSONGS = None  # the songs of those folders, in a station that plays music from Plex as well
if FOLDERS:
    import folders
    spec = [x for x in spec if not x.startswith('folder:')]
    try:
        _f, _n = folders.songs(FOLDERS)
    except LookupError as e:
        if not spec:
            sys.exit(str(e))
        _f, _n = {'files': [], 'titles': {}, 'rk': {}}, len(FOLDERS)
    if _n:
        print("folders not found (skipped): %d" % _n, flush=True)
    if spec:
        FSONGS = _f
        if cached:  # the folders are read at every start: only what Plex gave is taken from before
            _was = set(cached.get('fold') or [])
            cached['files'] = [f for f in cached['files'] if f not in _was]
    else:
        spec, cached = ['folder:'], _f
        if not cached['files']:
            sys.exit("no music in these folders")
ONLYFOLD = bool(FOLDERS) and FSONGS is None
if (SHOWS or RADIOS) and not spec:
    cached = {'files': [], 'titles': {}, 'rk': {}}  # only shows
EPS = {}
if SHOWS:
    import sources
    EPS, _gone = sources.items_of(SHOWS)
    if _gone:
        print("not followed any more (skipped): %d podcast%s" % (len(_gone), '' if len(_gone) == 1 else 's'), flush=True)
AIR = {}  # address: name of the internet radio stations
if RADIOS:
    import sources
    AIR = {a: t['title'] for a, t in ((a, sources.track(a)) for a in map(sources.live_address, RADIOS)) if t}
    if len(AIR) < len(RADIOS):
        print("radio stations not there any more (skipped): %d" % (len(RADIOS) - len(AIR)), flush=True)
if bookmode and '~' in bk:  # a show of another source, such as a podcast: it knows its own episodes
    import sources
    cached = sources.book(bk)
MOODF = radiocfg.MOOD_FIELDS


ASKED = {}  # library: what its songs were asked for with, and how many came


def songs(flt, b, paged=True):
    """The songs of one library with this Plex filter, for the station."""
    r = get_all(f'/all?type=10&{flt}', base=b) if paged else get(f'/all?type=10&{flt}', b)
    ASKED.setdefault(b, []).append((flt, len(r)))
    return r


def album_genre(ids, b):
    """The songs of one library whose album has one of these genres. Those that have it themselves came with track.genre already; in
    a big library that is nearly all of them, so they are not asked for again, if this Plex can tell the two apart."""
    def count(f):
        r = get(f'/all?type=10&{f}&X-Plex-Container-Start=0&X-Plex-Container-Size=0', b)
        return int(r.get('totalSize') or r.get('size') or 0)
    f, rest = f'album.genre={ids}', f'album.genre={ids}&track.genre!={ids}'
    n = count(f)
    return songs(rest if n > 1000 and count(f'{f}&track.genre={ids}') + count(rest) == n else f, b, False)


def leave_out(flt, b):
    """ratingKeys of the songs with this filter: only those the station would have, which can be a few of tens of thousands."""
    asked = ASKED.get(b)  # None: every song of this library, so everything with this filter counts
    if asked is not None and len(asked) <= 6:
        out, kind = set(), flt.split('=')[0]
        for f, n in asked:
            r = get_all(f'/all?type=10&{f}&{flt}', base=b)
            if n and len(r) >= n and kind in f:
                break  # every one of them: this Plex may take only one of two filters of a kind
            out.update(t.get('ratingKey') for t in r.iter('Track'))
        else:
            return out
    return {t.get('ratingKey') for t in get_all(f'/all?type=10&{flt}', base=b).iter('Track')}


def named_songs(entry, b, ask=lambda f, b: get_all(f'/all?type=10&{f}', base=b)):
    """The songs of an artist or album ('artist:Name', 'album:Title~Artist') in one library, guest songs of an artist included."""
    out = []
    f = radiocfg.named_filter(entry, lambda p: get(p, b))
    if f:
        out.append(ask(f, b))
    if entry.lstrip('-').startswith('artist:'):
        p, mine = radiocfg.named_guest(entry)
        r = ask(p.split('&', 1)[1], b)
        for t in list(r):
            if not mine(t):
                r.remove(t)
        out.append(r)
    return out


def excluded(xg, xs, xm=(), xn=()):
    """ratingKeys of tracks in these genres (xg), styles (xs) or moods (xm), or of these artists and albums (xn)."""
    ex = set()
    for b in sections():
        try:
            gkeys = {d.get('title'): d.get('key') for d in get('/genre', b).iter('Directory')}
            ids = ','.join(gkeys[g] for g in xg if g in gkeys)
            if ids:
                for f in ('track.genre', 'album.genre'):
                    ex |= leave_out(f'{f}={ids}', b)
            skeys = {d.get('title'): d.get('key') for d in get('/style', b).iter('Directory')}
            ids = ','.join(skeys[x] for x in xs if x in skeys)
            if ids:
                ex |= leave_out(f'album.style={ids}', b)
            if xm:
                mkeys = {d.get('title'): d.get('key') for d in get('/mood', b).iter('Directory')}
                ids = ','.join(mkeys[x] for x in xm if x in mkeys)
                for f in (MOODF if ids else ()):
                    ex |= leave_out(f'{f}={ids}', b)
            for e in xn:
                for r in named_songs(e, b):
                    ex.update(t.get('ratingKey') for t in r.iter('Track'))
        except OSError:
            pass
    return ex


def resumes():
    """Is this a restart that carries on with the song that was playing? Then the whole list is needed to find it."""
    try:
        d = json.load(open(CFG + '/resume.json'))
        return d.get('station') == name and time.time() - d.get('ts', 0) < 43200
    except (OSError, ValueError):
        return False


# A genre, style or mood can have many thousands of songs. It starts with a few of them, picked at random by Plex, and the
# rest comes behind them while the first one plays (fill, below)
QUICK = bool(tagname) and not os.environ.get('RADIO_WARM') and not resumes()
FEW = 40


def tag_songs(quick):
    """The songs with the genre, style or mood that was picked: all, or a few at random, from each library its share."""
    global QUICK
    kind = 'style' if stylemode else 'mood' if moodmode else 'genre'
    found = []
    for b in sections():
        try:
            tk = next((d.get('key') for d in get('/' + kind, b).iter('Directory') if d.get('title') == tagname), None)
            for f in (('album.style',) if stylemode else MOODF if moodmode else ('track.genre', 'album.genre')) if tk else ():
                p = f"/all?type=10&{f}={tk}"
                r = get(f"{p}&sort=random&X-Plex-Container-Start=0&X-Plex-Container-Size={FEW}", b) if quick else get_all(p, base=b)
                total = int(r.get('totalSize') or r.get('size') or 0)
                if f == 'album.genre':  # a song with a genre of its own goes by that
                    for t in list(r):
                        if t.find('Genre') is not None:
                            r.remove(t)
                found.append((r, total))
        except OSError:
            if b == BASE:
                raise
    if not found:
        sys.exit(f"{kind} not found in Plex: {tagname}")
    if quick:
        every = sum(n for _, n in found)
        QUICK = every > FEW  # else these are all of them
        for r, n in found if QUICK else ():
            for t in list(r)[max(1, round(FEW * n / every)):]:
                r.remove(t)
    return join([r for r, _ in found])


# station entries and their rules: see radiocfg (spec_rule)
LIMITS = radiocfg.LIMITS
TAGPRE = ('style:', 'mood:', '-') + LIMITS + radiocfg.NAMED
_xgen = lambda sp: [g[1:] for g in sp if g.startswith('-') and not g.startswith(('-style:', '-mood:', '-artist:', '-album:'))]
_rules = [r for r in map(radiocfg.spec_rule, spec if isinstance(spec, list) else []) if r]
RATING = [r for r in _rules if r[0] == 'rating']
YEARS = [r for r in _rules if r[0] == 'year']


def rated(t):
    """Does this track's rating (Plex: 0 to 10, half stars) match every rating rule of the station?"""
    try:
        r = float(t.get('userRating')) / 2
    except (TypeError, ValueError):
        return False
    return all(radiocfg.rule_ok(x, r) for x in RATING)


# a decade-style station: only a year range, optionally with exclusions. It is built from its own
# libraries (all their tracks, kept to the years read from the file tags), like any other station.
_decade = bool(spec) and isinstance(spec, list) and any(x.startswith(LIMITS) for x in spec) and all(x.startswith(LIMITS + ('-',)) for x in spec)
if cached:
    root = None
elif tagname:
    root = tag_songs(QUICK)
elif labelmode:
    root = get_all(f"/all?type=10&album.studio={urllib.parse.quote(lab)}")
elif albummode:
    root = ET.parse(urllib.request.urlopen(f"{PLEX}/library/metadata/{alk}/children?X-Plex-Token={tok}")).getroot()
elif artistmode:
    root = ET.parse(urllib.request.urlopen(f"{PLEX}/library/metadata/{ak}/allLeaves?X-Plex-Token={tok}")).getroot()
elif bookmode:
    root = ET.parse(urllib.request.urlopen(f"{PLEX}/library/metadata/{bk}/children?X-Plex-Token={tok}")).getroot()
elif spec and all(x.startswith('decade:') for x in spec):
    root = None
    for x in spec:
        r = get_all(f"/all?type=10&album.decade={int(x[7:])}")
        if root is None:
            root = r
        else:
            root.extend(list(r))
elif spec == ['*'] or _decade:
    parts = []
    for b in sections():
        try:  # with a rating rule: only the songs that have a rating (Plex: more than -1), the rule itself is looked at below
            parts.append(songs('track.userRating%3E%3E=-1', b) if RATING else get_all("/all?type=10", base=b))
        except OSError:
            if b == BASE:
                raise
    root = join(parts)
    _xg = _xgen(spec)
    _xs = [g[7:] for g in spec if g.startswith('-style:')]
    _xm = [g[6:] for g in spec if g.startswith('-mood:')]
    _xn = [g for g in spec if g.startswith(('-artist:', '-album:'))]
    if _decade and (_xg or _xs or _xm or _xn):
        _ex = excluded(_xg, _xs, _xm, _xn)
        for t in list(root):
            if t.get('ratingKey') in _ex:
                root.remove(t)
elif len(spec) == 1 and spec[0].startswith(('playlist:', 'ordered:')):
    root = ET.parse(urllib.request.urlopen(f"{PLEX}/playlists/{spec[0].split(':', 1)[1]}/items?X-Plex-Token={tok}")).getroot()
else:
    found, seen = [], set()
    genres = [g for g in spec if not g.startswith(TAGPRE)]
    xg = _xgen(spec)
    xs = [g[7:] for g in spec if g.startswith('-style:')]
    xm = [g[6:] for g in spec if g.startswith('-mood:')]
    styles = [g[6:] for g in spec if g.startswith('style:')]
    moods = [g[5:] for g in spec if g.startswith('mood:')]
    xn = [g for g in spec if g.startswith(('-artist:', '-album:'))]
    for b in sections():
        ASKED[b] = []
        try:
            keys = {d.get('title'): d.get('key') for d in get('/genre', b).iter('Directory')}
            have = [g for g in genres if g in keys]
            if have:
                ids = ','.join(keys[g] for g in have)
                found.append(songs(f'track.genre={ids}', b, False))
                ar = album_genre(ids, b)
                for t in list(ar):
                    if t.find('Genre') is not None:
                        ar.remove(t)
                found.append(ar)
                seen.update(have)
            if styles:
                skeys = {d.get('title'): d.get('key') for d in get('/style', b).iter('Directory')}
                shave = [x for x in styles if x in skeys]
                if shave:
                    found.append(songs(f"album.style={','.join(skeys[x] for x in shave)}", b))
                    seen.update('style:' + x for x in shave)
            if moods:
                mkeys = {d.get('title'): d.get('key') for d in get('/mood', b).iter('Directory')}
                mhave = [x for x in moods if x in mkeys]
                for f in (MOODF if mhave else ()):
                    found.append(songs(f"{f}={','.join(mkeys[x] for x in mhave)}", b))
                    seen.update('mood:' + x for x in mhave)
            for e in spec:
                if e.startswith(radiocfg.NAMED):
                    rs = [r for r in named_songs(e, b, songs) if len(r)]
                    found += rs
                    if rs:
                        seen.add(e)
        except OSError:
            if b == BASE:
                raise
    if xg or xs or xm or xn:
        ex = excluded(xg, xs, xm, xn)
        for r in found:
            for t in list(r):
                if t.get('ratingKey') in ex:
                    r.remove(t)
    missing = [g for g in spec if g not in seen and not g.startswith(('-',) + LIMITS)]
    if missing:
        print("not in Plex (skipped): " + ", ".join(missing), flush=True)
    if not found and not (FSONGS and FSONGS['files']):
        sys.exit("no tracks for this station")
    root = join(found) if found else ET.Element('MediaContainer')
if root is None:
    files = list(cached['files'])
else:
    files = list(dict.fromkeys(p.get('file') for t in root.iter('Track') if not RATING or rated(t)
                               for p in t.iter('Part') if p.get('file')))
    if spec == ['*'] or _decade or spec[0].startswith('decade:') or artistmode or labelmode:
        files = [f for f in files if f.startswith(radiocfg.music_paths())]
    if YEARS and not listmode:  # year rules, all of which a track must match (years read from file tags)
        try:
            yr = json.load(open(CFG + '/years.json'))
            files = [f for f in files if f in yr and yr[f][1] is not None and all(radiocfg.rule_ok(r, yr[f][1]) for r in YEARS)]
        except (OSError, ValueError):
            print("years.json missing: years ignored", flush=True)
_am = None
if artistmode:
    nm = None
    try:
        nm = open(CFG + '/artist-name').read().strip().lower()
        _am = json.load(open(CFG + '/cache/library.json' if os.path.exists(CFG + '/cache/library.json') else CFG + '/cache/all-music.json'))
    except (OSError, ValueError):
        _am = None
    if nm and _am:
        have = set(files)
        ends = tuple(nm + x for x in (' feat', ' ft', ' &', ' and ', ', ', ' x ', ' vs', ' with '))
        for x, t in _am['titles'].items():
            a = t.split(' - ', 1)[0].lower()
            if x not in have and (a == nm or a.startswith(ends)):
                files.append(x)
                have.add(x)
if ordered and root is not None:
    def _ok(t):
        try:
            return ((t.get('grandparentTitle') or '').lower(), (t.get('parentTitle') or '').lower(), int(t.get('parentIndex') or 0), int(t.get('index') or 0))
        except ValueError:
            return ('', '', 0, 0)
    if spec[0].startswith('ordered:'):  # a saved list plays in its own order, songs that come back included
        files = [p.get('file') for t in root.iter('Track') for p in t.iter('Part') if p.get('file')]
    else:  # album by album: only put in order here, so every rule above still counts
        rank = {}
        for t in sorted(root.iter('Track'), key=_ok):
            for p in t.iter('Part'):
                rank.setdefault(p.get('file'), len(rank))
        files.sort(key=lambda f: rank.get(f, len(rank)))
if LIBPATHS:
    files = [f for f in files if f.startswith(LIBPATHS + ('homewave://',))]  # other sources: see sources.py
if OPT['order'] == 'album' and root is None and spec and not ONLYFOLD and not spec[0].startswith('ordered:'):
    files.sort()  # album by album: the folders keep each album's tracks together and in order
FNEW = []  # songs that only the folders have
if FSONGS:
    _have = set(files)
    FNEW = [f for f in FSONGS['files'] if f not in _have]
    files += FNEW
if EPS:
    EPS = dict(list(EPS.items())[:max(1, len(files) // (OPT['every'] * (2 if AIR else 1)))]) if files else EPS
if AIR and not files and not EPS:
    files = list(AIR)  # only internet radio, one after the other
print("station", radiocfg.st_name(name), "-", len(files) + len(EPS), "tracks", flush=True)
if tagname and not files:
    sys.exit("no tracks for " + tagname)
if not ordered:
    random.shuffle(files)
if AIR and not set(files) <= set(AIR):
    files = sources.mix(files, sources.breaks(EPS, AIR), OPT['every'], ordered and not ONLYFOLD) if files else sources.mix(list(EPS), sources.breaks([], AIR), OPT['every'])
elif EPS:
    files = sources.mix(files, EPS, OPT['every'], ordered and not ONLYFOLD)

fresh = False
start = None  # an album picked from the song playing: carry on with that song, at its place in the album
if albummode:
    try:
        start = json.load(open(CFG + '/album-start'))
    except (OSError, ValueError):
        start = None
    try:
        os.remove(CFG + '/album-start')
    except OSError:
        pass
    # a picked album plays from its first track, or shuffled when shuffle was left on for albums; a restart
    # of the radio carries on where it was
    fresh = os.path.exists(CFG + '/album-fresh')
    try:
        os.remove(CFG + '/album-fresh')
    except OSError:
        pass
    if os.path.exists(CFG + '/album-shuffle'):
        random.shuffle(files)
resume = None
book = cache[:-5].replace('/cache/', '/resume-') + '.json'
if bookmode:
    book = CFG + '/resume-book-' + bk + '.json'
try:
    pb = bookmode or OPT['resume'] or (len(spec) == 1 and spec[0].startswith('ordered:'))
    r = json.load(open(book if pb else CFG + '/resume.json'))
    if not fresh and r.get('path') in files and (pb or (r.get('station') == name and time.time() - r.get('ts', 0) < 43200)):
        resume = r
except (OSError, ValueError):
    pass
if bookmode and '~' in bk:
    try:  # the episode picked
        start = json.load(open(CFG + '/show-start'))
        os.remove(CFG + '/show-start')
        if start.get('path') not in files and start.get('book') == bk:  # heard before: it is played all the same
            files.insert(0, start['path'])
    except (OSError, ValueError):
        pass
if start and start.get('path') in files:
    resume = {'path': start['path'], 'pos': float(start.get('pos') or 0)}
SPOTS = radiocfg.spots_load()
if albummode and fresh and not resume:
    # an album picked from a library tab that has a saved spot carries on from there
    _sp = next((v for k, v in SPOTS.items() if k != '_last' and isinstance(v, dict) and v.get('path') in files), None)
    if _sp:
        resume = {'path': _sp['path'], 'pos': float(_sp.get('pos') or 0)}
first = 0  # where in the list playback starts
if resume:
    if albummode:
        # the album keeps its order, so the playlist shows the song's place in it ("Track 7 of 10")
        first = files.index(resume['path'])
    elif ordered:
        i = files.index(resume['path'])
        files = files[i:] + files[:i]
    else:
        files.remove(resume['path'])
        files.insert(0, resume['path'])
    print("resuming", resume['path'], "at", int(resume['pos']), "s", flush=True)
CACHEFILES = [f for f in files if f not in EPS and f not in AIR]  # the full list goes to the cache; tracks skipped for saved spots only for now
SPOTSEEK = {}  # track -> position: albums with a saved spot start there when the station reaches them
if radiocfg.spot_wanted(name):
    _rd = os.path.dirname(resume['path']) if resume else None
    for k, v in SPOTS.items():
        if k == '_last' or k == _rd or not isinstance(v, dict) or v.get('path') not in files:
            continue
        i = files.index(v['path'])
        j = i
        while j > 0 and os.path.dirname(files[j - 1]) == k and files[j - 1] != (resume or {}).get('path'):
            j -= 1
        if j < i:  # the album's tracks before the spot were heard already
            del files[j:i]
            if first > j:
                first -= min(first, i) - j
        if float(v.get('pos') or 0) > 1:
            SPOTSEEK[v['path']] = float(v['pos'])
titles = {}
rk_cache = {}
if root is None:
    titles = cached['titles']
    rk_cache = cached['rk']
else:
    for t in root.iter('Track'):
        a = t.get('originalTitle') or t.get('grandparentTitle') or ''
        for p in t.iter('Part'):
            if p.get('file'):
                titles[p.get('file')] = (a + ' - ' if a else '') + (t.get('title') or '')
                rk_cache[p.get('file')] = t.get('ratingKey')
    if FSONGS:
        titles, rk_cache = {**FSONGS['titles'], **titles}, {**FSONGS['rk'], **rk_cache}
    json.dump({'files': CACHEFILES, 'titles': titles, 'rk': rk_cache, **({'fold': FNEW} if FNEW else {})}, open(cache + '.tmp', 'w'))
    os.replace(cache + '.tmp', cache)
if FSONGS:
    titles, rk_cache = {**FSONGS['titles'], **titles}, {**FSONGS['rk'], **rk_cache}
if ONLYFOLD:
    json.dump({'files': CACHEFILES, 'titles': titles, 'rk': rk_cache}, open(cache + '.tmp', 'w'))
    os.replace(cache + '.tmp', cache)
titles = dict(titles, **EPS, **AIR)
if _am:
    for x in files:
        if x not in titles and x in _am['titles']:
            titles[x] = _am['titles'][x]
        if x not in rk_cache and x in _am['rk']:
            rk_cache[x] = _am['rk'][x]
if os.environ.get('RADIO_WARM'):
    sys.exit(0)
if bookmode:
    open('/tmp/radio-book', 'w').write(bk)
else:
    try:
        os.remove('/tmp/radio-book')
    except OSError:
        pass
json.dump(titles, open('/tmp/radio-names.json', 'w'))
json.dump(rk_cache, open('/tmp/radio-rk.json', 'w'))
open('/tmp/radio.m3u', 'w').write('\n'.join(files))

def ask(cmd):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(3)
    s.connect(SOCK)
    s.sendall((json.dumps({"command": cmd, "request_id": 9}) + "\n").encode())
    buf = b''
    try:
        while True:
            chunk = s.recv(65536)
            if not chunk:
                return None
            buf += chunk
            for line in buf.split(b'\n'):
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get('request_id') == 9:
                    return d
    finally:
        s.close()

def send(cmd):
    print("send", cmd, flush=True)
    if LIVE and cmd[0] in ('playlist-next', 'playlist-prev'):  # the speaker's buttons go to the next internet station
        subprocess.Popen(['/opt/homewave/radio', cmd[0][9:]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    try:
        ask(cmd)
    except OSError:
        pass

def resume_seek():
    for _ in range(30):
        time.sleep(1)
        try:
            d = ask(["get_property", "path"])
            if d and d.get('data') == resume['path']:
                ask(["seek", resume['pos'], "absolute"])
                return
        except OSError:
            pass

_name = []
def dev_name():
    if not re.fullmatch(r'[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}', MAC or ''):
        return ''  # not a Bluetooth speaker: no buttons to listen to
    if not _name:
        r = subprocess.run(['bluetoothctl', 'info', MAC], capture_output=True, text=True)
        for l in r.stdout.splitlines():
            if l.strip().startswith('Name:'):
                _name.append(l.split(':', 1)[1].strip())
                break
    return _name[0] if _name else ''

def match_input(p):
    n = dev_name()
    try:
        return bool(n) and open(p).read().strip() == n + ' (AVRCP)'
    except OSError:
        return False

def find():
    for p in glob.glob('/sys/class/input/event*/device/name'):
        try:
            if match_input(p):
                return '/dev/input/' + p.split('/')[4]
        except OSError:
            pass

def listen():
    fmt = 'llHHi'
    size = struct.calcsize(fmt)
    while True:
        dev = find()
        if dev:
            try:
                with open(dev, 'rb') as f:
                    while True:
                        data = f.read(size)
                        if len(data) < size:
                            break
                        _, _, t, c, v = struct.unpack(fmt, data)
                        if t == 1 and v == 1 and c in KEYS:
                            send(KEYS[c])
            except OSError:
                pass
        time.sleep(5)

PREAMP = 0.0

def gain_elsewhere(path):
    """How much to turn a podcast or internet radio up or down, so it is as loud as the music. One not measured yet starts
    with a guess; it is measured in the background, and set right while it plays."""
    import sources
    src, gid, item = sources.parts(path)
    m = sources.kinds()[src]
    g, known = m.gain(gid, item)

    def work():
        try:
            new = m.measure(gid, item)
        except Exception as e:
            return print('loudness:', type(e).__name__, flush=True)
        if new is None:
            return
        _gains[path] = new
        for i in range(1, 21):  # over two seconds, if it is on now
            try:
                if (ask(['get_property', 'path']) or {}).get('data') != path:
                    return
                send(set_level(round(g + (new - g) * i / 20, 2)))
            except OSError:
                return
            time.sleep(.1)
        print('measured: gain', new, 'dB', flush=True)
    if not known and not os.environ.get('RADIO_WARM'):
        threading.Thread(target=work, daemon=True).start()
    return g


def gain_for(path):
    if path.startswith(('homewave://podcasts/', 'homewave://radio/')):
        try:
            return gain_elsewhere(path)
        except Exception as e:
            print('loudness:', type(e).__name__, flush=True)
            return -2.0
    if path.startswith('homewave://'):
        import sources
        try:
            return sources.gain(path)
        except Exception as e:
            print('loudness:', type(e).__name__, flush=True)
            return -4.0
    k = rk_cache.get(path)
    if not k:
        try:
            k = json.load(open('/tmp/radio-rk.json')).get(path)
        except (OSError, ValueError):
            k = None
    if not k:
        import folders  # not in Plex: a song from a folder says for itself how loud it is
        return folders.gain(path)
    try:
        r = ET.parse(urllib.request.urlopen(f"{PLEX}/library/metadata/{k}?X-Plex-Token={tok}", timeout=3)).getroot()
    except Exception:
        return 0.0
    for s in r.iter('Stream'):
        if s.get('streamType') == '2' and s.get('gain'):
            g = float(s.get('gain')) + PREAMP
            pk = float(s.get('peak') or 0)
            if pk > 0:
                g = min(g, -20 * math.log10(pk))
            return g
    return 0.0

_gains = {}
def gain_cached(path):
    if path not in _gains:
        _gains[path] = gain_for(path)
    return _gains[path]

def prefetch(path):
    try:
        i = files.index(path)
    except ValueError:
        return
    for j in (i + 1, i - 1):
        gain_cached(files[j % len(files)])

def set_level(g):
    """What to tell the player to play this many dB louder or softer. (The decks know which mpv they have.)"""
    return ['set_property', 'volume-gain', g] if DECKS or deck.has_gain() else ['set_property', 'volume', deck.as_volume(g)]


def normalize():
    while True:
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(SOCK)
            s.sendall(b'{"command":["observe_property",1,"path"]}\n')
            buf = b''
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get('event') == 'property-change' and d.get('name') == 'path' and d.get('data'):
                        t0 = time.time()
                        g = gain_cached(d['data'])
                        s.sendall((json.dumps({"command": set_level(g)}) + "\n").encode())
                        print("gain", round(g, 2), "dB", round((time.time() - t0) * 1000), "ms", flush=True)
                        threading.Thread(target=prefetch, args=(d['data'],), daemon=True).start()
                    elif d.get('error') not in (None, 'success'):
                        print("mpv error", d, flush=True)
        except OSError:
            pass
        time.sleep(2)

HOLD, hold_sink = radiocfg.HOLD, radiocfg.hold_sink
HELD = [False]


def keep_sink():
    """Keep the music on the picked speaker. Follows a change of speaker without a restart; while the
    speaker is gone, the music waits paused on the silent output."""
    run = lambda *a: subprocess.run(['pactl', 'list', 'short'] + list(a), capture_output=True, text=True, timeout=5).stdout
    def check():
        global MAC
        dev = radiocfg.speaker_dev()
        if dev and dev != MAC:
            print("speaker changed:", MAC, "->", dev, flush=True)
            MAC = dev
            _name.clear()
        want = web_sink(False) if MAC == 'web' or os.path.exists(os.path.expanduser('~/Homewave/listen')) else sink_for(MAC)
        sinks = {p[0]: p[1] for p in (l.split('\t') for l in run('sinks').splitlines()) if len(p) > 1}
        # the silent output is the fallback: when a speaker's output disappears (it turns off, or its codec
        # changes), the sound system moves the music to the fallback, so never to another speaker
        if HOLD in sinks.values():
            d = subprocess.run(['pactl', 'get-default-sink'], capture_output=True, text=True, timeout=5).stdout.strip()
            if d != HOLD:
                subprocess.run(['pactl', 'set-default-sink', HOLD], capture_output=True, timeout=5)
        web = want == radiocfg.WEB[0]  # one of the two can be away for a moment, while it gets the rate of the next song
        gone = not want or not any(x in sinks.values() for x in (radiocfg.WEB if web else (want,)))
        if gone:
            want = HOLD
            if HOLD not in sinks.values():
                hold_sink()
                sinks = {p[0]: p[1] for p in (l.split('\t') for l in run('sinks').splitlines()) if len(p) > 1}
        mpv = {p[0] for p in (l.split('\t') for l in run('clients').splitlines()) if len(p) > 2 and p[2].strip() == 'mpv'}
        ours = [p for p in (l.split('\t') for l in run('sink-inputs').splitlines()) if len(p) > 2 and p[2] in mpv]
        if not gone and want.startswith('bluez_output') and any(sinks.get(p[1]) != want for p in ours):
            # a Bluetooth speaker just came: first put it on the right codec, then move the music there,
            # so the codec change does not break up the music once it plays
            try:
                if radiocfg.bt_set_best(MAC):
                    return
            except Exception as e:
                print('bt codec error:', e, flush=True)
        if gone and ours and not HELD[0]:
            try:
                playing = not (ask(['get_property', 'pause']) or {}).get('data')
            except OSError:
                playing = False
            if playing:  # only resume later what was playing; a pause by the listener stays
                send(['set_property', 'pause', True])
                HELD[0] = True
                print("speaker output gone: paused on the silent output", flush=True)
        place = web_place([p[0] for p in ours]) if web and not gone else {}
        for p in ours:
            to = place.get(p[0], want)
            if sinks.get(p[1]) != to and to in sinks.values():
                subprocess.run(['pactl', 'move-sink-input', p[0], to], timeout=5)
                print("moved audio to", to, "from", sinks.get(p[1]), flush=True)
        rate = 0 if gone or want == 'radio_web' else radiocfg.line_rate(MAC)
        try:
            now = (ask(['get_property', 'audio-samplerate']) or {}).get('data')
        except OSError:
            now = rate
        if now is not None and now != rate:
            send(['set_property', 'audio-samplerate', rate])
        if not gone and HELD[0]:
            HELD[0] = False
            send(['set_property', 'pause', False])
            print("speaker back: playing", flush=True)
    import select
    try:
        hold_sink()
    except Exception as e:
        print("hold_sink:", e, flush=True)
    while True:
        try:
            ev = subprocess.Popen(['pactl', 'subscribe'], stdout=subprocess.PIPE, text=True)
            check()
            spk = CFG + '/speaker'
            mt = lambda: os.path.getmtime(spk) if os.path.exists(spk) else 0
            seen = mt()
            while ev.poll() is None:
                r, _, _ = select.select([ev.stdout], [], [], 1.0)
                hit = False
                while r:  # gather a burst of events, then look once
                    line = ev.stdout.readline()
                    if not line:
                        break
                    hit = hit or 'sink-input' in line or ' on sink #' in line
                    r, _, _ = select.select([ev.stdout], [], [], 0.3)
                if mt() != seen:  # another speaker was picked
                    seen = mt()
                    hit = True
                if hit:
                    check()
        except Exception as e:
            print("keep_sink:", e, flush=True)
        time.sleep(2)

# a line out set to one rate gets every song at that rate; 0 is each song at its own rate
RATE0 = 0 if SINK == 'pulse/radio_web' else radiocfg.line_rate(MAC)
threading.Thread(target=keep_sink, daemon=True).start()


def reset_output():
    """Stop and start the speaker's output in the sound system."""
    name = None if MAC == 'web' or os.path.exists(CFG + '/listen') else sink_for(MAC)
    for v in ('1', '0') if name else ():
        subprocess.run(['pactl', 'suspend-sink', name, v], capture_output=True, timeout=5)
        time.sleep(0.5)


def watch_output():
    deck.unstick(lambda p: (ask(['get_property', p]) or {}).get('data'), send, reset_output, lambda m: print(m, flush=True),
                 dead=lambda: subprocess.run(['systemctl', '--user', 'restart', '--no-block', 'homewave']))


threading.Thread(target=watch_output, daemon=True).start()
threading.Thread(target=listen, daemon=True).start()  # Bluetooth speaker buttons; idle for other speakers
# stations: two decks that crossfade; audiobooks and albums: one player, as before
def fill():
    """The rest of a genre, style or mood, added behind the few songs it started with."""
    try:
        have, more, tt, rk = set(files), [], {}, {}
        for t in tag_songs(False).iter('Track'):
            a = t.get('originalTitle') or t.get('grandparentTitle') or ''
            for p in t.iter('Part'):
                f = p.get('file')
                if f and f not in have and (not LIBPATHS or f.startswith(LIBPATHS)):
                    have.add(f)
                    more.append(f)
                    tt[f], rk[f] = (a + ' - ' if a else '') + (t.get('title') or ''), t.get('ratingKey')
        random.shuffle(more)
        for _ in range(120):  # until the player is there
            try:
                if (ask(['get_property', 'playlist-count']) or {}).get('data'):
                    break
            except OSError:
                pass
            time.sleep(.25)
        if open(CFG + '/station').read().strip() != name:
            return  # something else was picked meanwhile
        for p, new in (('/tmp/radio-names.json', tt), ('/tmp/radio-rk.json', rk)):
            d = json.load(open(p))
            json.dump({**new, **d}, open(p + '.tmp', 'w'))
            os.replace(p + '.tmp', p)
        rk_cache.update(rk)
        open('/tmp/radio-fill.m3u', 'w').write('\n'.join(more))
        ask(['loadlist', '/tmp/radio-fill.m3u', 'append'])
        files.extend(more)
        open('/tmp/radio.m3u', 'w').write('\n'.join(files))
        json.dump({'files': files, 'titles': {**titles, **tt}, 'rk': rk_cache}, open(cache + '.tmp', 'w'))
        os.replace(cache + '.tmp', cache)
        print("station", radiocfg.st_name(name), "- now", len(files), "tracks", flush=True)
    except Exception as e:
        print("the rest of the list:", type(e).__name__, flush=True)


if QUICK:
    threading.Thread(target=fill, daemon=True).start()
DECKS = not bookmode and len(files) > 1
if not DECKS:
    threading.Thread(target=normalize, daemon=True).start()  # the decks set the level themselves
if resume and not resume['path'].startswith('homewave://'):  # those start at their place by themselves
    threading.Thread(target=resume_seek, daemon=True).start()


def spot_seek():
    """When the station reaches an album with a saved spot, start that track at the spot."""
    last = None
    while SPOTSEEK:
        time.sleep(1)
        try:
            d = ask(["get_property", "path"])
        except OSError:
            continue
        p = d.get('data') if d else None
        if p and p != last:
            last = p
            if p in SPOTSEEK and not (resume and p == resume['path']):
                time.sleep(0.5)
                ask(["seek", SPOTSEEK.pop(p), "absolute"])


if SPOTSEEK:
    threading.Thread(target=spot_seek, daemon=True).start()
SCRIPT = '--script=/opt/homewave/homewave.lua'  # opens the songs of sources other than Plex
def _talk(p):
    import sources
    return sources.keeps_place(p) or p in AIR


if DECKS:
    # all but audiobooks play on two decks, so songs can crossfade (deck.py)
    sys.exit(deck.run(SOCK, ['--no-video', SCRIPT, '--really-quiet', '--audio-device=' + SINK, '--audio-samplerate=%d' % RATE0], '/tmp/radio.m3u', files,
                      first, gain_cached, radiocfg.crossfade, skip=lambda p: p in SPOTSEEK, solo=lambda p: p.startswith('homewave://') and _talk(p),
                      log=lambda m: print(m, flush=True), timed=lambda p: p in AIR))
subprocess.run(['mpv', '--no-video', SCRIPT, '--really-quiet', '--audio-device=' + SINK, '--audio-samplerate=%d' % RATE0, '--input-ipc-server=' + SOCK, '--playlist=/tmp/radio.m3u', '--ytdl=no', '--loop-playlist=' + ('force' if LIVE else 'inf'), '--playlist-start=' + str(first), *deck.level(gain_cached(files[first]))])
