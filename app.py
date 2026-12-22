"""ShopReel local web app: products → drafts → videos → posts, per brand.

Run: .venv/bin/python app.py   then open http://127.0.0.1:8765
"""
import json, re, subprocess, sys, threading, time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import posting
import shopify_api
import video_models

ROOT = Path(__file__).parent
PY = sys.executable
app = FastAPI()


@app.middleware("http")
async def no_stale_ui(request, call_next):
    # the browser must re-check the page and its scripts, or it keeps showing an old version after an update
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
(ROOT / "drafts").mkdir(exist_ok=True)
app.mount("/drafts", StaticFiles(directory=ROOT / "drafts"), name="drafts")

SAFE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,120}$")
jobs = []  # newest last; one job runs at a time
job_lock = threading.Lock()


def safe(name):
    if not SAFE.match(name):
        raise HTTPException(400, "invalid name")
    return name


def brand_path(brand):
    p = ROOT / "brands" / f"{safe(brand)}.json"
    if not p.exists():
        raise HTTPException(404, "unknown brand")
    return p


def load_brand(brand):
    return json.loads(brand_path(brand).read_text())


def run_job(title, steps):
    """steps: list of callables returning text; runs in a thread, one job at a time."""
    job = {"id": len(jobs) + 1, "title": title, "status": "queued", "log": "", "started": time.time()}
    jobs.append(job)

    def work():
        with job_lock:
            job["status"] = "running"
            try:
                for step in steps:
                    job["log"] += (step() or "") + "\n"
                job["status"] = "done"
            except Exception as e:  # shown in the UI, nothing is lost: each script writes its files atomically
                job["log"] += f"ERROR: {e}\n"
                job["status"] = "failed"

    threading.Thread(target=work, daemon=True).start()
    return job


def script(*args):
    def step():
        r = subprocess.run([PY, *args], cwd=ROOT, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()
        if r.returncode != 0:
            raise RuntimeError(out[-800:])
        return out[-2000:]
    return step


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


@app.get("/api/state")
def state(brand: str = "azuri"):
    b = load_brand(brand)
    drafts = []
    for p in sorted((ROOT / "drafts").glob("*/brief.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        brief = json.loads(p.read_text())
        if brief.get("brand") != brand:
            continue
        d = p.parent
        brief["handle"] = d.name
        brief["files"] = {f: f"/drafts/{d.name}/{f}?v={int((d / f).stat().st_mtime)}"
                          for f in ("post.jpg", "reel.mp4", "clip.mp4", "photo.jpg") if (d / f).exists()}
        drafts.append(brief)
    products = sum(1 for _ in (ROOT / "products").glob("*/product.json"))
    return {
        "brands": [p.stem for p in (ROOT / "brands").glob("*.json")],
        "brand": b, "drafts": drafts, "products_downloaded": products,
        "providers": {k: v["name"] for k, v in video_models.PROVIDERS.items()},
        "jobs": jobs[-8:][::-1],
    }


@app.get("/api/higgsfield/status")
def hf_status():
    return video_models.higgsfield_status()


@app.post("/api/higgsfield/login")
def hf_login():
    # opens the browser for Higgsfield's own sign-in; the token is stored by the CLI, never by us
    subprocess.Popen([video_models.HIGGSFIELD, "auth", "login"], cwd=ROOT)
    return {"ok": True}


@app.post("/api/higgsfield/logout")
def hf_logout():
    video_models.hf("auth", "logout")
    return {"ok": True}


@app.get("/api/higgsfield/models")
def hf_models():
    try:
        return video_models.higgsfield_models()
    except Exception as e:
        raise HTTPException(400, str(e))


class VideoSetting(BaseModel):
    provider: str
    model: str = ""


@app.post("/api/brand/{brand}/video")
def set_video(brand: str, v: VideoSetting):
    if v.provider not in video_models.PROVIDERS:
        raise HTTPException(400, "unknown provider")
    if v.provider != "zoom" and not v.model:
        raise HTTPException(400, "pick a model")
    b = load_brand(brand)
    b["video"] = {"provider": v.provider, "model": v.model}
    brand_path(brand).write_text(json.dumps(b, ensure_ascii=False, indent=2))
    return b["video"]


class Grab(BaseModel):
    skus: str


@app.post("/api/brand/{brand}/grab")
def grab(brand: str, g: Grab):
    skus = ",".join(s.strip().upper() for s in g.skus.replace(" ", ",").split(",") if s.strip())
    if not re.fullmatch(r"[A-Z0-9-]+(,[A-Z0-9-]+)*", skus):
        raise HTTPException(400, "Article numbers like AZ-1741, separated by commas")
    # download, then draft and render exactly these products
    return run_job(f"Download + drafts {skus}", [script("grab_products.py", load_brand(brand)["shop"], "--sku", skus, "--brand", brand),
                                                  script("make_drafts.py", brand, "--sku", skus),
                                                  script("render.py", brand)])


class Count(BaseModel):
    count: int = 3


@app.post("/api/brand/{brand}/drafts")
def make(brand: str, c: Count):
    load_brand(brand)
    n = str(max(1, min(c.count, 10)))
    return run_job(f"{n} new drafts", [script("make_drafts.py", brand, "--count", n), script("render.py", brand)])


@app.post("/api/drafts/{handle}/video")
def make_video(handle: str):
    folder = ROOT / "drafts" / safe(handle)
    brief = json.loads((folder / "brief.json").read_text())
    setting = load_brand(brief["brand"]).get("video") or {"provider": "zoom", "model": ""}
    provider = video_models.PROVIDERS[setting["provider"]]

    def clip():
        prompt, new_color = (video_models.color_shift(brief) if setting["provider"] == "higgsfield"
                             else (brief["video_prompt"], None))
        info = provider["make"](setting["model"], folder / "photo.jpg", prompt, folder / "clip.mp4")
        brief["video"] = {**setting, **{k: v for k, v in info.items() if k == "url"}, "color_shift": new_color}
        (folder / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2))
        shift = f", colour shift to {new_color}" if new_color else ""
        return f"video from {provider['name']} {setting['model']}{shift}".strip()

    return run_job(f"Video for {brief['title'][:40]}", [clip, script("render.py", brief["brand"], "--only", handle)])


class Edit(BaseModel):
    caption: str | None = None
    status: str | None = None


@app.post("/api/drafts/{handle}")
def edit(handle: str, e: Edit):
    path = ROOT / "drafts" / safe(handle) / "brief.json"
    brief = json.loads(path.read_text())
    if e.status and e.status not in ("draft", "approved", "rejected"):
        raise HTTPException(400, "bad status")
    if brief.get("status") in ("published", "check_instagram"):
        raise HTTPException(400, "already sent to Instagram")
    for k, v in e.model_dump().items():
        if v is not None:
            brief[k] = v
    path.write_text(json.dumps(brief, ensure_ascii=False, indent=2))
    return brief


# ---------- Shopify API (optional; without it the public shop pages are used) ----------

class ShopifyConnect(BaseModel):
    store: str
    client_id: str
    client_secret: str


@app.get("/api/brand/{brand}/shopify")
def shopify_status(brand: str):
    load_brand(brand)
    return shopify_api.status(brand)


@app.post("/api/brand/{brand}/shopify")
def shopify_connect(brand: str, c: ShopifyConnect):
    load_brand(brand)
    try:
        return shopify_api.connect(brand, c.store, c.client_id, c.client_secret)
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # network errors: show them, keep nothing
        raise HTTPException(400, f"Could not reach Shopify: {type(e).__name__}")


@app.post("/api/brand/{brand}/shopify/disconnect")
def shopify_disconnect(brand: str):
    load_brand(brand)
    shopify_api.disconnect(brand)
    return shopify_api.status(brand)


# ---------- Instagram + schedule ----------

class Connect(BaseModel):
    access_token: str
    cloud_name: str
    cloud_key: str
    cloud_secret: str


@app.get("/api/brand/{brand}/instagram")
def ig_status(brand: str):
    load_brand(brand)
    return posting.status(brand)


@app.post("/api/brand/{brand}/instagram")
def ig_connect(brand: str, c: Connect):
    load_brand(brand)
    try:
        return posting.connect(brand, c.access_token, c.cloud_name, c.cloud_key, c.cloud_secret)
    except (posting.PublishError, KeyError, ValueError) as e:
        raise HTTPException(400, str(e) or "connection failed")


@app.post("/api/brand/{brand}/instagram/disconnect")
def ig_disconnect(brand: str):
    load_brand(brand)
    posting.disconnect(brand)
    return posting.status(brand)


class PublishReq(BaseModel):
    format: str = "reel"


@app.post("/api/drafts/{handle}/publish")
def publish_now(handle: str, r: PublishReq):
    folder = ROOT / "drafts" / safe(handle)
    brief = json.loads((folder / "brief.json").read_text())
    if r.format not in ("reel", "post"):
        raise HTTPException(400, "format is reel or post")
    if brief.get("status") in ("published", "check_instagram"):
        raise HTTPException(400, "already sent to Instagram")
    if not posting.status(brief["brand"])["connected"]:
        raise HTTPException(400, "connect Instagram first")
    return run_job(f"Post {brief['title'][:40]}", [lambda: posting.publish_draft(brief["brand"], folder, r.format)])


class Schedule(BaseModel):
    enabled: bool
    times: list[str]
    days: list[int]
    max_per_day: int
    format: str
    require_approval: bool


@app.post("/api/brand/{brand}/schedule")
def set_schedule(brand: str, sc: Schedule):
    if not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in sc.times) or not sc.times:
        raise HTTPException(400, "times like 11:00, 19:30")
    if not set(sc.days) <= set(range(7)) or not 1 <= sc.max_per_day <= 25 or sc.format not in ("reel", "post"):
        raise HTTPException(400, "invalid schedule")
    if sc.enabled and not posting.status(brand)["connected"]:
        raise HTTPException(400, "connect Instagram before turning on automatic posting")
    b = load_brand(brand)
    b["schedule"] = sc.model_dump() | {"times": sorted(set(sc.times))}
    brand_path(brand).write_text(json.dumps(b, ensure_ascii=False, indent=2))
    return b["schedule"]


def scheduler():
    while True:
        for p in (ROOT / "brands").glob("*.json"):
            try:
                b = json.loads(p.read_text())
                sc = b.get("schedule") or {}
                folder = posting.tick(p.stem, sc, ROOT / "drafts")
                if folder:
                    brand, fmt = p.stem, sc.get("format", "reel")
                    run_job(f"Scheduled post {folder.name}", [lambda b=brand, f=folder, x=fmt: posting.publish_draft(b, f, x)])
            except Exception as e:  # keep the scheduler alive; the error shows in the jobs list
                jobs.append({"id": len(jobs) + 1, "title": f"Scheduler {p.stem}", "status": "failed",
                             "log": str(e), "started": time.time()})
        time.sleep(30)


if __name__ == "__main__":
    threading.Thread(target=scheduler, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8765)
