"""From nothing to a radio with one command: the installer picks the right package, and the package asks for all it needs."""
import hashlib, os, re, shutil, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from harness import SRC, Sandbox

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SRC)))
SCRIPT = ROOT + '/docs/install.sh'
NAMES = ('homewave_9.8_all.deb', 'homewave_9.8+ubuntu26.04_amd64.deb', 'homewave_9.8+ubuntu26.04_arm64.deb',
         'homewave_9.8+debian13_amd64.deb', 'homewave_9.8+debian13_arm64.deb')


class Installer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='hw-install-')
        self.addCleanup(shutil.rmtree, self.dir)
        self.files = {n: ('package ' + n).encode() for n in NAMES}
        self.sums = ''.join('%s  %s\n' % (hashlib.sha256(d).hexdigest(), n) for n, d in self.files.items()).encode()
        t = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                p = self.path
                if p == '/releases/latest':
                    self.send_response(302)
                    self.send_header('Location', t.url + '/releases/tag/v9.8')
                    self.end_headers()
                    return
                body = b'' if p == '/releases/tag/v9.8' else t.sums if p == '/releases/download/v9.8/SHA256SUMS' else t.files.get(p.replace('/releases/download/v9.8/', ''))
                self.send_response(404 if body is None else 200)
                self.end_headers()
                if self.command == 'GET':
                    self.wfile.write(body or b'')
            do_HEAD = do_GET
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.bin = self.dir + '/bin'
        os.mkdir(self.bin)
        for name, text in {'sudo': 'exec "$@"', 'dpkg': 'echo "$ARCH"', 'homewave-setup': 'echo SETUP',
                           'getent': 'echo "me:x:1000:1000::$HOME:/bin/bash"',
                           'apt-get': 'echo "$* [$HOMEWAVE_INSTALLER]" >> "$LOG"; for f; do case "$f" in *.deb) cat "$f" >> "$LOG";; esac; done; ! read -t 0.2 x || echo "apt READ THE SCRIPT" >> "$LOG"'}.items():
            with open(f'{self.bin}/{name}', 'w') as f:
                f.write('#!/bin/bash\n' + text + '\n')
            os.chmod(f'{self.bin}/{name}', 0o755)

    def run_it(self, codename='resolute', arch='amd64', path=None, **env):
        with open(self.dir + '/os-release', 'w') as f:
            f.write(f'ID=x\n{codename if "=" in codename else "VERSION_CODENAME=" + codename}\n')
        self.log = self.dir + '/log'
        open(self.log, 'w').close()
        e = dict(os.environ, PATH=path or self.bin + ':' + os.environ['PATH'], HOME=self.dir, OS_RELEASE=self.dir + '/os-release',
                 HOMEWAVE_REPO=self.url, ARCH=arch, LOG=self.log, **env)
        # as "curl ... | bash" does it: the script comes in on stdin, and there is no terminal
        r = subprocess.run([shutil.which('setsid'), shutil.which('bash')], input=open(SCRIPT, 'rb').read(), capture_output=True, env=e, timeout=30)
        self.done = open(self.log).read()
        return r.returncode, (r.stdout + r.stderr).decode()

    def test_the_package_fits_the_system(self):
        for codename, arch, want in (('resolute', 'amd64', '+ubuntu26.04_amd64'), ('resolute', 'arm64', '+ubuntu26.04_arm64'),
                                     ('trixie', 'amd64', '+debian13_amd64'), ('trixie', 'arm64', '+debian13_arm64'),
                                     ('UBUNTU_CODENAME=resolute\nVERSION_CODENAME=zena', 'amd64', '+ubuntu26.04_amd64'),  # such as Linux Mint
                                     ('noble', 'amd64', '_all'), ('bookworm', 'arm64', '_all'), ('trixie', 'riscv64', '_all')):
            rc, out = self.run_it(codename, arch)
            self.assertEqual(rc, 0, out)
            self.assertIn('package homewave_9.8%s.deb' % want, self.done, (codename, arch))
            self.assertEqual('No AirPlay 2' in out, want == '_all', out)
            self.assertNotIn('READ', self.done)

    def test_someone_new_is_told_what_comes_next(self):
        rc, out = self.run_it()
        self.assertEqual(rc, 0, out)
        self.assertIn('homewave-setup', out)
        self.assertIn('[1]', self.done)  # the package leaves the closing words to the installer

    def test_an_update_keeps_the_settings_and_asks_nothing(self):
        os.mkdir(self.dir + '/Homewave')
        open(self.dir + '/Homewave/config.json', 'w').close()
        rc, out = self.run_it()
        self.assertEqual(rc, 0, out)
        self.assertIn('Your settings are kept', out)
        self.assertNotIn('homewave-setup', out)

    def test_a_damaged_package_is_not_installed(self):
        self.files['homewave_9.8+ubuntu26.04_amd64.deb'] += b'!'
        rc, out = self.run_it()
        self.assertNotEqual(rc, 0)
        self.assertIn('not installed', out)
        self.assertEqual(self.done, '')

    def test_a_package_without_a_checksum_is_not_installed(self):
        self.sums = b''
        rc, out = self.run_it()
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.done, '')

    def test_half_a_script_does_nothing(self):
        text = open(SCRIPT).read()
        for part in (.3, .6, .9, .99):
            open(self.dir + '/half', 'w').write(text[:int(len(text) * part)])
            r = subprocess.run(['bash', self.dir + '/half'], capture_output=True, text=True, timeout=10,
                               env=dict(os.environ, PATH=self.bin + ':' + os.environ['PATH'], LOG=self.dir + '/log2', HOMEWAVE_REPO=self.url))
            self.assertFalse(os.path.exists(self.dir + '/log2'), (part, r.stdout))

    @unittest.skipUnless(shutil.which('wget'), 'wget is not here')
    def test_wget_does_as_well(self):
        only = self.dir + '/only'
        os.mkdir(only)
        for t in ('bash', 'id', 'grep', 'sed', 'tail', 'tr', 'mktemp', 'chmod', 'sha256sum', 'rm', 'cut', 'env', 'wget', 'cat'):
            os.symlink(shutil.which(t), f'{only}/{t}')
        rc, out = self.run_it(path=self.bin + ':' + only)
        self.assertEqual(rc, 0, out)
        self.assertIn('package homewave_9.8+ubuntu26.04_amd64.deb', self.done)

    def test_nothing_is_left_behind(self):
        os.mkdir(self.dir + '/tmp')
        self.run_it(TMPDIR=self.dir + '/tmp')
        self.assertEqual(os.listdir(self.dir + '/tmp'), [])


class Package(unittest.TestCase):
    def setUp(self):
        self.control = open(ROOT + '/src/DEBIAN/control').read()
        self.needs = re.split(r', ', re.search(r'^Depends: (.*)$', self.control, re.M)[1])

    def test_everything_the_radio_uses_comes_along(self):
        for p in ('mpv', 'ffmpeg', 'pipewire', 'pipewire-pulse', 'wireplumber', 'bluez', 'libspa-0.2-bluetooth', 'python3-mutagen', 'avahi-utils',
                  'python3-dbus', 'python3-gi',  # the button on a Bluetooth speaker
                  'sudo', 'ca-certificates', 'libpam-systemd', 'dbus-user-session'):  # a small system may be without
            self.assertIn(p, self.needs)
        self.assertNotIn('Recommends', self.control)  # nothing that a server set to "no recommended packages" would miss

    def test_every_module_from_outside_is_known(self):
        import ast
        known, seen = {'mutagen', 'dbus', 'gi'}, set()  # each has its package in Depends
        own = {f[:-3] for f in os.listdir(SRC) if f.endswith('.py')}
        voice = {'hear.py', 'speak.py'}  # theirs come with voice control
        for f in os.listdir(SRC):
            p = SRC + '/' + f
            if f in voice or not os.path.isfile(p) or not (f.endswith('.py') or 'python3' in open(p, errors='replace').readline()):
                continue
            for n in ast.walk(ast.parse(open(p).read())):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and n.module else []
                seen |= {x.split('.')[0] for x in names}
        self.assertEqual({m for m in seen if m not in sys.stdlib_module_names and m not in own}, known)

    def test_the_rights_script_wants_root_and_a_person(self):
        for who in ('root', 'nobody-by-this-name', os.environ.get('USER', 'root')):
            r = subprocess.run(['sh', SRC + '/homewave-user', who], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('homewave-user:', r.stderr)

    def test_uninstalling_stops_everything(self):
        here = {u.removesuffix('.service') for where in ('user', 'system') for u in os.listdir(f'{ROOT}/src/usr/lib/systemd/{where}')
                if u.endswith(('.service', '.timer'))}
        started = {'homewave-refresh', 'homewave-schedule'}  # by their timers, for a moment
        box = Sandbox()
        self.addCleanup(box.close)
        box.write('units', sorted(here))
        # as systemd 255 does it: a unit that is not there, and none of them is stopped
        box.stub('systemctl', f'''#!/usr/bin/env python3
import json, sys
a = [x for x in sys.argv[1:] if x not in ('--user', '-M') and not x.endswith('@')]
if a[:2] == ['disable', '--now']:
    names = [x.removesuffix('.service') for x in a[2:]]
    if not set(names) <= set(json.load(open({box.cfg + '/units'!r}))):
        sys.exit('Failed to disable unit: Unit does not exist')
    print(*names, sep='\\n', file=open({box.dir + '/stopped'!r}, 'a'))
''')
        box.stub('loginctl', '#!/bin/sh\necho 1000 someone\n')
        stopped = lambda: set(open(box.dir + '/stopped').read().split())
        r = subprocess.run([box.app + '/homewave-uninstall'], env=box.env, input='n\nn\n', capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(stopped(), {u for u in here if u not in started and u not in ('homewave-airptpd', 'homewave-ptp')})
        self.assertTrue(os.path.exists(box.cfg + '/config.json'))
        os.remove(box.dir + '/stopped')
        with open(ROOT + '/src/DEBIAN/prerm') as f:
            prerm = f.read().replace('/opt/homewave', box.app)
        r = subprocess.run(['sh', '-c', prerm, 'prerm', 'remove'], env=box.env, capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, ''))
        self.assertEqual(stopped(), here - started)


if __name__ == '__main__':
    unittest.main()
