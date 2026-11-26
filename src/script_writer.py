import json
import os
import re
from pathlib import Path

import requests
from json_repair import loads as repair_json_loads
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-3.5-flash:generateContent"
)


def generate_script(topic):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing from .env")

    prompt = f"""
You write accurate Hindi/Hinglish YouTube Shorts scripts for
the channel Latest Update 24.

Use the article details below as the starting point.
Do not invent facts, statistics, quotes, dates, or claims.
If the details are insufficient, clearly say what needs verification.
Do not claim the article independently verifies every statement.

ARTICLE TITLE: {topic.get("title", "")}
ARTICLE SUMMARY: {topic.get("summary", "")}
SOURCE: {topic.get("source", "")}
SOURCE URL: {topic.get("link", "")}
PUBLISHED: {topic.get("published", "")}

Create a 30-60 second vertical video script in natural Hindi/Hinglish.
Return ONLY valid JSON with this structure:
{{
  "title": "Short, accurate title",
  "hook": "Opening line",
  "narration": "Complete spoken script",
  "scenes": [
    {{
      "narration_segment": "Exact sentence from narration",
      "visual_suggestion": "Suggested visual",
      "on_screen_text": "Short readable text"
    }}
  ],
  "source_url": "Original article URL",
  "verification_notes": ["Facts that need checking"],
  "requires_human_review": true
}}

Every required JSON key must be present, including verification_notes.
verification_notes must always be a JSON array, even if empty.
If a fact is unverified, add a specific note instead of inventing details.
Return exactly 5 scenes in the "scenes" array.
Every scene MUST contain all three non-empty string fields:
"narration_segment", "visual_suggestion", and "on_screen_text".
Do not return empty scenes. Split the narration across the five scenes.
Before responding, check that all five scenes contain all three fields.
Do not output Markdown fences.
Keep the narration concise and understandable.
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 1800,
            "responseMimeType": "application/json",
        },
    }

    import time

    response = None
    max_attempts = 4
    retryable_statuses = (429, 500, 502, 503, 504)

    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.post(
                API_URL,
                headers={
                    "x-goog-api-key": api_key,
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=90,
            )

            if response.status_code not in retryable_statuses:
                break

            if attempt < max_attempts:
                wait_seconds = min(5 * (2 ** (attempt - 1)), 30)
                print(
                    f"Temporary API error {response.status_code}; "
                    f"retrying in {wait_seconds}s "
                    f"(attempt {attempt}/{max_attempts})...",
                    flush=True,
                )
                time.sleep(wait_seconds)

        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt == max_attempts:
                raise RuntimeError(
                    f"Gemini API connection failed after {max_attempts} attempts: {exc}"
                ) from exc

            wait_seconds = min(5 * (2 ** (attempt - 1)), 30)
            print(
                f"Network/timeout error; retrying in {wait_seconds}s "
                f"(attempt {attempt}/{max_attempts})...",
                flush=True,
            )
            time.sleep(wait_seconds)

    if response is None:
        raise RuntimeError("Gemini API did not return a response.")

    if response.status_code in retryable_statuses:
        raise RuntimeError(
            f"Gemini API is temporarily unavailable (HTTP {response.status_code}) "
            f"after {max_attempts} attempts. Please retry later."
        )

    response.raise_for_status()

    data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini returned no candidates.")

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise RuntimeError("Gemini returned empty script text.")

    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        result = repair_json_loads(text)
    except json.JSONDecodeError as exc:
        output_dir = ROOT / "output"
        output_dir.mkdir(exist_ok=True)
        debug_file = output_dir / "gemini_raw_response.txt"
        debug_file.write_text(text, encoding="utf-8")

        lines = text.splitlines()
        error_line = (
            lines[exc.lineno - 1]
            if 0 < exc.lineno <= len(lines)
            else "(line unavailable)"
        )

        print(f"Invalid JSON at line {exc.lineno}, column {exc.colno}")
        print("Problem line:", error_line[:500])
        print("Raw response saved for diagnosis.")
        raise SystemExit(1)

    if not isinstance(result, dict):
        raise RuntimeError("Gemini response is not a JSON object.")

    if not isinstance(result.get("verification_notes"), list):
        result["verification_notes"] = [
            "Gemini did not return valid verification notes. "
            "Independently verify all factual claims against the original source."
        ]

    # Reject incomplete Gemini output before it reaches the video pipeline.
    required_text_fields = ["title", "hook", "narration"]

    for field in required_text_fields:
        value = result.get(field)
        if not isinstance(value, str) or not value.strip():
            raise RuntimeError(
                f"Gemini generated an incomplete script: '{field}' is empty. "
                "Please run the script again."
            )

    scenes = result.get("scenes")
    print("DEBUG: scenes type =", type(scenes).__name__)
    print("DEBUG: scene count =", len(scenes) if isinstance(scenes, list) else "not a list")
    print("DEBUG: prompt contains exact-five instruction =", "Return exactly 5 scenes" in prompt)

    if not isinstance(scenes, list) or len(scenes) != 5:
        raise RuntimeError(
            "Gemini must generate exactly 5 scenes. "
            "Incomplete draft was rejected."
        )

    scene_fields = [
        "narration_segment",
        "visual_suggestion",
        "on_screen_text",
    ]

    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            raise RuntimeError(
                f"Scene {index} is not a JSON object. Draft rejected."
            )

        for field in scene_fields:
            value = scene.get(field)
            if not isinstance(value, str) or not value.strip():
                raise RuntimeError(
                    f"Scene {index} has an empty or missing '{field}'. "
                    "Incomplete draft was rejected; run the script again."
                )

    result["source_url"] = topic.get("link", "")
    result["requires_human_review"] = True
    return result


def main():
    topics_file = ROOT / "output" / "topics.json"
    if not topics_file.exists():
        raise FileNotFoundError(
            "Run src/topic_discovery.py first to create output/topics.json"
        )

    topics = json.loads(topics_file.read_text(encoding="utf-8"))
    if not topics:
        raise RuntimeError("No topics available.")

    history_file = ROOT / "output" / "topic_history.json"
    history = {"used_topics": []}

    if history_file.exists():
        history = json.loads(history_file.read_text(encoding="utf-8"))

    used_topics = set(history.get("used_topics", []))

    def topic_key(item):
        link = (item.get("link") or "").strip().rstrip("/").lower()
        title = re.sub(
            r"[^a-z0-9]+", " ",
            (item.get("title") or "").lower()
        ).strip()
        return link or title

    topic = next(
        (item for item in topics if topic_key(item) not in used_topics),
        None,
    )

    if topic is None:
        raise RuntimeError(
            "No unused topics remain. Discover fresh RSS topics before retrying."
        )

    selected_topic_key = topic_key(topic)
    print("Selected topic:", topic.get("title", "(untitled)"))

    script = None
    for attempt in range(1, 3):
        try:
            script = generate_script(topic)
            break
        except RuntimeError as exc:
            if "exactly 5 scenes" not in str(exc) or attempt == 2:
                raise
            print(
                "Gemini returned the wrong scene count. "
                "Retrying once..."
            )

    if script is None:
        raise RuntimeError("Script generation failed.")


    output_dir = ROOT / "output"
    output_dir.mkdir(exist_ok=True)
    output_file = output_dir / "draft_script.json"
    output_file.write_text(
        json.dumps(script, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    history["used_topics"] = sorted(used_topics | {selected_topic_key})
    history_file.write_text(
        json.dumps(history, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("Topic history saved:", history_file)
    print("Draft saved to:", output_file)
    print("Human review required: True")
    print("\n--- SCRIPT PREVIEW ---")
    print("Title:", script.get("title", ""))
    print("Hook:", script.get("hook", ""))
    print("Narration:\n", script.get("narration", ""))


if __name__ == "__main__":
    main()











