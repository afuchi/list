#!/usr/bin/env python3
"""Collect subreddit metadata and artwork for the static GitHub Pages site."""
import json, os, re, time, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "index.html"
OUT = ROOT / "data" / "communities.json"
ASSETS = ROOT / "assets" / "subreddits"
UA = "SubredditAtlasBot/1.0 (static directory artwork collector)"

source = HTML.read_text(encoding="utf-8")
seed_match = re.search(r"const seed = \[(.*?)\n\];", source, re.S)
if not seed_match:
    raise SystemExit("Could not find subreddit seed list in index.html")
names = []
for category, raw in re.findall(r'\["([^"]+)",\s*"([^"]*)"\]', seed_match.group(1)):
    names.extend(part.strip() for part in raw.split(",") if part.strip())
names = list(dict.fromkeys(names))
ASSETS.mkdir(parents=True, exist_ok=True)
OUT.parent.mkdir(parents=True, exist_ok=True)

def request(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type", "")

def save_image(url, name, suffix):
    if not url or not url.startswith("https://"):
        return ""
    try:
        data, content_type = request(url)
        if not content_type.lower().startswith("image/") or len(data) > 8_000_000:
            return ""
        ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}.get(content_type.split(";")[0].lower(), "")
        if not ext:
            return ""
        path = ASSETS / (name.lower() + "-" + suffix + ext)
        path.write_bytes(data)
        return "../assets/subreddits/" + path.name
    except Exception as exc:
        print("  image skipped:", name, suffix, str(exc)[:120])
        return ""

result = {}
for index, name in enumerate(names, 1):
    item = {"status": "unknown"}
    try:
        raw, _ = request("https://www.reddit.com/r/" + name + "/about.json?raw_json=1")
        payload = json.loads(raw.decode("utf-8"))
        data = payload.get("data") or {}
        if data:
            item["status"] = "available"
            item["public_description"] = data.get("public_description", "")
            icon_url = data.get("community_icon") or data.get("icon_img") or ""
            banner_url = data.get("banner_img") or data.get("banner_background_image") or ""
            item["icon"] = save_image(icon_url, name, "icon")
            item["banner_img"] = save_image(banner_url, name, "banner")
        else:
            item["status"] = "unknown"
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            item["status"] = "unavailable"
        elif exc.code == 403:
            item["status"] = "restricted"
        print("  metadata:", name, exc.code)
    except Exception as exc:
        print("  metadata skipped:", name, str(exc)[:120])
    result[name] = item
    if index % 20 == 0:
        print(f"Processed {index}/{len(names)} communities")
    time.sleep(0.35)

OUT.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
print(f"Wrote {len(result)} community records to {OUT}")
