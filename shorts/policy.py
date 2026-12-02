"""Rights-safe visuals.

For articles about games, films, big brands etc. the featured image is often the publisher's
own screenshot, artwork or poster. Re-using that picture in a monetised video is the same
copyright problem as re-using footage, so for those topics the video is drawn with graphics
only (gradient background, text, logo) and the article image is NOT used.

Controls (GitHub Actions variables):
  NO_PHOTO_KEYWORDS  comma separated list that replaces the default list
  KEEP_PHOTO=1       never drop the article image (use only if your images are your own / AI-made)
"""
from __future__ import annotations

import os
import re

from .articles import Article

DEFAULT_KEYWORDS = (
    "gta, grand theft auto, rockstar, take-two, take two, playstation, ps5, xbox, nintendo, fortnite, "
    "minecraft, valorant, bgmi, pubg, call of duty, fifa, ea sports, marvel, disney, netflix, "
    "bollywood, hollywood, box office, trailer"
)


def keywords() -> list[str]:
    raw = os.getenv("NO_PHOTO_KEYWORDS") or DEFAULT_KEYWORDS
    return [k.strip().lower() for k in raw.split(",") if k.strip()]


def graphic_only_reason(article: Article) -> str | None:
    """Returns the matching keyword if this article should be rendered without its photo."""
    if os.getenv("KEEP_PHOTO", "") in ("1", "true", "yes"):
        return None
    hay = " ".join([article.title, article.keyword, article.description]).lower()
    for k in keywords():
        if re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", hay):
            return k
    return None
