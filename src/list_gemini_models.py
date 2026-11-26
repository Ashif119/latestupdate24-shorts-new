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

try:
    response = requests.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": key},
        params={"pageSize": 100},
        timeout=30,
    )

    print("HTTP status:", response.status_code)

    if not response.ok:
        print("Request failed. Response:", response.text[:800])
        raise SystemExit(1)

    data = response.json()
    models = data.get("models", [])
    usable = [
        model for model in models
        if "generateContent" in model.get("supportedGenerationMethods", [])
    ]

    print("Models supporting generateContent:", len(usable))

    for model in usable:
        print("-", model.get("name", "unknown"))

except requests.RequestException as exc:
    print("Network request failed:", type(exc).__name__)
    raise SystemExit(1)
