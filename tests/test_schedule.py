"""The schedule: a time is changed in place, on the web page and in homewave-setup."""
import json, subprocess, sys, unittest
import harness


class Schedule(unittest.TestCase):
    def setUp(self):
        self.box = harness.Sandbox(stations={'funk': ['Funk'], 'jazz': ['Jazz']}, config={'plex_plays': False, 'schedule': [['07:00', 'funk'], ['09:00', 'jazz'], ['23:00', 'off']]})
        self.addCleanup(self.box.close)

    def test_on_the_page(self):
        web = harness.WebPlayer(self.box)
        self.addCleanup(web.close)
        move = lambda t, n: web.post(f'schedmove?t={t}&n={n}')['status']
        self.assertEqual('07:00 is now 10:30', move('07:00', '1030'))
        self.assertEqual([['09:00', 'jazz'], ['10:30', 'funk'], ['23:00', 'off']], self.box.read('config.json')['schedule'])
        self.assertIn('taken', move('10:30', '09:00'))
        self.assertIn('not in the schedule', move('07:00', '08:00'))
        self.assertIn('Type a time', move('09:00', '25:00'))
        self.assertEqual([['09:00', 'jazz'], ['10:30', 'funk'], ['23:00', 'off']], [x[:2] for x in json.loads(web.get('/api/schedule'))['items']])

    def test_in_setup(self):
        r = subprocess.run([sys.executable, self.box.app + '/radio-setup', 'schedule'], env=self.box.env, capture_output=True, text=True, timeout=60,
                           input='y\n7:00 8:30\n8:30 9\nx\n\nn\n')
        for x in ('07:00 is now 08:30', '09:00 is taken', 'Type two times'):
            self.assertIn(x, r.stdout, r.stderr)
        self.assertEqual([['08:30', 'funk'], ['09:00', 'jazz'], ['23:00', 'off']], self.box.read('config.json')['schedule'])


if __name__ == '__main__':
    unittest.main()
