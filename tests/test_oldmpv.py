"""mpv before 0.38 (Ubuntu 24.04, Debian 12) has no volume-gain: there the volume does the same, and the sound is as loud."""
import array, math, os, shutil, subprocess, sys, tempfile, time, unittest, wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src/opt/homewave'))
import deck

OLD = '''#!/bin/sh
for a in "$@"; do case "$a" in --volume-gain*) echo "Error parsing option volume-gain (option not found)"; exit 1;; esac; done
exec %s "$@"
'''


@unittest.skipUnless(shutil.which('mpv'), 'mpv is not here')
class OldPlayer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='homewave-test-')
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path, deck._mpv = os.environ['PATH'], None
        self.addCleanup(self.back)
        self.songs = []
        for i in (1, 2):
            f = f'{self.dir}/{i}.wav'
            with wave.open(f, 'wb') as w:
                w.setparams((1, 2, 8000, 0, 'NONE', ''))
                w.writeframes(array.array('h', (int(8000 * math.sin(2 * math.pi * 440 * n / 8000)) for n in range(8000 * 20))).tobytes())
            self.songs.append(f)
        with open(self.dir + '/list.m3u', 'w') as f:
            f.write('\n'.join(self.songs) + '\n')

    def back(self):
        os.environ['PATH'], deck._mpv = self.path, None

    def old(self):
        os.makedirs(self.dir + '/bin')
        with open(self.dir + '/bin/mpv', 'w') as f:
            f.write(OLD % shutil.which('mpv'))
        os.chmod(self.dir + '/bin/mpv', 0o755)
        os.environ['PATH'] = self.dir + '/bin:' + self.path

    def decks(self):
        d = deck.Decks(self.dir + '/sock', ['--no-config', '--no-video', '--really-quiet', '--ao=null'], self.dir + '/list.m3u', self.songs, 0,
                       lambda p: {self.songs[0]: 9.0, self.songs[1]: -6.0}[p], lambda: 6.0, lambda p: False, lambda m: None)
        self.addCleanup(lambda: [(x.proc.terminate(), x.proc.wait()) for x in d.d])
        d.launch()
        return d

    def test_it_is_recognised(self):
        self.assertTrue(deck.has_gain())
        self.assertEqual(deck.level(-3.5), ['--volume-gain=-3.50'])
        self.old()
        deck._mpv = None
        self.assertFalse(deck.has_gain())
        self.assertEqual(deck.level(0), ['--volume-max=1000', '--volume=100.000'])

    def test_both_players_start_and_have_one_level(self):
        self.old()
        d = self.decks()
        a, b = d.d
        raw = lambda x: deck.Deck('', x.sock).get('volume')  # what the player itself says
        self.assertEqual((a.get('playlist-count'), b.get('playlist-count')), (2, 2))
        self.assertAlmostEqual(raw(a), 100 * 10 ** (9 / 60), 1)
        self.assertAlmostEqual(raw(b), 100 * 10 ** (deck.SILENT / 60), 1)
        d.set_gain(b, -6.0)
        self.assertAlmostEqual(raw(b), 100 * 10 ** (-6 / 60), 1)
        self.assertEqual(b.get('volume-gain'), -6.0)  # the page shows it
        # someone speaks: the music goes down, and comes back as it was, also when the songs crossed over in between
        self.assertEqual(b.get('volume'), 100.0)
        b.set('volume', 40.0)
        self.assertAlmostEqual(raw(b), 40 * 10 ** (-6 / 60), 1)
        d.set_gain(b, -12.0)
        b.set('volume', 100.0)
        self.assertAlmostEqual(raw(b), 100 * 10 ** (-12 / 60), 1)
        self.assertIsNone(a.get('no-such-thing'))

    def test_as_loud_as_a_new_one(self):
        def loud(*args):
            out = self.dir + '/out.wav'
            subprocess.run(['mpv', '--no-config', '--no-video', '--really-quiet', '--ao=pcm', '--ao-pcm-file=' + out, '--end=1', *args, self.songs[0]], check=True, timeout=30)
            with wave.open(out) as w:
                b, width = w.readframes(w.getnframes()), w.getsampwidth()
            a = array.array({2: 'h', 4: 'f'}[width], b)
            top = 32768 if width == 2 else 1
            return 20 * math.log10(max(math.sqrt(sum(x * x for x in a) / len(a)) / top, 1e-9))
        for g in (-20, -6.5, 0, 8):
            new, old = loud('--volume-gain=%.2f' % g), loud('--volume-max=1000', '--volume=%.3f' % deck.as_volume(g))
            self.assertAlmostEqual(new, old, 1, (g, new, old))


if __name__ == '__main__':
    unittest.main()
