# 6-role video pipeline

Makes voiced vertical videos (1080x1920, Hindi narration, captions, quiet
original music) that post as both an Instagram Reel and a YouTube Short, each
approved by two reviewers before it can be posted.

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
1. Setup: `bash pipeline/setup.sh` (installs the voice, fonts, models). Use a
   work folder outside the repo, e.g. `~/run`.
2. **Research:** Trend Researcher gets N+2 (N = videos this run), the used
   topics and the latest insights. Output `ideas.json`.
3. **Idea review:** Content Lead approves, rejects, or returns ideas with
   feedback (max 2 rounds back to the researcher), then writes N plans.
4. **Production:** one Editor subagent per video (run up to 3 at once).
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
- No two videos on the same day share the same theme + voice pair; the same
  theme at most twice a day.
- Rotate hook styles; no hook style twice in a row.
- Change `seed` and `music.seed` every video; rotate music moods.
- Vary structure: different visual-type order, length 25 to 45 s.
- Topics: never repeat within 30 days (`state/topics_used.json`).
- Record each video's choices in `state/variety.json`.

## Link automation (comment / DM to get the link)
Every video ends with a keyword ("DM में NOTES भेजो"). The DM responder
routine reads Instagram DMs through Windsor and replies to anyone who sent a
day's keyword with that video's official link (`state/links.json`).
Instagram only allows a reply within 24 hours of the person's message, so it
runs every 2 hours. Comments that contain a keyword get a short public reply
asking them to DM the keyword (Windsor can't send a private reply to a comment).
Following is asked for, never required: it can't be checked through the API.

## Content rules (all roles)
Only verified facts; no misleading clickbait; no copyrighted footage, music,
logos or characters; no finance, health or legal advice; no impersonation;
Instagram AI label on (`is_ai_generated: true`) because the voice is AI-made;
YouTube description says "Voice: AI generated".

## Files
- `lib/render.py` voiced video from a plan (calls `tts.py`, `music.py`)
- `lib/qa.py` measurements + contact sheet + frames for reviewers
- `plan_schema.md` plan format and visual types
- `routines/` the full prompts for the scheduled runs (production A/B/C,
  posting, DM link responder, weekly analytics)
- `state/` config, used topics, variety log, keyword links, DM log, insights
