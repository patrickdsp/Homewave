"""Turns speech into words: the counterpart of speak.py. Runs with the parts Homewave installs for voice control (voiceparts.py),
in a program of its own that is started when someone begins to speak, so the model is loaded by the time they are done.

hear.py MODEL THREADS: says "ready", then reads from standard input the length of the hint and of the sound (4 bytes each), the
hint, and the sound (16 bit, one channel, 16000 a second), and writes the words. It ends after that; nothing is kept."""
import os, struct, sys
import numpy as np
import _pywhispercpp as w

ctx = w.whisper_init_from_file_with_params(sys.argv[1], w.whisper_context_default_params())
sys.stdout.buffer.write(b'ready\n')
sys.stdout.buffer.flush()
head = sys.stdin.buffer.read(8)
if len(head) == 8:
    a, b = struct.unpack('<II', head)
    hint = sys.stdin.buffer.read(a).decode('utf-8', 'replace')
    sound = np.frombuffer(sys.stdin.buffer.read(b), '<i2').astype(np.float32) / 32768
    p = w.whisper_full_default_params(w.whisper_sampling_strategy.WHISPER_SAMPLING_GREEDY)
    p.n_threads, p.language, p.initial_prompt = int(sys.argv[2]), 'en', hint
    p.print_progress = p.print_realtime = p.print_timestamps = p.print_special = False
    p.no_timestamps, p.temperature_inc, p.no_context = True, 0.0, True
    # it always looks at 30 seconds; for a short request a third of that is three times as fast
    n = max(512, int((len(sound) / 16000 + 1) * 50))
    p.audio_ctx = n if n < 1500 else 0
    w.whisper_full(ctx, p, sound, sound.size)
    words = b' '.join(w.whisper_full_get_segment_text(ctx, i) for i in range(w.whisper_full_n_segments(ctx)))
    sys.stdout.buffer.write(words.replace(b'\n', b' ') + b'\n')
    sys.stdout.buffer.flush()
os._exit(0)  # at once: nothing is left to tidy up, and tidying up takes the engine longer than listening
