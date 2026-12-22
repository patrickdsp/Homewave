"""homewave-setup on a server that never had Homewave: Enter at every question gives a radio that is ready."""
import json, os, re, shutil, socket, subprocess, sys, threading, time, unittest
from harness import SRC, Plex, Sandbox, WebPlayer, track


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class FirstRun(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(i, 'Artist %d' % (i % 9), 'Album %d' % (i % 30), i, 1960 + i % 40, g)
                          for g, a, b in (('Jazz', 1, 200), ('Reggae', 200, 400)) for i in range(a, b)])
        self.addCleanup(self.plex.close)
        self.box = b = Sandbox(self.plex.url)
        self.addCleanup(b.close)
        for n in ('config.json', 'stations.json', 'station-opts.json', 'years.json', 'station'):
            os.remove(f'{b.cfg}/{n}')  # nobody has set anything up here; only the sign-in to Plex is done
        self.calls, self.port = b.dir + '/calls', free_port()
        for name, text in (('systemctl', 'exit 0'), ('sudo', 'exit $SUDO'), ('loginctl', 'echo Linger=$LINGER')):
            b.stub(name, f'#!/bin/sh\necho "{name} $*" >> {self.calls}\n{text}\n')
        self.wait(0)  # no services run here, so nobody answers

    def wait(self, seconds):
        p = self.box.app + '/radio-setup'
        s = open(p).read()
        open(p, 'w').write(re.sub(r'(?m)^WAIT = \S+', f'WAIT = {seconds}', s))

    def run_it(self, *args, linger='no', sudo=0, says=None, code=0):
        """Runs the setup and answers what it asks: `says` has the answer to a question, or to the one below a heading; Enter
        for all others. Gives what it printed; self.asked has the questions."""
        says = {'Plex address': self.plex.url, 'Its port': str(self.port), **(says or {})}
        open(self.calls, 'w').close()
        p = subprocess.Popen([sys.executable, '-u', self.box.app + '/radio-setup', *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env=dict(self.box.env, LINGER=linger, SUDO=str(sudo)))
        out, at, self.asked, end = '', 0, [], time.time() + 90
        while time.time() < end:
            b = os.read(p.stdout.fileno(), 65536)
            if not b:
                break
            out += b.decode()
            if out.endswith(': ') and not out.endswith('\n: '):
                new, at = out[at:], len(out)
                self.asked.append(new.split('\n')[-1])
                p.stdin.write(next((str(v) for k, v in says.items() if k in new), '').encode() + b'\n')
                p.stdin.flush()
        p.stdin.close()
        p.stdout.close()
        self.did = open(self.calls).read()
        self.assertEqual(p.wait(10), code, out)
        self.assertNotIn('Traceback', out)
        self.assertNotIn('went wrong', out)
        return out

    def test_enter_at_every_question(self):
        out = self.run_it()
        self.assertRegex(out, rf'Player: +https://[\d.a-z-]+:{self.port}\b')
        c = self.box.read('config.json')
        self.assertEqual([l['title'] for l in c['libraries']], ['Music'])
        self.assertEqual({k for k in self.box.read('stations.json') if not k.startswith('_')}, {'jazz/blues', 'reggae/ska'})
        self.assertEqual(c['groups'], ['', None, ''])  # Playlists and Stations; Decades is not made any more
        self.assertIn('jazz-blues.json', os.listdir(self.box.cfg + '/cache'))
        self.assertEqual(len(self.box.read('cache/jazz-blues.json')['files']), 199)
        self.assertTrue(os.path.getsize(self.box.cfg + '/tls/cert.pem'))
        self.assertIn('systemctl --user enable homewave-gui', self.did)
        self.assertLess(self.did.index('systemctl --user start dbus.socket'), self.did.index('systemctl --user restart pipewire'))
        start = [l for l in self.did.splitlines() if ' start ' in l]  # turned on is not enough: it would first start with the server
        for unit in ('homewave-refresh.timer', 'homewave-airplay2'):
            self.assertTrue(any(unit in l for l in start), (unit, start))

    def test_only_what_the_web_page_can_do_without_is_skipped(self):
        self.box.stub('bluetoothctl', '#!/bin/sh\n[ "$1" = list ] && echo "Controller 00:11:22:33:44:55 test [default]"\nexit 0\n')
        out = self.run_it()
        parts = ['Plex server', 'Libraries', 'Stations', 'Bluetooth speakers', 'Web page', 'Ports', 'Voice control']
        at = {p: m.start() for p in parts if (m := re.search(rf'(?m)^\x1b\[1m{p}\x1b', out))}
        self.assertEqual(sorted(at, key=at.get), [p for p in parts if p in at])
        self.assertLessEqual(set(parts[:-1]), set(at))
        skip = [max((p for p in at if at[p] < m.start()), key=at.get) for m in re.finditer('Set up now or skip', out)]
        self.assertEqual(skip, [p for p in ('Stations', 'Bluetooth speakers', 'Voice control') if p in at])
        self.assertFalse([q for q in self.asked if re.search(r'none to skip|Allow that|Change the web page', q)])

    def test_stations_can_be_made_later(self):
        out = self.run_it(says={'Homewave can make a station': 'skip'})
        self.assertNotIn('Making the stations', out)
        st = lambda: {k for k in self.box.read('stations.json') if not k.startswith('_')}
        self.assertEqual(st(), set())
        self.assertIn('_artist', self.box.read('stations.json'))  # an artist, an album or a genre plays all the same
        self.assertIn('systemctl --user start --no-block homewave-refresh\n', self.did)  # the genres and years to pick from
        run = lambda *a: subprocess.run([sys.executable, self.box.app + '/radio-stations', *a], env=self.box.env, check=True, capture_output=True, timeout=60)
        run()  # every night
        self.assertEqual(st(), set())
        r = subprocess.run([self.box.app + '/radio-refresh'], env=self.box.env, capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ''), r.stdout)
        self.box.write('stations.json', dict(self.box.read('stations.json'), mine=['Jazz']))
        run()
        self.assertEqual(st(), {'mine'})
        self.run_it(says={'Adds a station': 'skip'})  # the setup once more
        self.assertEqual(st(), {'mine'})
        run('--make')  # the button on the page
        self.assertEqual(st(), {'mine', 'jazz/blues', 'reggae/ska'})
        run()
        self.assertEqual(st(), {'mine', 'jazz/blues', 'reggae/ska'})

    def test_play_without_a_station_says_so(self):
        self.run_it(says={'Homewave can make a station': 'skip'})
        self.box.stub('systemctl', f'#!/bin/sh\necho "systemctl $*" >> {self.calls}\ncase "$*" in *is-active*) exit 3;; esac\n')  # the radio is off
        web = WebPlayer(self.box, again=True)
        self.addCleanup(web.close)
        open(self.calls, 'w').close()
        for a in ('radio', 'listenon?id=x'):
            self.assertEqual(web.post(a)['status'], 'No stations yet. Make one first', a)
        self.assertNotIn('start homewave\n', open(self.calls).read())  # it would try again and again
        self.assertEqual(web.post('updatestations')['status'], 'Update stations started')
        end = time.time() + 30
        while json.loads(web.get('/api/job'))['running'] and time.time() < end:
            time.sleep(.1)
        self.assertEqual({s['k'] for s in json.loads(web.get('/api/state'))['stations']}, {'jazz/blues', 'reggae/ska'})
        self.assertEqual(web.post('radio')['status'], 'Radio started')

    def test_decades_made_before_stay(self):
        b = self.box
        self.run_it()
        had = dict(b.read('stations.json'), **{'1980s': ['years:1980-1989'], '1990s': ['years:1990-1999'], 'polka': ['Polka']})
        b.write('stations.json', had)
        b.write('stations-generated.json', had)  # made by an earlier version
        subprocess.run([sys.executable, b.app + '/radio-stations'], env=b.env, check=True, capture_output=True, timeout=60)
        st = b.read('stations.json')
        self.assertEqual((st.get('1980s'), st.get('1990s')), (['years:1980-1989'], ['years:1990-1999']))
        self.assertNotIn('polka', st)  # no longer enough songs, as before

    def test_one_password_for_all_rights(self):
        out = self.run_it()
        asked = [l for l in self.did.splitlines() if l.startswith('sudo ')]
        self.assertEqual(len(asked), 1, asked)
        self.assertRegex(asked[0], r'^sudo \S+/homewave-user \S+ --start-at-boot$')
        self.assertEqual(out.count('password'), 1)
        self.assertIn('Restart this server once', out)

    def test_without_the_rights_it_says_what_is_missing(self):
        out = self.run_it(sudo=1)
        self.assertIn('the web page stops when you log out. As root, run: ', out)
        self.assertNotIn('Restart this server once', out)

    def test_a_port_that_is_in_use(self):
        with socket.socket() as s:
            s.bind(('0.0.0.0', 0))
            s.listen()
            busy = s.getsockname()[1]
            tried = iter((busy, 7683, 80))
            out = self.run_it(says={'Its port': type('T', (), {'__str__': lambda _: str(next(tried, ''))})()})
        self.assertIn(f'Port {busy} is in use: another program on this server has it.', out)
        self.assertIn('Port 7683 is in use: Homewave needs it for Google Cast speakers.', out)
        self.assertIn('A port from 1024 to 65535', out)
        port = self.box.read('config.json')['web']['port']
        self.assertGreater(port, 7683)  # Enter took the one it suggested
        self.assertNotEqual(port, busy)

    def test_the_web_page_answers_or_it_says_so(self):
        self.assertIn('The web page does not answer.', self.run_it())
        self.wait(20)
        def page():  # as the service would: when the setup starts it
            while 'restart homewave-gui' not in open(self.calls).read():
                time.sleep(.05)
            self.web = subprocess.Popen([sys.executable, self.box.app + '/radio-gui'], env=self.box.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        open(self.calls, 'w').close()
        t = threading.Thread(target=page)
        t.start()
        try:
            out = self.run_it('network')
            t.join()
        finally:
            self.web.kill()
            self.web.wait()
        self.assertIn('Done.', out)
        self.assertNotIn('does not answer', out)

    def test_voice_control_is_offered_once_everything_else_works(self):
        out = self.run_it()
        if 'Voice control' in out:  # there are no parts for every system
            self.assertLess(out.index('All services running'), out.index('Voice control'))
            self.assertIn('MB to download', out)
        self.assertFalse(os.path.exists(self.box.cfg + '/voice'))

    def test_the_lists_are_made_although_the_web_page_was_quicker(self):
        # the services start before the lists are made, and the web page writes its own index at once
        self.box.stub('systemctl', f'''#!/bin/sh
case "$*" in *"restart homewave-gui"*)
  [ -s "$HOME/Homewave/stations.json" ] || echo "the page has no stations.json" >> {self.calls}
  mkdir -p "$HOME/Homewave/cache"; echo {{}} > "$HOME/Homewave/cache/library.json";; esac
''')
        self.run_it()
        self.assertNotIn('has no stations.json', self.did)
        self.assertIn('jazz-blues.json', os.listdir(self.box.cfg + '/cache'))
        os.remove(self.box.cfg + '/cache/jazz-blues.json')
        self.run_it()  # some are there now: the night makes the rest
        self.assertNotIn('jazz-blues.json', os.listdir(self.box.cfg + '/cache'))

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
        os.remove(b.cfg + '/station')
        b.write('stations.json', {'_playlist': []})
        r = subprocess.run([sys.executable, '-c', code], env=b.env, capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (78, 'there are no stations yet\n'))
        with open(os.path.join(SRC, '../../usr/lib/systemd/user/homewave.service')) as f:
            self.assertIn('RestartPreventExitStatus=78', f.read())

    def test_without_bluetooth_nothing_waits_for_it(self):
        # no adapter: the Bluetooth service does not run then, and bluetoothctl waits for it until it is stopped
        os.rmdir(self.box.dir + '/bluetooth/hci0')
        self.box.stub('bluetoothctl', '#!/bin/sh\nexec sleep 60\n')
        out = self.run_it()
        self.assertIn('no Bluetooth adapter', out)
        self.assertNotIn('in pairing mode right now', out)
        web = WebPlayer(self.box, again=True)
        self.addCleanup(web.close)
        t = time.time()
        d = json.loads(web.get('/api/bt'))
        self.assertLess(time.time() - t, 3)
        self.assertEqual((False, []), (d['adapter'], d['speakers']))

    def test_a_single_section_asks_nothing_else(self):
        self.run_it()
        out = self.run_it('network')
        self.assertNotIn('Voice control', out)
        self.assertNotIn('Stations', out)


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

    def test_the_button_that_makes_the_stations(self):
        with open(SRC + '/radio-gui', encoding='utf-8') as f:
            page = f.read()
        js = page[page.index('async function makeSt(b){'):]
        js = js[:js.index('\nlet ')]
        r = subprocess.run(['node', '-e', """
const did=[],b={disabled:false,textContent:'Make them for me'},n=[0];
const act=async a=>{did.push(a,b.disabled,b.textContent);return {status:STATUS};},refresh=()=>did.push('refresh');
globalThis.setTimeout=f=>{queueMicrotask(f);};
globalThis.fetch=async u=>({json:async()=>({running:++n[0]<3})});
%s
(async()=>{await makeSt(b);console.log(JSON.stringify([did,n[0],b]));})();""".replace('STATUS', json.dumps('Update stations started')) % js], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.stderr, '')
        did, looked, b = json.loads(r.stdout)
        self.assertEqual(did, ['updatestations', True, 'Making them\u2026', 'refresh'])
        self.assertEqual((looked, b), (3, {'disabled': False, 'textContent': 'Make them for me'}))


if __name__ == '__main__':
    unittest.main()
