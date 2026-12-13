"""Build the Instagram Reel and the YouTube Short from ONE voice recording.

Usage: python3 reel_variants.py SPEC.json VOICE.(mp3|wav) WORKDIR

SPEC is a reel-maker spec (pipeline/reel_maker/references/spec.md) whose last
beat is the Reel CTA (comment keyword), plus a "short_cta" beat (same fields as
a beat) for the YouTube ending. The voice must read every beat in order and
then the short_cta line, with a pause between lines (one ElevenLabs call).

Writes WORKDIR/reel/<name>.mp4 (+ cover.jpg, post.txt) and
WORKDIR/short/<name> short.mp4 (+ cover, post), and WORKDIR/variants.json."""
import copy, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reel_maker", "scripts"))
import make_reel as M


def cut(src, segs, out):
    """Concatenate [(start, end)] pieces of src into out (wav), with 0.35 s air between pieces."""
    parts = []
    for i, (a, b) in enumerate(segs):
        parts.append(f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS[p{i}]")
    gap = "".join(f"[p{i}]" for i in range(len(segs)))
    fc = ";".join(parts) + f";{gap}concat=n={len(segs)}:v=0:a=1[o]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-filter_complex", fc, "-map", "[o]", "-ar", "44100", out], check=True)


def main(spec_path, voice, work):
    work, voice = os.path.abspath(work), os.path.abspath(voice)
    spec = json.load(open(spec_path)); os.makedirs(work, exist_ok=True)
    beats, sc = spec["beats"], spec["short_cta"]
    texts = [b["text"] for b in beats] + [sc["text"]]
    times = M.align(voice, texts, spec.get("noise", "-35dB"))
    n = len(beats)
    for b, (a, e) in zip(beats, times[:n]): b["start"], b["end"] = a, e
    total = M.duration(voice)
    out = {"align": times}
    # Reel: everything up to the end of the Reel CTA (+ 0.25 s)
    reel_end = min(total, times[n - 1][1] + 0.25)
    reel = copy.deepcopy(spec); reel.pop("short_cta"); reel["voice"] = os.path.join(work, "voice_reel.wav")
    reel["out_dir"] = os.path.join(work, "reel")
    cut(voice, [(0, reel_end)], reel["voice"])
    # Short: beats 1..n-1, then the short CTA line
    first_end = times[n - 2][1] + 0.25
    sa, se = times[n]
    short = copy.deepcopy(spec); short.pop("short_cta"); short["name"] = spec.get("name", "reel") + " short"
    short["voice"] = os.path.join(work, "voice_short.wav"); short["out_dir"] = os.path.join(work, "short")
    cut(voice, [(0, first_end), (max(0, sa - 0.2), min(total, se + 0.25))], short["voice"])
    offs = first_end - (max(0, sa - 0.2))
    last = copy.deepcopy(sc); last["start"], last["end"] = round(sa + offs, 3), round(se + offs, 3)
    short["beats"] = short["beats"][:n - 1] + [last]
    if spec.get("short_post"): short["post"] = spec["short_post"]
    for v, name in ((reel, "spec_reel.json"), (short, "spec_short.json")):
        p = os.path.join(work, name); json.dump(v, open(p, "w"), ensure_ascii=False, indent=1)
        M.build(p, "full")
        out[name] = p
    json.dump(out, open(os.path.join(work, "variants.json"), "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
