"""Duplicate in the station editor, and Shuffle on stations that play in order."""
import json, socket, threading, unittest, urllib.parse
from harness import Plex, Sandbox, WebPlayer, track

TRACKS = [track(1, 'Zed', 'Late', 1, 1975), track(2, 'Abe', 'Early', 1, 1972), track(3, 'Moe', 'Rock', 1, 1974, 'Rock')]
RULES = ['Jazz', '-Rock', 'years:1970-1979', 'rating:>2']
IN_ORDER = {'libs': ['1'], 'resume': True, 'order': 'album'}


class Duplicate(unittest.TestCase):
    def setUp(self):
        self.plex = Plex(TRACKS, {'7': [1, 3, 2], '8': [1]})
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, years={t['file']: [0, t['year']] for t in TRACKS}, stations={
            'jazz': RULES, '1970s': ['years:1970-1979'], 'adventure': ['ordered:7'], 'kept': ['playlist:8'],
            'everything': ['*'], 'a station with a name of forty characters': ['Jazz'], '_album': ['album']},
            opts={'jazz': IN_ORDER},
            config={'plex_plays': False, 'st_groups': {'jazz': 0}, 'pinned': ['kept'], 'schedule': [['07:00', 'jazz']],
                    'plex_playlists': {'jazz': ['50'], 'adventure': ['7']}})
        self.addCleanup(self.box.close)
        self.web = WebPlayer(self.box)
        self.addCleanup(self.web.close)

    def copy(self, name):
        return self.web.post('stcopy', {'name': name}).get('name')

    def test_copy_has_the_same_rules_options_and_group(self):
        before = self.box.read('stations.json')
        self.assertEqual(self.copy('jazz'), 'jazz (copy)')
        after = self.box.read('stations.json')
        self.assertEqual(after.pop('jazz (copy)'), RULES)
        self.assertEqual(after, before)
        self.assertEqual(self.box.read('station-opts.json'), {'jazz': IN_ORDER, 'jazz (copy)': IN_ORDER})
        c = self.box.read('config.json')
        self.assertEqual(c['st_groups'], {'jazz': 0, 'jazz (copy)': 0})
        self.assertEqual(c['schedule'], [['07:00', 'jazz']])
        self.assertEqual(c['plex_playlists'], {'jazz': ['50'], 'adventure': ['7']})

    def test_deleting_takes_its_song_list_and_place_along(self):
        import os
        for f in ('cache/jazz.json', 'cache/kept.json', 'resume-jazz.json'):
            os.makedirs(os.path.dirname(self.box.cfg + '/' + f), exist_ok=True)
            open(self.box.cfg + '/' + f, 'w').write('{}')
        self.web.post('stdel', {'name': 'jazz'})
        self.assertEqual([os.path.exists(self.box.cfg + '/' + f) for f in ('cache/jazz.json', 'cache/kept.json', 'resume-jazz.json')],
                         [False, True, False])

    def test_copy_changes_on_its_own(self):
        import os
        self.copy('jazz')
        os.makedirs(self.box.cfg + '/cache', exist_ok=True)
        open(self.box.cfg + '/cache/jazz-copy.json', 'w').write('{}')
        r = self.web.post('stsave', {'old': 'jazz (copy)', 'name': 'Only Rock', 'spec': ['Rock'], 'opts': {}})
        self.assertEqual(r['tracks'], 1)
        self.assertEqual([os.path.exists(f'{self.box.cfg}/cache/{f}.json') for f in ('jazz-copy', 'only-rock')], [False, True])
        st = self.box.read('stations.json')
        self.assertEqual((st['jazz'], st['only rock']), (RULES, ['Rock']))
        self.assertEqual(self.box.read('station-opts.json'), {'jazz': IN_ORDER})
        self.web.post('stdel', {'name': 'only rock'})
        self.assertIn('jazz', self.box.read('stations.json'))
        self.assertEqual(self.plex.deleted, [])

    def test_names_stay_apart(self):
        self.assertEqual([self.copy('jazz') for _ in range(3)], ['jazz (copy)', 'jazz (copy 2)', 'jazz (copy 3)'])
        long = self.copy('a station with a name of forty characters')
        self.assertTrue(len(long) <= 40 and long.endswith(' (copy)'), long)

    def test_copy_of_a_decade_stays_with_the_decades(self):
        self.copy('1970s')
        self.assertEqual(self.box.read('config.json')['st_groups']['1970s (copy)'], 1)

    def test_whole_library_and_kept_playlist(self):
        self.assertEqual(self.copy('everything'), 'everything (copy)')
        name = self.copy('kept')
        info = json.loads(self.web.get('/api/station?name=' + urllib.parse.quote(name)))
        self.assertTrue(info['deletable'])  # an ordinary station, unlike the one Plex playlists keeps

    def test_internal_and_unknown_stations(self):
        before = self.box.read('stations.json')
        self.assertIsNone(self.copy('_album'))
        self.assertIsNone(self.copy('nothing'))
        self.assertEqual(self.box.read('stations.json'), before)

    def test_plex_playlist_of_a_saved_list_lasts_as_long_as_its_stations(self):
        self.copy('adventure')
        r = self.web.post('stopts', {'name': 'adventure (copy)', 'rename': 'Journey', 'opts': {}})
        self.assertEqual((r['name'], r['tracks']), ('journey', 3))
        self.web.post('stdel', {'name': 'adventure'})
        self.assertEqual(self.plex.deleted, [])
        self.assertEqual(self.box.read('config.json')['plex_playlists'], {'jazz': ['50'], 'journey': ['7']})
        self.web.post('stdel', {'name': 'journey'})
        self.assertEqual(self.plex.deleted, ['/playlists/7'])

    def test_renaming_a_playlist_station(self):
        self.assertNotIn('tracks', self.web.post('stopts', {'name': 'kept', 'rename': 'other', 'opts': {}}))
        # refused for a name in its own group, fine for one in another group; its Plex playlist goes along
        self.assertNotIn('tracks', self.web.post('stopts', {'name': 'adventure', 'rename': 'everything', 'opts': {}}))
        self.assertEqual(self.web.post('stopts', {'name': 'adventure', 'rename': 'jazz', 'opts': {}})['name'], 'jazz@@same2')
        self.assertEqual(self.box.read('config.json')['plex_playlists'], {'jazz': ['50'], 'jazz@@same2': ['7']})
        self.assertEqual(self.web.post('stopts', {'name': 'jazz@@same2', 'rename': 'trip', 'opts': {}})['tracks'], 3)
        self.assertEqual(self.box.read('config.json')['plex_playlists'], {'jazz': ['50'], 'trip': ['7']})


class Player(threading.Thread):
    """Stands in for mpv: answers on its socket and remembers the list it was given."""

    def __init__(self, box, files):
        super().__init__(daemon=True)
        self.files, self.pos, self.sock = files, 0, socket.socket(socket.AF_UNIX)
        self.sock.bind(box.dir + '/radio-mpv.sock')
        self.sock.listen(16)
        with open(box.dir + '/radio.m3u', 'w') as f:
            f.write('\n'.join(files))
        self.start()

    def run(self):
        while True:
            try:
                conn = self.sock.accept()[0]
            except OSError:
                return
            threading.Thread(target=self.answer, args=(conn,), daemon=True).start()

    def answer(self, conn):
        for line in conn.makefile():
            m = json.loads(line)
            c = m['command']
            data = {'path': self.files[self.pos], 'pid': 1, 'playlist-pos': self.pos, 'playlist-count': len(self.files), 'playlist': [{'filename': f} for f in self.files]}.get(c[1]) if c[0] == 'get_property' else None
            if c[0] == 'playlist-clear':
                self.files = self.files[:1]
            elif c[0] == 'loadlist':
                self.files += open(c[1]).read().split('\n')
            elif c[0] == 'playlist-shuffle':
                self.files = self.files[:1] + self.files[:0:-1]
            try:
                conn.sendall((json.dumps({'request_id': m.get('request_id'), 'data': data, 'error': 'success'}) + '\n').encode())
            except OSError:
                return


class Shuffle(unittest.TestCase):
    FILES = ['/music/b', '/music/c', '/music/a', '/music/d']

    def setUp(self):
        self.box = Sandbox(config={'plex_plays': False}, stations={'list': ['ordered:7'], 'albums': ['Jazz'], 'mix': ['Jazz']},
                           opts={'albums': {'libs': 'all', 'resume': False, 'order': 'album'}})
        self.addCleanup(self.box.close)
        self.player = Player(self.box, list(self.FILES))
        self.addCleanup(self.player.sock.close)
        self.web = WebPlayer(self.box)
        self.addCleanup(self.web.close)

    def press(self, station):
        with open(self.box.cfg + '/station', 'w') as f:
            f.write(station)
        return self.web.post('shuffle')['status']

    def test_stations_in_order(self):
        for station in ('list', 'albums'):
            self.assertEqual(self.press(station), 'Shuffled', station)
            self.assertNotEqual(self.player.files, self.FILES)
            self.assertEqual(self.press(station), 'Shuffle off', station)
            self.assertEqual(self.player.files, self.FILES, station)

    def test_shuffled_station(self):
        self.assertEqual(self.press('mix'), 'Shuffle off')
        self.assertEqual(self.player.files, ['/music/b', '/music/c', '/music/d', '/music/a'])

    def test_an_open_queue_hears_of_every_change(self):
        ver = lambda: json.loads(self.web.get('/api/state'))['qver']
        with open(self.box.cfg + '/station', 'w') as f:
            f.write('mix')
        seen = [ver()]
        self.assertEqual(ver(), seen[0])
        for a in ('shuffle', 'shuffle', 'reshuffle'):
            self.web.post(a)
            seen.append(ver())
        self.assertEqual(len(set(seen)), 4, seen)
        self.web.post('next')
        self.web.post('qplay/1')
        self.assertEqual(ver(), seen[-1])  # another song, the same list

    def test_where_the_queue_starts(self):
        self.player.pos, self.player.files[:] = 50, [f'/music/{i}' for i in range(100)]
        self.assertEqual(47, json.loads(self.web.get('/api/queue'))['start'])
        self.assertEqual(30, json.loads(self.web.get('/api/queue?start=-20&n=80'))['start'])

    def test_where_a_song_comes_from(self):
        place = lambda: json.loads(self.web.get('/api/state'))['place']
        self.player.files[:] = ['/music/New Order/Technique/09 Dream Attack.flac'] * 4
        self.assertEqual(place(), {'lib': 'Music', 'folder': 'New Order/Technique', 'file': '09 Dream Attack.flac'})
        self.player.files[:] = ['/music/loose.mp3'] * 4
        self.assertEqual(place(), {'lib': 'Music', 'folder': '', 'file': 'loose.mp3'})


if __name__ == '__main__':
    unittest.main()
