"""A genre, style or mood with many songs starts with a few of them, and the rest comes behind."""
import json, os, random, shutil, signal, socket, subprocess, sys, time, unittest, urllib.parse
from harness import Plex, Sandbox, functions, track

MPV = '/usr/bin/mpv'


class Slow(Plex):
    """Plex with many songs: a few at random are there at once, the whole list takes a while."""
    wait = 2

    def answer(self, path):
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
        if '/all' in path and 'sort' in qs:
            was, self.tracks = self.tracks, random.sample(self.tracks, len(self.tracks))
            try:
                return super().answer(path)
            finally:
                self.tracks = was
        if '/all' in path and self.wait:
            time.sleep(self.wait)
        return super().answer(path)


@unittest.skipUnless(os.path.exists(MPV), 'needs mpv')
class Quick(unittest.TestCase):
    def start(self, songs, wait=2):
        self.plex = Slow([])
        self.plex.wait = wait
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, stations={'_genre': ['genre'], 'other': ['genre:Jazz']})
        self.addCleanup(self.box.close)
        d = self.box.dir + '/songs'
        os.makedirs(d)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=60', d + '/0.flac'], check=True)
        for i in range(1, songs):
            os.link(d + '/0.flac', f'{d}/{i}.flac')
        self.plex.tracks = [dict(track(i, f'A{i % 9}', 'One', i, 1990), file=f'{d}/{i}.flac') for i in range(songs)]
        open(self.box.cfg + '/station', 'w').write('_genre')
        open(self.box.cfg + '/genre', 'w').write('Jazz')
        open(self.box.cfg + '/listen', 'w').close()  # the sound output that needs no speaker
        self.box.stub('mpv', f'#!/bin/sh\nexec {MPV} --no-config --ao=null "$@"\n')

    def play(self):
        self.t = time.time()
        p = subprocess.Popen([sys.executable, '-u', self.box.app + '/radio.py'], env=self.box.env, stdout=open(self.box.dir + '/out', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
        self.addCleanup(lambda: (os.killpg(p.pid, signal.SIGKILL), p.wait()))

    def ask(self, *cmd):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(3)
        try:
            s.connect(self.box.dir + '/radio-mpv.sock')
            s.sendall(json.dumps({'command': list(cmd), 'request_id': 5}).encode() + b'\n')
            buf = b''
            while True:
                c = s.recv(1 << 20)
                if not c:
                    return None
                buf += c
                for l in buf.split(b'\n')[:-1]:
                    if json.loads(l).get('request_id') == 5:
                        return json.loads(l).get('data')
        except OSError:
            return None
        finally:
            s.close()

    def until(self, what, secs=20):
        t = time.time()
        while time.time() - t < secs:
            if what():
                return
            time.sleep(.1)
        self.fail(open(self.box.dir + '/out').read())

    def names(self):
        return [x['filename'] for x in self.ask('get_property', 'playlist') or []]

    def test_starts_with_a_few_and_gets_the_rest(self):
        self.start(150)
        self.play()
        self.until(lambda: self.ask('get_property', 'time-pos'))
        first, few = self.ask('get_property', 'path'), self.names()
        self.assertLess(time.time() - self.t, 4)  # the whole list alone takes that long
        self.assertLessEqual(len(few), 40)
        self.until(lambda: len(self.names()) == 150)
        now = self.names()
        self.assertEqual(now[:len(few)], few)  # what was next is still next
        self.assertEqual(len(set(now)), 150)
        self.assertEqual(self.ask('get_property', 'path'), first)
        rest = [int(os.path.basename(f)[:-5]) for f in now[len(few):]]
        self.assertNotEqual(rest, sorted(rest))  # shuffled as well
        self.until(lambda: len(self.box.read('cache/genre.json')['files']) == 150)
        self.assertEqual(len(json.load(open(self.box.dir + '/radio-rk.json'))), 150)

    def test_a_short_list_is_complete_at_once(self):
        self.start(12, 0)
        self.play()
        self.until(lambda: self.ask('get_property', 'time-pos'))
        self.assertEqual(len(set(self.names())), 12)
        time.sleep(1)
        self.assertEqual(len(self.names()), 12)
        self.assertNotIn('- now', open(self.box.dir + '/out').read())

    def test_something_else_picked_meanwhile(self):
        self.start(150)
        self.play()
        self.until(lambda: self.ask('get_property', 'time-pos'))
        n = len(self.names())
        open(self.box.cfg + '/station', 'w').write('_playlist')  # as when a list is put behind the song that plays
        time.sleep(6)
        self.assertEqual(len(self.names()), n)

    def test_a_restart_carries_on_with_its_song(self):
        self.start(150, 0)
        song = self.plex.tracks[77]['file']
        self.box.write('resume.json', {'station': '_genre', 'path': song, 'pos': 1, 'ts': time.time()})
        self.play()
        self.until(lambda: self.ask('get_property', 'time-pos'))
        self.assertEqual(self.ask('get_property', 'path'), song)
        self.assertEqual(len(self.names()), 150)


class Ahead(unittest.TestCase):
    def test_the_lists_are_read_before_someone_opens_them(self):
        read, slept, away = [], [], [2]

        def sleep(s):
            slept.append(s)
            if len(slept) > 4:
                raise SystemExit  # the test is over

        def albums():
            if away[0]:
                away[0] -= 1
                raise OSError('Plex is away')
            read.append('albums')
        g = {'time': type('T', (), {'sleep': staticmethod(sleep)}), 'artists': lambda: read.append('artists'), 'albums': albums, 'tag_list': read.append}
        exec(functions('lists_ahead'), g)
        with self.assertRaises(SystemExit):
            g['lists_ahead']()
        self.assertEqual(['artists', 'artists'] + ['artists', 'albums', 'genre', 'style', 'mood'] * 2, read)
        self.assertEqual([6, 120, 120, 43200, 43200], slept)  # soon after the start, again when Plex was away, then twice a day


if __name__ == '__main__':
    unittest.main()
