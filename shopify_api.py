"""Optional: read products through the official Shopify Admin API instead of the public shop pages.

The shop owner creates an app in his Shopify Dev Dashboard with the read_products scope and installs it on
his store. We store the store domain, Client ID and Client secret in .secrets/<brand>.shopify.json and use the
client credentials grant to get a short-lived token. Without this file the public pages are used.
"""
import json, os, re, time
from pathlib import Path

import requests

ROOT = Path(__file__).parent
SECRETS = ROOT / ".secrets"
API_VERSION = "2026-10"  # shortcut: pinned; Shopify supports each version ~12 months, bump it when it is retired


def path(brand):
    return SECRETS / f"{brand}.shopify.json"


def load(brand):
    p = path(brand)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save(brand, data):
    SECRETS.mkdir(mode=0o700, exist_ok=True)
    p = path(brand)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.chmod(p, 0o600)


def normalize_domain(store):
    store = store.strip().lower().removeprefix("https://").removeprefix("http://").split("/")[0]
    if not store.endswith(".myshopify.com"):
        store += ".myshopify.com"
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.myshopify\.com", store):
        raise ValueError("Store domain looks like your-store.myshopify.com")
    return store


def token(brand):
    c = load(brand)
    if not c:
        raise ValueError("Shopify API not connected")
    if c.get("access_token") and c.get("expires_at", 0) > time.time() + 60:
        return c
    r = requests.post(f"https://{c['store']}/admin/oauth/access_token", timeout=30,
                      data={"grant_type": "client_credentials", "client_id": c["client_id"],
                            "client_secret": c["client_secret"]})
    if not r.ok:
        hint = {404: "store domain not found", 400: "check Client ID and secret, and that the app is installed on the store",
                401: "check Client ID and secret"}.get(r.status_code, r.text[:150] if r.text.lstrip().startswith("{") else "")
        raise ValueError(f"Shopify refused the app credentials (HTTP {r.status_code}): {hint}")
    data = r.json()
    c["access_token"] = data["access_token"]
    c["expires_at"] = time.time() + int(data.get("expires_in") or 3600)
    save(brand, c)
    return c


def graphql(brand, query, variables=None):
    c = token(brand)
    r = requests.post(f"https://{c['store']}/admin/api/{API_VERSION}/graphql.json", timeout=60,
                      headers={"X-Shopify-Access-Token": c["access_token"]},
                      json={"query": query, "variables": variables or {}})
    if not r.ok:
        raise ValueError(f"Shopify API error (HTTP {r.status_code}): {r.text[:200]}")
    data = r.json()
    if data.get("errors"):
        raise ValueError(f"Shopify API error: {str(data['errors'])[:300]}")
    return data["data"]


def connect(brand, store, client_id, client_secret):
    c = {"store": normalize_domain(store), "client_id": client_id.strip(), "client_secret": client_secret.strip()}
    save(brand, c)
    try:
        shop = graphql(brand, "{ shop { name } }")["shop"]["name"]
    except Exception:
        path(brand).unlink(missing_ok=True)  # don't keep credentials that don't work
        raise
    c = load(brand)
    c["shop_name"] = shop
    save(brand, c)
    return status(brand)


def disconnect(brand):
    path(brand).unlink(missing_ok=True)


def status(brand):
    c = load(brand)
    return {"connected": bool(c), "store": c.get("store") if c else None, "shop_name": c.get("shop_name") if c else None}


PRODUCT_FIELDS = """
  handle title productType tags descriptionHtml createdAt onlineStoreUrl
  options { name values }
  variants(first: 1) { nodes { price compareAtPrice sku } }
  media(first: 40) { nodes { ... on MediaImage { image { url } } } }
"""


def find_by_article(brand, article):
    """Article numbers are product tags (and in the title) in this shop, e.g. AZ-1118."""
    q = "query($q: String!) { products(first: 5, query: $q) { nodes {" + PRODUCT_FIELDS + "} } }"
    for search in (f"tag:'{article}'", f"title:*{article}*"):
        for p in graphql(brand, q, {"q": search})["products"]["nodes"]:
            if article.upper() in (p["title"].upper() + " " + " ".join(p["tags"]).upper()):
                return p
    return None


def to_product_json(p, shop_url):
    """Same shape as grab_products.py writes from the public pages, so the rest of the pipeline doesn't care."""
    v = (p["variants"]["nodes"] or [{}])[0]
    return {
        "title": p["title"], "url": p.get("onlineStoreUrl") or f"{shop_url}/products/{p['handle']}",
        "type": p.get("productType"), "tags": ", ".join(p.get("tags", [])),
        "price": v.get("price"), "compare_at_price": v.get("compareAtPrice") or "", "sku": v.get("sku"),
        "options": {o["name"]: o["values"] for o in p.get("options", [])},
        "description_html": p.get("descriptionHtml"), "created_at": p.get("createdAt"),
        "image_urls": [m["image"]["url"] for m in p["media"]["nodes"] if m and m.get("image")],
    }


if __name__ == "__main__":
    assert normalize_domain("https://Azuri-Fashion.myshopify.com/admin") == "azuri-fashion.myshopify.com"
    assert normalize_domain("azuri-fashion") == "azuri-fashion.myshopify.com"
    fake = {"handle": "x", "title": "Blazer | AZ-1", "productType": "T", "tags": ["AZ-1"], "descriptionHtml": "",
            "createdAt": "", "onlineStoreUrl": None, "options": [{"name": "Size", "values": ["S"]}],
            "variants": {"nodes": [{"price": "52.99", "compareAtPrice": None, "sku": "1"}]},
            "media": {"nodes": [{"image": {"url": "https://cdn.shopify.com/a.jpg"}}, {}]}}
    out = to_product_json(fake, "https://shop.example")
    assert out["price"] == "52.99" and out["image_urls"] == ["https://cdn.shopify.com/a.jpg"]
    assert out["url"] == "https://shop.example/products/x"
    print("shopify_api self-check ok")
