"""Turn downloaded products into post drafts: Claude picks the cleanest photo and writes the post.

Usage: .venv/bin/python make_drafts.py azuri [--count 3]
Reads brands/<brand>.json and products/<handle>/, writes drafts/<handle>/brief.json + photo.
Runs on the Claude subscription (`claude -p`), not the paid API.
"""
import argparse, html, json, os, re, shutil, subprocess, sys
from pathlib import Path

from PIL import Image

from render import price_de

ROOT = Path(__file__).parent

SCHEMA = {
    "type": "object",
    "required": ["best_photo", "photo_reason", "caption", "hashtags", "video_prompt", "photo_color", "other_colors"],
    "properties": {
        "best_photo": {"type": "string", "description": "file name of the chosen photo"},
        "photo_reason": {"type": "string"},
        "caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
        "video_prompt": {"type": "string", "description": "English prompt for an image-to-video model"},
        "photo_color": {"type": "string", "description": "English name of the garment's colour in the chosen photo"},
        "other_colors": {"type": "array", "items": {"type": "string"}, "maxItems": 6,
                         "description": "English names of the product's other colour options"},
    },
}


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def draft(product_dir, product, brand):
    photos = product["images"][:8]  # shortcut: only the first 8 photos are considered, raise if good shots sit later
    prompt = f"""You make Instagram Reels for the fashion brand {brand['name']}.
Brand tone: {brand['tone']}
Audience: {brand['audience']}. Write the caption in language '{brand['language']}'.

Product: {product['title']}
Price: {product['price']} EUR
Options: {'; '.join(f"{k}: {', '.join(v)}" for k, v in product['options'].items())}
Description: {plain(product['description_html'])[:1500]}

1. Look at these photos with the Read tool: {', '.join(photos)}.
   Pick the best one to animate into a 5-10 s vertical video: no printed text, no colour swatch strips,
   no watermarks or collages, garment clearly visible, ideally worn by a model.
2. Write the post. Only use facts from the product data above and the shop facts below; never invent discounts, reviews or materials.
   Shop facts you may use in the caption: {'; '.join(brand['offers'])}.
   Rules: {'; '.join(brand['rules'])}.
   No text goes on the image or video; the caption carries everything.
   Caption shape: one strong first line (max 8 words), one or two short lines about the piece,
   then colours/sizes, the exact price ({price_de(product['price'])}) and at most two shop facts. Keep it under 450 characters.
   The product data is in German: translate it naturally, never copy German words into the caption.
   End the caption with the CTA "{brand['cta']}". Always include {' '.join(brand['hashtags_always'])}.
3. video_prompt: describe subtle, realistic motion for the chosen photo (camera move, fabric, model pose).
   The product must stay unchanged: same colour, cut and details.
4. photo_color: the garment's colour in the chosen photo, in plain English (e.g. "white").
   other_colors: the product's other colour options from the data above, in plain English, only clearly
   different ones (skip near-duplicates like "Braun 2"), at most 6. Empty if the product has one colour."""
    claude = shutil.which("claude")  # full path, so it also works on Windows (claude.cmd)
    if not claude:
        raise RuntimeError("Claude Code is not installed or not on PATH")
    cmd = [claude, "-p", "--output-format", "json", "--model", "sonnet", "--tools", "Read",
           "--allowedTools", "Read", "--no-session-persistence", "--json-schema", json.dumps(SCHEMA)]
    # Without the API key in the environment the CLI uses the subscription login, never the paid API.
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=600, env=env, cwd=product_dir)
    out = json.loads(done.stdout)
    if out.get("is_error"):
        raise RuntimeError(str(out.get("result"))[:300])
    brief = out.get("structured_output") or json.loads(out["result"])
    if price_de(product["price"]) not in brief["caption"]:  # the shop price must be in the caption, exactly
        brief["caption"] = brief["caption"].rstrip() + f"\n\n{price_de(product['price'])}"
    if brief["best_photo"] not in product["images"]:
        raise RuntimeError(f"Claude picked a photo that does not exist: {brief['best_photo']}")
    return brief


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("brand")
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--sku", default="", help="only these article numbers, e.g. AZ-1118,AZ-1741")
    a = ap.parse_args()
    brand = json.loads((ROOT / "brands" / f"{a.brand}.json").read_text())

    products = [json.loads(p.read_text()) | {"dir": p.parent} for p in (ROOT / "products").glob("*/product.json")]
    priority = [sku for group in brand.get("priority_products", {}).values() for sku in group]
    rank = lambda p: next((i for i, sku in enumerate(priority) if f"| {sku}" in p["title"]), len(priority))
    products.sort(key=lambda p: p.get("created_at") or "", reverse=True)  # newest first...
    products.sort(key=rank)  # ...but the owner's priority products before everything else
    wanted = {x.strip().upper() for x in a.sku.split(",") if x.strip()}
    if wanted:
        products = [p for p in products if any(f"| {s}" in p["title"].upper() for s in wanted)]
        if not products:
            print("none of these products are downloaded yet: " + ", ".join(sorted(wanted)), file=sys.stderr)
            sys.exit(1)
        a.count = len(products)
    made = 0
    for p in products:
        if made >= a.count:
            break
        out = ROOT / "drafts" / p["dir"].name
        if (out / "brief.json").exists():
            continue
        print(f"drafting {p['title'][:60]} ...")
        try:
            brief = draft(p["dir"], p, brand)
        except (RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
            print(f"  failed: {e}", file=sys.stderr)
            continue
        out.mkdir(parents=True, exist_ok=True)
        # render, video and app all read photo.jpg, and the shop may serve .webp/.png
        Image.open(p["dir"] / brief["best_photo"]).convert("RGB").save(out / "photo.jpg", quality=95)
        brief |= {"brand": a.brand, "product_url": p["url"], "title": p["title"], "price": p["price"], "status": "draft"}
        (out / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2))
        made += 1
        print(f"  photo {brief['best_photo']}: {brief['caption'].splitlines()[0]}")


if __name__ == "__main__":
    main()
