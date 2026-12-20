"""A sound output that hangs is noticed and opened anew; pausing, loading and playing are left alone."""
import os, sys, threading, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src/opt/homewave'))
import deck


class Output(unittest.TestCase):
    def watch(self, seconds=1.0, heal=None, moving=False, **props):
        """Run the check on a made-up player; HEAL is the number of reopenings that gets it playing."""
        p = {'path': '/a', 'time-pos': 71.0, 'pause': False}
        p.update(props)
        sent, resets, log, end = [], [], [], time.time() + seconds

        def get(name):
            if name == 'time-pos' and p[name] is not None and (moving or (heal and len(sent) >= heal)):
                p[name] += 0.05
            return p.get(name)
        deck.unstick(get, sent.append, lambda: resets.append(len(sent)), log.append, every=0.02, stuck=0.2, again=0.2, stop=lambda: time.time() > end)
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

    def test_left_alone(self):
        for props in ({'moving': True}, {'pause': True}, {'paused-for-cache': True}, {'seeking': True}, {'time-pos': None}, {'eof-reached': True}):
            self.assertEqual(self.watch(0.6, **props)[0], [], props)


if __name__ == '__main__':
    unittest.main()
