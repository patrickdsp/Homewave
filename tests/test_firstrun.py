"""homewave-setup on a server that never had Homewave: Enter at every question gives a radio that is ready."""
import json, os, re, subprocess, sys, time, unittest
from harness import Plex, Sandbox, WebPlayer, track


class FirstRun(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(i, 'Artist %d' % (i % 9), 'Album %d' % (i % 30), i, 1960 + i % 40, g)
                          for g, a, b in (('Jazz', 1, 200), ('Reggae', 200, 400)) for i in range(a, b)])
        self.addCleanup(self.plex.close)
        self.box = b = Sandbox(self.plex.url)
        self.addCleanup(b.close)
        for n in ('config.json', 'stations.json', 'station-opts.json', 'years.json', 'station'):
            os.remove(f'{b.cfg}/{n}')  # nobody has set anything up here; only the sign-in to Plex is done
        self.calls = b.dir + '/calls'
        for name, text in (('systemctl', 'exit 0'), ('sudo', 'exit 0'), ('loginctl', 'echo Linger=$LINGER')):
            b.stub(name, f'#!/bin/sh\necho "{name} $*" >> {self.calls}\n{text}\n')

    def run_it(self, *args, answers=(), linger='no'):
        open(self.calls, 'w').close()
        r = subprocess.run([sys.executable, self.box.app + '/radio-setup', *args], input='\n'.join([*answers] + [''] * 40), capture_output=True,
                           text=True, timeout=90, env=dict(self.box.env, LINGER=linger))
        self.did = open(self.calls).read()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('Traceback', r.stdout + r.stderr)
        self.assertNotIn('went wrong', r.stdout)
        return r.stdout

    def test_enter_at_every_question(self):
        out = self.run_it(answers=[self.plex.url])
        self.assertRegex(out, r'Player: +https://[\d.a-z-]+:7682')
        self.assertEqual([l['title'] for l in self.box.read('config.json')['libraries']], ['Music'])
        st = self.box.read('stations.json')
        self.assertIn('jazz/blues', st)
        self.assertIn('reggae/ska', st)
        lists = os.listdir(self.box.cfg + '/cache')
        self.assertIn('jazz-blues.json', lists)
        self.assertEqual(len(self.box.read('cache/jazz-blues.json')['files']), 199)
        self.assertTrue(os.path.getsize(self.box.cfg + '/tls/cert.pem'))
        self.assertIn('systemctl --user enable homewave-gui', self.did)

    def test_one_question_and_one_password_for_all_rights(self):
        out = self.run_it(answers=[self.plex.url])
        asked = [l for l in self.did.splitlines() if l.startswith('sudo ')]
        self.assertEqual(len(asked), 1, asked)
        self.assertRegex(asked[0], r'^sudo \S+/homewave-user \S+ --start-at-boot$')
        self.assertEqual(out.count('password'), 1)
        self.assertIn('Restart this server once', out)

    def test_refusing_the_rights_shows_how_to_do_it_later(self):
        n = [self.plex.url] + [''] * 40
        out = self.run_it(answers=n)
        before = out[:out.index('Allow that now')]
        # the answer to that very question: count the questions asked before it
        k = len(re.findall(r'\((?:Y/n|y/N)\)(?: \[[^\]]*\])?: |\]: ', before))
        os.remove(self.box.cfg + '/config.json')
        out = self.run_it(answers=n[:k] + ['n'])
        self.assertIn('Later: sudo ', out)
        self.assertNotIn('sudo ', self.did)
        self.assertNotIn('Restart this server once', out)

    def test_voice_control_is_offered_once_everything_else_works(self):
        out = self.run_it(answers=[self.plex.url])
        if 'Voice control' in out:  # there are no parts for every system
            self.assertLess(out.index('All services running'), out.index('Voice control'))
            self.assertIn('Install it? Downloads about', out)
        self.assertFalse(os.path.exists(self.box.cfg + '/voice'))

    def test_without_bluetooth_nothing_waits_for_it(self):
        # no adapter: the Bluetooth service does not run then, and bluetoothctl waits for it until it is stopped
        os.rmdir(self.box.dir + '/bluetooth/hci0')
        self.box.stub('bluetoothctl', '#!/bin/sh\nexec sleep 60\n')
        out = self.run_it(answers=[self.plex.url])
        self.assertIn('no Bluetooth adapter', out)
        self.assertNotIn('Set up Bluetooth speakers now?', out)
        web = WebPlayer(self.box, again=True)
        self.addCleanup(web.close)
        t = time.time()
        d = json.loads(web.get('/api/bt'))
        self.assertLess(time.time() - t, 3)
        self.assertEqual((False, []), (d['adapter'], d['speakers']))

    def test_a_single_section_asks_nothing_else(self):
        self.run_it(answers=[self.plex.url])
        out = self.run_it('network')
        self.assertNotIn('Voice control', out)


if __name__ == '__main__':
    unittest.main()
