"""Voice control: what sentences mean, that a recording stays in memory, and that the music always comes back up."""
import base64, hashlib, http.client, io, json, os, shutil, socket, ssl, subprocess, sys, tempfile, threading, time, unittest, wave
from harness import SRC, Plex, Sandbox, WebPlayer, track
sys.path.insert(0, SRC)
import voice

# a stand-in for hear.py: notes what it was given, and answers with what the test wrote down
WHISPER = '''import json, os, struct, sys
print('ready', flush=True)
a, b = struct.unpack('<II', sys.stdin.buffer.read(8))
hint, sound = sys.stdin.buffer.read(a).decode(), sys.stdin.buffer.read(b)
json.dump({'args': sys.argv, 'hint': hint, 'size': len(sound)}, open(os.environ['HOME'] + '/heard', 'w'))
print('\\n ' + open(os.environ['HOME'] + '/say').read().strip())
'''


# a stand-in for speak.py: 1000 samples for every letter
PIPER = '''import struct, sys
for t in sys.stdin:
    b = b"xy" * 1000 * len(t.strip())
    sys.stdout.buffer.write(struct.pack("<II", 22050, len(b)) + b)
    sys.stdout.buffer.flush()
'''


class Now:
    on, paused, shuffled, looped, night, fav, volume = True, False, False, False, False, False, 40
    title, artist, album, speakers = 'So What', 'Miles Davis', 'Kind of Blue', ['Bose', 'BH100', 'Studio', 'Line']
    have = {'station': ['Rain/Fog', 'Dinner', 'Jazz/Swing', 'Party'], 'artist': ['Miles Davis', 'The Beatles', 'Band of Horses', 'The Style Council', 'Quiet Please', 'Roxy Music', 'Wire', 'W I R E', 'P!nk', 'Pink Floyd'],
            'album': ['Kind of Blue'], 'song': ['On the Road Again', 'Come Together'], 'tag': ['Jazz']}

    def find(self, kind, name, least):
        if kind == 'sounds':
            x = voice.Names([(n, n) for n in self.have['artist']]).sounds(name, least)
            return x and ('Playing ' + x[0], 'artist/' + x[0])
        x = voice.best(name, [(n, n) for n in self.have[kind]], least)
        return x and ('Playing ' + x[0], f'{kind}/{x[0]}')


class Sentences(unittest.TestCase):
    def acts(self, text, **now):
        n = Now()
        n.__dict__.update(now)
        return voice.understand(text, n)['acts']

    def test_what_is_meant(self):
        for text, acts in {
            'Next song.': ['next'], 'Skip this song.': ['next'], 'Go back.': ['prev'], 'Pause.': ['pause'], 'Stop the music.': ['pause'],
            'Set the volume to 30%.': ['volset/30'], 'Set the volume to thirty five percent': ['volset/35'], 'Volume 45': ['volset/45'],
            'Louder.': ['volset/50'], 'Turn the volume down a bit.': ['volset/35'], 'Turn it up a lot.': ['volset/60'],
            'Turn on night mode.': ['night'], 'Night mode off': [], 'Add this song to my favourites.': ['fav'], 'Shuffle on': ['shuffle'],
            'Turn off the radio.': ['radio'], 'Switch to Studio.': ['spk/Studio'], 'Play on the Bose': ['spk/Bose'],
            'Play Rain Fog.': ['station/Rain/Fog'], 'Could you play Party, please?': ['station/Party'],
            'Play something by Miles Davis.': ['artist/Miles Davis'], 'Please something by Miles Davis.': ['artist/Miles Davis'],
            'Play the album Kind of Blue.': ['album/Kind of Blue'], 'Play some jazz.': ['tag/Jazz'], 'Play Beatles': ['artist/The Beatles'],
            'Play On the Road Again': ['song/On the Road Again'], 'What song is this?': [],
            'Play Band of Horses.': ['artist/Band of Horses'], 'Play the Style Council.': ['artist/The Style Council'], 'Play Quiet, please.': ['artist/Quiet Please'],
            'Play something by Rocksing Music.': ['artist/Roxy Music'], 'Play Rocksing Music.': ['artist/Roxy Music'], 'Play Wire.': ['artist/Wire'],
            'Play Pink.': ['artist/P!nk'], 'Find something by mouse Davis.': ['artist/Miles Davis'],
            'Play jazz and swing on the Bose.': ['spk/Bose', 'station/Jazz/Swing'], 'Play Jazz and Swing on the booths.': ['spk/Bose', 'station/Jazz/Swing'],
        }.items():
            self.assertEqual(self.acts(text), acts, text)

    def test_what_is_not_understood_does_nothing(self):
        for text in ('Stop the radio in 20 minutes.', 'Thank you.', 'Delete everything.', 'Play xylophone wizard.', '', 'you', 'Do not pause the music'):
            self.assertEqual(self.acts(text), [], text)

    def test_only_when_it_changes_something(self):
        self.assertEqual(self.acts('Pause', paused=True), [])
        self.assertEqual(self.acts('Play', paused=True), ['pause'])
        self.assertEqual(self.acts('Play', on=False), ['radio'])
        self.assertEqual(self.acts('Turn on the radio'), [])
        self.assertEqual(self.acts('Turn on night mode', night=True), [])
        self.assertEqual(self.acts('I love this song', fav=True), [])
        self.assertEqual(self.acts('Remove this from my favourites', fav=True), ['fav'])
        self.assertEqual(self.acts('Louder', volume=95), ['volset/100'])

    def test_a_long_library_is_searched_quickly(self):
        names = [(f'Song number {i} of the long list', i) for i in range(60000)]
        t = time.time()
        self.assertIsNone(voice.best('xylophone wizard', names))
        self.assertEqual(voice.best('song number 59999 of the long list', names)[1], 59999)
        self.assertLess(time.time() - t, 8)

    def test_an_answer_is_not_taken_for_a_failure(self):
        for a, m in (('artist/1', 'Pink Floyd: 300 tracks'), ('artist/1', 'A Flock of Seagulls: 12 tracks'), ('album/1', 'Album: Nothing Fails'), ('song?f=x', 'Playing: No Doubt - Not Still'),
                     ('station/3', 'Station: Unknown'), ('album/9', 'No Need to Argue: 1 track'), ('tag?kind=mood&n=x', 'Mood: Not Sad'), ('spk/Not%20Mine', 'Playing on Not Mine'),
                     ('fav', "Favourited: Can't - Unknown"), ('volset/30', 'Volume: 30%'), ('pause', 'Paused'), ('radio', 'Radio started'), ('next', '')):
            self.assertTrue(voice.worked(a, m), m)
        for a, m in (('artist/1', 'Artist not in library: x'), ('album/1', 'Unknown album'), ('song?f=x', 'Unknown song'), ('station/99', 'Unknown station'), ('tag?kind=mood&n=x', 'Not found: x'),
                     ('spk/Bose', 'Bose is not found on the network'), ('spk/Bose', 'Speaker: Bose (not connected)'), ('spk/x', 'Unknown speaker'), ('fav', 'No track to rate'), ('fav', 'Favourite failed'),
                     ('volset/3', 'Volume unavailable'), ('next', 'Failed: OSError'), ('artist/1', 'Failed: OSError')):
            self.assertFalse(voice.worked(a, m), m)

    def test_title_and_artist(self):
        songs = [('Take Five', 1, 'The Dave Brubeck Quartet'), ('Take Five', 2, 'Al Jarreau'), ('Stand by Me', 3, 'Ben E. King')]
        self.assertEqual(voice.Names(songs).best_by('take five by dave brubek')[1], 1)
        self.assertEqual(voice.Names(songs).best_by('take five by al jarreau')[1], 2)
        self.assertEqual(voice.Names(songs).best_by('stand by me')[1], 3)
        self.assertEqual(voice.Names(songs).best_by('stand by me by ben e king')[1], 3)


class Gone(unittest.TestCase):
    """A recording does not outlive its use, nor its minute."""

    def setUp(self):
        self.was = voice.KEEP, voice.program, voice.MODEL
        voice.ear.p = None
        self.dir = tempfile.TemporaryDirectory()
        self.sound = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=2', '-f', 'wav', '-'], capture_output=True, check=True).stdout

    def tearDown(self):
        voice.KEEP, voice.program, voice.MODEL = self.was
        self.dir.cleanup()

    def whisper(self, text):
        f = self.dir.name + '/whisper'
        open(f, 'w').write('#!/bin/sh\necho ready\n' + text)
        os.chmod(f, 0o755)
        voice.program = lambda script, *a, nice=0: ([f], None)

    def recording(self):
        r = voice.Recording(len(self.sound))
        r.sound[:] = self.sound
        return r

    def left(self):
        return [f for f in os.listdir('/proc/self/fd') if 'memfd:voice' in (os.readlink('/proc/self/fd/' + f) if os.path.islink('/proc/self/fd/' + f) else '')]

    def test_a_minute_is_the_limit(self):
        self.assertEqual(voice.KEEP, 60)

    def test_wiped_as_soon_as_it_is_heard(self):
        self.whisper('cat > /dev/null; echo " Pause."')
        r = self.recording()
        self.assertEqual(voice.hear(r), 'Pause.')
        self.assertTrue(r.gone and not any(r.sound))
        self.assertEqual(self.left(), [])

    def test_wiped_when_something_is_stuck(self):
        voice.KEEP = 1.5
        self.whisper(f'echo $$ > {self.dir.name}/pid; cat > /dev/null; exec sleep 20')
        r, t = self.recording(), time.time()
        fds = []
        threading.Timer(1, lambda: fds.extend(os.dup(f) for f in r.fds)).start()  # another way to the same memory
        with self.assertRaises(RuntimeError):
            voice.hear(r)
        self.assertLess(time.time() - t, 4)
        self.assertFalse(any(r.sound))
        self.assertEqual(len(fds), 2)
        for f in fds:
            self.assertEqual(os.fstat(f).st_size, 0)  # nothing left there
            os.close(f)
        self.assertEqual(self.left(), [])
        self.assertFalse(os.path.exists('/proc/' + open(self.dir.name + '/pid').read().strip()))

    def test_wiped_when_the_browser_stops_half_way(self):
        a, b = socket.socketpair()
        r = voice.Recording(1000)
        a.sendall(b'x' * 500)
        t = time.time()
        self.assertFalse(r.receive(b, b.makefile('rb'), 1))
        self.assertLess(time.time() - t, 7)
        r.forget()
        self.assertFalse(any(r.sound))
        a.close()
        b.close()


class Player(threading.Thread):
    """Stands in for mpv: a volume that can be read and set."""

    def __init__(self, path, volume=100.0):
        super().__init__(daemon=True)
        self.volume, self.seen = volume, []
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(path)
        self.srv.listen(8)
        self.start()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
                d = json.loads(c.recv(65536))
                if d['command'][0] == 'set_property':
                    self.volume = d['command'][2]
                    self.seen.append(self.volume)
                c.sendall((json.dumps({'data': self.volume, 'error': 'success', 'request_id': d['request_id']}) + '\n').encode())
                c.close()
            except (OSError, ValueError):
                return


class Music(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.was = voice.SOCK, voice.MARK
        voice.SOCK, voice.MARK = self.dir.name + '/mpv.sock', self.dir.name + '/duck'
        self.p = [Player(voice.SOCK + x) for x in ('.a', '.b')]

    def tearDown(self):
        voice.SOCK, voice.MARK = self.was
        for p in self.p:
            p.srv.close()
        self.dir.cleanup()

    def wait(self, what):
        t = time.time()
        while not what() and time.time() - t < 5:
            time.sleep(.02)
        self.assertTrue(what())

    def test_down_and_up(self):
        d = voice.Duck()
        d.down(30)
        self.wait(lambda: self.p[0].volume < 50.2)
        self.assertAlmostEqual((self.p[0].volume / 100) ** 3, 10 ** (-18 / 20), 3)  # 18 dB
        self.assertGreater(len(self.p[0].seen), 3)  # in steps
        d.up()
        self.wait(lambda: d.thread is None)
        self.wait(lambda: [p.volume for p in self.p] == [100, 100] and not os.path.exists(voice.MARK))

    def test_it_comes_back_by_itself(self):
        d = voice.Duck()
        d.down(.5)
        self.wait(lambda: self.p[1].volume < 51)
        self.wait(lambda: d.thread is None and self.p[1].volume == 100)

    def test_after_a_restart(self):
        self.p[0].volume = self.p[1].volume = 50.1
        open(voice.MARK, 'w').write('100.0')
        voice.Duck().put_back()
        self.assertEqual([p.volume for p in self.p], [100, 100])
        self.assertFalse(os.path.exists(voice.MARK))


class Spoken(Music):
    """The answer on the speaker, with stand-ins for Piper and for pacat."""

    def setUp(self):
        super().setUp()
        d = self.dir.name
        self.keep = voice.program, voice.DIR, voice.duck, os.environ['PATH'], voice.SAID
        voice.SAID = d + '/said'
        voice.program, voice.DIR, voice.duck = (lambda script, *a, nice=0: ([d + '/python'], None)), d, voice.Duck()
        voice._ready[:] = time.monotonic(), True
        os.environ['PATH'] = d + ':' + os.environ['PATH']
        for name, text in (('python', PIPER),
                           ('pacat', f'import sys, time\nn = len(sys.stdin.buffer.read())\ntime.sleep(.6)\nopen({d + "/played"!r}, "a").write(sys.argv[2] + " " + str(n) + "\\n")')):
            open(f'{d}/{name}', 'w').write('#!/usr/bin/python3\n' + text)
            os.chmod(f'{d}/{name}', 0o755)
        open(d + '/en_GB-alba-medium.onnx', 'w').close()
        open(d + '/en_GB-alba-medium.onnx.json', 'w').write('{"audio": {"sample_rate": 22050}}')

    def tearDown(self):
        voice.program, voice.DIR, voice.duck, os.environ['PATH'], voice.SAID = self.keep
        voice._ready[:] = 0, False
        super().tearDown()

    def test_music_is_down_only_while_it_speaks(self):
        a = voice.Answers()
        a.prepare()
        time.sleep(.4)
        self.assertEqual(self.p[0].seen, [])  # getting ready does not touch the music
        t = threading.Thread(target=a.say, args=(a.begin('Playing Funk'), 'my_sink'))
        t.start()
        self.wait(lambda: self.p[0].volume < 50.2)
        t.join(10)
        self.wait(lambda: voice.duck.thread is None and self.p[0].volume == 100)
        self.assertEqual(open(self.dir.name + '/played').read(), f'--device=my_sink {2 * int(22050 * .25) + 2 * 1000 * 12}\n')

    def test_on_the_device_the_speakers_stay_as_they_are(self):
        a = voice.Answers()
        self.assertEqual(a.wav(a.begin('Playing Funk'))[0][:4], b'RIFF')
        time.sleep(.5)
        self.assertEqual(self.p[0].seen, [])
        a.wav(a.begin('Playing Funk'), same=True)  # the music plays there too
        self.wait(lambda: self.p[0].volume < 50.2)
        self.wait(lambda: voice.duck.thread is None and self.p[0].volume == 100)

    def test_speaking_again_stops_the_answer(self):
        a = voice.Answers()
        t = threading.Thread(target=a.say, args=(a.begin('A long answer'), 'my_sink'))
        t.start()
        self.wait(lambda: a.playing is not None)
        a.prepare()
        t.join(5)
        self.assertFalse(t.is_alive())
        self.assertFalse(os.path.exists(self.dir.name + '/played'))
        a.waiting.kill()

    def test_an_answer_is_taken_once(self):
        a = voice.Answers()
        k = a.keep('Paused')
        self.assertEqual((a.take(k).text, a.take(k), a.take('x')), ('Paused', None, None))

    def test_a_long_answer_comes_in_parts(self):
        text = 'This is So What by Miles Davis, from Kind of Blue'
        self.assertEqual(voice.pieces(text), ['This is So What by Miles Davis,', 'from Kind of Blue'])
        self.assertEqual(voice.pieces('Oh, no, stop it'), ['Oh, no, stop it'])
        a = voice.Answers()
        one, k = a.wav(a.begin(text))
        two, end = a.wav(a.take(k))
        self.assertEqual((len(one) - 44, len(two) - 44, end), (2000 * 31, 2000 * 17, ''))

    def test_an_answer_made_before_is_there_at_once(self):
        a = voice.Answers()
        a.wav(a.begin('Playing Funk'))
        voice.program = lambda script, *a, nice=0: (['/bin/false'], None)  # no need for it any more
        t = time.time()
        self.assertEqual(len(a.wav(a.begin('Playing Funk'))[0]), 44 + 2000 * 12)
        self.assertLess(time.time() - t, .2)

    def test_common_answers_are_made_ahead(self):
        a = voice.Answers()
        a.make_ahead(['Playing House'])
        self.assertEqual(len(os.listdir(voice.SAID)), len(voice.COMMON) + 1)
        voice.program = lambda script, *a, nice=0: (['/bin/false'], None)
        self.assertTrue(a.wav(a.begin('Playing House'))[0])

    def test_a_program_that_fails_is_no_answer(self):
        voice.program = lambda script, *a, nice=0: (['/bin/false'], None)
        self.assertEqual(voice.Answers().wav(voice.Answers().begin('Something new')), (b'', ''))


class Voices(unittest.TestCase):
    """Another voice is downloaded, checked, and only then used."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.was = {k: getattr(voice, k) for k in ('DIR', 'VOICES')}, voice.radiocfg.load, voice.radiocfg.save, voice.radiocfg.fresh
        self.conf = {}
        voice.radiocfg.load = voice.radiocfg.fresh = lambda: self.conf
        voice.radiocfg.save = lambda c: None
        os.makedirs(d + '/web/a')
        for n, t in (('one.onnx', b'sound' * 1000), ('one.onnx.json', b'{}'), ('two.onnx', b'broken'), ('two.onnx.json', b'{}')):
            open(f'{d}/web/a/{n}', 'wb').write(t)
        sha = lambda b: hashlib.sha256(b).hexdigest()
        voice.DIR, at = d + '/voices', f'file://{d}/web/a/'
        shared = ('both/model', at + 'one.onnx', 5000, sha(b'sound' * 1000))
        voice.VOICES = {'one': voice.Voice('One', 'English', True, [shared, ('both/one', at + 'one.onnx.json', 2, sha(b'{}'))]),
                        'two': voice.Voice('Two', 'English', False, [('two.json', at + 'two.onnx.json', None, sha(b'{}')), ('two', at + 'two.onnx', 5000, sha(b'whole'))]),
                        'three': voice.Voice('Three', 'English', True, [shared, ('both/three', at + 'one.onnx.json', 2, sha(b'{}'))])}

    def tearDown(self):
        for k, v in self.was[0].items():
            setattr(voice, k, v)
        voice.radiocfg.load, voice.radiocfg.save, voice.radiocfg.fresh = self.was[1:]
        self.dir.cleanup()

    def get(self, v):
        voice.pick(v)
        t = time.time()
        while voice.GET['id'] and time.time() - t < 10:
            time.sleep(.02)

    def test_pick_use_remove(self):
        self.assertIsNone(voice.current())
        self.assertEqual(voice.pick('../../etc'), 'Unknown voice')
        self.get('one')
        self.assertEqual((voice.current(), self.conf['voice'], voice.GET['error']), ('one', 'one', ''))
        self.assertIn('in use', voice.remove('one'))
        for x in ('', '.json'):
            open(f'{voice.DIR}/two{x}', 'w').close()
        self.assertEqual(voice.pick('two'), 'Voice: Two')
        self.assertEqual(voice.voices()[2]['mb'], 1)  # what it shares with the first is there already
        self.get('three')
        self.assertEqual(voice.remove('one'), 'One removed')
        self.assertTrue(voice.have('three'))  # which still needs what they shared
        voice.pick('two')
        self.assertEqual(voice.remove('three'), 'Three removed')
        self.assertFalse(os.path.exists(voice.DIR + '/both/model'))
        self.get('one')
        voice.pick('two')
        self.assertEqual(voice.remove('one'), 'One removed')
        self.assertEqual([(v['id'], v['have'], v['cur']) for v in voice.voices()], [('one', False, False), ('two', True, True), ('three', False, False)])

    def test_listen_first(self):
        heard = []
        self.assertIn('then you hear it', voice.pick('one', heard.append))
        t = time.time()
        while voice.GET['id'] and time.time() - t < 10:
            time.sleep(.02)
        self.assertEqual(voice.pick('one', heard.append), '')
        self.assertEqual(heard, ['one', 'one'])
        self.assertNotIn('voice', self.conf)  # listening does not pick it

    def test_a_broken_download_is_not_used(self):
        self.get('two')
        self.assertIn('could not be downloaded', voice.GET['error'])
        self.assertFalse(voice.have('two'))
        self.assertFalse(any(f.endswith('.part') or f == 'two' for f in os.listdir(voice.DIR)))
        self.assertNotIn('voice', self.conf)


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plex = Plex([track(i, 'Ann', 'One', i, 1990) for i in range(1, 4)])
        cls.box = Sandbox(cls.plex.url, config={'plex_plays': False}, stations={'jazz': ['genre:Jazz'], 'funk': ['genre:Jazz']})
        cls.box.write('speakers.json', {'Bose': 'AA:BB:CC:DD:EE:01'})
        os.makedirs(cls.box.cfg + '/cache', exist_ok=True)
        cls.box.write('cache/library.json', {'files': ['/music/a.flac'], 'titles': {'/music/a.flac': 'Ann - Blue Morning'}, 'rk': {}})
        cls.box.voice(WHISPER, PIPER)
        cls.web = WebPlayer(cls.box)
        cls.sound = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=2', '-c:a', 'libopus', '-f', 'webm', '-'],
                                   capture_output=True, check=True).stdout

    @classmethod
    def tearDownClass(cls):
        cls.web.close()
        cls.box.close()
        cls.plex.close()

    def model(self, there=True):
        if there:
            self.box.voice()
        elif os.path.exists(self.box.cfg + '/voice'):
            shutil.rmtree(self.box.cfg + '/voice')

    def ask(self, path, body=b''):
        c = http.client.HTTPSConnection('127.0.0.1', self.web.url.rsplit(':', 1)[1], timeout=30, context=ssl._create_unverified_context())
        c.request('POST', '/api/' + path, body)
        r = c.getresponse()
        return r.status, json.loads(r.read() or b'{}')

    def say(self, text, sound=None):
        open(self.box.home + '/say', 'w').write(text)
        return self.ask('voice', self.sound if sound is None else sound)[1]

    def test_from_recording_to_action(self):
        self.model()
        self.assertTrue(json.loads(self.web.get('/api/state'))['voice'])
        r = self.say('Play funk on the Bose.')
        self.assertEqual(r['said'], 'Play funk on the Bose.')
        n = next(x['n'] for x in json.loads(self.web.get('/api/state'))['stations'] if x['k'] == 'funk')
        self.assertEqual(r['acts'], ['spk/Bose', f'station/{n}'])
        self.assertEqual(self.say('Play Blue Morning by Ann.')['acts'], ['song?f=%2Fmusic%2Fa.flac'])
        heard = json.load(open(self.box.home + '/heard'))
        self.assertNotIn('/proc/', ' '.join(heard['args']))  # it is handed over directly, never by a file
        self.assertGreater(heard['size'], 60000)
        self.assertIn('Bose', heard['hint'])
        self.assertNotIn('funk on the', self.web.log().lower())

    def test_nothing_said_or_not_a_recording(self):
        self.model()
        quiet = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc=d=2', '-f', 'wav', '-'], capture_output=True, check=True).stdout
        r = self.say('Pause', quiet)
        self.assertEqual((r['acts'], r['say'], r['said']), ([], "I didn't hear anything", ''))
        self.assertEqual(self.say('Pause', b'nonsense')['acts'], [])
        c = http.client.HTTPSConnection('127.0.0.1', self.web.url.rsplit(':', 1)[1], timeout=30, context=ssl._create_unverified_context())
        c.putrequest('POST', '/api/voice')
        c.putheader('Content-Length', str(voice.LIMIT + 1))
        c.endheaders()
        self.assertIn('too large', json.loads(c.getresponse().read())['say'])  # without reading it first
        self.assertEqual(self.say('[BLANK_AUDIO]')['say'], "I didn't hear anything")

    def test_without_the_speech_program(self):
        self.model(False)
        self.web.close()  # what is installed is not looked at every second
        type(self).web = WebPlayer(self.box, again=True)
        self.assertFalse(json.loads(self.web.get('/api/state'))['voice'])
        self.assertIn('not installed', self.say('Pause')['say'])

    def test_the_speaker_says_only_answers(self):
        self.model()
        self.assertEqual(self.ask('voicesay?k=Hello&ok=1')[1], {'spoken': False})
        self.assertTrue(self.say('Next song')['k'])
        for to in ('off', 'device', 'speaker'):
            self.web.post('sayset?to=' + to)
            self.assertEqual(json.loads(self.web.get('/api/voices'))['say'], to)
        self.assertEqual(self.web.post('sayset?to=moon')['status'], 'Unknown')

    def test_an_answer_for_the_page_to_play(self):
        self.model()
        d = self.box.cfg + '/voice'
        os.makedirs(d + '/voices', exist_ok=True)
        open(d + '/voices/en_GB-alba-medium.onnx', 'w').close()
        open(d + '/voices/en_GB-alba-medium.onnx.json', 'w').write('{"audio": {"sample_rate": 22050}}')
        try:
            self.web.post('sayset?to=device')
            r = self.say('Do something odd')
            a = self.ask('voicesay?ok=1&k=' + r['k'])[1]
            self.assertTrue(a['spoken'])
            with wave.open(io.BytesIO(base64.b64decode(a['sound']))) as w:  # a sound file any browser can play
                self.assertEqual((w.getframerate(), w.getnchannels(), w.getnframes()), (22050, 1, 1000 * len(r['say'])))
            self.assertNotIn('sound', self.ask('voicesay?ok=1&k=' + r['k'])[1])  # only once
            self.assertIn('sound', self.ask('voicetry?v=en_GB-alba-medium')[1])
            self.web.post('sayset?to=off')
            self.assertNotIn('sound', self.ask('voicesay?ok=1&k=' + self.say('Something else')['k'])[1])
        finally:
            shutil.rmtree(d + '/voices')
            self.web.post('sayset?to=speaker')

    def test_music_that_plays_in_the_page_that_is_talked_to(self):
        """The page lowers it itself, at once. From here that would be heard a second later, on top of it."""
        self.model()
        d = self.box.cfg + '/voice'
        os.makedirs(d + '/voices', exist_ok=True)
        open(d + '/voices/en_GB-alba-medium.onnx', 'w').close()
        open(d + '/voices/en_GB-alba-medium.onnx.json', 'w').write('{"audio": {"sample_rate": 22050}}')
        sock, listen = self.box.dir + '/radio-mpv.sock', self.box.cfg + '/listen'
        p = [Player(sock + x) for x in ('.a', '.b')]

        def until(what):
            end = time.time() + 5
            while not what() and time.time() < end:
                time.sleep(.02)
            self.assertTrue(what(), [x.volume for x in p])
        try:
            self.web.post('sayset?to=speaker')
            open(listen, 'w').close()
            self.assertEqual(self.ask('voiceon?here=1')[0], 200)
            r = self.say('Do something odd')
            self.ask('voiceoff')
            a = self.ask('voicesay?ok=1&at=here&k=' + r['k'])[1]
            with wave.open(io.BytesIO(base64.b64decode(a['sound']))) as w:  # it comes to the page, though answers go to the speaker
                self.assertEqual(w.getnframes(), 1000 * len(r['say']))
            time.sleep(.5)
            self.assertEqual([x.seen for x in p], [[], []])  # nothing was lowered here
            self.web.post('sayset?to=off')
            self.assertNotIn('sound', self.ask('voicesay?ok=1&at=here&k=' + self.say('Something else')['k'])[1])
            # music that plays anywhere else goes down here, as before
            self.web.post('sayset?to=device')
            self.ask('voiceon')
            until(lambda: p[0].volume < 51)
            self.ask('voiceoff')
            until(lambda: p[0].volume == 100)
            self.assertIn('sound', self.ask('voicesay?ok=1&k=' + self.say('Do something odd')['k'])[1])
            until(lambda: p[0].volume < 51)
            until(lambda: p[0].volume == 100)
        finally:
            for x in p:
                x.srv.close()
            for f in (sock + '.a', sock + '.b', listen):
                os.remove(f)
            shutil.rmtree(d + '/voices')
            self.web.post('sayset?to=speaker')

    def test_the_pin_lock_holds(self):
        self.model()
        self.assertTrue(self.web.post('pinset', {'pin': '4071'})['ok'])
        try:
            r = self.say('Play on the Bose')
            self.assertEqual(r['acts'], ['spk/Bose'])
            code, d = self.ask(r['acts'][0])
            self.assertEqual((code, d['locked']), (403, True))
        finally:
            c = self.box.read('config.json')
            c['pin'] = ''
            self.box.write('config.json', c)


if __name__ == '__main__':
    unittest.main()
