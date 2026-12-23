"""The radio follows the speaker: it starts when somebody turns the speaker on, but not after a dropout while the radio was off."""
import os, subprocess, unittest
import harness

SPEAKER = '''#!/bin/sh
[ "$1" = --up ] || { echo a-speaker; exit; }
# each look at the speaker does what the test planned for it; after the last one the watcher ends
cd %(d)s
n=$(($(cat look) + 1)); echo $n > look
[ -e looks/$n ] || { kill $PPID; exit 1; }
. looks/$n
'''
SYSTEMCTL = '''#!/bin/sh
cd %(d)s
now=$(cat radio)
case "$2" in
  is-active) [ "$3" = --quiet ] || echo $now; [ $now = active ];;
  start) echo "$(cat clock) start" >> did; echo active > radio;;
  stop) [ $now = inactive ] || echo "$(cat clock) stop" >> did; echo inactive > radio;;
esac
'''


class Watch(unittest.TestCase):
    def setUp(self):
        self.box = harness.Sandbox()
        self.addCleanup(self.box.close)

    def watch(self, *plan, radio='inactive'):
        """What the watcher does, [(second, 'start' or 'stop')]. The plan: how many seconds the speaker is there (+) or away (-),
        and in between what else happens: on, off, a speaker's name that is picked, disconnect, connect."""
        d = self.box.dir + '/sim'
        subprocess.run(['rm', '-rf', d])
        os.makedirs(d + '/looks')
        flag, does = self.box.cfg + '/bt-off', []
        for name, text in (('look', '0'), ('clock', '0'), ('radio', radio), ('did', '')):
            open(f'{d}/{name}', 'w').write(text + '\n' * bool(text))
        with open(self.box.cfg + '/speaker', 'w') as f:
            f.write('Kitchen')  # without a line end, as the page writes it
        n = 0
        for step in plan:
            if isinstance(step, int):
                for _ in range(abs(step) // 3):
                    n += 1
                    open(f'{d}/looks/{n}', 'w').write('\n'.join(does + ['exit %d' % (step < 0)]))
                    does = []
            else:
                does.append({'on': 'echo active > radio', 'off': 'echo inactive > radio', 'disconnect': f'touch "{flag}"; echo inactive > radio',
                             'connect': f'rm "{flag}"'}.get(step, f'printf {step} > "{self.box.cfg}/speaker"'))
        with open(self.box.app + '/radio-speaker', 'w') as f:
            f.write(SPEAKER % {'d': d})
        self.box.stub('systemctl', SYSTEMCTL % {'d': d})
        self.box.stub('date', f'#!/bin/sh\ncat {d}/clock\n')
        self.box.stub('sleep', f'#!/bin/sh\necho $(($(cat {d}/clock) + $1)) > {d}/clock\n')
        subprocess.run([self.box.app + '/bt-watch'], env=self.box.env, capture_output=True, timeout=60)
        self.assertEqual(n + 1, int(open(d + '/look').read()), 'it did not come to the end of the plan')
        return [(int(t), what) for t, what in (l.split() for l in open(d + '/did'))]

    def test_a_dropout_while_the_radio_is_off(self):
        self.assertEqual([], self.watch(12, -21, 12))
        self.assertEqual([], self.watch(12, -3, 12, -174, 12))  # again and again, and for nearly 3 minutes

    def test_a_dropout_while_it_plays(self):
        self.assertEqual([(24, 'stop'), (33, 'start')], self.watch(12, -21, 12, radio='active'))
        self.assertNotIn('stop', [x[1] for x in self.watch(12, -9, 12, radio='active')])  # too short to stop anything

    def test_somebody_turns_the_speaker_on(self):
        self.assertEqual([(198, 'start')], self.watch(12, -186, 12))
        self.assertEqual([(30, 'start')], self.watch(-30, 12))  # just after the server came up: nobody knows since when it was away
        self.assertEqual([(24, 'stop'), (198, 'start')], self.watch(12, -186, 12, radio='active'))

    def test_turned_on_while_it_is_away(self):
        self.assertEqual([(24, 'stop'), (42, 'start')], self.watch(12, -9, 'on', -21, 12))
        # a player that keeps trying to start counts as on
        self.assertEqual([(24, 'stop'), (33, 'start')], self.watch(12, -21, 12, radio='activating'))

    def test_another_speaker(self):
        self.assertEqual([(21, 'start')], self.watch(12, -9, 'Garden', 12))
        self.assertEqual([(33, 'start')], self.watch(12, -9, 'Garden', -12, 12))

    def test_disconnected_on_purpose(self):
        self.assertEqual([], self.watch(12, 'disconnect', -21, 12))
        self.assertEqual([(33, 'start')], self.watch(12, 'disconnect', -21, 'connect', 12))


if __name__ == '__main__':
    unittest.main()
