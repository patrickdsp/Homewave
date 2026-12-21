"""Station pictures: a collage from a station's own covers, or a picture of the user's own."""
import json, os, shutil, subprocess, unittest, urllib.error, urllib.parse

from harness import Plex, Sandbox, WebPlayer, track


def image(colour, kind='mjpeg', size='300x200'):
    return subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=c={colour}:s={size}', '-frames:v', '1', '-f', 'image2pipe', '-c:v', kind, '-'],
                          check=True, capture_output=True).stdout


def looks(data):
    """The size of a picture and the colours of its four quarters."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', 'pipe:0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], input=data, check=True, capture_output=True).stdout
    at = lambda x, y: tuple(c // 64 for c in raw[(y * 600 + x) * 3:][:3])
    return len(raw), [at(x, y) for y in (150, 450) for x in (150, 450)]


@unittest.skipUnless(shutil.which('ffmpeg'), 'needs ffmpeg')
class Pictures(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(i, 'Ann', 'One', i, 1990) for i in range(1, 5)])
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, stations={'jazz': ['genre:Jazz'], 'soul': ['genre:Soul']})
        self.addCleanup(self.box.close)

    def test_collage(self):
        for i, c in enumerate(('red', 'green', 'blue', 'yellow')):
            open(f'{self.box.dir}/{i}.img', 'wb').write(image(c, 'png' if i % 2 else 'mjpeg'))
        out = self.box.python(f'''
import os, stationart
files = [f'/m/{{a}}/{{b}}/{{n}}.flac' for a in range(4) for b in range(2) for n in range(9)]
p = stationart.pick(files)
print(len(p), len({{f.split('/')[2] for f in p[:4]}}))
pic = lambda f: ('image/x', open({self.box.dir!r} + '/' + f.split('/')[2] + '.img', 'rb').read())
print(stationart.make('jazz', files, pic), stationart.make('one', files[:9], pic), stationart.make('none', files, lambda f: 1 / 0))
print(stationart.find('jazz'), stationart.find('none'))
''').split('\n')
        self.assertEqual('8 4', out[0])  # one song of each album, four artists first
        self.assertEqual('True True False', out[1])
        jazz, none = out[2].split()
        self.assertEqual('None', none)
        n, quarters = looks(open(jazz, 'rb').read())
        self.assertEqual(600 * 600 * 3, n)
        self.assertEqual({(3, 0, 0), (0, 1, 0), (0, 0, 3), (3, 3, 0)}, set(quarters))
        self.assertEqual(1, len(set(looks(open(jazz.replace('jazz', 'one'), 'rb').read())[1])))  # one album: one cover

    def test_own_picture(self):
        os.makedirs(self.box.cfg + '/cache/art')
        made = image('green')
        for k in ('jazz', 'soul'):
            open(f'{self.box.cfg}/cache/art/{k}.jpg', 'wb').write(made)
        web = WebPlayer(self.box)
        self.addCleanup(web.close)

        def get(k):
            import ssl, urllib.request
            try:
                return urllib.request.urlopen(web.url + '/api/stationart?k=' + urllib.parse.quote(k), context=ssl._create_unverified_context()).read()
            except urllib.error.HTTPError as e:
                return e.code

        def send(k, data):
            import ssl, urllib.request
            r = urllib.request.Request(web.url + '/api/stpic?name=' + urllib.parse.quote(k), data=data)
            return json.loads(urllib.request.urlopen(r, context=ssl._create_unverified_context()).read())
        self.assertEqual(made, get('jazz'))
        self.assertEqual(404, get('../../token'))
        for bad in (b'no picture', image('red', 'png'), b'\xff\xd8\xff' + b'x' * 99, b'<svg xmlns="http://www.w3.org/2000/svg"/>'):
            self.assertEqual('This picture could not be read', send('jazz', bad)['status'])
        self.assertEqual(made, get('jazz'))
        self.assertIn('no longer exists', send('../jazz', image('red'))['status'])
        v = json.loads(web.get('/api/state'))['picv']
        self.assertTrue(send('jazz', image('red'))['ok'])
        red = get('jazz')
        self.assertEqual((600 * 600 * 3, {(3, 0, 0)}), (looks(red)[0], set(looks(red)[1])))
        self.assertNotEqual(v, json.loads(web.get('/api/state'))['picv'])
        self.assertTrue(json.loads(web.get('/api/station?name=jazz'))['ownpic'])
        # it goes along with a copy and a new name, and away with the station
        copy = json.loads(web.get('/api/stcopy', {'name': 'jazz'}))['name']
        self.assertEqual(red, get(copy))
        r = json.loads(web.get('/api/stsave', {'old': 'jazz', 'name': 'bebop', 'spec': ['genre:Jazz']}))
        self.assertEqual('bebop', r['name'], r)
        self.assertEqual(red, get('bebop'))
        self.assertEqual(404, get('jazz'))
        web.get('/api/stdel', {'name': 'bebop'})
        self.assertFalse(os.path.exists(self.box.cfg + '/art/bebop.jpg'))
        self.assertEqual(red, get(copy))
        send(copy, b'')  # back to a collage; this Plex has no covers
        self.assertEqual(404, get(copy))
        # other music: the old collage is not kept
        web.get('/api/stsave', {'old': 'soul', 'name': 'soul', 'spec': ['genre:Jazz']})
        self.assertEqual(404, get('soul'))


if __name__ == '__main__':
    unittest.main()
