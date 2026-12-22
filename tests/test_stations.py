"""Stations hold the right songs, in the right order."""
import json, os, shutil, subprocess, unittest, urllib.parse
from harness import Plex, Sandbox, WebPlayer, track

TRACKS = [track(1, 'Zed', 'Late', 2, 1975), track(2, 'Zed', 'Late', 1, 1975), track(3, 'Abe', 'Early', 1, 1972),
          track(4, 'Abe', 'New', 1, 1999), track(5, 'Moe', 'Rock', 1, 1974, 'Rock')]
F = {int(t['key']): t['file'] for t in TRACKS}
IN_ORDER = {'libs': 'all', 'resume': False, 'order': 'album'}


class Stations(unittest.TestCase):
    def setUp(self):
        self.plex = Plex(TRACKS, {'7': [1, 4, 3, 1, 2]})
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, years={t['file']: [0, t['year']] for t in TRACKS}, stations={
            'seventies': ['years:1970-1979'], 'seventies in order': ['years:1970-1979'],
            'jazz in order': ['Jazz', 'years:1970-1979'], 'all in order': ['*'],
            'adventure': ['ordered:7'], 'adventure in order': ['ordered:7'],
            'plex list': ['playlist:7'], 'plex list in order': ['playlist:7']},
            opts={k: IN_ORDER for k in ('seventies in order', 'jazz in order', 'all in order', 'adventure in order',
                                        'plex list in order')})
        self.addCleanup(self.box.close)

    def test_year_rule_shuffled(self):
        self.assertEqual(sorted(self.box.build('seventies')), sorted([F[1], F[2], F[3], F[5]]))

    def test_year_rule_in_order(self):
        self.assertEqual(self.box.build('seventies in order'), [F[3], F[5], F[2], F[1]])

    def test_genre_and_year_rule_in_order(self):
        self.assertEqual(self.box.build('jazz in order'), [F[3], F[2], F[1]])

    def test_whole_library_in_order(self):
        self.assertEqual(self.box.build('all in order'), [F[3], F[4], F[5], F[2], F[1]])

    def test_saved_list_keeps_its_order_and_repeats(self):
        self.assertEqual(self.box.build('adventure'), [F[1], F[4], F[3], F[1], F[2]])

    def test_saved_list_keeps_its_order_with_in_order_on(self):
        self.assertEqual(self.box.build('adventure in order'), [F[1], F[4], F[3], F[1], F[2]])

    def test_plex_playlist_has_each_song_once(self):
        self.assertEqual(sorted(self.box.build('plex list')), sorted([F[1], F[2], F[3], F[4]]))

    def test_plex_playlist_in_order_is_album_by_album(self):
        self.assertEqual(list(dict.fromkeys(self.box.build('plex list in order'))), [F[3], F[4], F[2], F[1]])



class Named(unittest.TestCase):
    """Artists and albums in a station, next to genres."""
    T = [track(1, 'Earth, Wind & Fire', 'Hits', 1, 1978), track(2, 'Abe', 'Early', 1, 1972), track(3, 'Abe', 'Hits', 1, 1999),
         track(4, 'Various Artists', 'Mix', 1, 1980, 'Pop', by='Abe feat. Zoe'), track(5, 'Various Artists', 'Mix', 2, 1980, 'Pop', by='Abel'),
         track(6, 'Moe', 'Rock', 1, 1974, 'Rock'), track(7, 'Abel', 'Other', 1, 1990, 'Pop')]

    def setUp(self):
        self.plex = Plex(self.T)
        self.addCleanup(self.plex.close)
        st = {'one': ['artist:Abe'], 'comma': ['artist:Earth, Wind & Fire'], 'album': ['album:Hits~Abe'], 'mixed': ['Rock', 'album:Hits~abe'],
              'old': ['artist:Abe', 'years:1970-1989'], 'without': ['Jazz', '-artist:Abe'], 'less one': ['artist:Abe', '-album:Early~Abe'],
              'gone': ['Rock', 'artist:Nobody'], 'all but': ['years:1900-2030', '-artist:Abe']}
        self.box = Sandbox(self.plex.url, years={t['file']: [0, t['year']] for t in self.T}, stations=st, config={'plex_plays': False})
        self.addCleanup(self.box.close)

    def test_songs(self):
        for name, want in (('one', [2, 3, 4]), ('comma', [1]), ('album', [3]), ('mixed', [3, 6]), ('old', [2, 4]), ('without', [1]),
                           ('less one', [3, 4]), ('gone', [6]), ('all but', [1, 5, 6, 7])):
            got = self.box.build(name)
            self.assertEqual(sorted(want), sorted(int(f.rsplit('song', 1)[1][:-5]) for f in got), name)

    def test_names_with_a_comma(self):
        self.assertEqual(['Wind%20%26%20Fire', 'Maniacs', 'Abe'], json.loads(self.box.python(
            "import radiocfg, json; print(json.dumps([radiocfg._part(x) for x in ('Earth, Wind & Fire', '10,000 Maniacs', 'Abe')]))")))

    def test_picked_in_the_editor(self):
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        find = lambda q: [x[0] for x in json.loads(web.get('/api/named?q=' + q))]
        self.assertEqual(['artist:Abe', 'artist:Abel', 'album:Early~Abe', 'album:Hits~Abe', 'album:Other~Abel'], find('abe'))
        self.assertEqual(['album:Hits~Abe', 'album:Hits~Earth, Wind & Fire'], sorted(find('hits')))
        self.assertEqual([], find('a'))
        r = json.loads(web.get('/api/stsave', {'name': 'Mine', 'spec': ['artist:Abe', '-album:Early~Abe', 'Rock'], 'opts': {}}))
        self.assertEqual(3, r.get('tracks'), r)
        self.assertEqual(['artist:Abe', 'Rock', '-album:Early~Abe'], self.box.read('stations.json')['mine'])
        self.assertTrue(json.loads(web.get('/api/station?name=mine'))['editable'])



class Asked(unittest.TestCase):
    """Plex is asked for the songs a station needs, not for whole genres to leave out, and the station is the same."""

    def songs(self, many):
        """Four songs of each kind to look at, among MANY others; 'own' is the genre of the song itself, when not its album's."""
        kinds = [dict(genre='Jazz'), dict(genre='Jazz', own=None), dict(genre='Jazz', own='Rock'), dict(genre='Rock', own='Jazz'), dict(genre='Rock'),
                 dict(genre='Rock', styles=['Swing']), dict(genre='Pop', styles=['Swing', 'Lounge']), dict(genre='Pop', own=None, styles=['Lounge'], rating=10)]
        out = [dict(track(8 * n + i + 1, f'Artist {i}', 'Album', n, 1990), **k) for i, k in enumerate(kinds) for n in range(4)]
        return out + [track(100 + i, 'Many', f'Album {i // 20}', i, 1990) for i in range(many)]

    def kinds(self, spec, plex):
        """Which kinds (0 to 7) a station has, all four songs of each, or 'Many' for the others."""
        box = Sandbox(plex.url, stations={'mine': spec})
        self.addCleanup(box.close)
        got = [f.split('/')[2] for f in box.build('mine')]
        self.assertTrue(all(got.count(a) == 4 for a in set(got) - {'Many'}), got)
        return sorted({a.removeprefix('Artist ') for a in got})

    def test_the_same_station_whatever_plex_can_do(self):
        for many, one_filter in ((0, False), (1200, False), (1200, True)):  # few and many songs; and a Plex that takes one of two genre filters
            plex = Plex(self.songs(many), one_filter=one_filter)
            self.addCleanup(plex.close)
            m = ['Many'] if many else []
            for spec, want in ((['Jazz'], ['0', '1', '3'] + m),  # a song with a genre of its own goes by that
                               (['Rock', '-Jazz'], ['4', '5']),  # left out: by the song's genre and by the album's
                               (['style:Swing', '-Rock'], ['6']), (['Jazz', 'style:Lounge', '-style:Swing'], ['0', '1', '3', '7'] + m),
                               (['rating:=5'], ['7']), (['rating:=5', '-style:Lounge'], [])):
                if want:
                    self.assertEqual(want, self.kinds(spec, plex), (spec, many, one_filter))

    def test_few_songs_are_sent_for_a_small_station(self):
        plex = Plex(self.songs(1500))
        self.addCleanup(plex.close)
        for spec, most in ((['Rock', '-Jazz'], 60), (['rating:=5'], 10), (['Jazz'], 1600)):
            plex.sent = 0
            self.kinds(spec, plex)
            self.assertLessEqual(plex.sent, most, spec)


class Refresh(unittest.TestCase):
    """The nightly rebuild: every station once, one or two at a time, and a line for each."""

    def test_every_station_and_what_was_missing(self):
        plex = Plex(TRACKS)
        self.addCleanup(plex.close)
        box = Sandbox(plex.url, stations={'jazz': ['Jazz'], '_genre': ['genre'], 'it\'s "rock" & $HOME': ['Rock', 'Polka'], 'polka': ['Polka'], 'everything': ['*']})
        self.addCleanup(box.close)
        want = ['  it\'s "rock" & $HOME: not in Plex (skipped): Polka', 'station everything - 5 tracks', 'station it\'s "rock" & $HOME - 1 tracks', 'station jazz - 4 tracks']
        for cores in ('0', '0-3'):
            shutil.rmtree(box.cfg + '/cache', True)
            r = subprocess.run(['taskset', '-c', cores, box.app + '/radio-refresh'], env=box.env, capture_output=True, text=True, timeout=60)
            lines = r.stdout.splitlines()
            self.assertEqual((0, '', want), (r.returncode, r.stderr, sorted(x for x in lines if 'polka' not in x)), cores)
            self.assertEqual(1, sum(x.startswith('station polka - FAILED: ') for x in lines), lines)
            self.assertEqual(lines.index(want[2]) + 1, lines.index(want[0]))  # what was missing stands below its station
            self.assertEqual(['everything.json', 'it-s-rock-home.json', 'jazz.json'], sorted(f for f in os.listdir(box.cfg + '/cache') if f.endswith('.json')))


class Count(unittest.TestCase):
    """The number of songs in the editor is the number the station gets."""

    def test_song_with_two_styles_counts_once(self):
        styles = (['Christmas', 'Holidays'], ['Christmas', 'Holidays'], ['Christmas'], ['Holidays', 'Swing'], [])
        tracks = [dict(track(i, 'Abe', 'Album', i, 1990), styles=s) for i, s in enumerate(styles, 1)]
        plex = Plex(tracks)
        self.addCleanup(plex.close)
        both = ['style:Holidays', 'style:Christmas']
        box = Sandbox(plex.url, years={}, stations={'xmas': both, 'no swing': both + ['-style:Swing']}, config={'plex_plays': False})
        self.addCleanup(box.close)
        web = WebPlayer(box)
        self.addCleanup(web.close)
        count = lambda spec, libs='all': json.loads(web.get('/api/stcount?q=' + urllib.parse.quote(json.dumps({'spec': spec, 'libs': libs}))))['n']
        self.assertEqual(4, count(both))
        self.assertEqual(len(box.build('xmas')), count(both))
        self.assertEqual(3, count(both + ['-style:Swing']))
        self.assertEqual(len(box.build('no swing')), count(both + ['-style:Swing']))
        self.assertEqual(0, count(both, ['99']))  # only a library that is not there
        self.assertIsNone(json.loads(web.get('/api/stcount?q=nonsense'))['n'])


if __name__ == '__main__':
    unittest.main()
