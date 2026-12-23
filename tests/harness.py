"""What the tests share: a private copy of the program, a made-up Plex server, and a throwaway home folder.

The program uses fixed places (/opt/homewave, /tmp/radio...). The copy points them into a temporary folder,
and stand-ins replace systemctl, pactl, bluetoothctl and the like, so a test never touches a Homewave that is
running on the same computer.
"""
import ast, glob, json, os, re, shutil, signal, socket, ssl, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import quoteattr

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src/opt/homewave')
STUBS = ('systemctl', 'pactl', 'bluetoothctl', 'avahi-publish', 'avahi-browse', 'mpv', 'sudo', 'pw-dump',
         'btmgmt', 'hciconfig', 'hcitool', 'parec', 'dpkg-query', 'journalctl')


def functions(*names, src=SRC):
    """These functions of the web page's program on their own, to run with exec."""
    with open(src + '/radio-gui', encoding='utf-8') as f:
        tree = ast.parse(f.read())
    return compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], []), 'radio-gui', 'exec')


def track(key, artist, album, n, year, genre='Jazz', by=''):
    return {'by': by, 'key': str(key), 'artist': artist, 'album': album, 'n': n, 'year': year, 'genre': genre,
            'file': f'/music/{artist}/{album}/{n:02d} song{key}.flac'}


class Plex:
    """Just enough of Plex for building stations: one music library, its genres, and playlists.

    A song's 'genre' is the one of its album. It has that one itself too, unless 'own' says another, or None. 'rating': 0 to 10."""

    def __init__(self, tracks, playlists=None, one_filter=False, port=0):
        self.tracks, self.playlists, self.deleted, self.extra = tracks, playlists or {}, [], {}  # extra: path -> answer
        self.one_filter = one_filter  # a Plex that looks at one genre filter only, whatever else it is asked
        self.sent = 0  # songs told, over all questions
        plex = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = plex.answer(self.path)
                self.send_response(200 if body is not None else 404)
                self.end_headers()
                self.wfile.write((body or '').encode())

            def do_DELETE(self):
                plex.deleted.append(urllib.parse.urlsplit(self.path).path)
                self.send_response(200)
                self.end_headers()

        self.srv = ThreadingHTTPServer(('127.0.0.1', port), H)
        self.url = 'http://127.0.0.1:%d' % self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def xml(self, tracks, qs=None):
        start = int((qs or {}).get('X-Plex-Container-Start', ['0'])[0])
        size = int((qs or {}).get('X-Plex-Container-Size', ['100000'])[0])
        part = tracks[start:start + size]
        self.sent += len(part)
        rows = ''.join(f'<Track ratingKey="{t["key"]}" title="song{t["key"]}" grandparentTitle={quoteattr(t["artist"])} '
                       f'parentTitle={quoteattr(t["album"])} parentIndex="1" index="{t["n"]}"' + (f' originalTitle={quoteattr(t["by"])}' if t.get('by') else '')
                       + (f' userRating="{t["rating"]}"' if t.get('rating') else '') + '>'
                       f'<Media><Part file={quoteattr(t["file"])}/></Media>' + ('<Genre/>' if self.own(t) else '') + '</Track>' for t in part)
        return f'<MediaContainer size="{len(part)}" totalSize="{len(tracks)}">{rows}</MediaContainer>'

    @staticmethod
    def own(t):
        return t.get('own', t['genre'])

    def artists(self):
        return list(enumerate(sorted({t['artist'] for t in self.tracks})))

    def albums(self):
        return list(enumerate(sorted({(t['artist'], t['album']) for t in self.tracks})))

    def answer(self, path):
        u = urllib.parse.urlsplit(path)
        qs = urllib.parse.parse_qs(u.query)
        if u.path in self.extra:
            return self.extra[u.path]
        m = re.fullmatch(r'/playlists/(\d+)/items', u.path)
        if m:
            by = {t['key']: t for t in self.tracks}
            return self.xml([by[str(k)] for k in self.playlists[m.group(1)]])
        genres = sorted({g for t in self.tracks for g in (t['genre'], self.own(t)) if g})
        if u.path == '/library/sections/1/genre':
            return '<MediaContainer>' + ''.join(f'<Directory title="{g}" key="{i}"/>' for i, g in enumerate(genres)) + '</MediaContainer>'
        styles = sorted({s for t in self.tracks for s in t.get('styles', ())})
        if u.path == '/library/sections/1/style':
            return '<MediaContainer>' + ''.join(f'<Directory title="{s}" key="{i}"/>' for i, s in enumerate(styles)) + '</MediaContainer>'
        if u.path == '/library/sections/1/mood':
            return '<MediaContainer/>'
        if u.path == '/library/sections':
            return '<MediaContainer><Directory key="1" type="artist" title="Music"/></MediaContainer>'
        if u.path == '/library/sections/1/all':
            one = lambda k: qs.get(k, [''])[0]
            has = lambda v: one('title').lower() in v.lower()
            if one('type') == '8':
                return '<MediaContainer>' + ''.join(f'<Directory ratingKey="ar-{i}" type="artist" title={quoteattr(a)}/>' for i, a in self.artists() if has(a)) + '</MediaContainer>'
            if one('type') == '9':
                return '<MediaContainer>' + ''.join(f'<Directory ratingKey="al-{i}" type="album" title={quoteattr(b)} parentTitle={quoteattr(a)}/>' for i, (a, b) in self.albums() if has(b)) + '</MediaContainer>'
            t = self.tracks
            for k, of in (('track.genre', self.own), ('album.genre', lambda x: x['genre'])):
                for q, inside in ((k, True), (k + '!', False)):
                    for v in qs.get(q, [])[:1 if self.one_filter else None]:
                        ask = {genres[int(i)] for i in v.split(',')}
                        t = [x for x in t if (of(x) in ask) == inside]
                if self.one_filter and k in qs:
                    break
            if 'track.userRating>>' in qs:  # more than
                t = [x for x in t if x.get('rating') and x['rating'] > float(one('track.userRating>>'))]
            for k, inside in (('album.style', True), ('album.style!', False)):
                for v in qs.get(k, []):
                    ask = {styles[int(i)] for i in v.split(',')}
                    t = [x for x in t if bool(ask & set(x.get('styles', ()))) == inside]
            if 'artist.id' in qs:
                t = [x for x in t if any(f'ar-{i}' in one('artist.id').split(',') and a == x['artist'] for i, a in self.artists())]
            if 'album.id' in qs:
                t = [x for x in t if any(f'al-{i}' in one('album.id').split(',') and ab == (x['artist'], x['album']) for i, ab in self.albums())]
            if 'track.originalTitle' in qs:
                t = [x for x in t if one('track.originalTitle').lower() in x['by'].lower()]
            return self.xml(t, qs)
        return None


class Sandbox:
    """A copy of the program and a home folder of its own, removed afterwards."""

    def __init__(self, plex_url='http://127.0.0.1:9', config=None, stations=None, opts=None, years=None):
        self.dir = tempfile.mkdtemp(prefix='homewave-test-')
        self.app, self.home, self.cfg = self.dir + '/app', self.dir + '/home', self.dir + '/home/Homewave'
        shutil.copytree(SRC, self.app)
        for root, _, names in os.walk(self.app):
            for n in names:
                p = os.path.join(root, n)
                try:
                    s = open(p, encoding='utf-8').read()
                except UnicodeDecodeError:
                    continue
                if s.startswith('#!'):
                    os.chmod(p, 0o755)  # as the package does
                open(p, 'w', encoding='utf-8').write(s.replace('/opt/homewave', self.app).replace('/tmp/radio', self.dir + '/radio')
                                                       .replace('/etc/ufw/', self.dir + '/etc-ufw/').replace('/sys/class/bluetooth', self.dir + '/bluetooth'))
        os.makedirs(self.cfg)
        os.makedirs(self.dir + '/bluetooth/hci0')  # an adapter; a test may take it away
        os.makedirs(self.dir + '/bin')
        for s in STUBS:
            open(f'{self.dir}/bin/{s}', 'w').write('#!/bin/sh\nexit 1\n')
            os.chmod(f'{self.dir}/bin/{s}', 0o755)
        self.env = dict(os.environ, HOME=self.home, PATH=self.dir + '/bin:' + os.environ['PATH'], PYTHONDONTWRITEBYTECODE='1',
                        RADIO_PLEXTV='http://127.0.0.1:9',  # never the real one
                        XDG_RUNTIME_DIR=self.dir + '/run', DBUS_SESSION_BUS_ADDRESS=f'unix:path={self.dir}/run/bus')  # nor the real services
        self.write('config.json', dict({'plex_url': plex_url, 'libraries': [
            {'type': 'section', 'id': '1', 'title': 'Music', 'role': 'grouped', 'paths': ['/music/']}]}, **(config or {})))
        self.write('stations.json', stations or {})
        self.write('station-opts.json', opts or {})
        self.write('years.json', years or {})
        open(self.cfg + '/token', 'w').write('test')
        open(self.cfg + '/station', 'w').write('')

    def write(self, name, data):
        json.dump(data, open(f'{self.cfg}/{name}', 'w'))

    def read(self, name):
        return json.load(open(f'{self.cfg}/{name}'))

    def stub(self, name, text):
        """Put a stand-in program of the test's own first on the PATH."""
        with open(f'{self.dir}/bin/{name}', 'w') as f:
            f.write(text)
        os.chmod(f'{self.dir}/bin/{name}', 0o755)

    def voice(self, hear=None, speak=None):
        """Voice control as if it were installed, with programs of the test's own in place of hear.py and speak.py."""
        self.python("""import voiceparts as v, os
os.makedirs(v.PARTS, exist_ok=True)
open(v.PARTS + '/.fits', 'w').write(v._mark())
with open(v.MODEL, 'wb') as f:
    f.truncate(v.MODEL_FROM[1])""")
        for n, text in (('hear.py', hear), ('speak.py', speak)):
            if text:
                open(f'{self.app}/{n}', 'w').write(text)

    def python(self, code):
        """Run a piece of Python with the copy's radiocfg at hand."""
        r = subprocess.run([sys.executable, '-c', f'import sys; sys.path.insert(0, {self.app!r})\n' + code],
                           env=self.env, capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        return r.stdout

    def build(self, station):
        """Build a station's track list, as the nightly refresh does, and return its files in order."""
        r = subprocess.run([sys.executable, self.app + '/radio.py'], capture_output=True, text=True, timeout=60,
                           env=dict(self.env, RADIO_STATION=station, RADIO_WARM='1', RADIO_FORCE='1'))
        if r.returncode:
            raise AssertionError(r.stdout + r.stderr)
        return self.read('cache/' + re.sub(r'[^a-z0-9]+', '-', station.lower()).strip('-') + '.json')['files']

    def close(self):
        # what still runs from here goes first: the page restarts itself after a second, and once the stand-ins are gone, that
        # would be the real one
        mine = ('HOME=' + self.home).encode()
        for _ in range(5):
            left = []
            for p in glob.glob('/proc/[0-9]*/environ'):
                try:
                    with open(p, 'rb') as f:
                        if mine in f.read().split(b'\0'):
                            left.append(int(p.split('/')[2]))
                            os.kill(left[-1], signal.SIGKILL)
                except OSError:
                    pass
            if not left:
                break
            time.sleep(0.02)
        shutil.rmtree(self.dir, ignore_errors=True)


class WebPlayer:
    """The web player of a Sandbox, running on a free port of this computer only."""

    def __init__(self, box, again=False):
        self.box = box
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        box.write('config.json', dict(box.read('config.json'), web={'host': '127.0.0.1', 'port': port}))
        os.makedirs(box.cfg + '/tls', exist_ok=again)
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=test',
                        '-keyout', box.cfg + '/tls/key.pem', '-out', box.cfg + '/tls/cert.pem'], check=True, capture_output=True)
        self.out = open(box.dir + '/log', 'w')
        self.proc = subprocess.Popen([sys.executable, '-u', box.app + '/radio-gui'], env=box.env, stdout=self.out,
                                     stderr=subprocess.STDOUT)
        self.url = f'https://127.0.0.1:{port}'
        for _ in range(100):
            try:
                self.get('/api/colours')
                return
            except urllib.error.HTTPError:  # it has a password
                return
            except OSError:
                time.sleep(0.1)
        self.close()
        raise AssertionError('the web player did not start: ' + self.log())

    def log(self):
        return open(self.box.dir + '/log').read()

    def get(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        return urllib.request.urlopen(urllib.request.Request(self.url + path, data=data), timeout=30,
                                      context=ssl._create_unverified_context()).read().decode()

    def post(self, action, body=None):
        return json.loads(self.get('/api/' + action, body or {}))

    def close(self):
        self.proc.kill()
        self.proc.wait()
        self.out.close()
