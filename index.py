import os
import secrets
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import httpx

app = FastAPI(title="CHX Music API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Deploy ke baad apne app ka Vercel URL yahan daal dena
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory token store (serverless cold start par reset ho sakta hai)
TOKENS: set[str] = set()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


def verify_token(authorization: str | None) -> None:
    # Agar auth env set nahi hai to dev mode allow; set hai to Bearer token check
    auth_email = os.getenv("chxfirebase@gmail.com", "").strip().lower()
    auth_pass = os.getenv("CHXARYAN")
    if not auth_email or not auth_pass:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if token not in TOKENS:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


@app.get("/health")
def health():
    return {"ok": True, "service": "chx-music-api"}


@app.post("/login")
def login(body: LoginRequest):
    allowed_email = os.getenv("CHX_USER_EMAIL", "").strip().lower()
    allowed_pass = os.getenv("CHX_USER_PASSWORD", "")

    # Optional: script/env se credentials match check
    if allowed_email and allowed_pass:
        if body.email.lower() != allowed_email or body.password != allowed_pass:
            raise HTTPException(status_code=401, detail="Invalid email or password")

    token = secrets.token_urlsafe(24)
    TOKENS.add(token)
    return {
        "ok": True,
        "token": token,
        "user": {"email": body.email.lower()},
    }


@app.get("/search")
async def search_music(
    q: str = Query(..., min_length=1),
    authorization: str | None = Header(default=None),
):
    verify_token(authorization)

    api_key = os.getenv("YT_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=500, detail="YT_API_KEY missing on Vercel")

    params = {
        "part": "snippet",
        "type": "video",
        "videoCategoryId": "10",  # Music
        "videoEmbeddable": "true",
        "maxResults": "18",
        "q": q,
        "key": api_key,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get("https://www.googleapis.com/youtube/v3/search", params=params)

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail="YouTube API search failed")

    data = resp.json()
    items = []
    for item in data.get("items", []):
        vid = (item.get("id") or {}).get("videoId")
        sn = item.get("snippet") or {}
        if not vid:
            continue
        thumbs = sn.get("thumbnails") or {}
        art = (
            (thumbs.get("high") or {}).get("url")
            or (thumbs.get("medium") or {}).get("url")
            or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        )
        items.append({
            "id": vid,
            "title": sn.get("title") or "Untitled",
            "artist": sn.get("channelTitle") or "YouTube Music",
            "art": art,
            "watch_url": f"https://www.youtube.com/watch?v={vid}",
        })

    return {"items": items}
