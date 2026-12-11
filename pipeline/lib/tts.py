"""Hindi narration with the offline Kokoro voice.

Each scene's `say` text (Devanagari spelling of what is spoken) is split into
sentences, and each sentence is synthesised separately so that captions can be
timed to the real audio. Returns per-scene WAV files and sentence timings.
"""
import json
import os
import re
import sys

import numpy as np
import soundfile as sf

MODEL_DIR = os.environ.get("MODEL_DIR", os.path.expanduser("~/kokoro-models"))
VOICES = ["hm_omega", "hm_psi", "hf_alpha", "hf_beta"]
SR = 24000

_kokoro = None


def kokoro():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(os.path.join(MODEL_DIR, "kokoro-v1.0.onnx"),
                         os.path.join(MODEL_DIR, "voices-v1.0.bin"))
    return _kokoro


LATIN = re.compile(r"[A-Za-z]")


def split_sentences(text):
    parts = re.split(r"(?<=[।!?\.])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def synth_scene(say, voice, speed, out_wav):
    """Returns (duration_seconds, [(sentence, start, end), ...])."""
    if LATIN.search(say):
        raise ValueError(
            "`say` must be Devanagari only (write English words as spoken, "
            f"e.g. चैटजीपीटी): {say!r}")
    k = kokoro()
    pieces, timings, t = [], [], 0.0
    gap = np.zeros(int(SR * 0.18), dtype=np.float32)
    for s in split_sentences(say):
        audio, sr = k.create(s, voice=voice, speed=speed, lang="hi")
        assert sr == SR
        audio = audio.astype(np.float32)
        # trim leading/trailing near-silence so pacing stays tight
        idx = np.where(np.abs(audio) > 0.01)[0]
        if len(idx):
            audio = audio[max(0, idx[0] - 600): idx[-1] + 1200]
        d = len(audio) / SR
        timings.append((s, t, t + d))
        pieces += [audio, gap]
        t += d + len(gap) / SR
    full = np.concatenate(pieces) if pieces else np.zeros(SR, np.float32)
    sf.write(out_wav, full, SR)
    return len(full) / SR, timings


def run(plan_path, workdir):
    plan = json.load(open(plan_path, encoding="utf-8"))
    voice = plan.get("voice", "hm_omega")
    speed = float(plan.get("speed", 1.0))
    os.makedirs(workdir, exist_ok=True)
    out = []
    for i, sc in enumerate(plan["scenes"]):
        wav = os.path.join(workdir, f"scene{i:02d}.wav")
        dur, tim = synth_scene(sc["say"], voice, speed, wav)
        out.append({"wav": wav, "duration": dur, "sentences": tim})
    json.dump(out, open(os.path.join(workdir, "tts.json"), "w"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2]), ensure_ascii=False)[:400])
