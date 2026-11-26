import os
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

key = os.getenv("GEMINI_API_KEY")
if not key:
    print("FAIL: API key missing.")
    raise SystemExit(1)

url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"

payload = {
    "contents": [{
        "parts": [{"text": "Reply with exactly: GEMINI_CONNECTION_OK"}]
    }],
    "generationConfig": {
        "maxOutputTokens": 32
    }
}

try:
    print("Sending direct REST request (30-second timeout)...", flush=True)
    response = requests.post(
        url,
        headers={
            "x-goog-api-key": key,
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=30,
    )

    print("HTTP status:", response.status_code)

    if response.ok:
        data = response.json()
        text = "".join(
            part.get("text", "")
            for candidate in data.get("candidates", [])
            for part in candidate.get("content", {}).get("parts", [])
        )
        print("Gemini response:", text or "(empty response)")
    else:
        print("Error details:", response.text[:1000])

except requests.Timeout:
    print("TIMEOUT: REST request exceeded 30 seconds.")
except requests.RequestException as exc:
    print("NETWORK ERROR:", type(exc).__name__)
