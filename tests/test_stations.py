"""Stations hold the right songs, in the right order."""
import json, unittest, urllib.parse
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
