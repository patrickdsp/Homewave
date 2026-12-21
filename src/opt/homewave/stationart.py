"""A picture for every station: one the user picked, or a collage of four covers from the station's own music.

A collage is made once and then kept, so a station keeps its look. Pictures sent by a browser are read as JPEG only
and saved anew by ffmpeg, so nothing else that was in the file is kept.
"""
import hashlib, os, random, shutil, subprocess, tempfile
import radiocfg

OWN, MADE = radiocfg.CFG + '/art', radiocfg.CFG + '/cache/art'
LIMIT = 3 << 20
SIDE = 600


def path(name, own=False):
    return f'{OWN if own else MADE}/{radiocfg.st_slug(name)}.jpg'


def find(name):
    """The file to show for a station, its own picture first; None when there is none (yet)."""
    return next((p for p in (path(name, True), path(name)) if os.path.isfile(p)), None)


def _fit(side):
    return f'scale={side}:{side}:force_original_aspect_ratio=increase,crop={side}:{side},setsar=1,format=yuvj420p'


def _save(args, dst, data=None):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + '.tmp'
    try:
        r = subprocess.run(['ffmpeg', '-v', 'error', '-y', *args, '-frames:v', '1', '-map_metadata', '-1', '-q:v', '3', '-f', 'mjpeg', tmp],
                           input=data, stdin=subprocess.DEVNULL if data is None else None, capture_output=True, timeout=30)
        if r.returncode or not os.path.getsize(tmp):
            return False
        os.replace(tmp, dst)
        return True
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def set_own(name, data):
    """Keep a picture the user picked. Whether it could be read."""
    return len(data) <= LIMIT and data[:3] == b'\xff\xd8\xff' and \
        _save(['-f', 'jpeg_pipe', '-i', 'pipe:0', '-vf', _fit(SIDE)], path(name, True), data)


def pick(files):
    """The files to take covers from, in random order: each from another album, and from other artists first."""
    files = random.sample(files, len(files))
    seen, artists, first, then = set(), set(), [], []
    for f in files:
        album = os.path.dirname(f)
        if album in seen:
            continue
        seen.add(album)
        artist = os.path.dirname(album)
        (then if artist in artists else first).append(f)
        artists.add(artist)
    return first + then


def make(name, files, cover):
    """Make a station's collage. cover(file) gives (type, picture) or None. Whether there is one now."""
    pics, seen = [], set()
    for f in pick(files)[:16]:
        try:
            c = cover(f)
        except Exception:
            c = None
        h = c and hashlib.sha256(c[1]).digest()
        if c and h not in seen:
            seen.add(h)
            pics.append(c[1])
        if len(pics) == 4:
            break
    if not pics:
        return False
    if len(pics) < 4:
        pics = pics[:1]  # too few for a collage: one cover
    d = tempfile.mkdtemp(prefix='homewave-art-')
    try:
        args = []
        for i, p in enumerate(pics):
            with open(f'{d}/{i}', 'wb') as f:
                f.write(p)
            args += ['-i', f'{d}/{i}']
        if len(pics) == 1:
            return _save([*args, '-vf', _fit(SIDE)], path(name))
        return _save([*args, '-filter_complex', ';'.join(f'[{i}:v]{_fit(SIDE // 2)}[p{i}]' for i in range(4))
                      + ';[p0][p1][p2][p3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[o]', '-map', '[o]'], path(name))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def forget(name, own=True):
    for p in (path(name), *([path(name, True)] if own else [])):
        try:
            os.remove(p)
        except OSError:
            pass


def follow(old, new, copy=False):
    """The pictures go along when a station is renamed or copied."""
    if path(old) == path(new):
        return
    for own in (False, True):
        try:
            (shutil.copy2 if copy else os.replace)(path(old, own), path(new, own))
        except OSError:
            pass
