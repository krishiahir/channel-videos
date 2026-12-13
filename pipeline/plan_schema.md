# Video plan format (reel-maker style)

Every video is one folder `<workdir>/<video_id>/` with two files:

1. `reel.json`: a reel-maker spec. Follow `reel_maker/references/spec.md` for the
   format and every scene type, and `reel_maker/examples/sellbird.json` for a
   complete example. Add these fields to it:
   - `"video_id"`, `"slot"`, `"topic"`, `"category"`, `"keyword"`, `"official_link"`, `"sources": [...]`
   - `"short_cta"`: one extra beat (same fields as a beat) that replaces the last
     beat in the YouTube Short. Text: "Link description mein hai. Aise hi AI tricks
     ke liye subscribe karo!" (vary the wording), scene `rows` or `roles` that shows
     "Link: Description mein" and "Subscribe". No DM or comment ask.
   - `"short_post"`: `{yt_title, caption, hashtags}` for YouTube. The caption is the
     YouTube description: the official link, the sources, and "Voice: AI generated".
   - `"post"`: `{yt_title, caption, hashtags}` for Instagram (caption ends with the
     keyword ask).
   - `"voice": "voice.mp3"`, `"out_dir": "out"`.
2. `voice_lines.json`: the narration for the voice, a list of strings in
   **Devanagari**, one per beat in the same order, then the `short_cta` line last.
   Same meaning and order as the Roman `text` of each beat. Write English tool words
   the way they are spoken ("कैनवा", "ए आई", "डी एम"). Keep "..." where the beat has it.

## Script rules (from `reel_maker/references/script-formula.md`)
- 9 to 10 beats, about 110 to 130 words, about 40 to 45 seconds.
- Curiosity first: don't name the tool before the second-to-last beat ("Naam hai... X.").
- Order: hook, the twist, why it matters, 2 to 3 beats on what it does, who it's for,
  the biggest benefit, the name reveal, the CTA.
- Every beat ends in `.`, `!`, `?` or `...`. One or two short sentences per beat.
- Every line must be visual; pick the scene type that shows it.
- Headline per beat: 2 to 4 words in caps, the second part in the red box.
- Every claim true and checked at the official source. "Free" only if it is.
- The look is fixed (office, presenter, paper headline, 3-word captions). Variety
  comes from the topic, the hook, the scene types and their order, the colours in
  scenes, the presenter poses, and night/day beats. Never reuse a script structure
  word for word.

## CTA (last beat), by `pipeline/state/config.json` → `link_route`
- `comment_reply` (default; works with Windsor today): "Link chahiye? Comment karo
  KEYWORD, main reply mein bhej dunga!" The responder routine replies to the comment
  with the official link.
- `manychat` (only once ManyChat is set up for the keyword): "Link chahiye? Comment
  karo KEYWORD, main seedha DM mein bhej dunga!"
The `cta` scene's `dm` field must match the route (for `comment_reply`, write the
reply text, e.g. "Ye raha link: canva.com/canva-cora").
Keyword: one word in capitals, 3 to 8 letters, unique for the day.
