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

    def conf(self, *roots):
        self.box.write('config.json', dict(self.box.read('config.json'), music_folders=list(roots)))

    def rel(self, files):
        return [f[len(self.top) + 1:] for f in files]

    def id(self, rel):
        return self.box.python(f'import folders; print(folders.fid({self.top + '/' + rel!r}))').strip()

    def station(self, *folders):
        self.box.write('stations.json', {'mine': ['folder:' + self.id(f) for f in folders]})
        self.box.write('station-opts.json', {'mine': {'libs': 'all', 'resume': False, 'order': 'album'}})
        return self.box.build('mine')

    def test_only_music_inside_the_main_folder(self):
        rows = json.loads(self.box.python("import folders, json; print(json.dumps([[x['rel'], x['n']] for x in folders.listing()]))"))
        self.assertEqual(rows, [['Our music', 4], ['Our music/Funk', 3], ['Our music/Funk/Live', 1], ['Our music/OTR', 1]])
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
        for root, said in ((None, 'no local folders'), ('/', 'no local folders'), ('../x', 'no local folders'), (self.top + '/nowhere', 'cannot be reached')):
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
        rows = {r.partition('/')[2]: i for i, r, n in json.loads(raw)['rows']}
        save = lambda spec, **k: web.post('stsave', dict({'name': 'old shows', 'spec': spec, 'opts': {'order': 'album', 'libs': ['1']}}, **k))
        for bad in ('../outside', self.top, '/etc', '0' * 12, rows['OTR'] + '/..'):
            self.assertIn('not there any more', save(['folder:' + bad])['status'])
        self.assertNotIn('old shows', self.box.read('stations.json'))
        r = save(['folder:' + rows['OTR']])
        self.assertEqual(r['tracks'], 1, r)
        self.assertEqual(self.box.read('stations.json')['old shows'], ['folder:' + rows['OTR']])
        d = json.loads(web.get('/api/station?name=old%20shows'))
        self.assertEqual((d['kind'], d['editable'], d['folders'], d['opts']['libs']), ('folder', True, True, 'all'))
        self.assertIn('Only stations made of music from Plex', web.post('hwadd', {'name': 'old shows'})['status'])
        art = web.get  # a picture, by the id of the song's place
        i = self.id('OTR/1970-05-20 Show.mp3')
        u = harness.urllib.request.urlopen(web.url + '/api/folderart?f=' + i, context=harness.ssl._create_unverified_context())
        self.assertEqual((u.headers['Content-Type'], u.read()), ('image/png', PNG))
        for x in ('../../etc/passwd', '0' * 12):
            with self.assertRaises(OSError):
                art('/api/folderart?f=' + x)
        # a restored backup does not bring music folders along
        b = json.loads(self.box.python('import backup; print(backup.text(backup.make()))'))
        self.assertNotIn('music_folders', json.dumps(b))
        b['config']['music_folders'] = ['/etc']
        web.post('restore', b)
        self.assertEqual(self.box.read('config.json')['music_folders'], [self.top])
        # away: the station stays as it is, and can still be saved
        self.conf()
        self.assertEqual(json.loads(web.get('/api/folders')), {'on': False, 'rows': []})
        self.assertIn('could not be built', save(['folder:' + rows['OTR']], old='old shows')['status'])

    def test_setup(self):
        src = os.path.join(os.path.dirname(harness.SRC), '../usr/bin/homewave-setup')
        p = self.box.dir + '/setup'
        open(p, 'w').write(open(src).read().replace('/opt/homewave', self.box.app))
        self.conf()
        def run(text):
            r = subprocess.run([sys.executable, p, 'folders'], env=self.box.env, input=text, capture_output=True, text=True, timeout=60)
            self.assertEqual(0, r.returncode, r.stderr)
            return r.stdout
        out = run(f'/\nOur music\n{self.top}/nowhere\n{self.top}/Funk\n{self.top}\n{self.top}/OTR\n\n')
        for x in ('not / itself', 'Type the full path', 'no such folder', 'Found 3 songs in 2 folders', 'Found 4 songs in 3 folders', 'already in'):
            self.assertIn(x, out)
        self.assertEqual([self.top], self.box.read('config.json')['music_folders'])  # in place of the one in it
        self.assertIn('the music is still there', run('1\n\n'))
        self.assertEqual([], self.box.read('config.json')['music_folders'])
        self.assertTrue(os.path.isdir(self.top))

    def test_several_drives(self):
        other = os.path.realpath(self.box.dir) + '/usb/Our music'
        self.song('../usb/Our music/Dub/1 Far.mp3')
        self.conf(self.top, other)
        rows = json.loads(self.box.python("import folders, json; print(json.dumps([[x['rel'], x['n']] for x in folders.listing()]))"))
        up = os.path.basename(os.path.dirname(self.top))
        self.assertEqual([r for r in rows if '/' not in r[0]], [[f'Our music ({up})', 4], ['Our music (usb)', 1]] if up < 'usb' else [['Our music (usb)', 1], [f'Our music ({up})', 4]])
        i = self.box.python(f'import folders; print(folders.fid({other!r}))').strip()
        self.box.write('stations.json', {'mine': ['folder:' + i, 'folder:' + self.id('OTR')]})
        self.assertEqual({other + '/Dub/1 Far.mp3', self.top + '/OTR/1970-05-20 Show.mp3'}, set(self.box.build('mine')))
        shutil.move(os.path.dirname(other), os.path.dirname(other) + ' away')  # one drive gone: the rest plays
        self.assertEqual([self.top + '/OTR/1970-05-20 Show.mp3'], self.box.build('mine'))
        self.conf(other)
        self.assertEqual('False', self.box.python(f'import folders; print(folders.inside({self.top + "/OTR/1970-05-20 Show.mp3"!r}))').strip())

    def test_added_on_the_web_page(self):
        self.conf()
        usb = os.path.realpath(self.box.dir) + '/usb'
        self.song('../usb/Mixes/a.mp3')
        os.symlink('/etc', usb + '/link')
        p = self.box.app + '/folders.py'  # the sandbox has no drives of its own
        s = open(p).read()
        open(p, 'w').write(s.replace('def drives():', f'def drives():\n    return [{usb!r}]\n\n\ndef _drives():'))
        web = harness.WebPlayer(self.box)
        self.addCleanup(web.close)
        look = lambda i='': json.loads(web.get('/api/drives?i=' + i))
        fid = lambda x: self.box.python(f'import folders; print(folders.fid({x!r}))').strip()
        for bad in (self.top, '/etc', fid('/etc'), fid(self.top), fid(usb), '..', ''):  # only what it has been shown
            self.assertIn('not there', web.post('mfadd', {'id': bad})['status'])
            if bad:
                self.assertEqual({'gone': True}, look(harness.urllib.parse.quote(bad)))
        d = look()
        self.assertEqual([[fid(usb), usb]], d['rows'])
        d = look(d['rows'][0][0])
        self.assertEqual(([[fid(usb + '/Mixes'), 'Mixes']], ''), (d['rows'], d['up']))  # no links, and no way above the drive
        self.assertEqual('', web.post('mfadd', {'id': d['rows'][0][0]})['status'])
        self.assertEqual([usb + '/Mixes'], self.box.read('config.json')['music_folders'])
        self.assertEqual([{'id': fid(usb + '/Mixes'), 'path': usb + '/Mixes', 'n': 1, 'ok': True}], json.loads(web.get('/api/musicfolders')))
        self.assertEqual('', web.post('mfdel', {'id': fid(usb + '/Mixes')})['status'])
        row = lambda: next(x for x in json.loads(web.get('/api/sources'))['sources'] if x['kind'] == 'folders')
        self.assertEqual([], json.loads(web.get('/api/musicfolders')))
        self.assertEqual(('0 folders', 'ready'), (row()['count'], row()['state']))  # there from the start, to add one
        self.assertTrue(os.path.exists(usb + '/Mixes/a.mp3'))

    def test_from_the_test_version(self):
        c = self.box.read('config.json')
        c.pop('music_folders')
        self.box.write('config.json', dict(c, music_root=self.top))
        old = self.box.python("import hashlib; print(hashlib.sha256(b'Funk/Live').hexdigest()[:12])").strip()
        self.box.write('stations.json', {'mine': ['folder:' + old], 'jazz': ['Jazz']})
        self.box.python('import folders; folders.upgrade(); folders.upgrade()')
        self.assertEqual({'mine': ['folder:' + self.id('Funk/Live')], 'jazz': ['Jazz']}, self.box.read('stations.json'))
        self.assertEqual(([self.top], False), (self.box.read('config.json')['music_folders'], 'music_root' in self.box.read('config.json')))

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
        self.assertEqual((s['src'], s['fold'], s.get('rk')), ('Local Folders', True, None))
        self.assertEqual('Local folders', s['place']['lib'])
        self.assertIn('/Mix', '/' + s['place']['folder'])
        self.assertNotIn(self.box.dir, json.dumps([s['place'], s['rows']]))  # where it is on the server is nobody's business
        self.assertEqual(['Dee - Next'], s['rows']['Next up:'])
        self.assertNotIn(self.top, json.dumps(s))
        m, t = pty.openpty()
        fcntl.ioctl(t, termios.TIOCSWINSZ, struct.pack('HHHH', 70, 110, 0, 0))
        q = subprocess.Popen([sys.executable, self.box.app + '/radio'], env=dict(self.box.env, TERM='xterm'), stdin=t, stdout=t, stderr=t,
                             start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(t)
        end, buf, player = time.time() + 6, b'', False
        while time.time() < end:
            if not player and time.time() > end - 4:
                os.write(m, b'w')  # the player
                player = True
            if select.select([m], [], [], .2)[0]:
                buf += os.read(m, 65536)
        q.kill(), q.wait(), os.close(m)
        out = re.sub(r'\x1b\[[?0-9;]*[A-Za-z]', '', buf.decode(errors='replace').rsplit('\x1b[H', 2)[-1])
        self.assertIn('Long', out)
        self.assertIn('[Shuffle]', out)
        self.assertNotIn('Similar songs', out)  # Plex does not know this song
        self.assertNotIn('Favourite', out)
        web.post('next')
        until(lambda s: s.get('title') == 'Next' and s.get('artist') == 'Dee')


if __name__ == '__main__':
    unittest.main()
