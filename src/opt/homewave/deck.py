"""Two decks: songs crossfade, like a DJ mixing two players.

Each song plays from start to end on one player (deck). The other deck already has the next song
loaded and paused, silent; near the end of the song it starts and the two cross over. With crossfade off,
songs play on, gapless, on the same deck.

Everything else in Homewave keeps talking to /tmp/radio-mpv.sock as before: this module answers there and
passes each request to the deck that is playing, so the web page, terminal, Bluetooth buttons, Home
Assistant and the saved spots do not need to know there are two players.
"""
import ctypes, json, math, os, signal, socket, subprocess, threading, time
import radiocfg

SILENT = -80.0  # dB: the waiting deck
MUTATE = {'loadlist', 'loadfile', 'playlist-clear', 'playlist-remove', 'playlist-move', 'playlist-shuffle',
          'playlist-unshuffle'}


def db(f):
    return 20 * math.log10(f) if f > 0.0001 else SILENT


_mpv = None


def ask_mpv():
    """Does this mpv have volume-gain? Those before 0.38 (Ubuntu 24.04, Debian 12) do not. Asked while the radio gets ready,
    so that nothing waits for the answer."""
    global _mpv
    _mpv = _mpv or subprocess.Popen(['mpv', '--no-config', '--volume-gain=0', '--version'], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return _mpv


def has_gain():
    try:
        return ask_mpv().wait(timeout=10) == 0
    except (OSError, subprocess.SubprocessError):
        return True


def as_volume(gain, volume=100.0):
    """The volume that makes a player without volume-gain as loud as this gain in dB does: mpv takes the cube of its volume."""
    return round(volume * 10 ** (gain / 60), 3)


def level(gain):
    """How a player starts with this gain in dB."""
    return ['--volume-gain=%.2f' % gain] if has_gain() else ['--volume-max=1000', '--volume=%.3f' % as_volume(gain)]


def own_output(i, device):
    """The output of a deck: a speaker is shared, but in a browser each deck has its own."""
    return device.replace('pulse/' + radiocfg.WEB[0], 'pulse/' + radiocfg.WEB[i]) if str(device).endswith('pulse/' + radiocfg.WEB[0]) else device


def _die_with_parent():
    try:
        ctypes.CDLL('libc.so.6').prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG: a deck never outlives Homewave
    except Exception:
        pass


class Deck:
    def __init__(self, name, sock):
        self.name, self.sock, self.proc = name, sock, None
        self.one = None  # a player without volume-gain: the volume and the gain that its one level is made of

    def call(self, cmd, timeout=3):
        if self.one and cmd[1:2] in (['volume'], ['volume-gain']):
            if cmd[0] != 'set_property':
                return {'data': self.one[cmd[1]], 'error': 'success'}
            self.one[cmd[1]] = float(cmd[2])
            cmd = ['set_property', 'volume', as_volume(self.one['volume-gain'], self.one['volume'])]
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(timeout)
        try:
            s.connect(self.sock)
            s.sendall((json.dumps({"command": cmd, "request_id": 1}) + "\n").encode())
            buf = b''
            while True:
                chunk = s.recv(1 << 20)
                if not chunk:
                    return None
                buf += chunk
                *lines, buf = buf.split(b'\n')
                for line in lines:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get('request_id') == 1:
                        return d
        except OSError:
            return None
        finally:
            s.close()

    def get(self, prop):
        d = self.call(['get_property', prop])
        return d.get('data') if d and d.get('error') == 'success' else None

    def set(self, prop, value):
        return self.call(['set_property', prop, value])


class Decks:
    def __init__(self, sock, mpv_args, playlist, files, first, gain, xf, skip, log, solo=lambda p: False, timed=lambda p: False):
        self.timed = timed  # internet radio between the songs: it has no end and plays until Next
        self.heard = [None, 0.0, 0.0]  # which one, seconds without sound, when last looked
        self.solo = solo  # never crossfaded, in or out: talk
        self.sock, self.args, self.playlist, self.files = sock, mpv_args, playlist, files
        self.first, self.gain, self.xfget, self.skip, self.log = first, gain, xf, skip, log
        self.d = [Deck('a', sock + '.a'), Deck('b', sock + '.b')]
        self.live = 0
        self.fade = None
        self.dirty = False
        self.prep_wanted = True
        self.seen = None
        self.nxt = None          # (index, file) loaded and waiting on the other deck
        self.lock = threading.RLock()
        self.asked = threading.Event()  # the listener did something: the loop looks at once
        self.watchers = []       # clients watching 'path'
        self.last_path = None

    # ------------------------------------------------------------------ level
    def set_gain(self, deck, value):
        deck.set('volume-gain', round(max(value, SILENT), 2))

    # ------------------------------------------------------------------ start
    def launch(self):
        n = len(self.files)
        for f in (self.sock, self.d[0].sock, self.d[1].sock):
            try:
                os.remove(f)
            except OSError:
                pass
        g0 = self.gain(self.files[self.first])
        ahead = (self.first + 1) % n
        if self.timed(self.files[ahead]):
            ahead = self.first  # a live stream is opened when it is its turn, not before
        for i, deck in enumerate(self.d):
            extra = ['--playlist-start=%d' % self.first, *level(g0)] if i == 0 else \
                    ['--pause', '--playlist-start=%d' % ahead, *level(SILENT)]
            if not has_gain():
                deck.one = {'volume': 100.0, 'volume-gain': SILENT if i else round(g0, 2)}
            deck.proc = subprocess.Popen(['mpv'] + [own_output(i, x) for x in self.args] + ['--input-ipc-server=' + deck.sock,
                                         '--playlist=' + self.playlist, '--loop-playlist=inf'] + extra,
                                         preexec_fn=_die_with_parent)
        for _ in range(200):
            if all(os.path.exists(x.sock) and x.get('playlist-count') for x in self.d):
                break
            time.sleep(0.05)

    # ------------------------------------------------------------------ the deck that waits
    def copy_playlist(self, src, dst):
        pl = src.get('playlist') or []
        path = '/tmp/radio-deck.m3u'
        open(path, 'w').write('\n'.join(e.get('filename', '') for e in pl) + '\n')
        dst.set('pause', True)
        self.set_gain(dst, SILENT)
        dst.call(['loadlist', path, 'replace'])

    def prepare(self):
        """Load the next song, paused and silent, on the deck that waits."""
        L, I = self.d[self.live], self.d[1 - self.live]
        n, pos = L.get('playlist-count'), L.get('playlist-pos')
        self.nxt = None
        if not n or n < 2 or pos is None:
            return
        idx = (pos + 1) % n
        target = L.get('playlist/%d/filename' % idx)
        if self.dirty or I.get('playlist-count') != n or I.get('playlist/%d/filename' % idx) != target:
            self.copy_playlist(L, I)
            self.dirty = False
        if target and self.timed(target):
            return
        I.set('pause', True)
        self.set_gain(I, SILENT)
        I.set('keep-open', 'no')
        if I.get('playlist-pos') != idx or (I.get('time-pos') or 0) > 0.5 or I.get('eof-reached'):
            I.call(['playlist-play-index', idx])
        self.nxt = (idx, target)
        threading.Thread(target=self.gain, args=(target,), daemon=True).start()  # looked up ahead

    # ------------------------------------------------------------------ crossfade
    def start_fade(self, cur, rem):
        L, I = self.d[self.live], self.d[1 - self.live]
        idx, nxt = self.nxt
        if I.get('path') != nxt:
            return False
        g_out, g_in = self.gain(cur), self.gain(nxt)
        self.set_gain(I, g_in + SILENT)
        L.set('keep-open', 'always')  # the old song stops at its end, it does not go on to the next one
        I.set('pause', False)
        self.fade = {'out': L, 'in': I, 'g_out': g_out, 'g_in': g_in, 't0': time.time(), 'len': max(rem, 0.2)}
        self.live = 1 - self.live
        self.nxt = None
        self.log('crossfade: %s -> %s over %.1f s' % (os.path.basename(cur), os.path.basename(nxt), rem))
        return True

    def step_fade(self):
        F = self.fade
        rem = F['out'].get('time-remaining')
        el = time.time() - F['t0']
        f = 1.0 if rem is None or F['out'].get('eof-reached') else 1 - rem / F['len']
        if el > F['len'] + 1:
            f = 1.0
        f = min(max(f, 0.0), 1.0)
        if f >= 1:
            self.end_fade()
            return
        self.set_gain(F['in'], F['g_in'] + db(math.sin(f * math.pi / 2)))
        self.set_gain(F['out'], F['g_out'] + db(math.cos(f * math.pi / 2)))

    def end_fade(self):
        F, self.fade = self.fade, None
        if not F:
            return
        F['out'].set('pause', True)
        self.set_gain(F['out'], SILENT)
        F['out'].set('keep-open', 'no')
        self.set_gain(F['in'], F['g_in'])
        self.prep_wanted = True
        self.emit_path(F['in'].get('path'))

    # ------------------------------------------------------------------ internet radio between the songs
    def on_air(self, L, key):
        """On to what is next when no sound comes in from the radio station. True when it just went."""
        now = time.time()
        if self.heard[0] != key:
            self.heard = [key, 0.0, now]
            return False
        dt, self.heard[2] = now - self.heard[2], now
        if L.get('pause') or (L.get('playlist-count') or 0) < 2:
            return False
        self.heard[1] = self.heard[1] + dt if L.get('time-pos') is None or L.get('paused-for-cache') else 0.0
        if self.heard[1] < 20:
            return False
        self.log('radio: no sound, on to what is next')
        self.heard = [None, 0.0, now]
        L.call(['playlist-next'])
        self.prep_wanted = True
        return True

    # ------------------------------------------------------------------ main loop
    def loop(self):
        tick, rest = 0, 0
        while True:
            if rest and self.asked.wait(rest):  # never with the lock held: a button would wait that long
                self.asked.clear()
            time.sleep(0.03)
            tick, rest = tick + 1, 0
            try:
                xf = float(self.xfget() or 0)
            except Exception:
                xf = 0.0
            try:
                with self.lock:
                    if self.fade:
                        self.step_fade()
                        continue
                    L = self.d[self.live]
                    if tick % 8 == 0:
                        at = L.get('path')
                        if at and self.timed(at):
                            if self.on_air(L, (L.get('playlist-pos'), at)):
                                continue
                    if xf <= 0:
                        self.nxt, self.seen = None, None  # crossfade off: the other deck sleeps, paused, loading nothing
                        continue
                    if tick % 8 == 0 or self.prep_wanted:  # about four times a second
                        key = (L.get('playlist-pos'), L.get('path'))
                        if key != self.seen or self.prep_wanted or self.dirty:
                            self.seen, self.prep_wanted = key, False
                            self.prepare()
                    if xf <= 0 or not self.nxt:
                        continue
                    rem = L.get('time-remaining')
                    if rem is None or rem > xf or rem < 0.3:
                        if rem is not None and rem > xf + 2:
                            rest = 0.2  # far from the end: look less often
                        continue
                    cur = L.get('path')
                    nxt = self.nxt[1]
                    dur = L.get('duration') or 0
                    if (not cur or self.skip(nxt) or self.solo(cur) or self.solo(nxt)
                            or L.get('pause') or L.get('loop-file') not in (False, 'no', None)
                            or dur < 2 * xf):
                        continue
                    self.start_fade(cur, rem)
            except Exception as e:
                self.log('deck error: %s' % e)

    # ------------------------------------------------------------------ level when a song starts on its own
    def observe(self, deck):
        while True:
            s = socket.socket(socket.AF_UNIX)
            try:
                s.connect(deck.sock)
                s.sendall(b'{"command":["observe_property",1,"path"]}\n')
                buf = b''
                while True:
                    chunk = s.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                    *lines, buf = buf.split(b'\n')
                    for line in lines:
                        try:
                            ev = json.loads(line)
                        except ValueError:
                            continue
                        if ev.get('event') == 'property-change' and ev.get('name') == 'path' and ev.get('data'):
                            p = ev['data']
                            if self.d[self.live] is deck and not self.fade:
                                t0 = time.time()
                                g = self.gain(p)
                                if self.d[self.live] is deck and not self.fade:
                                    self.set_gain(deck, g)
                                    self.log('gain %s dB %d ms' % (round(g, 2), (time.time() - t0) * 1000))
                                    self.emit_path(p)
            except OSError:
                pass
            finally:
                s.close()
            time.sleep(1)

    # ------------------------------------------------------------------ the shared control socket
    def emit_path(self, p):
        if p == self.last_path:
            return
        self.last_path = p
        for conn, oid in list(self.watchers):
            try:
                conn.sendall((json.dumps({"event": "property-change", "id": oid, "name": "path", "data": p})
                              + "\n").encode())
            except OSError:
                self.watchers.remove((conn, oid))

    def command(self, cmd, conn):
        if not isinstance(cmd, list) or not cmd:
            return {'error': 'invalid parameter'}
        name = cmd[0]
        if name == 'get_property' and cmd[1:2] == ['pid']:
            return {'data': os.getpid(), 'error': 'success'}  # stays the same when the decks take turns
        if name == 'get_property' and cmd[1:2] == ['homewave/decks']:
            return {'data': {'live': self.live, 'fade': bool(self.fade)}, 'error': 'success'}
        if name in ('get_property', 'get_property_string'):
            F = self.fade  # during a crossfade the old song is still the one shown, until it has faded out
            return (F['out'] if F else self.d[self.live]).call(cmd) or {'error': 'property unavailable'}
        if name == 'observe_property' and len(cmd) > 2 and cmd[2] == 'path':
            self.watchers.append((conn, cmd[1]))
            return {'error': 'success'}
        with self.lock:
            if self.fade:
                self.end_fade()  # anything the listener does finishes the crossfade first
                if name == 'playlist-next':
                    return {'error': 'success'}  # Next during a crossfade: straight to the song that is coming in
            if name == 'quit':
                for deck in self.d:
                    deck.call(cmd)
                return {'error': 'success'}
            if name == 'set_property' and len(cmd) > 1 and cmd[1] in ('audio-device', 'audio-samplerate') \
                    or name == 'ao-reload':
                i = 1 - self.live
                if cmd[1:2] == ['audio-device'] and len(cmd) > 2:
                    self.d[i].call(cmd[:2] + [own_output(i, cmd[2])])
                    cmd = cmd[:2] + [own_output(self.live, cmd[2])]
                else:
                    self.d[i].call(cmd)
            r = self.d[self.live].call(cmd) or {'error': 'error running command'}
            if name in MUTATE:
                self.dirty = True
            self.prep_wanted = True
            self.asked.set()
            return r

    def client(self, conn):
        buf = b''
        try:
            while True:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                buf += chunk
                *lines, buf = buf.split(b'\n')
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line)
                        cmd, rid = msg.get('command'), msg.get('request_id')
                    except (ValueError, AttributeError):
                        msg, rid = None, None
                        cmd = line.decode(errors='replace').split()  # mpv's plain text commands
                    r = dict(self.command(cmd, conn))
                    r.pop('request_id', None)
                    if rid is not None:
                        r['request_id'] = rid
                    try:
                        conn.sendall((json.dumps(r) + "\n").encode())
                    except OSError:
                        pass
        except OSError:
            pass
        finally:
            self.watchers = [w for w in self.watchers if w[0] is not conn]
            conn.close()

    def serve(self):
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(self.sock)
        srv.listen(16)
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=self.client, args=(conn,), daemon=True).start()

    # ------------------------------------------------------------------ run until a deck stops
    def run(self):
        self.launch()
        for target, args in ((self.serve, ()), (self.loop, ()), (self.observe, (self.d[0],)),
                             (self.observe, (self.d[1],))):
            threading.Thread(target=target, args=args, daemon=True).start()
        while all(x.proc.poll() is None for x in self.d):
            time.sleep(0.5)
        for x in self.d:
            if x.proc.poll() is None:
                x.proc.terminate()
        for f in (self.sock, self.d[0].sock, self.d[1].sock):
            try:
                os.remove(f)
            except OSError:
                pass
        return 0


def unstick(get, send, reset, log, every=2.0, stuck=6.0, again=15.0, stop=lambda: False, dead=None, wait=10.0):
    """Get the music going again when the sound output hangs: the speaker is there, but takes no sound (PipeWire
    sometimes fails to start a Bluetooth speaker just as the radio restarts). A song that should play and does not
    move has its output opened anew; when that does not help, the speaker's output is reset as well. A player that gives no
    answer at all for wait seconds hangs in the sound system itself: dead() starts it anew."""
    last, since, tries, mute = None, time.time(), 0, None
    while not stop():
        time.sleep(every)
        try:
            paused = get('pause')
            if paused is None and dead:
                mute = mute or time.time()
                if time.time() - mute > wait:
                    log('the player does not answer: starting it anew')
                    mute = None
                    dead()
                continue
            mute = None
            now = (get('path'), get('time-pos'))
            waits = now[1] is None or paused is not False or get('paused-for-cache') or get('seeking') or get('eof-reached')
        except OSError:
            now, waits, mute = None, True, None
        if waits or now != last:
            if tries and not waits:
                log('sound output: playing again')
            last, since, tries = now, time.time(), 0 if not waits else tries
            continue
        if time.time() - since < (again if tries else stuck):
            continue
        tries += 1
        log('sound output: stuck at %d s, opening it anew (%d)' % (now[1], tries))
        try:
            if tries > 1:
                reset()
            send(['ao-reload'])
        except Exception as e:
            log('sound output: %s' % type(e).__name__)
        since = time.time()


def run(sock, mpv_args, playlist, files, first, gain, xf, skip=lambda p: False, log=print, solo=lambda p: False, timed=lambda p: False):
    return Decks(sock, mpv_args, playlist, files, first, gain, xf, skip, log, solo, timed).run()
