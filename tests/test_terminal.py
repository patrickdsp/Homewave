"""The terminal screen, run in a terminal of its own."""
import fcntl, os, pty, re, select, struct, subprocess, sys, termios, time, unittest

import harness


class Terminal(unittest.TestCase):
    def setUp(self):
        self.box = harness.Sandbox(stations={'funk': ['Funk'], "ann's mix": ['Soul']})
        self.addCleanup(self.box.close)
        src = open(self.box.app + '/radio').read()
        with open(self.box.app + '/radio', 'w') as f:  # no radio to talk to: the station is not started after 10 s
            f.write(src.replace("/tmp/radio-mpv.sock", self.box.dir + '/none.sock').replace('opened, auto = time.time(), True', 'opened, auto = time.time(), False')
                    .replace('WEB = radiocfg.web_url()', "WEB = 'http://127.0.0.1:9/api/'"))  # nor a web page: never the one that is in use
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

    def keys(self, text=''):
        """Press keys; the last full screen afterwards, without its colours."""
        os.write(self.m, text.encode())
        end, buf = time.time() + 2.5, b''
        while time.time() < end:
            if select.select([self.m], [], [], 0.2)[0]:
                buf += os.read(self.m, 65536)
        last = buf.decode(errors='replace').rsplit('\x1b[H', 2)[-1]
        return re.sub(r'\x1b\[[?0-9;]*[A-Za-z]', '', last)

    def test_pages(self):
        s = self.keys()
        self.assertIn('[Home] [Search] [Stations] [Settings]', s)
        self.assertIn("Ann's Mix", s)
        self.assertIn('web page server', self.keys('h').lower())  # it is not running here
        self.assertIn('Press / and type', self.keys('/\n'))

    def test_settings_switch_what_they_say(self):
        self.keys()
        s = self.keys('i')
        self.assertIn('Count as played after', s)
        self.assertEqual(1, s.count('Forget resume spots'))


if __name__ == '__main__':
    unittest.main()
