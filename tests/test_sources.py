"""Songs from other sources next to Plex's: addresses, sign-ins kept private, and playing in the real player."""
import json, os, shutil, socket, stat, subprocess, sys, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from harness import Plex, Sandbox, WebPlayer, track

MPV = '/usr/bin/mpv'


class Service:
    """The made-up service: songs 1 and 2 exist, its key can be withdrawn, and it notes what it was asked."""

    def __init__(self, folder):
        me = self
        self.key, self.asked = 'key-of-ann', []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                p = self.path.split('?')[0]
                me.asked.append(self.path)
                song = p.rsplit('/', 1)[-1].split('.')[0]
                if self.headers.get('Authorization') != 'Bearer ' + me.key:
                    body, code = b'{}', 401
                elif p == '/me':
                    body, code = b'{}', 200
                elif p.startswith('/track/') and song in ('1', '2'):
                    body, code = json.dumps({'title': 'Outside ' + song, 'artist': 'Visitor', 'album': 'Show', 'year': 2020,
                                             'file': f'/audio/{song}.flac'}).encode(), 200
                elif p.startswith('/audio/') and song in ('1', '2'):
                    body, code = open(f'{folder}/out{song}.flac', 'rb').read(), 200
                else:
                    body, code = b'{}', 404
                self.send_response(code)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(1, 'Abe', 'New', 1, 1999)])
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, config={'plex_plays': False})
        self.addCleanup(self.box.close)
        shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'source_demo.py'), self.box.app)
        self.service = Service(self.box.dir)
        self.addCleanup(self.service.close)

    def run_code(self, code):
        return self.box.python('import json, sources\n' + code).strip()

    def connect(self, password='right', more=''):
        return self.run_code(f"print(sources.add('demo', {{'url': {self.service.url!r}, 'user': 'ann', 'password': {password!r}}}{more}))")


class Sources(Base):
    def test_addresses(self):
        self.run_code('''
a = sources.address('pod', 'A/B & c', 'é ?#1')
assert sources.parts(a) == ('pod', 'A/B & c', 'é ?#1'), a
assert a.count('/') == 4 and ' ' not in a, a
assert sources.parts('/music/homewave:/x.flac') is None and sources.parts('homewave://pod/x') is None
assert sources.name_of('/music/x.flac') == 'Plex'
''')

    def test_connect_keeps_the_sign_in_private(self):
        self.assertEqual(self.connect(), 'demo')
        self.assertEqual(self.connect(more=", 'Second'"), 'demo2')
        p = self.box.cfg + '/secrets'
        self.assertEqual([stat.S_IMODE(os.stat(x).st_mode) for x in (p, p + '/demo.json', self.box.cfg + '/sources.json')],
                         [0o700, 0o600, 0o600])
        with open(self.box.cfg + '/sources.json') as f:
            self.assertNotIn('key-of', f.read())
        d = self.run_code('print(json.dumps(sources.listing()))')
        for secret in ('key-of', 'right', self.service.url):
            self.assertNotIn(secret, d)
        d = json.loads(d)
        self.assertEqual([(s['id'], s['name'], s['state']) for s in d['sources']],
                         [('demo', 'Demo Music', 'connected'), ('radio', 'Internet Radio', 'ready'), ('folders', 'Local Folders', 'ready'), ('plex', 'Plex', 'connected'),
                          ('podcasts', 'Podcasts', 'ready'), ('demo2', 'Second', 'connected')])
        self.assertEqual([f['secret'] for f in d['kinds'][0]['fields']], [False, False, True])

    def test_wrong_password_saves_nothing(self):
        self.run_code('''
try:
    sources.add('demo', {'url': 'x', 'password': 'wrong'})
    raise SystemExit('connected')
except ValueError as e:
    assert 'Wrong' in str(e)
assert sources.load() == {}''')

    def test_sign_in_expired_again_and_disconnected(self):
        self.connect()
        self.service.key = 'key-of-new'
        state = "print([s['state'] for s in sources.listing()['sources'] if s['id'] == 'demo'])"
        self.assertEqual(self.run_code(state), "['signin']")
        self.service.key = 'key-of-ann'
        self.assertEqual(self.connect(more=", sid='demo'"), 'demo')
        self.assertEqual(self.run_code(state), "['connected']")
        self.run_code("sources.remove('demo')")
        self.assertEqual(self.run_code(state), '[]')
        self.assertFalse(os.path.exists(self.box.cfg + '/secrets/demo.json'))
        self.assertEqual(self.run_code("print(sources.name_of('homewave://demo/Show/1'))"), 'Not connected')

    def test_service_away_or_no_longer_supported(self):
        self.connect()
        os.remove(self.box.app + '/source_demo.py')
        self.assertEqual(self.run_code("print([s['state'] for s in sources.listing()['sources']])"), "['unsupported', 'ready', 'ready', 'connected', 'ready']")

    def test_opening_says_nothing_secret_when_it_fails(self):
        self.connect()
        r = subprocess.run([sys.executable, self.box.app + '/sources.py', 'open', 'homewave://demo/Show/9'],
                           env=self.box.env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (1, ''))
        self.assertIn('could not open homewave://demo/Show/9', r.stderr)
        self.assertNotIn('key-of', r.stderr)

    def test_what_the_web_page_lists(self):
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        d = json.loads(web.get('/api/sources'))['sources']
        self.assertEqual([(s['name'], s['state']) for s in d], [('Internet Radio', 'ready'), ('Local Folders', 'ready'), ('Plex', 'connected'), ('Podcasts', 'ready')])


@unittest.skipUnless(os.path.exists(MPV) and shutil.which('ffmpeg'), 'needs mpv and ffmpeg')
class Playing(Base):
    def test_talk_is_not_crossfaded(self):
        self.test_mixed_list(solo=True)

    def test_mixed_list(self, solo=False):
        """Plex, outside, missing, outside, Plex: in order, crossfading, the missing one skipped, nothing secret shown."""
        self.connect()
        d = self.box.dir
        os.makedirs(d + '/music/A')
        for name, hz in (('music/A/one', 300), ('music/A/two', 400), ('out1', 500), ('out2', 600)):
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', f'sine=frequency={hz}:duration=4', f'{d}/{name}.flac'], check=True)
        self.box.stub('mpv', f'#!/bin/sh\nexec {MPV} --no-config --ao=null "$@"\n')
        files = [d + '/music/A/one.flac', 'homewave://demo/Show/1', 'homewave://demo/Other/9', 'homewave://demo/More/2', d + '/music/A/two.flac']
        with open(d + '/list.m3u', 'w') as f:
            f.write('\n'.join(files))
        sock = d + '/radio-mpv.sock'
        p = subprocess.Popen([sys.executable, '-c', f'''
import sys; sys.path.insert(0, {self.box.app!r})
import deck
deck.run({sock!r}, ['--no-video', '--really-quiet', '--script={self.box.app}/homewave.lua'], {d + '/list.m3u'!r}, {files!r}, 0,
         lambda p: 0.0, lambda: 1.0, log=lambda m: print(m, flush=True), solo=lambda p: {solo} and p.startswith('homewave:'))'''], env=self.box.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        seen, shown, end = [], '', time.time() + 40
        try:
            while time.time() < end and not (len(seen) > 3 and seen[-1] == files[4]):
                time.sleep(0.15)
                try:
                    s = socket.socket(socket.AF_UNIX)
                    s.settimeout(3)
                    s.connect(sock)
                    s.sendall(b'{"command":["get_property","path"],"request_id":1}\n{"command":["get_property","playlist"],"request_id":2}\n'
                              b'{"command":["get_property","time-pos"],"request_id":3}\n')
                    buf = b''
                    while buf.count(b'\n') < 3:
                        buf += s.recv(65536)
                    s.close()
                    a = {x['request_id']: x.get('data') for x in map(json.loads, buf.splitlines())}
                    shown += str(a[1]) + str(a[2])
                    if a[1] and (a[3] or 0) > 0.3 and (not seen or seen[-1] != a[1]):
                        seen.append(a[1])
                except OSError:
                    pass
        finally:
            p.terminate()
            out = p.communicate(timeout=20)[0]
        self.assertEqual(seen, [files[0], files[1], files[3], files[4]], out)
        self.assertIn('crossfade: one.flac -> 1 over', out) if not solo else self.assertNotIn('crossfade', out)
        for secret in ('key-of', 'ticket', self.service.url):
            self.assertNotIn(secret, shown + out)
        self.assertIn('could not open homewave://demo/Other/9', out)
        noted = {json.loads(l)['path'] for l in open(d + '/radio-skipped')}
        self.assertEqual(noted, {files[2]})  # only what failed is written down, for the page to tell


if __name__ == '__main__':
    unittest.main()
