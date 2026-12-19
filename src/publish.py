"""Opt-in Instagram professional account publishing via the OFFICIAL Meta API.

Uses Instagram Login (not Facebook Login) with graph.instagram.com and a publicly
accessible Cloudinary image URL. Never logs tokens. No password automation.

The important safety rule is that a failed/ambiguous publish request MUST NOT be
blindly retried: Instagram may already have published it. Review publish.json.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import requests


class PublishError(RuntimeError):
    """A known failure that should be investigated before retry."""


class PublishUncertain(PublishError):
    """Instagram may have published; never automatically send a second request."""


@dataclass(frozen=True)
class PublishConfig:
    ig_user_id: str
    access_token: str
    cloud_name: str
    cloud_key: str
    cloud_secret: str
    graph_version: str = "v26.0"
    max_posts_per_day: int = 3
    poll_seconds: int = 10
    poll_attempts: int = 30

    @classmethod
    def from_env(cls):
        data = dict(
            ig_user_id=os.getenv("IG_USER_ID", "").strip(),
            access_token=os.getenv("IG_ACCESS_TOKEN", "").strip(),
            cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME", "").strip(),
            cloud_key=os.getenv("CLOUDINARY_API_KEY", "").strip(),
            cloud_secret=os.getenv("CLOUDINARY_API_SECRET", "").strip(),
            graph_version=os.getenv("IG_GRAPH_VERSION", "v26.0").strip(),
            max_posts_per_day=int(os.getenv("MAX_AUTO_POSTS_PER_DAY", "3")),
        )
        missing = [key for key in ("ig_user_id", "access_token", "cloud_name", "cloud_key", "cloud_secret")
                   if not data[key]]
        if missing:
            raise PublishError("Auto-publishing requires .env settings: " + ", ".join(missing))
        if not re.fullmatch(r"[0-9]+", data["ig_user_id"]):
            raise PublishError("IG_USER_ID must be the numeric Instagram professional account ID")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", data["cloud_name"]):
            raise PublishError("Invalid CLOUDINARY_CLOUD_NAME")
        if not re.fullmatch(r"v[0-9]+\.[0-9]+", data["graph_version"]):
            raise PublishError("Invalid IG_GRAPH_VERSION")
        if data["max_posts_per_day"] < 1 or data["max_posts_per_day"] > 25:
            raise PublishError("MAX_AUTO_POSTS_PER_DAY must be between 1 and 25")
        return cls(**data)


def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


class InstagramPublisher:
    def __init__(self, config: PublishConfig, session: requests.Session | None = None):
        self.cfg = config
        self.session = session or requests.Session()
        self.base = f"https://graph.instagram.com/{config.graph_version}"
        self.headers = {"Authorization": f"Bearer {config.access_token}"}

    def _meta(self, method: str, endpoint: str, **kwargs) -> dict:
        try:
            resp = self.session.request(method, f"{self.base}/{endpoint.lstrip('/')}",
                                        headers=self.headers, timeout=(10, 35), **kwargs)
            payload = resp.json()
            if not resp.ok or "error" in payload:
                err = payload.get("error", {})
                if isinstance(err, dict):
                    message = str(err.get("message", "Request rejected"))[:300]
                    code = err.get("code", "?")
                    sub = err.get("error_subcode", "?")
                    raise PublishError(f"Meta rejected request (code {code}, subcode {sub}): {message}")
                raise PublishError(f"Meta HTTP {resp.status_code}")
            if not isinstance(payload, dict):
                raise PublishError("Unexpected Meta API response")
            return payload
        except requests.RequestException as exc:
            raise PublishError(f"Meta network request failed: {type(exc).__name__}") from exc
        except ValueError as exc:
            raise PublishError("Meta returned invalid JSON") from exc

    def check_connection(self) -> dict:
        """Read account details without publishing, useful before enabling auto mode."""
        return self._meta("GET", "me", params={"fields": "user_id,username"})

    def upload_image(self, path: Path, public_id: str, resource: str = "image") -> str:
        """Upload a JPEG (or MP4 with resource='video') as a public Cloudinary asset, via signed upload."""
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", public_id):
            raise PublishError("Invalid media asset ID")
        timestamp = str(int(time.time()))
        to_sign = f"public_id={public_id}&timestamp={timestamp}{self.cfg.cloud_secret}"
        signature = hashlib.sha1(to_sign.encode("utf-8")).hexdigest()
        endpoint = f"https://api.cloudinary.com/v1_1/{self.cfg.cloud_name}/{resource}/upload"
        try:
            with path.open("rb") as file:
                resp = self.session.post(endpoint, data={"api_key": self.cfg.cloud_key,
                    "public_id": public_id, "timestamp": timestamp, "signature": signature},
                    files={"file": (path.name, file, "video/mp4" if resource == "video" else "image/jpeg")},
                    timeout=(15, 300 if resource == "video" else 90))
            payload = resp.json()
        except (requests.RequestException, OSError, ValueError) as exc:
            raise PublishError(f"Image upload failed ({type(exc).__name__})") from exc
        if not resp.ok:
            raise PublishError(f"Image upload rejected (HTTP {resp.status_code})")
        url = payload.get("secure_url", "")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname != "res.cloudinary.com":
            raise PublishError("Image host didn't return a valid public Cloudinary HTTPS URL")
        return url

    def create_container(self, image_url: str, caption: str, reel: bool = False, ai: bool = False) -> str:
        data = ({"media_type": "REELS", "video_url": image_url, "share_to_feed": "true", "caption": caption}
                if reel else {"image_url": image_url, "caption": caption})
        if ai:
            data["is_ai_generated"] = "true"  # Meta's "AI info" label, required for AI-made media
        payload = self._meta("POST", f"{self.cfg.ig_user_id}/media", data=data)
        container_id = str(payload.get("id", ""))
        if not container_id.isdigit():
            raise PublishError("No valid container ID returned by Meta")
        return container_id

    def container_status(self, container_id: str) -> str:
        return str(self._meta("GET", container_id, params={"fields": "status_code"}).get("status_code", "UNKNOWN"))

    def wait_for_container(self, container_id: str) -> str:
        for n in range(self.cfg.poll_attempts):
            status = self.container_status(container_id)
            if status in ("FINISHED", "PUBLISHED"):
                return status
            if status in ("ERROR", "EXPIRED"):
                raise PublishError(f"Meta media container status: {status}")
            if n + 1 < self.cfg.poll_attempts:
                time.sleep(self.cfg.poll_seconds)
        raise PublishError("Meta media container was not ready before timeout")

    def publish(self, folder: Path, post_id: str, caption: str, reel: Path | None = None, ai: bool = False) -> dict:
        """Journaled upload + publish (feed image, or a Reel when `reel` is an MP4). On ambiguous outcome, do not retry."""
        journal_path = folder / ("publish_reel.json" if reel else "publish.json")
        record = read_json(journal_path)
        if record.get("stage") == "published":
            return record
        if record.get("stage") in ("publishing", "publish_uncertain"):
            raise PublishUncertain("Publish previously attempted; check Instagram and publish.json manually before proceeding")

        image_url = record.get("image_url")
        if not image_url:
            image_url = (self.upload_image(reel, f"reel_{post_id}", "video") if reel
                         else self.upload_image(folder / "post.jpg", f"post_{post_id}"))
            record = {"stage": "uploaded", "image_url": image_url}
            save_json(journal_path, record)

        container_id = record.get("container_id")
        if not container_id:
            container_id = self.create_container(image_url, caption, reel=bool(reel), ai=ai)
            record.update(stage="container_created", container_id=container_id)
            save_json(journal_path, record)

        status = self.wait_for_container(container_id)
        if status == "PUBLISHED":
            # If there was an earlier successful publish this should be reconciled
            # manually, since Meta may not return a media ID from this endpoint.
            record.update(stage="publish_uncertain", note="Container reports already published; verify account")
            save_json(journal_path, record)
            raise PublishUncertain("Container reports PUBLISHED without a recorded media ID; verify on Instagram")

        record.update(stage="publishing", attempted_at=datetime.now(timezone.utc).isoformat())
        save_json(journal_path, record)  # Write first: never blind-retry on timeout/crash.
        try:
            response = self._meta("POST", f"{self.cfg.ig_user_id}/media_publish",
                                  data={"creation_id": container_id})
        except Exception as exc:
            record.update(stage="publish_uncertain", note=str(exc)[:250])
            save_json(journal_path, record)
            raise PublishUncertain("Publish outcome unknown; check Instagram account before any retry") from exc
        media_id = str(response.get("id", ""))
        if not media_id.isdigit():
            record.update(stage="publish_uncertain", note="No media ID from Meta")
            save_json(journal_path, record)
            raise PublishUncertain("Meta did not return a media ID; check Instagram before retry")
        record.update(stage="published", media_id=media_id,
                      published_at=datetime.now(timezone.utc).isoformat())
        if "config_issue" in response:
            record["warning"] = str(response["config_issue"])[:200]
        save_json(journal_path, record)
        return record
