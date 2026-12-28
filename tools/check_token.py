"""Check that YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN really work (run on your computer, never paste the values in chat).
PowerShell:
    $env:YT_CLIENT_ID="..."; $env:YT_CLIENT_SECRET="..."; $env:YT_REFRESH_TOKEN="..."
    py tools\\check_token.py
"""
import os
import sys

import requests

r = requests.post("https://oauth2.googleapis.com/token", data={
    "client_id": os.environ.get("YT_CLIENT_ID", ""), "client_secret": os.environ.get("YT_CLIENT_SECRET", ""),
    "refresh_token": os.environ.get("YT_REFRESH_TOKEN", ""), "grant_type": "refresh_token"}, timeout=30)
j = r.json()
if r.ok:
    print("OK: token works (access token received).")
    sys.exit(0)
print("FAILED:", j.get("error"), "-", j.get("error_description"))
if j.get("error") == "invalid_grant":
    print("-> refresh token expired/revoked, or it was created with a DIFFERENT client id/secret than the ones set here.")
    print("-> if the OAuth consent screen is still in 'Testing', tokens die after 7 days: publish the app to 'In production', then create a new token.")
sys.exit(1)
