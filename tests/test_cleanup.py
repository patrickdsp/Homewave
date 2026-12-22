"""Clear cache: what goes, and above all what stays."""
import json, os, time, unittest
from harness import Plex, Sandbox, WebPlayer, track


class Clear(unittest.TestCase):
    def setUp(self):
        self.plex = Plex([track(i, 'Ann', 'One', i, 1990) for i in range(1, 5)])
        self.addCleanup(self.plex.close)
        self.box = Sandbox(self.plex.url, config={'plex_plays': False}, stations={'jazz': ['genre:Jazz'], 'funk/soul': ['genre:Jazz']})
        self.addCleanup(self.box.close)
        open(self.box.cfg + '/station', 'w').write('funk/soul')
        self.box.write('resume-book-1.json', {'pos': 5})
        for f in self.stays() + self.goes():
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, 'w').write('{}')
            os.utime(f, (time.time() - 5000,) * 2)
        self.fresh = [self.box.cfg + '/cache/now.json.tmp', self.box.dir + '/radio-sorted.m3u']  # in use at this moment
        for f in self.fresh:
            open(f, 'w').write('x')

    def stays(self):
        c = self.box.cfg
        return [c + x for x in ('/cache/funk-soul.json', '/cache/library.json', '/cache/folders.json', '/cache/folder-places.json', '/cache/folder-gain.json',
                                '/cache/line-rates.json', '/cache/podcasts-loudness.json', '/cache/art/jazz.jpg', '/art/jazz.jpg', '/years.json',
                                '/places.json', '/voice/voices/one.onnx')] + [self.box.dir + '/radio.m3u']

    def goes(self):
        c = self.box.cfg
        return [c + x for x in ('/cache/jazz.json', '/cache/album.json', '/cache/gone-station.json', '/cache/suggest.json', '/cache/podcasts/a-1.img', '/cache/voice/0a.s16', '/cache/podcasts/a.json',
                                '/cache/old.json.tmp', '/voice/voices/two.part')] + [self.box.dir + '/radio-rest.m3u', self.box.dir + '/radio-names.json.tmp']

    def test_what_goes_and_what_stays(self):
        n = int(self.box.python('import cleanup; print(cleanup.clear("funk/soul", {"b"}))'))
        self.assertEqual([f for f in self.goes() if os.path.exists(f)], [])
        self.assertEqual([f for f in self.stays() + self.fresh + [self.box.cfg + '/' + x for x in ('config.json', 'stations.json', 'resume-book-1.json', 'token')] if not os.path.exists(f)], [])
        self.assertEqual(n, 2 * len(self.goes()))

    def test_a_link_is_not_followed(self):
        out = self.box.dir + '/precious.json'
        open(out, 'w').write('x')
        os.symlink(out, self.box.cfg + '/cache/linked.json')
        self.box.python('import cleanup; cleanup.clear("", set())')
        self.assertTrue(os.path.exists(out))

    def test_followed_shows_keep_their_list(self):
        self.box.python('import cleanup; cleanup.clear("", {"a"})')
        self.assertTrue(os.path.exists(self.box.cfg + '/cache/podcasts/a.json'))

    def test_the_button(self):
        self.box.stub('systemctl', '#!/bin/sh\necho "$@" >> ' + self.box.dir + '/asked\n')
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        self.assertRegex(web.post('clearcache')['status'], r'^Cleared \d+ MB\. The lists are being made again')
        self.assertIn('start --no-block homewave-refresh.service', open(self.box.dir + '/asked').read())
        self.assertFalse(os.path.exists(self.box.cfg + '/cache/jazz.json'))

    def test_not_while_plex_is_away(self):
        web = WebPlayer(self.box)
        self.addCleanup(web.close)
        self.plex.close()
        self.assertIn('nothing was cleared', web.post('clearcache')['status'])
        self.assertTrue(os.path.exists(self.box.cfg + '/cache/jazz.json'))


if __name__ == '__main__':
    unittest.main()
