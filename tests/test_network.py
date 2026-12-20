"""The data figures in the web player: what is sent to the speakers."""
import ast, os, re, unittest

from harness import SRC


def functions(*names):
    """Some functions of the web player by themselves, without starting it."""
    tree = ast.parse(open(os.path.join(SRC, 'radio-gui'), encoding='utf-8').read())
    tree.body = [x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name in names]
    space = {'re': re}
    exec(compile(tree, 'radio-gui', 'exec'), space)
    return [space[n] for n in names]


class Bluetooth(unittest.TestCase):
    def setUp(self):
        self.sent, self.rate = functions('bt_sent', 'bt_rate')

    def test_the_counter_reads_past_2_gb(self):
        text = '\tRX bytes:23129804 acl:368 sco:0\n\tTX bytes:%d acl:3290284 sco:0\n'
        a, b = self.sent(text % -1462405724), self.sent(text % -1462276574)
        self.assertEqual(self.rate([(0, a), (2, b)]), 129150 * 8 / 2)
        self.assertEqual(self.sent(text % 5000), 5000)
        self.assertIsNone(self.sent('Can\'t get device info: No such device'))

    def test_the_counter_starts_over(self):
        self.assertEqual(self.rate([(0, 2 ** 31 - 100), (1, self.sent('TX bytes:-2147483548'))]), 1600)
        self.assertEqual(self.rate([(0, 2 ** 32 - 100), (1, 100)]), 1600)

    def test_an_adapter_that_was_reset_shows_no_burst(self):
        self.assertEqual(self.rate([(0, 50000000), (1, 1000)]), 0)


if __name__ == '__main__':
    unittest.main()
