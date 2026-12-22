"""Voice control: hold a button, speak, let go. Everything happens on this server.

The page sends one recording. It is kept in memory only (never a file on a disk), made into text by whisper.cpp, overwritten
as soon as that is done, and after a minute at the very latest. understand() then says which of the page's own actions was meant; the page carries it
out, so a voice can do nothing that a tap could not, and the PIN lock holds for both.

The answer is spoken on the speaker in use, by Piper (speak.py), when that is installed and switched on.

While someone speaks, or the answer is spoken, the music goes down by 18 dB, on the player's own volume, which nothing else in Homewave uses:
the volume of the speaker stays what it was.
"""
import difflib, json, mmap, os, re, secrets, shutil, socket, struct, subprocess, sys, threading, time, unicodedata, urllib.parse
import radiocfg

MODEL = radiocfg.CFG + '/voice/ggml-base-q5_1.bin'
PIPER = radiocfg.CFG + '/voice/piper/bin/python'
VOICE = radiocfg.CFG + '/voice/voice.onnx'  # with voice.onnx.json next to it
SECONDS = 20          # the longest recording
KEEP = 60             # seconds a recording can exist at the very most; it is usually gone after one or two
LIMIT = 4 << 20       # bytes: more than 20 seconds in any format a browser records
DUCK = 10 ** (-18 / 60) * 100  # mpv's volume is cubic: this is 18 dB below 100
_one = threading.Lock()


def ready():
    return bool(shutil.which('whisper-cli')) and os.path.exists(MODEL)


# ---------------------------------------------------------------- the recording, as text
class Recording:
    """One recording, in memory that belongs to no file. forget() overwrites it and gives the memory back: as soon as the
    words are known, and in any case after KEEP seconds, whatever may be stuck by then."""

    def __init__(self, size):
        self.lock, self.sound, self.fds, self.proc, self.gone = threading.RLock(), bytearray(size), [], None, False
        self.timer = threading.Timer(KEEP, self.forget)
        self.timer.daemon = True
        self.timer.start()

    def receive(self, connection, stream, seconds=20):
        """Read it from the browser. One that stops half way is not waited for."""
        end, at, was = time.monotonic() + seconds, 0, connection.gettimeout()
        connection.settimeout(5)
        try:
            with memoryview(self.sound) as m:
                while at < len(m) and time.monotonic() < end and not self.gone:
                    n = stream.readinto1(m[at:])
                    if not n:
                        break
                    at += n
                return at == len(m)
        except OSError:
            return False
        finally:
            connection.settimeout(was)

    def memory(self, start=b''):
        with self.lock:
            if self.gone:
                raise RuntimeError('That took too long')
            fd = os.memfd_create('voice')
            self.fds.append(fd)
            at = 0
            while at < len(start):
                at += os.write(fd, memoryview(start)[at:])
            return fd

    def run(self, cmd, fds, seconds, out):
        with self.lock:
            if self.gone:
                raise RuntimeError('That took too long')
            self.proc = p = subprocess.Popen(cmd, pass_fds=fds, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL)
        try:
            text = p.communicate(timeout=seconds)[0]
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise
        if self.gone:
            raise RuntimeError('That took too long')
        if p.returncode:
            raise subprocess.CalledProcessError(p.returncode, cmd[0])
        return text

    def forget(self):
        with self.lock:
            self.timer.cancel()
            self.gone = True
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            self.sound[:] = bytes(len(self.sound))
            for fd in self.fds:
                os.pwrite(fd, bytes(os.fstat(fd).st_size), 0)
                os.ftruncate(fd, 0)
                os.close(fd)
            self.fds.clear()


def hear(rec, hint=''):
    """The words in a Recording: '' when nothing was said. It is forgotten afterwards."""
    busy = not _one.acquire(timeout=5)
    try:
        if busy:
            raise RuntimeError('Still busy with another request')
        raw = rec.memory(rec.sound)
        with rec.lock:
            rec.sound[:] = bytes(len(rec.sound))
        wav = rec.memory(bytes(44))  # room for the header
        rec.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', f'/proc/self/fd/{raw}', '-t', str(SECONDS), '-vn', '-ac', '1', '-ar', '16000',
                 '-f', 's16le', '-'], (raw,), 10, wav)
        with rec.lock:
            if rec.gone:
                raise RuntimeError('That took too long')
            n = (os.fstat(wav).st_size - 44) // 2 * 2
            if n < 32000 * .3:
                return ''
            with mmap.mmap(wav, 44 + n) as m:  # looked at where it is, without a copy
                m[:44] = struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36 + n, b'WAVE', b'fmt ', 16, 1, 1, 16000, 32000, 2, 16, b'data', n)
                with memoryview(m) as v, v[44:44 + n].cast('h') as pcm:
                    if max(pcm) < 250 and min(pcm) > -250:
                        return ''
        # whisper always looks at 30 seconds; for a short request a third of that is three times as fast
        ctx = max(512, int((n / 32000 + 1) * 50))
        t = rec.run(['nice', '-n', '10', shutil.which('whisper-cli'), '-m', MODEL, '-l', 'en', '-t', str(max(1, min(4, (os.cpu_count() or 2) - 1))),
                     '-ac', str(ctx if ctx < 1500 else 0), '-bs', '1', '-bo', '1', '-nf', '-nt', '-np', *(['--prompt', hint] if hint else []),
                     '-f', f'/proc/self/fd/{wav}'], (wav,), 25, subprocess.PIPE).decode('utf-8', 'replace')
        t = re.sub(r'\[[^\]]*\]|\([^)]*\)|\*[^*]*\*', ' ', t)  # [BLANK_AUDIO], (music), *sigh*
        return re.sub(r'\s+', ' ', t).strip()[:300]
    finally:
        rec.forget()
        if not busy:
            _one.release()


def hint(stations, speakers, artists=()):
    """Names to listen for, so they are written the way they are here. Whisper reads about 200 words of it."""
    out = 'Commands for a music player: play, pause, next song, volume, night mode, favourites.'
    for what, names in (('Speakers', speakers), ('Stations', stations), ('Artists', artists)):
        s = ''
        for n in names:
            if len(s) + len(n) > 220:
                break
            s += (', ' if s else '') + n
        out += f' {what}: {s}.' if s else ''
    return out


# ---------------------------------------------------------------- what was meant
ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
TENS = {w: 10 * i for i, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split(), 2)}


def plain(t):
    """Lower case, no accents or punctuation, so names compare whichever way they are written."""
    t = ''.join(c for c in unicodedata.normalize('NFKD', t.lower()) if not unicodedata.combining(c))
    t = t.replace('%', ' percent ').replace('&', ' and ').replace("'", '').replace('\u2019', '')
    return ' '.join(re.sub(r'[^\w]+', ' ', t).replace('_', ' ').split())


def number(t):
    if t.isdigit():
        return int(t)
    if t in ('hundred', 'one hundred', 'a hundred', 'full', 'maximum', 'max'):
        return 100
    if t in ('half',):
        return 50
    n = 0
    for w in t.split():
        if w in TENS and not n:
            n = TENS[w]
        elif w in ONES and (not n or n % 10 == 0 and 0 < ONES.index(w) < 10):
            n += ONES.index(w)
        else:
            return None
    return n


def _short(t):
    return re.sub(r'^(the|a|an) ', '', t)


def best(said, names, least=.8):
    """The name closest to what was heard, or None. names: pairs of a name and what it stands for."""
    q = _short(plain(said))
    if not q:
        return None
    top, sm = (least, None), difflib.SequenceMatcher(autojunk=False)
    sm.set_seq2(q)
    for n, v in names:
        p = _short(plain(n))
        if not p:
            continue
        if p == q or p.replace(' ', '') == q.replace(' ', ''):
            return n, v, 1.0
        if abs(len(p) - len(q)) > max(3, len(q) * .4):
            continue
        sm.set_seq1(p)
        if sm.real_quick_ratio() >= top[0] and sm.quick_ratio() >= top[0]:
            r = sm.ratio()
            if r >= top[0] and (top[1] is None or r > top[0]):
                top = (r, (n, v))
    return (*top[1], top[0]) if top[1] else None


def best_by(said, items, least=.8):
    """The album or song meant by "title" or "title by artist". items: title, artist, what it stands for. Of the artist one
    word is enough: "Dave Brubeck" is found as "The Dave Brubeck Quartet"."""
    title, _, artist = said.rpartition(' by ')
    word = max(plain(artist).split() or [''], key=len)
    if title and word:
        known = {}

        def fits(a):
            if a not in known:
                known[a] = any(difflib.SequenceMatcher(None, word, w).ratio() >= .75 for w in plain(a).split())
            return known[a]
        x = best(title, [(t, v) for t, a, v in items if fits(a)], least)
        if x:
            return x
    return best(said, [(t, v) for t, a, v in items], least)


def _q(s):
    return urllib.parse.quote(str(s), safe='')


def _do(say, *acts):
    return {'acts': list(acts), 'say': say}


THIS = '(?:this|that|it|the song|this song|the music|this one|this track)'


def understand(text, st):
    """What to do: {'acts': the page's own actions, in order, 'say': the answer}. st tells how things are and what
    there is to play (Things in radio-gui). Only whole sentences count: what is not understood does nothing."""
    t = plain(text)
    t = re.sub(r'^(?:(?:hey|hi|ok|okay|homewave|home wave|computer|please|now|so|um|uh) )+', '', t)
    t = re.sub(r'^(?:can|could|would|will) you (?:please )?', '', t)
    t = re.sub(r'(?: (?:please|now|for me|thanks|thank you|right now))+$', '', t)
    t = re.sub(r'^(?:i want to (?:hear|listen to)|i would like to (?:hear|listen to)|id like to (?:hear|listen to)|lets (?:hear|listen to)|listen to|put on|start|start playing) ', 'play ', t)
    is_ = lambda p: re.fullmatch(p, t)
    if not t:
        return _do("I didn't hear anything")

    # ---- the player
    if is_(r'(?:play |go to )?(?:the )?next(?: (?:song|track|one|station))?|skip(?: ' + THIS + r')?'):
        return _do('Next', 'next')
    if is_(r'(?:play |go to )?(?:the )?(?:previous|last)(?: (?:song|track|one|station))|previous|go back|back'):
        return _do('Previous', 'prev')
    if is_(r'(?:turn |switch )?(?:the )?radio off|(?:turn|switch) off(?: the)? radio|stop the radio|(?:turn|switch) ' + THIS + r'? ?off'):
        return _do('Radio off', 'radio') if st.on else _do('The radio is off already')
    if is_(r'(?:turn |switch )?(?:the )?radio on|(?:turn|switch) on(?: the)? radio|play(?: the)? radio'):
        return _do('The radio is on already') if st.on else _do('Radio on', 'radio')
    if is_(r'(?:pause|stop)(?: (?:playing|the player|' + THIS + r'))?|be quiet|silence'):
        return _do('Paused', 'pause') if st.on and not st.paused else _do('Nothing is playing')
    if is_(r'(?:play|resume|continue|go on|unpause|carry on)(?: (?:playing|music|' + THIS + r'))?'):
        return _do('Radio on', 'radio') if not st.on else _do('Playing', 'pause') if st.paused else _do('Playing already')
    if is_(r'(?:turn )?(?:the )?shuffle(?: (?:on|off))?|(?:turn|switch) (?:on|off)(?: the)? shuffle|shuffle ' + THIS):
        want = not re.search(r'\boff\b', t)
        return _do('Shuffle on' if want else 'Shuffle off', *(['shuffle'] if want != st.shuffled else []))
    if is_(r'repeat(?: (?:on|off|' + THIS + r'))?|(?:turn|switch) (?:on|off) repeat|stop repeating'):
        want = not re.search(r'\boff\b|^stop', t)
        return _do('Repeating this song' if want else 'Repeat off', *(['repeat'] if want != st.looped else []))

    # ---- volume
    m = is_(r'(?:(?:set|turn|put|change)(?: up| down)? )?(?:the )?(?:volume|sound|music|it)(?: up| down)?(?: to| at)? ([\w ]+?)(?: percent)?')
    if m and number(m.group(1)) is not None:
        n = min(100, number(m.group(1)))
        return _do(f'Volume {n} percent', f'volset/{n}')
    little, much = r' (?:a little bit|a tiny bit|a little|a bit|slightly)\b', r' (?:a lot|much)\b'
    v = re.sub(little + '|' + much, '', ' ' + t).strip()
    it = '(?:it|the volume|the music|the sound|the radio|volume|music|sound|' + THIS + ')'
    up = re.fullmatch(f'(?:(?:turn |make )?(?:{it} )?(?:up|louder)|turn up(?: {it})?|(?:raise|increase) {it})', v)
    if up or re.fullmatch(f'(?:(?:turn |make )?(?:{it} )?(?:down|quieter|softer|lower)|turn down(?: {it})?|(?:lower|decrease|reduce) {it})', v):
        step = 5 if re.search(little, ' ' + t) else 20 if re.search(much, ' ' + t) else 10
        if st.volume is None:
            return _do('There is no volume to change now')
        n = max(0, min(100, st.volume + (step if up else -step)))
        return _do(f'Volume {n} percent', f'volset/{n}')
    if is_(r'(?:what is |whats |how loud is )?(?:the )?volume'):
        return _do('There is no volume now' if st.volume is None else f'The volume is {st.volume} percent')

    # ---- night mode, the song
    if is_(r'(?:(?:turn|switch) (?:on|off) )?(?:the )?night ?mode(?: (?:on|off))?|(?:turn|switch) (?:the )?night ?mode (?:on|off)|good night mode'):
        want = not st.night if not re.search(r'\bo(?:n|ff)\b', t) else bool(re.search(r'\bon\b', t))
        return _do('Night mode on' if want else 'Night mode off', *(['night'] if want != st.night else []))
    if is_(r'(?:what|which|whats)(?: is)?(?: the)?(?: name of)?(?: (?:this|the|that))?(?: (?:song|track|music))?(?: (?:is|called))*(?: (?:this|playing|it|that|on))*|who is (?:this|playing|singing|that)(?: song)?|who (?:sings|plays|made) ' + THIS + '|whos (?:this|singing|playing)'):
        if not st.on or not st.title:
            return _do('Nothing is playing')
        return _do(f'This is {st.title}' + (f' by {st.artist}' if st.artist else '') + (f', from {st.album}' if st.album else ''))
    if is_(r'(?:remove|take) ' + THIS + r' (?:from|off)(?: my| the)? favou?rites?|(?:unlike|dislike) ' + THIS):
        return _do('No longer a favourite', 'fav') if st.fav else _do("This isn't a favourite")
    if is_(r'(?:add|put|save) ' + THIS + r'(?: to| in)?(?: my| the)? favou?rites?|(?:i )?(?:like|love|favou?rite|heart) ' + THIS):
        return _do('Already a favourite') if st.fav else _do('Added to your favourites', 'fav')

    # ---- another speaker
    def speaker(said):
        x = best(re.sub(r' speakers?$', '', said), [(n, n) for n in st.speakers], .6)
        return x and x[0]
    m = is_(r'(?:(?:play|put|move|switch|send|change)(?: (?:' + THIS + r'|everything|the speaker|speakers?))? (?:on|to|over to|through)|use) (?:the |my )?(.+)')
    if m and speaker(m.group(1)) and not (t.startswith('switch to') and st.find('station', m.group(1), 1)):
        n = speaker(m.group(1))
        return _do(f'Playing on {n}', 'spk/' + _q(n))

    # ---- something to play
    m = re.fullmatch(r'(?:play|switch to|change to|place|played|plays) (.+)', t) \
        or re.fullmatch('please (.+)', plain(text))  # what "play" is often heard as
    if not m:
        return _do("I didn't understand that")
    what = re.sub(r'(?: (?:please|now|for me|thanks|thank you|right now))+$', '', m.group(1))
    x = play(what, st, 1)  # a name with "on" in it is itself, before it is a speaker
    m = re.fullmatch(r'(.+) (?:on|through|in) (?:the |my )?(.+)', what)
    if not x and m and speaker(m.group(2)):
        n = speaker(m.group(2))
        x = play(m.group(1), st, 1) or play(m.group(1), st, .8)
        if x:
            return _do(f"{x['say']} on {n}", 'spk/' + _q(n), *x['acts'])
    x = x or play(what, st, .8)
    return x or _do(f"I couldn't find {what}")


def play(what, st, least):
    """The one thing that is meant by a name: a station, an artist, an album, a song or a genre."""
    def got(kind, name):
        r = st.find(kind, name, least)
        return r and _do(*r)
    m = re.fullmatch(r'(?:the |my )?(?:station|radio station) (.+)|(.+) station', what)
    if m and got('station', m.group(1) or m.group(2)):
        return got('station', m.group(1) or m.group(2))
    m = re.fullmatch(r'(?:the )?(album|song|track|artist|band|genre|style) (.+)', what)
    if m:
        kind = {'track': 'song', 'band': 'artist', 'genre': 'tag', 'style': 'tag'}.get(m.group(1), m.group(1))
        return got(kind, m.group(2))
    m = re.fullmatch(r'(?:(?:something|anything|music|songs?|some music|some songs|more|some|tracks|a song|the music|the songs) (?:by|from|of) )(.+)', what)
    if m:
        return got('artist', m.group(1))
    m = re.fullmatch(r'(?:some |more |any )(.+?)(?: music| songs)?', what)
    if m:
        what = m.group(1)
    by = ' by ' in what
    for kind in ('station', 'artist', 'tag', 'album', 'song') if not by else ('album', 'song', 'station', 'artist'):
        r = got(kind, what) or (kind in ('station', 'tag') and re.search(r' (?:music|radio)$', what) and got(kind, re.sub(r' (?:music|radio)$', '', what)))
        if r:
            return r
    return None


# ---------------------------------------------------------------- the music goes down while someone speaks
SOCK = '/tmp/radio-mpv.sock'
MARK = '/tmp/radio-duck'  # there while it is down: a restart in between then puts it back


def _volume(sock, value=None):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(1)
    try:
        s.connect(sock)
        s.sendall((json.dumps({'command': ['get_property', 'volume'] if value is None else ['set_property', 'volume', round(value, 2)], 'request_id': 9}) + '\n').encode())
        buf = b''
        while True:
            c = s.recv(65536)
            if not c:
                return None
            buf += c
            *lines, buf = buf.split(b'\n')
            for l in lines:
                d = json.loads(l)
                if d.get('request_id') == 9:
                    return d.get('data') if d.get('error') == 'success' else None
    except (OSError, ValueError):
        return None
    finally:
        s.close()


class Duck:
    def __init__(self):
        self.lock, self.until, self.thread, self.at, self.base = threading.Lock(), 0, None, 1.0, 100.0

    def players(self):
        two = [SOCK + x for x in ('.a', '.b') if os.path.exists(SOCK + x)]
        up = [s for s in two if _volume(s) is not None]
        return up or [SOCK]

    def put_back(self):
        """At start: a restart while the music was down."""
        try:
            base = float(open(MARK).read())
        except (OSError, ValueError):
            return
        for s in self.players():
            _volume(s, base)
        os.remove(MARK)

    def down(self, seconds):
        """Down, and up again by itself after this many seconds, whatever happens to the page."""
        with self.lock:
            self.until = time.monotonic() + seconds
            if not self.thread:
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()

    def up(self):
        self.until = 0

    def _run(self):
        try:
            v = next((x for x in map(_volume, self.players()) if x), None)
            self.base = v or 100.0
            with open(MARK, 'w') as f:
                f.write(str(self.base))
            last, n = None, 0
            while True:
                low = time.monotonic() < self.until
                n += 1
                self.at = max(0.0, self.at - .2) if low else min(1.0, self.at + .06)
                if self.at != last or low and n % 6 == 0:  # again now and then: a new station starts a new player
                    for s in self.players():
                        _volume(s, self.base * 10 ** (-18 / 60 * (1 - self.at)))  # even steps in dB
                    last = self.at
                if self.at >= 1 and not low:
                    with self.lock:
                        if time.monotonic() >= self.until:
                            self.thread = None
                            break
                time.sleep(.05)
        except Exception as e:
            print('voice: volume:', type(e).__name__, file=sys.stderr, flush=True)
            self.thread = None
        finally:
            if self.thread is None:
                for s in self.players():
                    _volume(s, self.base)
                try:
                    os.remove(MARK)
                except OSError:
                    pass


duck = Duck()


# ---------------------------------------------------------------- the answer, spoken
def speaks():
    return os.path.exists(PIPER) and os.path.exists(VOICE)


def wanted():
    return speaks() and radiocfg.fresh().get('voice_answers', True) is not False


class Answers:
    def __init__(self):
        self.lock, self.turn, self.waiting, self.playing, self.kept = threading.Lock(), threading.Lock(), None, None, {}

    def _start(self):
        p = subprocess.Popen(['nice', '-n', '5', PIPER, '-B', os.path.dirname(os.path.realpath(__file__)) + '/speak.py', VOICE],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        t = threading.Timer(60, p.kill)  # nothing to say after all
        t.daemon = True
        t.start()
        return p

    def prepare(self):
        """Someone begins to speak: be quiet, and load the voice for the answer."""
        with self.lock:
            if self.playing and self.playing.poll() is None:
                self.playing.kill()
            if wanted() and (not self.waiting or self.waiting.poll() is not None):
                self.waiting = self._start()

    def keep(self, text):
        """The page asks for an answer by its number, once it is done: it cannot make the speaker say just anything."""
        with self.lock:
            while len(self.kept) > 20:
                self.kept.pop(next(iter(self.kept)))
            k = secrets.token_urlsafe(9)
            self.kept[k] = text
            return k

    def take(self, k):
        with self.lock:
            return self.kept.pop(k, None)

    def say(self, text, sink):
        """Speak on this output, with the music down only for as long as that takes."""
        with self.lock:
            p, self.waiting = self.waiting, None
        if not p or p.poll() is not None:
            p = self._start()
        try:
            sound = p.communicate((' '.join(text.split())[:300] + '\n').encode(), timeout=30)[0]
        except subprocess.TimeoutExpired:
            p.kill()
            return
        rate = json.load(open(VOICE + '.json'))['audio']['sample_rate']
        with self.turn:
            if not sound:
                return
            try:
                duck.down(len(sound) / 2 / rate + 6)  # at most; up() below is when it is over
                q = subprocess.Popen(['pacat', '--playback', '--device=' + sink, '--rate=%d' % rate, '--format=s16le', '--channels=1',
                                      '--latency-msec=150', '--client-name=homewave-voice', '--stream-name=Answer'], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
                with self.lock:
                    self.playing = q
                # a moment of silence first: the music goes down, and a speaker that slept wakes up
                q.communicate(bytes(2 * int(rate * .4)) + sound, timeout=len(sound) / 2 / rate + 15)
            except subprocess.TimeoutExpired:
                q.kill()
            finally:
                duck.up()


answers = Answers()
