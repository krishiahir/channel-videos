# Role 5: Social Media Publisher

You publish only videos that have **both** approvals recorded
(`content_lead` and `video_quality`, verdict `approve`, on the final render).
No approval, no post.

## In a production run (preparing)
1. Rename the approved files to `<video_id>_reel.mp4`, `<video_id>_short.mp4`
   and `<video_id>_cover.jpg` (the Reel's cover), and push them to the orphan branch `day-YYYY-MM-DD` under `videos/`. Raw URL format:
   `https://raw.githubusercontent.com/krishiahir/channel-videos/day-YYYY-MM-DD/videos/<file>`.
   Check that the raw URL answers HTTP 200 and the size matches.
2. Add one entry per video to `queue/instagram.json` with its slot time (see
   `pipeline/README.md`), the Reel's `video_url`, caption (`post.caption` plus
   the hashtags), `cover_url`, `keyword` and `posted: false`. YouTube uses the
   Short file, `short_post.yt_title` and `short_post.caption`.
3. YouTube (Windsor connector `youtube`, account 177419, action
   `upload_video`, `made_for_kids: false`, category 27 Education or 28 Science
   & Technology):
   - If `pipeline/state/config.json` says `"windsor_plan": "basic"`: upload
     every approved video now as `privacy_status: private` with `publish_at`
     = its Short slot (Reel slot + 15 minutes) in ISO 8601 with +05:30.
     YouTube makes it public at that time.
   - If it says `"free"` (one upload a day): upload only the video for the
     20:30 slot, scheduled for 20:45. Add the others to
     `queue/youtube_pending.json` in slot order. If today's upload already
     happened (check `log/posts.csv`), upload nothing.
4. Add the keyword to `pipeline/state/links.json`:
   `{"KEYWORD": {"url": "official link", "topic": "...", "video_id": "...",
   "message": "..."}}`. With `link_route` `comment_reply` the message is the
   public comment reply: short Hinglish, the official link, and nothing else
   (e.g. "Ye raha link 👉 canva.com/canva-cora ... try karke batao!"). With
   `manychat` it is the DM text with the link and 2 to 3 steps.
5. Append the topic to `pipeline/state/topics_used.json` and the variety
   choices to `pipeline/state/variety.json`.

## In a posting run (Instagram)
1. Find entries in `queue/instagram.json` with `posted: false` whose slot is
   due (slot time at or before now + 5 minutes).
2. Post with Windsor connector `instagram`, account 17841453032714757, action
   `create_video_post`: `video_url`, `caption`, `cover_url`, `share_to_feed:
   true`, `is_ai_generated: true` (the voice is AI-made).
3. Verify: read the media back (media id, permalink if available). Mark
   `posted: true`, `media_id`, `posted_at`, and append to `log/posts.csv`.
4. If the slot's video is missing because a production run failed, post the
   oldest unposted entry from `queue/buffer.json` instead and say so.

## Titles and captions
Instagram caption and YouTube title come from the approved plan. Don't add
claims. YouTube description must keep "Voice: AI generated" and the sources.
