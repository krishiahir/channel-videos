"""Fallback voice: read the Devanagari voice lines with the offline Kokoro voice.

Usage: python3 kokoro_voice.py VOICE_LINES.json OUT.wav [voice] [speed] [gap_seconds]
VOICE_LINES.json is a list of strings (one per beat, then the short CTA line).
Lines are separated by 0.45 s of silence so the reel aligner finds the beats.
Use this only when the ElevenLabs MP3 can't be made or downloaded."""
import json, os, sys
import numpy as np, soundfile as sf
from kokoro_onnx import Kokoro

MODEL_DIR = os.environ.get("MODEL_DIR", os.path.expanduser("~/kokoro-models"))


def main(lines_path, out, voice="hm_omega", speed=1.08, gap=0.45):
    k = Kokoro(os.path.join(MODEL_DIR, "kokoro-v1.0.onnx"), os.path.join(MODEL_DIR, "voices-v1.0.bin"))
    lines = json.load(open(lines_path, encoding="utf-8")); sr = 24000
    parts = [np.zeros(int(.15 * sr), np.float32)]
    for line in lines:
        a, sr = k.create(line, voice=voice, speed=float(speed), lang="hi")
        nz = np.where(np.abs(a) > 0.01)[0]
        parts += [a[max(0, nz[0] - 240): nz[-1] + 480], np.zeros(int(float(gap) * sr), np.float32)]
    sf.write(out, np.concatenate(parts), sr)
    print(out)


if __name__ == "__main__":
    main(*sys.argv[1:6])
