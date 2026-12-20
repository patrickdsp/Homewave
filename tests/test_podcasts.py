"""Podcasts: following a feed, what is kept of it, places, and playing an episode in the real player."""
import json, os, re, shutil, socket, subprocess, sys, threading, time, unittest, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from harness import Plex, Sandbox, WebPlayer, track

MPV = '/usr/bin/mpv'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 40
ITEM = '''<item><title>Part {n} &amp; more</title><guid>g{n}</guid><pubDate>{day:02d} Dec 2026 08:00:00 GMT</pubDate>
<itunes:duration>{dur}</itunes:duration><description>&lt;p&gt;About &lt;b&gt;part {n}&lt;/b&gt;&lt;script&gt;x&lt;/script&gt;&lt;/p&gt;</description>
<enclosure url="{url}/{n}.mp3" type="audio/mpeg" length="1"/></item>'''
FEED = '''<?xml version="1.0"?><rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><title>Tall Tales</title>
<itunes:author>Ann</itunes:author><itunes:type>{kind}</itunes:type><itunes:image href="{url}/art.png"/>{items}
<item><title>Only words</title><guid>w</guid></item></channel></rss>'''


class Host:
    """A podcast's server, with three episodes; its files can be asked for in parts, as a player does."""

    def __init__(self, folder):
        me = self
        self.kind, self.count, self.up, self.asked = 'episodic', 3, True, []

        class H(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def do_GET(self):
                me.asked.append(self.path)
                f = f'{folder}/pod{self.path}'
                body = None
                if self.path == '/feed' and me.up:
                    body = FEED.format(kind=me.kind, url=me.url, items=''.join(
                        ITEM.format(n=n, day=n, dur='0:02:0%d' % n, url=me.url) for n in range(1, me.count + 1))).encode()
                elif self.path == '/art.png':
                    body = PNG
                elif self.path == '/page':
                    body = b'<html><body>hello</body></html>'
                elif os.path.exists(f):
                    body = open(f, 'rb').read()
                if self.path == '/away':
                    self.send_response(302)
                    self.send_header('Location', 'http://10.0.0.1/feed')
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                r = re.match(r'bytes=(\d+)-(\d*)', self.headers.get('Range') or '') if body else None
                a, b = (int(r.group(1)), int(r.group(2) or len(body) - 1)) if r else (0, len(body or b'') - 1)
                self.send_response(206 if r else 200 if body is not None else 404)
                self.send_header('Accept-Ranges', 'bytes')
                if r:
                    self.send_header('Content-Range', f'bytes {a}-{b}/{len(body)}')
                self.send_header('Content-Length', str(b - a + 1))
                self.end_headers()
                try:
                    self.wfile.write((body or b'')[a:b + 1])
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
        self.host = Host(self.box.dir)
        self.addCleanup(self.host.close)

    def web_player(self):
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        return web

    def follow(self, web):
        return web.post('podfollow?u=' + urllib.parse.quote(self.host.url + '/feed', safe=''))['status']


class Podcasts(Base):
    def test_follow_list_and_stop(self):
        web = self.web_player()
        self.assertEqual(json.loads(web.get('/api/podcasts')), [])
        self.assertEqual(self.follow(web), 'Following Tall Tales')
        self.assertEqual(self.follow(web), 'Following Tall Tales')  # twice is once
        mine = json.loads(web.get('/api/podcasts'))
        self.assertEqual([(x['title'], x['author'], x['n']) for x in mine], [('Tall Tales', 'Ann', 3)])
        s = json.loads(web.get('/api/podcast?id=' + mine[0]['id']))
        self.assertEqual([(e['t'], e['dur'], e['about']) for e in s['episodes']],
                         [(f'Part {n} & more', 120 + n, f'About part {n} x') for n in (3, 2, 1)])  # newest first, no markup
        src = [x for x in json.loads(web.get('/api/sources'))['sources'] if x['kind'] == 'podcasts']
        self.assertEqual([(x['state'], x['count']) for x in src], [('connected', '1 podcast')])
        self.assertEqual(web.post('podunfollow?id=' + mine[0]['id'])['status'], 'No longer following Tall Tales')
        self.assertEqual(json.loads(web.get('/api/podcasts')), [])
        self.assertEqual([f for f in os.listdir(self.box.cfg + '/cache/podcasts')], [])

    def test_serial_is_told_from_the_start(self):
        self.host.kind = 'serial'
        web = self.web_player()
        self.follow(web)
        gid = json.loads(web.get('/api/podcasts'))[0]['id']
        self.assertEqual([e['t'][:6] for e in json.loads(web.get('/api/podcast?id=' + gid))['episodes']], ['Part 1', 'Part 2', 'Part 3'])

    def test_what_is_not_a_podcast(self):
        web = self.web_player()
        for u, say in (('/page', 'not a podcast feed'), ('/none', 'did not work')):
            self.assertIn(say, web.post('podfollow?u=' + urllib.parse.quote(self.host.url + u, safe=''))['status'])
        self.assertEqual(web.post('podfollow?u=file%3A%2F%2F%2Fetc%2Fpasswd')['status'], 'Not a web address')
        self.assertEqual(json.loads(web.get('/api/podcasts')), [])

    def test_a_feed_from_outside_cannot_point_into_the_home(self):
        self.box.python('''
import source_podcasts as p
for link, home, ok in (('http://127.0.0.1/x', False, False), ('http://10.1.2.3/x', False, False), ('http://127.0.0.1/x', True, True),
                       ('ftp://example.org/x', True, False), ('http://[::1]/x', False, False)):
    try:
        p._checked(link, home); got = True
    except ValueError:
        got = False
    assert got == ok, (link, home)
try:
    p._Redirects(False).redirect_request(None, None, 302, '', {}, 'http://192.168.1.1/'); assert False
except ValueError:
    pass
''')

    def test_feed_away_shows_the_last_list(self):
        web = self.web_player()
        self.follow(web)
        gid = json.loads(web.get('/api/podcasts'))[0]['id']
        f = f'{self.box.cfg}/cache/podcasts/{gid}.json'
        d = json.load(open(f))
        json.dump(dict(d, read=0), open(f, 'w'))
        self.host.up = False
        self.assertEqual(len(json.loads(web.get('/api/podcast?id=' + gid))['episodes']), 3)

    def test_places_and_the_home_page(self):
        web = self.web_player()
        self.follow(web)
        gid = json.loads(web.get('/api/podcasts'))[0]['id']
        eps = [e['p'] for e in json.loads(web.get('/api/podcast?id=' + gid))['episodes']]
        self.box.python(f'import sources\nsources.place({eps[0]!r}, 118, 123)\nsources.place({eps[1]!r}, 60, 122)\n'
                        f'assert sources.start_at({eps[1]!r}) == 57 and sources.start_at({eps[0]!r}) == 0')
        s = json.loads(web.get('/api/podcast?id=' + gid))['episodes']
        self.assertEqual([(e['pos'], e['done']) for e in s], [(0, True), (60, False), (0, False)])
        go = json.loads(web.get('/api/home'))['go']
        self.assertEqual([(x['title'], x['sub'], x['left']) for x in go], [('Part 2 & more', 'Tall Tales', 62)])
        web.post('homehide?k=' + urllib.parse.quote(eps[1], safe=''))
        self.assertEqual(json.loads(web.get('/api/home'))['go'], [])
        web.post('podmark?v=0&p=' + urllib.parse.quote(eps[0], safe=''))
        self.assertFalse(json.loads(web.get('/api/podcast?id=' + gid))['episodes'][0]['done'])


@unittest.skipUnless(os.path.exists(MPV) and shutil.which('ffmpeg'), 'needs mpv and ffmpeg')
class Playing(Base):
    def test_an_episode_from_its_place_then_the_next(self):
        d = self.box.dir
        os.makedirs(d + '/pod')
        for n in (1, 2, 3):
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', f'sine=frequency={n}00:duration=100', f'{d}/pod/{n}.mp3'], check=True)
        web = self.web_player()
        self.follow(web)
        gid = json.loads(web.get('/api/podcasts'))[0]['id']
        eps = [e['p'] for e in json.loads(web.get('/api/podcast?id=' + gid))['episodes']]
        self.box.python(f'import sources\nsources.place({eps[1]!r}, 70, 100)')
        self.assertEqual(web.post('podplay?p=' + urllib.parse.quote(eps[1], safe=''))['status'], 'Tall Tales - Part 2 & more')
        self.assertEqual(self.box.read('stations.json')['_podcasts'], ['book'])
        self.box.stub('mpv', f'#!/bin/sh\nexec {MPV} --no-config --ao=null "$@"\n')
        open(self.box.cfg + '/listen', 'w').close()  # the sound output that needs no speaker
        p = subprocess.Popen([sys.executable, self.box.app + '/radio.py'], env=self.box.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)

        def ask(*cmd):
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(3)
            s.connect(d + '/radio-mpv.sock')
            s.sendall(json.dumps({'command': list(cmd), 'request_id': 5}).encode() + b'\n')
            buf = b''
            while True:
                buf += s.recv(65536)
                for l in buf.split(b'\n')[:-1]:
                    if json.loads(l).get('request_id') == 5:
                        s.close()
                        return json.loads(l).get('data')

        def wait(path):
            for _ in range(80):
                time.sleep(0.25)
                try:
                    if ask('get_property', 'path') == path and ask('get_property', 'time-pos') is not None:
                        return ask('get_property', 'time-pos')
                except OSError:
                    pass
            self.fail('not playing ' + path)
        try:
            at = wait(eps[1])
            self.assertTrue(66.5 < at < 72, at)
            st = json.loads(web.get('/api/state'))
            self.assertEqual((st['title'], st['artist'], st['src'], st['plabel'], st['show']), ('Part 2 & more', 'Tall Tales', 'Podcasts', 'Tall Tales', gid))
            self.assertTrue(st['art'].startswith('/api/srcart?p='))
            time.sleep(6)
            self.assertGreater(self.box.read('places.json')[eps[1]]['pos'], 69)  # kept while playing
            ask('playlist-next')
            self.assertLess(wait(eps[2]), 5)
        finally:
            os.killpg(p.pid, 15)
            out = p.communicate(timeout=20)[0]
        self.assertNotIn('Traceback', out)


if __name__ == '__main__':
    unittest.main()
