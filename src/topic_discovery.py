import json
import re
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import requests

ROOT = Path(__file__).resolve().parent.parent
SOURCES_FILE = ROOT / "config" / "rss_sources.json"
OUTPUT_FILE = ROOT / "output" / "topics.json"

KEYWORDS = {
    "android": [
        "android", "google play", "googlebook", "app developer",
        "smartphone", "pixel", "kotlin"
    ],
    "ai": [
        "ai", "artificial intelligence", "gemini", "model",
        "agent", "machine learning", "antigravity"
    ],
    "technology": [
        "technology", "tech", "digital", "security", "privacy",
        "software", "internet", "cloud"
    ]
}


def clean_text(value):
    if not value:
        return ""

    # Fix common UTF-8 text decoded with the wrong encoding.
    for _ in range(2):
        try:
            fixed = value.encode("latin-1").decode("utf-8")
            if "\ufffd" in fixed:
                break
            value = fixed
        except (UnicodeEncodeError, UnicodeDecodeError):
            break

    return re.sub(r"\s+", " ", value).strip()


def parse_date(value):
    if not value:
        return None

    parsed = feedparser.parse(
        f"<rss><channel><item><pubDate>{value}</pubDate>"
        f"</item></channel></rss>"
    )

    if parsed.entries and parsed.entries[0].get("published_parsed"):
        try:
            import calendar
            timestamp = calendar.timegm(
                parsed.entries[0].published_parsed
            )
            return datetime.fromtimestamp(timestamp, timezone.utc)
        except (ValueError, OverflowError, OSError):
            pass

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def categorize(title, summary, default_category):
    text = f"{title} {summary}".lower()

    for category, words in KEYWORDS.items():
        if any(word in text for word in words):
            return category

    return default_category


def discover_topics():
    with SOURCES_FILE.open("r", encoding="utf-8-sig") as file:
        config = json.load(file)

    topics = []
    seen_titles = set()
    now = datetime.now(timezone.utc)

    for source in config.get("sources", []):
        if not source.get("enabled", False):
            continue

        print(f"Fetching: {source['name']}")

        try:
            response = requests.get(
                source["url"],
                headers={"User-Agent": "LatestUpdate24ShortsBot/1.0"},
                timeout=20,
            )
            response.raise_for_status()
            feed = feedparser.parse(response.content)

        except requests.RequestException as error:
            print(f"  Failed: {error}")
            continue

        for entry in feed.entries:
            title = clean_text(entry.get("title", ""))
            link = entry.get("link", "").strip()
            summary = clean_text(entry.get("summary", ""))

            if not title or not link:
                continue

            normalized_title = re.sub(
                r"[^a-z0-9]+", " ", title.lower()
            ).strip()

            if normalized_title in seen_titles:
                continue

            seen_titles.add(normalized_title)

            published_raw = entry.get(
                "published", entry.get("updated", "")
            )
            published_date = parse_date(published_raw)

            if published_date and published_date > now:
                continue

            age_days = (
                (now - published_date).total_seconds() / 86400
                if published_date else None
            )

            category = categorize(
                title, summary, source.get("category", "technology")
            )

            # Prioritize recent articles; retain undated articles at lower priority.
            score = (
                max(0, 100 - age_days * 4)
                if age_days is not None
                else 10
            )

            topics.append({
                "title": title,
                "link": link,
                "published": published_raw,
                "summary": summary[:1000],
                "source": source["name"],
                "category": category,
                "age_days": round(age_days, 1) if age_days is not None else None,
                "priority_score": round(score, 1),
                "verified": False
            })

    topics.sort(
        key=lambda item: item["priority_score"],
        reverse=True
    )

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(topics, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\nUnique topics found: {len(topics)}")
    print(f"Saved to: {OUTPUT_FILE}")

    for topic in topics[:10]:
        print(
            f"- [{topic['category']}] {topic['title']} "
            f"(score: {topic['priority_score']})"
        )


if __name__ == "__main__":
    discover_topics()
