"""The web player: saved AirPlay passwords stay on the server, and a radio that is off fills no log."""
import json, time, unittest
from harness import Sandbox, WebPlayer

SECRET = 'hunter2secret'
DEV = 'airplay:2:42'


class Web(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(config={'dj': 'gemini', 'plex_plays': False})
        self.addCleanup(self.box.close)
        with open(self.box.cfg + '/airplay2.conf', 'w') as f:
            f.write(f'[speaker "Den"]\npassword = {SECRET}\n')
        # the AirPlay engine is not there in a test: name the speaker without it, and report what would be paired
        with open(self.box.app + '/radiocfg.py', 'a') as f:
            f.write('\n\n_a2_name = lambda key: "Den" if key == "2:42" else ""\n'
                    'airplay2_pair = lambda key, pw: "paired with " + ("the right one" if pw == %r else repr(pw))\n' % SECRET)
        self.web = WebPlayer(self.box)
        self.addCleanup(self.web.close)
        self.get = self.web.get

    def test_saved_password_is_not_sent(self):
        r = self.get('/api/airpass?mac=' + DEV)
        self.assertNotIn(SECRET, r)
        self.assertEqual(json.loads(r), {'saved': True})
        self.assertEqual(json.loads(self.get('/api/airpass?mac=airplay:2:43')), {'saved': False})

    def test_empty_password_keeps_the_saved_one(self):
        self.assertEqual(json.loads(self.get('/api/airpair', {'mac': DEV, 'password': ''}))['status'], 'paired with the right one')
        self.assertEqual(json.loads(self.get('/api/airpair', {'mac': DEV, 'password': 'new'}))['status'], "paired with 'new'")

    def test_guest_dj_is_quiet_while_the_radio_is_off(self):
        time.sleep(4)
        self.assertNotIn('dj error', self.web.log())


if __name__ == '__main__':
    unittest.main()
