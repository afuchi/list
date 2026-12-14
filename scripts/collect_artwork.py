#!/usr/bin/env python3
"""Collect available subreddit branding and always generate static category artwork."""
import json, re, time, urllib.request, urllib.error
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "index.html"
OUT = ROOT / "data" / "communities.json"
ASSETS = ROOT / "assets" / "subreddits"
CATEGORY_ASSETS = ROOT / "assets" / "categories"
UA = "SubredditAtlasBot/1.0 (static directory artwork collector)"

source = HTML.read_text(encoding="utf-8")
seed_match = re.search(r"const seed = \[(.*?)\n\];", source, re.S)
if not seed_match:
    raise SystemExit("Could not find subreddit seed list in index.html")
groups = re.findall(r'\["([^"]+)",\s*"([^"]*)"\]', seed_match.group(1))
names_by_category = []
for category, raw in groups:
    subs = [re.sub(r"[^a-zA-Z0-9_]", "", part.strip()) for part in raw.split(",")]
    names_by_category.append((category, [name for name in subs if name]))
names = list(dict.fromkeys(name for _, subs in names_by_category for name in subs))
ASSETS.mkdir(parents=True, exist_ok=True)
CATEGORY_ASSETS.mkdir(parents=True, exist_ok=True)
OUT.parent.mkdir(parents=True, exist_ok=True)

def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")

def make_category_art(category):
    key = slug(category)
    path = CATEGORY_ASSETS / (key + ".svg")
    label = escape(category.upper())
    hue = sum(ord(c) for c in category) % 360
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 300">
<defs>
 <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="hsl({hue},38%,28%)"/>
  <stop offset="1" stop-color="hsl({(hue+55)%360},32%,12%)"/>
 </linearGradient>
 <radialGradient id="r"><stop stop-color="hsl({(hue+25)%360},75%,72%)" stop-opacity=".8"/><stop offset="1" stop-color="hsl({hue},70%,45%)" stop-opacity="0"/></radialGradient>
</defs>
<rect width="640" height="300" fill="url(#g)"/>
<circle cx="500" cy="90" r="180" fill="url(#r)"/>
<path d="M-30 260 Q130 90 290 230 T660 110" fill="none" stroke="#fff" stroke-opacity=".16" stroke-width="2"/>
<path d="M-20 285 Q170 130 330 270 T680 145" fill="none" stroke="#fff" stroke-opacity=".12" stroke-width="1.5"/>
<g fill="none" stroke="#fff" stroke-opacity=".24"><circle cx="500" cy="150" r="76"/><circle cx="500" cy="150" r="58"/><path d="M424 150h152M500 74v152"/></g>
<text x="34" y="238" fill="#fff" fill-opacity=".92" font-family="system-ui,sans-serif" font-size="24" font-weight="700" letter-spacing="3">{label}</text>
<text x="36" y="264" fill="#fff" fill-opacity=".55" font-family="system-ui,sans-serif" font-size="10" letter-spacing="4">COMMUNITY INDEX</text>
</svg>'''
    path.write_text(svg, encoding="utf-8")
    return "assets/categories/" + path.name

category_art = {category: make_category_art(category) for category, _ in names_by_category}
category_for = {name: category for category, subs in names_by_category for name in subs}

def request(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type", "")

def save_image(url, name, suffix):
    if not url or not url.startswith("https://"):
        return ""
    try:
        data, content_type = request(url)
        if not content_type.lower().startswith("image/") or len(data) > 8000000:
            return ""
        ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(content_type.split(";")[0].lower(), "")
        if not ext:
            return ""
        path = ASSETS / (name.lower() + "-" + suffix + ext)
        path.write_bytes(data)
        return "assets/subreddits/" + path.name
    except Exception as exc:
        print("  image skipped:", name, suffix, str(exc)[:100])
        return ""

result = {}
for index, name in enumerate(names, 1):
    category = category_for[name]
    item = {"status": "unknown", "category": category, "fallback_image": category_art[category]}
    try:
        raw, _ = request("https://www.reddit.com/r/" + name + "/about.json?raw_json=1")
        data = (json.loads(raw.decode("utf-8")).get("data") or {})
        if data:
            item["status"] = "available"
            item["public_description"] = data.get("public_description", "")
            item["icon"] = save_image(data.get("community_icon") or data.get("icon_img") or "", name, "icon")
            item["banner_img"] = save_image(data.get("banner_img") or data.get("banner_background_image") or "", name, "banner")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            item["status"] = "unavailable"
        print("  metadata:", name, exc.code)
    except Exception as exc:
        print("  metadata skipped:", name, str(exc)[:100])
    result[name] = item
    if index % 20 == 0:
        print(f"Processed {index}/{len(names)} communities")
    time.sleep(0.2)

OUT.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
print(f"Wrote {len(result)} records and {len(category_art)} category artworks.")
