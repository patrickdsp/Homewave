"""What Home suggests: mixes around artists played, albums like one played last, albums never played."""
import json, sys, unittest
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

from harness import SRC, Plex, Sandbox, WebPlayer, track

sys.path.insert(0, SRC)
import suggest


def el(tag, **a):
    return f'<{tag} ' + ' '.join(f'{k}={quoteattr(str(v))}' for k, v in a.items()) + '/>'


def played(artist, akey, album, key, seen):
    return el('Track', ratingKey='t' + key, grandparentTitle=artist, grandparentRatingKey=akey, parentTitle=album, parentRatingKey=key, lastViewedAt=seen, viewCount=1)


def alb(key, title, artist, **a):
    return el('Directory', type='album', ratingKey=key, title=title, parentTitle=artist, **a)


class Suggest(unittest.TestCase):
    def make(self, answers, artists=()):
        def plex(path):
            if path.split('?')[0] not in answers:
                raise OSError('404')
            return ET.fromstring('<M>' + ''.join(answers[path.split('?')[0]]) + '</M>')
        return suggest.make(plex, [1], lambda: list(artists), '2026-12-21')

    def test_nothing_played(self):
        self.assertEqual({'mixes': [], 'like': {}, 'new': []}, self.make({'/library/sections/1/all': []}))

    def test_the_three_rows(self):
        near = [alb('9%d' % i, 'Near %d' % i, 'Bob', librarySectionID=1) for i in range(4)] + [alb('8%d' % i, 'Other %d' % i, 'Cid', librarySectionID=1) for i in range(4)]
        d = self.make({
            '/library/sections/1/all': [played('Ann', '1', 'One', '10', 50), played('Various Artists', '7', 'Hits', '70', 40)],
            '/library/metadata/1/nearest': [el('Directory', type='artist', ratingKey='2', title='Bob', librarySectionID=1),
                                            el('Directory', type='artist', ratingKey='3', title='Reader', librarySectionID=5)],  # not a music library
            '/library/metadata/10/nearest': [alb('11', 'One', 'Ann', librarySectionID=1)] + near,
            '/library/metadata/1/children': [alb('10', 'One', 'Ann', viewCount=1), alb('12', 'Two', 'Ann'), alb('13', 'ONE', 'Ann')],
            '/library/metadata/2/children': [alb('20', 'Bob One', 'Bob', viewCount=2)]})
        self.assertEqual([('Ann', 'With Bob', 'mix?a=1&sim=1')], [(x['t'], x['sub'], x['act']) for x in d['mixes']])
        self.assertEqual(('One', ['Near 0', 'Near 1', 'Other 0', 'Other 1']), (d['like']['of'], [x['t'] for x in d['like']['albums']]))  # two by an artist
        self.assertEqual([('Two', 'Ann', 'album/12')], [(x['t'], x['sub'], x['act']) for x in d['new']])  # One was played, also from the other copy

    def test_without_sonic_analysis(self):
        """The artists Plex names as similar are used, when the library has them."""
        d = self.make({'/library/sections/1/all': [played('Ann', '1', 'One', '10', 50), played('Talk', '4', 'Show', '40', 60)],
                       '/library/metadata/1': ['<Directory><Similar tag="BOB"/><Similar tag="Nobody Here"/></Directory>']}, [{'k': '2', 'name': 'Bob'}])
        self.assertEqual([('Ann', 'With Bob')], [(x['t'], x['sub']) for x in d['mixes']])
        self.assertEqual({}, d['like'])

    def test_on_home(self):
        """Kept for the day, so a restart asks Plex nothing, and what it plays stays open with a PIN set."""
        import pinlock, time
        px = Plex([track(1, 'Ann', 'One', 1, 1990)])
        self.addCleanup(px.close)
        box = Sandbox(px.url, stations={'jazz': ['genre:Jazz']})
        self.addCleanup(box.close)
        import os
        os.makedirs(box.cfg + '/cache', exist_ok=True)
        mix = {'t': 'Ann', 'sub': 'With Bob', 'rk': '1', 'act': 'mix?a=1&sim=1'}
        box.write('cache/suggest.json', {'day': 'x', 'mixes': [mix], 'like': {}, 'new': []})
        px.extra = {'/library/metadata/5': '<M><Directory type="artist" thumb="/a.jpg"/></M>', '/library/metadata/6': '<M><Directory type="album" thumb="/b.jpg"/></M>',
                    '/library/metadata/7': '<M><Track parentThumb="/b.jpg"/></M>', '/a.jpg': 'artist', '/b.jpg': 'cover'}
        web = WebPlayer(box)
        self.addCleanup(web.close)
        for _ in range(20):
            h = json.loads(web.get('/api/home'))
            if h['mixes']:
                break
            time.sleep(.2)
        self.assertEqual(([mix], {}, []), (h['mixes'], h['like'], h['new']))
        self.assertEqual(['artist', 'cover', 'cover'], [web.get('/api/art?k=' + k) for k in '567'])  # the pictures on the cards
        for a in (mix['act'], 'album/12'):
            self.assertTrue(pinlock.OPEN.fullmatch(a))


if __name__ == '__main__':
    unittest.main()
