# ShopReel

ShopReel turns the products in your Shopify shop into finished Instagram posts and Reels, and posts them on a schedule.

You type an article number like `AZ-1118`. ShopReel downloads the product and its photos. Claude picks the best photo and writes the caption. ShopReel then renders a Reel and a picture in your brand style, and posts it when you want.

It runs on your own computer (Mac or Windows). Your logins and keys stay on your computer.

---

## Contents
1. [What it does](#what-it-does)
2. [What it costs](#what-it-costs)
3. [Install (once)](#install-once)
4. [Start the app](#start-the-app)
5. [Connect your accounts](#connect-your-accounts)
6. [Daily use](#daily-use)
7. [Automatic posting (schedule)](#automatic-posting-schedule)
8. [Changing the style and texts](#changing-the-style-and-texts)
9. [Troubleshooting](#troubleshooting)
10. [How it works inside](#how-it-works-inside)

---

## What it does

| Step | What happens |
|---|---|
| **1. Products** | Downloads a product from the shop: name, price, sizes, colours, description and all photos |
| **2. Draft** | Claude looks at the photos and picks the cleanest one (no supplier text, no colour swatch strips). It writes an English caption with the exact shop price, hashtags, and a prompt for the video model |
| **3. Video** | Either a free built-in slow zoom on the photo, or a real AI video from **Higgsfield** (uses your Higgsfield credits) |
| **4. Render** | A **Reel** (1080×1920, ending on the AZURI logo) and a **picture** (1080×1350). Both are in the account's own style: `AZURI` top left, the article number bottom left over a thin line, no prices or slogans on the image |
| **5. Check** | You see every draft in the app, edit the caption, and click *Approve* or *Reject* |
| **6. Post** | *Post now*, or automatically at the times you set |

Everything shows up in one page in your browser: **http://127.0.0.1:8765**

---

## What it costs

| Part | Cost |
|---|---|
| ShopReel | Free (runs on your computer) |
| Shopify API | Free, included in every Shopify plan |
| Claude (captions, photo choice) | Included in your Claude subscription, no extra API costs |
| Instagram posting | Free (official Meta API) |
| Cloudinary (hosts the file so Instagram can fetch it) | Free plan is enough |
| Higgsfield AI videos | Uses credits from your Higgsfield subscription. The built-in zoom video costs nothing |

---

## Install (once)

You need three programs:

1. **Python 3.11 or newer**: https://www.python.org/downloads/
   On Windows, tick **"Add python.exe to PATH"** during install.
2. **Node.js** (LTS version): https://nodejs.org. Only needed for Higgsfield videos.
3. **Claude Code**: https://claude.ai/code. After installing, open a terminal, type `claude` once and log in with your Claude account.

Then download ShopReel (green **Code** button on GitHub → *Download ZIP*, or `git clone`), unzip it, and run the setup:

- **Mac:** double-click `setup_mac.command`. If macOS blocks it: right-click → *Open*.
- **Windows:** double-click `setup_windows.bat`

Setup takes 1–2 minutes and says "Setup done" at the end.

---

## Start the app

- **Mac:** double-click `start.command`
- **Windows:** double-click `start_windows.bat`

The browser opens **http://127.0.0.1:8765**.
**Keep the black window open.** If you close it, the app stops and nothing gets posted.

---

## Connect your accounts

All connections are on the **Connections** page of the app. Keys are saved in the `.secrets` folder on your computer and never shown again in the browser. Never send this folder to anyone.

### Shopify (recommended, about 10 minutes)
Without this, ShopReel reads the public shop pages. Shopify blocks that after many downloads (you then have to wait 10–15 minutes). With the API it is fast and never blocked.

1. Open the **Shopify Dev Dashboard** (dev.shopify.com) and log in with the shop owner account.
2. **Create app**, give it a name (e.g. *ShopReel*).
3. Under the app version's **Access / Scopes**, add **`read_products`** and release the version.
4. **Install** the app on your store.
5. Copy the **Client ID** and **Client secret** from the app's settings.
6. In ShopReel, box **Shopify**: enter your store domain (`your-store.myshopify.com`, see Shopify admin → Settings → Domains), the Client ID and the Client secret, then click **Connect Shopify**.

It should say *Connected: AZURI*.

### Higgsfield (for real AI videos)
1. Box **Video model** → **Log in to Higgsfield**. A browser window opens. Log in there.
2. Under **Provider**, choose *Higgsfield (subscription)*, then a **Model**, then **Save video setting**.
3. On a draft, click **Make video**. It takes a few minutes, and the Reel is then rebuilt with the AI video.

AI videos are posted with Instagram's "AI info" label, as Meta requires.

### Instagram
The account must be a **Business or Creator** account.

1. On https://developers.facebook.com create an app (type *Business*) and add the product **Instagram**.
2. Go to **Instagram → API setup with Instagram login** → add your Instagram account → **Generate token**. Copy the token.
3. Create a free account on https://cloudinary.com. In the dashboard, copy the **Cloud name**, **API key** and **API secret**.
4. In ShopReel, box **Instagram**: paste the token and the three Cloudinary values → **Connect Instagram**.

It should say *Connected as @fashionazuri*.
The token lasts about **60 days**. Then generate a new one and connect again.

---

## Daily use

1. Click **Add products** and type article numbers, e.g. `AZ-1118, AZ-1676`, then **Download and make drafts**.
   The progress shows under **Jobs** (click a job to see details).
2. The drafts appear in the strip at the bottom. Click one (or use the arrow keys) to see its Reel, picture and caption.
3. Edit the caption if you want, then **Save caption**.
4. **Approve** what may be posted, **Reject** what may not.
5. **Post now as Reel** posts immediately, or leave it to the schedule.

**Make drafts** (also under **Add products**) makes drafts from products already downloaded (priority products first).

---

## Automatic posting (schedule)

Page **Schedule**. It also shows which draft is planned for which slot in the next 7 days:

| Setting | Meaning |
|---|---|
| Post automatically | On/off switch |
| Times | e.g. `11:00, 19:00` (24-hour clock, your computer's time) |
| Days | Which weekdays |
| Max posts per day | Upper limit, e.g. `2` |
| Post as | Reel or picture |
| Only post drafts I approved | Recommended. If off, unchecked drafts get posted too |

Then click **Save schedule**. Automatic posting can only be switched on once Instagram is connected.

Rules built in:
- Approved drafts go first, oldest first.
- If the app or computer was off at a posting time, that slot is **skipped**, not posted late.
- If Instagram doesn't clearly confirm a post, the draft is marked *check Instagram* and **never sent twice automatically**. Look at the account and decide yourself.

On a Mac, `start.command` keeps the computer awake while the app runs. On Windows, set "Sleep" to *Never* while it should post.

---

## Changing the style and texts

The easiest way: open the ShopReel folder in **Claude Code** and ask for what you want, for example:
- "Make the captions shorter and add the sizes at the end"
- "Post only Monday to Friday at 9:00 and 18:00"
- "Use German captions again"
- "Add a second brand for AZURI MEN"

`CLAUDE.md` explains to Claude how everything is built and which rules apply.

To edit by hand, the brand file is **`brands/azuri.json`**:
- `language`: `en` or `de`
- `tone`: how captions should sound, with good and bad examples
- `offers`: real shop facts that may appear in captions (shipping, returns, payment)
- `rules`: hard rules (exact prices, no discount codes)
- `priority_products`: these get drafts first
- `visual`: fonts and colours
- `schedule`: same as the Schedule box

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "The shop is blocking downloads" | Too many downloads from the public shop pages. Wait 10–15 minutes, or connect the Shopify API (never blocked). |
| "Claude Code is not installed" / draft fails | Open a terminal, type `claude`, log in once. Then try again. |
| Higgsfield "not logged in" | Click *Log in to Higgsfield* again. If it says the tool is missing, install Node.js and run setup again. |
| Instagram "Invalid OAuth access token" | Token expired (about 60 days) or copied wrong. Generate a new one and connect again. |
| Page looks old after an update | Reload the page. |
| Nothing gets posted | Is the black window still open? Is *Post automatically* ticked? Are there **approved** drafts? Look under **Jobs** for errors. |
| A draft says "check Instagram" | The app isn't sure whether the post went out. Check the account. Never post it again blindly. |

---

## How it works inside

```
grab_products.py   products and photos (Shopify API if connected, otherwise public shop pages)
make_drafts.py     Claude (your subscription, "claude -p") picks the photo, writes caption and video prompt
video_models.py    video providers: built-in zoom, Higgsfield (CLI, subscription credits). More can be added
render.py          Reel (1080x1920) and picture (1080x1350) in the brand style
posting.py         Instagram connection, publishing, schedule
shopify_api.py     optional Shopify API connection
src/publish.py     Instagram publishing (official Graph API, journaled, never double-posts)
app.py + static/   the web app at 127.0.0.1:8765 and the background scheduler
brands/            one settings file per brand, plus logo and fonts
```

Folders created while running (not in Git):
`products/` (downloaded products), `drafts/` (one folder per post: `brief.json`, `photo.jpg`, `reel.mp4`, `post.jpg`), `.secrets/` (keys), `.venv/` and `tools/` (installed by setup).

Self-checks: `python posting.py`, `python shopify_api.py`, `python render.py azuri` (runs its checks first).

Fonts: Belleza and Lato, free under the SIL Open Font License (`brands/azuri_assets/fonts/`).
