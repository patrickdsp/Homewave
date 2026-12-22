"""Clear cache, in Settings > Maintenance: takes away what Homewave can make again and what was left behind.

Kept, because it is not made again as it was, or only slowly: pictures (picked ones and collages), how loud things are, the
index of the music folders, the years, and the list of the station that is on."""
import glob, os, shutil, time
import radiocfg

CACHE = radiocfg.CFG + '/cache'
KEEP = {'library', 'folders', 'folder-places', 'folder-gain', 'line-rates', 'podcasts-loudness'}  # not lists of songs
LEFT = 600  # seconds: a temporary file older than this was left behind


def _old(p):
    try:
        return time.time() - os.stat(p).st_mtime > LEFT
    except OSError:
        return False


def what(current, followed):
    """The files to clear. current: the station that is on; followed: the ids of the podcasts that are followed."""
    playing = radiocfg.st_slug(current or '')
    out = [p for p in glob.glob(CACHE + '/*.json') if os.path.basename(p)[:-5] not in KEEP | {playing} and not os.path.basename(p).startswith('remote-')]
    # podcasts: pictures, which come back when they are shown, and what is left of shows no longer followed
    out += [p for p in glob.glob(CACHE + '/podcasts/*') if p.endswith('.img') or p.endswith('.json') and os.path.basename(p)[:-5] not in followed]
    out += glob.glob(CACHE + '/voice/*.s16')  # spoken answers, made again when they are needed
    out += [p for d in (CACHE, CACHE + '/voice', CACHE + '/podcasts', CACHE + '/art', radiocfg.CFG, radiocfg.CFG + '/voice/voices') for x in ('tmp', 'part') for p in glob.glob(f'{d}/*.{x}') if _old(p)]
    out += [p for p in ('/tmp/radio-fill.m3u', '/tmp/radio-sorted.m3u', '/tmp/radio-rest.m3u', '/tmp/radio-deck.m3u', '/tmp/radio-skipped', *glob.glob('/tmp/radio*.tmp')) if _old(p)]
    return [p for p in out if os.path.isfile(p) and not os.path.islink(p)]


def clear(current, followed):
    """Clear, and say how many bytes that gave back."""
    n = 0
    for p in what(current, followed):
        try:
            size = os.path.getsize(p)
            os.remove(p)
            n += size
        except OSError:
            pass
    for d in glob.glob('/tmp/homewave-art-*'):
        if _old(d) and os.stat(d).st_uid == os.getuid():
            shutil.rmtree(d, ignore_errors=True)
    return n
