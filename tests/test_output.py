"""A sound output that hangs is noticed and opened anew; pausing, loading and playing are left alone."""
import os, sys, threading, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src/opt/homewave'))
import deck


class Output(unittest.TestCase):
    def watch(self, seconds=1.0, heal=None, moving=False, dead=None, **props):
        """Run the check on a made-up player; HEAL is the number of reopenings that gets it playing."""
        p = {'path': '/a', 'time-pos': 71.0, 'pause': False}
        p.update(props)
        sent, resets, log, end = [], [], [], time.time() + seconds

        def get(name):
            if name == 'time-pos' and p[name] is not None and (moving or (heal and len(sent) >= heal)):
                p[name] += 0.05
            return p.get(name)
        deck.unstick(get, sent.append, lambda: resets.append(len(sent)), log.append, every=0.02, stuck=0.2, again=0.2, stop=lambda: time.time() > end, dead=dead, wait=.3)
        return sent, resets, log

    def test_a_hung_output_is_opened_anew_once(self):
        sent, resets, log = self.watch(heal=1)
        self.assertEqual((sent, resets), ([['ao-reload']], []))
        self.assertEqual(log, ['sound output: stuck at 71 s, opening it anew (1)', 'sound output: playing again'])

    def test_also_a_song_stuck_at_its_start(self):
        self.assertEqual(self.watch(heal=1, **{'time-pos': 0.0})[0], [['ao-reload']])

    def test_the_speaker_is_reset_when_that_is_not_enough(self):
        sent, resets, _ = self.watch(heal=2)
        self.assertEqual((len(sent), resets), (2, [1]))

    def test_a_player_that_does_not_answer_is_started_anew(self):
        n = []
        sent, _, log = self.watch(.5, dead=lambda: n.append(1), pause=None, path=None, **{'time-pos': None})
        self.assertEqual((len(n), sent), (1, []))
        self.assertIn('does not answer', log[0])
        self.watch(.5, dead=lambda: n.append(1), moving=True)
        self.watch(.5, dead=lambda: n.append(1), pause=True)
        self.assertEqual(len(n), 1)

    def test_a_bluetooth_speaker_is_kept_awake_while_a_station_changes(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from harness import Sandbox, WebPlayer
        b = Sandbox(stations={'jazz': ['genre:Jazz']})
        self.addCleanup(b.close)
        b.write('speakers.json', {'Bose': 'AA:BB:CC:DD:EE:01', 'Line': 'line:x'})
        for n in ('pacat', 'systemctl'):
            b.stub(n, f'#!/bin/sh\necho {n} "$@" >> {b.dir}/did\n')
        b.stub('pactl', '#!/bin/sh\n[ "$2" = short ] && printf "7\\tbluez_output.AA_BB_CC_DD_EE_01.1\\tx\\ty\\tRUNNING\\n"\n')
        web = WebPlayer(b)
        self.addCleanup(web.close)

        def change(speaker):
            open(b.cfg + '/speaker', 'w').write(speaker)
            open(b.dir + '/did', 'w').close()
            web.post('station/1')
            return [l for l in open(b.dir + '/did').read().splitlines() if l.startswith('pacat') or 'restart homewave' in l]
        did = change('Bose')
        self.assertEqual(len(did), 2, did)
        self.assertIn('--device=bluez_output.AA_BB_CC_DD_EE_01.1', did[0])  # first this, then the restart
        self.assertTrue(did[0].endswith('/dev/zero'))
        self.assertIn('restart homewave', did[1])
        self.assertNotIn('pacat', ' '.join(change('Line')))

    def test_left_alone(self):
        for props in ({'moving': True}, {'pause': True}, {'paused-for-cache': True}, {'seeking': True}, {'time-pos': None}, {'eof-reached': True}):
            self.assertEqual(self.watch(0.6, **props)[0], [], props)


if __name__ == '__main__':
    unittest.main()
