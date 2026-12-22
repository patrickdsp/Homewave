"""The optional PIN lock of the web player.

With a PIN set, the server answers only what is needed to listen (OPEN), and the areas left open in Settings >
Security (AREAS), until the browser has unlocked. Everything else is locked, so something new is locked until it is
listed here. config.json holds a salted hash of the PIN, never
the PIN; taking "pin" out of it turns the lock off.

Who gets in: a browser that unlocked, until it is closed (a cookie); programs that send the PIN with each request
(X-Homewave-PIN, Home Assistant); and the terminal version, with a key only this user can read.
"""
import base64, hashlib, hmac, ipaddress, os, re, secrets, threading, time
import radiocfg

KEY = radiocfg.CFG + '/local-key'
IDLE = 12 * 3600        # a browser that was not used for this long has to unlock again
FREE, FREE_ALL = 5, 50  # wrong tries before there is a wait: from one address, and from all together
OPEN = re.compile(r'''(pin | pinlock | voice | voiceon | voiceoff | voicesay\?.*
    | prev | next | pause | shuffle | reshuffle | repeat | back10 | fwd10 | back2 | fwd2 | albumradio | trackradio | author
    | (station|seekto|qplay|play|album|artist|listen|listenstart|dj|mslog)/.*
    | (song|foldersong|folderplay|authorplay|tag|artistname|adventure|mix|podplay|podqueue|podmark|liveplay|homehide|radiosort)\?.*
    | listenoff\?id=[^&]+)''', re.X | re.S)
# what can be locked or left open: key, name, where it is listed, what it answers to, and what only it reads.
# Setting the PIN and these choices is in none of them: that always needs the PIN
AREAS = [(k, name, part, re.compile(f'({acts})', re.S), re.compile(f'/api/({reads})') if reads else None) for k, name, part, acts, reads in (
    ('volume', 'Volume', 'Player', r'volup|voldown|volset/\d+', ''),
    ('night', 'Night mode', 'Player', 'night', ''),
    ('radio', 'Radio on and off', 'Player', 'radio', ''),
    ('speaker', 'Choosing a speaker', 'Player', r'speaker|bt|spk/.*|listenon(\?.*)?|listenoff(\?.*)?', ''),
    ('fav', 'Favourites and ratings', 'Player', r'fav|rateup|ratedown|rate/\d+', ''),
    ('stations', 'Changing stations', 'Player', r'(stsave|stdel|stcopy|stopts|hwadd|hwdel)|(stpic|groupname|groupadd|groupdel|groupset|listsave'
     r'|podfollow|podunfollow|livefollow|liveunfollow|liveadd)\?.*', ''),
    ('sources', 'Audio Sources', 'Settings', r'mfadd|mfdel|plexsign|plexservers|plexlibs|plexadd|plexdel|libpick|libset|plset\?.*', 'drives|musicfolders'),
    ('speakers', 'Speakers', 'Settings', r'airpair|btscan|(btorder|grpsave|bthide|btdisc|btadd|btrename|btremove|linerate|outmode)\?.*',
     'airpass|bt|out|job'),
    ('playback', 'Playback', 'Settings', r'crossfade|(xfset|spotdays|playsset)\?.*', 'spots'),
    ('schedule', 'Schedule and night', 'Settings', r'(schedadd|scheddel|schedmove|nightset)\?.*', 'schedule|night'),
    ('voice', 'Voice control', 'Settings', r'voiceinstall|voiceremove|(sayset|btnset|voicepick|voicetry|voicedel)\?.*', 'voices'),
    ('colours', 'Colours', 'Settings', r'colours\?.*', ''),
    ('connections', 'Connections', 'Settings', r'haset\?.*', 'ports|spots'),
    ('maintenance', 'Maintenance', 'Settings', r'restartradio|restartweb|updatestations|rebuildcaches|clearcache|backupkeep|restore|restorelook|restoreundo',
     'backup|job'))]
FREE_AT_FIRST = ['volume', 'night', 'radio']
_lock = threading.Lock()
_open = {}   # browsers that unlocked: a hash of their cookie -> when last used
_wrong = {}  # address ('' for all together) -> [wrong tries, no more until]


def _hash(pin, salt):
    return hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def stored():
    return radiocfg.fresh().get('pin') or ''


def valid(pin):
    return isinstance(pin, str) and re.fullmatch(r'[0-9]{4}', pin) is not None


def put(pin):
    """Set the PIN, or take it away with ''. Every browser has to unlock again."""
    c = radiocfg.load()
    if pin:
        salt = secrets.token_bytes(16)
        c['pin'] = '$'.join(['scrypt', base64.b64encode(salt).decode(), base64.b64encode(_hash(pin, salt)).decode()])
    else:
        c['pin'] = ''
    radiocfg.save(c)
    with _lock:
        _open.clear()
        _wrong.clear()


def _fits(pin):
    try:
        kind, salt, want = stored().split('$')
        return kind == 'scrypt' and hmac.compare_digest(_hash(pin, base64.b64decode(salt)), base64.b64decode(want))
    except (ValueError, AttributeError):
        return False


def _who(addr):
    try:
        a = ipaddress.ip_address(addr.split('%')[0])
        a = getattr(a, 'ipv4_mapped', None) or a
        return str(a if a.version == 4 else ipaddress.ip_network(f'{a}/64', strict=False))
    except ValueError:
        return addr


def check(pin, addr):
    """'' when the PIN is right, else why not. After a few wrong ones each further try has to wait, longer each time."""
    who, now = _who(addr), time.time()
    with _lock:  # one at a time, so many tries at once do not get around the wait
        wait = max(_wrong.get(k, (0, 0))[1] for k in (who, '')) - now
        if wait > 0:
            return f"Too many wrong tries. Try again in {f'{wait / 60:.0f} minutes' if wait > 90 else f'{wait + 1:.0f} seconds'}"
        if valid(pin) and _fits(pin):
            _wrong.pop(who, None)
            return ''
        if len(_wrong) > 1000:
            for k in [k for k, v in _wrong.items() if k and v[1] < now]:
                del _wrong[k]
        for k, free in ((who, FREE), ('', FREE_ALL)):
            n = _wrong.get(k, (0, 0))[0] + 1
            _wrong[k] = [n, now + min(3600, 30 * 2 ** min(n - free, 10)) if n >= free else 0]
        return 'Wrong PIN'


def enter():
    """A cookie for a browser that gave the right PIN."""
    t, now = secrets.token_urlsafe(32), time.time()
    with _lock:
        for k in [k for k, v in _open.items() if now - v > IDLE]:
            del _open[k]
        _open[hashlib.sha256(t.encode()).digest()] = now
    return t


def _cookie(headers, name):
    m = re.search(r'(?:^|;)\s*' + name + r'=([\w-]+)', headers.get('Cookie') or '')
    return hashlib.sha256(m.group(1).encode()).digest() if m else None


def leave(headers, name):
    with _lock:
        _open.pop(_cookie(headers, name), None)


def browser_in(headers, name):
    k, now = _cookie(headers, name), time.time()
    with _lock:
        if k not in _open or now - _open[k] > IDLE:
            return False
        _open[k] = now
        return True


def local_key(make=False):
    """What the terminal version shows to be let in: a file only this user can read."""
    try:
        return open(KEY).read().strip()
    except OSError:
        if not make:
            return ''
    with open(os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        f.write(secrets.token_urlsafe(32))
    return local_key()


def left_open():
    """The areas that stay open with a PIN set."""
    v = radiocfg.fresh().get('pin_open')
    return [a[0] for a in AREAS if a[0] in (v if isinstance(v, list) else FREE_AT_FIRST)]


def leave_open(keys):
    c = radiocfg.load()
    c['pin_open'] = [a[0] for a in AREAS if a[0] in keys]
    radiocfg.save(c)


def needs(method, path):
    """The areas a request belongs to, one of which has to be open for it; None when it needs no PIN."""
    if method != 'POST':
        return [a[0] for a in AREAS if a[4] and a[4].match(path)] or None
    a = path[5:] if path.startswith('/api/') else ''
    return None if OPEN.fullmatch(a) else [x[0] for x in AREAS if x[3].fullmatch(a)]


def refused(method, path, headers, addr, cookie):
    """Why a request is not answered because of the PIN, or ''."""
    need = needs(method, path)
    if need is None or not stored() or set(need) & set(left_open()) or browser_in(headers, cookie):
        return ''
    k = headers.get('X-Homewave-Key')
    if k and local_key() and hmac.compare_digest(k.encode('utf-8', 'replace'), local_key().encode()):
        return ''
    if headers.get('X-Homewave-PIN'):
        return check(headers['X-Homewave-PIN'].strip(), addr)
    return 'Locked with a PIN'
