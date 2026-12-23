"""Settings: two programs or pages saving at the same time keep each other's changes."""
import unittest
from harness import Sandbox


class Settings(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(config={'dj': 'off', 'st_groups': {'funk': 1}, 'client_id': 'x'})
        self.addCleanup(self.box.close)

    def test_overlapping_saves_keep_both_changes(self):
        self.box.python('''
import radiocfg
setup, page = radiocfg.load(), radiocfg.load()
page['dj'] = 'gemini'
page['st_groups']['jazz'] = 2
radiocfg.save(page)
setup['crossfade'] = 7
setup['st_groups']['rock'] = 0
setup['web']['port'] = 8000
radiocfg.save(setup)
page = radiocfg.load()
page['dj'] = 'freeze'
radiocfg.save(page)
setup['crossfade'] = 8
radiocfg.save(setup)''')
        c = self.box.read('config.json')
        self.assertEqual((c['dj'], c['crossfade'], c['web']['port']), ('freeze', 8, 8000))
        self.assertEqual(c['st_groups'], {'funk': 1, 'jazz': 2, 'rock': 0})

    def test_removed_settings_stay_removed(self):
        self.box.python('''
import radiocfg
c = radiocfg.load()
c.pop('client_id')
c['st_groups'].pop('funk')
radiocfg.save(c)''')
        c = self.box.read('config.json')
        self.assertNotIn('client_id', c)
        self.assertEqual(c['st_groups'], {})

    def test_many_saves_at_once(self):
        self.box.python('''
import os, radiocfg, threading
def work(i):
    for n in range(10):
        c = radiocfg.load()
        c['t%d_%d' % (i, n)] = n
        radiocfg.save(c)
pids = []
for p in range(3):  # three programs, four threads each
    pid = os.fork()
    if not pid:
        ts = [threading.Thread(target=work, args=(p * 4 + t,)) for t in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        os._exit(0)
    pids.append(pid)
assert all(os.waitpid(p, 0)[1] == 0 for p in pids)''')
        self.assertEqual(sum(k.startswith('t') and '_' in k for k in self.box.read('config.json')), 120)

    def test_asked_twice_at_once(self):
        """After a change the page asks for several things at the same moment: none of them gets the settings from before."""
        out = self.box.python('''
import radiocfg, threading, time
radiocfg.fresh()
c = radiocfg.load()
c['schedule'] = [['06:30', 'off']]
time.sleep(.02)
radiocfg.save(c)
load = radiocfg.load
radiocfg.load = lambda: (time.sleep(.3), load())[1]  # reading takes its time
got = []
ts = [threading.Thread(target=lambda: got.append(radiocfg.live_schedule())) for _ in range(3)]
for t in ts:
    t.start()
    time.sleep(.05)
[t.join() for t in ts]
print(got)''')
        self.assertEqual([[(390, 'off')]] * 3, eval(out))


if __name__ == '__main__':
    unittest.main()
