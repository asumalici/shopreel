# Brand content engine: build brief

## Goal
One pipeline that makes and posts Instagram content for several brands, each in its own style.
First clients: **Azuri Fashion** (Shopify store, azuri-fashion.com) and **Terminiks** (a booking/scheduling app, "termin" in Albanian and German).
Later: turn the best performers into Meta ads.

## New project, reuse only publishing
publix-i (`~/Instagram-Automation`) is a news tool (articles → posts), so this is a separate project with a much higher bar for post quality.
Reuse from it only the Instagram/Reels publishing (`src/publish.py`) and Cloudinary hosting, and the Claude-subscription text step (`claude -p`, no paid API).

## Pipeline (per brand, per run)
1. **Source** — where the raw material comes from
   - Azuri: products from Shopify (title, price, images, URL, "new" or "on sale"). Pulled from the public shop by `grab_products.py` (sitemap + `/products/<handle>.json`); no token needed.
   - Terminiks: app screenshots, logo and a list of feature/pain-point ideas ("customers forget appointments", "no more phone calls to book").
2. **Brief** — Claude writes a JSON brief: hook, 3–4 beats, caption, hashtags, CTA, language (sq / de / en), and a **video prompt** for the video model.
3. **Video**
   - Azuri: product photo → **image-to-video** via the owner's **Higgsfield subscription**, using the official Higgsfield CLI (`npm i -g @higgsfield/cli`, `higgsfield auth login`, skills via `npx skills add higgsfield-ai/skills`). It uses plan credits, no API key. It is driven by an agent (`claude -p` with the `/higgsfield:generate` skill), and results land in his Higgsfield Assets. Not yet tested: unattended runs and downloading the result. Fallback: the pay-as-you-go Higgsfield API (separate wallet).
   - Supplier photos often have colour-swatch strips or text printed on them: pick or crop clean photos before generating. Output: 5–10 s clip of the garment moving or worn, then Remotion adds price, brand text and end card.
   - Terminiks: **animated motion-graphics videos, not AI video**. Style TBD: the owner will show reference videos when we start building. Likely Remotion templates fed by the Claude brief.
4. **Review** — the drafts go to the dashboard; the brand owner approves with one click (approval mode). Auto-publish only once the output is trusted.
5. **Publish** — Instagram Graph API as a Reel (Business/Creator account, Facebook login token per brand). Set `is_ai_generated=true` on AI clips. Check the quota with `content_publishing_limit`.

## Brand profile (one file per brand)
```yaml
name: azuri
instagram_account_id: ...
languages: [de, sq]
source: shopify            # or: folder
tone: "elegant, short, no emojis spam"
visual: { font: ..., colors: [...], logo: logo.png, end_card: true }
video_mode: ai_image_to_video   # terminiks: motion_graphics
posts_per_week: 5
example_posts: [urls of posts they like]   # used as style references in the prompt
```

## What to get from each friend
- Instagram professional account + to be added to their Facebook page/Business Manager (for the token)
- Azuri: logo, fonts, 5 posts/accounts they like, which products to push, Higgsfield login (for the CLI)
- Terminiks: about 5 reference animated videos in the style he wants, app screenshots, logo, launch date, target customers (salons? doctors? both?)

## Later: Meta ads
Use the free claude-ads plugin (github.com/AgriciDaniel/claude-ads, MIT) for audits, ad copy and monitoring instead of building our own. Its `ads-dna` skill can also draft a brand profile from the website.
Same briefs → Marketing API: ad creative from the best organic Reels (by reach/saves), campaign as **PAUSED** so a human sets budget and starts it. Needs ad account access and app review for `ads_management`.

## Done
- `grab_products.py`: downloads every product (data + all photos) from the public shop. The shop rate-limits, so the first full run is slow; re-runs skip finished products.
- `src/claude_cli.py`, `src/publish.py`: copied from publix-i (news-only checks removed).
- `make_drafts.py <brand>`: Claude (subscription) picks the cleanest photo and writes hook, on-screen text, caption, hashtags and the video prompt → `drafts/<product>/brief.json` + `photo.jpg`. Tested on 2 products.
- `brands/azuri.json`: brand profile with the owner's answers (tone, offers, rules, priority products, logo).
- `render.py`: Reel (1080x1920, hook + zoom or AI clip + price + logo end card) and feed post (1080x1350).
- `video_models.py`: providers `zoom` (free) and `higgsfield` (CLI in `tools/`, subscription credits, `generate create <model> --start-image --wait`). Add more providers there.
- `app.py` + `static/`: the web UI.
- The shop rate-limits hard (waits grow to 150 s after a burst). Grab only what we post (`--limit`), not the whole catalogue at once.

## Run
Double-click `start.command` (or `.venv/bin/python app.py`) → http://127.0.0.1:8765: Higgsfield login, video model per brand, download by article number, make drafts, edit, make video, approve.
Command line:
```
.venv/bin/python grab_products.py https://azuri-fashion.com --limit 10
.venv/bin/python make_drafts.py azuri --count 3
```

## Order of work
1. Brand profiles + Shopify source + Azuri product video (1 manual test video in Higgsfield first, to check quality and price per clip)
2. Terminiks animated template (after seeing the reference videos)
3. Approval flow per brand in the dashboard
4. Scheduled posting
5. Meta ads

## Acceptance
- One command makes 3 Azuri draft Reels from real products and 1 Terminiks animated Reel, each shown in the dashboard with its caption.
- Approve → appears on the right Instagram account.
- Cost per Azuri video is logged.
