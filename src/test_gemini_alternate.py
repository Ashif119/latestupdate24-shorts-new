import os
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
key = os.getenv("GEMINI_API_KEY")

if not key:
    print("FAIL: API key missing")
    raise SystemExit(1)

try:
    response = requests.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",
        headers={
            "x-goog-api-key": key,
            "Content-Type": "application/json",
        },
        json={
            "contents": [{
                "parts": [{
                    "text": "Write one short sentence: Hello from Gemini."
                }]
            }],
            "generationConfig": {
                "maxOutputTokens": 128,
                "temperature": 0.2
            },
        },
        timeout=45,
    )

    print("HTTP status:", response.status_code)

    if not response.ok:
        print("Error:", response.text[:700])
        raise SystemExit(1)

    data = response.json()
    print("Prompt feedback:", data.get("promptFeedback", "None"))

    candidates = data.get("candidates", [])
    print("Candidate count:", len(candidates))

    for index, candidate in enumerate(candidates):
        print(f"Candidate {index + 1} finish reason:",
              candidate.get("finishReason", "Unknown"))

        parts = candidate.get("content", {}).get("parts", [])
        print("Part count:", len(parts))

        for part in parts:
            text = part.get("text", "")
            if text:
                print("Response text:", text[:500])
            else:
                print("Non-text or empty part:", list(part.keys()))

except requests.Timeout:
    print("Request timed out.")
except requests.RequestException as exc:
    print("Network error:", type(exc).__name__)
