from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
TOKEN_FILE = Path(".youtube-token.json")
STATE_DIR = Path("state")
LEDGER = STATE_DIR / "uploads.json"
STATS_HISTORY = STATE_DIR / "stats.json"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "video"


def load_ledger() -> dict:
    if LEDGER.exists():
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    return {}


def save_ledger(ledger: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    refresh = os.environ.get("YOUTUBE_REFRESH_TOKEN")
    client_id = os.environ.get("YOUTUBE_CLIENT_ID")
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
    if refresh and client_id and client_secret:
        creds = Credentials(
            token=None,
            refresh_token=refresh,
            client_id=client_id,
            client_secret=client_secret,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=SCOPES,
        )
    elif TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    else:
        raise RuntimeError(
            "No YouTube credentials. Run `history-shorts yt-auth client_secret.json` once, "
            "or set YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN."
        )
    if not creds.valid:
        creds.refresh(Request())
    return creds


def _service():
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=_credentials(), cache_discovery=False)


def authorize(client_secret: Path) -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not client_secret.exists():
        raise RuntimeError(
            f"{client_secret} not found. Download the OAuth client JSON (Desktop app) "
            "from Google Cloud Console -> APIs & Services -> Credentials."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), SCOPES)
    creds = flow.run_local_server(port=0)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    print(f"Saved {TOKEN_FILE} (git-ignored). For GitHub Actions, add repository secrets:")
    print(f"  YOUTUBE_CLIENT_ID     = {creds.client_id}")
    print(f"  YOUTUBE_CLIENT_SECRET = {creds.client_secret}")
    print(f"  YOUTUBE_REFRESH_TOKEN = {creds.refresh_token}")


def build_metadata(work: Path) -> tuple[str, str, list[str], str]:
    data = json.loads((work / "script.json").read_text(encoding="utf-8"))
    title = (data.get("title") or work.name.replace("-", " ").title()).strip()
    topic = (data.get("topic") or title).strip()
    scenes = data.get("scenes", [])
    narration = "\n\n".join(s.get("narration", "").strip() for s in scenes if s.get("narration"))
    description = (
        f"{topic}\n\n{narration}\n\n"
        "Images: Wikimedia Commons (public domain).\n"
        "#shorts #history"
    )
    tags = ["history", "history shorts", "historical facts", "shorts", topic]
    return title[:100], description[:5000], tags, topic


def upload_video(work: Path, privacy: str = "public", dry_run: bool = False) -> dict | None:
    final = work / "final.mp4"
    if not final.exists():
        raise RuntimeError(f"{final} not found")
    title, description, tags, topic = build_metadata(work)
    if dry_run:
        print(f"[dry-run] {work.name}")
        print(f"  title:   {title}")
        print(f"  privacy: {privacy}")
        print(f"  tags:    {', '.join(tags)}")
        print(f"  description:\n{description[:300]}...")
        return None

    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    youtube = _service()
    body = {
        "snippet": {"title": title, "description": description, "tags": tags, "categoryId": "27"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(final), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    try:
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"      uploading {int(status.progress() * 100)}%", flush=True)
    except HttpError as exc:
        raise RuntimeError(f"YouTube upload failed ({exc.resp.status}): {exc}") from exc
    video_id = response["id"]
    return {
        "video_id": video_id,
        "url": f"https://youtube.com/shorts/{video_id}",
        "title": title,
        "topic": topic,
        "privacy": privacy,
        "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def pending_videos(out_root: Path, ledger: dict) -> list[Path]:
    if not out_root.exists():
        return []
    return sorted(
        d
        for d in out_root.iterdir()
        if d.is_dir() and (d / "final.mp4").exists() and d.name not in ledger
    )


def refresh_stats() -> None:
    ledger = load_ledger()
    if not ledger:
        print("No uploads recorded yet.")
        return
    youtube = _service()
    ids = [rec["video_id"] for rec in ledger.values()]
    stats: dict = {}
    for i in range(0, len(ids), 50):
        resp = youtube.videos().list(part="snippet,statistics", id=",".join(ids[i : i + 50])).execute()
        for item in resp.get("items", []):
            s = item.get("statistics", {})
            stats[item["id"]] = {
                "title": item.get("snippet", {}).get("title", ""),
                "views": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)),
                "comments": int(s.get("commentCount", 0)),
            }
    entry = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "videos": stats}
    history = json.loads(STATS_HISTORY.read_text(encoding="utf-8")) if STATS_HISTORY.exists() else []
    history.append(entry)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATS_HISTORY.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
    print(f"{'views':>10} {'likes':>7}  title")
    for s in sorted(stats.values(), key=lambda v: v["views"], reverse=True):
        print(f"{s['views']:>10} {s['likes']:>7}  {s['title']}")
    print(f"History appended to {STATS_HISTORY}")


def next_topic(topics_file: Path, ledger: dict) -> str:
    if not topics_file.exists():
        raise RuntimeError(f"{topics_file} not found; add one topic per line")
    used = set(ledger) | {slugify(rec["topic"]) for rec in ledger.values() if rec.get("topic")}
    for line in topics_file.read_text(encoding="utf-8").splitlines():
        topic = line.strip()
        if not topic or topic.startswith("#"):
            continue
        if slugify(topic) not in used:
            return topic
    raise RuntimeError("topics.txt is exhausted; add more topics")