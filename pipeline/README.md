# 6-role video pipeline

Makes 40 to 50 second vertical Hinglish explainer reels (1080x1920) in the
channel's reel-maker style (`reel_maker/`: illustrated office, teal-hoodie
presenter, app-screen scenes, paper headlines, 3-word captions, name reveal,
comment-keyword CTA), voiced by the ElevenLabs Bunty voice. Each video comes in
two versions from one voice recording: an Instagram Reel and a YouTube Short.
Each is approved by two reviewers before it can be posted.

## Roles (instructions in `roles/`)
| # | Role | Runs in | Does |
|---|---|---|---|
| 1 | Trend Researcher | production run | finds ideas with official sources |
| 2 | Senior Research & Content Lead | production run | approves ideas, writes plans, fact-checks finished videos |
| 3 | Video Editor & Narrator | production run | renders the voiced video, fixes review notes |
| 4 | Senior Video Quality Reviewer | production run | reviews hook, pacing, narration, captions, visuals, sound |
| 5 | Social Media Publisher | production + posting runs | stores, schedules and posts only double-approved videos |
| 6 | Growth & Monetization Analyst | Sunday analytics run | weekly numbers and next tests, saved to `state/insights.md` |

The routine's own session is the orchestrator: it starts each role as a
subagent (Agent tool) with that role's file, passes files between them, and
enforces the review loops. Subagents never post anything themselves.

## Production run flow
1. Setup: `bash pipeline/setup.sh` (installs the reel-maker fonts and
   libraries, and the offline fallback voice). Use a
   work folder outside the repo, e.g. `~/run`.
2. **Research:** Trend Researcher gets N+2 (N = videos this run), the used
   topics and the latest insights. Output `ideas.json`.
3. **Idea review:** Content Lead approves, rejects, or returns ideas with
   feedback (max 2 rounds back to the researcher), then writes N plans
   (`reel.json` + `voice_lines.json`, see `plan_schema.md`).
3b. **Voice:** the orchestrator makes one ElevenLabs Bunty recording per video
   (one call only, never retried, because each call spends credits). If the
   download host `elevenlabsusercontent.com` isn't reachable, or anything
   fails after the call, it uses the offline Kokoro voice (`lib/kokoro_voice.py`).
4. **Production:** one Editor subagent per video (run up to 3 at once).
   `lib/reel_variants.py` aligns the beats on the voice once and renders both
   the Reel and the Short.
5. **Two reviews, in parallel, per video:** Content Lead (facts) and Video
   Quality Reviewer (craft). Both return JSON verdicts with timestamped notes.
6. **Revisions:** if either asks for changes, the Editor fixes exactly those
   notes and re-renders, and **both** reviewers review the new cut again.
   Max 2 revision rounds. A video that still isn't approved by both is
   dropped (never posted); use a spare idea if time allows.
7. **Publish prep:** Publisher stores approved videos, queues Instagram,
   schedules or queues YouTube, writes keyword links and state, and appends
   every verdict to `log/reviews/YYYY-MM-DD.jsonl`.

## Daily schedule (Asia/Kolkata)
| Slot | Reel (Instagram) | Short (YouTube) | Made by |
|---|---|---|---|
| 1 | 07:00 | 07:15 | run A (04:00) |
| 2 | 08:30 | 08:45 | run A |
| 3 | 10:00 | 10:15 | run A |
| 4 | 12:00 | 12:15 | run A |
| 5 | 13:30 | 13:45 | run B (09:30) |
| 6 | 15:30 | 15:45 | run B |
| 7 | 17:30 | 17:45 | run B |
| 8 | 19:00 | 19:15 | run C (14:30) |
| 9 | 20:30 | 20:45 | run C |
| 10 | 22:00 | 22:15 | run C |

Instagram can't schedule through the API, so posting runs fire at the Reel
times. YouTube can: with Windsor's Basic plan every Short is uploaded private
with `publish_at` at its slot. On Windsor's free plan only one YouTube upload a
day works, so only the 20:30 video goes to YouTube (at 20:45) and the rest wait
in `queue/youtube_pending.json`. `state/config.json` holds the plan setting.

Run A also keeps `queue/buffer.json` stocked with 2 approved evergreen videos,
so a posting slot still has a video if a production run fails.

## Variety rules (so the channel doesn't look mass-produced)
The look stays the same on purpose (it's the channel's brand), so everything
else must change:
- Topics: never repeat within 30 days (`state/topics_used.json`).
- Rotate hook styles; no hook style twice in a row.
- Vary the scene types and their order, the colours inside scenes, the
  presenter poses, night/day beats and the cover sticker. Never reuse a script
  structure word for word.
- Record each video's choices in `state/variety.json`.

## Link automation (comment to get the link)
`state/config.json` → `link_route` decides how links go out.
- `comment_reply` (default): the Reel says "Comment karo KEYWORD, main reply
  mein bhej dunga". The link responder routine reads comments through Windsor
  every 2 hours and replies to each keyword comment with that video's link
  (`state/links.json`). Windsor can't read or send Instagram DMs.
- `manychat`: once ManyChat is set up for the keywords, the Reel promises the
  link in DM ("main seedha DM mein bhej dunga") and ManyChat sends it; the
  responder does nothing.
Following is asked for, never required: it can't be checked through the API.

## Content rules (all roles)
Only verified facts; no misleading clickbait; no copyrighted footage, music,
logos or characters; no finance, health or legal advice; no impersonation;
Instagram AI label on (`is_ai_generated: true`) because the voice is AI-made;
YouTube description says "Voice: AI generated".

## Files
- `reel_maker/` the reel-maker skill (engine, scenes, fonts, script formula)
- `lib/reel_variants.py` Reel + Short from one spec and one voice file
- `lib/kokoro_voice.py` offline fallback voice from `voice_lines.json`
- `lib/render.py`, `tts.py`, `music.py` the older plain style (not used now)
- `lib/qa.py` measurements + contact sheet + frames for reviewers
- `plan_schema.md` plan format and visual types
- `routines/` the full prompts for the scheduled runs (production A/B/C,
  posting, link responder, weekly analytics)
- `state/` config, used topics, variety log, keyword links, DM log, insights
