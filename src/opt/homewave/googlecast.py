"""Homewave: Google Cast speakers (Chromecast, Nest and Google Home speakers, TVs and speakers with Cast built in).

A Cast speaker fetches what it plays by itself. Each one added in Homewave has a silent output in PipeWire
while it is on the network; what is played there is offered as one endless FLAC stream (lossless, 24-bit,
44.1 kHz), and the speaker is told where to get it. The stream has an address nobody can guess, and only the
speaker itself is given it.

Runs inside the web player's service. Without a Cast speaker in the speaker list it does nothing.
Only Python's own library, avahi-browse, pactl, parec and ffmpeg are used."""
import collections, json, os, re, secrets, select, socket, ssl, struct, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import radiocfg

RATE = 44100
APP_ID = 'CC1AD845'  # Google's own player, on every Cast device
NS = 'urn:x-cast:com.google.cast.'
KEEP = 8 << 20       # bytes of the stream kept for the speaker, about a minute
IDLE = 30            # seconds of silence after which the speaker is free for others
LOST = 40            # seconds a speaker may not be found before it counts as gone


# ---------------------------------------------------------------- on the network

_SEEN = [0, {}]
_SLOCK = threading.Lock()


def found(max_age=60, wait=True):
    """Cast devices with sound on the network: {id: {'name', 'model', 'ip', 'port'}}, from avahi. With none around, looking takes
    a second. wait=False: what was found last, at once; when that is old, a look in the background for the next time."""
    if not wait:
        if time.time() - _SEEN[0] >= max_age and not _SLOCK.locked():
            threading.Thread(target=found, args=(max_age,), daemon=True).start()
        return _SEEN[1]
    with _SLOCK:
        if time.time() - _SEEN[0] < max_age:
            return _SEEN[1]
        try:
            out = subprocess.run(['avahi-browse', '-rpt', '_googlecast._tcp'], capture_output=True, text=True, timeout=8).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ''
        _SEEN[:] = [time.time(), parse(out)]
        return _SEEN[1]


def parse(out):
    """The devices in what avahi-browse prints."""
    res = {}
    for line in out.splitlines():
        f = line.split(';', 9)
        if len(f) < 10 or f[0] != '=' or f[2] != 'IPv4':
            continue
        txt = dict(re.findall(r'"([a-z]+)=([^"]*)"', f[9]))
        key = re.sub(r'[^0-9a-zA-Z]', '', txt.get('id', ''))
        try:
            port, can = int(f[8]), int(txt.get('ca') or 4)
        except ValueError:
            continue
        if key and can & 4:  # 4: it has sound
            res[key] = {'name': txt.get('fn') or 'Google Cast', 'model': txt.get('md', ''), 'ip': f[7], 'port': port}
    return res


# ---------------------------------------------------------------- talking to a device

def _varint(n):
    b = b''
    while n > 127:
        b, n = b + bytes([n & 127 | 128]), n >> 7
    return b + bytes([n])


def pack(src, dst, ns, data):
    """One message as Cast sends it: a protobuf of six fields, its length in front."""
    b = b'\x08\x00'
    for i, v in ((2, src), (3, dst), (4, ns)):
        v = v.encode()
        b += _varint(i << 3 | 2) + _varint(len(v)) + v
    v = json.dumps(data).encode()
    b += b'\x28\x00\x32' + _varint(len(v)) + v
    return struct.pack('>I', len(b)) + b


def unpack(b):
    """(from, to, namespace, data) of a message without its length."""
    at, f = 0, {}

    def num():
        nonlocal at
        n = shift = 0
        while True:
            c = b[at]
            at += 1
            n |= (c & 127) << shift
            shift += 7
            if c < 128:
                return n
    while at < len(b):
        tag = num()
        if tag & 7 == 0:
            f[tag >> 3] = num()
        elif tag & 7 == 2:
            n = num()
            f[tag >> 3] = b[at:at + n]
            at += n
        else:
            raise ValueError('not a Cast message')
    s = lambda i: f.get(i, b'').decode(errors='replace')
    try:
        d = json.loads(f.get(6) or b'{}')
    except ValueError:
        d = {}
    return s(2), s(3), s(4), d if isinstance(d, dict) else {}


class Link:
    """The connection to one device."""

    def __init__(self, ip, port):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # every device has a certificate it made itself
        raw = socket.create_connection((ip, port), 5)
        try:
            self.so = ctx.wrap_socket(raw)
        except BaseException:
            raw.close()
            raise
        self.so.settimeout(5)
        self.ip, self.local = ip, self.so.getsockname()[0]
        self.buf, self.n, self.lock = b'', 0, threading.Lock()
        self.heard = self.pinged = time.time()
        self.app = self.session = self.media = None  # the player on the device: its address, its session, and what it plays
        self.volume, self.state, self.why, self.other = None, '', '', False
        self.launched = False
        self.send('tp.connection', {'type': 'CONNECT', 'origin': {}})
        self.ask('receiver', {'type': 'GET_STATUS'})

    def send(self, ns, data, to='receiver-0'):
        with self.lock:
            self.so.sendall(pack('homewave', to, NS + ns, data))

    def ask(self, ns, data, to='receiver-0'):
        self.n += 1
        self.send(ns, dict(data, requestId=self.n), to)
        return self.n

    def poll(self, wait):
        """Take in what the device says for up to WAIT seconds. OSError when the connection is gone."""
        end = time.time() + wait
        while True:
            while len(self.buf) >= 4:
                n = struct.unpack('>I', self.buf[:4])[0]
                if n > 1 << 20:
                    raise OSError('not a Cast device')
                if len(self.buf) < 4 + n:
                    break
                one, self.buf = self.buf[4:4 + n], self.buf[4 + n:]
                try:
                    self.hear(*unpack(one))
                except (ValueError, IndexError, TypeError, AttributeError, KeyError):
                    pass  # a message Homewave does not know
            now = time.time()
            if now - self.pinged > 5:
                self.pinged = now
                self.send('tp.heartbeat', {'type': 'PING'})
            if now - self.heard > 20:
                raise OSError('no answer')
            left = end - now
            if left <= 0:
                return
            if not self.so.pending() and not select.select([self.so], [], [], left)[0]:
                return
            b = self.so.recv(65536)
            if not b:
                raise OSError('closed by the device')
            self.buf += b
            self.heard = time.time()

    def hear(self, src, dst, ns, d):
        kind = d.get('type')
        if kind == 'PING':
            self.send('tp.heartbeat', {'type': 'PONG'}, src)
        elif kind == 'CLOSE' and src == self.app:
            self.app = self.media = None
        elif kind == 'RECEIVER_STATUS':
            st = d.get('status') or {}
            v = (st.get('volume') or {}).get('level')
            if v is not None:
                self.volume = round(float(v) * 100)
            ours = next((a for a in st.get('applications') or [] if a.get('appId') == APP_ID), None)
            if ours and self.launched:
                if ours.get('transportId') != self.app:
                    self.app, self.session, self.media = ours['transportId'], ours.get('sessionId'), None
                    self.send('tp.connection', {'type': 'CONNECT', 'origin': {}}, self.app)
            else:
                self.other = self.other or bool(self.app)  # stopped on the speaker, or something else took it
                self.app = self.media = None
        elif kind == 'LAUNCH_ERROR':
            self.why = 'did not start its player (' + str(d.get('reason', '')).lower().replace('_', ' ') + ')'
        elif kind == 'MEDIA_STATUS' and src == self.app:
            for m in d.get('status') or []:
                self.media, self.state = m.get('mediaSessionId'), m.get('playerState', self.state)
                if self.state == 'IDLE':
                    self.media = None
                    if m.get('idleReason') == 'ERROR':
                        self.why = 'could not play the stream'
        elif kind in ('LOAD_FAILED', 'LOAD_CANCELLED', 'INVALID_REQUEST') and src == self.app:
            if kind == 'LOAD_FAILED':
                self.why = 'could not play the stream'

    def close(self):
        try:
            self.so.close()
        except OSError:
            pass


# ---------------------------------------------------------------- the stream

class Tap:
    """Records an output for as long as the radio is on that speaker. While nothing is sent the last second is
    kept, so a song that starts loses nothing before that is noticed."""

    def __init__(self, sink):
        self.lock, self.enc, self.last, self.n, self.over = threading.Lock(), None, bytearray(), 0, False
        self.rec = subprocess.Popen(['parec', '-d', sink + '.monitor', '--format=s32le', '--rate=' + str(RATE), '--channels=2', '--raw',
                                     '--latency-msec=50'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            b = self.rec.stdout.read1(65536)
            with self.lock:
                if not b:
                    self.over = True
                    self.send(None)
                    return
                if self.enc:
                    self.write(b)
                else:
                    if not self.last:
                        b, skip = b[-self.n % 8:], len(b[:-self.n % 8])  # whole samples only: 2 x 4 bytes
                        self.n += skip
                    self.last += b
                    more = len(self.last) - RATE * 8
                    if more > 0:
                        del self.last[:more + -more % 8]
                self.n += len(b)

    def write(self, b):
        try:
            self.enc.stdin.write(b)
            self.enc.stdin.flush()
        except (OSError, ValueError):
            self.enc = None

    def send(self, enc):
        """To this encoder from now on, starting with the sound of the last second; None: to nobody."""
        old, self.enc = self.enc, enc
        if old and old is not enc:
            try:
                old.stdin.close()
            except OSError:
                pass
        if enc:
            at = next((i for i, x in enumerate(self.last) if x), len(self.last))  # without the silence before it
            self.write(bytes(self.last[at - at % 8:]))
        self.last = bytearray()

    def close(self):
        try:
            self.rec.kill()
            self.rec.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass


class Feed:
    """What one output plays, as FLAC, from the moment it is made. The last minute is kept, so a speaker that
    asks a little later, or twice, misses nothing."""

    def __init__(self, tap, ip):
        self.tap, self.ip, self.path = tap, ip, '/' + secrets.token_urlsafe(24) + '.flac'
        self.parts, self.base, self.size, self.head = collections.deque(), 0, 0, b''
        self.cond, self.over, self.asked, self.sent = threading.Condition(), False, False, 0
        self.enc = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-probesize', '32', '-f', 's32le', '-ar', str(RATE), '-ac', '2', '-i', '-',
                                     '-c:a', 'flac', '-sample_fmt', 's32', '-bits_per_raw_sample', '24', '-flush_packets', '1', '-f', 'flac', '-'],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with tap.lock:
            tap.send(self.enc)
            if tap.over:
                self.enc.stdin.close()
        threading.Thread(target=self.fill, daemon=True).start()

    def fill(self):
        while True:
            b = self.enc.stdout.read1(65536)
            with self.cond:
                if not b or self.over:
                    self.over = True
                    self.cond.notify_all()
                    break
                if not self.head:
                    self.head = flac_head(b)
                self.parts.append(b)
                self.size += len(b)
                while self.size > KEEP:
                    self.size -= len(self.parts.popleft())
                    self.base += 1
                self.cond.notify_all()
        self.close()

    def read(self):
        """The stream piece by piece: from its start, or once that is gone from about now."""
        with self.cond:
            self.asked = True
            at = 0
            if self.base:
                at = max(self.base, self.base + len(self.parts) - 20)
                first = self.head
            else:
                first = b''
        if first:
            yield first
        while True:
            with self.cond:
                self.cond.wait_for(lambda: self.over or at < self.base + len(self.parts), 10)
                if self.over or at < self.base or at >= self.base + len(self.parts):
                    return  # ended, or the speaker was too slow to keep up
                b = self.parts[at - self.base]
                at += 1
                self.sent += len(b)
            yield b

    def close(self):
        with self.cond:
            self.over = True
            self.cond.notify_all()
        try:
            self.enc.kill()  # first, so nothing waits for it
            self.enc.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        with self.tap.lock:
            if self.tap.enc is self.enc:
                self.tap.send(None)


def flac_head(b):
    """The start of a FLAC stream, up to its first sound."""
    if b[:4] != b'fLaC':
        return b''
    at = 4
    while at + 4 <= len(b):
        last, n = b[at] & 128, int.from_bytes(b[at + 1:at + 4], 'big')
        at += 4 + n
        if last:
            break
    return b[:at]


FEEDS = {}  # path: Feed


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.answer(False)

    def do_GET(self):
        self.answer(True)

    def do_OPTIONS(self):
        self.answer(False)

    def answer(self, body):
        feed = FEEDS.get(self.path)
        self.close_connection = True
        if not feed or self.client_address[0] != feed.ip:
            self.send_error(404)
            return
        self.send_response(200)
        for k, v in (('Content-Type', 'audio/flac'), ('Cache-Control', 'no-store'), ('Accept-Ranges', 'none'), ('Connection', 'close'),
                     ('Access-Control-Allow-Origin', '*'), ('Access-Control-Allow-Headers', 'Content-Type, Accept-Encoding, Range')):
            self.send_header(k, v)
        self.end_headers()
        if not body:
            return
        try:
            for b in feed.read():
                self.wfile.write(b)
        except OSError:
            pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# ---------------------------------------------------------------- outputs in PipeWire

def _pactl(*a):
    return subprocess.run(['pactl', *a], capture_output=True, text=True, timeout=5).stdout


def sinks():
    """The Cast outputs there are: {key: module number}."""
    res = {}
    for l in _pactl('list', 'short', 'modules').splitlines():
        m = re.search(r'\bsink_name=' + re.escape(radiocfg.CAST_SINK) + r'(\w+)', l)
        if m:
            res[m.group(1)] = l.split('\t')[0]
    return res


def add_sink(key, name):
    radiocfg.hold_sink()  # first, so the music falls back to silence and never onto another speaker
    desc = re.sub(r'[^\w-]+', '-', name) or 'Google-Cast'
    _pactl('load-module', 'module-null-sink', 'sink_name=' + radiocfg.CAST_SINK + key, 'rate=' + str(RATE), 'channels=2',
           # the volume is set on the speaker, so what is sent stays at full level: otherwise it counts twice
           'sink_properties="monitor.channel-volumes=false device.description=' + desc + '"')


def playing(sink):
    """Is something playing on this output; paused does not count. None: there is no such output."""
    num = next((p[0] for p in (l.split('\t') for l in _pactl('list', 'short', 'sinks').splitlines()) if len(p) > 1 and p[1] == sink), None)
    if num is None:
        return None
    try:
        return any(str(x.get('sink')) == num and not x.get('corked') for x in json.loads(_pactl('-f', 'json', 'list', 'sink-inputs') or '[]'))
    except ValueError:
        return False


def sink_volume(sink):
    m = re.search(r'(\d+)%', _pactl('get-sink-volume', sink))
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- playing

class Player:
    """The Cast speaker the radio is on: starts, stops and follows it."""

    def __init__(self, pause=lambda: None, log=lambda t: print('google cast:', t, flush=True), port=None):
        self.pause, self.log, self.port = pause, log, radiocfg.CAST_PORT if port is None else port
        self.srv = self.link = self.feed = self.key = self.tap = None
        self.vol = None        # the volume both sides last agreed on
        self.silent = self.loaded = self.retry = self.fails = self.heard = self.tapped = 0
        self.missing, self.info = {}, {}
        self.status = {}       # key: what is wrong with it, in plain words

    def serve(self):
        if not self.srv:
            self.srv = Server(('0.0.0.0', self.port), Handler)
            threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self.srv.server_port

    def outputs(self, want, seen):
        """An output for every added speaker that is on the network, none for the others."""
        have = sinks()
        for key, name in want.items():
            if key in seen:
                self.missing.pop(key, None)
                self.info[key] = seen[key]
                if key not in have:
                    add_sink(key, name)
                    self.log(name + ' is there')
            elif key in have:
                self.missing.setdefault(key, time.time())
        for key, module in have.items():
            gone = key in want and time.time() - self.missing.get(key, time.time()) > LOST and not (self.link and self.key == key)
            if key not in want or gone:
                if self.key == key:
                    self.leave()
                    self.untap()
                _pactl('unload-module', module)
                self.log((want.get(key) or key) + (' is gone' if gone else ' removed'))

    def tick(self, key):
        """One look at the speaker the radio is on, KEY, or None when that is not a Cast speaker."""
        if key != self.key:
            self.leave()
            self.untap()
            self.key, self.vol, self.retry, self.fails, self.tapped = key, None, 0, 0, 0
        if not key or key not in self.info:
            return
        sink, now = radiocfg.CAST_SINK + key, time.time()
        on = playing(sink)
        if self.tap and (on is None or self.tap.over):
            self.untap()
        if on is not None and not self.tap and now - self.tapped > 2:
            self.tapped, self.tap = now, Tap(sink)
        if on:
            self.silent = 0
        elif not self.silent:
            self.silent = now
        try:
            if on and not self.link and now >= self.retry:
                self.link = Link(self.info[key]['ip'], self.info[key]['port'])
                self.log('connected to ' + self.info[key]['name'])
            if not self.link:
                return
            self.link.poll(0.05)
            if now - self.heard > 0.9:
                self.heard = now
                self.volumes(sink)
            if on and self.tap:
                self.play(now)
            elif self.feed and now - self.silent > 0.6:  # paused: stop at once, not when what it holds has played
                self.quiet()
            elif not self.feed and now - self.silent > IDLE:
                self.leave()
        except OSError as e:
            self.log('connection lost: ' + str(e))
            self.status[key] = 'does not answer'
            self.again(now)
            _SEEN[0] = 0  # its address may be another one now

    def play(self, now):
        l = self.link
        if l.other:
            l.other = False
            self.log('stopped on the speaker, or another app plays there: paused')
            self.pause()
            self.quiet()
            return
        if not self.feed:
            port = self.serve()
            self.feed = Feed(self.tap, l.ip)  # from here nothing is missed, also while the speaker still starts its player
            FEEDS[self.feed.path] = self.feed
            self.url = f'http://{l.local}:{port}{self.feed.path}'
            self.loaded, l.why, l.state = 0, '', ''
        if self.feed.over:
            self.quiet()
            return
        if not l.app:
            if not l.launched or now - self.asked > 10:
                l.launched, self.asked, self.loaded = True, now, 0
                l.ask('receiver', {'type': 'LAUNCH', 'appId': APP_ID})
        elif not self.loaded:
            self.loaded = now
            l.ask('media', {'type': 'LOAD', 'autoplay': True, 'media': {
                'contentId': self.url, 'contentType': 'audio/flac', 'streamType': 'LIVE',
                'metadata': {'metadataType': 0, 'title': 'Homewave'}}}, l.app)
        elif l.state == 'PAUSED':  # paused on the speaker or in Google Home
            l.state = ''
            self.log('paused on the speaker')
            self.pause()
        elif l.why or (l.state == 'IDLE' and now - self.loaded > 5) or (not self.feed.asked and now - self.loaded > 10):
            why = l.why or ('ended the stream' if self.feed.asked else
                            f'cannot reach Homewave: port {self.port} may be closed in the firewall (homewave-setup ports opens it)')
            if self.status.get(self.key) != why:
                self.log(why)
            self.status[self.key] = why
            self.leave()
            self.again(now)
        elif l.state == 'PLAYING':
            self.status.pop(self.key, None)
            self.fails = 0

    def again(self, now):
        """Try later, and less and less often."""
        self.drop()
        self.fails += 1
        self.retry = now + min(60, 5 * self.fails)

    def volumes(self, sink):
        """The volume here and on the speaker are one: whichever side changed last counts."""
        l, here = self.link, sink_volume(sink)
        if here is None or l.volume is None:
            return
        if self.vol is None:  # just connected: as loud as the speaker is now
            self.vol = l.volume
        elif here != self.vol:
            self.vol = l.volume = here
            l.ask('receiver', {'type': 'SET_VOLUME', 'volume': {'level': here / 100}})
            return
        elif l.volume != self.vol:
            self.vol = l.volume
        if here != self.vol:
            _pactl('set-sink-volume', sink, str(self.vol) + '%')

    def quiet(self):
        """Stop what plays; the connection stays."""
        l, f, self.feed, self.loaded = self.link, self.feed, None, 0
        if f:
            FEEDS.pop(f.path, None)
            f.close()
        if l and l.app and l.media is not None:
            l.ask('media', {'type': 'STOP', 'mediaSessionId': l.media}, l.app)
            l.media = None

    def leave(self):
        """Stop, and free the speaker for others."""
        try:
            self.quiet()
            if self.link and self.link.app:
                self.link.ask('receiver', {'type': 'STOP', 'sessionId': self.link.session})
        except OSError:
            pass
        self.drop()

    def untap(self):
        t, self.tap = self.tap, None
        if t:
            t.close()

    def drop(self):
        l, self.link, f, self.feed = self.link, None, self.feed, None
        if f:
            FEEDS.pop(f.path, None)
            f.close()
        if l:
            l.close()

    def bytes_sent(self):
        return self.feed.sent if self.feed else 0


PLAYER = [None]
KICK = threading.Event()  # the speaker list was changed: look at once


def why(key):
    """What is wrong with a Cast speaker, or ''."""
    return PLAYER[0].status.get(key, '') if PLAYER[0] else ''


def watch(pause, listening):
    """Runs for as long as the web player does."""
    p = PLAYER[0] = Player(pause)
    looked, before, near = 0, None, [{}]

    def look():  # apart, as it takes a few seconds
        while True:
            if before:
                near[0] = found(5)
            time.sleep(15 if near[0] else 3)
    threading.Thread(target=look, daemon=True).start()
    while True:
        try:
            want = {v[5:]: k for k, v in radiocfg.speakers().items() if radiocfg.is_cast(v)}
            if want or before is None or before:
                if want != before or time.time() - looked > (20 if near[0] else 2):
                    if want and not near[0]:
                        near[0] = found()
                    looked, before = time.time(), want
                    p.outputs(want, near[0])
                dev = radiocfg.speaker_dev()
                off = listening() or os.path.exists(radiocfg.CFG + '/bt-off')  # disconnected: free for others at once
                p.tick(dev[5:] if radiocfg.is_cast(dev) and not off else None)
        except Exception as e:
            print('google cast:', type(e).__name__, e, flush=True)
            time.sleep(2)
        KICK.wait(0.3 if before else 2)
        KICK.clear()
