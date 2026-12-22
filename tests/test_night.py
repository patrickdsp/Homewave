"""Night mode is put on and taken off the player, and does nothing while all is as it should be."""
import json, os, shutil, tempfile, unittest
from harness import SRC, functions


class Night(unittest.TestCase):
    def once(self, night, listen, on, have, last, player=True, src=SRC):
        """One look: what the player is told, what is remembered, and how often systemd is asked."""
        d = tempfile.mkdtemp(prefix='homewave-test-')
        self.addCleanup(shutil.rmtree, d, True)
        for name, there in (('night', night), ('listen', listen)):
            if there:
                open(f'{d}/{name}', 'w').close()
        sent, asked = [], []

        class C:
            in_night = staticmethod(lambda: False)
            fresh = staticmethod(lambda: {'night': {'gain': -6, 'freq': 150}})

        def q(prop):
            if not player:
                raise ConnectionRefusedError
            return [{'name': 'lavfi', 'label': 'night'}] if have else []
        g = {'radiocfg': C, 'CFG': d, 'LISTEN': d + '/listen', 'os': os, 'json': json, 'NIGHT_LAST': [None], 'NIGHT_AF': [last],
             'R': {'q': q, 'send': sent.append}, 'radio_on': lambda fresh=True: asked.append(1) or on}
        exec(functions('night_filter', 'night_sync', src=src), g)
        g['night_sync']()
        return [s[1] for s in sent], g['NIGHT_AF'][0], len(asked)
    NOW = 'bass=g=-6.0:f=150:w=0.7'

    def test_on_off_and_new_values(self):
        self.assertEqual((['add'], self.NOW), self.once(True, False, True, False, None)[:2])
        self.assertEqual((['remove'], None), self.once(False, False, True, True, self.NOW)[:2])
        self.assertEqual((['remove'], None), self.once(True, True, True, True, self.NOW)[:2])  # listening in the browser: without
        self.assertEqual((['remove', 'add'], self.NOW), self.once(True, False, True, True, 'bass=g=-3.0:f=150:w=0.7')[:2])

    def test_nothing_is_asked_while_all_is_well(self):
        for want in (((), self.NOW, 0), (True, False, True, True, self.NOW)), (((), None, 0), (True, False, True, True, None)), (((), None, 0), (False, False, True, False, None)), \
                (((), self.NOW, 0), (True, False, False, False, self.NOW, False)):
            told, kept, asked = self.once(*want[1])
            self.assertEqual(want[0], (tuple(told), kept, asked), want[1])


if __name__ == '__main__':
    unittest.main()
