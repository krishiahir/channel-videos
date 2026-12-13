#!/usr/bin/env python3
"""Turn a screen recording or a website into frames for the phone_footage / browser_footage scenes.

  # from a screen recording the user gave you (desktop = browser scene, phone = phone scene)
  python3 footage.py video  recording.mp4  frames_dir  --browser      # 1000 px wide frames
  python3 footage.py video  recording.mp4  frames_dir  --phone        # 432x768 portrait crop

  # film a website scrolling, frame by frame at 30 fps, with its clock under control (smooth GSAP/Lenis)
  python3 footage.py site   https://example.com   frames_dir  [--phone|--desktop]  [--seconds 26]
  python3 footage.py site   /path/index.html      frames_dir  --phone  --node-modules /path/node_modules

--node-modules: serve cdnjs/jsdelivr URLs from a local node_modules folder (when the CDN is blocked).
Scroll keyframes: --kf "0:0,3.4:0,6.2:0.075,...,26.5:1"  (seconds:fraction of page height)."""
import asyncio, os, re, subprocess, sys

DEFAULT_KF = [(0, 0), (3.4, 0), (6.2, .075), (8.6, .14), (11.2, .30), (13.4, .42), (16.4, .60), (18.8, .72), (21.4, .86), (24.2, 1.0), (26.5, 1.0)]
CLOCK = """(()=>{let T=0;const base=Date.now();let q=[],id=0;
performance.now=()=>T; Date.now=()=>base+T;
window.requestAnimationFrame=cb=>{q.push([++id,cb]);return id};
window.cancelAnimationFrame=i=>{q=q.filter(x=>x[0]!==i)};
window.__step=dt=>{T+=dt; if(window.ScrollTrigger) ScrollTrigger.update();
  const c=q; q=[]; c.forEach(([i,cb])=>{try{cb(T)}catch(e){}});
  document.getAnimations().forEach(a=>{try{a.currentTime=T}catch(e){}}); return T};})();"""


def from_video(src, out, phone):
    os.makedirs(out, exist_ok=True)
    vf = "fps=30,scale=-2:768,crop=432:768" if phone else "fps=30,scale=1000:-2"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", vf, "-q:v", "2", os.path.join(out, "%04d.jpg")], check=True)
    print(len(os.listdir(out)), "frames ->", out)


def chrome_path():
    for p in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if os.path.exists(p): return p
    return None


async def from_site(url, out, phone, kf, nm):
    from playwright.async_api import async_playwright
    os.makedirs(out, exist_ok=True)
    vw, vh, dsf = (432, 768, 2.5) if phone else (1280, 578, 1.5625)
    def local(u):
        if not nm: return None
        m = re.match(r"https://cdnjs\.cloudflare\.com/ajax/libs/gsap/[\d.]+/(.+)$", u)
        if m: return f"{nm}/gsap/dist/{m.group(1)}"
        m = re.match(r"https://cdn\.jsdelivr\.net/npm/((?:@[^/]+/)?[^/@]+)(?:@[^/]+)?/(.+)$", u)
        if m: return f"{nm}/{m.group(1)}/{m.group(2)}"
    CT = {".js": "application/javascript", ".css": "text/css", ".woff2": "font/woff2", ".woff": "font/woff"}
    async def handler(route):
        p = local(route.request.url)
        if p and os.path.exists(p):
            await route.fulfill(path=p, content_type=CT.get(os.path.splitext(p)[1], "application/octet-stream"))
        else:
            await route.continue_()
    if os.path.exists(url): url = "file://" + os.path.abspath(url)
    ss = lambda x: x * x * (3 - 2 * x)
    def y_at(t):
        for (a, fa), (b, fb) in zip(kf, kf[1:]):
            if t < b: return fa + (fb - fa) * ss((t - a) / (b - a))
        return kf[-1][1]
    async with async_playwright() as p:
        kw = {"executable_path": chrome_path()} if chrome_path() else {}
        b = await p.chromium.launch(args=["--no-sandbox"], **kw)
        pg = await b.new_page(viewport={"width": vw, "height": vh}, device_scale_factor=dsf)
        await pg.add_init_script(CLOCK)
        await pg.route("**/*", handler)
        await pg.goto(url, wait_until="load", timeout=60000)
        await pg.evaluate("document.fonts.ready"); await pg.wait_for_timeout(800)
        await pg.evaluate("__step(1); window.ScrollTrigger && ScrollTrigger.refresh()")
        Hh = await pg.evaluate("document.documentElement.scrollHeight - innerHeight")
        n = int(kf[-1][0] * 30)
        for f in range(n):
            await pg.evaluate(f"window.scrollTo(0,{int(y_at(f / 30) * Hh)}); __step({1000 / 30})")
            await pg.screenshot(path=os.path.join(out, f"{f:04d}.jpg"), type="jpeg", quality=92)
        await b.close()
    print(n, "frames ->", out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3: print(__doc__); sys.exit(1)
    kind, src, out = a[:3]; phone = "--phone" in a
    if kind == "video":
        from_video(src, out, phone)
    else:
        kf = DEFAULT_KF
        if "--kf" in a: kf = [tuple(map(float, x.split(":"))) for x in a[a.index("--kf") + 1].split(",")]
        if "--seconds" in a:
            s = float(a[a.index("--seconds") + 1]); k = s / DEFAULT_KF[-1][0]; kf = [(t * k, f) for t, f in DEFAULT_KF]
        nm = a[a.index("--node-modules") + 1] if "--node-modules" in a else None
        asyncio.run(from_site(src, out, phone, kf, nm))
