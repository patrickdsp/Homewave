"""Voice control: hold a button, speak, let go. Everything happens on this server.

The page sends one recording. It is kept in memory only (never a file on a disk), made into text by whisper.cpp, overwritten
as soon as that is done, and after a minute at the very latest. understand() then says which of the page's own actions was meant; the page carries it
out, so a voice can do nothing that a tap could not, and the PIN lock holds for both.

The answer is spoken by Piper (speak.py), when that is installed and switched on: on the speaker in use, or by the page
it was asked on.

While someone speaks, or the answer is spoken on the speaker, the music goes down by 18 dB, on the player's own volume, which nothing else in Homewave uses:
the volume of the speaker stays what it was.
"""
import array, collections, difflib, hashlib, json, mmap, os, queue, re, secrets, shutil, socket, struct, subprocess, sys, threading, time, unicodedata, urllib.parse, urllib.request
import radiocfg, voiceparts

MODEL, program = voiceparts.MODEL, voiceparts.program
DIR = radiocfg.CFG + '/voice/voices'
# The voices to choose from: only those whose licence lets anyone use them. Downloaded when picked, each from one fixed version,
# and checked. Natural ones (Kokoro, Apache 2.0) sound better and take a second or more for an answer; fast ones (Piper) hardly any
Voice = collections.namedtuple('Voice', 'name about natural files')  # files: name in DIR, address, bytes, sha256
KOKORO = 'https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/1939ad2a8e416c0acfeecc08a694d14ef25f2231/'
PIPERS = 'https://huggingface.co/rhasspy/piper-voices/resolve/97f2183611472245675bc257b5849a85ad0e853e/'
SHARED = [('kokoro/tokenizer.json', KOKORO + 'tokenizer.json', 3497, '77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34'),
          ('kokoro/model.onnx', KOKORO + 'onnx/model_quantized.onnx', 92361116, 'fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478')]


def _natural(k, name, about, sha):
    return 'kokoro-' + k, Voice(name, about, True, SHARED + [(f'kokoro/{k}.bin', f'{KOKORO}voices/{k}.bin', 522240, sha)])


def _fast(k, name, about, size, sha, shaj):
    at = f"{PIPERS}en/{k.split('-')[0]}/{k.split('-')[1]}/medium/{k}.onnx"
    return k, Voice(name, about, False, [(k + '.onnx.json', at + '.json', None, shaj), (k + '.onnx', at, size, sha)])


VOICES = dict([
    _natural('af_heart', 'Heart', 'American English', 'd583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b'),
    _natural('af_bella', 'Bella', 'American English', 'f69d836209b78eb8c66e75e3cda491e26ea838a3674257e9d4e5703cbaf55c8b'),
    _natural('am_michael', 'Michael', 'American English', '1d1f21dd8da39c30705cd4c75d039d265e9bc4a2a93ed09bc9e1b1225eb95ba1'),
    _natural('am_fenrir', 'Fenrir', 'American English', 'c27989f741f7ee34d273a39d8a595cc0837d35f5ced9a29b7cc162614616df43'),
    _natural('bf_emma', 'Emma', 'British English', '669fe0647f9dd04fcab92f1439a40eeb4c8b4ab1f82e4996fe3d918ce4a63b73'),
    _natural('bm_george', 'George', 'British English', 'c4b235a4c1f2cd3b939fed08b899ce9385638b763f7b73a59616c4fc9bd6c9bc'),
    _fast('en_GB-alba-medium', 'Alba', 'British English, Scottish', 63221984,
          '1f9da809b6da1ef4190bb5dd6cce4f4af803274539e9cf9e0693085150bac3d7', 'ed4b1f015a8aae5eb26d4bdeed7b712c660f5698a0dd954aa6df9c8be60b900b'),  # CC BY 4.0
    _fast('en_GB-cori-medium', 'Cori', 'British English', 63221984,
          '2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995', '7204f5ead17759278419129290e51ebb414f09f7ac6cd0e567532592956bbbac'),  # CC BY 4.0
    _fast('en_GB-northern_english_male-medium', 'Northern', 'British English', 63221984,
          '41199d55776c142c151e018cf77bea80ca5f01b7b834f81cd781df5b751bf2fb', '0159d481609238e47e31114496d004b86d7b49d1f95a81adfb6e5ff758d99013'),  # CC BY-SA 4.0
    _fast('en_US-joe-medium', 'Joe', 'American English', 63221984,
          'abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2', '9b91a652090ffa8a49e36569afa9acc8ead2b3a22a950e8e6ca11914f3e85d56'),  # CC0
    _fast('en_US-john-medium', 'John', 'American English', 63531379,
          '789c6c875726e627ddee93d51d8727859abe9c091c3d141591f4b83c2072e988', 'af60f177b6b550f3d7a302720c0fb89e7f94a82b5dca464775ef63b1c69ba09a'),  # public domain
    _fast('en_US-kristin-medium', 'Kristin', 'American English', 63531379,
          '5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4', '5681426d4aead22195de70531eeeeddb46493cfaffc5764b2ea3db73428b651c'),  # public domain
    _fast('en_US-ljspeech-medium', 'LJ', 'American English', 63531379,
          '6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22', '141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860'),  # public domain
    _fast('en_US-norman-medium', 'Norman', 'American English', 63531379,
          'b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71', '6c2db7f558a4a8deb9fe822583c1c5105f6c4e834dd0f9de8ad17a888ee9fe1d'),  # public domain
])
SECONDS = 20          # the longest recording
KEEP = 60             # seconds a recording can exist at the very most; it is usually gone after one or two
LIMIT = 4 << 20       # bytes: more than 20 seconds in any format a browser records
DUCK = 10 ** (-18 / 60) * 100  # mpv's volume is cubic: this is 18 dB below 100
_one = threading.Lock()


_ready = [0, False]


def ready():
    """Whether the speech program and its model are here. The page asks every second; looked at again after half a minute."""
    if not _ready[1] or time.monotonic() - _ready[0] > 30:
        _ready[:] = time.monotonic(), voiceparts.installed()
    return _ready[1]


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


class Ear:
    """hear.py, started when someone begins to speak: its model is loaded by the time they are done."""

    def __init__(self):
        self.lock, self.p = threading.Lock(), None

    def _start(self):
        cmd, env = program('hear.py', MODEL, min(8, os.cpu_count() or 2), nice=10)
        p = subprocess.Popen(cmd, env=env, bufsize=0, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        t = threading.Timer(60, p.kill)  # nothing was said after all
        t.daemon = True
        t.start()
        return p

    def prepare(self):
        with self.lock:
            if not self.p or self.p.poll() is not None:
                self.p = self._start()

    def take(self):
        with self.lock:
            p, self.p = self.p, None
        return p if p and p.poll() is None else self._start()


ear = Ear()


def hear(rec, hint=''):
    """The words in a Recording: '' when nothing was said. It is forgotten afterwards."""
    busy = not _one.acquire(timeout=5)
    try:
        if busy:
            raise RuntimeError('Still busy with another request')
        raw = rec.memory(rec.sound)
        with rec.lock:
            rec.sound[:] = bytes(len(rec.sound))
        pcm = rec.memory()
        rec.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', f'/proc/self/fd/{raw}', '-t', str(SECONDS), '-vn', '-ac', '1', '-ar', '16000',
                 '-f', 's16le', '-'], (raw,), 10, pcm)
        with rec.lock:
            if rec.gone:
                raise RuntimeError('That took too long')
            n = os.fstat(pcm).st_size // 2 * 2
            if n < 32000 * .3:
                return ''
            with mmap.mmap(pcm, n) as m, memoryview(m) as v, v.cast('h') as a:  # looked at where it is, without a copy
                if max(a) < 250 and min(a) > -250:
                    return ''
            rec.proc = p = ear.take()
        h = hint.encode()
        with mmap.mmap(pcm, n) as m, memoryview(m) as v:
            for part in (struct.pack('<II', len(h), n), h, v):
                at = 0
                while at < len(part):
                    at += p.stdin.write(memoryview(part)[at:]) or 0
        try:
            t = p.communicate(timeout=25)[0]
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise
        if rec.gone:
            raise RuntimeError('That took too long')
        if p.returncode or not t.startswith(b'ready\n'):
            raise subprocess.CalledProcessError(p.returncode or 1, 'hear.py')
        t = t[6:].decode('utf-8', 'replace')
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


LETTERS = str.maketrans({'\u00f8': 'o', '\u00e6': 'ae', '\u0153': 'oe', '\u00df': 'ss', '\u0142': 'l', '\u0111': 'd', '\u00f0': 'd', '\u00fe': 'th'})


def plain(t):
    """Lower case, no accents or punctuation, so names compare whichever way they are written."""
    t = t.lower().translate(LETTERS)
    if not t.isascii():
        t = ''.join(c for c in unicodedata.normalize('NFKD', t) if not unicodedata.combining(c))
    if '!' in t or '$' in t:
        t = re.sub(r'(?<=\w)!(?=\w)', 'i', t).replace('$', 's')  # P!nk, A$AP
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


def sound(p):
    """A plain name by its sound: only consonants, those that sound alike the same, and the vowel it begins with."""
    out = []
    for w in p.split():
        for a, b in (('sch', 'S'), ('tch', 'S'), ('ch', 'S'), ('sh', 'S'), ('ph', 'f'), ('gh', ''), ('wr', 'r'), ('kn', 'n'), ('ck', 'k'), ('qu', 'k'), ('x', 'ks'), ('th', 't')):
            w = w.replace(a, b)
        w = re.sub(r'c(?=[eiy])', 's', w)
        w = re.sub(r'g(?=[eiy])|j', 'S', w).translate(ALIKE)
        out.append(('A' if w[:1] in 'aeiouy' else '') + re.sub(r'[aeiouyhw]', '', w))
    return re.sub(r'(.)\1+', r'\1', ''.join(out))


ALIKE = str.maketrans('czdbvgq', 'kstpfkk')


class Names:
    """Names to choose from, made ready once: a library has a hundred thousand of them, so what is kept is small.
    items: a name, what it stands for, and for an album or a song its artist."""

    def __init__(self, items):
        self.plain, self.names, self.values, self.artist, self.exact = [], [], [], [], {}
        full, self.of = [], {}  # of: artist -> places of their albums or songs
        for name, value, *artist in items:
            f = plain(name)
            if not f:
                continue
            i, p = len(self.names), _short(f)
            self.names.append(name)
            self.values.append(value)
            self.plain.append(name if p == name else p)
            if artist:
                self.of.setdefault(artist[0], array.array('I')).append(i)
            if f != p:
                full.append((f, i))
            self.exact.setdefault(p, i)
        for f, i in full:  # The Prodigy is that, before it is Prodigy
            if f not in self.exact or plain(self.names[self.exact[f]]) != f:
                self.exact[f] = i
        self.called, self.known, self.heard = {}, {}, None

    def _got(self, i, score):
        return self.names[i], self.values[i], score

    def same(self, said):
        """The name that is exactly this one, however it is written: also with or without spaces."""
        f = plain(said)
        i = self.exact.get(f, self.exact.get(_short(f)))
        if i is None and f:
            q = _short(f).replace(' ', '')
            i = next((i for i, p in enumerate(self.plain) if len(p) >= len(q) and p[0] == q[0] and p.replace(' ', '') == q), None)
        return None if i is None else self._got(i, 1.0)

    def best(self, said, least=.8, among=None):
        """(name, what it stands for, how close from 0 to 1) of the closest name, or None. among: only these places."""
        q = _short(plain(said))
        if not q:
            return None
        if among is None:
            x = self.same(said)
            if x or least >= 1:
                return x
        top, sm = (least, None), difflib.SequenceMatcher(autojunk=False)
        sm.set_seq2(q)
        n, far = len(q), max(3, len(q) * .4)
        for i in range(len(self.plain)) if among is None else among:
            p = self.plain[i]
            if p == q:
                return self._got(i, 1.0)
            if abs(len(p) - n) > far or 2 * min(len(p), n) / (len(p) + n) < top[0]:
                continue
            sm.set_seq1(p)
            if sm.quick_ratio() >= top[0]:
                x = sm.ratio()
                if x >= top[0] and (top[1] is None or x > top[0]):
                    top = (x, i)
        return self._got(top[1], top[0]) if top[1] is not None else None

    def by(self, said):
        """The artists meant: first those with this very name, then those with its longest word in theirs."""
        f = _short(plain(said))
        if not self.called:
            for a in self.of:
                self.called.setdefault(_short(plain(a)), []).append(a)
        if f in self.called:
            yield self.called[f]
        if f not in self.known:
            word, near = max(f.split() or [''], key=len), []
            sm = difflib.SequenceMatcher(None, '', word)
            for p, a in self.called.items():
                if p != f and any(w == word or abs(len(w) - len(word)) < 4 and (sm.set_seq1(w), sm.quick_ratio() >= .75 and sm.ratio() >= .75)[1] for w in p.split()):
                    near += a
            if len(self.known) > 50:
                self.known.clear()
            self.known[f] = near
        yield self.known[f]

    def best_by(self, said, least=.8):
        """The album or song meant by "title" or "title by artist". Of the artist one word is enough: "Dave Brubeck" is
        found as "The Dave Brubeck Quartet"."""
        f = plain(said)
        if f in self.exact:  # Stand by Me
            return self._got(self.exact[f], 1.0)
        title, _, artist = said.rpartition(' by ')
        for who in self.by(artist) if title and plain(artist) else ():
            x = self.best(title, least, [i for a in who for i in self.of[a]])
            if x:
                return x
        return self.best(said, least)

    def sounds(self, said, least=.72):
        """The name that sounds most like this. For what was written down as it was heard: Roxy Music as "Rocksing Music"."""
        q = _short(plain(said))
        if len(q) < 3:
            return None
        if self.heard is None:
            self.heard = [sound(p) for p in self.plain]
        k, top = sound(q), (least, None)
        a, b = difflib.SequenceMatcher(None, '', k, autojunk=False), difflib.SequenceMatcher(None, '', q, autojunk=False)
        for i, h in enumerate(self.heard):
            if not h or 2 * min(len(h), len(k)) / ((len(h) + len(k)) or 1) < .6:
                continue
            a.set_seq1(h)
            if a.quick_ratio() < .6 or (x := a.ratio()) < .6:
                continue
            b.set_seq1(self.plain[i])
            x = (x + b.ratio()) / 2
            if x >= top[0] and (top[1] is None or x > top[0]):
                top = (x, i)
        return self._got(top[1], top[0]) if top[1] is not None else None


def best(said, names, least=.8):
    return Names(names).best(said, least)


def _q(s):
    return urllib.parse.quote(str(s), safe='')


def worked(act, status):
    """Whether one of the page's actions did what it should, from what it answers. What plays names itself in there, so a word
    like "still" or "not" in an answer says nothing."""
    if re.match(r'(station|artist|artistname|album|song|tag)\b', act):
        return bool(re.match(r'(Station|Artist|Album|Genre|Style|Mood|Playing): ', status) or re.search(r': [\d,]+ tracks?(, plays after this song)?$', status))
    if act.startswith('spk/'):
        n = urllib.parse.unquote(act[4:])
        rest = status.replace(n, '', 1)
        return not re.search(r"\bnot?\b|unknown|fail|could|can't|cannot|still switching|refuse|needs|asks|password|is (AirPlay|AES67);", rest, re.I)
    return not re.match(r'Failed|Favourite failed|Could not|Unknown|No |Radio not running|Volume unavailable|Still switching|This is live|Internet radio |Podcasts play|Nothing ', status)


def _do(say, *acts):
    return {'acts': list(acts), 'say': say}


THIS = '(?:this|that|it|the song|this song|the music|this one|this track)'


def understand(text, st):
    """What to do: {'acts': the page's own actions, in order, 'say': the answer}. st tells how things are and what
    there is to play (Things in radio-gui). Only whole sentences count: what is not understood does nothing."""
    t = plain(text)
    t = re.sub(r'^(?:(?:hey|hi|ok|okay|homewave|home wave|computer|please|now|so|um|uh) )+', '', t)
    t = re.sub(r'^(?:can|could|would|will) you (?:please )?', '', t)
    whole = t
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
    m = re.fullmatch(r'(?:play|switch to|change to|place|played|plays|find|playing) (.+)', t) \
        or re.fullmatch('please (.+)', plain(text))  # what "play" is often heard as
    if not m:
        return _do("I didn't understand that")
    what = re.sub(r'(?: (?:please|now|for me|thanks|thank you|right now))+$', '', m.group(1))
    w = re.fullmatch('play (?:something by )?(.+ please)', whole)  # Quiet Please is a name
    x = w and next((_do(*r) for r in (st.find(k, w.group(1), 1) for k in ('station', 'artist', 'album')) if r), None) or play(what, st, 1)  # a name with "on" in it is itself, before it is a speaker
    m = re.fullmatch(r'(.+) (?:on|through|in) (?:the |my )?(.+)', what)
    if not x and m and speaker(m.group(2)):
        n = speaker(m.group(2))
        x = play(m.group(1), st, 1) or play(m.group(1), st, .8)
        if x:
            return _do(f"{x['say']} on {n}", 'spk/' + _q(n), *x['acts'])
    x = x or play(what, st, .8)
    if not x and not re.match(r'(?:the )?(?:album|song|track|genre|style|station)\b', what):
        r = st.find('sounds', re.sub(r'^(?:the )?(?:band|artist) ', '', what), .755)
        x = r and _do(*r)
    return x or _do(f"I couldn't find {what}")


def play(what, st, least):
    """The one thing that is meant by a name: a station, an artist, an album, a song or a genre."""
    def got(kind, name):
        r = st.find(kind, name, least)
        return r and _do(*r)
    if least >= 1:  # Band of Horses, The Style Council: the name itself comes before what its first word could mean
        for kind in ('station', 'artist', 'album', 'song') if re.match(r'(?:the )?(?:album|song|track|artist|band|genre|style|something|anything|music|some|more|any|tracks|station)\b', what) and ' by ' not in what else ():
            if got(kind, what):
                return got(kind, what)
    m = re.fullmatch(r'(?:the |my )?(?:station|radio station) (.+)|(.+) station', what)
    if m and got('station', m.group(1) or m.group(2)):
        return got('station', m.group(1) or m.group(2))
    m = re.fullmatch(r'(?:the )?(album|song|track|artist|band|genre|style) (.+)', what)
    if m:
        kind = {'track': 'song', 'band': 'artist', 'genre': 'tag', 'style': 'tag'}.get(m.group(1), m.group(1))
        return got(kind, m.group(2))
    m = re.fullmatch(r'(?:(?:something|anything|music|songs?|some music|some songs|more|some|tracks|a song|the music|the songs) (?:by|from|of) )(.+)', what)
    if m:
        r = got('artist', m.group(1)) or least < 1 and st.find('sounds', m.group(1), .7)
        return r and (r if isinstance(r, dict) else _do(*r)) or None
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
def have(v):
    return v in VOICES and not _missing(v)


def _missing(v):
    return [f for f in VOICES[v].files if not os.path.exists(f'{DIR}/{f[0]}')]


def current():
    """The voice that was picked, or another that is there; None when there is none."""
    v = radiocfg.fresh().get('voice')
    return v if have(v) else next(filter(have, VOICES), None)


def speaks():
    return ready() and current() is not None


def wanted():
    return speaks() and radiocfg.fresh().get('voice_answers', True) is not False


GET = {'id': None, 'done': 0, 'all': 1, 'error': ''}  # the voice being downloaded
_get = threading.Lock()


def voices():
    now, out = current(), []
    for k, v in VOICES.items():
        need = sum(f[2] or 0 for f in _missing(k))
        out.append({'id': k, 'name': v.name, 'about': v.about, 'lang': v.about.split(', ')[0], 'natural': v.natural, 'mb': max(1, round(need / 1e6)) if need else 0, 'have': have(k), 'cur': k == now,
                    'pct': int(100 * GET['done'] / GET['all']) if GET['id'] == k else None})
    return out


def pick(v, then=None):
    """Use this voice; one that is not here yet is downloaded first, and used when it is there. then: something else to do
    with it, such as hearing it, without using it."""
    if v not in VOICES:
        return 'Unknown voice'
    if have(v):
        (then or _use)(v)
        return '' if then else f'Voice: {VOICES[v].name}'
    with _get:
        if GET['id']:
            return f"Still downloading {VOICES[GET['id']].name}"
        os.makedirs(DIR, exist_ok=True)
        if shutil.disk_usage(DIR).free < sum(f[2] or 0 for f in _missing(v)) + 500e6:
            return 'Not enough space on the server for another voice'
        GET.update(id=v, done=0, all=sum(f[2] or 0 for f in _missing(v)) or 1, error='')
    threading.Thread(target=_fetch, args=(v, then or _use), daemon=True).start()
    return f'Downloading {VOICES[v].name}' + (', then you hear it' if then else '')


picked = None  # what else to do when another voice was picked (radio-gui)


def _use(v):
    c = radiocfg.load()
    c['voice'] = v
    radiocfg.save(c)
    radiocfg.fresh()
    answers.renew()
    if picked:
        picked()


def _fetch(v, then):
    part = f'{DIR}/{v}.part'
    try:
        for name, address, size, want in _missing(v):
            h, n = hashlib.sha256(), 0
            with urllib.request.urlopen(address, timeout=30) as r, open(part, 'wb') as f:
                while n <= (size or 100000) and (b := r.read(1 << 18)):
                    f.write(b)
                    h.update(b)
                    n += len(b)
                    GET['done'] += len(b) if size else 0
            if h.hexdigest() != want:
                raise ValueError('not what was expected')
            os.makedirs(os.path.dirname(f'{DIR}/{name}'), exist_ok=True)
            os.replace(part, f'{DIR}/{name}')
        then(v)
    except Exception as e:
        print('voice: download:', type(e).__name__, file=sys.stderr, flush=True)
        GET['error'] = f'{VOICES[v].name} could not be downloaded'
        if os.path.exists(part):
            os.remove(part)
    finally:
        GET['id'] = None


def remove(v):
    """Give back the space of a voice that is not in use."""
    if not have(v) or v == current():
        return 'This voice is in use' if v in VOICES and v == current() else 'Unknown voice'
    others = {f[0] for k in VOICES if k != v and have(k) for f in VOICES[k].files}  # natural voices share a model
    for f in VOICES[v].files:
        if f[0] not in others:
            os.remove(f'{DIR}/{f[0]}')
    return f'{VOICES[v].name} removed'


def where():
    """Where answers are spoken: 'speaker', 'device' (the page they were asked on), or 'off'."""
    c = radiocfg.fresh()
    return 'off' if c.get('voice_answers', True) is False else 'device' if c.get('voice_where') == 'device' else 'speaker'


SAID = radiocfg.CFG + '/cache/voice'  # answers made before, so they are there at once the next time
COMMON = ['Next', 'Previous', 'Paused', 'Playing', 'Playing already', 'Nothing is playing', 'Radio on', 'Radio off', 'Shuffle on', 'Shuffle off',
          'Repeating this song', 'Repeat off', 'Night mode on', 'Night mode off', 'Added to your favourites', 'Already a favourite',
          "I didn't understand that", "I didn't hear anything", "That didn't work"] + [f'Volume {n} percent' for n in range(5, 101, 5)]


def pieces(text):
    """A long answer in parts, at its commas, so it can begin while the rest is still being made."""
    out = []
    for p in re.split(r'(?<=,) ', ' '.join(text.split())[:300]):
        if out and (len(out[-1]) < 12 or len(p) < 12):
            out[-1] += ' ' + p
        else:
            out.append(p)
    return out


def _said(v, text):
    return f"{SAID}/{hashlib.sha256((v + '|' + text).encode()).hexdigest()[:32]}.s16"


class Making:
    """An answer being made, in the background, part by part."""

    def __init__(self, text, v, proc):
        self.text, self.v, self.proc, self.parts, self.at = text, v, proc, queue.Queue(), 0
        self.count = len(pieces(text))
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            for p in pieces(self.text):
                self.parts.put(make(self.v, p, self))
        except (OSError, ValueError, struct.error) as e:
            print('voice: answer:', type(e).__name__, file=sys.stderr, flush=True)
        finally:
            self.parts.put(None)
            stop(self.proc)

    def next(self):
        """(sound, samples a second) of the next part, or None after the last."""
        self.at += 1
        try:
            return self.parts.get(timeout=30) if self.at <= self.count else None
        except queue.Empty:
            return None


def make(v, text, by):
    """One sentence: from the ones made before, or by the program that speaks (by.proc, started when it is needed)."""
    f = _said(v, text)
    try:
        with open(f, 'rb') as h:
            d = h.read()
        os.utime(f)
        return d[4:], struct.unpack('<I', d[:4])[0]
    except (OSError, struct.error):
        pass
    if not by.proc or by.proc.poll() is not None:
        by.proc = start(v)
    by.proc.stdin.write(text.encode() + b'\n')
    by.proc.stdin.flush()
    rate, n = struct.unpack('<II', by.proc.stdout.read(8))
    sound = by.proc.stdout.read(n)
    if n and len(sound) == n:
        os.makedirs(SAID, exist_ok=True)
        tmp = f'{f}.{threading.get_ident()}.tmp'
        with open(tmp, 'wb') as h:
            h.write(struct.pack('<I', rate) + sound)
        os.replace(tmp, f)
        old = sorted((os.path.join(SAID, x) for x in os.listdir(SAID) if x.endswith('.s16')), key=os.path.getmtime)
        for x in old[:-400]:
            os.remove(x)
    return sound, rate


def start(v, nice=5):
    cmd, env = program('speak.py', DIR, v, nice=nice)
    p = subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if nice < 19:
        t = threading.Timer(60, p.kill)  # nothing to say after all
        t.daemon = True
        t.start()
    return p


def stop(p):
    if p:
        try:
            p.stdin.close()  # it ends by itself then
        except OSError:
            p.kill()


class Answers:
    def __init__(self):
        self.lock, self.turn, self.waiting, self.playing, self.kept, self.ahead = threading.Lock(), threading.Lock(), None, None, {}, threading.Lock()

    def renew(self):
        """Another voice was picked: the one that was made ready is not needed."""
        with self.lock:
            stop(self.waiting)
            self.waiting = None

    def prepare(self):
        """Someone begins to speak: be quiet, and load the voice for the answer."""
        with self.lock:
            if self.playing and self.playing.poll() is None:
                self.playing.kill()
            if wanted() and (not self.waiting or self.waiting.poll() is not None):
                self.waiting = start(current())

    def begin(self, text, v=None):
        """Start making an answer. v: another voice than the one in use, to hear how it sounds."""
        p, v = None, v or current()
        if v == current():
            with self.lock:
                p, self.waiting = self.waiting, None
        return Making(text, v, p)

    def keep(self, text):
        """The page asks for an answer by its number, once what was asked for is done; meanwhile it is being made. So the page
        cannot make the speaker say just anything."""
        return self._put(self.begin(text) if wanted() else None)

    def _put(self, m):
        with self.lock:
            while len(self.kept) > 20:
                self.kept.pop(next(iter(self.kept)))
            k = secrets.token_urlsafe(9)
            self.kept[k] = m
            return k

    def take(self, k):
        with self.lock:
            return self.kept.pop(k, None)

    def wav(self, m, same=False):
        """The next part of an answer as a sound file, for the page to play where someone spoke, and the number of the rest
        ('' after the last). The speakers stay as they are; only music that plays on that same device (same) goes down."""
        x = m.next()
        if not x or not x[0]:
            return b'', ''
        sound, rate = x
        if same:
            duck.down(len(sound) / 2 / rate + 1)
        return (struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36 + len(sound), b'WAVE', b'fmt ', 16, 1, 1, rate, 2 * rate, 2, 16, b'data', len(sound)) + sound,
                self._put(m) if m.at < m.count else '')

    def say(self, m, sink):
        """Speak on this output, with the music down only for as long as that takes."""
        x = m.next()
        with self.turn:
            if not x or not x[0]:
                return
            rate, q = x[1], None
            try:
                duck.down(40)  # at most; up() below is when it is over
                q = subprocess.Popen(['pacat', '--playback', '--device=' + sink, '--rate=%d' % rate, '--format=s16le', '--channels=1',
                                      '--latency-msec=150', '--client-name=homewave-voice', '--stream-name=Answer'], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
                with self.lock:
                    self.playing = q
                q.stdin.write(bytes(2 * int(rate * .25)))  # the music goes down, and a speaker that slept wakes up
                while x and x[0]:
                    q.stdin.write(x[0])
                    q.stdin.flush()
                    x = m.next()
                q.stdin.close()
                q.wait(timeout=30)
            except OSError:  # stopped: someone speaks again
                pass
            except subprocess.TimeoutExpired:
                q.kill()
            finally:
                duck.up()

    def make_ahead(self, more=()):
        """Make the answers that come up often, with time to spare: they are there at once then."""
        v = current()
        if not wanted() or not self.ahead.acquire(blocking=False):
            return
        by = type('By', (), {'proc': None})()
        try:
            for text in [*COMMON, *more]:
                for p in pieces(text):
                    if v != current():
                        return
                    if not os.path.exists(_said(v, p)):
                        by.proc = by.proc or start(v, 19)
                        make(v, p, by)
        except (OSError, struct.error):
            pass
        finally:
            stop(by.proc)
            self.ahead.release()


answers = Answers()
