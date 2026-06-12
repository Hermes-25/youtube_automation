"""
auth_youtube.py
Run this ONCE on your laptop to get YouTube upload credentials.
Output is a JSON string you paste into Railway environment variables.

Usage:
  pip install google-auth-oauthlib
  python auth_youtube.py
"""

import json
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube"
]

print("=" * 60)
print("YouTube Shorts AI — One-Time Auth Setup")
print("=" * 60)
print()
print("You need the OAuth 2.0 Client credentials JSON file from")
print("Google Cloud Console (Credentials → OAuth 2.0 Client IDs)")
print()

client_secrets_file = input("Enter path to your downloaded credentials JSON file: ").strip()

flow = InstalledAppFlow.from_client_secrets_file(client_secrets_file, SCOPES)
creds = flow.run_local_server(port=0)

output = {
    "access_token": creds.token,
    "refresh_token": creds.refresh_token,
    "client_id": creds.client_id,
    "client_secret": creds.client_secret,
    "token_uri": creds.token_uri,
    "scopes": list(creds.scopes)
}

output_json = json.dumps(output)

print()
print("=" * 60)
print("SUCCESS! Copy the JSON below and paste it into Railway")
print("as the YOUTUBE_UPLOAD_CREDENTIALS environment variable:")
print("=" * 60)
print()
print(output_json)
print()

# Also save to file as backup
with open("youtube_credentials.json", "w") as f:
    json.dump(output, f, indent=2)

print("Also saved to youtube_credentials.json as backup.")
print("Keep this file private — do not commit to GitHub!")
