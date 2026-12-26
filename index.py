import json
import os
import secrets
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

TOKENS = set()


def set_cors(handler):
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        set_cors(self)
        self.end_headers()

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        set_cors(self)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/health", "/api/health"):
            return self._send_json(200, {"ok": True, "service": "chx-music-api"})

        if path in ("/search", "/api/search"):
            qs = parse_qs(parsed.query)
            q = (qs.get("q") or [""])[0].strip()
            if not q:
                return self._send_json(400, {"error": "Missing query ?q="})

            # Optional Bearer token check if env credentials are set
            req_email = os.getenv("chxfirebase@gmail.com", "").strip().lower()
            req_pass = os.getenv("CHXARYAN", "")
            if req_email and req_pass:
                auth = self.headers.get("Authorization", "")
                token = auth.replace("Bearer ", "", 1).strip() if auth.startswith("Bearer ") else ""
                if token not in TOKENS:
                    return self._send_json(401, {"error": "Unauthorized"})

            api_key = os.getenv("AIzaSyDkiU1gEV-xirnhjUlIiGo1Ms3koYFjoLU", "").strip()
            if not api_key:
                return self._send_json(500, {"error": "YT_API_KEY missing in Vercel env"})

            try:
                from urllib.parse import urlencode
                params = urlencode({
                    "part": "snippet",
                    "type": "video",
                    "videoCategoryId": "10",
                    "videoEmbeddable": "true",
                    "maxResults": "18",
                    "q": q,
                    "key": AIzaSyDkiU1gEV-xirnhjUlIiGo1Ms3koYFjoLU,
                })
                url = f"https://www.googleapis.com/youtube/v3/search?{params}"
                req = Request(url, headers={"User-Agent": "CHX-Music-API/1.0"})
                with urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))

                items = []
                for it in data.get("items", []):
                    vid = (it.get("id") or {}).get("videoId")
                    sn = it.get("snippet") or {}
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
                return self._send_json(200, {"items": items})
            except Exception as e:
                return self._send_json(500, {"error": "YouTube search failed", "detail": str(e)})

        return self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in ("/login", "/api/login"):
            return self._send_json(404, {"error": "Not found"})

        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return self._send_json(400, {"error": "Invalid JSON"})

        email = str(body.get("email", "")).strip().lower()
        password = str(body.get("password", ""))
        if not email or not password:
            return self._send_json(400, {"error": "Email and password required"})

        req_email = os.getenv("chxfirebase@gmail.com", "").strip().lower()
        req_pass = os.getenv("CHXARYAN", "")
        if req_email and req_pass and (email != req_email or password != req_pass):
            return self._send_json(401, {"error": "Invalid credentials"})

        token = secrets.token_urlsafe(24)
        TOKENS.add(token)
        return self._send_json(200, {"ok": True, "token": token, "user": {"email": email}})
        
