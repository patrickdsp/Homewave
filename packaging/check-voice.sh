#!/bin/bash
# Checks voice control on the system this runs on: installs its parts as a user would, has Piper say a sentence, and lets
# whisper.cpp listen to it. In a clean container, from the repository folder:
#
#   docker run --rm -v "$PWD:/src:ro" -w /src debian:13 bash packaging/check-voice.sh
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "$(id -u)" = 0 ]; then
  apt-get -qq update
  apt-get -qq install -y --no-install-recommends python3 ca-certificates >/dev/null
fi
HOME=$(mktemp -d) PYTHONDONTWRITEBYTECODE=1 python3 - "$PWD/src/opt/homewave" <<'PY'
import struct, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import voiceparts, voice
assert voiceparts.possible(), 'there are no parts for this system: %s %s' % voiceparts.here()
voiceparts.install()
voice.pick('en_GB-alba-medium')
while voice.GET['id']:
    time.sleep(.2)
assert voice.speaks(), voice.GET['error']
cmd, env = voiceparts.program('speak.py', voice.DIR, 'en_GB-alba-medium')
out = subprocess.run(cmd, env=env, input=b'Play something by Miles Davis.\n', stdout=subprocess.PIPE, check=True).stdout
rate, n = struct.unpack('<II', out[:8])
a = memoryview(out[8:8 + n]).cast('h')
sound = struct.pack('<%dh' % (len(a) * 16000 // rate), *(a[i * rate // 16000] for i in range(len(a) * 16000 // rate)))
cmd, env = voiceparts.program('hear.py', voiceparts.MODEL, 4)
said = subprocess.run(cmd, env=env, input=struct.pack('<II', 0, len(sound)) + sound, stdout=subprocess.PIPE, check=True).stdout.decode()
print('%s, %s: heard %r' % (*voiceparts.here(), said))
assert 'miles davis' in said.lower(), 'that is not what was said'
PY
