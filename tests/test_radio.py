"""Internet radio: finding and adding stations, and a live stream in the real player: titles, drops, stop and go."""
import fcntl, json, os, pty, re, select, shutil, signal, struct, subprocess, sys, termios, threading, time, unittest, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from harness import Plex, Sandbox, WebPlayer, track

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src/opt/homewave'))

MPV = '/usr/bin/mpv'
IDS = [f'{n}' * 8 + '-1111-2222-3333-444444444444' for n in range(1, 4)]


class Net:
    """The radio directory, and three stations that play a tone for ever and say what it is, as Icecast does."""

    def __init__(self, sound=b''):
        me = self
        self.up, self.title, self.asked, self.opened, self.sound, self.stop = True, 'Bea - Long Song', [], [], sound, False

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                if u.path.startswith('/json/'):
                    me.asked.append(self.path)
                    q = urllib.parse.parse_qs(u.query)
                    rows = [me.row(i) for i in range(3)]
                    if u.path.endswith('byuuid'):
                        rows = [r for r in rows if r['stationuuid'] in q['uuids'][0].split(',')]
                    elif 'byuuid' in u.path:
                        rows = [r for r in rows if r['stationuuid'] == u.path.split('/')[-1]]
                    elif q.get('name'):
                        rows = [r for r in rows if q['name'][0].lower() in r['name'].lower()]
                    elif q.get('tag'):
                        rows = [r for r in rows if q['tag'][0] in r['tags']]
                    body = json.dumps(rows).encode()
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                me.opened.append((time.time(), self.path))
                if not me.up:
                    return self.send_error(503)
                self.send_response(200)
                self.send_header('Content-Type', 'audio/mpeg')
                every, icy = 4000, self.headers.get('Icy-MetaData') == '1'
                if icy:
                    self.send_header('icy-metaint', str(every))
                self.end_headers()
                try:
                    at = 0
                    while me.up and not me.stop and me.sound:
                        part = (me.sound[at:] + me.sound)[:every]
                        at = (at + every) % len(me.sound)
                        self.wfile.write(part)
                        if icy:
                            t = f"StreamTitle='{me.title}';".encode()
                            t += b'\0' * (-len(t) % 16)
                            self.wfile.write(bytes([len(t) // 16]) + t)
                        time.sleep(.1)
                except OSError:
                    pass

        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.srv.daemon_threads = True
        self.url = 'http://127.0.0.1:%d' % self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def row(self, i):
        return {'stationuuid': IDS[i], 'name': ['\t*** FIP Jazz ***', 'KEXP 90.3', 'FIP Rock'][i], 'url': f'{self.url}/live/{i}', 'url_resolved': f'{self.url}/live/{i}?visit=1',
                'country': 'The United States Of America', 'countrycode': 'US', 'state': 'Ohio', 'homepage': ['https://www.fip.example/jazz', '', 'javascript:alert(1)'][i], 'codec': 'MP3', 'bitrate': 128, 'tags': 'jazz,fip' if i == 0 else 'rock', 'favicon': '', 'hls': 0, 'clickcount': [50, 900, 7][i]}

    def close(self):
        self.stop = True
        self.srv.shutdown()
        self.srv.server_close()


class Base(unittest.TestCase):
    sound = b''

    def setUp(self):
        self.plex = Plex([track(1, 'Abe', 'New', 1, 1999)])
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, config={'plex_plays': False})
        self.addCleanup(self.box.close)
        self.net = Net(self.sound)
        self.addCleanup(self.net.close)
        p = self.box.app + '/source_radio.py'  # the made-up directory, which is on this computer
        s = open(p).read()
        s = re.sub(r"DIRECTORY = \(.*\)", f"DIRECTORY = ('http://127.0.0.1:9/json', '{self.net.url}/json')", s)
        s = s.replace("_get(f'{base}/{path}?{urllib.parse.urlencode(args)}', 16 << 20)", "_get(f'{base}/{path}?{urllib.parse.urlencode(args)}', 16 << 20, home=True)")
        self.assertIn('home=True', s)
        open(p, 'w').write(s.replace(', False)', ', True)'))
        self.web = WebPlayer(self.box)
        self.addCleanup(self.web.close)

    def find(self, **q):
        return json.loads(self.web.get('/api/radiofind?' + urllib.parse.urlencode(q)))

    def state(self):
        return json.loads(self.web.get('/api/state'))


class Adding(Base):
    def test_found_by_name_and_genre(self):
        r = self.find(q='fip')
        self.assertEqual(['FIP Jazz', 'FIP Rock'], [x['name'] for x in r['rows']])
        self.assertEqual('United States \u00b7 MP3 128 kbps', r['rows'][0]['about'])
        self.assertFalse(r['rows'][0]['fol'] or r['more'])
        self.assertEqual(['FIP Jazz'], [x['name'] for x in self.find(q='jazz')['rows']])  # its name and its genre: once
        self.assertEqual(['KEXP 90.3', 'FIP Rock'], [x['name'] for x in self.find(c='us', g='Rock')['rows']])
        self.assertIn('countrycode=US', self.net.asked[-1])
        self.assertEqual(['FIP Rock'], [x['name'] for x in self.find(c='us', g='Rock', q='fip', p='Ohio')['rows']])
        self.assertEqual([], self.find(c='us', g='Rock', p='Texas')['rows'])
        self.find(g='Ska')
        for x in ('tag=ska&', 'tagExact=true'):
            self.assertIn(x, self.net.asked[-1] + '&')
        self.find(c='us', p='New York')
        for x in ('countrycode=US', 'state=New+York', 'stateExact=true'):
            self.assertIn(x, self.net.asked[-1] + '&')
        self.find(g='rock', p='New York')  # a place needs its country
        self.assertNotIn('state=', self.net.asked[-1])
        n = len(self.net.asked)
        self.assertEqual([], self.find(q=' ')['rows'])
        self.assertEqual(n, len(self.net.asked))  # nothing to look for: nothing is asked

    def test_search_in_another_order(self):
        names = lambda **q: [x['name'] for x in self.find(c='us', **q)['rows']]
        self.assertEqual(['FIP Jazz', 'FIP Rock', 'KEXP 90.3'], names(s='name'))
        n = len(self.net.asked)
        self.assertEqual(['KEXP 90.3', 'FIP Rock', 'FIP Jazz'], names(s='name~'))
        self.assertEqual(n, len(self.net.asked))  # the same answer turned round: nothing is asked
        self.assertEqual(['KEXP 90.3', 'FIP Jazz', 'FIP Rock'], names(s='quality'))  # all the same: the popular first
        self.assertEqual(['FIP Rock', 'KEXP 90.3'], names(g='Rock', s='name'))
        names(s='popular~')
        self.assertIn('reverse=false', self.net.asked[-1])
        self.assertEqual(900, next(x for x in self.find(q='kexp')['rows'])['clicks'])
        self.box.python("import source_radio as r; x = [{'name': n, 'bitrate': b, 'clicks': c} for n, b, c in (('!! B', 128, 1), ('a', 0, 9), ('\u00c9', 99999, 5), ('C', 320, 2))]\n"
                        "def o(k): r._ordered(x, k); return ''.join(y['name'][-1] for y in x)\n"
                        "assert (o('name'), o('quality'), o('quality~'), o('popular'), o('popular~')) == ('aBC\u00c9', 'CBa\u00c9', 'BCa\u00c9', 'a\u00c9CB', 'BC\u00c9a'), [o(k) for k in ('name', 'quality', 'quality~', 'popular', 'popular~')]")

    def test_followed_in_another_order(self):
        for i in IDS[:3]:
            self.web.post('livefollow?id=' + i)
        mine = lambda: [x['name'] for x in json.loads(self.web.get('/api/radios'))]
        self.assertEqual(('name', ['FIP Jazz', 'FIP Rock', 'KEXP 90.3']), (self.state()['radsort'], mine()))
        for by, want in (('name~', ['KEXP 90.3', 'FIP Rock', 'FIP Jazz']), ('popular', ['KEXP 90.3', 'FIP Jazz', 'FIP Rock']),
                         ('popular~', ['FIP Rock', 'FIP Jazz', 'KEXP 90.3']), ('country', ['FIP Jazz', 'FIP Rock', 'KEXP 90.3'])):
            self.assertIn('sorted by', self.web.post('radiosort?by=' + by)['status'])
            self.assertEqual((by, want), (self.state()['radsort'], mine()))
        n = len(self.net.asked)
        mine()
        self.assertEqual(n, len(self.net.asked))  # how popular they are is asked for once a day
        gid = self.box.python("import source_radio as r; print(next(g for g, s in r.stations().items() if s['name'] == 'FIP Rock'), end='')")
        self.box.python(f'import source_radio as r; r.played({gid!r})')
        self.web.post('radiosort?by=recent')
        self.assertEqual(['FIP Rock', 'FIP Jazz', 'KEXP 90.3'], mine())
        self.web.post('radiosort?by=../x')
        self.assertEqual('name', self.state()['radsort'])

    def test_menus_of_a_country(self):
        get = lambda c='': json.loads(self.web.get('/api/radiomenus?c=' + c))
        n = len(self.net.asked)
        self.assertIn('MPB', get()['genres'])
        self.assertEqual(n, len(self.net.asked))  # the whole list is here: nothing is asked
        self.assertEqual({'genres': ['Jazz', 'Rock'], 'places': []}, get('US'))  # one place is no choice
        n = len(self.net.asked)
        get('us')
        self.assertEqual(n, len(self.net.asked))  # kept for a day
        of = lambda t: json.loads(self.box.python(f'import radiogenres, json; print(json.dumps(sorted(radiogenres.of({t!r}))))'))
        self.assertEqual(['Forró', 'Hip-hop', 'MPB'], of('FORRO,hip-hop,Música Popular Brasileira,são paulo,98.5 FM,vagalume.fm'))
        self.assertEqual([], of('alaska,turku,world cup,norfolk'))

    def test_followed_is_not_in_a_group(self):
        n = len(self.state()['groups'])
        self.assertEqual('Following FIP Jazz', self.web.post('livefollow?id=' + IDS[0])['status'])
        s = self.state()
        self.assertEqual(n, len(s['groups']))
        x = next(x for x in s['stations'] if x['k'] == 'fip jazz')  # for the schedule and Home Assistant
        self.assertEqual(('FIP Jazz', False, True), (x['s'], x['e'], x['r']))
        self.assertFalse(any(x['r'] for x in s['stations'] if x['k'] != 'fip jazz'))
        self.assertIn('fip jazz', [k for k, _ in json.loads(self.web.get('/api/schedule'))['stations']])
        kept = self.box.read('sources.json')['radio']['settings']['stations']
        self.assertTrue(all('visit' not in v['url'] for v in kept.values()))  # its own address, which lasts

    def test_added_before_is_followed_and_leaves_its_group(self):
        self.web.post('livefollow?id=' + IDS[0])
        self.web.post('groupadd?n=Internet%20Radio')
        g = next(g['i'] for g in self.state()['groups'] if g['n'] == 'Internet Radio')
        d = self.box.read('sources.json')
        for v in d['radio']['settings']['stations'].values():
            v.pop('fol')  # as 2.3.2 kept one that was added and not followed
        self.box.write('sources.json', d)
        st = self.box.read('stations.json')
        st['my fip'] = st.pop('fip jazz')  # renamed by hand
        self.box.write('stations.json', st)
        self.box.write('config.json', dict(self.box.read('config.json'), st_groups={'my fip': g, 'jazz': 2}, schedule=[['12:00', 'my fip']]))
        self.web.post('livefollow?id=' + IDS[1])  # as at a start
        self.assertEqual({'FIP Jazz', 'KEXP 90.3'}, {x['name'] for x in json.loads(self.web.get('/api/radios'))})
        self.assertNotIn('Internet Radio', [g['n'] for g in self.state()['groups']])
        c = self.box.read('config.json')
        self.assertEqual(([['12:00', 'my fip']], {'jazz': 2}), (c['schedule'], c['st_groups']))
        self.assertIn('my fip', self.box.read('stations.json'))

    def test_not_a_station(self):
        self.assertIn('not there', self.web.post('livefollow?id=' + IDS[0][:-1] + '9')['status'])
        self.assertIn('not there', self.web.post('livefollow?id=../../x')['status'])

    def test_followed(self):
        mine = lambda: json.loads(self.web.get('/api/radios'))
        self.assertEqual([], mine())
        self.assertEqual('Following FIP Jazz', self.web.post('livefollow?id=' + IDS[0])['status'])
        self.assertEqual([(IDS[0], 'FIP Jazz')], [(x['id'], x['name']) for x in mine()])
        x = self.find(q='fip jazz')['rows'][0]
        self.assertTrue(x['fol'])
        self.assertEqual(['FIP Jazz'], [x['title'] for x in json.loads(self.web.get('/api/station?name='))['radios']])  # it can be mixed in
        self.web.post('liveplay?id=' + IDS[1])  # trying another does not forget it
        self.assertEqual(1, len(mine()))
        self.assertEqual('Stopped following FIP Jazz', self.web.post('liveunfollow?id=' + IDS[0])['status'])
        self.assertEqual([], mine())
        self.assertNotIn('fip jazz', self.box.read('stations.json'))
        self.assertEqual(['KEXP 90.3'], [v['name'] for v in self.box.read('sources.json')['radio']['settings']['stations'].values()])
        self.assertIn('not there', self.web.post('liveunfollow?id=' + IDS[0])['status'])
        self.assertIn('not there', self.web.post('livefollow?id=../x')['status'])

    def test_tried_then_followed(self):
        self.assertEqual('FIP Jazz', self.web.post('liveplay?id=' + IDS[0])['status'])
        self.assertEqual('_radio', open(self.box.cfg + '/station').read())
        self.assertNotIn('_radio', [x['k'] for x in self.state()['stations']])
        self.web.post('liveplay?id=' + IDS[1])
        self.assertEqual(1, len(self.box.read('sources.json')['radio']['settings']['stations']))  # only the last one tried
        self.web.post('livefollow?id=' + IDS[1])
        self.assertEqual('kexp 90.3', open(self.box.cfg + '/station').read().strip())  # it plays on as itself
        self.assertNotIn('_radio', self.box.read('stations.json'))
        self.web.post('liveunfollow?id=' + IDS[1])  # and also when it is not followed any more
        self.assertEqual('_radio', open(self.box.cfg + '/station').read().strip())
        self.assertEqual(['_radio'], [k for k, v in self.box.read('stations.json').items() if v[0].startswith('live:')])

    def test_backup_takes_them_along(self):
        self.web.post('livefollow?id=' + IDS[0])
        out = self.box.python('''
import backup, json, sources
d = backup.load(backup.text(backup.make()))
sources._change(lambda all_: all_.clear())
backup.restore(d)
import source_radio
print(json.dumps([s['name'] for s in source_radio.stations().values()]))
bad = backup.make(); bad['radio'] = {'x': {'url': 'file:///etc/passwd', 'name': 'x', 'uuid': 'y'}}
try:
    backup.load(backup.text(bad)); print('taken')
except ValueError as e:
    print(e)
''')
        self.assertIn('["FIP Jazz"]', out)
        self.assertIn('damaged', out)

    def test_what_is_on_air(self):
        out = self.box.python('''
import json, sources
print(json.dumps([sources.on_air(t) for t in ('Hall & Oates - Maneater', 'A-ha - Take On Me - Live', 'Morning Show', ' - ', 'https://x.y',
    'Blondie - text="Heart Of Glass" song_spot="M"', '', None, 'Advert: 123')]))''')
        self.assertEqual([['Hall & Oates', 'Maneater'], ['A-ha', 'Take On Me - Live'], ['', 'Morning Show'], ['', ''], ['', ''],
                          ['Blondie', 'Heart Of Glass'], ['', ''], ['', ''], ['', '']], json.loads(out))


@unittest.skipUnless(os.path.exists(MPV) and shutil.which('ffmpeg'), 'needs mpv and ffmpeg')
class Playing(Base):
    @classmethod
    def setUpClass(cls):
        cls.sound = subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=300:duration=20', '-b:a', '128k', '-f', 'mp3', '-'],
                                   capture_output=True, check=True).stdout

    def until(self, what, secs=20):
        end = time.time() + secs
        while time.time() < end:
            s = self.state()
            if what(s):
                return s
            time.sleep(.3)
        self.fail(f"waited for nothing: {json.dumps({k: s.get(k) for k in ('title', 'artist', 'live', 'paused', 'radio', 'error')})}")

    def play(self, station):
        open(self.box.cfg + '/station', 'w').write(station)
        self.box.stub('mpv', f'#!/bin/sh\nexec {MPV} --no-config --ao=null "$@"\n')
        open(self.box.cfg + '/listen', 'w').close()
        p = subprocess.Popen([sys.executable, self.box.app + '/radio.py'], env=self.box.env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, start_new_session=True)
        self.addCleanup(lambda: (os.killpg(p.pid, signal.SIGTERM), p.wait()))
        return p

    def test_live(self):
        self.web.post('livefollow?id=' + IDS[0])
        self.web.post('livefollow?id=' + IDS[1])
        p = self.play('fip jazz')
        on = lambda s: (s.get('live') or {}).get('on')
        s = self.until(lambda s: on(s) and s['title'] == 'Long Song')
        self.assertEqual(('Bea', None, None), (s['artist'], s['pos'], s['dur']))
        self.assertEqual(['FIP Jazz'], s['rows']['Album:'])
        self.assertFalse({'Previous:', 'Next up:'} & {k for k, v in s['rows'].items() if v and v != ['-']})  # not in a list, though Next works
        self.net.title = 'Cid - Other Song'
        self.until(lambda s: s['title'] == 'Other Song')
        for a in ('fwd10', 'seekto/5', 'shuffle', 'repeat'):  # nothing to wind through, shuffle or repeat
            self.assertTrue(self.web.post(a)['status'], a)
        # the station drops: it is opened again, less and less often, and says so meanwhile
        self.net.up, n = False, len(self.net.opened)
        self.until(lambda s: s.get('live') and s['live']['tries'] >= 3 and not s['live']['on'], 40)
        self.assertLess(len(self.net.opened) - n, 8)
        self.net.up = True
        self.until(on, 40)
        self.assertIsNone(p.poll())
        self.assertIsNone(self.state()['skipped'])  # no song was skipped
        # stopped for a while: it goes on with what is on air then, not with what was kept
        n = len(self.net.opened)
        self.web.post('pause')
        self.until(lambda s: s['paused'])
        time.sleep(1.5)
        self.web.post('pause')
        self.until(lambda s: on(s) and not s['paused'])
        self.assertGreater(len(self.net.opened), n)
        self.assertEqual('Station: KEXP 90.3', self.web.post('next')['status'])
        self.assertEqual('kexp 90.3', open(self.box.cfg + '/station').read().strip())

    def test_between_the_songs_of_a_station(self):
        top = os.path.realpath(self.box.dir) + '/Own'
        os.makedirs(top)
        for i in range(1, 7):
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'sine=440:duration={4 if i < 4 else 60}', '-metadata', f'title=Own {i}', f'{top}/{i}.mp3'], check=True)
        self.box.write('config.json', dict(self.box.read('config.json'), music_folders=[top]))
        self.web.post('livefollow?id=' + IDS[0])
        rid = json.loads(self.web.get('/api/station?name='))['radios'][0]['id']
        fold = 'folder:' + json.loads(self.web.get('/api/folders'))['rows'][0][0]
        save = lambda spec, **o: self.web.post('stsave', {'name': 'mixed', 'old': 'mixed' if 'mixed' in self.box.read('stations.json') else '', 'spec': spec, 'opts': o})
        self.assertEqual(1, save(['source:' + rid]).get('tracks'))  # only radio will do
        self.assertIn('not there', save([fold, 'source:radio~0123456789'])['status'])
        j = save([fold, 'source:' + rid], every=3, order='album')
        self.assertEqual(6, j.get('tracks'), j)
        self.assertEqual(3, self.box.read('station-opts.json')['mixed']['every'])
        self.assertEqual(6, len(self.box.read('cache/mixed.json')['files']))
        # everything in Plex as well: each song once, and a folder that goes away takes only its own songs along
        j = save(['*', fold, 'source:' + rid], every=3)
        self.assertEqual((7, True, 'tags'), (j.get('tracks'), *(json.loads(self.web.get('/api/station?name=mixed'))[k] for k in ('editable', 'kind'))), j)
        self.assertEqual(['*', fold, 'source:' + rid], self.box.read('stations.json')['mixed'])
        os.rename(top, top + '-away')
        j = save(['*', fold, 'source:' + rid], every=3)
        self.assertEqual(1, j.get('tracks'), j)
        self.assertIn('folders not found', j['warn'])
        os.rename(top + '-away', top)
        # not following the radio station any more leaves the mixed one whole
        self.web.post('liveunfollow?id=' + IDS[0])
        self.assertEqual(1, len(self.box.read('sources.json')['radio']['settings']['stations']))
        self.assertEqual([rid], [x['id'] for x in json.loads(self.web.get('/api/station?name=mixed'))['radios']])
        save([fold, 'source:' + rid], every=3, order='album')
        n = len(self.net.opened)
        p = self.play('mixed')
        self.until(lambda s: s['title'] == 'Own 3' and s['pos'])
        self.assertEqual(n, len(self.net.opened))  # not opened before its turn
        s = self.until(lambda s: (s.get('live') or {}).get('on') and s['title'] == 'Long Song', 40)
        self.assertEqual((True, ['FIP Jazz']), (s['live']['mix'], s['rows']['Album:']))
        self.assertIn('live', self.web.post('fwd10')['status'])
        time.sleep(8)
        self.assertTrue(self.state().get('live'))  # it plays on, until Next
        self.web.post('next')
        self.until(lambda s: s['title'] == 'Own 4' and not s.get('live'), 25)
        # no answer: the music goes on
        self.net.up = False
        for _ in range(3):
            self.web.post('next')
            time.sleep(1)
        self.until(lambda s: s['title'].startswith('Own') and s['pos'] and not s.get('live'), 40)
        self.assertIsNone(p.poll())

    def test_in_the_terminal(self):
        self.web.post('livefollow?id=' + IDS[0])
        self.play('fip jazz')
        self.until(lambda s: (s.get('live') or {}).get('on') and s['title'] == 'Long Song')
        m, t = pty.openpty()
        fcntl.ioctl(t, termios.TIOCSWINSZ, struct.pack('HHHH', 70, 110, 0, 0))
        p = subprocess.Popen([sys.executable, self.box.app + '/radio'], env=dict(self.box.env, TERM='xterm'), stdin=t, stdout=t, stderr=t,
                             start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(t)
        self.addCleanup(lambda: (p.kill(), p.wait(), os.close(m)))

        def keys(text='', secs=3):
            os.write(m, text.encode())
            end, buf = time.time() + secs, b''
            while time.time() < end:
                if select.select([m], [], [], .2)[0]:
                    buf += os.read(m, 65536)
            return re.sub(r'\x1b\[[?0-9;]*[A-Za-z]', '', buf.decode(errors='replace').rsplit('\x1b[H', 2)[-1]).replace('\r', '')

        def click(text, what):
            row = next(i for i, l in enumerate(text.split('\n')) if what in l)
            return keys(f"\x1b[<0;{text.split(chr(10))[row].index(what) + 2};{row + 1}M")
        self.assertEqual({'url': 'https://www.fip.example/jazz', 'name': 'fip.example'}, self.state()['site'])
        d = self.box.read('sources.json')  # a station that was added before its site was kept
        gid, st = next(iter(d['radio']['settings']['stations'].items()))
        self.assertEqual('https://www.fip.example/jazz', st.pop('site'))
        self.box.write('sources.json', d)
        self.until(lambda s: s.get('site'))
        self.assertIn('site', self.box.read('sources.json')['radio']['settings']['stations'][gid])
        for _ in range(20):  # what is typed before the first screen is there is thrown away
            if '[Home]' in keys('', 1):
                break
        s = keys('d')
        self.assertIn('https://www.fip.example/jazz', s)
        s = keys('d')  # closes the details; the player stays
        for _ in range(8):  # it is paused for a moment when the browser's output gets another sample rate
            s = s if '\u25cf Live' in s else keys('', 1)
        for x in ('Long Song', 'Bea', '\u25cf Live', '[Previous] [Stop] [Next]', 'FIP Jazz'):
            self.assertIn(x, s)
        self.assertNotIn('Similar songs]', s)
        s = keys('t')  # the other pages have what plays in a bar at the bottom
        self.assertNotIn('\u25cf Live', s)
        self.assertIn('[Previous] [Stop] [Next]', s)
        self.assertIn('Long Song  Bea', s)
        self.assertIn('\u25cf Live', click(s, 'Player]'))
        keys('/', .5)
        s = keys('kexp\n')
        s = click(s, 'in internet radio')
        self.assertIn('KEXP 90.3', s)
        s = click(s, 'Follow')
        self.assertIn('Following KEXP', s)
        self.assertIn('Stop following', s)
        self.assertNotIn('Add to your stations', s)
        self.assertLess(s.count('\u25cf Live'), 2)  # only on the player
        self.assertIn('kexp 90.3', self.box.read('stations.json'))


class Sites(unittest.TestCase):
    def test_only_real_websites_are_linked(self):
        import sources
        for good in ('https://www.nts.live/', 'http://radio.example.org:8080/a?b=c'):
            self.assertEqual(good, sources.web_address(good))
        self.assertEqual('http://www.kexp.org', sources.web_address(' www.kexp.org '))
        for bad in ('', None, 'javascript:alert(1)', 'data:text/html,x', 'http://localhost/', 'http://192.168.1.5/', 'http://server.lan/', 'https://me:pw@example.org/',
                    'https://example.org/"onclick=x', 'https://example.org/live.mp3', 'http://[bad', 'https://example.org/' + 'a' * 300):
            self.assertEqual('', sources.web_address(bad), bad)
        self.assertEqual({'url': 'http://kexp.org/', 'name': 'kexp.org'}, sources.site('/music/a.mp3', 'http://kexp.org/'))  # what the stream says
        self.assertIsNone(sources.site('/music/a.mp3', 'http://www.icecast.org/'))


class Places(unittest.TestCase):
    def test_small_canadian_places_show(self):
        import source_radio
        row = lambda p: ({'name': 'x'}, ['Rock'], p, 'a')
        was, source_radio._country = source_radio._country, lambda cc: [row(p) for p in ['Ontario'] * 3 + ['Nunavut', 'Ontaryo', '']]
        try:
            self.assertEqual(['Nunavut', 'Ontario'], source_radio.menus('CA')['places'])  # one station is enough, a misspelling is not
            self.assertEqual([], source_radio.menus('US')['places'])  # elsewhere it takes three
        finally:
            source_radio._country = was


if __name__ == '__main__':
    unittest.main()
