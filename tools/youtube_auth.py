"""ONE-TIME helper: gets the YouTube refresh token you store as the GitHub secret YT_REFRESH_TOKEN.

Run on your own computer (it opens a browser):
    pip install google-auth-oauthlib
    python tools/youtube_auth.py client_secret.json
"""
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

if len(sys.argv) != 2:
    sys.exit("usage: python tools/youtube_auth.py client_secret.json")
flow = InstalledAppFlow.from_client_secrets_file(sys.argv[1], SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nGitHub secrets to create:")
print("YT_CLIENT_ID     =", creds.client_id)
print("YT_CLIENT_SECRET =", creds.client_secret)
print("YT_REFRESH_TOKEN =", creds.refresh_token)
