"""Says sentences: reads one a line from standard input; for each it writes the samples a second and the length (4 bytes each),
then the sound (16 bit, one channel). Runs in Piper's own Python (voice.py). It is started when someone begins to speak, so the
voice is loaded by the time there is something to answer, and ends with its input, so nothing stays in memory.

speak.py FOLDER VOICE. Two kinds of voices: Piper's (fast), and Kokoro's (natural), which share one model."""
import json, struct, sys
import numpy as np


def piper(folder, voice):
    try:
        from piper_tts import PiperVoice
    except ImportError:  # its name before 2.0
        from piper import PiperVoice
    v = PiperVoice.load(f'{folder}/{voice}.onnx')

    def say(text):
        s = b''.join(c.audio_int16_bytes for c in v.synthesize(text))
        return np.frombuffer(s, '<i2').astype(np.float32) / 32768, v.config.sample_rate
    return say


# Kokoro reads a phonetic alphabet of its own, a little different from espeak's
SOUNDS = [('aɪ', 'I'), ('aʊ', 'W'), ('dʒ', 'ʤ'), ('eɪ', 'A'), ('tʃ', 'ʧ'), ('ɔɪ', 'Y'), ('əl', 'ᵊl'), ('r', 'ɹ'), ('ɐ', 'ə'), ('ɬ', 'l'), ('ʔ', 't'),
          ('ʲ', ''), ('\u0303', '')]
BRITISH = [('eə', 'ɛː'), ('iə', 'ɪə'), ('əʊ', 'Q')]
AMERICAN = [('oʊ', 'O'), ('ɜːɹ', 'ɜɹ'), ('ɜː', 'ɜɹ'), ('ɪə', 'iə'), ('ː', ''), ('ɾ', 'T')]


def kokoro(folder, voice):
    import onnxruntime
    try:
        from piper_tts.phonemize_espeak import EspeakPhonemizer
    except ImportError:
        from piper.phonemize_espeak import EspeakPhonemizer
    british = voice.split('-')[1][0] == 'b'
    known = json.load(open(folder + '/kokoro/tokenizer.json'))['model']['vocab']
    style = np.fromfile(f'{folder}/kokoro/{voice.split("-")[1]}.bin', '<f4').reshape(-1, 1, 256)
    model = onnxruntime.InferenceSession(folder + '/kokoro/model.onnx', providers=['CPUExecutionProvider'])
    letters = EspeakPhonemizer()

    def say(text):
        p = ' '.join(''.join(s) for s in letters.phonemize('en-gb-x-rp' if british else 'en-us', text))
        for a, b in SOUNDS + (BRITISH if british else AMERICAN):
            p = p.replace(a, b)
        ids = [known[c] for c in p if c in known][:500]
        s = model.run(None, {'input_ids': np.array([[0, *ids, 0]], np.int64), 'style': style[len(ids)], 'speed': np.ones(1, np.float32)})[0].reshape(-1)
        loud = np.flatnonzero(np.abs(s) > .01)  # the silence around it
        return s[max(0, loud[0] - 1200):loud[-1] + 2400] if len(loud) else s, 24000
    return say


say = (kokoro if sys.argv[2].startswith('kokoro-') else piper)(*sys.argv[1:3])
for text in sys.stdin:
    s, rate = say(text.strip()) if text.strip() else (np.zeros(0, np.float32), 1)
    on = s[np.abs(s) > .02]
    if len(on):  # every voice equally loud, and as loud as the music (about -19 LUFS)
        s = s * min(.107 / np.sqrt(np.mean(on ** 2)), .95 / np.abs(s).max())
    s = (s * 32767).astype('<i2').tobytes()
    sys.stdout.buffer.write(struct.pack('<II', rate, len(s)) + s)
    sys.stdout.buffer.flush()
