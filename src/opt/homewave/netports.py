"""Homewave: this server's networks, the ports Homewave needs, and what the firewall (ufw) lets in.

Used by homewave-setup, the web player and, as root, homewave-aes67. It only reads; nothing here changes
the firewall."""
import ipaddress, json, os, pwd, re, subprocess

A2 = '/opt/homewave/airplay2/bin/pw-airplayd'
# addresses meant for home and office networks, and the range VPNs such as Tailscale use
PRIVATE = [ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16', '100.64.0.0/10')]
VIRTUAL = re.compile(r'(docker|br-|veth|virbr|vnet|vmnet|lxc|lxdbr|podman|cni|flannel|cali)')
VPN = re.compile(r'(tun|tap|wg|tailscale|zt|ppp|nordlynx|proton)')


def needed(web=None):
    """Every incoming port Homewave uses: [(port or range, protocol, what for)]. All of them are IPv4."""
    rows = [(str(web), 'tcp', 'Web player and Home Assistant')] if web else []
    rows += [('5353', 'udp', 'Finding AirPlay speakers, AES67 streams; Home Assistant (mDNS)'),
             ('6001-6002', 'udp', 'AirPlay control and timing'),
             ('319-320', 'udp', 'AirPlay 2 or AES67 clock (PTP)'),
             ('9875', 'udp', 'AES67 stream announcements (SAP)')]
    if os.path.exists(A2):
        rows.append(('6011-6012', 'udp', 'AirPlay 2 control and timing'))
    if has_cast():
        rows.append(('7683', 'tcp', 'Google Cast speakers fetching the music'))
    return rows


def has_cast():
    """Whether there is a Google Cast speaker in the speaker list; only then its port is used."""
    try:
        who = os.environ.get('SUDO_USER') if os.geteuid() == 0 else None
        home = pwd.getpwnam(who).pw_dir if who else os.path.expanduser('~')
        with open(home + '/Homewave/speakers.json') as f:
            return any(str(v).startswith('cast:') for v in json.load(f).values())
    except (OSError, ValueError, KeyError, AttributeError):
        return False


# ---------------------------------------------------------------- networks

def networks():
    """The IPv4 networks this server is on: [{dev, ip, net, kind, main}]. kind is lan, vpn or virtual
    (containers and virtual machines); main marks the one that reaches the router."""
    def ip(*a):
        r = subprocess.run(['ip', '-j', '-4', *a], capture_output=True, text=True, timeout=10)
        return json.loads(r.stdout or '[]')
    try:
        found = []
        for i in ip('addr'):
            dev = i.get('ifname', '')
            for a in i.get('addr_info', []):
                if a.get('family') == 'inet' and a.get('scope') != 'host':
                    found.append({'dev': dev, 'ip': a['local'], 'main': False,
                                  'net': str(ipaddress.ip_interface(f"{a['local']}/{a['prefixlen']}").network),
                                  'kind': 'virtual' if VIRTUAL.match(dev) else 'vpn' if VPN.match(dev) else 'lan'})
        lan = [n for n in found if n['kind'] == 'lan' and private(n['net'])]
        routes = sorted(ip('route', 'show', 'default'), key=lambda r: r.get('metric', 0))
        dev = next((r['dev'] for r in routes if any(n['dev'] == r.get('dev') for n in lan)), None)
        if not dev and len({n['net'] for n in lan}) == 1:
            dev = lan[0]['dev']  # no way out to the internet, and only one network it can be
        for n in lan:
            n['main'] = n['dev'] == dev
        return found
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return []


def private(net):
    net = ipaddress.ip_network(net)
    return net.version == 4 and any(net.subnet_of(p) for p in PRIVATE)


def parse_net(text):
    """A network as typed (192.168.1.0/24, or one device's address) in its proper form; ValueError says what is wrong."""
    text = text.strip()
    try:
        net = ipaddress.ip_interface(text).network
    except ValueError:
        raise ValueError(f'{text} is not a network; write it like 192.168.1.0/24')
    if net.version == 6:
        raise ValueError(f'{text} is IPv6; Homewave uses IPv4 only, so IPv6 stays closed')
    if not private(net):
        raise ValueError(f'{text} is not a home network: it would open Homewave to the internet')
    return str(net)


# ---------------------------------------------------------------- ufw

def parse_ufw(out):
    """What 'ufw status verbose' says: (active, default for incoming, rules in order)."""
    m = re.search(r'^Default:\s*(\w+) \(incoming\)', out, re.M)
    rules = []
    for line in out.splitlines():
        line, _, comment = line.partition('#')
        m2 = re.match(r'^(\S.*?)\s+(ALLOW|DENY|REJECT|LIMIT)(?: (IN|OUT|FWD))?\s+(\S.*?)\s*$', line)
        if not m2 or m2.group(3) in ('OUT', 'FWD'):
            continue
        to, v6a = re.subn(r'\s*\(v6\)', '', m2.group(1))
        src, v6b = re.subn(r'\s*\(v6\)', '', m2.group(4))
        to, _, dev = to.partition(' on ')
        f = re.fullmatch(r'(?:(Anywhere)|([\d,:]+))(?:/(tcp|udp))?', to.strip())
        if not f:
            continue  # for one address only (multicast), another protocol, or a named application
        try:
            net = None if src == 'Anywhere' else ipaddress.ip_network(src, strict=False)
        except ValueError:
            continue
        v6 = bool(v6a or v6b) or bool(net and net.version == 6)
        spans = [(0, 65535)] if f.group(1) else [(int(p.split(':')[0]), int(p.split(':')[-1])) for p in f.group(2).split(',') if p]
        rules.append({'ports': spans, 'to': to.strip(), 'proto': f.group(3), 'dev': dev.strip(), 'v6': v6,
                      'net': net or ipaddress.ip_network('::/0' if v6 else '0.0.0.0/0'),
                      'allow': m2.group(2) in ('ALLOW', 'LIMIT'), 'comment': comment.strip()})
    return bool(re.search(r'^Status: active', out, re.M)), m.group(1).lower() if m else 'deny', rules


def span(port):
    lo, _, hi = str(port).replace(':', '-').partition('-')
    return range(int(lo), int(hi or lo) + 1)


def lets_in(fw, port, proto, net, dev=''):
    """Whether every address of net reaches every port of the range. Like ufw, the first rule that fits decides."""
    _, default, rules = fw
    net = ipaddress.ip_network(net)
    for p in span(port):
        ok = default == 'allow'
        for r in rules:
            if r['net'].version != net.version or r['proto'] not in (None, proto) or not any(a <= p <= b for a, b in r['ports']) \
                    or (r['dev'] and r['dev'] != dev):
                continue
            if r['allow'] and net.subnet_of(r['net']):
                ok = True
                break
            if not r['allow'] and net.overlaps(r['net']):
                ok = False
                break
        if not ok:
            return False
    return True


def report(fw, rows, nets, devs=None):
    """Each port of rows with the networks that cannot reach it, and whether the whole internet could."""
    out = []
    for port, proto, what in rows:
        shut = [n for n in nets if not lets_in(fw, port, proto, n, (devs or {}).get(n, ''))]
        out.append({'port': port, 'proto': proto, 'what': what, 'open': not shut, 'blocked': shut,
                    'anyone': lets_in(fw, port, proto, '0.0.0.0/0') or lets_in(fw, port, proto, '::/0')})
    return out
