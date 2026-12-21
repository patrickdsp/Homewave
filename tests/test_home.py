"""The Home page: where to go on from, stations used last, songs played last."""
import json, os, re, unittest

from harness import SRC, Plex, Sandbox, WebPlayer, track


class Home(unittest.TestCase):
    def setUp(self):
        self.tracks = [track(i, 'Ann', 'One', i, 1990) for i in range(1, 5)]
        self.plex = Plex(self.tracks)
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, stations={'tales': ['genre:Jazz'], 'jazz': ['genre:Jazz']},
                           opts={'tales': {'resume': True, 'order': 'album'}})
        self.addCleanup(self.box.close)
        os.makedirs(self.box.cfg + '/cache', exist_ok=True)
        self.files = [t['file'] for t in self.tracks]
        self.box.write('cache/library.json', {'files': self.files, 'titles': {f: f'Ann - song{i}' for i, f in enumerate(self.files, 1)},
                                              'rk': {f: str(i) for i, f in enumerate(self.files, 1)}})

    def home(self):
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        return json.loads(web.get('/api/home'))

    def test_empty(self):
        self.assertEqual(self.home(), {'go': [], 'stations': [], 'covers': {}, 'recent': []})

    def test_places_stations_and_songs(self):
        self.box.write('resume-tales.json', {'station': 'tales', 'path': self.files[1], 'pos': 61.5, 'ts': 5})
        self.box.write('resume-jazz.json', {'station': 'jazz', 'path': self.files[0], 'pos': 9, 'ts': 9})  # does not resume
        self.box.write('recent.json', [{'path': self.files[2], 'title': 'Ann - song3', 'rk': '3', 'station': 'jazz', 'ts': 3},
                                       {'path': '/gone.flac', 'title': 'Gone', 'rk': None, 'station': 'tales', 'ts': 2}])
        h = self.home()
        self.assertEqual([(x['station'], x['sub'], x['pos'], x['rk']) for x in h['go']], [('tales', 'Ann - song2', 61.5, '2')])
        self.assertEqual(h['stations'], ['jazz', 'tales'])
        self.assertEqual([x['t'] for x in h['recent']], ['Ann - song3'])
        self.assertEqual({'jazz'}, set(h['covers']))  # what a station played last is its picture; a song that is gone has none
        self.assertEqual('3', h['covers']['jazz']['rk'])

    def test_live_radio_is_not_gone_on_with(self):
        live = 'homewave://radio/0123456789/live'
        self.box.write('resume-tales.json', {'station': 'tales', 'path': live, 'pos': 900, 'ts': 5})
        self.box.python(f'import sources\nsources.place({live!r}, 900, 5000)')
        self.assertEqual([], self.home()['go'])

    def test_everything_that_played(self):
        """Recently played: songs, podcasts and internet radio, newest first, each with what plays it again."""
        import urllib.parse
        live, ep = 'homewave://radio/0123456789/live', 'homewave://podcasts/0123456789/abcdef0123'
        old = 'homewave://radio/9999999999/live'
        uuid = '00000000-0000-4000-8000-000000000001'
        self.box.write('recent.json', [{'path': live, 'title': 'Test FM', 'uuid': uuid, 'ts': 9}, {'path': ep, 'title': 'Gone', 'ts': 8},
                                       {'path': old, 'title': 'Old FM', 'ts': 7}, {'path': self.files[0], 'title': 'Ann - song1', 'rk': '1', 'ts': 6}])
        r = self.home()['recent']
        self.assertEqual(['Test FM', 'Ann - song1'], [x['t'] for x in r])  # what is no longer there is left out
        self.assertEqual('liveplay?id=' + uuid, r[0]['act'])
        self.assertEqual('song?f=' + urllib.parse.quote(self.files[0], safe=''), r[1]['act'])

    def test_scan_for_speakers(self):
        self.box.stub('bluetoothctl', '#!/bin/sh\ncase "$*" in show) echo "Controller 00:11:22:33:44:55 (public)";; list) echo "Controller 00:11:22:33:44:55 x [default]";; devices) echo "Device AA:BB:CC:DD:EE:01 Kitchen";; esac\n')
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        found = lambda: [x['name'] for x in json.loads(web.get('/api/bt'))['found']]
        self.assertNotIn('Failed', web.post('btscan')['status'])
        self.assertEqual(['Kitchen'], found())
        web.post('bthide?mac=AA:BB:CC:DD:EE:01')
        self.assertEqual([], found())

    def test_taken_out_until_played_again(self):
        self.box.write('resume-tales.json', {'station': 'tales', 'path': self.files[1], 'pos': 61.5, 'ts': 5})
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        go = lambda: [x['station'] for x in json.loads(web.get('/api/home'))['go']]
        self.assertEqual(web.post('homehide?k=station%3Atales')['status'], 'Taken out of Continue listening')
        self.assertEqual(go(), [])
        self.assertEqual(self.box.read('resume-tales.json')['pos'], 61.5)  # the place is kept
        self.box.write('resume-tales.json', {'station': 'tales', 'path': self.files[1], 'pos': 70, 'ts': 9e9})
        self.assertEqual(go(), ['tales'])

    def test_songs_that_could_not_be_played(self):
        import time
        web, d, now = WebPlayer(self.box), self.box.dir, time.time()
        self.addCleanup(web.close)
        self.assertNotIn('skipped', {k for k, v in json.loads(web.get('/api/state')).items() if v})
        os.makedirs(d + '/music/Ann')
        open(d + '/music/Ann/bad.flac', 'w').write('no music')
        old, bad, away = '/old/a/b.flac', d + '/music/Ann/bad.flac', '/nowhere/share/Ann/One/far.flac'
        gone = d + '/music/Ann/gone.flac'
        with open(d + '/radio-skipped', 'w') as f:
            for ts, p in ((now - 4000, old), (now - 30, bad), (now - 20, gone), (now - 10, away), (now - 5, 'homewave://podcasts/x/y')):
                f.write(json.dumps({'ts': int(ts), 'path': p}) + '\n')
            f.write('{"ts": 1, "pa')  # cut short
        for _ in range(50):
            k = json.loads(web.get('/api/state')).get('skipped')
            if k:
                break
            time.sleep(0.1)
        self.assertEqual(k['n'], 4)  # not the one of over an hour ago
        self.assertEqual([w for _, w in k['songs']], ['could not be opened', 'the music folder cannot be reached', 'the file is gone'])
        with open(d + '/radio-skipped', 'w') as f:
            f.write(json.dumps({'ts': int(now), 'path': bad}) + '\n')
        for _ in range(50):
            k = json.loads(web.get('/api/state')).get('skipped')
            if k and k['n'] == 1:
                break
            time.sleep(0.1)
        self.assertEqual(k['songs'][0][1], 'the file cannot be played')

    def test_damaged_files_do_not_break_the_page(self):
        self.box.write('resume-tales.json', ['x'])
        open(self.box.cfg + '/recent.json', 'w').write('{broken')
        self.assertEqual(self.home(), {'go': [], 'stations': [], 'covers': {}, 'recent': []})

    def test_page_parts(self):
        """Every page of the menu exists, and the settings buttons are not taken for pages."""
        s = open(os.path.join(SRC, 'radio-gui'), encoding='utf-8').read()
        pages = {p for v in re.findall(r'data-page="([^"]*)"', s) for p in v.split()}
        self.assertEqual(pages, {'home', 'library', 'stations', 'settings', 'now'})
        self.assertNotIn("querySelectorAll('[data-v]')", s)


if __name__ == '__main__':
    unittest.main()
