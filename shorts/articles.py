"""Where articles come from.

Two sources:
  1. a local article JSON (your existing pipeline's last_article.json:
     title / focus_keyword / meta_description / content(HTML)) + an image file
  2. the WordPress REST API of latestupdate24.com (newest post not yet processed)
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import topics
from .config import MAX_AGE_DAYS, SITE_URL

UA = {"User-Agent": "latestupdate24-shorts/1.0 (+https://latestupdate24.com)"}


@dataclass
class Article:
    id: str
    title: str
    text: str
    link: str = ""
    keyword: str = ""
    description: str = ""
    image: Path | None = None
    links: list[str] = field(default_factory=list)  # URLs that appear inside the article body
    published: str = ""


def slug_id(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "article"
    return f"{base}-{hashlib.sha1(title.encode()).hexdigest()[:6]}"


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    raw = re.sub(r"(?i)</(p|h[1-6]|li|tr|div|ul|ol|table)>|<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?i)</t[dh]>", " | ", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = html.unescape(raw)
    raw = re.sub(r"[ \t ]+", " ", raw)
    return re.sub(r"\n\s*\n+", "\n", raw).strip()


def extract_links(raw_html: str) -> list[str]:
    urls = re.findall(r'href=["\'](https?://[^"\']+)["\']', raw_html)
    out: list[str] = []
    for u in urls:
        if u not in out:
            out.append(u)
    return out


def load_json_article(path: str | Path, image: str | Path | None = None,
                      link: str = "", article_id: str = "") -> Article:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    title = html.unescape(d.get("title", "")).strip()
    content = d.get("content", "")
    img = Path(image) if image else None
    if img is None:  # look for a jpg/png/webp next to the json
        for ext in ("jpg", "jpeg", "png", "webp"):
            found = sorted(Path(path).parent.glob(f"*.{ext}"))
            if found:
                img = found[0]
                break
    return Article(
        id=article_id or slug_id(title),
        title=title,
        text=html_to_text(content),
        link=link or d.get("link", "") or SITE_URL,
        keyword=d.get("focus_keyword", ""),
        description=d.get("meta_description", ""),
        image=img,
        links=extract_links(content),
    )


def _wp_to_article(p: dict, img_dir: Path) -> Article:
    title = html.unescape(re.sub(r"<[^>]+>", "", p["title"]["rendered"])).strip()
    body = p["content"]["rendered"]
    media = (p.get("_embedded", {}).get("wp:featuredmedia") or [{}])[0]
    img_url = media.get("source_url")
    img_path = None
    if img_url:
        try:
            img_dir.mkdir(parents=True, exist_ok=True)
            r = requests.get(img_url, headers=UA, timeout=60)
            r.raise_for_status()
            img_path = img_dir / ("featured" + Path(img_url.split("?")[0]).suffix.lower())
            img_path.write_bytes(r.content)
        except Exception as e:  # image is optional, a gradient background is used instead
            print(f"[articles] featured image download failed: {e}")
    return Article(
        id=str(p["id"]), title=title, text=html_to_text(body), link=p.get("link", SITE_URL),
        description=html_to_text(p.get("excerpt", {}).get("rendered", "")),
        image=img_path, links=extract_links(body), published=p.get("date_gmt", ""),
    )


def fetch_wp_latest(done_ids: set[str], img_root: Path, post_id: str = "") -> Article | None:
    """Return the newest unprocessed post (or a specific post when post_id is given)."""
    api = f"{SITE_URL}/wp-json/wp/v2/posts"
    if post_id:
        r = requests.get(f"{api}/{post_id}", params={"_embed": 1}, headers=UA, timeout=60)
        r.raise_for_status()
        return _wp_to_article(r.json(), img_root / str(post_id))
    r = requests.get(api, params={"per_page": 15, "orderby": "date", "order": "desc", "_embed": 1},
                     headers=UA, timeout=60)
    print(f"[articles] GET {api} -> HTTP {r.status_code}, {len(r.content)} bytes")
    r.raise_for_status()
    try:
        posts = r.json()
    except ValueError:
        raise RuntimeError("WordPress API did not return JSON (a firewall/security plugin may block GitHub): "
                           + r.text[:200].replace("\n", " "))
    if not isinstance(posts, list):
        raise RuntimeError(f"unexpected WordPress API reply: {str(posts)[:200]}")
    print(f"[articles] API returned {len(posts)} published posts; MAX_AGE_DAYS={MAX_AGE_DAYS} "
          f"(0 = no age limit); already processed: {len(done_ids)}")
    now = datetime.now(timezone.utc)
    floor = topics.min_score()
    candidates: list[tuple[int, float, dict]] = []  # (topic score, -age, post)
    for p in posts:
        pid = str(p["id"])
        try:
            age = (now - datetime.fromisoformat(p["date_gmt"]).replace(tzinfo=timezone.utc)).total_seconds() / 86400
        except Exception:
            age = 0
        if pid in done_ids:
            print(f"[articles]   post {pid} ({age:.1f} days old): skipped, already processed")
            continue
        if MAX_AGE_DAYS > 0 and age > MAX_AGE_DAYS:
            print(f"[articles]   post {pid} ({age:.1f} days old): skipped, older than MAX_AGE_DAYS")
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", p["title"]["rendered"])).strip()
        sc = topics.score(title, "", html_to_text(p.get("excerpt", {}).get("rendered", "")))
        if sc < floor:
            print(f"[articles]   post {pid} ({age:.1f} days old): skipped, low-demand topic (score {sc} < {floor}): {title[:60]}")
            continue
        print(f"[articles]   post {pid} ({age:.1f} days old): candidate, topic score {sc}: {title[:60]}")
        candidates.append((sc, -age, p))
    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)  # best topic first, newest on ties
    sc, _, p = candidates[0]
    print(f"[articles] selected post {p['id']} (topic score {sc})")
    return _wp_to_article(p, img_root / str(p["id"]))
