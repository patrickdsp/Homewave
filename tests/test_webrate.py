"""Listening in the browser: each deck has an output and a stream of its own, at the rate of its song."""
import ast, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, types, unittest
from harness import SRC, functions

sys.path.insert(0, SRC)

MPV = '/usr/bin/mpv'
KEEP = ('deck_call', 'deck_rate', 'rate_wrong', 'rate_watch')


@unittest.skipUnless(os.path.exists(MPV) and shutil.which('ffmpeg'), 'needs mpv and ffmpeg')
class WebRate(unittest.TestCase):
    def play(self, fade):
        """The rates the outputs were given, as (deck, rate, heard): from the start, through a crossfade and the next song of
        that album, and after Next."""
        d = tempfile.mkdtemp(prefix='homewave-test-')
        self.addCleanup(shutil.rmtree, d, True)
        files = []
        for i, (album, rate, secs) in enumerate((('a', 44100, 6), ('b', 96000, 5), ('b', 96000, 30), ('c', 48000, 30))):
            os.makedirs(f'{d}/{album}', exist_ok=True)
            files.append(f'{d}/{album}/song{i}.flac')
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', f'sine=duration={secs}:sample_rate={rate}', files[-1]], check=True)
        with open(d + '/list.m3u', 'w') as f:
            f.write('\n'.join(files))
        sock = d + '/mpv.sock'
        with open(SRC + '/deck.py', encoding='utf-8') as f:
            code = f.read().replace('/tmp/radio', d + '/radio')
        with open(d + '/deck.py', 'w', encoding='utf-8') as f:
            f.write(code)
        shutil.copy(SRC + '/radiocfg.py', d)
        p = subprocess.Popen([sys.executable, '-c', f'''
import sys; sys.path.insert(0, {d!r})
import deck
deck.run({sock!r}, ['--no-config', '--ao=null', '--no-video', '--really-quiet'], {d + '/list.m3u'!r}, {files!r}, 0,
         lambda p: 0.0, lambda: {fade}, log=lambda m: print(m, flush=True))'''], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        def call(cmd):
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(3)
                s.connect(sock)
                s.sendall((json.dumps({'command': cmd, 'request_id': 7}) + '\n').encode())
                with s.makefile() as f:
                    return json.loads(f.readline()).get('data')

        ask = lambda prop: call(['get_property', prop])
        # the web page's own functions, with a change of the output written down instead of made
        rates, web = [], {'R': {'q': ask, 'SOCK': sock}, 'WEBRATE': [44100, 44100], 'RLOCK': threading.Lock(), 'LISTEN': d, 'time': time,
                          'os': os, 'json': json, 'socket': socket, 'print': lambda *a, **k: None}
        web['set_rate'] = lambda r, k, plays: (rates.append(('ab'[k], r, plays)), web['WEBRATE'].__setitem__(k, r))
        with open(SRC + '/radio-gui', encoding='utf-8') as f:
            tree = ast.parse(f.read())
        exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in KEEP], []), 'radio-gui', 'exec'), web)

        def until(what, path):
            end = time.time() + 20
            while time.time() < end:
                try:
                    if ask('path') == path and (ask('time-pos') or 0) > 1.5:
                        return list(rates)
                except (OSError, ValueError):
                    pass
                time.sleep(0.1)
            self.fail(what)
        try:
            until('the first song did not start', files[0])
            threading.Thread(target=web['rate_watch'], daemon=True).start()
            time.sleep(1.5)
            seen = [list(rates), until('no second song', files[1]), until('no third song', files[2])]
            call(['playlist-next'])
            return seen + [until('no fourth song', files[3])]
        finally:
            p.terminate()
            out = p.communicate(timeout=20)[0]
            self.assertEqual(fade > 0, 'crossfade: song0.flac -> song1.flac' in out, out)
            self.assertEqual(fade > 0, 'crossfade: song1.flac -> song2.flac' in out, out)  # on one album as well

    def test_crossfade_each_rate_is_ready_before_its_song(self):
        first, second, third, last = self.play(1.0)
        self.assertEqual([('b', 96000, False)], first)  # the next song waits there, unheard
        self.assertEqual(first, second[:1])
        self.assertFalse([x for x in third if x[2]], third)  # nothing that was heard had to stop
        self.assertIn(('a', 48000, True), last[len(third):])  # Next plays on the same deck, which then follows

    def test_crossfade_off_follows_each_song(self):
        self.assertEqual([('a', 96000, True), ('a', 48000, True)], [x for x in self.play(0)[-1] if x[2]])


class Pause(unittest.TestCase):
    """The music stands still for a moment while its output gets another rate. Pause pressed just then counts all the same."""

    def change(self, paused=False, presses=0, breaks=False):
        """Whether the player is paused after another rate, and what each press of the button said."""
        player, said = {'pause': paused}, []

        def send(cmd):
            if cmd[0] == 'set_property':
                player[cmd[1]] = cmd[2]
            elif cmd == ['cycle', 'pause']:
                player['pause'] = not player['pause']

        def make_sink(rate, k):
            self.assertTrue(player['pause'])
            said.extend(web['do_pause']() for _ in range(presses))
            if breaks:
                raise OSError
        web = {'R': {'q': lambda p: player.get(p), 'send': send}, 'GOES_ON': [None], 'HLOCK': threading.Lock(), 'WEB': ['a', 'b'], 'deck_call': lambda *a: None,
               'make_sink': make_sink, 'time': types.SimpleNamespace(sleep=lambda s: None), 'print': lambda *a, **k: None}
        exec(functions('set_rate', 'do_pause', 'mpv'), web)
        try:
            web['set_rate'](48000, 0)
        except OSError:
            self.assertTrue(breaks)
        self.assertEqual([None], web['GOES_ON'])
        return player['pause'], said

    def test_it_plays_on(self):
        self.assertEqual((False, []), self.change())
        self.assertEqual((False, []), self.change(breaks=True))  # also when the output could not be changed

    def test_pressed_meanwhile(self):
        self.assertEqual((True, ['Paused']), self.change(presses=1))
        self.assertEqual((False, ['Paused', 'Playing']), self.change(presses=2))
        self.assertEqual((True, ['Paused']), self.change(presses=1, breaks=True))

    def test_paused_before(self):
        self.assertEqual((True, []), self.change(paused=True))
        self.assertEqual((False, ['Playing']), self.change(paused=True, presses=1))


class Outputs(unittest.TestCase):
    def test_a_browser_has_one_for_each_deck_and_a_speaker_is_shared(self):
        import deck
        own = deck.own_output
        self.assertEqual(['pulse/radio_web', 'pulse/radio_web_b'], [own(i, 'pulse/radio_web') for i in (0, 1)])
        self.assertEqual('--audio-device=pulse/radio_web_b', own(1, '--audio-device=pulse/radio_web'))
        for x in ('pulse/bluez_output.1', 'auto', '--audio-samplerate=0', '--really-quiet'):
            self.assertEqual([x, x], [own(i, x) for i in (0, 1)])


if __name__ == '__main__':
    unittest.main()
