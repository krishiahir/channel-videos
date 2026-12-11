# Plan format (one JSON file per video)

```json
{
  "id": "2026-12-11-v03",
  "slot": "10:00",
  "topic": "NotebookLM flashcards from your notes",
  "category": "students",
  "keyword": "NOTES",
  "official_link": "https://notebooklm.google.com/",
  "sources": [{"url": "https://...", "what_it_confirms": "..."}],

  "theme": "neon",          // midnight|paper|neon|sunrise|ocean|mint|slate|lemon
  "seed": 4817,             // any integer; changes background details and motion
  "voice": "hf_alpha",      // hm_omega|hm_psi (male), hf_alpha|hf_beta (female)
  "speed": 1.0,             // 0.95 to 1.1
  "music": {"mood": "curious", "seed": 91, "level_db": -24},  // upbeat|calm|curious|tech
  "hook_style": "question", // question|number|stop_doing|story|before_after|wrong_way

  "scenes": [
    {"text": "Exam से पहले notes याद नहीं होते?",
     "say":  "एग्ज़ाम से पहले नोट्स याद नहीं होते?",
     "visual": {"type": "hook", "kicker": "STUDENTS", "title": "Notes याद नहीं होते?",
                "sub": "ये free AI trick देखो", "icon": "📚"}}
  ],

  "youtube_title": "... #shorts",
  "youtube_description": "...\n\nLink: https://...\nSources: ...\nVoice: AI generated",
  "youtube_tags": ["..."],
  "instagram_caption": "...",
  "cover_line": "Canva का नया AI: Cora",   // big line under the hook on the cover image
  "dm_message": "Hindi DM reply with the official link and 2-3 steps",
  "variants": {"youtube": {"last_scene": {
    "text": "ऐसी daily AI tricks के लिए subscribe करो। Link description में है।",
    "say": "ऐसी डेली ए आई ट्रिक्स के लिए सब्सक्राइब करो। लिंक डिस्क्रिप्शन में है।",
    "visual": {"type": "cta", "title": "रोज़ नई AI trick", "box": "SUBSCRIBE", "sub": "Link description में"}}}}
}
```

## Visual types (scene `visual`)
| type | fields | use for |
|---|---|---|
| hook | title, kicker?, sub?, icon? | first scene |
| steps | title, items[2-5] | how-to steps; items appear one by one with the voice |
| checklist | title, items[2-5] | tips or features (ticks instead of numbers) |
| prompt | title?, text, chips?[2-4] | a prompt to copy; it types itself in, then chips pop in |
| chat | title?, messages[{from: you\|ai, text}] (2-3) | example question and answer |
| compare | title?, left_head, left, right_head, right, badge? | before/after, wrong/right; left card, then right, then badge |
| poster | poster{shop, kicker?, big, line?, footer?, date?, bg, fg, accent (#hex)}, headline?, edit_to?, frame? ("phone"), frame_label? | show the RESULT (a made-up sample design, auto-marked SAMPLE); edit_to animates a value change; frame "phone" shows it as a status/story |
| bignum | number, label, kicker?, icon? | one striking, verified number |
| browser | title?, url, lines[] | which site to open (text only, no logos); lines appear one per sentence |
| cta | keyword, title?, line?, sub?, icon? | last scene of the Reel (DM keyword) |
| cta (no keyword) | title?, box ("SUBSCRIBE"), sub?, icon? | last scene of the YouTube Short (no DMs on Shorts) |

## Two versions of each video
Instagram Reels can use the DM keyword; YouTube Shorts can't (no DMs). Every
plan has `variants.youtube.last_scene`: a cta scene without `keyword` that asks
to subscribe and says the link is in the description. Render the Short with
`render.py PLAN WORKDIR OUT_youtube.mp4 youtube`. Both versions go through
both reviews.

Rules: `say` is Devanagari only. Spell acronyms letter by letter with spaces
("ए आई", "डी एम", "पी डी एफ") so the voice doesn't blend them. No scene over
9 seconds of speech; something new should appear every 2 to 4 seconds. When
the video promises a result (a poster, a reply, a plan), show that result in
the first scene. `text` and `say` have the same number of
sentences (ending in । ? ! or .). For steps/checklist/chat, write one sentence
per item so each item appears as it is spoken. Keep on-screen text short;
the narration carries the detail.
