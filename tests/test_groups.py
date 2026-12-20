"""Station groups: add, rename, remove, and which group a station is shown in."""
import json, unittest, urllib.parse
from harness import Sandbox, WebPlayer


class Groups(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(config={'plex_plays': False, 'st_groups': {'funk': 0}, 'pinned': ['kept']},
                           stations={'funk': ['Funk'], '1980s': ['years:1980-1989'], 'jazz': ['Jazz'], 'kept': ['playlist:8']})
        self.addCleanup(self.box.close)
        self.web = WebPlayer(self.box)
        self.addCleanup(self.web.close)

    def act(self, what, **q):
        return self.web.post(what + '?' + urllib.parse.urlencode(q))['status']

    def state(self):
        d = json.loads(self.web.get('/api/state'))
        names = {g['i']: g['n'] for g in d['groups']}
        return list(names.values()), {s['k']: names[s['g']] for s in d['stations']}

    def test_as_before(self):
        self.assertEqual(self.state(), (['Playlists', 'Decades', 'Stations'],
                                        {'funk': 'Playlists', 'kept': 'Playlists', '1980s': 'Decades', 'jazz': 'Stations'}))

    def test_add_move_rename_remove(self):
        self.assertEqual(self.act('groupadd', n='  Ann  '), 'Added the group Ann')
        self.assertEqual(self.act('groupadd', n='ann'), 'There is already a group with that name')
        self.assertEqual(self.act('groupadd', n=' '), 'Give the group a name')
        self.act('groupadd', n='Bob')
        self.assertEqual(self.act('groupset', n='jazz', g=3), 'Jazz moved to Ann')
        self.act('groupset', n='funk', g=4)
        self.assertEqual(self.act('groupset', n='funk', g=9), 'Unknown station or group')
        self.assertEqual(self.act('groupname', i=3, n='Anna'), 'Group renamed to Anna')
        self.assertEqual(self.act('groupname', i=3, n='Decades'), 'There is already a group with that name')
        self.act('groupdel', i=3)
        names, at = self.state()
        self.assertEqual(names, ['Playlists', 'Decades', 'Stations', 'Bob'])
        self.assertEqual((at['jazz'], at['funk']), ('Stations', 'Bob'))
        self.act('groupadd', n='Cleo')  # takes the free place, without the stations of the one before
        self.assertEqual(self.state()[1]['jazz'], 'Stations')

    def test_standard_groups(self):
        self.act('groupdel', i=1)
        self.act('groupdel', i=0)
        self.assertIn('stays', self.act('groupdel', i=2))
        self.assertEqual(self.state(), (['Stations'], dict.fromkeys(('funk', '1980s', 'jazz', 'kept'), 'Stations')))
        self.act('groupadd', n='decades')  # comes back as it was
        self.assertEqual((self.state()[0], self.state()[1]['1980s']), (['Decades', 'Stations'], 'Decades'))

    def test_deleted_station_and_its_place(self):
        self.act('groupadd', n='Ann')
        self.act('groupset', n='jazz', g=3)
        self.web.post('stdel', {'name': 'jazz'})
        self.assertNotIn('jazz', self.box.read('config.json')['st_groups'])


if __name__ == '__main__':
    unittest.main()
