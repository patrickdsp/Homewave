"""Listening in the browser: its output takes the rate of the music, and a crossfade never stops for it."""
import ast, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, types, unittest
from harness import SRC

MPV = '/usr/bin/mpv'
KEEP = ('mpv_rate', 'file_rate', 'need_rate', 'rate_fits', 'rate_watch')


@unittest.skipUnless(os.path.exists(MPV) and shutil.which('ffmpeg'), 'needs mpv and ffmpeg')
class WebRate(unittest.TestCase):
    def play(self, fade, ahead=200):
        """The rates the output was given: from the start, through a crossfade and the next song of that album, and after Next."""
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
        rates, web = [], {'R': {'q': ask}, 'WEBRATE': [44100], 'RATES': {}, 'RATED': [None], 'AHEAD': ahead, 'RLOCK': threading.Lock(),
                          'LISTEN': d, 'time': time, 'os': os, 'threading': threading, 'print': lambda *a, **k: None,
                          'radiocfg': types.SimpleNamespace(crossfade=lambda: fade)}
        web['set_rate'] = lambda r: (rates.append(r), web['WEBRATE'].__setitem__(0, r))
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

    def test_crossfade_on_takes_the_highest_rate_from_the_start(self):
        self.assertEqual([[96000]] * 4, self.play(1.0))

    def test_a_higher_rate_nobody_saw_coming_is_still_played_in_full(self):
        self.assertEqual([[], [96000], [96000], [96000]], self.play(1.0, ahead=1))

    def test_crossfade_off_follows_each_song(self):
        self.assertEqual([[], [96000], [96000], [96000, 48000]], self.play(0))


if __name__ == '__main__':
    unittest.main()
