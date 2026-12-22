"""Another Plex server as a source: signing in, its songs in lists and searches, playing them, and what stays private."""
import http.client, json, os, socket, ssl, stat, subprocess, sys, threading, time, unittest, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from harness import Plex, Sandbox, WebPlayer, track

MPV = '/usr/bin/mpv'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 40
SECRETS = ('account-token', 'server-token', 'pin-code')


class Far:
    """plex.tv and a server far away, both made up. Songs 201 to 204: two albums, one with a guest."""
    SONGS = [(201, 'First', 'Zoe', 'Far Out', 90, 1, ''), (202, 'Second', 'Zoe', 'Far Out', 90, 2, 'Zoe feat. Max'), (203, 'Third', 'Kim', 'Away', 91, 1, ''), (204, 'Tenth', 'Kim', 'Away', 91, 10, '')]

    def __init__(self, folder):
        me = self
        self.out = []
        self.approved, self.asked, self.bad, self.folder, self.moved = False, [], [], folder, None

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, code, body, kind='application/xml'):
                body = json.dumps(body).encode() if not isinstance(body, bytes) else body
                self.send_response(code)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                self.answer(201, {'id': 7, 'code': 'pin-code'}) if self.path == '/api/v2/pins' else self.answer(404, b'')

            def do_DELETE(self):
                if self.path == '/api/v2/users/signout':
                    me.out.append(self.headers.get('X-Plex-Token'))
                self.answer(204, b'')

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                q, tok = urllib.parse.parse_qs(u.query), self.headers.get('X-Plex-Token')
                me.asked.append(self.path)
                if u.path == '/api/v2/pins/7':
                    return self.answer(200, {'authToken': 'account-token' if me.approved else None})
                if u.path == '/api/v2/resources':
                    if tok != 'account-token':
                        return self.answer(401, b'')
                    port = me.srv.server_port
                    way = lambda uri, local=True: {'uri': uri, 'local': local, 'relay': False}
                    return self.answer(200, [
                        {'name': 'Holiday Home', 'provides': 'server', 'clientIdentifier': 'far-1', 'owned': True, 'accessToken': 'server-token',
                         'connections': [way('http://127.0.0.1:9'), way('http://8.8.8.8:80'), way(f'http://127.0.0.1:{port}'), way('http://example.com', False)]},
                        {'name': 'This one', 'provides': 'server', 'clientIdentifier': 'own', 'owned': True, 'accessToken': 'x', 'connections': []},
                        {'name': 'A phone', 'provides': 'client', 'clientIdentifier': 'p', 'accessToken': 'x', 'connections': []}])
                if tok != 'server-token':
                    me.bad.append(self.path)
                    return self.answer(401, b'')
                if u.path == '/identity':
                    return self.answer(200, b'<MediaContainer machineIdentifier="far-1"/>')
                if u.path == '/library/sections':
                    return self.answer(200, b'<MediaContainer><Directory key="5" type="artist" title="Tunes"/><Directory key="6" type="movie" title="Films"/><Directory key="7" type="artist" title="Talks"/>' + b'</MediaContainer>')
                if u.path == '/library/sections/7/all':
                    return self.answer(200, ('<MediaContainer>' + me.xml((70, 'Speech', 'Lee', 'Talks', 97, 1, '')) + '</MediaContainer>').encode())
                if u.path == '/library/sections/5/all':
                    a = int(q['X-Plex-Container-Start'][0])
                    return self.answer(200, ('<MediaContainer>' + ''.join(me.xml(s) for s in me.SONGS[a:a + 1000]) + '</MediaContainer>').encode())
                k = u.path.rsplit('/', 1)[-1]
                s = next((s for s in me.SONGS if str(s[0]) == k), None)
                if u.path.startswith('/library/metadata/') and s:
                    return self.answer(200, ('<MediaContainer>' + me.xml(s) + '</MediaContainer>').encode())
                if u.path == '/library/metadata/90':
                    return self.answer(200, b'<MediaContainer><Directory ratingKey="90" thumb="/library/metadata/90/thumb/1"/></MediaContainer>')
                if u.path == '/photo/:/transcode':
                    return self.answer(200, PNG, 'image/png')
                if u.path.startswith('/library/parts/'):
                    return self.answer(200, open(folder + '/far.flac', 'rb').read(), 'audio/flac')
                self.answer(404, b'')
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    @staticmethod
    def xml(s):
        k, t, a, al, ak, n, who = s
        return (f'<Track ratingKey="{k}" title="{t}" grandparentTitle="{a}" parentTitle="{al}" parentRatingKey="{ak}" parentIndex="1" index="{n}" parentYear="1999" duration="4000" thumb="/library/metadata/{ak}/thumb/1"'
                + (f' originalTitle="{who}"' if who else '') + f'><Media><Part key="/library/parts/{k}/1/file.flac" file="/far/{k}.flac"><Stream streamType="2" gain="-5.5" peak="0.9"/></Part></Media></Track>')

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class Remote(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(1, 'Abe', 'New', 1, 1999)])
        self.plex.extra['/identity'] = '<MediaContainer machineIdentifier="own"/>'
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, config={'plex_plays': False}, stations={'_playlist': ['list'], 'jazz': ['genre:Jazz']})
        self.addCleanup(self.box.close)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=20', self.box.dir + '/far.flac'], check=True)
        self.far = Far(self.box.dir)
        self.addCleanup(self.far.close)
        self.box.env['RADIO_PLEXTV'] = self.far.url
        self.box.stub('systemctl', f'#!/bin/sh\necho "$@" >> {self.box.dir}/asked\n')
        os.makedirs(self.box.cfg + '/cache', exist_ok=True)
        own = '/music/Abe/New/01 song1.flac'
        self.box.write('cache/library.json', {'files': [own], 'titles': {own: 'Abe - song1'}, 'rk': {own: '1'}})
        self.web = WebPlayer(self.box)
        self.addCleanup(self.web.close)
        self.said = []

    def do(self, a, b=None):
        r = self.web.get('/api/' + a, b or {})
        self.said.append(r)
        return json.loads(r)

    def get(self, p):
        r = self.web.get('/api/' + p)
        self.said.append(r)
        return json.loads(r)

    def connect(self):
        n = self.do('plexsign')
        self.assertTrue(n['url'].startswith('https://app.plex.tv/auth#?'))
        self.assertEqual(self.do('plexservers', {'sign': n['sign']}), {'wait': True})
        self.far.approved = True
        l = self.do('plexservers', {'sign': n['sign']})['servers']
        self.assertEqual([(x['name'], x['owned']) for x in l], [('Holiday Home', True)])  # not this server itself, and no phone
        libs = self.do('plexlibs', {'sign': n['sign'], 'server': 0})['libs']
        self.assertEqual(libs, [{'id': '5', 'title': 'Tunes'}, {'id': '7', 'title': 'Talks'}])  # only music
        self.assertIn('Pick a library', self.do('plexadd', {'sign': n['sign'], 'server': 0, 'libs': ['6']})['status'])
        self.assertTrue(self.do('plexadd', {'sign': n['sign'], 'server': 0, 'libs': ['5']})['ok'])
        self.assertIn('expired', self.do('plexlibs', {'sign': n['sign'], 'server': 0})['status'])  # used up
        t = time.time()
        while not os.path.exists(self.box.cfg + '/cache/remote-plexremote.json') and time.time() - t < 20:
            time.sleep(.1)

    def songs(self):
        return self.box.read('cache/remote-plexremote.json')['files']

    def test_from_signing_in_to_disconnecting(self):
        self.connect()
        x = next(x for x in self.get('sources')['sources'] if x['kind'] == 'plexremote')
        self.assertEqual((x['name'], x['state'], x['count']), ('Holiday Home', 'connected', '1 library \u00b7 4 songs'))
        lib = next(l for l in self.get('libs') if l['id'].startswith('r-'))
        self.assertEqual(lib['title'], 'Tunes (Holiday Home)')
        albums = self.get('lib?id=' + lib['id'])
        self.assertEqual({(a['title'], a['artist']) for a in albums}, {('Far Out', 'Zoe'), ('Away', 'Kim')})
        away = next(a['k'] for a in albums if a['title'] == 'Away')
        self.assertEqual([t['t'] for t in self.get('albumtracks?k=' + away)], ['Third', 'Tenth'])
        # searched and played like one's own
        self.assertEqual([s['t'] for s in self.get('songs?q=second')], ['Zoe feat. Max - Second'])
        self.assertIn('Zoe', [a['name'] for a in self.get('artists')])
        self.assertEqual(self.web.post('artistname?n=Zoe')['status'], 'Zoe: 2 tracks')
        self.assertEqual(self.web.post('album/' + away)['status'], 'Away: 2 tracks')
        l = self.box.read('list.json')
        self.assertEqual([l['titles'][f] for f in l['files']], ['Kim - Third', 'Kim - Tenth'])
        k = next(a['k'] for a in self.get('artists') if a['name'] == 'Kim')
        self.assertEqual(self.web.post('artist/' + k)['status'], 'Kim: 2 tracks')
        # a station of it, together with one's own music
        self.assertIn([lib['id'], 'Tunes (Holiday Home)', 4], self.get('folders')['rows'])
        self.assertEqual(self.do('stsave', {'name': 'both', 'spec': ['Jazz', 'folder:' + lib['id']]}).get('ok', True), True)
        self.assertEqual(self.box.read('stations.json')['both'], ['Jazz', 'folder:' + lib['id']])
        self.assertEqual(sorted(self.box.build('both')), sorted(['/music/Abe/New/01 song1.flac'] + self.songs()))
        # nothing that opens a door is told, written down or readable
        everything = '\n'.join(self.said) + self.web.log() + json.dumps(self.box.read('sources.json')) + json.dumps(l) + json.dumps(self.box.read('cache/remote-plexremote.json'))
        for w in SECRETS[:2]:
            self.assertNotIn(w, everything)
        f = self.box.cfg + '/secrets/plexremote.json'
        self.assertIn('server-token', open(f).read())
        self.assertEqual(stat.S_IMODE(os.stat(f).st_mode), 0o600)
        self.assertFalse([p for p in self.far.asked if 'oken=' in p])  # not in an address either
        # and gone again
        self.assertIn('disconnected', self.do('plexdel', {'id': 'plexremote'})['status'])
        self.assertFalse(os.path.exists(f) or os.path.exists(self.box.cfg + '/cache/remote-plexremote.json'))
        self.assertEqual([l for l in self.get('libs') if l['id'].startswith('r-')], [])
        self.assertEqual(self.get('songs?q=second'), [])
        t = time.time()
        while not self.far.out and time.time() - t < 5:
            time.sleep(.05)
        self.assertEqual(self.far.out, ['account-token'])  # handed back to Plex
        c = self.box.read('config.json')
        self.assertTrue(c['remote_client_id'] and c['remote_client_id'] != c.get('client_id'))
        self.assertEqual(self.do('plexdel', {'id': '../config'})['status'], 'That server is not connected')

    def test_its_libraries_can_change(self):
        self.connect()
        self.assertEqual([('Tunes', True), ('Talks', False)], [(x['title'], x['on']) for x in self.do('libpick', {'id': 'plexremote'})['libs']])
        self.assertIn('at least one', self.do('libset', {'id': 'plexremote', 'libs': ['6']})['status'])
        for libs, n in ((['5', '7'], 5), (['7'], 1)):
            self.assertTrue(self.do('libset', {'id': 'plexremote', 'libs': libs})['ok'])
            t = time.time()
            while len(self.songs()) != n and time.time() - t < 20:
                time.sleep(.1)
            self.assertEqual(n, len(self.songs()))
        self.assertEqual(['Talks (Holiday Home)'], [l['title'] for l in self.get('libs') if l['id'].startswith('r-')])
        self.assertNotIn('server-token', '\n'.join(self.said))

    def test_own_libraries_can_change(self):
        self.plex.extra['/library/sections'] = ('<MediaContainer><Directory key="1" type="artist" title="Music"><Location path="/music"/></Directory>'
                                                '<Directory key="2" type="artist" title="Books"><Location path="/books"/></Directory><Directory key="3" type="movie" title="Films"/></MediaContainer>')
        pick = lambda: [(x['id'], x['title'], x['on']) for x in self.do('libpick', {'id': 'plex'})['libs']]
        have = lambda: [(l['id'], l['title'], l['paths']) for l in self.box.read('config.json')['libraries']]
        self.assertEqual([('1', 'Music', True), ('2', 'Books', False)], pick())
        self.assertIn('Nothing', self.do('libset', {'id': 'plex', 'libs': ['1']})['status'])
        self.assertIn('at least one', self.do('libset', {'id': 'plex', 'libs': ['3']})['status'])
        self.assertTrue(self.do('libset', {'id': 'plex', 'libs': ['1', '2']})['restart'])
        self.assertEqual([('1', 'Music', ['/music/']), ('2', 'Books', ['/books/'])], have())
        self.assertIn('homewave-refresh', open(self.box.dir + '/asked').read())
        # a station that plays only from what goes: said first
        self.box.write('station-opts.json', {'jazz': {'libs': ['2'], 'resume': False, 'order': 'shuffle'}})
        r = self.do('libset', {'id': 'plex', 'libs': ['1']})
        self.assertTrue(r['sure'] and 'Jazz plays only' in r['status'], r)
        self.assertEqual(2, len(have()))
        self.assertTrue(self.do('libset', {'id': 'plex', 'libs': ['1'], 'sure': True})['ok'])
        self.assertEqual([('1', 'Music', ['/music/'])], have())
        self.assertEqual('That server is not connected', self.do('libset', {'id': '../x', 'libs': ['1']})['status'])

    def test_only_safe_addresses_are_tried(self):
        out = self.box.python('''import source_plexremote as p, json
c = lambda u, local=False, relay=False: {'uri': u, 'local': local, 'relay': relay}
print(json.dumps(p._ways([c('https://relay', relay=True), c('https://far'), c('http://10.0.0.5:32400', True), c('https://near', True), c('http://8.8.8.8:32400', True), c('http://10.0.0.6:32400'), c('file:///etc/passwd', True)])))''')
        self.assertEqual(json.loads(out), ['https://near', 'http://10.0.0.5:32400', 'https://far', 'https://relay'])

    def test_cover_loudness_and_link(self):
        self.connect()
        f = self.songs()[-1]
        self.assertEqual(float(self.box.python(f'import sources; print(sources.gain({f!r}))')), -5.5)
        o = json.loads(subprocess.run([sys.executable, self.box.app + '/sources.py', 'open', f], env=self.box.env, capture_output=True, text=True, check=True).stdout)
        self.assertNotIn('token', o['link'].lower())
        self.assertIn('X-Plex-Token: server-token', o['headers'])
        self.assertEqual(self.box.python(f'import sources; print(sources.art({f!r})[0])').strip(), 'image/png')

    def test_a_server_that_moved_is_found_again(self):
        self.connect()
        d = self.box.read('sources.json')
        d['plexremote']['settings']['uri'] = 'http://127.0.0.1:9'
        self.box.write('sources.json', d)
        self.assertEqual(self.box.python(f'import sources; print(sources.track({self.songs()[0]!r})["title"])').strip(), 'Third')
        self.assertEqual(self.box.read('sources.json')['plexremote']['settings']['uri'], self.far.url)

    def test_away_keeps_its_list(self):
        self.connect()
        self.far.close()
        r = subprocess.run([sys.executable, self.box.app + '/source_plexremote.py', 'read', 'plexremote'], env=self.box.env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn('http', r.stderr)
        self.assertEqual(len(self.songs()), 4)
        self.far.srv = ThreadingHTTPServer(('127.0.0.1', 0), BaseHTTPRequestHandler)
        threading.Thread(target=self.far.srv.serve_forever, daemon=True).start()

    @unittest.skipUnless(os.path.exists(MPV), 'needs mpv')
    def test_it_plays(self):
        self.connect()
        self.web.post('album/' + next(a['k'] for a in self.get('lib?id=' + next(l['id'] for l in self.get('libs') if l['id'].startswith('r-'))) if a['title'] == 'Far Out'))
        self.box.stub('mpv', f'#!/bin/sh\nexec {MPV} --no-config --ao=null "$@"\n')
        open(self.box.cfg + '/listen', 'w').close()
        p = subprocess.Popen([sys.executable, '-u', self.box.app + '/radio.py'], env=self.box.env, stdout=open(self.box.dir + '/out', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
        self.addCleanup(lambda: (os.killpg(p.pid, 9), p.wait()))
        t, s = time.time(), {}
        while time.time() - t < 25 and not s.get('pos'):
            time.sleep(.3)
            s = self.get('state')
        self.assertEqual((s['title'], s['artist'], s['src'], s['fold']), ('First', 'Zoe', 'Holiday Home', True), open(self.box.dir + '/out').read())
        self.assertIn('/api/srcart?p=', s['art'])
        self.assertEqual(['lib'], list(s['place']))  # which library; its folders are not known here
        self.assertEqual('Tunes', s['place']['lib'])
        self.assertIn('gain -5.5 dB', open(self.box.dir + '/out').read())
        self.assertNotIn('server-token', open(self.box.dir + '/out').read())


if __name__ == '__main__':
    unittest.main()
