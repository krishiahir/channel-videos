# Publishing: Instagram Reels + YouTube Shorts

## Video (one file serves both platforms)
- 1080×1920 (9:16), 30 fps, H.264 video, AAC audio, `+faststart`. `make_reel.py` already outputs this.
- Keep the length at 40–55 s. Shorts must stay under 3 minutes, and shorter reels retain viewers better.

## Cover: required for every post
`<Name> cover.jpg` is 1080×1920. Its text, face and CTA sit inside the **centre 1080×1350** area, because Instagram crops the cover to 4:5 in the feed and 3:4 on the profile grid, and YouTube shows vertical thumbnails at 4:5 on home/explore.
- Keep it vertical. YouTube replaces a 16:9 custom thumbnail on a vertical video with an auto-generated frame on the home, explore and subscriptions pages.
- Before you post, make sure the cover's keyword tag matches the CTA keyword.

### Instagram Reel
1. Upload the MP4 → Next.
2. Tap **Edit cover** → **Add from camera roll** → choose the cover JPG → Done.
3. Check the **Profile grid** preview: the text must sit fully inside the crop.
4. Paste the caption and hashtags from `post.txt` → Share.

Through an API or scheduler: set the Reel's cover image (Instagram Graph API: `cover_url` on the REELS media container). Schedulers such as Later or Sked have a "custom cover" field.

### YouTube Short
1. YouTube Studio → Create → Upload → the MP4. Title from `post.txt` (keep `#shorts`), and the caption as the description.
2. Under **Thumbnail** → **Upload file** → the cover JPG. This needs a verified channel (phone verification). YouTube limits how many custom thumbnails you can upload per day; if you hit the limit, retry after 24 h.
3. After publishing, use the pencil/edit icon on the Short in Studio to add or change the thumbnail.

Through the API: upload the video, then call `thumbnails.set` with the cover JPG.

## Comment → DM automation
- The keyword in the voice, the CTA scene, the cover tag and the caption must all match (for example STORY).
- The automation (ManyChat or similar) must trigger on comments containing that keyword and DM the link plus short setup steps.
- Pin a comment that repeats the keyword: "Comment STORY and I'll DM you the link."

## Caption template
```
<hook line from beat 1-2>
<one-line outcome>

Comment "<KEYWORD>" and I'll DM you the link.

#AI #Claude #<Topic> #<Audience> #AItools
```
