"""Download every product (data + photos) from a public Shopify store.

Usage: .venv/bin/python grab_products.py https://azuri-fashion.com [--sku AZ-1741,AZ-1645] [--limit N] [--out products]
Re-running skips products already downloaded.
"""
import argparse, json, re, sys, time
from pathlib import Path

import requests

import shopify_api

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
DELAY = 3  # seconds between shop requests; the shop rate-limits fast clients (HTTP 429). Photos come from Shopify's CDN, no delay.
http = requests.Session()
http.headers["User-Agent"] = UA


def get(url, tries=2, polite=True):
    for i in range(tries):
        r = http.get(url, timeout=30)
        if r.status_code != 429 or i == tries - 1:
            r.raise_for_status()
            if polite:
                time.sleep(DELAY)
            return r.content
        wait = 20
        print(f"  rate limited, waiting {wait}s", file=sys.stderr)
        time.sleep(wait)


def read_sitemap(shop):
    items = []
    index = get(f"{shop}/sitemap.xml").decode()
    for sm in re.findall(r"<loc>([^<]*sitemap_products[^<]*)</loc>", index):
        xml = get(sm.replace("&amp;", "&")).decode()
        for block in xml.split("<url>")[1:]:
            loc = re.search(r"<loc>([^<]*/products/[^<]*)</loc>", block)
            title = re.search(r"<image:title>([^<]*)</image:title>", block)
            if loc:
                items.append([loc.group(1), title.group(1) if title else ""])
    return items


def product_urls(shop, out, wanted):
    """Product list from the shop sitemap, cached for a day so one download is one shop request.
    Re-read early if an asked-for article number is not in the cache (new pieces come every Friday)."""
    cache = out / "_catalog.json"
    if cache.exists():
        c = json.loads(cache.read_text(encoding="utf-8"))
        titles = " ".join(t.upper() for _, t in c["items"])
        if time.time() - c["at"] < 86400 and all(s in titles for s in wanted):
            return c["items"]
    print("reading the shop's product list...", flush=True)
    items = read_sitemap(shop)
    out.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"at": time.time(), "items": items}, ensure_ascii=False), encoding="utf-8")
    return items


def save_product(folder, info, image_urls):
    folder.mkdir(parents=True, exist_ok=True)
    info["images"] = []
    for n, src in enumerate(image_urls, 1):
        name = f"{n:02d}{Path(src.split('?')[0]).suffix or '.jpg'}"
        (folder / name).write_bytes(get(src, polite=False))
        info["images"].append(name)
    # written last, so a half-downloaded product is retried on the next run
    (folder / "product.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def grab_via_api(brand, shop, out, wanted):
    """Official Shopify API: no bot protection, so no waiting."""
    print("using the Shopify API", flush=True)
    for article in wanted:
        p = shopify_api.find_by_article(brand, article)
        if not p:
            print(f"not found in Shopify: {article}", file=sys.stderr)
            continue
        folder = out / p["handle"]
        if (folder / "product.json").exists():
            print(f"already downloaded: {p['title'][:60]}")
            continue
        info = shopify_api.to_product_json(p, shop)
        save_product(folder, info, info.pop("image_urls"))
        print(f"{p['title'][:60]}  ({len(info['images'])} photos)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shop")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="products")
    ap.add_argument("--sku", default="", help="comma-separated article numbers, e.g. AZ-1741,AZ-1645")
    ap.add_argument("--brand", default="", help="use this brand's Shopify API connection if it has one")
    a = ap.parse_args()
    shop, out = a.shop.rstrip("/"), Path(a.out)

    wanted = {x.strip().upper() for x in a.sku.split(",") if x.strip()}
    if a.brand and wanted and shopify_api.load(a.brand):
        return grab_via_api(a.brand, shop, out, sorted(wanted))
    missing = set(wanted)
    done = 0
    try:
        catalog = product_urls(shop, out, wanted)
    except requests.RequestException as e:
        sys.exit(f"Could not read the shop's product list ({e}). If it says 429, wait 10-15 minutes.")
    for url, title in catalog:
        if wanted:
            if not missing:
                break
            found = re.search(r"\bAZ-\d+\b", title.upper())
            if not found or found.group(0) not in missing:
                continue
            missing.discard(found.group(0))
        if a.limit and done >= a.limit:
            break
        handle = url.rstrip("/").rsplit("/", 1)[-1]
        folder = out / handle
        if (folder / "product.json").exists():
            done += 1
            continue
        try:
            p = json.loads(get(f"{shop}/products/{handle}.json"))["product"]
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 429:
                sys.exit("The shop is blocking downloads for a while (too many requests). Try again in 10-15 minutes.")
            print(f"skip {handle}: {e}", file=sys.stderr)
            continue
        except (requests.RequestException, KeyError, ValueError) as e:
            print(f"skip {handle}: {e}", file=sys.stderr)
            continue
        v = p["variants"][0]
        info = {
            "title": p["title"], "url": url, "type": p.get("product_type"), "tags": p.get("tags"),
            "price": v.get("price"), "compare_at_price": v.get("compare_at_price"), "sku": v.get("sku"),
            "options": {o["name"]: o["values"] for o in p.get("options", [])},
            "description_html": p.get("body_html"), "created_at": p.get("created_at"),
        }
        save_product(folder, info, [img["src"] for img in p.get("images", [])])
        done += 1
        print(f"{done:4d}  {p['title'][:60]}  ({len(info['images'])} photos)")
    if wanted and missing:
        print("not found in the shop sitemap: " + ", ".join(sorted(missing)), file=sys.stderr)


if __name__ == "__main__":
    main()
