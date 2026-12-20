"""The web player: saved AirPlay passwords stay on the server, and a radio that is off fills no log."""
import json, os, socket, ssl, subprocess, sys, time, unittest, urllib.request
from harness import Sandbox

SECRET = 'hunter2secret'
DEV = 'airplay:2:42'


class Web(unittest.TestCase):
    def setUp(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        self.box = Sandbox(config={'web': {'host': '127.0.0.1', 'port': port}, 'dj': 'gemini', 'plex_plays': False})
        self.addCleanup(self.box.close)
        os.makedirs(self.box.cfg + '/tls')
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=test',
                        '-keyout', self.box.cfg + '/tls/key.pem', '-out', self.box.cfg + '/tls/cert.pem'],
                       check=True, capture_output=True)
        open(self.box.cfg + '/airplay2.conf', 'w').write(f'[speaker "Den"]\npassword = {SECRET}\n')
        # the AirPlay engine is not there in a test: name the speaker without it, and report what would be paired
        with open(self.box.app + '/radiocfg.py', 'a') as f:
            f.write('\n\n_a2_name = lambda key: "Den" if key == "2:42" else ""\n'
                    'airplay2_pair = lambda key, pw: "paired with " + ("the right one" if pw == %r else repr(pw))\n' % SECRET)
        self.log = open(self.box.dir + '/log', 'w+')
        self.proc = subprocess.Popen([sys.executable, '-u', self.box.app + '/radio-gui'], env=self.box.env,
                                     stdout=self.log, stderr=subprocess.STDOUT)
        self.addCleanup(self.log.close)
        self.addCleanup(self.proc.wait)
        self.addCleanup(self.proc.kill)
        self.url = f'https://127.0.0.1:{port}'
        for _ in range(100):
            try:
                self.get('/api/colours')
                return
            except OSError:
                time.sleep(0.1)
        self.fail('the web player did not start: ' + open(self.box.dir + '/log').read())

    def get(self, path, body=None):
        ctx = ssl._create_unverified_context()
        data = None if body is None else json.dumps(body).encode()
        return urllib.request.urlopen(urllib.request.Request(self.url + path, data=data), timeout=10, context=ctx).read().decode()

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
        self.assertNotIn('dj error', open(self.box.dir + '/log').read())


if __name__ == '__main__':
    unittest.main()
