"""The optional PIN lock of the web player.

With a PIN set, the server answers only what is needed to listen (OPEN) until the browser has unlocked. Everything
else is locked, so something new is locked until it is listed here. config.json holds a salted hash of the PIN, never
the PIN; taking "pin" out of it turns the lock off.

Who gets in: a browser that unlocked, until it is closed (a cookie); programs that send the PIN with each request
(X-Homewave-PIN, Home Assistant); and the terminal version, with a key only this user can read.
"""
import base64, hashlib, hmac, ipaddress, os, re, secrets, threading, time
import radiocfg

KEY = radiocfg.CFG + '/local-key'
IDLE = 12 * 3600        # a browser that was not used for this long has to unlock again
FREE, FREE_ALL = 5, 50  # wrong tries before there is a wait: from one address, and from all together
OPEN = re.compile(r'''(pin | pinlock
    | prev | next | pause | shuffle | reshuffle | repeat | back10 | fwd10 | back2 | fwd2 | volup | voldown | volset/\d+
    | night | radio | albumradio | trackradio | author
    | (station|seekto|qplay|play|album|artist|listen|listenstart|dj|mslog)/.*
    | (song|authorplay|tag|artistname|adventure|mix|podplay|podqueue|podmark|liveplay|homehide)\?.*
    | listenoff\?id=[^&]+)''', re.X | re.S)
SHUT = re.compile(r'/api/(backup|airpass|drives|musicfolders|ports|job|schedule|night|out|spots|bt)')  # what only Settings reads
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


def refused(method, path, headers, addr, cookie):
    """Why a request is not answered because of the PIN, or ''."""
    if method == 'POST':
        if path.startswith('/api/') and OPEN.fullmatch(path[5:]):
            return ''
    elif not SHUT.match(path):
        return ''
    if not stored() or browser_in(headers, cookie):
        return ''
    k = headers.get('X-Homewave-Key')
    if k and local_key() and hmac.compare_digest(k.encode('utf-8', 'replace'), local_key().encode()):
        return ''
    if headers.get('X-Homewave-PIN'):
        return check(headers['X-Homewave-PIN'].strip(), addr)
    return 'Locked with a PIN'
