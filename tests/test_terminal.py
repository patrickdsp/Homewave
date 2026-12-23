"""The terminal screen, run in a terminal of its own."""
import fcntl, http.server, json, os, pty, re, select, struct, subprocess, sys, termios, threading, time, unittest

import harness


class Terminal(unittest.TestCase):
    web = 'http://127.0.0.1:9/api/'  # no web page: never the one that is in use

    def setUp(self):
        if not hasattr(self, 'box'):
            self.box = harness.Sandbox(stations={'funk': ['Funk'], "ann's mix": ['Soul']})
            self.addCleanup(self.box.close)
        src = open(self.box.app + '/radio').read()
        with open(self.box.app + '/radio', 'w') as f:  # no radio to talk to: the station is not started after 10 s
            f.write(src.replace("/tmp/radio-mpv.sock", self.box.dir + '/none.sock').replace('opened, auto = time.time(), True', 'opened, auto = time.time(), False')
                    .replace('WEB = radiocfg.web_url()', f'WEB = {self.web!r}'))
        self.m, s = pty.openpty()
        fcntl.ioctl(s, termios.TIOCSWINSZ, struct.pack('HHHH', 60, 110, 0, 0))
        self.p = subprocess.Popen([sys.executable, self.box.app + '/radio'], env=dict(self.box.env, TERM='xterm'), stdin=s, stdout=s,
                                  stderr=s, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(s)
        self.addCleanup(self.stop)

    def stop(self):
        self.p.kill()
        self.p.wait()
        os.close(self.m)

    def keys(self, text='', until=None):
        """Press keys; the last full screen afterwards, without its colours. until: what to wait for, instead of a while."""
        os.write(self.m, text.encode())
        end, buf = time.time() + (20 if until else 2.5), b''
        while time.time() < end:
            if select.select([self.m], [], [], 0.2)[0]:
                buf += os.read(self.m, 65536)
            self.raw = buf.decode(errors='replace')
            last = re.sub(r'\x1b\[[?0-9;]*[A-Za-z]', '', self.raw.rsplit('\x1b[H', 2)[-1])
            if until and until in last:
                break
        return last

    def test_pages(self):
        s = self.keys()
        self.assertIn('[Home] [Stations] [Search] [Settings]', s)
        self.assertIn("Ann's Mix", s)
        self.assertIn('web page server', self.keys('h').lower())  # it is not running here
        self.assertIn('Press / and type', self.keys('/\n'))

    def test_pasted_text_does_nothing(self):
        line = 'sudo systemctl restart homewave && exit\n'
        self.assertIn("Ann's Mix", self.keys())
        for text in (f'\x1b[200~{line}\x1b[201~',  # marked by the terminal
                     f'\x1b[200~{line * 400}\x1b[201~',  # a long one
                     line, 'ls\n', line * 400):  # from a terminal that does not mark it
            s = self.keys(text)
            self.assertIsNone(self.p.poll(), text[:20])
            self.assertIn('Pasted text ignored', s)
            self.assertIn("Ann's Mix", s)  # still the same page
        os.write(self.m, b'sudo apt ins')  # in pieces, as over a slow line
        time.sleep(.15)
        self.assertIn("Ann's Mix", self.keys('tall exit\n'))
        self.assertIsNone(self.p.poll())
        s = self.keys('\x1b[200~x\x1b[201~i')  # a key right after it counts
        self.assertIn('Count as played in Plex after', s)
        self.assertEqual('', self.keys('exit now\n'))  # nor in Settings, which stays as it is
        self.assertIsNone(self.p.poll())
        self.assertIn("Ann's Mix", self.keys('h'))

    def test_keys_still_work(self):
        self.keys()
        self.assertNotIn('Pasted', self.keys('++++++'))  # held down
        self.assertNotIn('Pasted', self.keys('\x1b[A\x1b[A\x1b[A'))
        self.assertNotIn('Pasted', self.keys('\x1b[2~\x1b[20~'))  # Insert and F9 do nothing
        self.assertIsNone(self.p.poll())
        self.assertIn('web page server', self.keys('h').lower())
        os.write(self.m, b'/')  # the search prompt takes pasted text
        time.sleep(.5)
        self.assertIn('miles davis', self.keys('miles davis\n').lower())
        os.write(self.m, b'x')
        self.assertEqual(0, self.p.wait(5))

    def test_player_page(self):
        s = self.keys()
        self.assertIn('The radio is off', s)  # in the bar under the page
        self.assertIn('[Turn on]', s)
        s = self.keys('w')
        self.assertIn('Pick a station to start it', s)
        self.assertNotIn("Ann's Mix", s)
        self.assertIn("Ann's Mix", self.keys('w'))  # and back where it was opened from

    def test_small_window(self):
        fcntl.ioctl(self.m, termios.TIOCSWINSZ, struct.pack('HHHH', 18, 60, 0, 0))
        s = self.keys('t')
        for x in ('[Home]', "Ann's Mix", '[Turn on]'):
            self.assertIn(x, s)
        self.assertLessEqual(s.count('\n'), 18)

    def test_settings_switch_what_they_say(self):
        self.keys()
        s = self.keys('i')
        self.assertIn('Count as played in Plex after', s)
        self.assertEqual(1, s.count('Forget resume spots'))
        for x in ('Connections', 'Home Assistant can find Homewave: On', 'Check ports'):
            self.assertIn(x, s)
        self.assertLess(s.index('Restart radio'), s.index('Rebuild caches'))  # the web page's order


class Page(http.server.BaseHTTPRequestHandler):
    """A web page that follows one radio station and one podcast."""
    said = {'radios': [{'id': 'r1', 'name': 'Test FM', 'about': 'Canada', 'p': 'x', 'fol': 1}],
            'ports': {'firewall': 'ufw', 'nets': ['10.0.0.0/24'], 'rows': [{'port': 7682, 'proto': 'tcp', 'what': 'Web page', 'open': True},
                      {'port': 319, 'proto': 'udp', 'what': 'AES67 clock', 'open': False}]},
            'podcasts': [{'id': 'p1', 'title': 'Test Talk', 'author': 'Someone', 'n': 1, 'new': 0}]}

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(self.said.get(self.path.rsplit('/', 1)[-1], {})).encode())

    def log_message(self, *a):
        pass


class Followed(unittest.TestCase):
    stop, keys = Terminal.stop, Terminal.keys

    def setUp(self):
        web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Page)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        self.web = f'http://127.0.0.1:{web.server_port}/api/'
        Terminal.setUp(self)

    def test_at_the_bottom_of_stations(self):
        self.keys()
        s = self.keys('t')
        at = [s.find(x) for x in ("Ann's Mix", 'Internet radio', 'Test FM', 'Podcasts', 'Test Talk')]
        self.assertNotIn(-1, at, s)
        self.assertEqual(sorted(at), at)
        row = next(i for i, l in enumerate(s.split('\n')) if 'Internet radio' in l)
        s = self.keys(f'\x1b[<0;6;{row + 1}M')  # a click folds it, as it does the groups
        self.assertIn('Internet radio  (1)', s)
        self.assertNotIn('Test FM', s)
        self.assertIn('Test Talk', s)
        self.assertIn('Internet radio  (1)', self.keys('/\n'))  # the same in Search
        self.assertIn('Test Talk', self.keys('/\n'))  # and on the Search page, as before

    def test_check_ports(self):
        self.keys()
        s = self.keys('i')
        s = self.keys(re.search(r'(\w)  Check ports', s).group(1))
        for x in ('Blocked: 319/udp', 'open     7682/tcp  Web page', 'blocked  319/udp  AES67 clock'):
            self.assertIn(x, s)
        self.assertIn('[Home]', self.keys('z'))


class WithPassword(unittest.TestCase):
    """The web page's password is set here too, and never asked for here."""
    stop, keys = Terminal.stop, Terminal.keys

    def setUp(self):
        self.box = harness.Sandbox(stations={'funk': ['Funk']})
        self.addCleanup(self.box.close)
        web = harness.WebPlayer(self.box)
        self.addCleanup(web.close)
        self.web = web.url + '/api/'
        Terminal.setUp(self)

    def item(self):
        """Settings, opened: what it says about the password, with its key pressed."""
        s = self.keys('i', 'by Patrick DSP')
        key, says = re.search(r'(\w)  Password for the web page: (\w+)', s).groups()
        self.assertIn('Audio Sources', s)
        self.keys(key, 'empty to leave it: ')
        return says

    def test_set_change_and_take_away(self):
        self.keys('', '[Settings]')
        self.assertEqual(self.item(), 'Off')
        self.keys('blue nose 42\n', 'Once more: ')
        self.assertNotIn('blue nose', self.raw)
        self.keys('blue nose 42\n', 'Password on')
        self.assertNotIn('blue nose', self.raw)
        saved = self.box.read('config.json')['password']
        self.assertTrue(saved.startswith('scrypt$'))
        self.assertNotIn('web page server', self.keys('h').lower())  # Home, which the web server fills, goes on working
        self.assertEqual(self.item(), 'On')
        self.keys('green nose 42\n', 'Once more: ')
        self.assertIn('Those were not the same', self.keys('red nose 42\n', 'Those were'))
        self.item()
        self.keys('short\n', 'Once more: ')
        self.assertIn('at least 8 characters', self.keys('short\n', 'at least 8'))
        self.item()
        self.assertIn('Password not changed', self.keys('\n', 'Password not'))
        self.assertEqual(self.box.read('config.json')['password'], saved)
        self.item()
        self.assertIn('Password off', self.keys('off\n', 'Password off'))
        self.assertEqual(self.box.read('config.json')['password'], '')


if __name__ == '__main__':
    unittest.main()
