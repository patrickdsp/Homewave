#!/usr/bin/python3
"""The microphone button on a Bluetooth speaker: hold it as for Siri, speak, and Homewave does it. No phone or page needed.

A speaker sends that press only over its hands-free channel, and only to a device that says it can do voice. The sound system
(PipeWire) keeps that channel to itself and does not say so. With this switched on in Settings > Voice control it leaves the
channel to this program (CONF, for this user), which plays the phone: Gateway answers the speaker, and on a press the
speaker's own microphone is opened for as long as someone speaks. Music has a channel of its own and is not touched.

Run by the web page (radio-gui). What is heard goes the same way as from the page: to /api/voice, and is then done by the
page's own actions. The recording is in memory only and is overwritten after use."""
import array, collections, json, math, os, re, signal, socket, ssl, struct, subprocess, sys, threading, time, urllib.parse, urllib.request
sys.path.insert(0, '/opt/homewave')
import pinlock, radiocfg

CONF = os.path.expanduser('~/.config/wireplumber/wireplumber.conf.d/90-homewave-voice-button.conf')
SETTING = 'monitor.bluez.properties = {\n  # Homewave: Settings > Voice control > Button on the speaker\n  bluez5.hfphsp-backend = "none"\n}\n'
AG, HF = '0000111f-0000-1000-8000-00805f9b34fb', '0000111e-0000-1000-8000-00805f9b34fb'
BATTERY = '/tmp/radio-battery.json'  # it comes over this channel too: {speaker: percent}
RATE = 8000  # the microphone of a hands-free channel
FAILED = re.compile(r"fail|\bnot?\b|cannot|can't|unknown|nothing|still|unavailable|lock|PIN", re.I)


def possible():
    """Whether what this needs is on this server."""
    try:
        import dbus, gi  # noqa: F401
    except ImportError:
        return False
    return os.path.isdir('/usr/share/wireplumber') and hasattr(socket, 'BTPROTO_SCO')


def leave_channel(on):
    """Have the sound system leave the hands-free channel to this program, or take it back. Whether that changed."""
    is_on = os.path.exists(CONF)
    if on == is_on:
        return False
    if on:
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        with open(CONF, 'w') as f:
            f.write(SETTING)
    else:
        os.remove(CONF)
        for d in (os.path.dirname(CONF), os.path.dirname(os.path.dirname(CONF))):
            try:
                os.rmdir(d)  # only when nothing else is in it
            except OSError:
                break
    return True


# ---------------------------------------------------------------- talking to the speaker

class Gateway:
    """The phone's side of a hands-free channel, as far as a speaker needs it."""
    FEATURES = 4 | 32 | 64  # voice recognition; can reject a call, tells about calls

    def __init__(self, sock, press, stop=lambda: None, battery=lambda n: None):
        self.s, self.press, self.stop, self.battery, self.buf, self.lock = sock, press, stop, battery, b'', threading.Lock()

    def send(self, *lines):
        with self.lock:
            for l in lines:
                self.s.sendall(b'\r\n' + l.encode() + b'\r\n')

    def run(self):
        try:
            while d := self.s.recv(1024):
                self.buf = (self.buf + d)[-4096:]
                while m := re.search(rb'[\r\n]', self.buf):
                    l, self.buf = self.buf[:m.start()], self.buf[m.end():]
                    if l.strip():
                        self.line(l.decode('ascii', 'replace').strip())
        except OSError:
            pass

    def line(self, l):
        c = re.sub(r'\s', '', l.upper())
        say = {'AT+CIND=?': '+CIND: ("service",(0,1)),("call",(0,1)),("callsetup",(0-3)),("callheld",(0-2)),("signal",(0-5)),("roam",(0,1)),("battchg",(0-5))',
               'AT+CIND?': '+CIND: 1,0,0,0,5,0,5', 'AT+CHLD=?': '+CHLD: (0,1,2,3)', 'AT+BIND=?': '+BIND: (2)', 'AT+BIND?': '+BIND: 2,1',
               'AT+COPS?': '+COPS: 0,0,"Homewave"', 'AT+APLSIRI?': '+APLSIRI:1'}.get(c)
        if c.startswith('AT+BRSF='):
            say = f'+BRSF: {self.FEATURES}'
        elif c.startswith('AT+XAPL='):
            say = '+XAPL=iPhone,7'  # many tell their battery level only this way, besides the standard one (BIEV)
        elif c.startswith(('ATD', 'AT+BLDN')):  # there is nobody to call
            return self.send('ERROR')
        elif m := re.match(r'AT\+BIEV=2,(\d+)$', c):
            self.battery(min(100, int(m[1])))
        elif m := re.match(r'AT\+IPHONEACCEV=\d+,(.+)$', c):
            v = m[1].split(',')
            for k, n in zip(v[::2], v[1::2]):
                if k == '1' and n.isdigit():
                    self.battery(min(100, (int(n) + 1) * 10))
        self.send(*([say] if say else []), 'OK')
        if c in ('AT+BVRA=1', 'AT+CKPD=200'):  # the second: the one button of older headsets
            self.press()
        elif c == 'AT+BVRA=0':  # pressed again: enough
            self.stop()


class Listener:
    """Tells from the sound itself when someone has begun to speak and when they are done."""
    FRAME = 240  # samples: 30 ms
    WAIT, PAUSE, LONGEST = 5.0, 1.0, 12.0  # seconds: for a first word, of silence that ends it, at the very most

    def __init__(self):
        self.rest, self.levels, self.t, self.spoken, self.quiet = b'', collections.deque(maxlen=100), 0.0, 0.0, 0.0

    def hear(self, data):
        """More sound. '' to go on, 'done' when someone spoke and stopped, 'nothing' when nobody did."""
        self.rest += data
        n = self.FRAME * 2
        while len(self.rest) >= n:
            f, self.rest = array.array('h', self.rest[:n]), self.rest[n:]
            mean = sum(f) / len(f)
            level = math.sqrt(sum((x - mean) ** 2 for x in f) / len(f))
            self.levels.append(level)
            self.t += .03
            low = sorted(self.levels)[len(self.levels) // 5]
            if level > max(180, min(low * 3, 1500)):
                self.spoken, self.quiet = self.spoken + .03, 0.0
            else:
                self.quiet += .03
                if self.spoken < .2 and self.quiet > .5:
                    self.spoken = 0.0  # a click or a bump
            if self.spoken >= .2 and self.quiet >= self.PAUSE or self.t >= self.LONGEST:
                return 'done' if self.spoken >= .2 else 'nothing'
            if not self.spoken and self.t >= self.WAIT:
                return 'nothing'
        return ''


def tone(up=True):
    """A short sign that it listens (up), or that it heard nothing."""
    out = array.array('h')
    for f in ((660, 880) if up else (660, 440)):
        out.extend(int(5000 * math.sin(2 * math.pi * f * i / RATE) * min(1, i / 80, (720 - i) / 80)) for i in range(720))
    return out.tobytes()


def louder(pcm):
    """In place: as loud as it goes, up to 20 times; a speaker across the room hears little. Then it is easier to understand."""
    a = memoryview(pcm).cast('h')
    top = max(max(a, default=0), -min(a, default=0))
    k = min(20, 24000 / top) if top > 60 else 1
    if k > 1.2:
        for i in range(len(a)):
            a[i] = int(a[i] * k)
    a.release()


def wav(pcm):
    return struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36 + len(pcm), b'WAVE', b'fmt ', 16, 1, 1, RATE, 2 * RATE, 2, 16, b'data', len(pcm))


def listen(mic, stopped):
    """Read the microphone until someone has spoken. The sound (a bytearray), or None."""
    ear, pcm, play = Listener(), bytearray(), tone()
    mic.settimeout(3)
    end, what = time.monotonic() + Listener.LONGEST + 3, ''
    while not what and not stopped.is_set() and time.monotonic() < end:
        d = mic.recv(1024)
        if not d:
            break
        # the speaker expects as much sound back as it sends: the tone first, then silence
        mic.send(play[:len(d)].ljust(len(d), b'\0'))
        play = play[len(d):]
        if not play:  # its own tone is not listened to
            pcm += d[:len(d) // 2 * 2]
            what = ear.hear(d)
    if what == 'done' or stopped.is_set() and ear.spoken >= .2:
        return pcm
    pcm[:] = bytes(len(pcm))
    return None


# ---------------------------------------------------------------- doing what was asked, as the page does

def ask(path, data=b''):
    r = urllib.request.Request(radiocfg.web_url() + path, data, {'X-Homewave-Key': pinlock.local_key(), 'Content-Type': 'application/octet-stream'}, method='POST')
    with urllib.request.urlopen(r, timeout=60, context=ssl._create_unverified_context()) as a:
        return json.loads(a.read() or b'{}')


def request(pcm):
    """What was said is done, and the answer is spoken on the speaker."""
    louder(pcm)
    body = bytearray(wav(pcm)) + pcm
    pcm[:] = bytes(len(pcm))
    try:
        r = ask('voice', body)
    finally:
        body[:] = bytes(len(body))
    ok = 1
    for a in r.get('acts') or []:
        if FAILED.search(ask(a).get('status') or ''):
            ok = 0
            break
    if r.get('k'):
        ask(f"voicesay?at=speaker&ok={ok}&k={urllib.parse.quote(r['k'])}")
    return r


class Speaker:
    """One speaker with its channel open."""

    def __init__(self, mac, sock, microphone):
        self.mac, self.microphone, self.busy, self.stopped = mac, microphone, threading.Lock(), threading.Event()
        self.gw = Gateway(sock, self.pressed, self.stopped.set, self.battery)
        threading.Thread(target=self.gw.run, daemon=True).start()

    def battery(self, n):
        try:
            d = json.load(open(BATTERY))
        except (OSError, ValueError):
            d = {}
        d[self.mac] = n
        with open(BATTERY + '.tmp', 'w') as f:
            json.dump(d, f)
        os.replace(BATTERY + '.tmp', BATTERY)

    def pressed(self):
        threading.Thread(target=self.talk, daemon=True).start()

    def talk(self):
        if not self.busy.acquire(blocking=False):
            return
        pcm = None
        try:
            self.stopped.clear()
            ask('voiceon')
            try:
                mic = self.microphone(self.mac)
                try:
                    pcm = listen(mic, self.stopped)
                    if pcm is None:
                        mic.send(tone(False)[:1000])
                finally:
                    mic.close()
            finally:
                ask('voiceoff')
                self.gw.send('+BVRA: 0')
            if pcm:
                time.sleep(.4)  # the speaker goes back to playing music
                request(pcm)
        except Exception as e:
            print('voice button:', type(e).__name__, getattr(e, 'strerror', '') or '', flush=True)
        finally:
            if pcm:
                pcm[:] = bytes(len(pcm))
            self.busy.release()


def bluetooth_microphone(mac):
    s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_SCO)
    s.settimeout(8)
    try:
        s.connect(mac)
    except OSError:
        s.close()
        raise
    return s


def main():
    import dbus, dbus.mainloop.glib, dbus.service
    from gi.repository import GLib
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus, loop, open_ = dbus.SystemBus(), GLib.MainLoop(), {}
    signal.signal(signal.SIGTERM, lambda *a: loop.quit())

    class Profile(dbus.service.Object):
        @dbus.service.method('org.bluez.Profile1', in_signature='oha{sv}', out_signature='')
        def NewConnection(self, path, fd, props):
            s = socket.socket(fileno=fd.take())
            s.setblocking(True)
            mac = str(path).rsplit('dev_', 1)[-1].replace('_', ':')
            open_[str(path)] = (Speaker(mac, s, bluetooth_microphone), s)
            print('voice button: ready on', mac, flush=True)

        @dbus.service.method('org.bluez.Profile1', in_signature='o', out_signature='')
        def RequestDisconnection(self, path):
            x = open_.pop(str(path), None)
            if x:
                x[1].close()

        @dbus.service.method('org.bluez.Profile1', in_signature='', out_signature='')
        def Release(self):
            loop.quit()

    Profile(bus, '/homewave/handsfree')
    dbus.Interface(bus.get_object('org.bluez', '/org/bluez'), 'org.bluez.ProfileManager1').RegisterProfile(
        '/homewave/handsfree', AG, dbus.Dictionary({'Name': 'Homewave voice', 'Version': dbus.UInt16(0x0107), 'Features': dbus.UInt16(4), 'AutoConnect': True,
                                                    'RequireAuthentication': False, 'RequireAuthorization': False}, signature='sv'))
    objects = dbus.Interface(bus.get_object('org.bluez', '/'), 'org.freedesktop.DBus.ObjectManager')

    def look():
        """Speakers that were connected before this program came: open their channel. One that connects later does so itself."""
        try:
            for path, i in objects.GetManagedObjects().items():
                d = i.get('org.bluez.Device1') or {}
                if not d.get('Connected'):
                    open_.pop(str(path), None)
                elif HF in d.get('UUIDs', []) and str(path) not in open_:
                    dbus.Interface(bus.get_object('org.bluez', path), 'org.bluez.Device1').ConnectProfile(HF, reply_handler=lambda: None, error_handler=lambda e: None)
        except dbus.DBusException:
            pass
        return True
    GLib.timeout_add_seconds(2, lambda: look() and False)
    GLib.timeout_add_seconds(30, look)
    loop.run()


if __name__ == '__main__':
    main()
