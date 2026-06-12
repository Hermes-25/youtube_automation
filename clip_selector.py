"""
clip_selector.py
Claude-powered AI brain that analyzes video transcripts and selects
the best moments for YouTube Shorts (sports content optimized).
"""

import os
import json
import re
import anthropic

client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))


SYSTEM_PROMPT = """You are an expert sports video editor and viral content strategist with 10+ years 
experience creating short-form clips for FIFA, ICC Cricket, and other sports channels.

Your job: analyze a timestamped transcript and identify the 3 BEST moments to clip as YouTube Shorts.

WHAT MAKES A GREAT SPORTS SHORT (ranked by priority):
1. PEAK MOMENTS — goals, wickets, sixes, saves, last-ball finishes, hat-tricks
2. EMOTIONAL REACTIONS — crowd eruptions, player celebrations, dugout reactions  
3. CONTROVERSY / DRAMA — red cards, DRS reviews, close calls, referee decisions
4. SKILL HIGHLIGHTS — nutmegs, reverse sweeps, bicycle kicks, impossible saves
5. NARRATIVE HOOKS — comeback moments, records broken, debut performances

CLIP RULES:
- Each clip: 45–90 seconds long (ideal for Shorts retention)
- Must be self-contained — viewer needs no prior context
- Start 5–10 sec BEFORE the peak moment (build-up matters)
- End 5–10 sec AFTER (reaction/celebration payoff)
- No clip should overlap another
- Prioritize moments with highest emotional intensity

OUTPUT FORMAT (strict JSON, no other text):
{
  "video_summary": "one sentence describing the video",
  "clips": [
    {
      "rank": 1,
      "title": "Short punchy title for YouTube (max 60 chars, no clickbait)",
      "description": "2-sentence YouTube Shorts description with relevant hashtags",
      "start_time": "MM:SS",
      "end_time": "MM:SS",
      "duration_seconds": 67,
      "peak_moment": "exact timestamp MM:SS of the key moment",
      "why_viral": "one sentence explaining why this will perform well",
      "tags": ["#Cricket", "#ICC", "#Shorts", "#relevant", "#tags"]
    }
  ]
}"""


def select_clips(transcript: str, video_title: str, video_duration: str, channel_type: str = "sports") -> dict:
    """
    Analyze a transcript and return the 3 best clips for YouTube Shorts.
    
    Args:
        transcript: Full timestamped transcript text
        video_title: Title of the YouTube video  
        video_duration: Duration string like "1:23:45"
        channel_type: "cricket", "football", or "sports" (generic)
    
    Returns:
        dict with clip selections and metadata
    """
    
    sport_context = {
        "cricket": "ICC Cricket / cricket channel. Key moments: wickets, sixes, fours, catches, run-outs, DRS, milestones, last-over finishes.",
        "football": "FIFA / football channel. Key moments: goals, saves, assists, red cards, penalties, celebrations, tactical brilliance.",
        "sports": "General sports channel. Focus on the most dramatic and emotionally charged moments."
    }.get(channel_type, "sports")
    
    user_message = f"""Analyze this sports video and select the 3 best clips for YouTube Shorts.

VIDEO TITLE: {video_title}
VIDEO DURATION: {video_duration}
CHANNEL TYPE: {sport_context}

TRANSCRIPT (with timestamps):
{transcript}

Select the 3 best moments following all the rules. Return only the JSON object."""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}]
    )
    
    raw = response.content[0].text.strip()
    
    # Strip markdown fences if present
    raw = re.sub(r"^```json\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    
    result = json.loads(raw)
    
    # Validate structure
    assert "clips" in result, "No clips in response"
    assert len(result["clips"]) >= 1, "No clips returned"
    
    return result


def timestamp_to_seconds(ts: str) -> int:
    """Convert MM:SS or HH:MM:SS to total seconds."""
    parts = ts.strip().split(":")
    parts = [int(p) for p in parts]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    elif len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return 0


def validate_clips(clips_result: dict, video_duration_seconds: int) -> dict:
    """
    Validate and clean up clip selections.
    Ensures no overlaps, valid timestamps, correct duration range.
    """
    clips = clips_result.get("clips", [])
    valid_clips = []
    used_ranges = []
    
    for clip in clips:
        start = timestamp_to_seconds(clip["start_time"])
        end = timestamp_to_seconds(clip["end_time"])
        duration = end - start
        
        # Skip if out of bounds
        if start < 0 or end > video_duration_seconds:
            continue
            
        # Skip if duration out of range (allow 30-120s)
        if not (30 <= duration <= 120):
            # Try to fix by clamping
            end = min(start + 90, video_duration_seconds)
            duration = end - start
        
        # Skip if overlaps with already selected clip
        overlaps = any(
            not (end <= r[0] or start >= r[1])
            for r in used_ranges
        )
        if overlaps:
            continue
        
        clip["start_time_seconds"] = start
        clip["end_time_seconds"] = end
        clip["duration_seconds"] = duration
        valid_clips.append(clip)
        used_ranges.append((start, end))
    
    clips_result["clips"] = valid_clips[:3]  # Max 3 clips
    return clips_result


if __name__ == "__main__":
    # Test with a sample transcript
    sample_transcript = """
0:00 Welcome to the ICC Cricket World Cup highlights
0:15 India vs Pakistan, the biggest match in cricket
1:02 Rohit Sharma takes strike, Pakistan's pace attack ready
1:45 Naseem Shah bowls a thunderbolt, Rohit edges it - OUT! The crowd goes silent
2:10 Incredible delivery, Pakistan are pumped, Naseem sprints in celebration
2:45 India are 1 down for 12, pressure is mounting
5:20 Virat Kohli walks in, the crowd erupts in the stadium
6:00 First ball Kohli faces, outside off, leaves it elegantly
8:30 Kohli drives beautifully for four, timing is exquisite
12:15 Pakistan review, ball tracking shows it would have hit the stumps - OUT! DRS works!
12:45 The stadium erupts, Pakistan bench is on its feet, Kohli has to go
13:20 India in deep trouble now, 2 for 45 in 12 overs
25:00 Hardik Pandya comes to the crease, big hitting needed
26:30 Pandya smashes a massive six over long-on, ball lands in the second tier!
27:00 Another six! Pandya is in beast mode, 12 off 2 balls
28:45 Final over, India need 18 runs, Pandya on strike
29:00 SIX! Over mid-wicket, what a shot! 12 off 1 ball
29:06 Four through covers, 8 off 1 ball, crowd is delirious
29:12 Last ball, need 4 to win - Pandya swings, connects, it's going, it's going... FOUR! India win!
29:30 Incredible scenes at the stadium, players mobbing Pandya
30:00 India win a thriller, Pandya 45 off 22 balls, the hero
    """
    
    result = select_clips(
        transcript=sample_transcript,
        video_title="India vs Pakistan ICC World Cup 2026 - Full Highlights",
        video_duration="30:00",
        channel_type="cricket"
    )
    
    validated = validate_clips(result, 1800)
    
    print(json.dumps(validated, indent=2))
