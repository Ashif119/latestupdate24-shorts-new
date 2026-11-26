"""Tiny JSON ledger so the same article is never turned into a video twice.
The file lives in the repo (state/processed.json) and the workflow commits it back."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .config import STATE_FILE


def load() -> list[dict]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def done_ids() -> set[str]:
    return {str(x["id"]) for x in load()}


def mark(article_id: str, status: str, **extra) -> None:
    items = [x for x in load() if str(x["id"]) != str(article_id)]
    prev = next((x for x in load() if str(x["id"]) == str(article_id)), {})
    rec = {**prev, "id": str(article_id), "status": status,
           "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), **extra}
    items.append(rec)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(items[-500:], ensure_ascii=False, indent=2), encoding="utf-8")
