"""Video model providers: turn a product photo + prompt into clip.mp4.

Add a provider by adding an entry to PROVIDERS and a function with the same signature.
"""
import json, os, random, re, subprocess
from pathlib import Path

import requests

ROOT = Path(__file__).parent
HIGGSFIELD = str(ROOT / "tools/node_modules/.bin" / ("higgsfield.cmd" if os.name == "nt" else "higgsfield"))


def hf(*args, timeout=60):
    return subprocess.run([HIGGSFIELD, *args], capture_output=True, text=True, timeout=timeout)


def higgsfield_status():
    if not Path(HIGGSFIELD).exists():
        return {"installed": False, "logged_in": False}
    logged_in = hf("auth", "token").returncode == 0
    credits = None
    if logged_in:
        r = hf("account", "--json")
        credits = r.stdout.strip()[:300] if r.returncode == 0 else None
    return {"installed": True, "logged_in": logged_in, "account": credits}


def higgsfield_models():
    r = hf("model", "list", "--video", "--json")
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300])
    data = json.loads(r.stdout)
    items = data if isinstance(data, list) else data.get("models") or data.get("items") or data.get("data") or []
    out = []
    for m in items:
        if isinstance(m, dict):
            key = m.get("job_type") or m.get("id") or m.get("name")
            out.append({"id": key, "name": m.get("display_name") or m.get("name") or key})
        else:
            out.append({"id": str(m), "name": str(m)})
    return [m for m in out if m["id"]]


COLOR_SHIFT_CHANCE = 0.5  # share of Higgsfield videos where the garment changes colour mid-video


def color_shift(brief, rng=random):
    """Sometimes add a mid-video colour change to one of the product's real other colours.
    Returns (prompt, new colour or None)."""
    others = [c for c in brief.get("other_colors") or [] if c.strip().lower() != brief.get("photo_color", "").lower()]
    if not others or rng.random() >= COLOR_SHIFT_CHANCE:
        return brief["video_prompt"], None
    to = rng.choice(others)
    return (brief["video_prompt"] + f" Exception to keeping the colour: halfway through, the garment's colour"
            f" magically transforms from {brief.get('photo_color') or 'its colour'} to {to} in one smooth, shimmering"
            f" wave that sweeps across the fabric, then stays {to}. Cut, fabric, fit and details stay exactly the same."), to


def higgsfield_clip(model, photo, prompt, out):
    # shortcut: passes only prompt + start image; per-model params (duration, aspect) use the model defaults.
    # Run `higgsfield model get <model>` to add more once we know which model we keep.
    r = hf("generate", "create", model, "--prompt", prompt, "--start-image", str(photo),
           "--wait", "--wait-timeout", "20m", "--json", timeout=25 * 60)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:500])
    urls = re.findall(r'https://[^"\s]+?\.mp4[^"\s]*', r.stdout)
    if not urls:
        raise RuntimeError("Higgsfield finished but returned no video link: " + r.stdout[:300])
    resp = requests.get(urls[0], timeout=120)
    resp.raise_for_status()
    out.write_bytes(resp.content)
    return {"url": urls[0], "raw": r.stdout[-2000:]}


def zoom_clip(model, photo, prompt, out):
    """Built-in, free: no clip file; render.py animates the photo with a slow zoom."""
    out.unlink(missing_ok=True)
    return {}


PROVIDERS = {
    "zoom": {"name": "Built-in zoom (free)", "make": zoom_clip},
    "higgsfield": {"name": "Higgsfield (subscription)", "make": higgsfield_clip},
}


if __name__ == "__main__":
    b = {"video_prompt": "Slow push-in.", "photo_color": "white", "other_colors": ["White", "red"]}
    class Always:
        random = staticmethod(lambda: 0.0)
        choice = staticmethod(lambda xs: xs[0])
    prompt, to = color_shift(b, Always)
    assert to == "red" and "from white to red" in prompt  # never "changes" to the colour it already has
    assert color_shift({"video_prompt": "x", "other_colors": []}) == ("x", None)
    print("ok")
