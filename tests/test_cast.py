"""Google Cast speakers: found, played on without loss, paused, taken over, and out of the way of everyone without one."""
import json, os, sys, tempfile, shutil, time, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'src/opt/homewave'), HERE]
import googlecast as gc, radiocfg
from fakecast import Device
from harness import Sandbox, WebPlayer

# a made-up PipeWire: a file per output and one that says whether something plays
PACTL = r'''#!/usr/bin/python3
import json, os, sys
D, a = os.environ['CASTDIR'], sys.argv[1:]
open(D + '/calls', 'a').write(' '.join(a) + '\n')
s = sorted(x[5:] for x in os.listdir(D) if x.startswith('sink-'))
if a[:1] == ['load-module']:
    n = next(x[10:] for x in a if x.startswith('sink_name='))
    open(D + '/sink-' + n, 'w').write('100')
elif a[:1] == ['unload-module']:
    os.remove(D + '/sink-' + s[int(a[1])])
elif a == ['list', 'short', 'modules']:
    for i, n in enumerate(s):
        print(f'{i}\tmodule-null-sink\tsink_name={n} rate=44100')
elif a == ['list', 'short', 'sinks']:
    for i, n in enumerate(s):
        print(f'{i}\t{n}\tPipeWire\ts32le 2ch 44100Hz\tRUNNING')
elif a[-1:] == ['sink-inputs'] and '-f' in a:
    print(json.dumps([{'index': 9, 'sink': i, 'corked': not os.path.exists(D + '/plays')} for i, n in enumerate(s) if n.startswith('cast_sink')]))
elif a[:1] == ['get-sink-volume']:
    print('Volume: front-left: 1 / ' + open(D + '/sink-' + a[1]).read() + '% / 0 dB')
elif a[:1] == ['set-sink-volume']:
    open(D + '/sink-' + a[1], 'w').write(a[2].rstrip('%'))
'''
# the sound: a count, 24 bits in the upper part, so every lost or changed sample shows
PAREC = r'''#!/usr/bin/python3
import struct, sys, time
n, t = 0, time.time()
while True:
    sys.stdout.buffer.write(b''.join(struct.pack('<ii', (i * 7919 % 8388608) << 8, -(i % 8388608) << 8) for i in range(n, n + 2205)))
    sys.stdout.buffer.flush()
    n += 2205
    time.sleep(max(0, t + n / 44100 - time.time()))
'''


class Cast(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='homewave-test-')
        self.addCleanup(shutil.rmtree, self.d, True)
        for n, t in (('pactl', PACTL), ('parec', PAREC)):
            open(f'{self.d}/{n}', 'w').write(t)
            os.chmod(f'{self.d}/{n}', 0o755)
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        os.environ.update(PATH=self.d + ':' + os.environ['PATH'], CASTDIR=self.d)
        self.paused, self.said = [], []

    def start(self, **kw):
        self.dev = Device(self.d, gc, **kw)
        self.addCleanup(self.dev.close)
        self.p = gc.Player(lambda: (self.paused.append(1), self.plays(False)), self.said.append, port=0)
        self.addCleanup(self.p.tick, None)
        self.near = gc.parse(self.dev.line)
        self.p.outputs({'abcd12': 'Living'}, self.near)

    def plays(self, on):
        open(self.d + '/plays', 'w').close() if on else os.path.exists(self.d + '/plays') and os.remove(self.d + '/plays')

    def until(self, ok, seconds=8, key='abcd12'):
        end = time.time() + seconds
        while time.time() < end:
            self.p.tick(key)
            if ok():
                return
            time.sleep(.05)
        self.fail('it did not happen: ' + str(([k for k, _, _ in self.dev.log], self.said, self.p.status)))

    def run_for(self, seconds, key='abcd12'):
        end = time.time() + seconds
        while time.time() < end:
            self.p.tick(key)
            time.sleep(.05)

    def volume(self, v=None):
        f = self.d + '/sink-cast_sink.abcd12'
        if v is not None:
            open(f, 'w').write(str(v))
        return int(open(f).read())

    def test_finding(self):
        out = ('+;eth0;IPv4;x;_googlecast._tcp;local\n'
               '=;eth0;IPv6;x;_googlecast._tcp;local;x.local;fe80::1;8009;"id=11" "fn=Six" "ca=4"\n'
               '=;eth0;IPv4;x;_googlecast._tcp;local;x.local;10.0.0.5;8009;"id=1a-2b" "md=Chromecast Audio" "fn=Küche; oben" "ca=2052"\n'
               '=;eth0;IPv4;y;_googlecast._tcp;local;y.local;10.0.0.6;32187;"id=99" "md=Google Cast Group" "fn=All" "ca=199204"\n'
               '=;eth0;IPv4;z;_googlecast._tcp;local;z.local;10.0.0.7;8009;"id=77" "fn=Camera" "ca=8"\n')
        self.assertEqual(gc.parse(out), {'1a2b': {'name': 'Küche; oben', 'model': 'Chromecast Audio', 'ip': '10.0.0.5', 'port': 8009},
                                         '99': {'name': 'All', 'model': 'Google Cast Group', 'ip': '10.0.0.6', 'port': 32187}})
        for n in (0, 1, 127, 128, 300, 70000):  # what is packed comes out the same
            self.assertEqual(gc.unpack(gc.pack('a', 'b', 'c', {'x': 'é' * n})[4:]), ('a', 'b', 'c', {'x': 'é' * n}))

    def test_every_sample_arrives(self):
        self.start()
        self.plays(True)
        self.until(lambda: len(self.dev.sound) > 44100 * 8 * 2)
        self.assertEqual(self.dev.type, 'audio/flac')
        got = self.dev.sound[:44100 * 8 * 2]
        import struct
        # from sample 1: the first one is silent, and silence before a song is not sent
        want = b''.join(struct.pack('<ii', (i * 7919 % 8388608) << 8, -(i % 8388608) << 8) for i in range(1, 44100 * 2 + 1))
        self.assertTrue(got == want, 'the sound was changed on its way')
        self.assertEqual((self.dev.loads, self.p.status), (1, {}))
        self.assertEqual(self.dev.said('LOAD')[0]['media']['contentType'], 'audio/flac')

    def test_pause_stops_at_once_and_the_speaker_is_freed_later(self):
        self.start()
        self.plays(True)
        self.until(lambda: self.dev.state == 'PLAYING')
        self.plays(False)
        t = time.time()
        self.until(lambda: self.dev.state == 'IDLE')
        self.assertLess(time.time() - t, 2)
        self.assertEqual(gc.FEEDS, {})
        self.assertEqual(self.dev.app, gc.APP_ID)  # still ready, to play on quickly
        self.plays(True)
        self.until(lambda: self.dev.state == 'PLAYING')
        self.assertEqual((self.dev.loads, len(self.dev.said('LAUNCH'))), (2, 1))
        self.plays(False)
        self.run_for(1)
        self.p.silent -= gc.IDLE
        self.until(lambda: self.dev.app is None)
        self.assertIsNone(self.p.link)

    def test_volume_both_ways(self):
        self.start(volume=.4)
        # the volume is the speaker's: PipeWire must not turn down what is sent as well
        self.assertIn('monitor.channel-volumes=false', open(self.d + '/calls').read())
        self.assertEqual(self.volume(), 100)
        self.plays(True)
        self.until(lambda: self.volume() == 40)  # as loud as the speaker was, never suddenly at full volume
        self.assertEqual(self.dev.said('SET_VOLUME'), [])
        self.volume(25)
        self.until(lambda: self.dev.volume == .25)
        self.dev.volume = .6
        self.dev.status()
        self.until(lambda: self.volume() == 60)
        self.run_for(.5)
        self.assertEqual(len(self.dev.said('SET_VOLUME')), 1)

    def test_stopped_or_taken_over_on_the_speaker_pauses_the_radio(self):
        self.start()
        self.plays(True)
        self.until(lambda: self.dev.state == 'PLAYING')
        self.dev.app = 'YOUTUBE'
        self.dev.status()
        self.until(lambda: self.paused)
        self.run_for(1.5)
        self.assertEqual((len(self.paused), len(self.dev.said('LAUNCH'))), (1, 1))  # and Homewave does not take it back

    def test_paused_on_the_speaker(self):
        self.start()
        self.plays(True)
        self.until(lambda: self.dev.state == 'PLAYING')
        self.dev.playing('PAUSED')
        self.until(lambda: self.paused)
        self.run_for(1)
        self.assertEqual(len(self.paused), 1)

    def test_a_closed_port_is_said(self):
        self.start(fetch=False)
        self.plays(True)
        self.until(lambda: self.p.loaded)
        self.p.loaded -= 11
        self.until(lambda: 'firewall' in self.p.status.get('abcd12', ''))
        self.assertGreater(self.p.retry, time.time() + 3)

    def test_a_lost_connection_is_made_again(self):
        self.start()
        self.plays(True)
        self.until(lambda: self.dev.state == 'PLAYING')
        self.dev.conn.close()
        self.until(lambda: self.p.link is None)
        self.p.retry = 0
        self.until(lambda: self.dev.loads == 2 and self.dev.state == 'PLAYING')

    def test_only_the_speaker_gets_the_stream(self):
        self.start()
        self.plays(True)
        self.until(lambda: self.dev.state == 'PLAYING')
        at = 'http://127.0.0.1:%d' % self.p.srv.server_port
        for path in ('/', '/x.flac', '/api/state'):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(at + path, timeout=5)
        self.p.feed.ip = '10.9.9.9'
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(self.dev.url, timeout=5)

    def test_another_speaker_frees_this_one(self):
        self.start()
        self.plays(True)
        self.until(lambda: self.dev.state == 'PLAYING')
        self.p.tick(None)
        time.sleep(.3)
        self.assertEqual((self.dev.app, self.p.link, gc.FEEDS), (None, None, {}))

    def test_outputs_come_and_go(self):
        self.start()
        self.assertEqual(list(gc.sinks()), ['abcd12'])
        self.p.outputs({'abcd12': 'Living'}, {})
        self.assertEqual(list(gc.sinks()), ['abcd12'])  # one search without it says nothing
        self.p.missing['abcd12'] -= gc.LOST + 1
        self.p.outputs({'abcd12': 'Living'}, {})
        self.assertEqual(gc.sinks(), {})
        self.p.outputs({'abcd12': 'Living'}, self.near)
        self.p.outputs({}, self.near)
        self.assertEqual(gc.sinks(), {})

    def test_late_reader_gets_a_stream_that_starts_right(self):
        head = b'fLaC' + b'\x00\x00\x00\x22' + b'i' * 34 + b'\x84\x00\x00\x05' + b'hello'
        self.assertEqual(gc.flac_head(head + b'\xff\xf8sound'), head)


class Page(unittest.TestCase):
    def test_add_pick_rename_remove(self):
        b = Sandbox(stations={'jazz': ['Jazz']})
        self.addCleanup(b.close)
        os.makedirs(b.dir + '/pw')
        b.env['CASTDIR'] = b.dir + '/pw'
        b.stub('pactl', PACTL)
        b.stub('avahi-browse', '#!/bin/sh\n[ "$2" = _googlecast._tcp ] && sleep 1 && cat <<X\n'
               '=;eth0;IPv4;x;_googlecast._tcp;local;x.local;127.0.0.1;9;"id=AB-12" "md=Nest Mini" "fn=Kitchen speaker" "ca=4"\nX\n')
        b.write('speakers.json', {'Bose': 'AA:BB:CC:DD:EE:01'})
        web = WebPlayer(b)
        self.addCleanup(web.close)
        took, d = [], {'cast': []}
        while not d['cast'] and len(took) < 30:  # the page asks every few seconds, and does not wait for the search, which takes one
            t = time.time()
            d = json.loads(web.get('/api/bt'))
            took.append(time.time() - t)
            time.sleep(.2)
        self.assertLess(max(took), .8, took)
        self.assertEqual([(x['mac'], x['name']) for x in d['cast']], [('cast:AB12', 'Kitchen speaker')])
        self.assertNotIn('cast_sink', open(b.dir + '/pw/calls').read())  # nothing is made before one is added
        self.assertEqual(web.post('btadd?mac=cast:nope&name=X')['status'], 'This speaker is not found on the network')
        self.assertEqual(web.post('btadd?mac=cast:AB12&name=Kitchen')['status'], 'Added Kitchen')
        self.assertEqual(b.read('speakers.json')['Kitchen'], 'cast:AB12')
        d = json.loads(web.get('/api/bt'))
        self.assertEqual((d['cast'], [(x['name'], x['kind'], x['connected']) for x in d['speakers']][1]), ([], ('Kitchen', 'cast', True)))
        self.assertEqual(web.post('spk/Kitchen')['status'], 'Speaker: Kitchen')
        self.assertEqual(json.loads(web.get('/api/state'))['spkk']['Kitchen'], 'cast')
        self.assertIn("('7683', 'tcp'", b.python('import netports; print(netports.needed(1))'))
        web.post('btrename?mac=cast:AB12&name=Cook')
        self.assertEqual(b.read('speakers.json')['Cook'], 'cast:AB12')
        web.post('btremove?mac=cast:AB12')
        self.assertEqual(list(b.read('speakers.json')), ['Bose'])
        for _ in range(60):
            if not os.path.exists(b.dir + '/pw/sink-cast_sink.AB12'):
                break
            time.sleep(.1)
        self.assertFalse(os.path.exists(b.dir + '/pw/sink-cast_sink.AB12'))
        self.assertNotIn('7683', b.python('import netports; print(netports.needed(1))'))


if __name__ == '__main__':
    unittest.main()
