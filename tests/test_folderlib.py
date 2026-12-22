"""The music folders as libraries: looked through level by level, searched and played, and nothing outside them."""
import json, os, subprocess, unittest, urllib.parse
from harness import Plex, Sandbox, WebPlayer, track


class Look(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plex = Plex([track(1, 'Ann', 'One', 1, 1990)])
        cls.box = Sandbox(cls.plex.url, config={'plex_plays': False}, stations={'_playlist': ['list']})
        cls.top, cls.out = cls.box.dir + '/Old Music', cls.box.dir + '/private'
        for f in ('Rave/2 - Bob - Second.mp3', 'Rave/10 - Bob - Tenth.mp3', 'Rave/Live/Eve - Night.flac', 'Loose Song.mp3', 'Empty/notes.txt', '.hidden/x.mp3'):
            os.makedirs(os.path.dirname(f'{cls.top}/{f}'), exist_ok=True)
            open(f'{cls.top}/{f}', 'w').write('x')
        os.makedirs(cls.out)
        open(cls.out + '/Secret - Song.mp3', 'w').write('x')
        os.symlink(cls.out, cls.top + '/Way out')
        os.symlink(cls.out + '/Secret - Song.mp3', cls.top + '/Rave/linked.mp3')
        cls.box.write('config.json', dict(cls.box.read('config.json'), music_folders=[cls.top]))
        os.makedirs(cls.box.cfg + '/cache', exist_ok=True)
        cls.box.write('cache/library.json', {'files': [cls.top + '/Loose Song.mp3'], 'titles': {cls.top + '/Loose Song.mp3': 'Known - By Plex'}, 'rk': {cls.top + '/Loose Song.mp3': '77'}})
        cls.box.stub('systemctl', '#!/bin/sh\nexit 0\n')
        cls.web = WebPlayer(cls.box)

    @classmethod
    def tearDownClass(cls):
        cls.web.close()
        cls.box.close()
        cls.plex.close()

    def get(self, path, **q):
        return json.loads(self.web.get(f'/api/{path}' + ('?' + urllib.parse.urlencode(q) if q else '')))

    def root(self):
        l = self.get('folderlibs')
        self.assertEqual([x['title'] for x in l], ['Old Music'])
        return l[0]['id']

    def test_level_by_level(self):
        d = self.get('folder', id=self.root())
        self.assertEqual([f['name'] for f in d['folders']], ['Rave'])  # not the empty, the hidden or the linked one
        self.assertEqual([(x['a'], x['t']) for x in d['songs']], [('Known', 'By Plex')])
        d = self.get('folder', id=d['folders'][0]['id'])
        self.assertEqual([(x['a'], x['t']) for x in d['songs']], [('Bob', 'Second'), ('Bob', 'Tenth')])  # 2 before 10
        self.assertEqual([f['name'] for f in d['folders']], ['Live'])

    def test_no_paths_go_out_or_come_in(self):
        r = self.root()
        self.assertNotIn(self.box.dir, self.web.get('/api/folder?id=' + r) + self.web.get('/api/folderlibs') + self.web.get('/api/folderfind?q=bob&id=' + r))
        import hashlib
        for i in (self.out, '/etc', '../..', '', hashlib.sha256(self.out.encode()).hexdigest()[:12]):
            self.assertEqual(self.get('folder', id=i), {'gone': True}, i)
            self.assertIn('not there', self.web.post('folderplay?' + urllib.parse.urlencode({'id': i}))['status'])
        secret = hashlib.sha256((self.out + '/Secret - Song.mp3').encode()).hexdigest()[:12]
        self.assertIn('not there', self.web.post(f'foldersong?id={r}&s={secret}')['status'])

    def test_find(self):
        d = self.get('folderfind', id=self.root(), q='bob')
        self.assertEqual({x['t'] for x in d['songs']}, {'Second', 'Tenth'})
        self.assertEqual({x['in'] for x in d['songs']}, {'Rave'})
        self.assertEqual([(f['name'], f['in']) for f in self.get('folderfind', id=self.root(), q='live')['folders']], [('Live', 'Rave')])
        self.assertEqual(self.get('folderfind', id=self.root(), q='secret'), {'folders': [], 'songs': []})

    def test_play_in_order_and_shuffled(self):
        r = self.root()
        self.assertEqual(self.web.post('folderplay?id=' + r)['status'], 'Old Music: 4 tracks')
        l = self.box.read('list.json')
        self.assertEqual([os.path.basename(f) for f in l['files']], ['Loose Song.mp3', '2 - Bob - Second.mp3', '10 - Bob - Tenth.mp3', 'Eve - Night.flac'])
        self.assertEqual((l['titles'][self.top + '/Loose Song.mp3'], l['rk']), ('Known - By Plex', {self.top + '/Loose Song.mp3': '77'}))
        self.assertFalse(os.path.exists(self.box.cfg + '/list-shuffle'))
        self.web.post('folderplay?mix=1&id=' + r)
        self.assertEqual(len(self.box.read('list.json')['files']), 4)
        self.assertTrue(os.path.exists(self.box.cfg + '/list-shuffle'))

    def test_search_finds_what_was_learned(self):
        subprocess.run(['python3', self.box.app + '/folders.py', 'learn'], env=self.box.env, check=True)
        self.assertEqual([x['t'] for x in self.get('songs', q='night')], ['Eve - Night'])


if __name__ == '__main__':
    unittest.main()
