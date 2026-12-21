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


class Mixed(Base):
    """Stations and lists with songs from Plex and episodes of podcasts."""

    def setUp(self):
        self.songs = [track(n, 'Abe' if n < 5 else 'Bea', 'One' if n < 5 else 'Two', n, 1999) for n in range(1, 9)]
        self.plex = Plex(self.songs)
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, config={'plex_plays': False}, stations={'jazz': ['Jazz']})
        self.addCleanup(self.box.close)
        self.host = Host(self.box.dir)
        self.addCleanup(self.host.close)
        self.web = self.web_player()
        self.follow(self.web)
        self.show = 'podcasts~' + json.loads(self.web.get('/api/podcasts'))[0]['id']

    def save(self, spec, **opts):
        return self.web.post('stsave', {'old': 'jazz', 'name': 'jazz', 'spec': spec, 'opts': opts})

    def test_how_they_are_mixed(self):
        self.box.python("""
import sources
m = sources.mix
s = ['/a/1', '/a/2', '/a/3', '/b/1', '/b/2', '/b/3', '/b/4']
assert m(s, ['x', 'y', 'z'], 3) == ['/a/1', '/a/2', '/a/3', 'x', '/b/1', '/b/2', '/b/3', 'y', '/b/4'], m(s, ['x', 'y', 'z'], 3)
assert m(s, ['x', 'y'], 2, True) == ['/a/1', '/a/2', '/a/3', 'x', '/b/1', '/b/2', '/b/3', '/b/4', 'y'], m(s, ['x', 'y'], 2, True)
assert m(s[:2], ['x', 'y'], 10) == ['/a/1', '/a/2', 'x'] and m([], ['x', 'y'], 3) == ['x', 'y'] and m(s, [], 3) == s
import itertools
assert list(sources.breaks(['x', 'y'], [])) == ['x', 'y']
assert list(itertools.islice(sources.breaks(['x'], ['r', 'q']), 5)) == ['x', 'r', 'q', 'r', 'q']
assert m(s, sources.breaks([], ['r']), 3) == ['/a/1', '/a/2', '/a/3', 'r', '/b/1', '/b/2', '/b/3', 'r', '/b/4']
assert sources.list_path('hw-0123456789ab') and not sources.list_path('hw-../../config') and not sources.list_path('77')
""")

    def test_station_with_songs_and_episodes(self):
        r = self.save(['Jazz', 'source:' + self.show], every=3)
        self.assertEqual((r['tracks'], r.get('warn')), (10, ''))  # 8 songs, 2 of the 3 episodes fit
        self.assertEqual(self.box.read('stations.json')['jazz'], ['Jazz', 'source:' + self.show])
        self.assertEqual(self.box.read('station-opts.json')['jazz']['every'], 3)
        self.assertEqual(len(self.box.read('cache/jazz.json')['files']), 8)  # new episodes are looked up at every start
        d = json.loads(self.web.get('/api/station?name=jazz'))
        self.assertEqual((d['editable'], [x['title'] for x in d['shows']], d['opts']['every']), (True, ['Tall Tales'], 3))

    def test_only_podcasts_and_one_heard(self):
        self.assertEqual(self.save(['source:' + self.show])['tracks'], 3)
        gid = self.show.split('~')[1]
        p = json.loads(self.web.get('/api/podcast?id=' + gid))['episodes'][0]['p']
        self.web.post('podmark?v=1&p=' + urllib.parse.quote(p, safe=''))
        self.assertEqual(self.save(['source:' + self.show])['tracks'], 2)

    def test_podcast_not_followed_any_more(self):
        self.save(['Jazz', 'source:' + self.show])
        self.web.post('podunfollow?id=' + self.show.split('~')[1])
        r = self.save(['Jazz', 'source:' + self.show])
        self.assertEqual(r['tracks'], 8)
        self.assertIn('not followed any more', r['warn'])

    def test_a_list_kept_by_homewave(self):
        i = self.box.python("import sources\nprint(sources.list_keep(['/x/b.flac', 'homewave://podcasts/a/b', '/x/a.flac'], {'/x/a.flac': 'A'}, {}))").strip()
        st = self.box.read('stations.json')
        self.box.write('stations.json', dict(st, mine=['ordered:' + i]))
        f = f'{self.box.cfg}/lists/{i}.json'
        self.assertEqual(self.web.post('stcopy', {'name': 'mine'})['name'], 'mine (copy)')
        self.web.post('stdel', {'name': 'mine'})
        self.assertTrue(os.path.exists(f))  # the copy still plays from it
        self.web.post('stdel', {'name': 'mine (copy)'})
        self.assertFalse(os.path.exists(f))
        self.assertEqual(self.plex.deleted, [])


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
        self.box.write('recent.json', [{'path': eps[1], 'title': 'x', 'ts': 9}])  # Recently played on Home has episodes too
        r = json.loads(web.get('/api/home'))['recent']
        self.assertEqual([('Tall Tales - Part 2 & more', 'podplay?p=' + urllib.parse.quote(eps[1], safe=''))], [(x['t'], x['act']) for x in r])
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
            # put episodes in the queue, then keep the queue as a station, in its order
            q = lambda p, more='': web.post('podqueue?p=' + urllib.parse.quote(p, safe='') + more)['status']
            self.assertEqual(q(eps[0]), 'Plays next: Part 3 & more')
            self.assertEqual(q(eps[1], '&end=1'), 'Added to the queue: Part 2 & more')
            files = [x['filename'] for x in ask('get_property', 'playlist')]
            at = ask('get_property', 'playlist-pos')
            self.assertEqual((files[at], files[at + 1], files[-1]), (eps[2], eps[0], eps[1]))
            self.assertIn('Saved My List as a station', web.post('listsave?n=my%20list')['status'])
            entry = self.box.read('stations.json')['my list'][0]
            self.assertEqual(self.box.read(f"lists/{entry.split(':')[1]}.json")['files'], files)
            self.assertEqual(web.post('stopts', {'name': 'my list', 'opts': {}})['tracks'], len(files))
        finally:
            os.killpg(p.pid, 15)
            out = p.communicate(timeout=20)[0]
        self.assertNotIn('Traceback', out)


if __name__ == '__main__':
    unittest.main()
