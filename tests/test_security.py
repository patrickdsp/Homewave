"""Other websites cannot use the web player through a browser on the network; its own page and programs can."""
import http.client, os, ssl, unittest
from harness import Sandbox, WebPlayer


class OtherSites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = Sandbox(config={'plex_plays': False})
        # a network whose name server calls this server "Music.home.example", and notes each time it is asked
        os.makedirs(cls.box.dir + '/network')
        with open(cls.box.dir + '/network/sitecustomize.py', 'w') as f:
            f.write("import socket\ndef ask(a):\n    open(%r, 'a').write(a + '\\n')\n    if a != '127.0.0.1':\n        raise socket.herror(1, 'Unknown host')\n"
                    "    return 'Music.home.example.', ['radio.home.example'], [a]\nsocket.gethostbyaddr = ask\n" % (cls.box.dir + '/asked'))
        cls.box.env['PYTHONPATH'] = cls.box.dir + '/network'
        cls.web = WebPlayer(cls.box)
        c = cls.box.read('config.json')
        c['web']['names'] = ['radio.example.com']
        cls.box.write('config.json', c)
        cls.port = cls.web.url.rsplit(':', 1)[1]

    @classmethod
    def tearDownClass(cls):
        cls.web.close()
        cls.box.close()

    def ask(self, method, host, tls=True, **headers):
        c = http.client.HTTPSConnection('127.0.0.1', self.port, timeout=20, context=ssl._create_unverified_context()) if tls \
            else http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        c.putrequest(method, '/api/mslog/test' if method == 'POST' else '/api/colours', skip_host=True)
        if host:
            c.putheader('Host', host)
        for k, v in headers.items():
            c.putheader(k.replace('_', '-'), v)
        c.endheaders()
        r = c.getresponse().status
        c.close()
        return r

    def test_own_page(self):
        h = 'plex.local:7682'
        self.assertEqual(self.ask('POST', h, Origin='https://' + h, Sec_Fetch_Site='same-origin'), 200)
        self.assertEqual(self.ask('POST', h, tls=False, Origin='http://' + h), 200)
        self.assertEqual(self.ask('POST', h, Origin='https://' + h), 200)  # a browser without Sec-Fetch-Site

    def test_programs(self):
        self.assertEqual(self.ask('POST', '10.0.0.5:7682', tls=False), 200)  # Home Assistant
        self.assertEqual(self.ask('POST', '127.0.0.1:7682'), 200)            # the homewave command
        self.assertEqual(self.ask('POST', None, tls=False), 200)

    def test_behind_a_proxy(self):
        # the proxy may pass on its own name for the server; the browser still says it is the same site
        self.assertEqual(self.ask('POST', '10.0.0.5:7682', Origin='https://radio.example.com', Sec_Fetch_Site='same-origin'), 200)
        self.assertEqual(self.ask('GET', 'radio.example.com', tls=False), 200)

    def test_other_websites(self):
        h = '10.0.0.5:7682'
        for tls in (True, False):
            self.assertEqual(self.ask('POST', h, tls, Origin='https://evil.example'), 403)
            self.assertEqual(self.ask('POST', h, tls, Origin='null'), 403)
            self.assertEqual(self.ask('POST', h, tls, Origin='http://10.0.0.5:32400'), 403)  # another app on the server
        self.assertEqual(self.ask('POST', h, Origin='https://' + h, Sec_Fetch_Site='cross-site'), 403)
        self.assertEqual(self.ask('POST', h, Origin='https://' + h, Sec_Fetch_Site='same-site'), 403)

    def test_a_website_pointing_its_name_here(self):
        for method in ('GET', 'POST'):
            self.assertEqual(self.ask(method, 'evil.example:7682', tls=False, Origin='http://evil.example:7682'), 403)
        self.assertEqual(self.ask('GET', '10.0.0.5.evil.example', tls=False), 403)

    def test_names_on_a_home_network(self):
        for h in ('plex', 'plex:7682', 'plex.local', 'PLEX.lan:7682', 'plex.fritz.box', '[fd00::5]:7682', '192.168.1.9', 'localhost:7682'):
            self.assertEqual(self.ask('GET', h, tls=False), 200, h)

    def test_what_the_network_calls_this_server(self):
        asked = self.box.dir + '/asked'
        open(asked, 'w').close()
        for h in ('music.home.example:7682', 'Music.Home.Example', 'radio.home.example:7682', 'music.home.example.') * 3:
            self.assertEqual(self.ask('GET', h, tls=False), 200, h)
        self.assertEqual(self.ask('POST', 'music.home.example:7682', tls=False, Origin='http://music.home.example:7682'), 200)
        for h in ('other.home.example', 'home.example', 'xmusic.home.example', 'music.home.example.evil.example'):
            self.assertEqual(self.ask('GET', h, tls=False), 403, h)
        self.assertIn(open(asked).read(), ('', '127.0.0.1\n'))  # asked once at most, not with every request


if __name__ == '__main__':
    unittest.main()
