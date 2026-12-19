from __future__ import annotations

import io
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from .config import settings

API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "history-shorts/0.1 (educational video generator)"}


def _search_commons(query: str) -> str | None:
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,
        "gsrlimit": 8,
        "prop": "imageinfo",
        "iiprop": "url|mime",
        "iiurlwidth": 1400,
        "format": "json",
    }
    r = requests.get(API, params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    for page in pages.values():
        for info in page.get("imageinfo", []):
            mime = info.get("mime", "")
            if mime in ("image/jpeg", "image/png"):
                url = info.get("thumburl") or info.get("url")
                if url:
                    return url
    return None


def _gradient_card(text: str, out: Path) -> Path:
    w, h = settings.width, settings.height
    top = (24, 28, 48)
    bottom = (90, 40, 60)
    strip = Image.new("RGB", (1, h))
    sp = strip.load()
    for y in range(h):
        t = y / h
        sp[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    img = strip.resize((w, h))
    draw = ImageDraw.Draw(img)
    font = _font(64)
    lines = _wrap(text, 22)
    total_h = len(lines) * 80
    y = (h - total_h) // 2
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        draw.text(((w - tw) // 2, y), line, font=font, fill=(240, 240, 240))
        y += 80
    img.save(out, "PNG")
    return out


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except Exception:
        return ImageFont.load_default()


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for word in words:
        if len(cur) + len(word) + 1 <= width:
            cur = (cur + " " + word).strip()
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [text]


def fetch_image(query: str, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        url = _search_commons(query)
        if url:
            r = requests.get(url, headers=HEADERS, timeout=60)
            r.raise_for_status()
            img = Image.open(io.BytesIO(r.content)).convert("RGB")
            img.save(out, "PNG")
            return out
    except Exception:
        pass
    return _gradient_card(query, out)