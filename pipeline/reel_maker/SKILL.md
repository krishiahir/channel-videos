---
name: reel-maker
description: Make a 40-50 second vertical Hinglish explainer reel (Instagram Reels + YouTube Shorts) about an AI tool, skill or website, voiced by the ElevenLabs Bunty voice, with an animated presenter, app-screen scenes, word captions, a name reveal at the end, a comment-keyword CTA, plus a cover image and post text. Use whenever the user asks for a reel, short, promo video or "video like the Sellbird one".
---

# Reel Maker: curiosity reels with Bunty's voice

One run produces three files, every time:
1. `<Name>.mp4`: 1080×1920, 30 fps, H.264 + AAC, around 40–50 s
2. `<Name> cover.jpg`: 1080×1920 cover for the **Instagram Reel cover** and the **YouTube Shorts thumbnail**
3. `<Name> post.txt`: YouTube title, caption, CTA line, hashtags and the cover-upload reminder

**Never post or hand over a reel without its cover.** The cover is part of the deliverable, not an extra.

## The look (keep it consistent: this is the channel's style)
- A light illustrated office: cream wall, window, lamp, bookshelf, plant, wooden desk, soft depth blur.
- A presenter in a teal hoodie at the desk. He lip-syncs to the voice, blinks and points at the screen. Poses: `point`, `idle`, `surprised`, `sleep`.
- Each beat gets one app-like screen (a card, phone or browser) that slides in from the right and out to the left.
- A paper-tag headline at the top, with the second half in a red box ("RAAT KE **3 BAJE**").
- Captions on a paper strip, three words at a time, with the spoken word highlighted in yellow.
- A soft beat under the voice, a whoosh on every cut, and a small punch-zoom on every cut.

## Workflow

### 1. Research the tool
Look up what the tool really does: its official page or repo, plus a web search. Every claim in the script must be true. "Free" is only allowed if it is, so say "open-source / runs on your Claude plan" when that's the truth. Never invent numbers.

### 2. Write the script
Read `references/script-formula.md`. The rules in short:
- 9–10 beats, Hinglish, written in Roman letters. Each beat is one or two short sentences, and the whole script is about 110–130 words (≈ 42 s).
- **Curiosity first. Don't name the tool until the second-to-last beat** ("Naam hai... X."), and don't include setup steps.
- Order: hook → what it does (3–4 beats) → who it's for → the biggest benefit → name reveal → CTA "Link chahiye? Comment karo <KEYWORD>, main seedha DM mein bhej dunga!"
- Use "..." for dramatic pauses. Every beat must end in `.`, `!`, `?` or `...`, because the aligner needs those pauses.

Show the user the script, unless the automation runs unattended. It's cheap to change now and costly after the voice is generated.

### 3. Voice (ElevenLabs, Bunty)
Use the ElevenLabs connector. The default voice is **Bunty**, `voice_id: ibbx9zDYGvLgtYzRbqqG`, on `model_id: eleven_v4`, with `generations_count: 1`. Load the tools with ToolSearch: `creative_generate_speech`, `creative_get_flow_run_status`, `creative_get_generations`.
1. Call `creative_generate_speech` with `prompt` = all beats joined with spaces, starting with `[excited] `. You can also pass the Devanagari version of the same lines, since Bunty is a Hindi voice. Make **one** call only: never call it again to "retry", because each call charges credits.
2. Poll `creative_get_flow_run_status` (flow_id, session_ids), waiting `poll_after_seconds` between calls, until `all_completed`.
3. Call `creative_get_generations` → take `preview_url` (or `full_res_url`) → `curl -sSfL -o voice.mp3 "<url>"`.
   - This needs `elevenlabsusercontent.com` in the allowed network domains. If curl gets a 403, ask the user to download the MP3 from ElevenLabs and attach it, or to allow that domain under claude.ai → Settings → Capabilities.
4. If the user attaches their own MP3, use it as it is.

### 4. Footage (only if the tool has a website or app to show)
- From a screen recording the user gives you: `python3 scripts/footage.py video rec.mp4 frames_dir --browser` (desktop) or `--phone`.
- From a URL or HTML file: `python3 scripts/footage.py site <url|index.html> frames_dir --phone`. This films the page frame by frame with a controlled clock, so scroll animations come out smooth. Add `--node-modules <dir>` when the page's CDNs are blocked; serve GSAP and Lenis from npm.
- Never use photos of real public figures that you found on the web. The user's own recordings of their own site are fine.

### 5. Build the spec
Write `reel.json` following `references/spec.md`, starting from `examples/sellbird.json` (app-screen scenes only) or `examples/uiux-story.json` (with website footage). Map each beat to the scene type that *shows* what the line says (see the scene catalogue in the spec reference). Keep the CTA keyword identical everywhere: script, `cta.keyword`, cover `tag`, caption.

### 6. Align → stills → render
```bash
pip install cairocffi opencv-python-headless numpy playwright --break-system-packages   # once
python3 scripts/make_reel.py reel.json --align-only   # prints each beat's start-end from the voice's pauses
python3 scripts/make_reel.py reel.json --stills       # out/stills/contact.png: look at it
python3 scripts/make_reel.py reel.json                # full build, ~1 min per 45 s
```
- **Check the alignment printout.** Each beat should end where its sentence ends. If one is off, write `start`/`end` into that beat in the JSON; they override the aligner.
- **Look at the contact sheet.** Check for no overlapping text, panels inside the frame, and a headline that matches the line.
- After the build, spot-check 6–8 frames across the video and confirm the duration.

### 7. Deliver and post
Send the user all three files. When posting, through a connector or by hand, read `references/publishing.md`:
- **Instagram Reel:** upload the MP4, then under **Edit cover → Add from camera roll** choose `cover.jpg`. If you post through the API, pass the cover image as the Reel's cover.
- **YouTube Short:** upload the MP4, then under **Thumbnail → Upload file** choose `cover.jpg`. This needs a verified account. If you post through the API, set the thumbnail after the upload.
- Paste the caption and hashtags from `post.txt`. The comment-to-DM automation must listen for the same keyword.

## Files
- `scripts/engine.py`: drawing engine (background, presenter, headline, captions, all scene types)
- `scripts/make_reel.py`: spec → aligned beats → video + audio mix + cover + post text
- `scripts/footage.py`: screen recording or website → frames for phone/browser scenes
- `references/script-formula.md`: hook formula, beat rules, two full example scripts
- `references/spec.md`: JSON format and every scene type with its fields
- `references/publishing.md`: platform specs, cover rules, upload steps, caption template
- `examples/*.json`: two complete, working specs
