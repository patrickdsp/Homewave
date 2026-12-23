"""Who may use the web player: an optional password for all of it, and an optional PIN for parts of it.

With a password set, the server answers nothing but its sign-in page to a browser that did not sign in. One that did stays
signed in for a year, or until the password changes. Programs send it with each request (Authorization: Basic, with any
user name; Home Assistant does).

With a PIN set, the server answers only what is needed to listen (OPEN), and the areas left open in Settings >
Security (AREAS), until the browser has unlocked. Everything else is locked, so something new is locked until it is
listed here. It lets in a browser that unlocked, until it is closed (a cookie), and programs that send the PIN with each
request (X-Homewave-PIN, Home Assistant).

The terminal version needs neither: it has a key only this user can read. config.json holds salted hashes, never the
password or the PIN; taking "password" or "pin" out of it turns that one off.
"""
import base64, hashlib, hmac, ipaddress, os, re, secrets, threading, time, unicodedata
import radiocfg

KEY = radiocfg.CFG + '/local-key'
IDLE = 12 * 3600        # a browser that was not used for this long has to unlock again
YEAR = 365 * 86400      # and one that signed in stays signed in for this long
FREE, FREE_ALL = 5, {'pin': 50, 'password': 1000}  # wrong tries before there is a wait: from one address, and from all together
OPEN = re.compile(r'''(signin | signout | pin | pinlock | voice | voiceon(\?here=1)? | voiceoff | voicesay\?.*
    | prev | next | pause | shuffle | reshuffle | repeat | back10 | fwd10 | back2 | fwd2 | albumradio | trackradio | author
    | (station|seekto|qplay|play|album|artist|listen|listenstart|dj|mslog)/.*
    | (song|foldersong|folderplay|authorplay|tag|artistname|adventure|mix|podplay|podqueue|podmark|liveplay|homehide|radiosort)\?.*
    | listenoff\?id=[^&]+)''', re.X | re.S)
# what can be locked or left open: key, name, where it is listed, what it answers to, and what only it reads.
# Setting the password, the PIN and these choices is in none of them: that always needs the PIN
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
    ('sound', 'Sound', 'Settings', r'nightset\?.*', 'night'),
    ('schedule', 'Schedules', 'Settings', r'(schedadd|scheddel|schedmove)\?.*', 'schedule'),
    ('voice', 'Voice control', 'Settings', r'voiceinstall|voiceremove|(sayset|btnset|voicepick|voicetry|voicedel)\?.*', 'voices'),
    ('colours', 'Colours', 'Settings', r'colours\?.*', ''),
    ('connections', 'Connections', 'Settings', r'haset\?.*', 'ports|spots'),
    ('maintenance', 'Maintenance', 'Settings', r'restartradio|restartweb|rebuildcaches|clearcache|backupkeep|restore|restorelook|restoreundo',
     'backup|job'))]
FREE_AT_FIRST = ['volume', 'night', 'radio']
_lock = threading.Lock()
_open = {}   # browsers that unlocked: a hash of their cookie -> when last used
_wrong = {'pin': {}, 'password': {}}  # address ('' for all together) -> [wrong tries, no more until]
_right = {}  # the last one that was right, as (what is stored, a mark of it only this run can make): some programs send it every few seconds
_run = secrets.token_bytes(32)


def _bytes(word):  # an é is an é, however a keyboard makes it
    return unicodedata.normalize('NFKC', word).strip().encode('utf-8', 'surrogatepass')


def _hash(word, salt):
    return hashlib.scrypt(_bytes(word), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def stored(what='pin'):
    return radiocfg.fresh().get(what) or ''


def valid(word, what='pin'):
    if not isinstance(word, str):
        return False
    return re.fullmatch(r'[0-9]{4}', word) is not None if what == 'pin' else 8 <= len(word.strip()) <= 200


def put(word, what='pin'):
    """Set the PIN or the password, or take it away with ''. Every browser has to unlock, or sign in, again."""
    c = radiocfg.load()
    if word:
        salt = secrets.token_bytes(16)
        c[what] = '$'.join(['scrypt', base64.b64encode(salt).decode(), base64.b64encode(_hash(word, salt)).decode()])
    else:
        c[what] = ''
    radiocfg.save(c)
    with _lock:
        if what == 'pin':
            _open.clear()
        _wrong[what].clear()


def _fits(word, what):
    saved, mark = stored(what), hmac.digest(_run, _bytes(word), 'sha256')
    if saved and _right.get(what, ('',))[0] == saved and hmac.compare_digest(_right[what][1], mark):
        return True
    try:
        kind, salt, want = saved.split('$')
        ok = kind == 'scrypt' and hmac.compare_digest(_hash(word, base64.b64decode(salt)), base64.b64decode(want))
    except (ValueError, AttributeError):
        return False
    if ok:
        _right[what] = saved, mark
    return ok


def _who(addr):
    try:
        a = ipaddress.ip_address(addr.split('%')[0])
        a = getattr(a, 'ipv4_mapped', None) or a
        return str(a if a.version == 4 else ipaddress.ip_network(f'{a}/64', strict=False))
    except ValueError:
        return addr


def check(word, addr, what='pin'):
    """'' when the PIN or the password is right, else why not. After a few wrong ones each further try has to wait, longer each time."""
    who, now, wrong = _who(addr), time.time(), _wrong[what]
    with _lock:  # one at a time, so many tries at once do not get around the wait
        wait = max(wrong.get(k, (0, 0))[1] for k in (who, '')) - now
        if wait > 0:
            return f"Too many wrong tries. Try again in {f'{wait / 60:.0f} minutes' if wait > 90 else f'{wait + 1:.0f} seconds'}"
        if valid(word, what) and _fits(word, what):
            wrong.pop(who, None)
            return ''
        if len(wrong) > 1000:
            for k in [k for k, v in wrong.items() if k and v[1] < now]:
                del wrong[k]
        for k, free in ((who, FREE), ('', FREE_ALL[what])):
            n = wrong.get(k, (0, 0))[0] + 1
            wrong[k] = [n, now + min(3600, 30 * 2 ** min(n - free, 10)) if n >= free else 0]
        return 'Wrong ' + ('PIN' if what == 'pin' else what)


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


def _seal(t):  # what is stored makes it, so a new password ends every sign-in
    return hmac.new(stored('password').encode(), t.encode(), 'sha256').hexdigest()


def sign_in():
    """A cookie for a browser that gave the right password. It is also good after a restart."""
    t = f'{int(time.time()):x}'
    return f'{t}-{_seal(t)}'


def signed_in(headers, name):
    m = re.search(r'(?:^|;)\s*' + name + r'=([0-9a-f]{1,12})-([0-9a-f]{64})(?:;|$)', headers.get('Cookie') or '')
    return m is not None and time.time() - int(m[1], 16) < YEAR and hmac.compare_digest(m[2], _seal(m[1]))


def shut(path, headers, addr, cookie):
    """Why a request is not answered because of the password, or ''."""
    if not stored('password') or path == '/api/signin' or signed_in(headers, cookie) or local(headers):
        return ''
    kind, _, sent = (headers.get('Authorization') or '').partition(' ')
    if kind.lower() != 'basic':
        return 'Sign in with the password'
    try:
        word = base64.b64decode(sent).decode().partition(':')[2]
    except ValueError:
        word = ''
    return check(word, addr, 'password')


def local(headers):
    """Sent by the terminal version, or another part of Homewave on this server?"""
    k = headers.get('X-Homewave-Key')
    return bool(k and local_key() and hmac.compare_digest(k.encode('utf-8', 'replace'), local_key().encode()))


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
    if need is None or not stored() or set(need) & set(left_open()) or browser_in(headers, cookie) or local(headers):
        return ''
    if headers.get('X-Homewave-PIN'):
        return check(headers['X-Homewave-PIN'].strip(), addr)
    return 'Locked with a PIN'
