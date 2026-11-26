import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "output" / "draft_script.json"
OUTPUT = ROOT / "output" / "youtube_metadata.json"


def make_hashtags(title, narration):
    text = f"{title} {narration}".lower()

    candidates = [
        ("technology", "#Technology"),
        ("digital economy", "#DigitalEconomy"),
        ("google", "#Google"),
        ("artificial intelligence", "#AI"),
        ("android", "#Android"),
        ("finance", "#Finance"),
        ("startup", "#Startups"),
        ("india", "#India"),
        ("latest update 24", "#LatestUpdate24"),
    ]

    tags = ["#Shorts", "#LatestUpdate24"]

    for keyword, hashtag in candidates:
        if keyword in text and hashtag not in tags:
            tags.append(hashtag)

    return tags[:8]


def main():
    if not SCRIPT.exists():
        raise FileNotFoundError(f"Script not found: {SCRIPT}")

    data = json.loads(SCRIPT.read_text(encoding="utf-8"))

    title = data.get("title", "").strip()
    narration = data.get("narration", "").strip()
    source_url = data.get("source_url", "").strip()

    if not title or not narration:
        raise ValueError("Script must contain title and narration.")

    hashtags = make_hashtags(title, narration)

    description = (
        f"{title}\n\n"
        f"{narration}\n\n"
        f"Source: {source_url}\n\n"
        f"{' '.join(hashtags)}"
    )

    metadata = {
        "title": title[:100],
        "description": description,
        "hashtags": hashtags,
        "tags": [
            "Latest Update 24",
            "technology news",
            "digital economy",
            "tech news",
            "YouTube Shorts",
        ],
        "source_url": source_url,
        "requires_human_review": True,
        "upload_status": "NOT_UPLOADED",
    }

    OUTPUT.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("Metadata generated:", OUTPUT)
    print("\nTITLE:")
    print(metadata["title"])
    print("\nDESCRIPTION:")
    print(metadata["description"])
    print("\nUPLOAD STATUS:", metadata["upload_status"])


if __name__ == "__main__":
    main()
