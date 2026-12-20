"""The sound of the playing song, for the wave shown where a song has no cover."""
import json, math, os, shutil, socket, ssl, struct, threading, unittest, urllib.request, wave

import harness


@unittest.skipUnless(shutil.which('ffmpeg'), 'needs ffmpeg')
class Scope(unittest.TestCase):
    def setUp(self):
        self.box = harness.Sandbox(config={'plex_plays': False})
        self.addCleanup(self.box.close)
        self.song = self.box.dir + '/a song.wav'
        with wave.open(self.song, 'wb') as w:  # 12 seconds of 100 Hz
            w.setparams((1, 2, 8000, 0, 'NONE', ''))
            w.writeframes(b''.join(struct.pack('<h', int(20000 * math.sin(i * 2 * math.pi * 100 / 8000))) for i in range(96000)))
        s = socket.socket(socket.AF_UNIX)
        s.bind(self.box.dir + '/radio-mpv.sock')
        s.listen(20)
        self.addCleanup(s.close)
        threading.Thread(target=self.player, args=(s,), daemon=True).start()
        self.web = harness.WebPlayer(self.box)
        self.addCleanup(self.web.close)

    def player(self, s):
        """Stands in for mpv: it says what plays."""
        while True:
            try:
                c, _ = s.accept()
                for l in c.recv(65536).splitlines():
                    d = json.loads(l)
                    c.sendall((json.dumps({'request_id': d.get('request_id'), 'data': self.song if d['command'][-1] == 'path' else None, 'error': 'success'}) + '\n').encode())
                c.close()
            except (OSError, ValueError):
                return

    def part(self, n):
        b = urllib.request.urlopen(f'{self.web.url}/api/scope?n={n}', timeout=30, context=ssl._create_unverified_context()).read()
        return struct.unpack(f'<{len(b) // 2}h', b)

    def test_parts(self):
        v = self.part(0)
        self.assertAlmostEqual(12000, len(v), delta=50)
        self.assertGreater(max(v), 15000)
        ups = sum(a < 0 <= b for a, b in zip(v, v[1:]))
        self.assertAlmostEqual(1000, ups, delta=10)  # 100 a second
        self.assertAlmostEqual(2400, len(self.part(1)), delta=50)
        self.assertEqual((), self.part(99))
        self.assertEqual((), self.part('x'))

    def test_streams_are_left_alone(self):
        self.song = 'homewave://podcasts/a/b'
        self.assertEqual((), self.part(0))


if __name__ == '__main__':
    unittest.main()
