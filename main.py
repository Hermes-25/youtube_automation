"""
main.py
FastAPI backend for the YouTube Shorts AI pipeline.
Deployed on Railway (free tier). Handles:
  - Video download (yt-dlp)
  - Transcription (Whisper)
  - Clip selection (Claude)
  - Video processing (FFmpeg → 9:16 vertical + captions)
  - Google Drive upload
  - Webhook callbacks to n8n
"""

import os
import json
import asyncio
import tempfile
import subprocess
import shutil
import logging
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import whisper
import yt_dlp
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2 import service_account

from clip_selector import select_clips, validate_clips, timestamp_to_seconds

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("shorts-ai")

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(title="YouTube Shorts AI Pipeline", version="1.0.0")

# ── Models ────────────────────────────────────────────────────────────────────
class ProcessRequest(BaseModel):
    youtube_url: str
    video_title: str
    video_id: str
    channel_type: str = "sports"   # "cricket", "football", "sports"
    n8n_webhook_url: str           # n8n waits here for results

class ApproveRequest(BaseModel):
    clip_id: str
    action: str   # "approve" or "reject"

# ── Health ─────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok", "service": "youtube-shorts-ai"}

# ── Main Pipeline ──────────────────────────────────────────────────────────────
@app.post("/process")
async def process_video(req: ProcessRequest, background_tasks: BackgroundTasks):
    """
    Kick off the full pipeline in the background.
    Returns immediately; posts results to n8n_webhook_url when done.
    """
    background_tasks.add_task(run_pipeline, req)
    return {"status": "processing", "video_id": req.video_id}


async def run_pipeline(req: ProcessRequest):
    work_dir = Path(tempfile.mkdtemp())
    log.info(f"[{req.video_id}] Pipeline started → {work_dir}")
    
    try:
        # ── Step 1: Download video ─────────────────────────────────────────
        log.info(f"[{req.video_id}] Downloading video...")
        video_path = await download_video(req.youtube_url, work_dir)
        
        # ── Step 2: Get video duration ─────────────────────────────────────
        duration_seconds = get_video_duration(video_path)
        duration_str = seconds_to_timestamp(duration_seconds)
        log.info(f"[{req.video_id}] Duration: {duration_str}")
        
        # ── Step 3: Transcribe ─────────────────────────────────────────────
        log.info(f"[{req.video_id}] Transcribing with Whisper...")
        transcript, segments = await transcribe_video(video_path)
        
        # ── Step 4: AI clip selection ──────────────────────────────────────
        log.info(f"[{req.video_id}] Selecting clips with Claude...")
        clips_result = select_clips(
            transcript=transcript,
            video_title=req.video_title,
            video_duration=duration_str,
            channel_type=req.channel_type
        )
        clips_result = validate_clips(clips_result, duration_seconds)
        log.info(f"[{req.video_id}] Selected {len(clips_result['clips'])} clips")
        
        # ── Step 5: Cut + reformat each clip ──────────────────────────────
        processed_clips = []
        for i, clip in enumerate(clips_result["clips"]):
            log.info(f"[{req.video_id}] Processing clip {i+1}: {clip['title']}")
            
            # Cut raw clip
            raw_clip_path = work_dir / f"clip_{i+1}_raw.mp4"
            cut_clip(video_path, clip["start_time_seconds"], clip["end_time_seconds"], raw_clip_path)
            
            # Generate SRT captions for this clip segment
            srt_path = work_dir / f"clip_{i+1}.srt"
            generate_srt(segments, clip["start_time_seconds"], clip["end_time_seconds"], srt_path)
            
            # Reformat to 9:16 vertical + burn captions
            final_clip_path = work_dir / f"clip_{i+1}_final.mp4"
            reformat_to_shorts(raw_clip_path, srt_path, final_clip_path)
            
            # Upload to Google Drive for preview
            drive_url = upload_to_drive(final_clip_path, f"{req.video_id}_clip_{i+1}.mp4")
            
            processed_clips.append({
                **clip,
                "clip_index": i + 1,
                "drive_preview_url": drive_url,
                "local_path": str(final_clip_path),
                "video_id": req.video_id
            })
        
        # ── Step 6: Callback to n8n with all clips ─────────────────────────
        payload = {
            "status": "ready_for_approval",
            "video_id": req.video_id,
            "video_title": req.video_title,
            "video_summary": clips_result.get("video_summary", ""),
            "clips": processed_clips
        }
        
        async with httpx.AsyncClient() as client:
            await client.post(req.n8n_webhook_url, json=payload, timeout=30)
        
        log.info(f"[{req.video_id}] Pipeline complete, n8n notified")
    
    except Exception as e:
        log.error(f"[{req.video_id}] Pipeline failed: {e}", exc_info=True)
        # Notify n8n of failure
        async with httpx.AsyncClient() as client:
            await client.post(req.n8n_webhook_url, json={
                "status": "error",
                "video_id": req.video_id,
                "error": str(e)
            }, timeout=10)
    
    finally:
        # Keep files for 2 hours for upload after approval, then clean
        await asyncio.sleep(7200)
        shutil.rmtree(work_dir, ignore_errors=True)


# ── Utility Functions ──────────────────────────────────────────────────────────

async def download_video(url: str, work_dir: Path) -> Path:
    output_path = work_dir / "video.mp4"
    ydl_opts = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "outtmpl": str(output_path),
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        await asyncio.get_event_loop().run_in_executor(None, ydl.download, [url])
    
    if not output_path.exists():
        # yt-dlp sometimes appends extension
        candidates = list(work_dir.glob("video*"))
        if candidates:
            return candidates[0]
        raise FileNotFoundError("Video download failed")
    return output_path


def get_video_duration(video_path: Path) -> int:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(video_path)],
        capture_output=True, text=True
    )
    data = json.loads(result.stdout)
    return int(float(data["format"]["duration"]))


async def transcribe_video(video_path: Path) -> tuple[str, list]:
    """Transcribe using Whisper base model (free, runs locally)."""
    model = whisper.load_model("base")
    
    result = await asyncio.get_event_loop().run_in_executor(
        None,
        lambda: model.transcribe(str(video_path), verbose=False)
    )
    
    # Build timestamped transcript string
    transcript_lines = []
    for seg in result["segments"]:
        start = seconds_to_timestamp(int(seg["start"]))
        transcript_lines.append(f"{start} {seg['text'].strip()}")
    
    transcript_text = "\n".join(transcript_lines)
    return transcript_text, result["segments"]


def cut_clip(video_path: Path, start: int, end: int, output_path: Path):
    """Cut a clip from the video using FFmpeg (fast stream copy)."""
    duration = end - start
    subprocess.run([
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", str(video_path),
        "-t", str(duration),
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", "-crf", "23",
        str(output_path)
    ], check=True, capture_output=True)


def generate_srt(segments: list, clip_start: int, clip_end: int, srt_path: Path):
    """Generate SRT subtitle file for a clip segment, re-timed to clip start."""
    srt_lines = []
    idx = 1
    
    for seg in segments:
        seg_start = seg["start"]
        seg_end = seg["end"]
        
        # Only include segments within our clip
        if seg_end < clip_start or seg_start > clip_end:
            continue
        
        # Re-time relative to clip start
        new_start = max(0, seg_start - clip_start)
        new_end = min(clip_end - clip_start, seg_end - clip_start)
        
        srt_lines.append(str(idx))
        srt_lines.append(f"{format_srt_time(new_start)} --> {format_srt_time(new_end)}")
        srt_lines.append(seg["text"].strip())
        srt_lines.append("")
        idx += 1
    
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")


def reformat_to_shorts(input_path: Path, srt_path: Path, output_path: Path):
    """
    Reformat video to 9:16 vertical format (1080x1920) for YouTube Shorts.
    - Scales and crops the video to fill vertical frame
    - Burns styled captions (white text, black outline, bottom third)
    """
    # Check if SRT has content
    has_subs = srt_path.exists() and srt_path.stat().st_size > 10
    
    # Video filter: scale to fill 1080 wide, crop to 1920 tall (center crop)
    vf_base = "scale=1080:-2,crop=1080:1920:0:(ih-1920)/2"
    
    if has_subs:
        # Burn subtitles with sports-style formatting
        subtitle_style = (
            "FontName=Arial Black,"
            "FontSize=14,"
            "PrimaryColour=&H00FFFFFF,"   # White
            "OutlineColour=&H00000000,"   # Black outline
            "BorderStyle=1,"
            "Outline=3,"
            "Shadow=1,"
            "Alignment=2,"               # Bottom center
            "MarginV=80"
        )
        vf = f"{vf_base},subtitles={srt_path}:force_style='{subtitle_style}'"
    else:
        vf = vf_base
    
    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", "-crf", "23",
        "-s", "1080x1920",
        "-r", "30",
        str(output_path)
    ], check=True, capture_output=True)


def upload_to_drive(file_path: Path, filename: str) -> str:
    """Upload clip to Google Drive and return shareable link."""
    creds_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    if not creds_json:
        log.warning("No Google credentials found, skipping Drive upload")
        return f"local://{file_path}"
    
    creds_data = json.loads(creds_json)
    creds = service_account.Credentials.from_service_account_info(
        creds_data,
        scopes=["https://www.googleapis.com/auth/drive.file"]
    )
    
    service = build("drive", "v3", credentials=creds)
    folder_id = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "root")
    
    file_metadata = {"name": filename, "parents": [folder_id]}
    media = MediaFileUpload(str(file_path), mimetype="video/mp4")
    
    uploaded = service.files().create(
        body=file_metadata,
        media_body=media,
        fields="id"
    ).execute()
    
    # Make it publicly viewable for preview
    service.permissions().create(
        fileId=uploaded["id"],
        body={"type": "anyone", "role": "reader"}
    ).execute()
    
    return f"https://drive.google.com/file/d/{uploaded['id']}/view"


# ── Helpers ────────────────────────────────────────────────────────────────────

def seconds_to_timestamp(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def format_srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
