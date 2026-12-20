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

    def test_the_same_name_in_two_groups(self):
        self.act('groupadd', n='Ann')
        r = self.web.post('stsave', {'name': 'Funk', 'spec': ['Soul'], 'opts': {}, 'grp': 0})
        self.assertEqual(r['status'], 'There is already a station called Funk in Playlists')
        key = self.web.post('stsave', {'name': 'Funk', 'spec': ['Soul'], 'opts': {'resume': True}, 'grp': 3})['name']
        self.assertEqual(key, 'funk@@same2')
        st = self.box.read('stations.json')
        self.assertEqual((st['funk'], st[key]), (['Funk'], ['Soul']))  # two stations, each with its own songs
        self.assertEqual(self.box.read('station-opts.json'), {key: {'libs': 'all', 'resume': True, 'order': 'shuffle'}})
        d = {s['k']: (s['s'], s['name']) for s in json.loads(self.web.get('/api/state'))['stations']}
        self.assertEqual((d['funk'], d[key], d['jazz']), (('Funk', 'Funk (Playlists)'), ('Funk', 'Funk (Ann)'), ('Jazz', 'Jazz')))
        self.assertIn([key, 'Funk (Ann)'], json.loads(self.web.get('/api/schedule'))['stations'])
        # saved again under its own name it stays what it is; moved to the other it is refused
        self.assertEqual(self.web.post('stsave', {'old': key, 'name': 'funk', 'spec': ['Soul', 'Disco'], 'opts': {}})['name'], key)
        self.assertEqual(self.act('groupset', n=key, g=0), 'There is already a station called Funk in Playlists')
        self.assertEqual(self.act('groupset', n='funk', g=2), 'Funk moved to Stations')
        # its group goes: it comes to the group that has a Funk already
        self.assertIn('1 with (Ann) after the name', self.act('groupdel', i=3))
        st = self.box.read('stations.json')
        self.assertEqual((st['funk'], st['funk (ann)']), (['Funk'], ['Soul', 'Disco']))
        self.assertNotIn(key, st)
        self.assertEqual(self.state()[1]['funk (ann)'], 'Stations')

    def test_names_are_written_right(self):
        self.act('groupadd', n="Ann's DJ stuff")
        self.web.post('stsave', {'name': "ann's mix", 'spec': ['Soul'], 'opts': {}, 'grp': 2})
        self.web.post('stsave', {'name': 'funk', 'spec': ['Soul'], 'opts': {}, 'grp': 3})
        names = [x['name'] for x in json.loads(self.web.get('/api/state'))['stations']]
        self.assertIn("Ann's Mix", names)
        self.assertIn("Funk (Ann's DJ stuff)", names)  # a group's name as it was typed

    def test_rename_to_a_name_of_another_group(self):
        self.assertEqual(self.web.post('stsave', {'old': 'jazz', 'name': 'funk', 'spec': ['Jazz'], 'opts': {}})['name'], 'funk@@same2')
        self.assertIn('cannot be used', self.web.post('stsave', {'old': 'funk', 'name': 'a@@same3', 'spec': ['Jazz'], 'opts': {}})['status'])
        self.web.post('stdel', {'name': 'funk'})
        self.assertEqual([s['name'] for s in json.loads(self.web.get('/api/state'))['stations'] if s['k'].startswith('funk')], ['Funk'])

    def test_deleted_station_and_its_place(self):
        self.act('groupadd', n='Ann')
        self.act('groupset', n='jazz', g=3)
        self.web.post('stdel', {'name': 'jazz'})
        self.assertNotIn('jazz', self.box.read('config.json')['st_groups'])


if __name__ == '__main__':
    unittest.main()
