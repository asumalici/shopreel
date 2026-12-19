"""Instagram connection, publishing and the posting schedule, per brand.

Credentials live in .secrets/<brand>.json (owner-only file permissions) and are never sent to the browser.
"""
import json, os
from datetime import datetime, timedelta
from pathlib import Path

import requests

from src.publish import InstagramPublisher, PublishConfig, PublishError, PublishUncertain

ROOT = Path(__file__).parent
SECRETS = ROOT / ".secrets"
SLOT_WINDOW = timedelta(minutes=30)  # a slot missed by more than this (app was off) is skipped, not posted late


def secrets_path(brand):
    return SECRETS / f"{brand}.json"


def load_secrets(brand):
    p = secrets_path(brand)
    return json.loads(p.read_text()) if p.exists() else None


def publisher(s):
    return InstagramPublisher(PublishConfig(ig_user_id=s["ig_user_id"], access_token=s["access_token"],
                                            cloud_name=s["cloud_name"], cloud_key=s["cloud_key"],
                                            cloud_secret=s["cloud_secret"]))


def connect(brand, access_token, cloud_name, cloud_key, cloud_secret):
    s = {"ig_user_id": "0", "access_token": access_token.strip(), "cloud_name": cloud_name.strip(),
         "cloud_key": cloud_key.strip(), "cloud_secret": cloud_secret.strip()}
    me = publisher(s).check_connection()  # raises PublishError with Meta's message if the token is wrong
    r = requests.get(f"https://api.cloudinary.com/v1_1/{s['cloud_name']}/ping",
                     auth=(s["cloud_key"], s["cloud_secret"]), timeout=20)
    if not r.ok:
        raise PublishError(f"Cloudinary rejected the keys (HTTP {r.status_code})")
    s.update(ig_user_id=str(me["user_id"]), username=me.get("username", ""),
             connected_at=datetime.now().isoformat(timespec="seconds"))
    SECRETS.mkdir(mode=0o700, exist_ok=True)
    p = secrets_path(brand)
    p.write_text(json.dumps(s, indent=2))
    os.chmod(p, 0o600)
    return status(brand)


def disconnect(brand):
    secrets_path(brand).unlink(missing_ok=True)


def status(brand):
    s = load_secrets(brand)
    return {"connected": bool(s), "username": s.get("username") if s else None,
            "connected_at": s.get("connected_at") if s else None}


def publish_draft(brand, folder, fmt):
    """Post one draft. Never retried automatically if the outcome is unclear (Instagram may have posted)."""
    s = load_secrets(brand)
    if not s:
        raise PublishError("Instagram is not connected for this brand")
    brief_path = folder / "brief.json"
    brief = json.loads(brief_path.read_text())
    caption = f"{brief['caption'].strip()}\n\n{' '.join(brief['hashtags'])}"
    reel = folder / "reel.mp4" if fmt == "reel" else None
    ai = (folder / "clip.mp4").exists() and (brief.get("video") or {}).get("provider", "zoom") != "zoom"
    try:
        record = publisher(s).publish(folder, f"{brand}_{folder.name}_{fmt}"[:100], caption, reel=reel, ai=ai)
    except PublishUncertain:
        brief["status"] = "check_instagram"
        brief_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2))
        raise
    brief.update(status="published", published_at=datetime.now().isoformat(timespec="seconds"),
                 media_id=record.get("media_id"), published_as=fmt)
    brief_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2))
    return f"posted {folder.name} as {fmt} (media {record.get('media_id')})"


# ---------- schedule ----------

def due_slot(schedule, now, done):
    """The slot (\"YYYY-MM-DD HH:MM\") to post now, or None."""
    if not schedule.get("enabled") or now.weekday() not in schedule.get("days", []):
        return None
    for t in sorted(schedule.get("times", [])):
        h, m = map(int, t.split(":"))
        at = now.replace(hour=h, minute=m, second=0, microsecond=0)
        key = at.strftime("%Y-%m-%d %H:%M")
        if at <= now < at + SLOT_WINDOW and key not in done:
            return key
    return None


def posted_today(drafts_dir, brand, now):
    day = now.strftime("%Y-%m-%d")
    n = 0
    for p in drafts_dir.glob("*/brief.json"):
        b = json.loads(p.read_text())
        if b.get("brand") == brand and str(b.get("published_at", "")).startswith(day):
            n += 1
    return n


def next_in_queue(drafts_dir, brand, require_approval):
    ok = {"approved"} if require_approval else {"approved", "draft"}
    queue = []
    for p in drafts_dir.glob("*/brief.json"):
        b = json.loads(p.read_text())
        if b.get("brand") == brand and b.get("status") in ok and (p.parent / "reel.mp4").exists():
            queue.append((b.get("status") != "approved", p.stat().st_mtime, p.parent))
    return min(queue)[2] if queue else None  # approved first, then oldest


def tick(brand, schedule, drafts_dir, now=None):
    """Called every ~30 s. Returns the draft folder to post now (and records the slot as used), or None."""
    now = now or datetime.now()
    state_path = SECRETS / f"{brand}.schedule.json"
    done = json.loads(state_path.read_text()) if state_path.exists() else []
    slot = due_slot(schedule, now, done)
    if not slot:
        return None
    # the slot is marked used before posting, so a crash never causes a double post
    SECRETS.mkdir(mode=0o700, exist_ok=True)
    state_path.write_text(json.dumps((done + [slot])[-200:]))
    if posted_today(drafts_dir, brand, now) >= schedule.get("max_per_day", 1):
        return None
    return next_in_queue(drafts_dir, brand, schedule.get("require_approval", True))


if __name__ == "__main__":
    s = {"enabled": True, "times": ["11:00", "19:00"], "days": [0, 1, 2, 3, 4, 5, 6]}
    mon = datetime(2026, 12, 21, 11, 5)
    assert due_slot(s, mon, []) == "2026-12-21 11:00"
    assert due_slot(s, mon, ["2026-12-21 11:00"]) is None
    assert due_slot(s, mon.replace(hour=12), []) is None  # missed slot is skipped, not posted late
    assert due_slot({**s, "days": [1]}, mon, []) is None  # Monday not selected
    assert due_slot({**s, "enabled": False}, mon, []) is None
    print("schedule self-check ok")
