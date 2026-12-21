"""What Home suggests, from what was played and Plex's sonic analysis: mixes around artists, albums that sound like one
played lately, and albums never played. Worked out once a day; Plex is only read."""
import random

LAST, MIXES, ALBUMS = 300, 8, 12  # songs looked back at in each library, and the most cards in a row
NOBODY = {'', 'various artists', 'various', 'unknown artist', '[unknown artist]', '[unknown]'}


def _low(s):
    return (s or '').strip().lower()


def make(plex, libs, artists, day):
    """plex(path) gives Plex's answer, libs the ids of the music libraries, artists() all artists ({'k', 'name'})."""
    rng, libs = random.Random(day), [str(x) for x in libs]
    who, last, heard, byname = {}, {}, set(), {}
    for lib in libs:
        for t in plex(f'/library/sections/{lib}/all?type=10&track.viewCount>=1&sort=track.lastViewedAt:desc'
                      f'&X-Plex-Container-Start=0&X-Plex-Container-Size={LAST}').iter('Track'):
            if not t.get('lastViewedAt'):
                continue
            a, al, seen = t.get('grandparentTitle') or '', t.get('parentRatingKey'), int(t.get('lastViewedAt'))
            heard.add((_low(a), _low(t.get('parentTitle'))))
            if al and seen > last.get(al, (0,))[0]:
                last[al] = (seen, t.get('parentTitle') or '', a)
            if _low(a) in NOBODY or not t.get('grandparentRatingKey'):
                continue
            w = who.setdefault(_low(a), {'name': a, 'n': 0, 'keys': {}, 'art': t.get('ratingKey')})
            n = min(3, int(t.get('viewCount') or 1)) + (2 if float(t.get('userRating') or 0) >= 8 else 0)
            w['n'] += n
            w['keys'][t.get('grandparentRatingKey')] = w['keys'].get(t.get('grandparentRatingKey'), 0) + n
            if t.get('grandparentThumb'):
                w['art'] = t.get('grandparentRatingKey')

    def ask(path):
        try:
            return list(plex(path))
        except Exception:
            return []  # one answer less

    def near(k, kind, n):
        return [d for d in ask(f'/library/metadata/{k}/nearest?limit={n}&maxDistance=0.6')
                if d.get('type') == kind and d.get('ratingKey') and d.get('librarySectionID', libs[0]) in libs]

    def like(k):
        """Similar artists that are in the library, as (key, name): by sound, else the ones Plex names."""
        r = [(d.get('ratingKey'), d.get('title') or '') for d in near(k, 'artist', 6)]
        if not r:
            if not byname:
                byname.update({_low(a['name']): (a['k'], a['name']) for a in artists()})
            r = [byname[_low(s.get('tag'))] for d in ask(f'/library/metadata/{k}') for s in d.iter('Similar') if _low(s.get('tag')) in byname]
        return [x for x in r if x[0] != k and _low(x[1]) not in NOBODY][:6]

    # the artists played most, a little different every day
    top = sorted(who.values(), key=lambda w: (-w['n'], _low(w['name'])))[:24]
    top = sorted(top, key=lambda w: -w['n'] ** .5 * rng.uniform(.4, 1))
    mixes, pool = [], []
    for w in top:
        k = max(w['keys'], key=w['keys'].get)
        sim = like(k)
        if len(pool) < 40:
            pool += [(k, w['name'])] + sim[:3]
        others = list(dict.fromkeys(n for _, n in sim if _low(n) != _low(w['name'])))
        if others and len(mixes) < MIXES:
            mixes.append({'t': w['name'], 'sub': 'With ' + ', '.join(others[:3]), 'rk': w['art'], 'act': f'mix?a={k}&sim=1'})
        if len(mixes) >= MIXES and len(pool) >= 40:
            break

    def album(k, title, artist):
        return {'t': title, 'sub': artist, 'rk': k, 'act': 'album/' + k}

    # albums that sound like the one played last that has any
    more = {}
    for k, (_, title, artist) in sorted(last.items(), key=lambda x: -x[1][0])[:12]:
        got, by = {}, {}
        for d in near(k, 'album', 40):
            a, t = d.get('parentTitle') or '', d.get('title') or ''
            if (_low(a), _low(t)) == (_low(artist), _low(title)) or (_low(a), _low(t)) in got or by.get(_low(a), 0) >= 2:
                continue
            by[_low(a)] = by.get(_low(a), 0) + 1
            got[(_low(a), _low(t))] = album(d.get('ratingKey'), t, a)
        if len(got) >= 4:
            more = {'of': title, 'by': artist, 'albums': list(got.values())[:ALBUMS]}
            break

    # albums never played, one by each of the artists above and the ones like them
    new, have = [], {x['rk'] for x in more.get('albums', [])}
    pool = list({_low(n): (k, n) for k, n in reversed(pool)}.values())
    rng.shuffle(pool)
    for k, name in pool:
        als = [d for d in ask(f'/library/metadata/{k}/children') if d.get('type') == 'album' and d.get('ratingKey')]
        als = [d for d in als if not int(d.get('viewCount') or 0) and d.get('ratingKey') not in have and (_low(name), _low(d.get('title'))) not in heard]
        if als:
            d = rng.choice(als)
            new.append(album(d.get('ratingKey'), d.get('title') or '', name))
        if len(new) >= ALBUMS:
            break
    return {'mixes': mixes, 'like': more, 'new': new}
