"""The password of the website: off by default; with it, the server answers nothing but the sign-in page until a browser has signed in."""
import base64, http.client, json, os, stat, time, unicodedata, unittest
from harness import Plex, Sandbox, WebPlayer, track

WORD = 'blue Näse 42'
GETS = ['/api/state', '/api/home', '/api/songs?q=a', '/api/albums', '/api/art?k=1', '/api/folderart?f=x', '/api/colours', '/colours.css', '/stream?id=x&deck=a',
        '/stream?id=x&deck=a&fmt=pcm', '/api/lib?id=1', '/api/libs', '/api/tags?kind=genre', '/api/lyrics?k=1', '/api/backup', '/api/scope?n=1', '/api/password',
        '/api/something-new', '/something', '/?x=1', '/index.html?x', '/%2e%2e/config.json', '/api/../api/state', '/Homewave/config.json', '/api/state?key=' + 'a' * 43]
POSTS = ['next', 'pause', 'volup', 'station/1', 'pin', 'pinset', 'pinlock', 'password', 'signout', 'voice', 'voiceon', 'voicesay?k=1', 'listenon?id=a', 'stsave', 'restore',
         'restartweb', 'mslog/x', 'signin/', 'signin?x', 'something-new']


class Password(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(i, 'Ann', 'One', i, 1990) for i in range(1, 5)])
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, stations={'jazz': ['genre:Jazz']})
        self.addCleanup(self.box.close)
        self.web = WebPlayer(self.box)
        self.addCleanup(lambda: self.web.close())

    def ask(self, path, body=None, post=False, tls=True, **headers):
        """(code, answer, headers) of one request, sent as it is."""
        import ssl
        host = self.web.url.split('//')[1]
        c = http.client.HTTPSConnection(host, timeout=30, context=ssl._create_unverified_context()) if tls else http.client.HTTPConnection(host, timeout=30)
        try:
            c.request('POST' if post else 'GET', path, json.dumps(body) if body is not None else None, {k.replace('_', '-'): v for k, v in headers.items()})
            r = c.getresponse()
            return r.status, r.read().decode('utf-8', 'replace'), r.headers
        finally:
            c.close()

    def do(self, action, body=None, **h):
        code, d, head = self.ask('/api/' + action, body, True, **h)
        return code, json.loads(d), (head['Set-Cookie'] or '').split(';')[0]

    def on(self, word=WORD, **h):
        code, d, cookie = self.do('password', {'password': word}, **h)
        self.assertEqual((200, True, 'Password on'), (code, d['ok'], d['status']))
        return cookie

    def state(self, **h):
        code, d, _ = self.ask('/api/state', **h)
        return json.loads(d) if code == 200 else code

    def test_off_by_default(self):
        self.assertEqual(0, self.state()['pw'])
        for bad in ('short', '1234567', '  1234567  ', ' ', 'x' * 201, None, 12345678, ['12345678'], {}):
            code, d, cookie = self.do('password', {'password': bad})
            self.assertEqual((200, False, ''), (code, d['ok'], cookie), bad)
        for bad in ({}, [], 'text', None):
            self.assertFalse(self.do('password', bad)[1]['ok'], bad)
        self.assertEqual(400, self.do('password', {'password': 'x' * 3000})[0])
        self.assertEqual(0, self.state()['pw'])
        self.assertTrue(self.do('signin', {'password': 'anything'})[1]['ok'])  # there is none to ask for
        self.assertIn('id="nowc"', self.ask('/')[1])

    def test_nothing_is_open(self):
        page = self.ask('/')[1]
        cookie = self.on()
        for path in ('/', '/index.html'):
            code, d, head = self.ask(path)
            self.assertEqual((200, 'no-store'), (code, head['Cache-Control']))
            self.assertIn('autocomplete="current-password"', d)
            self.assertNotIn('@@', d)
            self.assertIn('--bg:', d)  # the colours are in it, not asked for
            self.assertLess(len(d), len(page) / 10)
            for x in ('nowc', 'jazz', 'Ann', 'by Patrick DSP', '/api/state'):
                self.assertNotIn(x, d)
        for path in GETS:
            code, d, head = self.ask(path)
            self.assertEqual((401, '1'), (code, head['X-Homewave-Signin']), path)
            self.assertEqual({'status': 'Sign in with the password', 'signin': True}, json.loads(d))
            self.assertIsNone(head['WWW-Authenticate'])  # or browsers put up a window of their own
        for a in POSTS:
            self.assertEqual(401, self.do(a, {})[0], a)
        self.assertEqual(404, self.ask('/api/signin')[0])
        for method in ('HEAD', 'PUT', 'DELETE', 'OPTIONS'):
            self.assertIn(self.raw(method), (401, 501), method)
        self.assertEqual(1, self.state(Cookie=cookie)['pw'])
        self.assertEqual(page, self.ask('/', Cookie=cookie)[1])
        for path in GETS:
            self.assertNotEqual(401, self.ask(path, Cookie=cookie)[0], path)

    def raw(self, method):
        import ssl
        c = http.client.HTTPSConnection(self.web.url.split('//')[1], timeout=30, context=ssl._create_unverified_context())
        try:
            c.request(method, '/api/state')
            return c.getresponse().status
        finally:
            c.close()

    def test_the_page_a_browser_kept_does_not_open_it(self):
        mark = self.ask('/')[2]['ETag']
        self.assertEqual(304, self.ask('/', If_None_Match=mark)[0])
        self.on()
        code, d, _ = self.ask('/', If_None_Match=mark)
        self.assertEqual(200, code)
        self.assertIn('current-password', d)

    def test_sign_in(self):
        self.on()
        code, d, head = self.ask('/api/signin', {'password': 'not this one'}, True)
        self.assertEqual((200, {'status': 'Wrong password', 'ok': False}, None), (code, json.loads(d), head['Set-Cookie']))
        code, d, head = self.ask('/api/signin', {'password': WORD}, True)
        full = head['Set-Cookie']
        self.assertTrue(json.loads(d)['ok'])
        self.assertTrue(full.startswith('hwins='))
        for x in ('HttpOnly', 'SameSite=Lax', 'Secure', 'Path=/', 'Max-Age=31536000'):
            self.assertIn(x, full.split('; '))
        cookie = full.split(';')[0]
        self.assertEqual(1, self.state(Cookie='a=b; ' + cookie + '; hwpins=x')['pw'])
        # over plain http it is another one, that is not good for https, nor the other way round
        full = self.ask('/api/signin', {'password': WORD}, True, tls=False)[2]['Set-Cookie']
        self.assertTrue(full.startswith('hwin=') and 'Secure' not in full)
        self.assertEqual(1, self.state(tls=False, Cookie=full.split(';')[0])['pw'])
        self.assertEqual(401, self.state(Cookie=full.split(';')[0]))
        self.assertEqual(401, self.state(tls=False, Cookie=cookie))
        # signed out: the browser is told to forget it
        full = self.ask('/api/signout', {}, True, Cookie=cookie)[2]['Set-Cookie']
        self.assertTrue(full.startswith('hwins=;') and 'Max-Age=0' in full)
        # another website can send nothing here, not even that
        self.assertEqual(403, self.ask('/api/signin', {'password': WORD}, True, Origin='https://else.example', Sec_Fetch_Site='cross-site')[0])

    def test_a_restart_signs_nobody_out(self):
        cookie = self.on()
        self.web.close()
        self.web = WebPlayer(self.box, again=True)
        self.assertEqual(401, self.state())
        self.assertEqual(1, self.state(Cookie=cookie)['pw'])

    def test_change_and_take_away(self):
        first = self.on()
        other = self.do('signin', {'password': WORD})[2]
        for now in ({}, {'now': ''}, {'now': 'not this one'}, {'now': None}):
            code, d, c = self.do('password', {'password': 'another one', **now}, Cookie=first)
            self.assertEqual((200, 'Wrong password', ''), (code, d['status'], c))
        self.assertEqual('A password has at least 8 characters', self.do('password', {'password': 'short', 'now': WORD}, Cookie=first)[1]['status'])
        code, d, mine = self.do('password', {'password': 'another one', 'now': WORD}, Cookie=first)
        self.assertEqual('Password changed', d['status'])
        self.assertEqual([401, 401], [self.state(Cookie=c) for c in (first, other)])  # everyone has to sign in again
        self.assertEqual(1, self.state(Cookie=mine)['pw'])  # but for the browser it was changed in
        self.assertFalse(self.do('signin', {'password': WORD})[1]['ok'])
        self.assertEqual('Wrong password', self.do('password', {'password': '', 'now': WORD}, Cookie=mine)[1]['status'])
        self.assertEqual('Password off', self.do('password', {'password': '', 'now': 'another one'}, Cookie=mine)[1]['status'])
        self.assertEqual(0, self.state()['pw'])

    def test_made_up_cookies(self):
        name, good = self.on().split('=')
        t, seal = good.split('-')
        later = f'{int(t, 16) + 5:x}'
        for bad in (f'{later}-{seal}', f'{t}-{"0" * 64}', f'{t}-', f'-{seal}', seal, '', '-', f'{t}-{seal[:-1]}', f'{t}-{seal}0', f'{t}-{seal.upper()}' if seal != seal.upper() else '0', 'é'.encode().decode('latin-1')):
            self.assertEqual(401, self.state(Cookie=f'{name}={bad}'), bad)
        self.assertEqual(401, self.state(Cookie=f'x{name}={good}'))
        out = self.box.python('''
import pinlock, time
from email.message import Message
def ok(v):
    m = Message(); m['Cookie'] = 'hwins=' + v
    return pinlock.signed_in(m, 'hwins')
now = time.time()
c = pinlock.sign_in()
real = pinlock.time
pinlock.time = type('T', (), {'time': staticmethod(lambda: now + shift)})
for shift in (0, 364 * 86400, 366 * 86400):
    print(ok(c), end=' ')
''')
        self.assertEqual('True True False', out.strip())

    def test_programs_send_it_with_each_request(self):
        self.on()

        def basic(word, user='homewave'):
            return 'Basic ' + base64.b64encode(f'{user}:{word}'.encode()).decode()
        for user in ('homewave', '', 'x'):
            self.assertEqual(1, self.state(Authorization=basic(WORD, user))['pw'])
        self.assertEqual(1, self.state(Authorization=basic(unicodedata.normalize('NFD', WORD)))['pw'])  # another keyboard, the same letters
        self.assertEqual(200, self.do('pause', Authorization=basic(WORD).replace('Basic', 'basic'))[0])
        code, d, _ = self.ask('/api/state', Authorization=basic('not this one'))
        self.assertEqual((401, 'Wrong password'), (code, json.loads(d)['status']))
        for bad in ('Basic', 'Basic %%%', 'Basic ' + base64.b64encode(b'\xff\xfe').decode(), 'Bearer ' + WORD.encode().hex()):
            self.assertEqual(401, self.state(Authorization=bad), bad)

    def test_asking_every_few_seconds_costs_nothing(self):
        out = self.box.python('''
import pinlock
pinlock.put('blue nose 42', 'password')
n, real = [0], pinlock._hash
def count(*a):
    n[0] += 1
    return real(*a)
pinlock._hash = count
print([pinlock.check('blue nose 42', '10.0.0.9', 'password') for _ in range(50)] == [''] * 50, n[0])
print(pinlock.check('blue nose 43', '10.0.0.9', 'password'), n[0])
pinlock.put('green nose 42', 'password')
print(pinlock.check('blue nose 42', '10.0.0.9', 'password'), repr(pinlock.check('green nose 42', '10.0.0.9', 'password')))
''').split('\n')
        self.assertEqual(['True 1', 'Wrong password 2', "Wrong password ''"], out[:3])

    def test_the_terminal_needs_none(self):
        self.on()
        key = open(self.box.cfg + '/local-key').read()
        self.assertEqual(1, self.state(X_Homewave_Key=key)['pw'])
        self.assertEqual('Password changed', self.do('password', {'password': 'another one'}, X_Homewave_Key=key)[1]['status'])  # nor the old one, to change it
        self.assertEqual('Password off', self.do('password', {'password': ''}, X_Homewave_Key=key)[1]['status'])
        self.on()
        for bad in ('', 'x', key[:-1], 'é'.encode().decode('latin-1')):
            self.assertEqual(401, self.state(X_Homewave_Key=bad))

    def test_with_the_pin(self):
        pin = self.do('pinset', {'pin': '4071'})[2]
        self.assertEqual(403, self.do('password', {'password': WORD})[0])  # setting it is behind the PIN
        cookie = self.on(Cookie=pin)
        self.assertEqual(401, self.state())
        self.assertEqual(401, self.state(Cookie=pin))  # the PIN does not open the page
        s = self.state(Cookie=cookie)
        self.assertEqual((1, 1), (s['pw'], s['pin']))  # and the password does not unlock
        self.assertEqual(403, self.do('fav', Cookie=cookie)[0])
        self.assertEqual(403, self.do('password', {'password': '', 'now': WORD}, Cookie=cookie)[0])
        self.assertEqual(200, self.do('pause', Cookie=cookie)[0])
        self.assertEqual(2, self.state(Cookie=cookie + '; ' + pin)['pin'])
        self.assertTrue(self.do('signin', {'password': WORD})[1]['ok'])
        self.assertEqual(200, self.do('signout', Cookie=cookie)[0])
        both = {'Authorization': 'Basic ' + base64.b64encode(f'x:{WORD}'.encode()).decode(), 'X_Homewave_PIN': '4071'}
        self.assertEqual(200, self.do('fav', **both)[0])
        self.assertEqual(403, self.do('fav', **{**both, 'X_Homewave_PIN': '4072'})[0])

    def test_wrong_tries_have_to_wait(self):
        cookie = self.on()
        for i in range(5):
            self.assertEqual('Wrong password', self.do('signin', {'password': 'not this one'})[1]['status'])
        self.assertIn('Too many wrong tries', self.do('signin', {'password': WORD})[1]['status'])  # the right one too
        self.assertIn('Too many wrong tries', self.do('password', {'password': '', 'now': WORD}, Cookie=cookie)[1]['status'])
        self.assertEqual(1, self.state(Cookie=cookie)['pw'])  # who is in goes on listening
        self.assertTrue(self.do('pinset', {'pin': '4071'}, Cookie=cookie)[1]['ok'])  # the PIN counts its own

    def test_never_shown(self):
        cookie = self.on()
        cfg = self.box.read('config.json')
        self.assertTrue(cfg['password'].startswith('scrypt$'))
        self.assertEqual(0o600, stat.S_IMODE(os.stat(self.box.cfg + '/config.json').st_mode))
        for path in ('/api/state', '/api/backup', '/api/colours', '/'):
            self.assertNotIn(cfg['password'].split('$')[2], self.ask(path, Cookie=cookie)[1])
        backup = json.loads(self.ask('/api/backup', Cookie=cookie)[1])
        self.assertNotIn('password', backup['config'])
        self.assertTrue(self.do('restore', backup, Cookie=cookie)[1].get('ok', True))
        time.sleep(.5)
        self.assertEqual(cfg['password'], self.box.read('config.json')['password'])  # an older backup does not open the page
        self.assertNotIn('Näse', self.web.log())
        # forgotten: taken out of config.json, without a restart
        cfg = self.box.read('config.json')
        del cfg['password']
        self.box.write('config.json', cfg)
        os.utime(self.box.cfg + '/config.json', (1, 1))
        self.assertEqual(0, self.state()['pw'])


if __name__ == '__main__':
    unittest.main()
