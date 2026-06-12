"""
youtube_uploader.py
Handles uploading processed clips to YouTube as Shorts.
Uses YouTube Data API v3.
"""

import os
import json
import logging
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

log = logging.getLogger("shorts-ai.uploader")


def upload_as_short(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    credentials_json: str
) -> str:
    """
    Upload a video to YouTube as a Short.
    Returns the YouTube video URL.
    """
    creds_data = json.loads(credentials_json)
    creds = Credentials(
        token=creds_data["access_token"],
        refresh_token=creds_data["refresh_token"],
        client_id=creds_data["client_id"],
        client_secret=creds_data["client_secret"],
        token_uri="https://oauth2.googleapis.com/token"
    )
    
    youtube = build("youtube", "v3", credentials=creds)
    
    # YouTube Shorts: must be vertical, under 60s, and #Shorts in title or description
    if "#Shorts" not in description:
        description = f"{description}\n\n#Shorts"
    
    body = {
        "snippet": {
            "title": title[:100],  # YouTube title limit
            "description": description[:5000],
            "tags": tags[:500],  # YouTube tags limit
            "categoryId": "17",  # Sports category
            "defaultLanguage": "en"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
            "madeForKids": False
        }
    }
    
    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        resumable=True,
        chunksize=1024 * 1024 * 5  # 5MB chunks
    )
    
    log.info(f"Uploading Short: {title}")
    request = youtube.videos().insert(
        part=",".join(body.keys()),
        body=body,
        media_body=media
    )
    
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            progress = int(status.progress() * 100)
            log.info(f"Upload progress: {progress}%")
    
    video_id = response["id"]
    url = f"https://www.youtube.com/shorts/{video_id}"
    log.info(f"Upload complete: {url}")
    return url
