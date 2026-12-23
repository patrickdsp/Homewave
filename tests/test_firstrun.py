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

    def stations(self):
        return {k for k in self.box.read('stations.json') if not k.startswith('_')}

    def night(self):
        """What runs every night, and with Rebuild caches."""
        for a in ([sys.executable, self.box.app + '/radio-years'], [sys.executable, self.box.app + '/radio-stations'], [self.box.app + '/radio-refresh']):
            r = subprocess.run(a, env=self.box.env, capture_output=True, text=True, timeout=60)
            self.assertEqual((r.returncode, r.stderr), (0, ''), r.stdout)

    def test_enter_at_every_question(self):
        out = self.run_it()
        self.assertRegex(out, rf'Player: +https://[\d.a-z-]+:{self.port}\b')
        c = self.box.read('config.json')
        self.assertEqual([l['title'] for l in c['libraries']], ['Music'])
        self.assertEqual(self.stations(), set())  # the listener makes them
        self.assertIn('_artist', self.box.read('stations.json'))  # an artist, an album or a genre plays all the same
        self.assertRegex(out, r'Stations: +none yet\. Make your own')
        self.assertIn('systemctl --user start --no-block homewave-refresh\n', self.did)  # the genres and years to pick from
        self.assertEqual(c['groups'], ['', None, ''])  # Playlists and Stations, without Decades
        self.assertTrue(os.path.getsize(self.box.cfg + '/tls/cert.pem'))
        self.assertIn('systemctl --user enable homewave-gui', self.did)
        self.assertLess(self.did.index('systemctl --user start dbus.socket'), self.did.index('systemctl --user restart pipewire'))
        start = [l for l in self.did.splitlines() if ' start ' in l]  # turned on is not enough: it would first start with the server
        for unit in ('homewave-refresh.timer', 'homewave-airplay2'):
            self.assertTrue(any(unit in l for l in start), (unit, start))

    def test_only_what_the_web_page_can_do_without_is_skipped(self):
        self.box.stub('bluetoothctl', '#!/bin/sh\n[ "$1" = list ] && echo "Controller 00:11:22:33:44:55 test [default]"\nexit 0\n')
        out = self.run_it()
        parts = ['Plex server', 'Libraries', 'Bluetooth speakers', 'Web page', 'Password', 'Ports', 'Voice control']
        at = {p: m.start() for p in parts if (m := re.search(rf'(?m)^\x1b\[1m{p}\x1b', out))}
        self.assertEqual(sorted(at, key=at.get), [p for p in parts if p in at])
        self.assertLessEqual(set(parts[:-1]), set(at))
        skip = [max((p for p in at if at[p] < m.start()), key=at.get) for m in re.finditer('Set up now or skip', out)]
        self.assertEqual(skip, [p for p in ('Bluetooth speakers', 'Password', 'Voice control') if p in at])
        self.assertFalse([q for q in self.asked if re.search(r'none to skip|Allow that|Change the web page', q)])

    def test_password(self):
        """Its own question, that Enter skips; set, changed and removed later without the old one."""
        def fits(word):
            return self.box.python(f"import pinlock; print(bool(pinlock.stored('password')) and pinlock.check({word!r}, 'x', 'password') == '')").strip() == 'True'
        out = self.run_it()
        self.assertEqual(self.box.read('config.json')['password'], '')
        self.assertIn('everyone on your network can open it', out)
        out = self.run_it(says={'can open it.\n  Set up now or skip?': 'now', 'New password': 'blue nose 42', 'Once more': 'blue nose 42'})
        self.assertTrue(fits('blue nose 42'))
        self.assertNotIn('blue nose', out)
        out = self.run_it()  # Enter leaves it
        self.assertIn('Change it, remove it or leave it? [leave]', out)
        self.assertTrue(fits('blue nose 42'))
        self.assertEqual(len(re.findall('At least 8', self.run_it('password', says={'leave it?': 'change', 'New password': 'short'}))), 5)
        self.assertIn('not the same', self.run_it('password', says={'leave it?': 'change', 'New password': 'green nose 42', 'Once more': 'red nose 42'}))
        self.assertTrue(fits('blue nose 42'))
        self.run_it('password', says={'leave it?': 'change', 'New password': 'green nose 42', 'Once more': 'green nose 42'})
        self.assertTrue(fits('green nose 42') and not fits('blue nose 42'))
        self.assertNotIn('restart', self.did)  # the web page reads it live
        self.run_it('password', says={'leave it?': 'remove'})
        self.assertFalse(fits('green nose 42'))
        self.assertEqual(self.box.read('config.json')['password'], '')

    def test_a_password_does_not_look_like_a_web_page_that_is_down(self):
        self.run_it()
        self.box.python("import pinlock; pinlock.put('blue nose 42', 'password')")
        web = WebPlayer(self.box, again=True)
        self.addCleanup(web.close)
        port = web.url.rsplit(':', 1)[1]
        out = self.box.python(f"""
import re, runpy
s = open({self.box.app!r} + '/radio-setup').read()
g = {{'__name__': 'x', '__file__': 'radio-setup'}}
exec(compile(s, 'radio-setup', 'exec'), g)
g['C']['web'] = {{'host': '127.0.0.1', 'port': {port}}}
print(g['web_up']())
""")
        self.assertEqual(out.strip(), 'True')

    def test_nobody_makes_stations_but_the_listener(self):
        self.run_it()
        self.night()
        self.assertEqual(self.stations(), set())
        self.assertEqual(self.box.read('tag-totals.json')['genre'], {'Jazz': 199, 'Reggae': 200})  # shown in the station editor
        self.box.write('stations.json', dict(self.box.read('stations.json'), mine=['Jazz']))
        self.night()
        self.assertEqual(self.stations(), {'mine'})
        self.assertEqual(len(self.box.read('cache/mine.json')['files']), 199)
        self.assertNotIn('none yet', self.run_it())  # the setup once more
        self.assertEqual(self.stations(), {'mine'})

    def test_play_without_a_station_says_so(self):
        self.run_it()
        self.box.stub('systemctl', f'#!/bin/sh\necho "systemctl $*" >> {self.calls}\ncase "$*" in *is-active*) exit 3;; esac\n')  # the radio is off
        web = WebPlayer(self.box, again=True)
        self.addCleanup(web.close)
        open(self.calls, 'w').close()
        for a in ('radio', 'listenon?id=x'):
            self.assertEqual(web.post(a)['status'], 'No stations yet. Make one first', a)
        self.assertNotIn('start homewave\n', open(self.calls).read())  # it would try again and again
        self.assertEqual(web.post('stsave', {'name': 'Mine', 'spec': ['Reggae'], 'opts': {}, 'grp': 2})['tracks'], 200)
        self.assertEqual([s['k'] for s in json.loads(web.get('/api/state'))['stations']], ['mine'])
        self.assertEqual(web.post('radio')['status'], 'Radio started')

    def test_stations_that_are_there_stay_as_they_are(self):
        # those an earlier version made too, never changed or without a song in Plex
        b = self.box
        self.run_it()
        for name, spec in (('jazz', ['Jazz', '-Reggae']), ('polka', ['Polka', 'style:Polka']), ('1980s', ['years:1980-1989']), ('all music', ['*'])):
            b.write('stations.json', dict(b.read('stations.json'), **{name: spec}))
        b.write('stations-generated.json', b.read('stations.json'))
        had = open(b.cfg + '/stations.json', 'rb').read()
        self.night()
        self.run_it()
        self.assertEqual(open(b.cfg + '/stations.json', 'rb').read(), had)

    def test_a_damaged_list_of_stations_is_kept_aside(self):
        self.run_it()
        with open(self.box.cfg + '/stations.json', 'w') as f:
            f.write('{"mine": ["Jazz"]')
        self.night()
        self.assertIn('_artist', self.box.read('stations.json'))  # the web page starts again
        self.assertEqual(open(self.box.cfg + '/stations.json.damaged').read(), '{"mine": ["Jazz"]')

    def test_other_libraries_are_read_at_once(self):
        self.run_it()
        self.box.write('years.json', {})
        again = 'systemctl --user start --no-block homewave-refresh\n'
        self.run_it('libraries')
        self.assertNotIn(again, self.did)  # the same ones: the night does it
        self.run_it('libraries', says={'Name in the player': 'Records'})
        self.assertIn(again, self.did)

    def test_one_password_for_all_rights(self):
        out = self.run_it()
        asked = [l for l in self.did.splitlines() if l.startswith('sudo ')]
        self.assertEqual(len(asked), 1, asked)
        self.assertRegex(asked[0], r'^sudo \S+/homewave-user \S+ --start-at-boot$')
        self.assertEqual(out.count('Your password is needed once'), 1)  # the one of this server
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
            self.assertIn('A free download of about', out)
        self.assertFalse(os.path.exists(self.box.cfg + '/voice'))

    def test_the_web_page_finds_a_list_of_stations(self):
        self.box.stub('systemctl', f'''#!/bin/sh
case "$*" in *"restart homewave-gui"*) [ -s "$HOME/Homewave/stations.json" ] && echo "the page has its file" >> {self.calls};; esac
''')
        self.run_it()
        self.assertIn('the page has its file', self.did)

    def test_the_first_start_has_a_station(self):
        # nobody picked one yet: the speaker that turns on, or Play, takes the one at the top of the list
        b = self.box
        b.write('stations.json', {'_playlist': [], 'a stream': ['live:x'], 'reggae': ['Reggae'], 'jazz': ['Jazz'], '1980s': ['years:1980-1989']})
        text = open(b.app + '/radio.py').read()
        start = text[text.index('def picked():'):text.index('name = os.environ')]
        code = f"import json, os, sys\nsys.path.insert(0, {b.app!r})\nimport radiocfg\nCFG = radiocfg.CFG\nstations = json.load(open(CFG + '/stations.json'))\n{start}\nprint(picked())"
        self.assertEqual(b.python(code).strip(), '1980s')
        self.assertEqual(open(b.cfg + '/station').read(), '1980s')  # what the page shows as playing
        open(b.cfg + '/station', 'w').write('reggae\n')
        self.assertEqual(b.python(code).strip(), 'reggae')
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
        self.assertNotIn('Libraries', out)
        self.assertIn('Unknown section: stations', self.run_it('stations', code=1))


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
