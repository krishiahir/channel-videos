"""Automatic checks and review material for a finished video.

Usage: python3 qa.py OUT.mp4 WORKDIR
Writes WORKDIR/qa.json, WORKDIR/contact_sheet.jpg (one frame per second) and
WORKDIR/frames/fXX.jpg (full-size frames every 3 seconds) for the reviewers.
"""
import json
import os, shutil
import re
import subprocess
import sys

from PIL import Image


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def loudness(path, extra=None):
    r = sh(["ffmpeg", "-hide_banner", "-i", path, *(extra or []), "-af", "ebur128", "-f", "null", "-"])
    m = re.findall(r"I:\s+(-?[\d\.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def silences(path, min_len=1.0):
    r = sh(["ffmpeg", "-hide_banner", "-i", path, "-af", f"silencedetect=n=-40dB:d={min_len}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([\d\.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d\.]+)", r.stderr)]
    return list(zip(starts, ends))


def main(mp4, workdir):
    probe = json.loads(sh(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", mp4]).stdout)
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    a = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    dur = float(probe["format"]["duration"])
    fps = eval(v["r_frame_rate"])
    rp = os.path.join(workdir, "render.json")
    render = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {"scenes": [], "captions": []}
    vw = os.path.join(workdir, "voice.wav"); mw = os.path.join(workdir, "music.wav")
    has_v = os.path.exists(vw)
    music_db = None
    voice_l = loudness(vw) if has_v else None
    music_l = loudness(mw) if os.path.exists(mw) else None
    plan_level = None
    issues = []
    res = {
        "file": mp4, "size_mb": round(os.path.getsize(mp4) / 1e6, 2),
        "width": v["width"], "height": v["height"], "fps": round(fps, 2), "duration": round(dur, 2),
        "has_audio": bool(a), "final_lufs": loudness(mp4),
        "voice_lufs_raw": voice_l, "music_lufs_raw": music_l,
        "voice_gaps_over_1s": silences(vw, 1.0) if has_v else [],
        "scenes": render["scenes"], "voice": render.get("voice"), "theme": render.get("theme"),
    }
    if (v["width"], v["height"]) != (1080, 1920):
        issues.append("not 1080x1920")
    if not a:
        issues.append("no audio")
    if not (15 <= dur <= 60):
        issues.append(f"duration {dur:.1f}s outside 15-60s")
    if res["final_lufs"] is not None and abs(res["final_lufs"] + 14) > 2:
        issues.append(f"final loudness {res['final_lufs']} LUFS, target -14")
    if res["voice_gaps_over_1s"]:
        issues.append(f"voice has silent gaps: {res['voice_gaps_over_1s']}")
    if res["size_mb"] > 95:
        issues.append("file over 95 MB (YouTube via Windsor allows 100 MB)")
    if render["scenes"] and render["scenes"][0] > 4.5:
        issues.append(f"hook scene is {render['scenes'][0]}s; keep the first scene under 4.5s")
    long = [i + 1 for i, d in enumerate(render["scenes"]) if d > 9.0]
    if long:
        issues.append(f"scenes over 9 s (split or shorten): {long}")
    res["auto_issues"] = issues

    # review material
    fr = os.path.join(workdir, "frames")
    shutil.rmtree(fr, ignore_errors=True)
    os.makedirs(fr, exist_ok=True)
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf", "fps=1/3,scale=540:960", os.path.join(fr, "f%02d.jpg")])
    tiles = os.path.join(workdir, "tiles")
    shutil.rmtree(tiles, ignore_errors=True)
    os.makedirs(tiles, exist_ok=True)
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf", "fps=1,scale=216:384", os.path.join(tiles, "t%03d.jpg")])
    ims = sorted(os.listdir(tiles))
    cols = 8
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 216, rows * 384), "black")
    for i, n in enumerate(ims):
        sheet.paste(Image.open(os.path.join(tiles, n)), ((i % cols) * 216, (i // cols) * 384))
    sheet.save(os.path.join(workdir, "contact_sheet.jpg"), quality=85)
    res["review_material"] = {"contact_sheet": os.path.join(workdir, "contact_sheet.jpg"),
                              "frames_dir": fr, "captions": render.get("captions", [])}
    json.dump(res, open(os.path.join(workdir, "qa.json"), "w"), ensure_ascii=False, indent=1)
    return res


if __name__ == "__main__":
    r = main(sys.argv[1], sys.argv[2])
    print(json.dumps({k: r[k] for k in r if k != "review_material"}, ensure_ascii=False, indent=1))
