# reel.json: spec format

```json
{
  "name": "Sellbird Reel",                 // output file names
  "voice": "voice.mp3",                    // relative to the JSON file
  "out_dir": "out",
  "tail": 1.6,                             // seconds held after the last word (optional)
  "noise": "-35dB",                        // pause detection threshold (optional)
  "cover": { "lines": ["LINE 1", "LINE 2", "LINE 3"], "highlight": 1, "sticker": "FREE", "tag": "Comment SELL" },
  "post":  { "yt_title": "...", "caption": "...", "hashtags": ["#AI", "#Claude"] },
  "beats": [
    { "text": "Spoken line, Roman Hinglish.",   // captions + alignment
      "headline": ["FIRST PART", "RED PART"],
      "pose": "point",                          // point (default) | idle | surprised | sleep
      "night": false,                           // dark window/room (fades out at the end of the last night beat)
      "hold": 0,                                // keep this scene this many seconds into the next line
      "start": 0.0, "end": 2.7,                 // optional manual timing; otherwise found from pauses
      "scene": { "type": "...", ... } }
  ]
}
```

Colours can be names (`ink grey white red green blue yellow paper purple orange`) or hex values (`"#7A2130"`).

## Scene types

| type | Use it to show | Fields |
|------|----------------|--------|
| `phone_lock` | "3 baje", "while you sleep", notifications arriving | `time`, `date`, `status` (when there are no notifications), `notifications: [[app, msg] ×≤4]`, `slide_up` |
| `phone_footage` | the product on a phone (portrait footage) | `frames` (dir), `start` (s), `speed` |
| `browser_footage` | a website in a browser (landscape footage) | `frames`, `url` (address bar), `start`, `speed`, `height` (default 452) |
| `rows` | before/after list, salary/cost/"employee card" | `title`, `title_color`, `big`, `big_sub`, `rows: [[label, old, new]]` (old "" = plain row), `note`, `stamp`, `stamp_color`, `stamp_at` (0–1) |
| `compare` | old way vs AI (days vs minutes) | `title`, `left: {label, value}`, `right: {label, value, timer_seconds}`, `stamp` |
| `prompt` | "just tell it the topic", the AI picks things | `title`, `prompt`, `results: [{label, value} or {label, colors: [...]}] ×≤3` |
| `map` | finds customers or places | `query`, `pins: [[name, hit]] ×≤5`, `result` |
| `email` | spam vs a personal message | `bad_title`, `bad_lines ×≤4`, `bad_stamp`, `to`, `subject`, `body ×≤4`, `good_stamp` |
| `inbox` | replies sorted, meeting booked | `title`, `replies: [[who, msg, hot]] ×≤3`, `hot_label`, `meeting: {day, date, title, sub}` |
| `roles` | who it's for | `items: [[title, subtitle, colour]] ×≤3`, `stamp` |
| `grid` | many kinds of output (4 mini sites or cards) | `items: [{title, sub, bg, fg, accent}] ×≤4`, `stamp`, optional `sub_size` (default 22; 42 reads at phone size), `center_last` (3 items: 3rd card centred), `highlight` (index of the winning card: ring + tick) |
| `code_cost` | no fees, no code | `title`, `old`, `new`, `code_line`, `stamp` |
| `reveal` | the name reveal | `reveal_word` (the spoken word that triggers the pop, e.g. "Sellbird." or "UI"), `path`, `slug`, `name_lines` (1–2 lines), `colors`, `sub`, `chips ×≤3` |
| `cta` | comment keyword + DM arrives | `keyword`, `comments: [[user, msg]] ×≤3`, `dm` |

- `chat` with a `question` field draws an interview-style chat instead of the quick-reply flow: `title`, `title_color`, `asker`, `question` (big, `q_size` default 72), `answerer`, `reply` (with typing dots, `reply_size` default 54), `static: true` (all in place at t=0).
- Beat field `"settled": true`: the headline and panel are already in place on the beat's first frame (no slide-in, no blink) — use on the first beat for a composed frame 0.

## Timing notes
- Scene cuts fall in the middle of the pause between two lines, so the screen changes as the next line starts.
- The reveal pops on the spoken word; it is timed from the word's position within the line. Put `"hold": 1.0` on the reveal beat when it is short, so the name stays up for about 2 s.
- Footage: `start` is in seconds of the footage and `speed` is footage seconds per reel second. Point a scene at the part of the footage that *shows* the line (for example, the moment the train moves on "train chal padti hai").

## Adding a new scene type
Write `P_<name>(ctx, t, d, T, s)` in `engine.py`. It draws inside the card area `PX, PY, PW, PH` (110, 330, 860, 760), which is scaled to 84% automatically. Register it in `PANELS`. Use `card`, `box`, `text`, `stamp`, `popin`, `typed`, `badge` and `strike` for a consistent look. Animate with `prog(t, a, b)`, `eout` and `eback`, and keep everything finished by `0.8 × d`.
