"""homewave-setup on a server that never had Homewave: Enter at every question gives a radio that is ready."""
import json, os, re, shutil, subprocess, sys, time, unittest
from harness import SRC, Plex, Sandbox, WebPlayer, track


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
        self.assertLess(self.did.index('systemctl --user start dbus.socket'), self.did.index('systemctl --user restart pipewire'))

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

    def test_the_lists_are_made_although_the_web_page_was_quicker(self):
        # the services start before the lists are made, and the web page writes its own index at once
        self.box.stub('systemctl', f'#!/bin/sh\ncase "$*" in *homewave-gui*) mkdir -p "$HOME/Homewave/cache"; echo {{}} > "$HOME/Homewave/cache/library.json";; esac\n')
        out = self.run_it(answers=[self.plex.url])
        self.assertIn('Build the station track lists now?', out)
        self.assertIn('jazz-blues.json', os.listdir(self.box.cfg + '/cache'))
        self.assertNotIn('track lists now?', self.run_it())  # they are there now

    def test_the_first_start_has_a_station(self):
        # nobody picked one yet: the speaker that turns on, or Play, takes the one at the top of the list
        b = self.box
        b.write('stations.json', {'_playlist': [], 'a stream': ['live:x'], 'reggae/ska': ['Reggae'], 'jazz/blues': ['Jazz'], '1980s': ['years:1980-1989']})
        text = open(b.app + '/radio.py').read()
        start = text[text.index('def picked():'):text.index('name = os.environ')]
        code = f"import json, os, sys\nsys.path.insert(0, {b.app!r})\nimport radiocfg\nCFG = radiocfg.CFG\nstations = json.load(open(CFG + '/stations.json'))\n{start}\nprint(picked())"
        self.assertEqual(b.python(code).strip(), '1980s')
        self.assertEqual(open(b.cfg + '/station').read(), '1980s')  # what the page shows as playing
        open(b.cfg + '/station', 'w').write('reggae/ska\n')
        self.assertEqual(b.python(code).strip(), 'reggae/ska')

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


@unittest.skipUnless(shutil.which('node'), 'node is not here')
class NoSpeakerYet(unittest.TestCase):
    """A new server, a station tapped on a phone: there is no speaker, so it is heard on the phone."""

    def tap(self, action, **state):
        with open(SRC + '/radio-gui', encoding='utf-8') as f:
            page = f.read()
        part = lambda a, b: page[page.index(a):page.index(b, page.index(a))]
        js = part('function toggleL(){', 'function show(s){') + part('async function act(', 'function startHold(')
        s = dict({'radio': False, 'paused': False, 'listen': False, 'spkk': {}}, **state)
        r = subprocess.run(['node', '-e', """
const did=[],LID='me',window={S:%s},$=()=>({}),updL=()=>{},refresh=()=>{},startL=()=>did.push('sound on'),stopL=()=>did.push('sound off');
let want=false,wantT=0,msgT;
globalThis.fetch=async u=>{did.push(u);return {json:async()=>({status:'ok'})};};
%s
act(%s);const at=did.length;setTimeout(()=>{console.log(JSON.stringify([did,at,did[0]]));process.exit();},50);""" % (json.dumps(s), js, json.dumps(action))], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.stderr, '')
        return json.loads(r.stdout)

    def test_a_station_is_heard_here(self):
        did, at_once, first = self.tap('station/3')
        self.assertEqual(did, ['sound on', '/api/listenon?id=me', '/api/station/3'])
        self.assertTrue(at_once and first == 'sound on')  # still within the tap: later a phone does not allow it
        for a in ('album/12', 'song?k=5', 'liveplay?i=x', 'podplay?i=x', 'mix?a=1', 'albumradio'):
            self.assertEqual(self.tap(a)[0], ['sound on', '/api/listenon?id=me', '/api/' + a], a)

    def test_play_starts_it_once(self):
        self.assertEqual(self.tap('radio')[0], ['sound on', '/api/listenon?id=me'])  # that starts the radio; 'radio' would stop it again
        self.assertEqual(self.tap('radio', radio=True)[0], ['/api/radio'])
        self.assertEqual(self.tap('pause', radio=True, paused=True)[0], ['sound on', '/api/listenon?id=me', '/api/pause'])
        self.assertEqual(self.tap('pause', radio=True)[0], ['/api/pause'])

    def test_with_a_speaker_nothing_changes(self):
        for state in ({'spkk': {'Kitchen': 'bt'}}, {'listen': True}):  # or someone listens already, in another browser
            for a in ('station/3', 'radio', 'pause', 'album/12'):
                self.assertEqual(self.tap(a, **state)[0], ['/api/' + a], (a, state))

    def test_what_starts_nothing_stays_as_it_is(self):
        for a in ('next', 'volup', 'spk/Kitchen', 'dj/off', 'stpic?k=1', 'schedadd?t=1', 'shuffle'):
            self.assertEqual(self.tap(a)[0], ['/api/' + a], a)


if __name__ == '__main__':
    unittest.main()
