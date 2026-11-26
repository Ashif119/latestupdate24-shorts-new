import json
from pathlib import Path

path = Path("output/draft_script.json")
data = json.loads(path.read_text(encoding="utf-8"))

required = [
    "title",
    "hook",
    "narration",
    "scenes",
    "source_url",
    "verification_notes",
    "requires_human_review",
]

missing = [key for key in required if key not in data]

empty = [
    key for key in ["title", "hook", "narration", "source_url"]
    if not isinstance(data.get(key), str) or not data[key].strip()
]

scenes = data.get("scenes")
scenes_valid = isinstance(scenes, list) and len(scenes) == 5
scene_errors = []

if isinstance(scenes, list):
    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            scene_errors.append(f"Scene {index}: must be a JSON object")
            continue

        for field in [
            "narration_segment",
            "visual_suggestion",
            "on_screen_text",
        ]:
            value = scene.get(field)
            if not isinstance(value, str) or not value.strip():
                scene_errors.append(
                    f"Scene {index}: missing or empty '{field}'"
                )
else:
    scene_errors.append("Scenes must be a JSON array")

notes_valid = (
    isinstance(data.get("verification_notes"), list)
    and all(
        isinstance(note, str) and note.strip()
        for note in data.get("verification_notes", [])
    )
)

review_required = data.get("requires_human_review") is True

print("JSON syntax: PASS")
print("Missing fields:", missing or "None")
print("Empty required fields:", empty or "None")
print("Scene count:", len(scenes) if isinstance(scenes, list) else "Invalid")
print("Scene structure:", "PASS" if scenes_valid and not scene_errors else "FAIL")

if scene_errors:
    for error in scene_errors:
        print(" -", error)

print("Verification notes valid:", notes_valid)
print("Human review required:", review_required)

passed = (
    not missing
    and not empty
    and scenes_valid
    and not scene_errors
    and notes_valid
    and review_required
)

print("Structural validation:", "PASS" if passed else "FAIL")

if not passed:
    raise SystemExit(1)

