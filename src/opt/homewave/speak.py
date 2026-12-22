"""Says one sentence: reads it from standard input, writes the sound (16 bit, one channel) to standard output.
Runs in Piper's own Python (voice.py). It is started when someone begins to speak, so the voice is loaded by the time there is
something to answer, and ends after the one sentence, so nothing stays in memory."""
import sys
try:
    from piper_tts import PiperVoice
except ImportError:  # its name before 2.0
    from piper import PiperVoice

voice = PiperVoice.load(sys.argv[1])
text = sys.stdin.readline().strip()
if text:
    sys.stdout.buffer.write(b''.join(c.audio_int16_bytes for c in voice.synthesize(text)))
