"""The PIN lock: off by default, enforced by the server, and open for listening."""
import json, os, re, ssl, stat, unittest, urllib.error, urllib.request

from harness import SRC, Plex, Sandbox, WebPlayer, track

LOCKED = ['fav', 'rateup', 'rate/5', 'speaker', 'spk/Bose', 'listenon', 'listenon?id=a', 'listenoff', 'listenoff?id=', 'bt', 'btscan', 'restartradio',
          'rebuildcaches', 'clearcache', 'backupkeep', 'stsave', 'stdel', 'stcopy', 'stopts', 'hwadd', 'stpic?name=jazz', 'airpair', 'restore', 'restorelook',
          'mfadd', 'schedadd?t=06:30&s=jazz', 'nightset?', 'xfset?on=1&s=4', 'outmode?m=airplay', 'haset?on=0', 'sayset?to=off', 'voiceinstall', 'voiceremove', 'voicepick?v=x', 'voicetry?v=x', 'plset?', 'btadd?', 'grpsave?',
          'groupadd?n=a', 'groupset?n=jazz&g=0', 'listsave?n=a', 'podfollow?u=a', 'liveadd?id=a', 'colours?v=user', 'pinset', 'something-new',
          'pause/../fav', 'pause?x', '%66av']
READS = ['backup', 'backup/x.json', 'backupinfo', 'airpass?mac=x', 'drives?i=', 'musicfolders', 'schedule', 'night', 'out', 'bt', 'ports', 'job', 'spots', 'voices']


class Pin(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(i, 'Ann', 'One', i, 1990) for i in range(1, 5)])
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, stations={'jazz': ['genre:Jazz']})
        self.addCleanup(self.box.close)
        self.web = WebPlayer(self.box)
        self.addCleanup(self.web.close)

    def ask(self, path, body=None, post=True, **headers):
        """(code, answer, cookie) of one request."""
        r = urllib.request.Request(self.web.url + '/api/' + path, method='POST' if post else 'GET',
                                   data=json.dumps(body).encode() if body is not None else None, headers={k.replace('_', '-'): v for k, v in headers.items()})
        try:
            a = urllib.request.urlopen(r, timeout=30, context=ssl._create_unverified_context())
        except urllib.error.HTTPError as e:
            a = e
        return a.status, a.read().decode(), a.headers.get('Set-Cookie') or ''

    def on(self, pin='4071'):
        code, d, c = self.ask('pinset', {'pin': pin})
        self.assertEqual((200, True), (code, json.loads(d)['ok']))
        return c

    def state(self, **h):
        return json.loads(self.ask('state', post=False, **h)[1])

    def test_off_by_default(self):
        self.assertEqual(0, self.state()['pin'])
        self.assertNotEqual(403, self.ask('schedadd?t=06:30&s=jazz')[0])
        for bad in ('123', '12345', 'abcd', '١٢٣٤', 1234, None, ['1']):
            self.assertFalse(json.loads(self.ask('pinset', {'pin': bad})[1])['ok'], bad)
        self.assertEqual(0, self.state()['pin'])

    def test_locked(self):
        full = self.on()
        self.assertTrue(all(x in full for x in ('HttpOnly', 'SameSite=Strict', 'Secure')))
        cookie = full.split(';')[0]
        self.assertEqual((1, 2), (self.state()['pin'], self.state(Cookie=cookie)['pin']))
        for a in LOCKED:
            code, d, _ = self.ask(a, {})
            self.assertEqual(403, code, a)
            self.assertTrue(json.loads(d)['locked'])
        for a in READS:
            self.assertEqual(403, self.ask(a, post=False)[0], a)
            self.assertNotEqual(403, self.ask(a, post=False, Cookie=cookie)[0], a)
        for a in ('pause', 'next', 'volup', 'volset/20', 'station/1', 'song?k=1', 'mslog/x', 'podplay?p=x', 'dj/off'):
            self.assertNotEqual(403, self.ask(a)[0], a)
        for a in ('state', 'home', 'songs?q=a', 'albums', 'colours'):
            self.assertEqual(200, self.ask(a, post=False)[0], a)
        self.assertEqual(200, self.ask('schedadd?t=06:30&s=jazz', Cookie=cookie)[0])
        # another cookie, or the one of a browser that locked itself again
        self.assertEqual(403, self.ask('btscan', Cookie='hwpins=' + 'a' * 43)[0])
        self.ask('pinlock', {}, Cookie=cookie)
        self.assertEqual(403, self.ask('backupinfo', post=False, Cookie=cookie)[0])
        # the right PIN lets a browser in; a new PIN shuts every browser out
        code, d, c = self.ask('pin', {'pin': '4071'})
        c = c.split(';')[0]
        self.assertEqual(2, self.state(Cookie=c)['pin'])
        self.ask('pinset', {'pin': '1234'}, Cookie=c)
        self.assertEqual(1, self.state(Cookie=c)['pin'])

    def test_areas(self):
        c = self.on().split(';')[0]
        self.assertEqual(['volume', 'night', 'radio'], self.state()['pinopen'])
        self.assertEqual(403, self.ask('pinopen', {'open': ['fav']})[0])  # choosing always needs the PIN
        for bad in ({}, {'open': 'fav'}, {'open': None}):
            self.assertFalse(json.loads(self.ask('pinopen', bad, Cookie=c)[1])['ok'])
        self.ask('pinopen', {'open': ['fav', 'schedule', 'security', 'nonsense']}, Cookie=c)
        self.assertEqual(['fav', 'schedule'], self.state()['pinopen'])
        for a, code in (('fav', 200), ('schedadd?t=06:30&s=jazz', 200), ('volup', 403), ('night', 403), ('radio', 403), ('btscan', 403), ('pinset', 403), ('pause', 200)):
            self.assertEqual(code, self.ask(a, {})[0], a)
        self.assertEqual([200, 403, 403], [self.ask(a, post=False)[0] for a in ('schedule', 'backupinfo', 'job')])
        # night mode's times are in Sound, not in Schedules, and the button in the player is a third thing
        self.assertEqual([403, 403], [self.ask('night', post=False)[0], self.ask('nightset?gain=-6&freq=150')[0]])
        self.ask('pinopen', {'open': ['sound']}, Cookie=c)
        self.assertEqual([200, 200, 403, 403], [self.ask('night', post=False)[0], self.ask('nightset?gain=-6&freq=150')[0], self.ask('night')[0], self.ask('schedule', post=False)[0]])
        self.ask('pinopen', {'open': ['fav', 'schedule']}, Cookie=c)
        self.ask('pinopen', {'open': ['speakers']}, Cookie=c)
        self.assertEqual([200, 200, 403], [self.ask(a, post=False)[0] for a in ('bt', 'job', 'ports')])
        self.ask('pinopen', {'open': []}, Cookie=c)
        self.assertEqual([], self.state()['pinopen'])

    def test_every_action_has_its_place(self):
        """Each action the server knows is either for listening or in exactly one area."""
        src = open(SRC + '/radio-gui').read()
        post = src[src.index('    def do_POST'):src.index('CTX = ssl.SSLContext')]
        known = {a for t in re.findall(r"a == ('\w+')|a in \(([^)]*)\)|a\.startswith\(\(?([^)]*)\)", post) for a in re.findall(r"'([^']+)'", ''.join(t))}
        for name, rest in re.findall(r"re\.match\(r'(pod|live)\(([^)]*)\)", post):
            known |= {name + x + '?' for x in rest.split('|')}
        known |= set(re.findall(r"^    '(\w+)':", src[src.index('\nACTIONS = {'):src.index("PAGE = r'''")], re.M))
        known |= {'volset/20', 'rate/5'}
        self.assertGreater(len(known), 80)
        out = json.loads(self.box.python(f'''
import json, pinlock
print(json.dumps({{a: pinlock.needs('POST', '/api/' + a) for a in {sorted(known)!r}}}))
'''))
        self.assertEqual({'pinset', 'pinopen', 'password'}, {a for a, n in out.items() if n == []})
        self.assertEqual([], [a for a, n in out.items() if n and len(n) > 1])

    def test_programs(self):
        self.on()
        self.assertEqual(200, self.ask('backupinfo', post=False, X_Homewave_PIN='4071')[0])
        self.assertEqual(403, self.ask('backupinfo', post=False, X_Homewave_PIN='4072')[0])
        key = self.box.cfg + '/local-key'
        self.assertEqual(0o600, stat.S_IMODE(os.stat(key).st_mode))
        self.assertEqual(200, self.ask('backupinfo', post=False, X_Homewave_Key=open(key).read())[0])
        for bad in ('', 'x', 'é'.encode().decode('latin-1')):
            self.assertEqual(403, self.ask('backupinfo', post=False, X_Homewave_Key=bad)[0])

    def test_never_shown(self):
        c = self.on().split(';')[0]
        cfg = self.box.read('config.json')
        self.assertTrue(cfg['pin'].startswith('scrypt$'))
        self.assertNotIn('4071', cfg['pin'])
        self.assertEqual(0o600, stat.S_IMODE(os.stat(self.box.cfg + '/config.json').st_mode))
        for a in ('state', 'backup', 'colours'):
            d = self.ask(a, post=False, Cookie=c)[1]
            self.assertNotIn('scrypt', d)
        self.assertNotIn('4071', self.web.log())
        # forgotten: taken out of config.json, without a restart
        del cfg['pin']
        self.box.write('config.json', cfg)
        os.utime(self.box.cfg + '/config.json', (1, 1))
        self.assertEqual(0, self.state()['pin'])
        self.assertEqual(200, self.ask('backupinfo', post=False)[0])

    def test_wrong_tries(self):
        self.on()
        for i in range(5):
            self.assertEqual('Wrong PIN', json.loads(self.ask('pin', {'pin': '0000'})[1])['status'])
        self.assertIn('Too many wrong tries', self.ask('pin', {'pin': '4071'})[1])  # also the right one has to wait
        self.assertIn('Too many wrong tries', self.ask('fav', X_Homewave_PIN='4071')[1])

    def test_waits(self):
        out = self.box.python('''
import pinlock, time
pinlock.put('4071')
now = [1000.0]
pinlock.time = type('T', (), {'time': staticmethod(lambda: now[0])})
waits = []
for i in range(14):
    while pinlock.check('0000', '10.0.0.9').startswith('Too'):
        now[0] += 10
    waits.append(int(pinlock._wrong['pin']['10.0.0.9'][1] - now[0]) if pinlock._wrong['pin']['10.0.0.9'][1] else 0)
print(waits)
print(repr(pinlock.check('4071', '10.0.0.8')), repr(pinlock.check('4071', '::ffff:10.0.0.9'))[:9])
for i in range(200):
    pinlock.check('0000', f'10.1.0.{i}')
print(pinlock._wrong['pin'][''][0], repr(pinlock.check('4071', '10.0.0.8'))[:9])
''').split('\n')
        self.assertEqual([0, 0, 0, 0, 30, 60, 120, 240, 480, 960, 1920, 3600, 3600, 3600], json.loads(out[0]))
        self.assertEqual("'' 'Too many", out[1])
        self.assertEqual("50 'Too many", out[2])  # many addresses together wait too


if __name__ == '__main__':
    unittest.main()
