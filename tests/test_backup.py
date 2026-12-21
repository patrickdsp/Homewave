"""Backing up and restoring the settings: nothing secret gets into a backup, and a restore puts everything back."""
import json, os, unittest, urllib.request, ssl

import harness

SECRETS = ['PLEXTOKENSECRET', 'AIRPLAYPASSWORD', 'SIGNINSECRET', 'PAIDFEEDKEY', 'PAIDUSERKEY']
FEED = 'https://example.com/feed.xml'


class Backup(unittest.TestCase):
    def setUp(self):
        self.box = b = harness.Sandbox(config={'plex_plays': False, 'groups': ['Top', None, "Ann's", 'Kids'], 'st_groups': {'funk': 3},
                                               'schedule': [['06:00', 'funk'], ['23:00', 'off']], 'crossfade': 7.0, 'crossfade_on': True,
                                               'some_new_password': 'SIGNINSECRET', 'web': {'host': '127.0.0.1', 'port': 7682, 'key': 'SIGNINSECRET'}},
                                       stations={'funk': ['Funk'], "ann's mix": ['Soul', 'source:podcasts~abc']}, opts={'funk': {'libs': ['1'], 'resume': True}})
        self.addCleanup(b.close)
        open(b.cfg + '/token', 'w').write('PLEXTOKENSECRET')
        open(b.cfg + '/airplay2.conf', 'w').write('airplay "Mac" {\npassword = AIRPLAYPASSWORD\n}\n')
        os.makedirs(b.cfg + '/secrets')
        json.dump({'password': 'SIGNINSECRET'}, open(b.cfg + '/secrets/other.json', 'w'))
        b.write('speakers.json', {'Kitchen': '04:52:C7:00:00:01', 'Mac': 'airplay:2:123'})
        show = lambda u: {'url': u, 'title': 'A show', 'art': ''}
        b.write('sources.json', {'podcasts': {'kind': 'podcasts', 'name': 'Podcasts', 'settings': {'shows': {
            'abc': show(FEED), 'p1': show('https://example.com/paid?auth=PAIDFEEDKEY'), 'p2': show('https://me:PAIDUSERKEY@example.com/x')}}},
            'other': {'kind': 'other', 'name': 'Other', 'settings': {'password': 'SIGNINSECRET'}}})
        self.web = harness.WebPlayer(b)
        self.addCleanup(self.web.close)

    def send(self, action, body=''):
        r = urllib.request.Request(f'{self.web.url}/api/{action}', body.encode(), {'Content-Type': 'application/json'}, method='POST')
        return json.loads(urllib.request.urlopen(r, timeout=60, context=ssl._create_unverified_context()).read())

    def test_nothing_secret(self):
        raw = self.web.get('/api/backup')
        for s in SECRETS:
            self.assertNotIn(s, raw)
        d = json.loads(raw)
        self.assertEqual([FEED], [x['url'] for x in d['podcasts']])
        self.assertEqual(2, d['left_out'])
        for k in ('web', 'plex_url', 'iface', 'some_new_password'):
            self.assertNotIn(k, d['config'])
        self.web.post('backupkeep')
        f = os.listdir(self.box.cfg + '/backups')
        self.assertEqual(1, len(f))
        self.assertEqual(0o600, os.stat(f'{self.box.cfg}/backups/{f[0]}').st_mode & 0o777)

    def test_there_and_back(self):
        raw, b = self.web.get('/api/backup'), self.box
        self.assertEqual(json.loads(raw)['stations'], json.loads(self.web.get('/api/backup/homewave-settings-2026-12-20.json'))['stations'])
        before = {f: b.read(f) for f in ('stations.json', 'station-opts.json', 'speakers.json')}
        conf = b.read('config.json')
        # change everything
        b.write('stations.json', {'new one': ['Rock']})
        b.write('station-opts.json', {})
        b.write('speakers.json', {'Kitchen': '04:52:C7:00:00:02'})
        c = b.read('config.json')
        c.update(groups=[], st_groups={'new one': 1}, schedule=[], crossfade=3.0, plex_url='http://127.0.0.1:8')
        b.write('config.json', c)
        s = self.send('restorelook', raw)
        self.assertEqual((2, 2, 1, ['New One']), (s['stations'], s['speakers'], s['podcasts'], s['gone']))
        self.assertEqual({'new one': ['Rock']}, b.read('stations.json'))  # looking changes nothing
        self.assertTrue(self.send('restore', raw).get('ok'))
        self.assertEqual(before['stations.json'], b.read('stations.json'))
        self.assertTrue(b.read('station-opts.json')['funk']['resume'])
        self.assertEqual(dict(before['speakers.json'], **{'Kitchen (2)': '04:52:C7:00:00:02'}), b.read('speakers.json'))
        now = b.read('config.json')
        for k in ('groups', 'st_groups', 'schedule', 'crossfade', 'crossfade_on'):
            self.assertEqual(conf[k], now[k], k)
        self.assertEqual('http://127.0.0.1:8', now['plex_url'])  # this server's own stays
        self.assertEqual('SIGNINSECRET', now['some_new_password'])
        self.assertEqual('PLEXTOKENSECRET', open(b.cfg + '/token').read())
        self.assertEqual(4, len(b.read('sources.json')['podcasts']['settings']['shows']))
        # and undone
        self.assertTrue(self.send('restoreundo').get('ok'))
        self.assertEqual({'new one': ['Rock']}, b.read('stations.json'))
        self.assertEqual({'Kitchen': '04:52:C7:00:00:02'}, b.read('speakers.json'))
        self.assertEqual(3.0, b.read('config.json')['crossfade'])
        self.assertEqual(3, len(b.read('sources.json')['podcasts']['settings']['shows']))
        self.assertEqual('Nothing to undo', self.send('restoreundo')['status'])

    def test_library_numbers_of_another_server(self):
        d = json.loads(self.web.get('/api/backup'))
        d['libraries'], d['station-opts'] = {'42': 'Music', '43': 'Elsewhere'}, {'funk': {'libs': ['42', '43']}}
        self.assertTrue(self.send('restore', json.dumps(d)).get('ok'))
        self.assertEqual(['1'], self.box.read('station-opts.json')['funk']['libs'])

    def test_bad_files_change_nothing(self):
        good = json.loads(self.web.get('/api/backup'))
        files = {f: open(f'{self.box.cfg}/{f}').read() for f in ('config.json', 'stations.json', 'speakers.json', 'sources.json')}
        bad = ['', 'hello', '[]', '{}', '{"stations": {}}']
        for change in ({'homewave-settings': 2}, {'stations': {}}, {'stations': {'x': 'Funk'}}, {'stations': {'a\nb': ['Funk']}},
                       {'speakers': {'x': '; rm -rf /'}}, {'speakers': {'a"]\npassword = x': 'aes67'}}, {'speakers': {'x': 'airplay:a\nb'}},
                       {'podcasts': [{'url': 'file:///etc/passwd'}]}, {'lists': {'../../token': {'files': []}}},
                       {'config': {'schedule': [['99:00', 'off']]}}, {'config': {'crossfade': 'x'}}, {'config': {'night': {'windows': 3}}},
                       {'config': {'groups': 'x'}}, {'station-opts': {'funk': 5}}, {'colours': 5}):
            bad.append(json.dumps(dict(good, **change)))
        for raw in bad:
            r = self.send('restore', raw)
            self.assertFalse(r.get('ok'), raw[:80])
            self.assertIn('backup', r['status'].lower())
        for f, was in files.items():
            self.assertEqual(was, open(f'{self.box.cfg}/{f}').read(), f)
        # settings a backup must not set are passed over
        self.assertTrue(self.send('restore', json.dumps(dict(good, config={'plex_url': 'http://evil.example', 'web': {'host': '0.0.0.0'}}))).get('ok'))
        self.assertNotIn('evil', open(self.box.cfg + '/config.json').read())


if __name__ == '__main__':
    unittest.main()
