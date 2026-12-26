import os
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
import yt_dlp

app = FastAPI(title="CHX Music API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

YT_API_KEY = os.getenv("AIzaSyDkiU1gEV-xirnhjUlIiGo1Ms3koYFjoLU", "").strip()
CHX_USER_EMAIL = os.getenv("chxfirebase@gmail.com", "").strip()
CHX_USER_PASSWORD = os.getenv("CHXARYAN", "").strip()


class LoginRequest(BaseModel):
    email: str
    password: str


@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "CHX Music API",
        "yt_key_configured": bool(AIzaSyDkiU1gEV-xirnhjUlIiGo1Ms3koYFjoLU),
    }


@app.post("/login")
def login(payload: LoginRequest):
    if not CHX_USER_EMAIL or not CHX_USER_PASSWORD:
        raise HTTPException(status_code=500, detail="Auth env vars not configured")

    if (
        payload.email.strip().lower() == CHX_USER_EMAIL.lower()
        and payload.password == CHX_USER_PASSWORD
    ):
        return {"ok": True, "message": "Authenticated"}

    raise HTTPException(status_code=401, detail="Invalid email or password")


@app.get("/search")
async def search_tracks(q: str = Query(..., min_length=1), max_results: int = 15):
    if not YT_API_KEY:
        raise HTTPException(status_code=500, detail="YT_API_KEY missing")

    url = "https://www.googleapis.com/youtube/v3/search"
    params = {
        "part": "snippet",
        "q": q,
        "type": "video",
        "videoCategoryId": "10",  # Music category
        "maxResults": min(max(max_results, 1), 25),
        "key": AIzaSyDkiU1gEV-xirnhjUlIiGo1Ms3koYFjoLU,
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(url, params=params)

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)

    data = resp.json()
    items = []
    for entry in data.get("items", []):
        video_id = entry.get("id", {}).get("videoId")
        snippet = entry.get("snippet", {})
        if not video_id:
            continue

        thumbs = snippet.get("thumbnails", {})
        art = (
            thumbs.get("high", {}).get("url")
            or thumbs.get("medium", {}).get("url")
            or thumbs.get("default", {}).get("url")
            or ""
        )

        items.append({
            "id": video_id,
            "title": snippet.get("title", ""),
            "artist": snippet.get("channelTitle", "YouTube Music"),
            "art": art,
            "watch_url": f"https://www.youtube.com/watch?v={video_id}",
        })

    return {"items": items}


@app.get("/stream")
def get_audio_stream(video_id: str, quality: Optional[str] = "bestaudio"):
    if not video_id.strip():
        raise HTTPException(status_code=400, detail="video_id is required")

    watch_url = f"https://www.youtube.com/watch?v={video_id.strip()}"
    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "nocheckcertificate": True,
        "noplaylist": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(watch_url, download=False)
            stream_url = info.get("url")
            if not stream_url:
                raise HTTPException(status_code=404, detail="No direct audio stream found")

            return {
                "id": video_id,
                "stream_url": stream_url,
                "title": info.get("title"),
                "artist": info.get("uploader") or info.get("channel"),
                "art": info.get("thumbnail"),
                "duration": info.get("duration"),
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Stream extraction failed: {e}")
        
