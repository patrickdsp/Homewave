"""Homewave: stations from folders of music on this server, for music that is not in Plex or not tagged well.

Off until a music folder is added ("music_folders" in config.json), in Settings on the web page or with homewave-setup
folders. There can be several, on any drive or mount. A station holds folder:ID for each folder it plays, its subfolders
included. The ID is made from the folder's path and is all the web page ever sends, also when it looks through the
drives for a folder to add: never a path.

Only files of the kinds in KINDS are ever listed or played. Links, hidden files and hidden folders are left out, so
nothing outside the music folders can be reached. Songs play as files, like those of Plex: what Plex also has keeps
its rating there. Titles come from the files' tags, or else from their names, and are kept in cache/folders.json."""
import fcntl, hashlib, json, math, os, re, subprocess, threading, time
import radiocfg

KINDS = ('.mp3', '.flac', '.m4a', '.aac', '.ogg', '.opus', '.wav', '.alac', '.aiff', '.wma')
ENTRY = 'folder:'  # in a station: folder:ID
INDEX = radiocfg.CFG + '/cache/folders.json'
PLACES = radiocfg.CFG + '/cache/folder-places.json'  # {ID: path}, so a station starts without reading every drive
GAINS = radiocfg.CFG + '/cache/folder-gain.json'
COVERS = ('cover', 'folder', 'front', 'album')
LEVEL, UNKNOWN = -18, -14  # LUFS: as loud as Plex makes its music; what a song is taken for when it cannot be measured


def roots():
    """The music folders; none: folder stations are off."""
    c = radiocfg.fresh()
    r = c.get('music_folders')
    r = r if isinstance(r, list) else [c.get('music_root')]
    r = [os.path.realpath(x) for x in r if isinstance(x, str) and os.path.isabs(x)]
    return [x for x in dict.fromkeys(r) if x != '/']


def root_of(path):
    """The music folder a path is in, or ''."""
    return next((r for r in roots() if isinstance(path, str) and _in(path, r)), '')


def _in(path, top):
    return path == top or path.startswith(top + '/')


def labels():
    """{music folder: the name it is shown by}: its own, with the drive's when two are called the same."""
    rs, out = roots(), {}
    for r in rs:
        n, up = os.path.basename(r), os.path.basename(os.path.dirname(r))
        if any(x != r and os.path.basename(x) == n for x in rs):
            n += f' ({up or "/"})'
        while n in out.values():
            n += '\u2009'
        out[r] = n
    return out


def fid(path):
    return hashlib.sha256(path.encode('utf-8', 'surrogateescape')).hexdigest()[:12]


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


def _walk(top):
    """(folder, [songs]) of a folder and all below it, as full paths. Links are never followed."""
    todo = [top]
    while todo:
        r = todo.pop()
        songs = []
        try:
            with os.scandir(r) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            if _plain(e.name):
                                todo.append(e.path)
                        elif _song(e.name) and e.is_file(follow_symlinks=False):
                            songs.append(e.path)
                    except OSError:
                        pass
        except OSError:  # not ours to read, or gone
            continue
        yield r, songs


def walk_count(top):
    """(songs, folders with songs, what this user may not read) below a folder, for homewave-setup."""
    n = f = shut = 0
    for r, songs in _walk(top):
        if not os.access(r, os.R_OK | os.X_OK):
            shut += 1
        shut += sum(not os.access(x, os.R_OK) for x in songs)
        n, f = n + len(songs), f + bool(songs)
    return n, f, shut


_seen = {'roots': None, 't': 0, 'rows': []}
_lock = threading.Lock()


def listing(old=60):
    """Every folder with music in it or below it: [{id, rel, n}], with n counting its subfolders too. The music folders
    themselves are the first level."""
    tops = labels()
    if not tops:
        return []
    with _lock:
        if _seen['roots'] != tops or time.time() - _seen['t'] > old:
            n, rel = {}, {}
            for top, name in tops.items():
                for r, songs in _walk(top):
                    while songs:
                        n[r] = n.get(r, 0) + len(songs)
                        rel[r] = name + r[len(top):]
                        if r == top:
                            break
                        r = os.path.dirname(r)
            _seen.update(roots=tops, t=time.time(), rows=[{'id': fid(r), 'rel': rel[r], 'n': n[r]} for r in sorted(n, key=lambda r: _order(rel[r]))])
            new = {fid(r): r for r in n}
            _save(PLACES, lambda d: {**{i: r for i, r in d.items() if root_of(r)}, **new}, {})
        return _seen['rows']


def inside(path):
    """Is this a song in a music folder that may be played? Looked at again each time, in the file system itself."""
    return bool(root_of(path)) and _song(os.path.basename(path)) and os.path.realpath(path) == path and os.path.isfile(path)


def place(path):
    """Where a song is, from its music folder on; '' when it is not from there."""
    top = root_of(path)
    return '' if not top else path[len(top) + 1:] if len(roots()) == 1 else labels()[top] + path[len(top):]


# ---------------------------------------------------------------- the music folders themselves

def drives():
    """Where the web page may look for a music folder: the drives and mounts, and the usual places for music."""
    out = []
    try:
        for ln in open('/proc/self/mounts'):
            dev, at, kind = ln.split()[:3]
            at = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), at)
            if kind != 'autofs' and (dev.startswith('/dev/') or ':' in dev or dev.startswith('//') or kind in ('zfs', 'btrfs', 'virtiofs', '9p')) \
                    and at != '/' and not re.match(r'/(boot|efi|etc|home|proc|root|snap|sys|dev|tmp|usr|var)(/|$)', at) and os.path.isdir(at):
                out.append(at)
    except (OSError, ValueError):
        pass
    mounts = set(out)
    for at in ('/mnt', '/media', '/srv', os.path.expanduser('~/Music')):
        try:
            if at not in mounts and any(e.is_dir(follow_symlinks=False) and _plain(e.name) and e.path not in mounts for e in os.scandir(at)):
                out.append(at)
        except OSError:
            pass
    return sorted(dict.fromkeys(os.path.realpath(x) for x in out))


_given = {}  # what the web page has been shown, by ID: nothing else can be asked for


def browse(i=''):
    """The drives, or the folders in one of them: {id, path, rows: [[id, name]], up}. None when it is not there."""
    ds = drives()
    if not i:
        rows, here, up = [(d, d) for d in ds], '', ''
    else:
        here = _given.get(i, '')
        if not any(_in(here, d) for d in ds) or os.path.realpath(here) != here:
            return None
        try:
            rows = sorted(((e.path, e.name) for e in os.scandir(here) if _plain(e.name) and e.is_dir(follow_symlinks=False)), key=lambda x: natural(x[1]))
        except OSError:
            rows = []
        up = os.path.dirname(here)
        up = fid(up) if here not in ds and any(_in(up, d) for d in ds) else ''
        _given.setdefault(up, os.path.dirname(here)) if up else None
    if len(_given) > 50000:
        _given.clear()
    _given.update({fid(p): p for p, _ in rows})
    if here:
        _given[i] = here
    ok = [(p, n) for p, n in rows if _text(p)]
    return {'id': i, 'path': here, 'up': up, 'rows': [[fid(p), n] for p, n in ok]}


def _text(p):
    try:
        return bool(p.encode())
    except UnicodeError:
        return False


def add(path):
    """Make a folder a music folder; what was wrong, or ''."""
    path, rs = os.path.realpath(path), roots()
    if path == '/':
        return 'Pick a folder, not / itself'
    if not os.path.isdir(path):
        return 'There is no such folder, or Homewave may not look in it'
    if not os.access(path, os.R_OK | os.X_OK):
        return 'Homewave may not read this folder'
    top = next((r for r in rs if _in(path, r)), '')
    if top:
        return 'This folder is already added' if top == path else f'It is already in {top}'
    _keep([r for r in rs if not _in(r, path)] + [path])  # it takes the place of those in it; stations keep working
    return ''


def add_id(i):
    """The same, for a folder the web page has been shown."""
    b = browse(i) if i else None
    return add(b['path']) if b else 'This folder is not there any more'


def remove(i):
    """Stop using a music folder, by ID. The music itself is left alone."""
    _keep([r for r in roots() if fid(r) != i])


def _keep(rs):
    c = radiocfg.load()
    c['music_folders'] = rs
    c.pop('music_root', None)
    radiocfg.save(c)


def upgrade():
    """The test versions of 2.3.0 had one main folder, and IDs made from the place under it."""
    c = radiocfg.load()
    if 'music_root' not in c:
        return
    rs = roots()
    if rs and not os.path.isdir(rs[0]):
        return  # the drive is away: the next time
    p = radiocfg.CFG + '/stations.json'
    try:
        st = json.load(open(p))
    except (OSError, ValueError):
        st = {}
    if rs and any(ids(v) for v in st.values()):
        new = {fid(r[len(rs[0]) + 1:]): fid(r) for r, _ in _walk(rs[0])}
        st = {k: [ENTRY + new.get(x[len(ENTRY):], x[len(ENTRY):]) if isinstance(x, str) and x.startswith(ENTRY) else x for x in v] for k, v in st.items()}
        with open(p + '.tmp', 'w') as f:
            json.dump(st, f, indent=1, ensure_ascii=False)
        os.replace(p + '.tmp', p)
    _keep(rs)


# ---------------------------------------------------------------- titles

_idx = [None, {}]


def index():
    """{song: [changed, size, artist, title]} of the songs stations have read."""
    try:
        s = os.stat(INDEX)
        if _idx[0] != (s.st_mtime_ns, s.st_size):
            d = json.load(open(INDEX))
            _idx[:] = [(s.st_mtime_ns, s.st_size), d['songs'] if d.get('v') == 2 else {}]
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
    far = [i for i in want if i.startswith('r-')]  # a library of another Plex (source_plexremote.py), chosen in the same place
    if far:
        import source_plexremote
        want, got, lost = [i for i in want if i not in far], {}, 0
        for i in far:
            x = source_plexremote.songs(i)
            lost += not x
            got.update(x)
        d, n = songs(want) if want else ({'files': [], 'titles': {}, 'rk': {}}, 0)
        return {'files': d['files'] + [f for f in got if f not in d['titles']], 'titles': {**got, **d['titles']}, 'rk': d['rk']}, n + lost
    if not roots():
        raise LookupError('there are no local folders: add one in Settings')
    try:
        rows = json.load(open(PLACES))
    except (OSError, ValueError):
        rows = {}
    ok = lambda i: i in rows and root_of(rows[i]) and os.path.realpath(rows[i]) == rows[i] and os.path.isdir(rows[i])
    if not all(ok(i) for i in want):  # one it has not seen yet
        listing()
        try:
            rows = json.load(open(PLACES))
        except (OSError, ValueError):
            rows = {}
    found, old, new, gone = {}, index(), {}, []
    for i in want:
        n = len(found)
        for _, names in _walk(rows[i]) if ok(i) else ():
            found.update(dict.fromkeys(names))
        if not ok(i) or len(found) == n and not any(x for _, x in _walk(rows[i])):
            gone.append(i)
    if want and not found and not all(os.path.isdir(r) for r in roots()):
        raise LookupError('the local folder cannot be reached')
    try:
        lib = json.load(open(radiocfg.CFG + '/cache/library.json'))
        lib, known = lib.get('rk') or {}, lib.get('titles') or {}
    except (OSError, ValueError, AttributeError):
        lib, known = {}, {}

    def keep(rows):
        def put(d):
            if d.get('v') != 2:
                d = {'v': 2, 'songs': {}}
            d['songs'] = {p: v for p, v in {**d['songs'], **rows}.items() if p in found or os.path.exists(p)}
            return d
        _save(INDEX, put, {})
    titles, t = {}, time.time()
    for p in found:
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
        o = old.get(p)
        if not o or o[:2] != [int(s.st_mtime), s.st_size]:
            o = new[p] = [int(s.st_mtime), s.st_size] + _tags(p, p)
            if time.time() - t > 30:  # a large collection, read for the first time: nothing is read twice
                keep(new)
                new, t = {}, time.time()
        titles[p] = _name(o)
    if new:
        keep(new)
    files = [p for p in sorted(found, key=_order) if p in titles]
    return {'files': files, 'titles': titles, 'rk': {f: lib[f] for f in files if f in lib}}, len(gone)


def _name(v):
    return ' - '.join(x for x in v[2:4] if x)


def title(path):
    """'Artist - Title' of a song from a folder, or '' when it is not one."""
    v = index().get(path) if root_of(path) else None
    return _name(v) if v else ''


def track(path):
    """(artist, title) of a song from a folder, or None."""
    v = index().get(path) if root_of(path) else None
    return (v[2], v[3]) if v else None


# ---------------------------------------------------------------- looking through them, as through a library

_places = [None, {}]
_all = {'roots': None, 't': 0, 'songs': []}


def where(i):
    """The folder with this ID, or '' when it is not (or no longer) one in a music folder."""
    for r in roots():
        if fid(r) == i:
            return r if os.path.isdir(r) else ''
    try:
        s = os.stat(PLACES)
        if _places[0] != (s.st_mtime_ns, s.st_size):
            _places[:] = [(s.st_mtime_ns, s.st_size), json.load(open(PLACES))]
    except (OSError, ValueError):
        return ''
    p = _places[1].get(i, '')
    return p if p and root_of(p) and os.path.realpath(p) == p and os.path.isdir(p) else ''


def tops():
    """The music folders, by name: [{id, title}]."""
    return sorted(({'id': fid(r), 'title': n} for r, n in labels().items()), key=lambda x: natural(x['title']))


def _known(p, titles):
    """(artist, title) of a song without reading it: from Plex, from before, or from its name."""
    t = titles.get(p)
    if t:
        a, dash, b = t.partition(' - ')
        return (a, b) if dash else ('', t)
    v = index().get(p)
    return (v[2], v[3]) if v else from_name(p)


def read(paths):
    """Read the tags of these songs, so they are known by them from now on."""
    new = {}
    for p in paths:
        try:
            p.encode()
            s = os.stat(p)
            o = index().get(p)
            if not o or o[:2] != [int(s.st_mtime), s.st_size]:
                new[p] = [int(s.st_mtime), s.st_size] + _tags(p, p)
        except (OSError, UnicodeError):
            pass
    if new:
        _save(INDEX, lambda d: {'v': 2, 'songs': {**(d['songs'] if d.get('v') == 2 else {}), **new}}, {})


def look(i, titles):
    """What is in a folder: {name, folders: [{id, name}], songs: [{id, a, t}]}, or None. titles: what Plex calls its songs."""
    top = where(i)
    if not top:
        return None
    subs, songs = [], []
    try:
        with os.scandir(top) as it:
            for e in it:
                try:
                    e.name.encode()
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if _plain(e.name):
                            subs.append(e.path)
                    elif _song(e.name) and e.is_file(follow_symlinks=False):
                        songs.append(e.path)
                except (OSError, UnicodeError):
                    pass
    except OSError:
        return None
    new = {fid(p): p for p in subs if _places[1].get(fid(p)) != p}
    new = {k: p for k, p in new.items() if any(x for _, x in _walk(p))}  # only those with music in them
    if new:
        _save(PLACES, lambda d: {**d, **new}, {})
        _places[1] = {**_places[1], **new}
    subs = [p for p in subs if fid(p) in _places[1]]
    songs.sort(key=lambda p: natural(os.path.basename(p)))
    read([p for p in songs if p not in titles][:200])
    out = []
    for p in songs:
        a, t = _known(p, titles)
        out.append({'id': fid(p), 'a': a, 't': t})
    return {'name': labels().get(top) or os.path.basename(top), 'folders': [{'id': fid(p), 'name': os.path.basename(p)} for p in sorted(subs, key=lambda p: natural(os.path.basename(p)))], 'songs': out}


def song_in(i, s):
    """The song with ID s in folder i, or ''."""
    top = where(i)
    try:
        return next((p for p in (os.path.join(top, n) for n in os.listdir(top)) if fid(p) == s and inside(p)), '') if top else ''
    except OSError:
        return ''


def under(i):
    """Every song in a folder and below it, in order."""
    top = where(i)
    out = []
    for p in (p for _, x in _walk(top) for p in x) if top else ():
        try:
            p.encode()
            out.append(p)
        except UnicodeError:
            pass
    return sorted(out, key=_order)


def everything():
    """Every song in the music folders; looked at again after ten minutes."""
    r = roots()
    with _lock:
        if _all['roots'] != r or time.time() - _all['t'] > 600:
            _all.update(roots=r, t=time.time(), songs=[p for top in r for _, x in _walk(top) for p in x])
        return _all['songs']


def find(i, q, titles, most=60):
    """Folders and songs below folder i with all these words in their name: {folders: [{id, name, in}], songs: [{id, dir, a, t}]}."""
    top, words = where(i), q.lower().split()
    if not top or not words:
        return {'folders': [], 'songs': []}
    dirs, songs = {}, []
    for p in everything():
        if not _in(p, top) or p == top:
            continue
        rel = p[len(top) + 1:]
        d = os.path.dirname(rel)
        while d and d not in dirs:
            n = os.path.basename(d).lower()
            dirs[d] = all(w in n for w in words)
            d = os.path.dirname(d)
        if len(songs) < most:
            t = (titles.get(p) or '') + ' ' + os.path.basename(p)
            if all(w in t.lower() for w in words):
                songs.append(p)
    hit = sorted((d for d, ok in dirs.items() if ok), key=_order)[:most]
    new = {fid(top + '/' + d): top + '/' + d for d in {*hit, *(os.path.dirname(p[len(top) + 1:]) for p in songs)} if d}
    if any(_places[1].get(k) != p for k, p in new.items()):
        _save(PLACES, lambda d: {**d, **new}, {})
        _places[1] = {**_places[1], **new}
    out = []
    for p in songs:
        a, t = _known(p, titles)
        out.append({'id': fid(p), 'dir': fid(os.path.dirname(p)), 'a': a, 't': t, 'in': os.path.dirname(p[len(top) + 1:])})
    return {'folders': [{'id': fid(top + '/' + d), 'name': os.path.basename(d), 'in': os.path.dirname(d)} for d in hit], 'songs': out}


def learn():
    """Read what is not known yet, away from everything else: python3 folders.py learn"""
    try:
        have = json.load(open(radiocfg.CFG + '/cache/library.json')).get('titles') or {}
    except (OSError, ValueError, AttributeError):
        have = {}
    todo = [p for p in everything() if p not in have and p not in index()]
    del have
    for n in range(0, len(todo), 200):
        read(todo[n:n + 200])


# ---------------------------------------------------------------- covers

def cover(i):
    """(type, picture) for a song, by the ID of its path: the one in the file, or else the one in its folder."""
    p = next((p for p in index() if fid(p) == i), '')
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
    if not inside(path):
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


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['learn']:
        learn()
