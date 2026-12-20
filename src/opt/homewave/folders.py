"""Homewave: stations from folders of music on this server, for music that is not in Plex or not tagged well.

Off until a main folder is set on the server itself ("music_root" in config.json, with homewave-setup folders); no
web page request can set it. A station holds folder:ID for each folder it plays, its subfolders included. The ID is
made from the folder's place under the main folder, and is all the web page ever sends: never a path.

Only files of the kinds in KINDS are ever listed or played. Links, hidden files and hidden folders are left out, so
nothing outside the main folder can be reached. Songs play as files, like those of Plex: what Plex also has keeps
its rating there. Titles come from the files' tags, or else from their names, and are kept in cache/folders.json."""
import fcntl, hashlib, json, math, os, re, subprocess, threading, time
import radiocfg

KINDS = ('.mp3', '.flac', '.m4a', '.aac', '.ogg', '.opus', '.wav', '.alac', '.aiff', '.wma')
ENTRY = 'folder:'  # in a station: folder:ID
INDEX = radiocfg.CFG + '/cache/folders.json'
GAINS = radiocfg.CFG + '/cache/folder-gain.json'
COVERS = ('cover', 'folder', 'front', 'album')
LEVEL, UNKNOWN = -18, -14  # LUFS: as loud as Plex makes its music; what a song is taken for when it cannot be measured


def root():
    """The main folder, or '' when folder stations are off."""
    r = radiocfg.fresh().get('music_root')
    if not isinstance(r, str) or not os.path.isabs(r):
        return ''
    r = os.path.realpath(r)
    return '' if r == '/' else r


def fid(rel):
    return hashlib.sha256(rel.encode('utf-8', 'surrogateescape')).hexdigest()[:12]


def ids(spec):
    """The folders a station plays, by ID."""
    return [x[len(ENTRY):] for x in spec or [] if isinstance(x, str) and x.startswith(ENTRY)]


def _plain(name):
    return not name.startswith(('.', '@', '#')) and '\n' not in name and '\r' not in name


def _song(name):
    return _plain(name) and os.path.splitext(name)[1].lower() in KINDS


def natural(text):
    """Sorts 2 before 10."""
    return [(0, int(x), '') if x.isdecimal() else (1, 0, x) for x in re.split(r'(\d+)', text.lower()) if x]


def _order(rel):
    return [natural(x) for x in rel.split('/')]


def _walk(top, rel=''):
    """(folder, [songs]) of a folder and all below it, as places under the main folder. Links are never followed."""
    todo = [rel]
    while todo:
        r = todo.pop()
        songs = []
        try:
            with os.scandir(os.path.join(top, r)) as it:
                for e in it:
                    p = f'{r}/{e.name}' if r else e.name
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            if _plain(e.name):
                                todo.append(p)
                        elif _song(e.name) and e.is_file(follow_symlinks=False):
                            songs.append(p)
                    except OSError:
                        pass
        except OSError:  # not ours to read, or gone
            continue
        yield r, songs


def walk_count(top):
    """(songs, folders with songs, what this user may not read) below a folder, for homewave-setup."""
    n = f = shut = 0
    for r, songs in _walk(top):
        p = os.path.join(top, r)
        if not os.access(p, os.R_OK | os.X_OK):
            shut += 1
        shut += sum(not os.access(os.path.join(top, x), os.R_OK) for x in songs)
        n, f = n + len(songs), f + bool(songs)
    return n, f, shut


_seen = {'root': None, 't': 0, 'rows': []}
_lock = threading.Lock()


def listing(old=60):
    """Every folder with music in it or below it: [{id, rel, n}], with n counting its subfolders too."""
    top = root()
    if not top:
        return []
    with _lock:
        if _seen['root'] != top or time.time() - _seen['t'] > old:
            n = {}
            for r, songs in _walk(top):
                while songs:
                    n[r] = n.get(r, 0) + len(songs)
                    if not r:
                        break
                    r = r.rpartition('/')[0]
            _seen.update(root=top, t=time.time(), rows=[{'id': fid(r), 'rel': r, 'n': n[r]} for r in sorted(n, key=_order)])
        return _seen['rows']


def inside(path):
    """Is this a song in the main folder that may be played? Looked at again each time, in the file system itself."""
    top = root()
    return bool(top) and isinstance(path, str) and path.startswith(top + '/') and _song(os.path.basename(path)) \
        and os.path.realpath(path) == path and os.path.isfile(path)


def rel_of(path):
    """A song's place under the main folder, or '' when it is not from there."""
    top = root()
    return path[len(top) + 1:] if top and isinstance(path, str) and path.startswith(top + '/') else ''


# ---------------------------------------------------------------- titles

_idx = [None, {}]


def index():
    """{place under the main folder: [changed, size, artist, title]} of the songs stations have read."""
    try:
        s = os.stat(INDEX)
        if _idx[0] != (s.st_mtime_ns, s.st_size):
            d = json.load(open(INDEX))
            _idx[:] = [(s.st_mtime_ns, s.st_size), d['songs'] if d.get('root') == root() else {}]
    except (OSError, ValueError, KeyError, AttributeError):
        return {}
    return _idx[1]


def _save(path, fn, empty):
    """Change one of the files in cache/, one program at a time."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.lock', 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            d = json.load(open(path))
        except (OSError, ValueError):
            d = empty
        d = fn(d)
        with open(path + '.tmp', 'w') as f:
            json.dump(d, f)
        os.replace(path + '.tmp', path)


def from_name(rel):
    """(artist, title) from a file's name: '03 - Artist - Song.mp3'. The artist can be ''."""
    t = os.path.splitext(os.path.basename(rel))[0].replace('_', ' ')
    t = re.sub(r'^\s*(\d{1,3}\s*[.)-]\s*|\d-\d\d\s+|0\d\s+)(?=\S)', '', t)
    t = ' '.join(t.split()) or os.path.basename(rel)
    a, dash, b = t.partition(' - ')
    return (a.strip(), b.strip()) if dash and a.strip() and b.strip() else ('', t)


def _clean(v):
    v = v[0] if isinstance(v, (list, tuple)) and v else v
    v = getattr(v, 'text', v)
    v = v[0] if isinstance(v, (list, tuple)) and v else v
    return ' '.join(str(v or '').split())[:300]


def _tags(path, rel):
    import mutagen
    a = t = ''
    try:
        m = mutagen.File(path, easy=True)
        g = m.tags if m is not None and m.tags is not None else {}
        get = lambda *ks: next((x for x in (_clean(g[k]) for k in ks if k in g) if x), '')
        a, t = get('artist', 'TPE1', 'Author', 'albumartist'), get('title', 'TIT2', 'Title')
    except Exception:  # a damaged file: its name will do
        pass
    return [a, t] if t else list(from_name(rel)) if not a else [a, from_name(rel)[1]]


def songs(want):
    """What a station plays, for radio.py: {files, titles, rk} of these folders (IDs) in order, and how many are gone."""
    top = root()
    if not top:
        raise LookupError('folder stations are not set up: run homewave-setup folders on the server')
    if not os.path.isdir(top):
        raise LookupError('the main music folder cannot be reached')
    rows = {x['id']: x['rel'] for x in listing()}
    gone = [i for i in want if i not in rows]
    found, old, new = {}, index(), {}
    for i in want:
        if i in rows:
            for _, names in _walk(top, rows[i]):
                found.update(dict.fromkeys(names))
    try:
        lib = json.load(open(radiocfg.CFG + '/cache/library.json'))
        lib, known = lib.get('rk') or {}, lib.get('titles') or {}
    except (OSError, ValueError, AttributeError):
        lib, known = {}, {}

    def keep(rows):
        def put(d):
            if d.get('root') != top:
                d = {'root': top, 'songs': {}}
            d['songs'] = {r: v for r, v in {**d['songs'], **rows}.items() if r in found or os.path.exists(os.path.join(top, r))}
            return d
        _save(INDEX, put, {})
    titles, t = {}, time.time()
    for r in found:
        p = os.path.join(top, r)
        try:
            p.encode()  # a name that is not proper text cannot be put in the lists
            s = os.stat(p)
            if not os.access(p, os.R_OK):
                continue
        except (OSError, UnicodeError):
            continue
        if p in lib and known.get(p):  # Plex has read it already
            titles[p] = known[p]
            continue
        o = old.get(r)
        if not o or o[:2] != [int(s.st_mtime), s.st_size]:
            o = new[r] = [int(s.st_mtime), s.st_size] + _tags(p, r)
            if time.time() - t > 30:  # a large collection, read for the first time: nothing is read twice
                keep(new)
                new, t = {}, time.time()
        titles[p] = _name(o)
    if new:
        keep(new)
    files = [os.path.join(top, r) for r in sorted(found, key=_order) if os.path.join(top, r) in titles]
    return {'files': files, 'titles': titles, 'rk': {f: lib[f] for f in files if f in lib}}, len(gone)


def _name(v):
    return ' - '.join(x for x in v[2:4] if x)


def title(path):
    """'Artist - Title' of a song from a folder, or '' when it is not one."""
    r = rel_of(path)
    v = index().get(r) if r else None
    return _name(v) if v else ''


def track(path):
    """(artist, title) of a song from a folder, or None."""
    r = rel_of(path)
    v = index().get(r) if r else None
    return (v[2], v[3]) if v else None


# ---------------------------------------------------------------- covers

def cover(i):
    """(type, picture) for a song, by the ID of its place: the one in the file, or else the one in its folder."""
    r = next((r for r in index() if fid(r) == i), None)
    p = os.path.join(root(), r) if r else ''
    if not p or not inside(p):
        return None
    b = None
    try:
        import mutagen
        m = mutagen.File(p)
        if getattr(m, 'pictures', None):
            b = m.pictures[0].data
        elif m is not None and m.tags is not None:
            g = m.tags
            if hasattr(g, 'getall') and g.getall('APIC'):
                b = g.getall('APIC')[0].data
            elif 'covr' in g:
                b = bytes(g['covr'][0])
            elif 'metadata_block_picture' in g:
                import base64
                from mutagen.flac import Picture
                b = Picture(base64.b64decode(g['metadata_block_picture'][0])).data
    except Exception:
        b = None
    if not b:
        try:
            for e in sorted(os.scandir(os.path.dirname(p)), key=lambda e: e.name):
                n, x = os.path.splitext(e.name.lower())
                if n in COVERS and x in ('.jpg', '.jpeg', '.png', '.webp') and e.is_file(follow_symlinks=False) and e.stat().st_size < 12 << 20:
                    b = open(e.path, 'rb').read()
                    break
        except OSError:
            pass
    kind = next((t for s, t in ((b'\xff\xd8\xff', 'image/jpeg'), (b'\x89PNG', 'image/png'), (b'GIF8', 'image/gif'), (b'RIFF', 'image/webp'))
                 if b and b.startswith(s)), None)
    return (kind, b) if kind else None


# ---------------------------------------------------------------- loudness

def _tagged(m):
    """The gain written in the file by other programs (ReplayGain), kept from clipping."""
    v = {}
    for k in (m.tags or {}) if m is not None else ():
        k = k[0] if isinstance(k, tuple) else k
        for w in ('gain', 'peak'):
            if f'replaygain_track_{w}' in str(k).lower():
                x = m.tags[k]
                x = x[0] if isinstance(x, (list, tuple)) and x else x
                x = bytes(x).decode('ascii', 'ignore') if isinstance(x, (bytes, bytearray)) else _clean(x)
                n = re.search(r'[-+]?\d+(\.\d+)?', x)
                if n:
                    v[w] = float(n.group(0))
    if 'gain' not in v or not -30 < v['gain'] < 20:
        return None
    return min(v['gain'], -20 * math.log10(v['peak'])) if v.get('peak', 0) > 0 else min(v['gain'], 0)


def _measure(path, secs):
    """How loud a song is, from three pieces of it: much quicker than all of a long recording."""
    at = [secs * x for x in (.2, .5, .8)] if secs and secs > 90 else [0]
    got = []
    for a in at:
        try:
            r = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-ss', '%.1f' % a, '-t', '15' if len(at) > 1 else '90', '-i', 'file:' + path,
                                '-vn', '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True, errors='replace', timeout=20).stderr
        except (OSError, subprocess.SubprocessError):
            continue
        v = re.findall(r'I:\s+(-?[\d.]+) LUFS', r)
        if v and -60 < float(v[-1]) < 0:
            got.append(10 ** (float(v[-1]) / 10))
    return 10 * math.log10(sum(got) / len(got)) if got else None


def gain(path):
    """How much to turn a song from a folder down (or up, when its file says so), so it is as loud as the rest."""
    r = rel_of(path)
    if not r or not inside(path):
        return 0.0
    when = int(os.stat(path).st_mtime)
    try:
        c = json.load(open(GAINS)).get(path)
        if c and c[0] == when:
            return c[1]
    except (OSError, ValueError):
        pass
    import mutagen
    try:
        m = mutagen.File(path)
    except Exception:
        m = None
    g = _tagged(m)
    if g is None:
        v = _measure(path, getattr(getattr(m, 'info', None), 'length', 0))
        g = max(-15, min(0, LEVEL - (UNKNOWN if v is None else v)))
    g = round(g, 2)
    _save(GAINS, lambda d: {**(d if len(d) < 50000 else {}), path: [when, g]}, {})
    return g
