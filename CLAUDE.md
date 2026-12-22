# ShopReel: notes for Claude

Local app that turns a Shopify shop's products into Instagram Reels and posts, and publishes them on a schedule.
First brand: AZURI (azuri-fashion.com, @fashionazuri). Roadmap and history: `PROMPT.md`.

## Pipeline
1. `grab_products.py <shop> --sku AZ-1,AZ-2 --brand azuri`: product data and all photos into `products/<handle>/`.
   If the brand has a Shopify API connection (`shopify_api.py`, `.secrets/<brand>.shopify.json`: Dev Dashboard app,
   client credentials grant, Admin GraphQL, products found by their AZ tag), it uses that. Otherwise it uses the
   public pages (sitemap cached in `products/_catalog.json` → `/products/<handle>.json`), which Shopify rate-limits.
2. `make_drafts.py <brand> --count N`: runs `claude -p` (the user's Claude subscription, never a paid API)
   with the Read tool. Claude picks the cleanest photo and writes the caption, hashtags and video prompt
   → `drafts/<handle>/brief.json` + `photo.jpg`. The brand's priority products go first.
3. `video_models.py`: providers. `zoom` = free built-in. `higgsfield` = official Higgsfield CLI in `tools/`
   (subscription credits, `higgsfield generate create <model> --start-image photo --wait --json`) → `clip.mp4`.
   Add a provider = add a function + an entry in `PROVIDERS`.
   Higgsfield only: `color_shift` gives a `COLOR_SHIFT_CHANCE` (50%) chance that the garment changes mid-video to one of
   the product's real other colours (`photo_color` / `other_colors` in the brief, written by the draft step).
4. `render.py <brand>`: `reel.mp4` (1080x1920, clip or slow zoom, logo end card) and `post.jpg` (1080x1350).
5. `posting.py`: Instagram connection (`.secrets/<brand>.json`), publishing via `src/publish.py`, and the schedule.
6. `app.py` + `static/`: FastAPI web UI on 127.0.0.1:8765 and the scheduler thread (checks every 30 s).
   UI: three views (Drafts, Schedule, Connections) in plain HTML/CSS/JS, font bundled in `static/fonts`. The stage takes its
   background from the garment's colour (`garmentColour` in `app.js`). `renderWeek` previews the queue: keep it in step with
   `next_in_queue` in `posting.py`.

## Rules that came from the owner. Keep them.
- Captions in English (`language` in the brand file). Quiet luxury tone: no puns, rhymes, season clichés,
  exclamation marks or hype words. The owner found lines like "Karamell für kalte Tage" cringe.
- No text on the image or video except the brand mark and article number (his own post style:
  wide-spaced name top-left, `AZ-xxxx` bottom-left over a thin line). Price and details go in the caption.
- End card: logo only.
- Prices only exactly as in the shop (`price_de` → `52,99 €`). `make_drafts.py` appends the price if Claude leaves it out.
- No discount codes exist. Never invent codes, sales, reviews or materials.
- Real offers: free EU shipping, 30-day returns, PayPal/Klarna/Apple Pay/Google Pay, Klarna pay later, new pieces every Friday.

## Safety rules in the code. Don't remove them.
- Publishing is journaled (`publish.json` / `publish_reel.json` in the draft folder). If the outcome is unclear,
  the draft becomes `check_instagram` and is never retried automatically: Instagram may already have posted it.
- A schedule slot is marked used before posting. A slot missed by more than 30 minutes is skipped, not posted late.
- AI-made clips are posted with `is_ai_generated=true` (Meta's AI label).
- The shop rate-limits hard (HTTP 429, waits grow to minutes). Keep `DELAY` in `grab_products.py` slow and
  only download the products you need.
- Secrets never go to the browser or into brand files.

## Not done yet
- The Higgsfield video step hasn't been run with a real account. Check `higgsfield model get <model>` for
  each model's params (duration, aspect ratio) and add them in `higgsfield_clip`.
- Instagram tokens from the dashboard last about 60 days. Refreshing them isn't automated yet.
- The posting API can't add music.
- Meta ads: planned with the free claude-ads plugin (see `PROMPT.md`).
- Second client: Terminiks (animated videos, style not decided).

## Run
`.venv/bin/python app.py` (Windows: `.venv\Scripts\python app.py`). Self-checks: `python posting.py`, `python render.py` runs its asserts first.
