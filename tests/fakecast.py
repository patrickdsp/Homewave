"""A made-up Google Cast device: it speaks the protocol, starts "Google's player" and really fetches the stream."""
import os, socket, ssl, struct, subprocess, sys, threading, time, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src/opt/homewave'))


class Device:
    def __init__(self, folder, gc, fetch=True, volume=.4):
        self.gc, self.fetch, self.volume = gc, fetch, volume
        self.log, self.sound, self.conn, self.app, self.media, self.state = [], b'', None, None, None, 'IDLE'
        self.loads = 0
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=cast', '-keyout', folder + '/k.pem',
                        '-out', folder + '/c.pem'], check=True, capture_output=True)
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(folder + '/c.pem', folder + '/k.pem')
        self.so = socket.create_server(('127.0.0.1', 0))
        self.port = self.so.getsockname()[1]
        self.line = f'=;lo;IPv4;Chromecast-1;_googlecast._tcp;local;x.local;127.0.0.1;{self.port};"id=ab-cd12" "md=Nest Mini" "fn=Living Room" "ca=199172" "st=0"\n'
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                raw, _ = self.so.accept()
                self.conn = self.ctx.wrap_socket(raw, server_side=True)
                buf = b''
                while True:
                    b = self.conn.recv(65536)
                    if not b:
                        break
                    buf += b
                    while len(buf) >= 4 and len(buf) >= 4 + struct.unpack('>I', buf[:4])[0]:
                        n = struct.unpack('>I', buf[:4])[0]
                        one, buf = buf[4:4 + n], buf[4 + n:]
                        self.hear(*self.gc.unpack(one))
            except (OSError, ValueError):
                if self.so.fileno() < 0:
                    return

    def say(self, ns, data, src='receiver-0'):
        self.conn.sendall(self.gc.pack(src, '*', self.gc.NS + ns, data))

    def status(self, n=0):
        apps = [{'appId': self.app, 'transportId': 't-1', 'sessionId': 's-1'}] if self.app else [{'appId': 'E8C28D3C', 'isIdleScreen': True}]
        self.say('receiver', {'type': 'RECEIVER_STATUS', 'requestId': n, 'status': {'applications': apps, 'volume': {'level': self.volume, 'muted': False}}})

    def playing(self, state, n=0, **more):
        self.state = state
        self.say('media', {'type': 'MEDIA_STATUS', 'requestId': n, 'status': [dict({'mediaSessionId': self.media, 'playerState': state}, **more)]}, 't-1')

    def hear(self, src, dst, ns, d):
        kind, n = d.get('type'), d.get('requestId', 0)
        self.log.append((kind, dst, d))
        if kind == 'PING':
            self.say('tp.heartbeat', {'type': 'PONG'})
        elif kind == 'GET_STATUS':
            self.status(n)
        elif kind == 'SET_VOLUME':
            self.volume = d['volume']['level']
            self.status(n)
        elif kind == 'LAUNCH':
            self.app = d['appId']
            self.status(n)
        elif kind == 'LOAD':
            self.loads += 1
            self.media, self.url = self.loads, d['media']['contentId']
            self.playing('BUFFERING', n)
            if self.fetch:
                threading.Thread(target=self.get, args=(self.media,), daemon=True).start()
        elif kind == 'STOP' and dst == 'receiver-0':
            if d.get('sessionId') == 's-1':
                self.app = self.media = None
            self.status(n)
        elif kind == 'STOP':
            self.playing('IDLE', n, idleReason='CANCELLED')

    def get(self, media):
        """Fetch and decode, as the real one does."""
        dec = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-f', 'flac', '-i', '-', '-f', 's32le', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

        def out():
            for b in iter(lambda: dec.stdout.read1(65536), b''):
                self.sound += b
        t = threading.Thread(target=out, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(self.url, timeout=10) as r:
                self.type, first = r.headers['Content-Type'], True
                while True:
                    b = r.read1(65536)
                    if not b:
                        break
                    dec.stdin.write(b)
                    dec.stdin.flush()
                    if first and media == self.media and self.state != 'IDLE':
                        first = False
                        self.playing('PLAYING')
        except OSError:
            pass
        dec.stdin.close()
        dec.wait()
        t.join(5)

    def said(self, kind):
        return [d for k, _, d in self.log if k == kind]

    def close(self):
        self.so.close()
        if self.conn:
            self.conn.close()
