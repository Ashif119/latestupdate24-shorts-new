import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("FAIL: GEMINI_API_KEY missing from .env")
    sys.exit(1)

try:
    print("Connecting to Gemini API (15-second timeout)...", flush=True)

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=15000),
    )

    response = client.interactions.create(
        model="gemini-3.8-flash",
        input="Reply with exactly: GEMINI_CONNECTION_OK",
    )

    result = getattr(response, "output_text", None)

    if result:
        print("SUCCESS: Gemini API connected.")
        print("Response:", result.strip())
    else:
        print("Request completed, but response text was empty.")

except Exception as exc:
    print("Gemini API test failed.")
    print("Error type:", type(exc).__name__)

    status = getattr(exc, "status_code", None)
    print("Status:", status if status is not None else "Not provided")

    message = str(exc).replace(api_key, "[REDACTED]")
    print("Details:", message[:800])

    sys.exit(1)
