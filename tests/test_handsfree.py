"""The microphone button of a Bluetooth speaker: the talk with the speaker, telling when someone is done, and the way to an action."""
import array, json, math, os, random, socket, subprocess, sys, threading, time, unittest
from harness import SRC, Plex, Sandbox, WebPlayer, track
sys.path.insert(0, SRC)
import handsfree as h

R = random.Random(4)


def noise(secs, level):
    return array.array('h', [int(R.gauss(0, level)) for _ in range(int(secs * 8000))]).tobytes()


def speech(secs, level):  # as loud and as uneven as a voice
    return array.array('h', [max(-32768, min(32767, int(level * math.sin(i / 9) * (.6 + .4 * math.sin(i / 700)) + R.gauss(0, level / 6)))) for i in range(int(secs * 8000))]).tobytes()


class Talk(unittest.TestCase):
    def setUp(self):
        self.speaker, s = socket.socketpair()
        self.speaker.settimeout(3)
        self.did = []
        self.gw = h.Gateway(s, lambda: self.did.append('press'), lambda: self.did.append('stop'), lambda n: self.did.append(n))
        threading.Thread(target=self.gw.run, daemon=True).start()
        self.addCleanup(self.speaker.close)

    def ask(self, line):
        self.speaker.sendall(line.encode()[:4])  # it may come in pieces
        time.sleep(.01)
        self.speaker.sendall(line.encode()[4:] + b'\r')
        got = b''
        while not got.endswith((b'OK\r\n', b'ERROR\r\n')):
            got += self.speaker.recv(500)
        return got.decode().split('\r\n')[1::2]

    def done(self, *what):
        """The answer is sent first, and what it stands for is done right after."""
        end = time.time() + 3
        while len(self.did) < len(what) and time.time() < end:
            time.sleep(.01)
        self.assertEqual(self.did, list(what))

    def test_a_speaker_connects_and_its_button_is_pressed(self):
        # what a real speaker sent
        self.assertEqual(int(self.ask('AT+BRSF=191')[0].split()[1]) & 4, 4)  # we can do voice: or it keeps the press to itself
        self.assertEqual(self.ask('AT+CIND=?')[0].count('('), 14)
        self.assertEqual(self.ask('AT+CIND?')[0].count(','), 6)
        for l in ('AT+CMER=3, 0, 0, 1', 'AT+VGS=11', 'AT+BTRH?', 'AT+CLIP=1', 'AT+CLCC', 'AT+BIA=0,1,1,1,0,0,0', 'AT+CSRSF=0,0,0,1,0,0,0', 'AT+SOMETHING=NEW'):
            self.assertEqual(self.ask(l)[-1], 'OK', l)
        self.assertEqual(self.did, [])
        self.ask('AT+BVRA=1')
        self.ask('AT+BVRA=0')
        self.ask('AT+CKPD=200')
        self.done('press', 'stop', 'press')

    def test_no_calls(self):
        for l in ('ATD0123;', 'AT+BLDN'):
            self.assertEqual(self.ask(l), ['ERROR'])

    def test_battery(self):
        self.ask('AT+IPHONEACCEV=2,1,7,2,0')
        self.ask('AT+BIEV=2,55')
        self.done(80, 55)


class Hear(unittest.TestCase):
    def after(self, *parts):
        """(how it ended, after how many seconds) of these pieces of sound, which come in small bits."""
        l, d = h.Listener(), b''.join(parts)
        for i in range(0, len(d), 48):
            r = l.hear(d[i:i + 48])
            if r:
                return r, i / 16000
        return '', len(d) / 16000

    def test_stops_when_someone_is_done(self):
        for quiet, loud in ((20, 9000), (20, 700), (150, 3000), (300, 5000)):
            what, at = self.after(noise(1, quiet), speech(1, loud), noise(.4, quiet), speech(1, loud), noise(5, quiet))
            self.assertEqual(what, 'done', (quiet, loud))
            self.assertTrue(4.1 < at < 5, (quiet, loud, at))  # not at the pause between two words

    def test_nobody_speaks(self):
        for quiet in (0, 20, 200):
            what, at = self.after(noise(20, quiet))
            self.assertEqual((what, round(at)), ('nothing', 5), quiet)

    def test_a_click_is_no_speech(self):
        self.assertEqual(self.after(noise(1, 20), speech(.05, 9000), noise(9, 20))[0], 'nothing')

    def test_not_without_end(self):
        what, at = self.after(speech(30, 8000))
        self.assertEqual((what, round(at)), ('done', 12))

    def test_quiet_is_made_louder(self):
        b = bytearray(speech(1, 900))
        h.louder(b)
        self.assertGreater(max(array.array('h', bytes(b))), 12000)
        b = bytearray(speech(1, 32000))
        h.louder(b)
        self.assertLessEqual(max(array.array('h', bytes(b))), 32767)


class Channel(unittest.TestCase):
    def test_left_and_taken_back(self):
        box = Sandbox()
        self.addCleanup(box.close)
        d = box.home + '/.config/wireplumber'
        out = box.python('import handsfree as h, os; print(h.leave_channel(False), h.leave_channel(True), h.leave_channel(True), open(h.CONF).read())')
        self.assertIn('False True False', out)
        self.assertIn('bluez5.hfphsp-backend = "none"', out)
        box.python('import handsfree as h; h.leave_channel(False)')
        self.assertFalse(os.path.exists(d))  # as it was
        os.makedirs(d)
        open(d + '/mine.conf', 'w').close()
        box.python('import handsfree as h; h.leave_channel(True); h.leave_channel(False)')
        self.assertEqual(os.listdir(d), ['mine.conf'])


class Mic:
    """The microphone of a speaker, with something said into it."""

    def __init__(self, sound):
        self.sound, self.back = sound, b''

    def settimeout(self, s):
        pass

    def recv(self, n):
        d, self.sound = self.sound[:48], self.sound[48:]
        return d

    def send(self, d):
        self.back += d

    def close(self):
        self.closed = True


class Whole(unittest.TestCase):
    """From the press to the action, with the web player and stand-ins for whisper and the speaker."""

    @classmethod
    def setUpClass(cls):
        cls.plex = Plex([track(i, 'Ann', 'One', i, 1990) for i in range(1, 4)])
        cls.box = Sandbox(cls.plex.url, config={'plex_plays': False}, stations={'funk': ['genre:Jazz']})
        cls.box.voice("import os, sys\nprint('ready', flush=True)\nsys.stdin.buffer.read()\nprint(open(os.environ['HOME'] + '/say').read())\n")
        cls.asked = cls.box.dir + '/asked'
        cls.box.stub('systemctl', f'#!/bin/sh\necho "$@" >> {cls.asked}\n')
        cls.web = WebPlayer(cls.box)

    @classmethod
    def tearDownClass(cls):
        cls.web.close()
        cls.box.close()
        cls.plex.close()

    def press(self, said, sound):
        open(self.box.home + '/say', 'w').write(said)
        with open(self.box.dir + '/mic', 'wb') as f:
            f.write(sound)
        code = '''
import socket, sys, time, json
sys.path.insert(0, %r)
sys.path.insert(0, %r)
import handsfree as h, test_handsfree as t
a, b = socket.socketpair()
a.settimeout(5)
calls, ask = [], h.ask
h.ask = lambda p, d=b"": (calls.append(p.split("&k=")[0]), ask(p, d))[1]
mic = t.Mic(open(%r, 'rb').read())
s = h.Speaker('AA:BB', b, lambda mac: mic)
a.sendall(b'AT+BVRA=1\\r')
time.sleep(.3)
with s.busy:
    pass
time.sleep(.1)
print(json.dumps([calls, a.recv(999).decode().split(), len(mic.back), mic.closed]))
''' % (os.path.dirname(os.path.abspath(__file__)), self.box.app, self.box.dir + '/mic')
        r = subprocess.run([sys.executable, '-c', code], env=self.box.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stderr, '')
        return json.loads(r.stdout.splitlines()[-1])

    def test_said_and_done(self):
        calls, back, n, closed = self.press('Play Funk', noise(.7, 20) + speech(1.5, 3000) + noise(3, 20))
        self.assertEqual(calls, ['voiceon', 'voiceoff', 'voice', 'station/1', 'voicesay?at=speaker&ok=1'])
        self.assertEqual(back, ['OK', '+BVRA:', '0'])
        self.assertTrue(closed)
        self.assertIn('restart homewave', open(self.asked).read())

    def test_nothing_said(self):
        calls, back, n, closed = self.press('Pause', noise(9, 20))
        self.assertEqual(calls, ['voiceon', 'voiceoff'])  # nothing is sent on
        self.assertTrue(closed)

    def test_the_setting(self):
        v = json.loads(self.web.get('/api/voices'))
        if v['button'] is None:
            self.skipTest('dbus is not on this computer')
        self.assertFalse(v['button'])
        conf = self.box.home + '/.config/wireplumber/wireplumber.conf.d/90-homewave-voice-button.conf'
        self.assertFalse(os.path.exists(conf))  # off until it is switched on


if __name__ == '__main__':
    unittest.main()
