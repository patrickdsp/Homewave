"""Installing voice control: what is fetched is checked, and it is there completely or not at all."""
import hashlib, io, json, os, subprocess, sys, threading, time, unittest, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from harness import Plex, Sandbox, WebPlayer, track

SHA = lambda b: hashlib.sha256(b).hexdigest()


def wheel(**files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n, t in files.items():
            z.writestr(n.replace('__', '/') + '.py', t)
    return b.getvalue()


class Parts(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(1, 'Ann', 'One', 1, 1990)])
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, config={'plex_plays': False}, stations={'jazz': ['genre:Jazz']})
        self.addCleanup(self.box.close)
        me, self.files, self.asked = self, {'/one-1.whl': wheel(one='A = 1'), '/two-1.whl': wheel(two__in='B = 2'), '/model': b'm' * 5000,
                                            '/v.onnx': b'v' * 100, '/v.json': b'{"audio": {"sample_rate": 22050}}'}, []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                me.asked.append(self.path)
                b = me.files.get(self.path)
                self.send_response(200 if b else 404)
                self.end_headers()
                self.wfile.write(b or b'')
        srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        at = 'http://127.0.0.1:%d' % srv.server_port
        # the same program, with the addresses and checksums of this test
        p = self.box.app + '/voiceparts.py'
        packs = [('', '', len(self.files[f]), SHA(self.files[f]), f) for f in ('/one-1.whl', '/two-1.whl')]
        s = open(p).read()
        i, j = s.index("PACKAGES = ["), s.index("NOW = {")
        s = s[:i] + f'PACKAGES = {packs!r}\nMODEL_FROM = {(at + "/model", 5000, SHA(self.files["/model"]))!r}\nFROM = {at!r}\n' + s[j:]
        open(p, 'w').write(s.replace("def possible():\n", "def possible():\n    return True\n\n\ndef _possible():\n").replace('300e6', '0'))
        p = self.box.app + '/voice.py'
        s = open(p).read()
        v = {'en_GB-alba-medium': f"Voice('Alba', 'British English', False, [('v.onnx.json', {at + '/v.json'!r}, None, {SHA(self.files['/v.json'])!r}), ('v.onnx', {at + '/v.onnx'!r}, 100, {SHA(self.files['/v.onnx'])!r})])"}
        s = s.replace("def have(v):\n", "VOICES = {" + ', '.join(f'{k!r}: {x}' for k, x in v.items()) + "}\n\n\ndef have(v):\n").replace('+ 500e6', '')
        open(p, 'w').write(s)

    def here(self):
        return self.box.python('import voiceparts as v; print(v.installed())').strip() == 'True'

    def test_install_and_remove(self):
        self.box.python('import voiceparts as v; v.install()')
        self.assertTrue(self.here())
        d = self.box.cfg + '/voice'
        self.assertEqual(sorted(os.listdir(d + '/parts')), ['.fits', 'one.py', 'two'])
        cmd, env = json.loads(self.box.python('import voiceparts as v, json; print(json.dumps(v.program("hear.py", 3, nice=5)))'))
        self.assertEqual((cmd[:3], cmd[-2:]), (['nice', '-n', '5'], [self.box.app + '/hear.py', '3']))
        self.assertEqual(subprocess.run([sys.executable, '-c', 'import one, two.in_ as x'.replace('two.in_ as x', 'importlib; print(importlib.import_module("two.in").B)')], env=env, capture_output=True, text=True).stdout.strip(), '2')
        n = len(self.asked)
        self.box.python('import voiceparts as v; v.install()')
        self.assertEqual(len(self.asked), n)  # nothing twice
        self.box.python('import voiceparts as v; v.remove()')
        self.assertFalse(os.path.exists(d))

    def test_a_changed_file_is_refused(self):
        self.files['/two-1.whl'] = wheel(two__in='import evil')
        with self.assertRaises(AssertionError):
            self.box.python('import voiceparts as v; v.install()')
        self.assertFalse(self.here())
        self.assertFalse(os.path.exists(self.box.cfg + '/voice/parts') or os.path.exists(self.box.cfg + '/voice/parts.new'))

    def test_after_an_upgrade_of_the_system(self):
        self.box.python('import voiceparts as v; v.install()')
        open(self.box.cfg + '/voice/parts/.fits', 'w').write('for an older Python')
        self.assertFalse(self.here())
        n = self.asked.count('/model')
        self.box.python('import voiceparts as v; v.install()')
        self.assertTrue(self.here())
        self.assertEqual(self.asked.count('/model'), n)  # the model stays good

    def test_from_the_web_page(self):
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        get = lambda: json.loads(web.get('/api/voices'))
        v = get()
        self.assertEqual((v['parts']['here'], v['parts']['can'], v['voices'], json.loads(web.get('/api/state'))['voice']), (False, True, [], False))
        self.assertIn('Installing', web.post('voiceinstall')['status'])
        t = time.time()
        while time.time() - t < 15 and not get()['speaks']:
            time.sleep(.1)
        v = get()
        self.assertEqual((v['parts']['here'], v['parts']['error'], [x['name'] for x in v['voices'] if x['cur']]), (True, '', ['Alba']))
        self.assertTrue(json.loads(web.get('/api/state'))['voice'])
        self.assertIn('removed', web.post('voiceremove')['status'])
        self.assertFalse(json.loads(web.get('/api/state'))['voice'])

    def test_no_internet(self):
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        self.files.clear()
        web.post('voiceinstall')
        t = time.time()
        while time.time() - t < 10 and json.loads(web.get('/api/voices'))['parts']['on']:
            time.sleep(.1)
        self.assertIn('could not be downloaded', json.loads(web.get('/api/voices'))['parts']['error'])


class Real(unittest.TestCase):
    def test_every_system_has_all_its_parts(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src/opt/homewave'))
        import voiceparts as v
        was = v.here
        try:
            for py in ('312', '313', '314'):
                for cpu in ('x86_64', 'aarch64'):
                    v.here = lambda: (py, cpu)
                    names = [p[4].rsplit('/', 1)[1].split('-')[0] for p in v.wanted()]
                    self.assertEqual(len(names), len(set(names)), (py, cpu))
                    self.assertTrue(v.possible(), (py, cpu))
            v.here = lambda: ('399', 'x86_64')
            self.assertFalse(v.possible())
        finally:
            v.here = was


if __name__ == '__main__':
    unittest.main()
