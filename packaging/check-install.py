#!/usr/bin/env python3
"""Installs Homewave on a clean system as someone new does it: the one line from the README, then Enter at every question.
Then it makes two stations, listens to the radio, restarts the system and listens again, updates Homewave, and removes it.

Needs docker, and the packages in dist/. From the repository folder:

  python3 packaging/check-install.py debian:13                  nothing there before
  python3 packaging/check-install.py debian:13 older/           with the packages of an older version in older/: that one is
                                                                installed and set up first, and then updated

Two containers share one network. In the first, a stand-in for everything outside the server: Plex at localhost:32400 with
some songs, each a tone of its own, and at localhost:8000 the release on GitHub and the sign-in at plex.tv. The second is the
clean system.
"""
import array, fcntl, functools, glob, json, math, os, pty, re, select, shutil, ssl, struct, subprocess, sys, tempfile, termios, threading, time
import urllib.request, wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORLD, CLEAN = 'homewave-world', 'homewave-clean'
USER, UID, PASSWORD = 'someone', 1234, 'only-for-this-test'  # some systems have a user 1000 already
OUTSIDE = 'http://localhost:8000'
SONGS = range(1, 81)
SECONDS = 20
tone = lambda song: 200 + 10 * song  # Hz

# What every server has: something that starts it, a way to log in, sudo, curl
CLEAN_SYSTEM = f'''FROM IMAGE
RUN rm -f /usr/sbin/policy-rc.d /etc/dpkg/dpkg.cfg.d/excludes /etc/dpkg/dpkg.cfg.d/docker* \\
 && apt-get -qq update && DEBIAN_FRONTEND=noninteractive apt-get -qq install -y --no-install-recommends systemd-sysv libpam-systemd sudo curl ca-certificates >/dev/null \\
 && rm -rf /var/lib/apt/lists/* && useradd -m -u {UID} -s /bin/bash -G sudo {USER} && echo {USER}:{PASSWORD} | chpasswd \\
 && echo 'export HOMEWAVE_REPO={OUTSIDE} RADIO_PLEXTV={OUTSIDE}' >> /home/{USER}/.profile EXTRA
CMD ["/sbin/init"]
'''


def sh(*cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, **kw)


def say(what):
    print(f'\n==> {what}', flush=True)


def check(ok, what, more=''):
    if not ok:
        raise SystemExit(f'NOT RIGHT: {what}\n{more}')
    print('ok  ' + what, flush=True)


# ---------------------------------------------------------------- outside the server

def world():
    """Runs in the first container."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    sys.path.insert(0, ROOT + '/tests')
    from harness import Plex, track
    songs = []
    for i in SONGS:
        t = track(i, f'Artist {i % 5}', f'Album {i % 10}', i, *((1970 + i % 10, 'Jazz') if i % 2 else (1990 + i % 10, 'Reggae')))
        os.makedirs(os.path.dirname(t['file']), exist_ok=True)
        rate = 48000 if i % 4 > 1 else 44100
        second = array.array('h', (int(9000 * math.sin(2 * math.pi * tone(i) * n / rate)) for n in range(rate))).tobytes()
        with wave.open('/tmp/song.wav', 'wb') as w:
            w.setparams((1, 2, rate, 0, 'NONE', ''))
            w.writeframes(second * SECONDS)
        tags = [x for k, v in (('TITLE', f'song{i}'), ('ARTIST', t['artist']), ('ALBUM', t['album']), ('DATE', t['year']), ('GENRE', t['genre'])) for x in ('-T', f'{k}={v}')]
        sh('flac', '--silent', '-f', *tags, '-o', t['file'], '/tmp/song.wav')
        songs.append(t)
    plex = Plex(songs, port=32400)
    plex.extra['/library/sections'] = ('<MediaContainer><Directory key="1" type="artist" title="Music"><Location path="/music"/></Directory>'
                                       '</MediaContainer>')

    class H(BaseHTTPRequestHandler):
        def out(self, code, body=b'', **headers):
            self.send_response(code)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def do_GET(self):
            p = self.path.split('?')[0]
            m = re.fullmatch(r'/releases/download/v([\d.]+)/([\w.+~-]+)', p)
            f = f'/work/{m[1]}/{m[2]}' if m else ROOT + '/docs/install.sh' if p == '/install.sh' else ''
            if p == '/releases/latest':
                self.out(302, Location=f"{OUTSIDE}/releases/tag/v{open('/work/latest').read()}")
            elif p.startswith('/releases/tag/'):
                self.out(200)
            elif p == '/api/v2/pins/7':
                self.out(200, b'{"authToken": "a-token"}')
            elif os.path.isfile(f):
                self.out(200, open(f, 'rb').read())
            else:
                self.out(404)
        do_HEAD = do_GET

        def do_POST(self):
            self.rfile.read(int(self.headers.get('Content-Length') or 0))
            self.out(*(201, b'{"id": 7, "code": "a-code"}') if self.path == '/api/v2/pins' else (404,))
    print('ready', flush=True)
    ThreadingHTTPServer(('', 8000), H).serve_forever()


# ---------------------------------------------------------------- on the clean system

def listen(airplay2, new):
    """Runs on the clean system as its user: do all parts run, and is the song on the page the one that is heard?"""
    ctx = ssl._create_unverified_context()

    def ask(path, post=None, timeout=30):
        return urllib.request.urlopen(urllib.request.Request('https://localhost:7682' + path, data=None if post is None else json.dumps(post).encode()),
                                      timeout=timeout, context=ctx)
    page, end = None, time.time() + 60
    while page is None:
        try:
            page = ask('/').read().decode()
        except OSError as e:
            check(time.time() < end, 'the web player answers', e)
            time.sleep(.5)
    check('</html>' in page, 'the web player is there')
    state = lambda: json.load(ask('/api/state'))
    do = lambda what: json.load(ask('/api/' + what, {}))['status']

    t = time.time()
    d = json.load(ask('/api/bt'))
    check(time.time() - t < 3 and d['adapter'] is False, f'the list of speakers comes at once without a Bluetooth adapter ({time.time() - t:.1f} s)')
    if new:
        check(not state()['stations'], 'there are no stations')
        for a in ('radio', 'listenon?id=check'):
            check('No stations yet' in do(a), 'Play says so')
        for name, genre in (('Morning', 'Jazz'), ('Evening', 'Reggae')):  # on the Stations page
            made = json.load(ask('/api/stsave', {'name': name, 'spec': [genre], 'opts': {}, 'grp': 2}))
            check(made.get('tracks') == len(SONGS) // 2, 'a new station: ' + made['status'])
    stations = {s['k']: s['n'] for s in state()['stations']}
    with open(os.path.expanduser('~/Homewave/stations.json')) as f:
        even = next(k for k, plays in json.load(f).items() if k in stations and 'Reggae' in plays)

    heard, over = [None, None], threading.Event()

    def hear(k):  # what comes out of one of the two players, over and over: (when, how high)
        while not over.is_set():
            try:
                r = ask(f"/stream?id=check&deck={'ab'[k]}&fmt=pcm")
                rate = int(r.headers['X-Rate'])
                while not over.is_set():
                    b = r.read(rate // 2 * 8)
                    if not b:
                        break
                    a = array.array('i', b[:len(b) // 8 * 8])[::2]
                    ups = sum(1 for x, y in zip(a, a[1:]) if x < 0 <= y)
                    heard[k] = (time.time(), round(ups * rate / max(1, len(a))))
            except OSError:
                time.sleep(.2)

    def plays(what):
        """The song that the page shows, once it is also the one that is heard."""
        end, last = time.time() + 45, None
        while time.time() < end:
            s = state()
            m = re.search(r'song(\d+)', s['title'] or '')
            now = [h[1] for h in heard if h and time.time() - h[0] < 2 and h[1]]
            last = (s['title'], now, s.get('error'))
            if m and now and all(abs(h - tone(int(m[1]))) < 6 for h in now):
                print(f"ok  {what}: {s['title']}, heard at {now[0]} Hz", flush=True)
                return s
            time.sleep(.3)
        check(False, what, f'the page and what is heard: {last}')

    print('    ' + do('listenon?id=check'), flush=True)
    for k in (0, 1):
        threading.Thread(target=hear, args=(k,), daemon=True).start()
    first = plays('it plays')['title']
    do('next')
    time.sleep(1)
    check(plays('next song')['title'] != first, 'another song')
    do(f'station/{stations[even]}')
    time.sleep(2)
    s = plays('another station')
    check(s['cur'] == even and int(re.search(r'song(\d+)', s['title'])[1]) % 2 == 0, 'a song of that station')
    title, end = s['title'], time.time() + SECONDS + 15
    while state()['title'] == title and time.time() < end:
        time.sleep(.3)
    check(plays('the song after it, by itself')['title'] != title, 'the radio goes on')
    over.set()
    b = ask('/stream?id=check&deck=a').read(4)
    check(b == b'OggS', 'the stream for phones', b)

    units = ['homewave', 'homewave-gui', 'homewave-bt-watch', 'homewave-refresh.timer'] + ['homewave-airplay2-engine', 'homewave-airplay2'] * airplay2
    r = subprocess.run(['systemctl', '--user', 'is-active', *units], capture_output=True, text=True).stdout.split()
    check(r == ['active'] * len(units), 'running: ' + ', '.join(units), r)
    text = ''
    for f in glob.glob('/opt/homewave/*') + glob.glob('/opt/homewave/airplay2/bin/*'):
        if os.path.isfile(f):
            text += open(f, errors='replace').read()
    used = set(re.findall(r"subprocess\.(?:run|Popen|check_output|call)\(\[ *'([a-z][a-z0-9-]+)'", text))
    gone = sorted(p for p in used - {'ufw'} if not shutil.which(p, path='/usr/sbin:/sbin:' + os.environ['PATH']))
    check(len(used) > 15 and not gone, f'the {len(used)} other programs that Homewave uses are there', gone)


def rights(after_restart):
    """Runs on the clean system as root: did all go well, and what may this user do?"""
    log = sh('journalctl', '-b', f'_UID={UID}', '--no-pager', '-o', 'cat', capture_output=True).stdout
    bad = [l for l in log.splitlines() if re.search(r'Traceback|command not found|No such file or directory: |ModuleNotFound', l)]
    check('homewave' in log.lower() and not bad, 'no errors in the log', '\n'.join(bad) + '\n' + log[-6000:])
    sudo = sh('sudo', '-l', '-U', USER, capture_output=True).stdout
    check('homewave-aes67' in sudo and 'btmgmt conn-info' in sudo, 'AES67 and the signal of Bluetooth speakers without a password', sudo)
    check(os.path.exists(f'/var/lib/systemd/linger/{USER}'), 'it starts with the server')
    if after_restart:
        pid = sh('systemctl', '--user', '-M', USER + '@', 'show', '-p', 'MainPID', '--value', 'pipewire', capture_output=True).stdout.strip()
        limits = open(f'/proc/{pid}/limits').read()
        check(re.search(r'realtime priority +95 ', limits), 'the sound goes before other programs', limits)
        import grp
        groups = re.search(r'^Groups:(.*)', open(f'/proc/{pid}/status').read(), re.M)[1].split()
        check(str(grp.getgrnam('audio').gr_gid) in groups, "it can use the server's own outputs", groups)


def removed():
    """Runs on the clean system as root."""
    left = [open(f, 'rb').read().replace(b'\0', b' ').decode(errors='replace') for f in glob.glob('/proc/[0-9]*/cmdline')]
    left = [c for c in left if '/opt/homewave' in c]
    check(not left, 'nothing of it runs any more', left)
    left = [f for p in ('/opt/homewave', '/etc/sudoers.d/homewave-*', '/etc/homewave', f'/home/{USER}/Homewave', '/usr/lib/systemd/user/homewave*',
                        '/etc/systemd/system/user@*.service.d', '/etc/security/limits.d/homewave-*') for f in glob.glob(p)]
    check(not left, 'no files of it are left', left)


# ---------------------------------------------------------------- the check itself, outside both

def plain(s):
    return re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()]?[A-Z0-9=>]|[\x01\x02]', '', s)


def person(line, answers=()):
    """Types a line in a terminal of the clean system, as its user, and answers what it asks: Enter, the password, or what
    `answers` has for a question with that text. Gives what the terminal showed, and how often it asked for the password."""
    pid, fd = pty.fork()
    if not pid:
        os.execvp('docker', ['docker', 'exec', '-it', '-e', 'TERM=xterm', CLEAN, 'su', '-l', USER])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 50, 250, 0, 0))
    shown, answered, typed, passwords, end = '', 0, False, 0, time.time() + 600
    while time.time() < end:
        if select.select([fd], [], [], .7)[0]:
            try:
                b = os.read(fd, 65536)
            except OSError:
                break
            if not b:
                break
            shown += b.decode(errors='replace')
            print(b.decode(errors='replace'), end='', flush=True)
            continue
        # quiet for a moment: does it wait for something?
        new = plain(shown[answered:]).replace('\r', '\n').split('\n')[-1]
        done = re.search(r'^ended with (\d+)', plain(shown).replace('\r', ''), re.M)
        if done:
            os.write(fd, b'exit\n')
            os.waitpid(pid, 0)
            check(done[1] == '0', 'it went well: ' + line)
            return plain(shown).replace('\r', ''), passwords
        if not typed and new.rstrip().endswith('$'):
            text, typed = f'{line}; echo ended with $?', True
        elif typed and re.search(r'[:?)] ?$', new):
            if re.search(r'^\[sudo\b', new):
                text, passwords = PASSWORD, passwords + 1
            else:
                text = next((a for q, a in answers if q in new), '')
        else:
            continue
        answered = len(shown)
        os.write(fd, text.encode() + b'\n')
    raise SystemExit('NOT RIGHT: the terminal did not come to an end')


def inside(*cmd, root=False, **kw):
    who = [] if root else ['-u', USER, '-e', f'XDG_RUNTIME_DIR=/run/user/{UID}', '-e', 'HOME=/home/' + USER]
    return sh('docker', 'exec', *who, CLEAN, *cmd, **kw)


def here(function, *args, root=False):
    """Runs one of the functions above on the clean system."""
    inside('python3', '-B', '/src/packaging/check-install.py', function, *args, root=root)


def stations():
    return inside('cat', f'/home/{USER}/Homewave/stations.json', capture_output=True).stdout


def started():
    for _ in range(120):
        r = subprocess.run(['docker', 'exec', CLEAN, 'systemctl', 'is-system-running'], capture_output=True, text=True)
        if r.stdout.strip() in ('running', 'degraded'):
            return r.stdout.strip()
        time.sleep(.5)
    check(False, 'the clean system starts', r.stdout + r.stderr)


def offer(work, folder, version=None):
    """Puts the packages in this folder up as the latest release. With a version: the same ones, as that version."""
    debs = glob.glob(folder + '/homewave_*.deb')
    check(debs, 'packages in ' + folder)
    real = re.search(r'homewave_([\d.]+)[_+~]', debs[0])[1]
    to = f'{work}/{version or real}'
    os.makedirs(to)
    for deb in debs:
        name = os.path.basename(deb)
        if not version:
            shutil.copy(deb, to)
            continue
        with tempfile.TemporaryDirectory() as d:
            sh('dpkg-deb', '-R', deb, d + '/p')
            control = open(d + '/p/DEBIAN/control').read()
            open(d + '/p/DEBIAN/control', 'w').write(control.replace('\nVersion: ' + real, '\nVersion: ' + version, 1))
            sh('dpkg-deb', '--root-owner-group', '-Znone', '-b', d + '/p', f"{to}/{name.replace('_' + real, '_' + version, 1)}", stdout=subprocess.DEVNULL)
    with open(to + '/SHA256SUMS', 'w') as f:
        subprocess.run('sha256sum homewave_*.deb', shell=True, cwd=to, stdout=f, check=True)
    open(work + '/latest', 'w').write(version or real)
    return version or real


def main(image, older=None):
    work = tempfile.mkdtemp(prefix='homewave-check-')
    os.chmod(work, 0o755)
    try:
        say(f'A clean {image}')
        sh('docker', 'run', '-d', '--name', WORLD, '-v', ROOT + ':/src:ro', '-v', work + ':/work:ro', '-v', 'homewave-music:/music', 'python:3-slim',
           'sh', '-c', 'apt-get -qq update && apt-get -qq install -y flac >/dev/null && exec python3 -u -B /src/packaging/check-install.py world', stdout=subprocess.DEVNULL)
        extra = '' if older else """&& echo 'APT::Install-Recommends "false";' > /etc/apt/apt.conf.d/00only-what-is-needed"""
        sh('docker', 'build', '-q', '-t', CLEAN, '-', input=CLEAN_SYSTEM.replace('IMAGE', image).replace('EXTRA', extra))
        sh('docker', 'run', '-d', '--name', CLEAN, '--privileged', '--cgroupns=private', '--network', 'container:' + WORLD, '--tmpfs', '/run',
           '--tmpfs', '/tmp', '-v', ROOT + ':/src:ro', '-v', 'homewave-music:/music:ro', CLEAN, stdout=subprocess.DEVNULL)
        check(True, 'it is ' + started())
        for _ in range(240):
            if 'ready' in sh('docker', 'logs', WORLD, capture_output=True).stdout:
                break
            time.sleep(.5)

        line = f'curl -fsSL {OUTSIDE}/install.sh | bash'
        first = offer(work, older or ROOT + '/dist')
        say(f'Homewave {first}, with one line and Enter at every question')
        t = time.time()
        text, passwords = person(line)
        print(f'\n{time.time() - t:.0f} s, the password {passwords} times')
        deb = re.search(r'^Homewave [\d.]+: (homewave_\S+\.deb)', text, re.M)[1]
        airplay2 = str(int('_all' not in deb))
        check('Player:' in text and 'Not running' not in text and 'went wrong' not in text and 'Traceback' not in text, 'the setup went through')
        if not older:
            check(passwords == 1, 'one password for everything')
            here('listen', airplay2, 'new')
            here('rights', '', root=True)

            say('The server restarts')
            sh('docker', 'restart', CLEAN, stdout=subprocess.DEVNULL)
            check(True, 'it is ' + started())
            here('listen', airplay2)
            here('rights', '1', root=True)
        else:
            inside('curl', '-ks', '-d', '{}', 'https://localhost:7682/api/listenon?id=check')

        had = stations()
        second = offer(work, ROOT + '/dist', None if older else first + '.1')
        say(f'An update to {second}, with the same line')
        text, _ = person(line)
        check('Your settings are kept' in text, 'the settings are kept')
        have = inside('dpkg-query', '-W', '-f', '${Version}', 'homewave', capture_output=True).stdout
        check(have.startswith(second), 'installed now: ' + have)
        inside('systemctl', '--user', 'start', 'homewave-refresh')  # as every night
        check(stations() == had, 'the stations are as they were')
        here('listen', airplay2)

        say('It is removed again')
        person('homewave-uninstall', [('Delete them?', 'y'), ('Remove the program', 'y')])
        here('removed', root=True)
        say(f'Everything works on {image}')
    except BaseException:
        say('What the clean system says')
        for cmd in ('systemctl --failed --no-pager', 'journalctl -b --no-pager -n 150', f'runuser -u {USER} -- env XDG_RUNTIME_DIR=/run/user/{UID} systemctl --user --failed --no-pager'):
            subprocess.run(['docker', 'exec', CLEAN, *cmd.split()])
        subprocess.run(['docker', 'logs', '--tail', '30', WORLD])
        raise
    finally:
        subprocess.run(['docker', 'rm', '-f', '-v', CLEAN, WORLD], stdout=subprocess.DEVNULL)
        subprocess.run(['docker', 'volume', 'rm', '-f', 'homewave-music'], stdout=subprocess.DEVNULL)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    what, args = (sys.argv + [''])[1], sys.argv[2:]
    if what == 'world':
        world()
    elif what == 'listen':
        listen(int(args[0]), len(args) > 1)
    elif what == 'rights':
        rights(bool(args and args[0]))
    elif what == 'removed':
        removed()
    elif what:
        main(what, *args)
    else:
        sys.exit(__doc__)
