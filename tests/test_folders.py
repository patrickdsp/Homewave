"""Stations from folders of music on the server: what may be played, in which order and under which name."""
import fcntl, json, os, pty, re, select, shutil, signal, struct, subprocess, sys, termios, time, unittest

import harness

PNG = bytes.fromhex('89504e470d0a1a0a0000000d4948445200000001000000010806000000') + b'\x1f\x15\xc4\x89'


@unittest.skipUnless(shutil.which('ffmpeg'), 'ffmpeg is needed')
class Folders(unittest.TestCase):
    def setUp(self):
        self.box = harness.Sandbox(stations={'jazz': ['Jazz']})
        self.addCleanup(self.box.close)
        self.top = os.path.realpath(self.box.dir) + '/Our music'
        self.song('Funk/10 Last.mp3')
        self.song('Funk/2 Second.mp3', title='Two', artist='Ann')
        self.song('Funk/Live/01 - Bea - In Town.flac')
        self.song('OTR/1970-05-20 Show.mp3')
        for bad in ('Funk/notes.txt', 'Funk/list.m3u', 'Funk/.hidden.mp3', '.private/a.mp3', 'Papers/letter.pdf'):
            self.put(bad)
        self.song('../outside/secret.mp3')
        os.symlink(self.top + '/../outside/secret.mp3', self.top + '/Funk/3 link.mp3')
        os.symlink(self.top + '/../outside', self.top + '/Funk/way out')
        os.symlink(self.top, self.top + '/Funk/round')
        self.conf(self.top)

    def put(self, name, data=b'x'):
        p = os.path.join(self.top, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data)

    def song(self, name, volume=-20, secs=2, **tags):
        self.put(name)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'sine=440:duration={secs}', '-af', f'volume={volume + 18}dB',
                        *[x for k, v in tags.items() for x in ('-metadata', f'{k}={v}')], os.path.join(self.top, name)], check=True)

    def conf(self, root):
        self.box.write('config.json', dict(self.box.read('config.json'), music_root=root))

    def rel(self, files):
        return [f[len(self.top) + 1:] for f in files]

    def id(self, rel):
        return self.box.python(f'import folders; print(folders.fid({rel!r}))').strip()

    def station(self, *folders):
        self.box.write('stations.json', {'mine': ['folder:' + self.id(f) for f in folders]})
        self.box.write('station-opts.json', {'mine': {'libs': 'all', 'resume': False, 'order': 'album'}})
        return self.box.build('mine')

    def test_only_music_inside_the_main_folder(self):
        rows = json.loads(self.box.python("import folders, json; print(json.dumps([[x['rel'], x['n']] for x in folders.listing()]))"))
        self.assertEqual(rows, [['', 4], ['Funk', 3], ['Funk/Live', 1], ['OTR', 1]])
        self.assertEqual(self.rel(self.station('Funk')), ['Funk/2 Second.mp3', 'Funk/10 Last.mp3', 'Funk/Live/01 - Bea - In Town.flac'])
        for p, ok in (('/OTR/1970-05-20 Show.mp3', True), ('/Funk/3 link.mp3', False), ('/Funk/way out/secret.mp3', False), ('/../outside/secret.mp3', False),
                      ('/Funk/notes.txt', False), ('/Funk', False), ('/Funk/.hidden.mp3', False)):
            self.assertEqual(self.box.python(f'import folders; print(folders.inside({self.top + p!r}))').strip(), str(ok), p)

    def test_titles(self):
        self.station('Funk', 'OTR')
        t = {os.path.basename(k): v for k, v in self.box.read('cache/mine.json')['titles'].items()}
        self.assertEqual(t, {'2 Second.mp3': 'Ann - Two', '10 Last.mp3': '10 Last', '01 - Bea - In Town.flac': 'Bea - In Town', '1970-05-20 Show.mp3': '1970-05-20 Show'})
        self.song('Funk/new.mp3', title='New')  # there at once, the next time the station starts
        self.assertIn('Funk/new.mp3', self.rel(self.box.build('mine')))

    def test_off_or_gone(self):
        self.station('Funk')
        env = dict(self.box.env, RADIO_STATION='mine', RADIO_WARM='1')
        run = lambda: subprocess.run([sys.executable, self.box.app + '/radio.py'], env=env, capture_output=True, text=True)
        for root, said in ((None, 'not set up'), ('/', 'not set up'), ('../x', 'not set up'), (self.top + '/nowhere', 'cannot be reached')):
            self.conf(root)
            r = run()
            self.assertNotEqual(0, r.returncode)
            self.assertIn(said, r.stderr)
        self.assertEqual(3, len(self.box.read('cache/mine.json')['files']))  # the list is kept for when it is back

    def test_what_plex_has_keeps_its_rating(self):
        self.station('Funk')
        f = self.top + '/Funk/10 Last.mp3'
        self.box.write('cache/library.json', {'files': [f], 'titles': {f: 'x'}, 'rk': {f: '77'}})
        self.box.build('mine')
        self.assertEqual(self.box.read('cache/mine.json')['rk'], {f: '77'})

    def test_as_loud_as_the_rest(self):
        self.song('loud.flac', volume=-3)
        self.song('tagged.flac', REPLAYGAIN_TRACK_GAIN='-7.25 dB', REPLAYGAIN_TRACK_PEAK='0.9')
        self.song('quiet.flac', volume=-40)
        g = lambda n: float(self.box.python(f'import folders; print(folders.gain({self.top + "/" + n!r}))'))
        self.assertTrue(-15 <= g('loud.flac') < -3, g('loud.flac'))
        self.assertEqual(g('tagged.flac'), -7.25)
        self.assertEqual(g('quiet.flac'), 0)  # never turned up
        self.assertEqual(g('../outside/secret.mp3'), 0)

    def test_on_the_web_page(self):
        self.put('OTR/cover.png', PNG)
        web = harness.WebPlayer(self.box)
        self.addCleanup(web.close)
        raw = web.get('/api/folders')
        self.assertNotIn(self.top, raw)  # never where they are, nor the files in them
        self.assertNotIn('.mp3', raw)
        rows = {r: i for i, r, n in json.loads(raw)['rows']}
        save = lambda spec, **k: web.post('stsave', dict({'name': 'old shows', 'spec': spec, 'opts': {'order': 'album', 'libs': ['1']}}, **k))
        for bad in ('../outside', self.top, '/etc', '0' * 12, rows['OTR'] + '/..'):
            self.assertIn('not there any more', save(['folder:' + bad])['status'])
        self.assertNotIn('old shows', self.box.read('stations.json'))
        r = save(['folder:' + rows['OTR'], 'Jazz', 'years:1970-1979'])
        self.assertEqual(r['tracks'], 1, r)
        self.assertEqual(self.box.read('stations.json')['old shows'], ['folder:' + rows['OTR']])
        d = json.loads(web.get('/api/station?name=old%20shows'))
        self.assertEqual((d['kind'], d['editable'], d['folders'], d['opts']['libs']), ('folder', True, True, 'all'))
        self.assertIn('Only genre', web.post('hwadd', {'name': 'old shows'})['status'])
        art = web.get  # a picture, by the id of the song's place
        i = self.id('OTR/1970-05-20 Show.mp3')
        u = harness.urllib.request.urlopen(web.url + '/api/folderart?f=' + i, context=harness.ssl._create_unverified_context())
        self.assertEqual((u.headers['Content-Type'], u.read()), ('image/png', PNG))
        for x in ('../../etc/passwd', '0' * 12):
            with self.assertRaises(OSError):
                art('/api/folderart?f=' + x)
        # the main folder cannot be set from here, a restored backup included
        b = json.loads(self.box.python('import backup; print(backup.text(backup.make()))'))
        self.assertNotIn('music_root', json.dumps(b))
        b['config']['music_root'] = '/etc'
        web.post('restore', b)
        self.assertEqual(self.box.read('config.json')['music_root'], self.top)
        # away: the station stays as it is, and can still be saved
        self.conf('')
        self.assertEqual(json.loads(web.get('/api/folders')), {'on': False, 'rows': []})
        self.assertIn('could not be built', save(['folder:' + rows['OTR']], old='old shows')['status'])

    def test_setup(self):
        src = os.path.join(os.path.dirname(harness.SRC), '../usr/bin/homewave-setup')
        p = self.box.dir + '/setup'
        open(p, 'w').write(open(src).read().replace('/opt/homewave', self.box.app))
        self.conf('')
        def run(text):
            r = subprocess.run([sys.executable, p, 'folders'], env=self.box.env, input=text, capture_output=True, text=True, timeout=60)
            self.assertEqual(0, r.returncode, r.stderr)
            return r.stdout
        out = run(f'y\n/\nOur music\n{self.top}/nowhere\n{self.top}\n')
        self.assertIn('not / itself', out)
        self.assertIn('no such folder', out)
        self.assertIn('Found 4 songs in 3 folders', out)
        self.assertEqual(self.top, self.box.read('config.json')['music_root'])
        self.assertIn('stations are off', run('y\noff\n'))
        self.assertEqual('', self.box.read('config.json')['music_root'])

    @unittest.skipUnless(shutil.which('mpv'), 'mpv is needed')
    def test_playing(self):
        self.song('Mix/1 Cid - Long.mp3', secs=40)
        self.song('Mix/2 Next.mp3', secs=40, title='Next', artist='Dee')
        self.station('Mix')
        web = harness.WebPlayer(self.box)
        self.addCleanup(web.close)
        open(self.box.cfg + '/station', 'w').write('mine')
        open(self.box.cfg + '/listen', 'w').close()
        self.box.stub('mpv', f'#!/bin/sh\nexec {shutil.which("mpv")} --no-config --ao=null "$@"\n')
        p = subprocess.Popen([sys.executable, self.box.app + '/radio.py'], env=self.box.env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, start_new_session=True)
        self.addCleanup(lambda: (os.killpg(p.pid, signal.SIGTERM), p.wait()))

        def until(ok):
            for _ in range(60):
                s = json.loads(web.get('/api/state'))
                if ok(s):
                    return s
                time.sleep(.25)
            self.fail(json.dumps(s)[:1500])
        s = until(lambda s: s.get('pos') and s.get('title') == 'Long')
        self.assertEqual((s['src'], s['fold'], s.get('rk')), ('Folders', True, None))
        self.assertTrue(s['rows']['File:'][0].startswith('Mix/'), s['rows']['File:'])
        self.assertEqual(['Dee - Next'], s['rows']['Next up:'])
        self.assertNotIn(self.top, json.dumps(s))
        m, t = pty.openpty()
        fcntl.ioctl(t, termios.TIOCSWINSZ, struct.pack('HHHH', 70, 110, 0, 0))
        q = subprocess.Popen([sys.executable, self.box.app + '/radio'], env=dict(self.box.env, TERM='xterm'), stdin=t, stdout=t, stderr=t,
                             start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(t)
        end, buf = time.time() + 4, b''
        while time.time() < end:
            if select.select([m], [], [], .2)[0]:
                buf += os.read(m, 65536)
        q.kill(), q.wait(), os.close(m)
        out = re.sub(r'\x1b\[[?0-9;]*[A-Za-z]', '', buf.decode(errors='replace').rsplit('\x1b[H', 2)[-1])
        self.assertIn('Long', out)
        self.assertIn('[Shuffle]', out)
        self.assertNotIn('Similar songs', out)  # Plex does not know this song
        self.assertNotIn('Favourite', out.split('Your stations')[0])
        web.post('next')
        until(lambda s: s.get('title') == 'Next' and s.get('artist') == 'Dee')


if __name__ == '__main__':
    unittest.main()
