"""How answers travel: connections that stay open, compression, and a page that is sent only when it changed."""
import gzip, http.client, json, os, socket, ssl, time, unittest
from harness import Plex, Sandbox, WebPlayer, track


class Travel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plex = Plex([track(i, 'Ann', 'One', i, 1990) for i in range(1, 4)])
        cls.box = Sandbox(cls.plex.url, config={'plex_plays': False}, stations={f'station number {i}': ['genre:Jazz'] for i in range(30)})
        cls.web = WebPlayer(cls.box)
        cls.port = int(cls.web.url.rsplit(':', 1)[1])

    @classmethod
    def tearDownClass(cls):
        cls.web.close()
        cls.box.close()
        cls.plex.close()

    def open(self, tls=True):
        c = http.client.HTTPSConnection('127.0.0.1', self.port, timeout=10, context=ssl._create_unverified_context()) if tls else http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        self.addCleanup(c.close)
        return c

    def ask(self, c, how, path, body=None, **h):
        c.request(how, path, body, h)
        r = c.getresponse()
        return r, r.read()

    def test_one_connection_for_many_questions(self):
        for tls in (True, False):
            c = self.open(tls)
            c.connect()
            s = c.sock
            for path in ('/api/state', '/', '/api/home', '/api/state', '/api/nothing-here', '/api/state'):
                r, b = self.ask(c, 'GET', path)
                if r.status == 404:
                    c.connect()
                    s = c.sock
                    continue
                self.assertFalse(r.will_close, path)
                self.assertIs(c.sock, s, path)
            r, b = self.ask(c, 'POST', '/api/volup')  # a button has nothing to send along
            self.assertFalse(r.will_close)
            self.assertIn('status', json.loads(b))

    def test_a_closed_connection_is_announced(self):
        """Home Assistant keeps its connections: one that closes without a word breaks its next request."""
        self.web.post('pinset', {'pin': '4071'})
        try:
            for path, h in (('/api/fav', {}), ('/api/pincheck', {'X-Homewave-PIN': '0000'}), ('/api/nothing', {}), ('/api/state', {'Origin': 'https://elsewhere.example'})):
                c = self.open()
                for _ in range(3):
                    r, b = self.ask(c, 'POST', path, **h)
                    self.assertGreaterEqual(r.status, 403)
                    s = c.sock
                    if not r.will_close:
                        self.assertIsNotNone(s)
        finally:
            c = self.box.read('config.json')
            c['pin'] = ''
            self.box.write('config.json', c)

    def test_answers_are_not_held_back(self):
        c = self.open()
        self.ask(c, 'GET', '/api/colours')
        t = time.time()
        for _ in range(20):
            self.ask(c, 'GET', '/api/colours')
        self.assertLess(time.time() - t, .4)  # with 40 ms for each it would be .8

    def test_what_was_sent_along_is_never_taken_for_a_question(self):
        """A body that is not read must not be read as the next request."""
        inner = b'GET /api/albums HTTP/1.1\r\nHost: x\r\n\r\n'
        for path in ('/api/volup', '/api/nothing', '/api/mfadd'):
            s = ssl._create_unverified_context().wrap_socket(socket.create_connection(('127.0.0.1', self.port), 5))
            s.sendall(f'POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nContent-Length: {len(inner)}\r\n\r\n'.encode() + inner)
            got, t = b'', time.time()
            try:
                while (d := s.recv(65536)):
                    got += d
            except OSError:
                pass
            s.close()
            self.assertLess(time.time() - t, 4, path)  # closed at once, not after the idle time
            self.assertEqual(got.count(b'HTTP/1.1 '), 1, path)

    def test_compressed_when_it_helps(self):
        c = self.open()
        r, plain = self.ask(c, 'GET', '/api/state')
        self.assertIsNone(r.getheader('Content-Encoding'))
        r, z = self.ask(c, 'GET', '/api/state', **{'Accept-Encoding': 'gzip, deflate, br'})
        self.assertEqual(r.getheader('Content-Encoding'), 'gzip')
        self.assertLess(len(z) * 2, len(plain))
        self.assertEqual(json.loads(gzip.decompress(z))['stations'], json.loads(plain)['stations'])
        r, b = self.ask(c, 'GET', '/api/colours', **{'Accept-Encoding': 'gzip'})
        self.assertIsNone(r.getheader('Content-Encoding'))  # too small to be worth it

    def test_the_page_is_sent_once(self):
        c = self.open()
        r, z = self.ask(c, 'GET', '/', **{'Accept-Encoding': 'gzip'})
        tag, page = r.getheader('ETag'), gzip.decompress(z)
        self.assertIn(b'</html>', page[-60:])
        self.assertEqual(self.ask(c, 'GET', '/')[1], page)
        r, b = self.ask(c, 'GET', '/', **{'If-None-Match': tag})
        self.assertEqual((r.status, b, r.will_close), (304, b'', False))

    def test_old_ways_still_work(self):
        s = ssl._create_unverified_context().wrap_socket(socket.create_connection(('127.0.0.1', self.port), 5))
        s.sendall(b'GET /api/state HTTP/1.0\r\n\r\n')
        got = b''
        while (d := s.recv(65536)):  # it is closed at the end, as was always so
            got += d
        s.close()
        self.assertIn(b'"stations"', got)

    def test_stations_follow_a_change(self):
        n = len(json.loads(self.web.get('/api/state'))['stations'])
        d = self.box.read('stations.json')
        d['a new one'] = ['genre:Jazz']
        self.box.write('stations.json', d)
        open(self.box.cfg + '/station', 'w').write('a new one')
        st = json.loads(self.web.get('/api/state'))['stations']
        self.assertEqual(len(st), n + 1)
        self.assertEqual([x['k'] for x in st if x['cur']], ['a new one'])


if __name__ == '__main__':
    unittest.main()
