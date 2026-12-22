"""The firewall: networks as they are, only missing rules added, and Check ports tells the truth."""
import json, os, subprocess, sys, unittest
from harness import SRC, Sandbox

sys.dont_write_bytecode = True
sys.path.insert(0, SRC)
import netports

HEAD = 'Status: active\nLogging: on (low)\nDefault: deny (incoming), allow (outgoing), disabled (routed)\nNew profiles: skip\n\nTo                         Action      From\n--                         ------      ----\n'
LAN = '10.10.10.0/24'
UDP = '5353,6001:6002,319,320,9875/udp'


def fw(*rules, head=HEAD):
    return netports.parse_ufw(head + '\n'.join(rules) + '\n')


class Rules(unittest.TestCase):
    def test_only_the_network_a_rule_is_for(self):
        f = fw('7682/tcp                   ALLOW IN    10.10.10.0/24              # radio')
        self.assertTrue(netports.lets_in(f, '7682', 'tcp', LAN))
        self.assertTrue(netports.lets_in(f, '7682', 'tcp', '10.10.10.64/26'))
        self.assertFalse(netports.lets_in(f, '7682', 'tcp', '10.10.20.0/24'))
        self.assertFalse(netports.lets_in(f, '7682', 'tcp', '10.10.0.0/16'))
        self.assertFalse(netports.lets_in(f, '7682', 'udp', LAN))

    def test_ranges_lists_and_order(self):
        f = fw(UDP + ' ALLOW IN 10.10.10.0/24', '9999 DENY IN 10.10.10.7', '9999 ALLOW IN Anywhere')
        self.assertTrue(netports.lets_in(f, '319-320', 'udp', LAN))
        self.assertTrue(netports.lets_in(f, '6001-6002', 'udp', LAN))
        self.assertFalse(netports.lets_in(f, '6002-6003', 'udp', LAN))
        self.assertFalse(netports.lets_in(f, '9999', 'tcp', LAN))
        self.assertTrue(netports.lets_in(f, '9999', 'tcp', '10.10.20.0/24'))

    def test_rules_that_do_not_count(self):
        f = fw('224.0.0.251 5353/udp ALLOW IN 10.10.10.0/24', '5353/udp ALLOW OUT Anywhere', 'OpenSSH ALLOW IN Anywhere',
               '5353/udp (v6) ALLOW IN Anywhere (v6)', '5353/udp on wlan0 ALLOW IN Anywhere')
        self.assertFalse(netports.lets_in(f, '5353', 'udp', LAN, 'eth0'))
        self.assertTrue(netports.lets_in(f, '5353', 'udp', LAN, 'wlan0'))

    def test_open_to_the_internet_is_said(self):
        rows = [('7682', 'tcp', 'x'), ('319-320', 'udp', 'y')]
        r = netports.report(fw('7682/tcp ALLOW IN Anywhere', '319:320/udp (v6) ALLOW IN Anywhere (v6)'), rows, [LAN])
        self.assertEqual([(x['open'], x['anyone']) for x in r], [(True, True), (False, True)])
        r = netports.report(fw('7682/tcp ALLOW IN 10.0.0.0/8', 'Anywhere ALLOW IN 10.10.10.0/24'), rows, [LAN])
        self.assertEqual([(x['open'], x['anyone']) for x in r], [(True, False), (True, False)])

    def test_default_allow(self):
        self.assertTrue(netports.lets_in(fw(head=HEAD.replace('deny (incoming)', 'allow (incoming)')), '1', 'tcp', LAN))

    def test_typed_networks(self):
        self.assertEqual(netports.parse_net(' 192.168.4.9/22 '), '192.168.4.0/22')
        self.assertEqual(netports.parse_net('192.168.4.9'), '192.168.4.9/32')
        for bad in ('0.0.0.0/0', '8.8.8.0/24', '10.0.0.0/7', 'fd00::/64', 'eth0', '10.1.1.0/40', ''):
            with self.assertRaises(ValueError, msg=bad):
                netports.parse_net(bad)


IP = '''#!/usr/bin/python3
import json, sys
a = lambda d, ip, n: {'ifname': d, 'addr_info': [{'family': 'inet', 'local': ip, 'prefixlen': n, 'scope': 'global'}]}
ADDR = %s
ROUTE = %s
print(json.dumps(ROUTE if 'route' in sys.argv else [a(*x) for x in ADDR]))
'''
# keeps its rules in a file, as 'ufw status verbose' shows them
UFW = '''#!/usr/bin/python3
import sys
F = %r
a = sys.argv[1:]
if a[0] == 'status':
    print(open(F).read())
else:  # allow from NET to any port P proto X comment C
    open(F, 'a').write('%%s/%%s ALLOW IN %%s # %%s\\n' %% (a[6], a[8], a[2], a[10]))
    open(F + '.log', 'a').write(' '.join(a) + '\\n')
'''


class Setup(unittest.TestCase):
    def box(self, addr, route, rules=()):
        b = Sandbox()
        self.addCleanup(b.close)
        b.stub('ip', IP % (addr, route))
        b.stub('ufw', UFW % (b.dir + '/rules'))
        b.stub('sudo', '#!/bin/sh\n[ "$1" = -n ] && shift\nexec "$@"\n')
        os.makedirs(b.dir + '/etc-ufw')
        for p, t in (('etc-ufw/ufw.conf', 'ENABLED=yes\n'), ('rules', HEAD + ''.join(r + '\n' for r in rules)), ('rules.log', '')):
            with open(f'{b.dir}/{p}', 'w') as f:
                f.write(t)
        return b

    def setup_ports(self, b, *answers):
        r = subprocess.run([sys.executable, b.app + '/radio-setup', 'ports'], env=b.env, input='\n'.join(answers) + '\n',
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(b.dir + '/rules.log') as f:
            return r.stdout, f.read().splitlines()

    ONE = [('eth0', '172.20.9.4', 22), ('docker0', '172.17.0.1', 16)]
    GW = [{'dst': 'default', 'dev': 'eth0', 'metric': 100}]

    def test_found_network_and_running_again(self):
        b = self.box(self.ONE, self.GW)
        out, log = self.setup_ports(b, '', '')
        self.assertIn('172.20.8.0/22', out)
        self.assertEqual(log, ['allow from 172.20.8.0/22 to any port 7682 proto tcp comment Homewave',
                               'allow from 172.20.8.0/22 to any port 5353,6001:6002,319:320,9875 proto udp comment Homewave'])
        self.assertEqual(b.read('config.json')['lan_nets'], ['172.20.8.0/22'])
        out, again = self.setup_ports(b, '', '')
        self.assertEqual(again, log)
        self.assertIn('nothing was changed', out)

    def test_only_what_is_missing(self):
        b = self.box(self.ONE, self.GW, ['7682/tcp ALLOW IN 172.16.0.0/12 # mine', '5353/udp ALLOW IN Anywhere'])
        out, log = self.setup_ports(b, '', '')
        self.assertEqual(log, ['allow from 172.20.8.0/22 to any port 6001:6002,319:320,9875 proto udp comment Homewave'])
        self.assertIn('Open to every network, not only yours: 5353/udp', out)

    def test_other_networks_only_when_typed(self):
        b = self.box(self.ONE + [('wlan0', '192.168.7.2', 24)], self.GW + [{'dst': 'default', 'dev': 'wlan0', 'metric': 600}])
        out, log = self.setup_ports(b, '8.8.8.8/8', '172.20.8.0/22, 10.50.0.0/24', '')
        self.assertIn('would open Homewave to the internet', out)
        self.assertEqual({l.split()[2] for l in log}, {'172.20.8.0/22', '10.50.0.0/24'})

    def test_network_not_clear(self):
        b = self.box([('eth0', '10.1.0.2', 24), ('eth1', '10.2.0.2', 24)], [])
        out, log = self.setup_ports(b, '', 'none', '')
        self.assertIn('could not tell', out)
        self.assertIn('no other device can open the web page', out)  # asked again, but not for ever
        self.assertIn('Firewall not changed', out)
        self.assertEqual(log, [])
        out, log = self.setup_ports(b, '', '10.1.0.0/24')
        self.assertEqual({l.split()[2] for l in log}, {'10.1.0.0/24'})

    def test_unreadable(self):
        b = self.box(self.ONE, self.GW)
        b.stub('sudo', '#!/bin/sh\nexit 1\n')
        out, log = self.setup_ports(b, '')
        self.assertIn('nothing was changed', out)
        self.assertIn('sudo ufw allow from 172.20.8.0/22', out)
        self.assertEqual(log, [])

    def test_old_rules_are_named_not_removed(self):
        b = self.box(self.ONE, self.GW, ['7000/tcp ALLOW IN 172.20.8.0/22 # Homewave', '7682/tcp ALLOW IN 10.9.0.0/24 # Homewave',
                                         '22/tcp ALLOW IN 10.9.0.0/24'])
        out, log = self.setup_ports(b, '', '')
        self.assertIn('sudo ufw delete allow from 172.20.8.0/22 to any port 7000 proto tcp', out)
        self.assertIn('sudo ufw delete allow from 10.9.0.0/24 to any port 7682 proto tcp', out)
        self.assertNotIn('port 22 ', out)
        self.assertTrue(all(l.startswith('allow ') for l in log))

    def test_check_ports(self):
        b = self.box(self.ONE, self.GW, ['7682/tcp ALLOW IN 172.20.8.0/22', '319:320/udp ALLOW IN 10.0.0.0/8'])
        def check(*a):
            r = subprocess.run([sys.executable, b.app + '/homewave-aes67', 'ports', *a], env=b.env, capture_output=True, text=True)
            return json.loads(r.stdout) if not r.returncode else r.returncode
        d = check('7682', '172.20.8.0/22')
        self.assertEqual({r['port']: r['open'] for r in d['rows']},
                         {'7682': True, '5353': False, '6001-6002': False, '319-320': False, '9875': False})
        self.assertEqual(check()['closed'], ['9875/udp'])  # the installer's note: open to no network at all
        self.assertEqual(check('7682', '--help'), 1)


if __name__ == '__main__':
    unittest.main()
