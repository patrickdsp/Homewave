"""The two players that take turns: a button does not wait for the one that watches the song."""
import os, sys, tempfile, threading, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src/opt/homewave'))
import deck


class Player:
    """In place of mpv: a song of 300 seconds, somewhere in it."""

    def __init__(self, name):
        self.sock, self.p, self.done, self.looked = name, {'playlist-count': 3, 'playlist-pos': 0, 'path': '/a', 'time-remaining': 200.0, 'duration': 300.0,
                                                           'pause': False, 'loop-file': False}, [], []

    def get(self, prop):
        if prop == 'time-remaining':
            self.looked.append(time.time())
        return f'/{prop.split("/")[1]}' if prop.startswith('playlist/') else self.p.get(prop)

    def set(self, prop, value):
        self.p[prop] = value
        return {'error': 'success'}

    def call(self, cmd):
        self.done.append(cmd)
        if cmd[0] == 'seek':
            self.p['time-remaining'] = 300.0 - cmd[1]
        return {'error': 'success'}


class Buttons(unittest.TestCase):
    def setUp(self):
        self.d = deck.Decks(os.path.join(tempfile.gettempdir(), 'none'), [], '', ['/a', '/1', '/2'], 0, lambda p: 0.0, lambda: 6.0, lambda p: False, lambda m: None)
        self.d.d = [Player('a'), Player('b')]
        self.faded = []
        self.d.start_fade = lambda cur, rem: self.faded.append((time.time(), rem))
        threading.Thread(target=self.d.loop, daemon=True).start()
        time.sleep(.5)

    def test_a_button_does_not_wait(self):
        took = []
        for i in range(25):
            time.sleep(.031 + .007 * (i % 5))  # at any moment
            t = time.time()
            self.d.command(['set_property', 'pause', bool(i % 2)], None)
            took.append(time.time() - t)
        self.assertLess(sorted(took)[-3], .05, took)  # it used to be up to a quarter of a second, most of the time

    def test_far_from_the_end_it_looks_only_a_few_times_a_second(self):
        n = len(self.d.d[0].looked)
        time.sleep(1.2)
        self.assertIn(len(self.d.d[0].looked) - n, range(3, 8))

    def test_near_the_end_after_a_jump_it_fades_at_once(self):
        time.sleep(.1)
        t = time.time()
        self.d.command(['seek', 295, 'absolute'], None)  # 5 seconds left, with a crossfade of 6
        time.sleep(.4)
        self.assertTrue(self.faded)
        self.assertLess(self.faded[0][0] - t, .15)
        self.assertEqual(5.0, self.faded[0][1])


if __name__ == '__main__':
    unittest.main()
