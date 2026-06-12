# YouTube Shorts AI Pipeline — Setup Guide
## Your complete EasySlice.AI replacement, 100% free

---

## What You're Getting
A fully automated pipeline that:
1. Watches your YouTube channel every 6 hours for new videos
2. Downloads + transcribes the video automatically  
3. Claude AI picks the 3 best clips (sports-optimized)
4. Reformats to 9:16 vertical + burns captions
5. Emails you preview links + Approve/Reject buttons
6. One-click approval → auto-posts to YouTube Shorts

**Cost: $0/month** (Railway free: 500hrs, n8n free: 5 workflows, YouTube API: free)

---

## Step 1 — GitHub Setup (5 minutes)
*You do this once. I've already built the code.*

1. Go to https://github.com and create a free account if you don't have one
2. Create a new **private** repository called `youtube-shorts-ai`
3. Upload these files to it:
   - `backend/main.py`
   - `backend/clip_selector.py`
   - `backend/youtube_uploader.py`
   - `backend/requirements.txt`
   - `backend/Dockerfile`

**Done! Railway will deploy from this repo automatically.**

---

## Step 2 — Railway Deployment (5 minutes)

1. Go to https://railway.app and sign up with GitHub
2. Click **New Project → Deploy from GitHub repo**
3. Select your `youtube-shorts-ai` repo
4. Railway auto-detects the Dockerfile and deploys
5. Once deployed, go to **Settings → Networking → Generate Domain**
6. Copy your Railway URL (looks like: `https://youtube-shorts-ai-production.up.railway.app`)

**Add these Environment Variables in Railway → Variables:**
```
ANTHROPIC_API_KEY=your_anthropic_api_key_here
YOUTUBE_API_KEY=get_in_step_3
GOOGLE_SERVICE_ACCOUNT_JSON=get_in_step_4
GOOGLE_DRIVE_FOLDER_ID=get_in_step_4
YOUTUBE_UPLOAD_CREDENTIALS=get_in_step_5
```

---

## Step 3 — YouTube Data API Key (5 minutes)

1. Go to https://console.cloud.google.com
2. Create a new project called `youtube-shorts-ai`
3. Go to **APIs & Services → Enable APIs**
4. Enable: **YouTube Data API v3**
5. Go to **Credentials → Create Credentials → API Key**
6. Copy the key → paste as `YOUTUBE_API_KEY` in Railway

---

## Step 4 — Google Drive (for clip storage/preview) (5 minutes)

1. In the same Google Cloud project:
2. Enable **Google Drive API**
3. Go to **Credentials → Create Credentials → Service Account**
4. Name it `shorts-ai-drive`, click Create
5. Click the service account → **Keys → Add Key → JSON**
6. Download the JSON file
7. Open it, copy ALL contents → paste as `GOOGLE_SERVICE_ACCOUNT_JSON` in Railway
8. Go to your Google Drive → create a folder called `YouTube Shorts Preview`
9. Right-click the folder → Share → paste the service account email (from the JSON) → give Editor access
10. Copy the folder ID from the URL (the long string after `/folders/`) → paste as `GOOGLE_DRIVE_FOLDER_ID`

---

## Step 5 — YouTube Upload OAuth (10 minutes)
*This lets the pipeline post Shorts to your channel*

1. In Google Cloud Console → **Credentials → Create Credentials → OAuth 2.0 Client ID**
2. Application type: **Desktop app**
3. Download the credentials JSON
4. Run this one-time auth script on your laptop:

```bash
pip install google-auth-oauthlib
python auth_youtube.py
```

(I've included auth_youtube.py in the package)

5. It opens your browser → sign in → approve
6. Copy the output JSON → paste as `YOUTUBE_UPLOAD_CREDENTIALS` in Railway

---

## Step 6 — n8n Setup (10 minutes)

1. Go to https://n8n.io → **Start for free** (cloud account)
2. Once logged in, click **Import** → paste the contents of `n8n/workflow.json`
3. Set these **Variables** in n8n (Settings → Variables):

| Variable | Value |
|---|---|
| `YOUTUBE_API_KEY` | From Step 3 |
| `YOUTUBE_CHANNEL_ID` | The channel to monitor (e.g. `UCxxxxxx` from channel URL) |
| `CHANNEL_TYPE` | `cricket` or `football` or `sports` |
| `RAILWAY_BACKEND_URL` | Your Railway URL from Step 2 |
| `YOUR_EMAIL` | Your email address |
| `SENDER_EMAIL` | Your Gmail address |
| `N8N_WEBHOOK_CALLBACK_URL` | Copy from the "Receive Processed Clips" node |
| `N8N_APPROVAL_URL` | Copy from the "Approval Link Clicked" node |

4. Connect Gmail: Click the Gmail node → **Credentials → Connect Gmail** → OAuth flow
5. Activate the workflow (toggle at top right)

---

## Step 7 — Test It (2 minutes)

1. In n8n, manually trigger the "Check Every 6 Hours" node
2. It will find the latest video from your channel
3. Wait ~10-15 minutes for processing
4. You'll receive an approval email with preview links
5. Click Approve → check your YouTube Studio in 2-3 minutes

---

## How to Find Your YouTube Channel ID

Go to: `https://www.youtube.com/@ChannelName/about`  
View page source → search for `"channelId"` → copy the value (starts with `UC`)

Or use: https://commentpicker.com/youtube-channel-id.php

---

## Troubleshooting

**"No new videos found"** — Check YOUTUBE_CHANNEL_ID is correct, and the channel posted in last 7 days

**"Pipeline failed" email** — Check Railway logs: Railway Dashboard → your project → Logs tab

**Clips are wrong aspect ratio** — FFmpeg version issue; Railway uses latest which is fine

**Email not arriving** — Check Gmail spam, verify SENDER_EMAIL is your Gmail

---

## Cost Breakdown

| Service | Free Tier | Your Usage |
|---|---|---|
| Railway | 500 hrs/month, 512MB RAM | ~100 hrs/month ✅ |
| n8n Cloud | 5 active workflows | 1 workflow ✅ |
| YouTube Data API | 10,000 units/day | ~50 units/day ✅ |
| Anthropic Claude | Pay per use | ~$0.10 per video ⚠️ |
| Google Drive | 15 GB | ~1GB/week ✅ |
| Whisper | Open source, runs on Railway | Free ✅ |

**Only cost: Claude API ~$0.30/week for 3 videos. Everything else free.**

To minimize even that: Whisper base model is free and runs on Railway's free CPU tier.

---

## Adding More Channels Later

Just duplicate the n8n workflow and change `YOUTUBE_CHANNEL_ID`. No code changes needed.
