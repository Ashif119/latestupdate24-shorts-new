"""Merge two copies of state/processed.json (a list of records keyed by "id").
usage: merge_state.py MINE.json TARGET.json  -> writes merged result into TARGET.json
Records from MINE win on conflict; records only in TARGET are kept."""
import json
import sys

mine_path, target_path = sys.argv[1], sys.argv[2]


def load(path):
    try:
        data = json.load(open(path, encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


merged = {str(r["id"]): r for r in load(target_path)}
for r in load(mine_path):
    merged[str(r["id"])] = {**merged.get(str(r["id"]), {}), **r}

items = sorted(merged.values(), key=lambda r: r.get("updated", ""))[-500:]
with open(target_path, "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)
