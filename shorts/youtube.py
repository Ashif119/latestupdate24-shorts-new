"""YouTube upload through the Data API v3 (resumable upload) using a stored refresh token."""
from __future__ import annotations

import os
import random
import time
from pathlib import Path

TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    missing = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.getenv(k)]
    if missing:
        raise RuntimeError(f"YouTube upload needs these GitHub secrets: {', '.join(missing)} (see README, 'YouTube setup')")
    creds = Credentials(
        None, refresh_token=os.environ["YT_REFRESH_TOKEN"], token_uri=TOKEN_URI,
        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(video: Path, meta: dict, privacy: str) -> str:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    title = meta["title"]
    if "#shorts" not in title.lower() and len(title) <= 90:
        title += " #Shorts"
    body = {
        "snippet": {"title": title[:100], "description": meta["description"], "tags": meta.get("tags", []),
                    "categoryId": str(meta.get("category_id", "25")), "defaultLanguage": "hi",
                    "defaultAudioLanguage": "hi"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    yt = _service()
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp, retries = None, 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            if status:
                print(f"[youtube] uploaded {int(status.progress() * 100)}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 6:
                retries += 1
                time.sleep(min(60, 2 ** retries + random.random()))
                continue
            raise
    vid = resp["id"]
    print(f"[youtube] done: https://youtube.com/shorts/{vid} (privacy={privacy})")
    return vid
