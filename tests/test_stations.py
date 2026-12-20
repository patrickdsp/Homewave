"""Stations hold the right songs, in the right order."""
import unittest
from harness import Plex, Sandbox, track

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


if __name__ == '__main__':
    unittest.main()
