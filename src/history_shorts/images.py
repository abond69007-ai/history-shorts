from __future__ import annotations

import io
import re
import time
import urllib.parse
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from .config import settings

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "HistoryShorts/0.1 (educational history short-video generator)"}

_STOPWORDS = {
    "the", "a", "an", "of", "in", "on", "at", "to", "and", "or", "for",
    "during", "from", "by", "with", "its", "his", "her", "their", "this",
}
_YEAR = re.compile(r"\b(?:1\d{3}|20\d{2})\b")


def _retry_delay(response: requests.Response, attempt: int) -> float:
    value = response.headers.get("Retry-After")
    if value:
        try:
            return min(max(float(value), 1.0), 20.0)
        except ValueError:
            pass
    return min(2.0 ** attempt, 10.0)


def _get_json(url: str, params: dict, attempts: int = 4) -> dict | None:
    for attempt in range(attempts):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            if r.status_code == 429 or r.status_code >= 500:
                delay = _retry_delay(r, attempt)
                print(f"      image API busy ({r.status_code}); retrying in {delay:.0f}s", flush=True)
                time.sleep(delay)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt == attempts - 1:
                print(f"      image API failed: {exc}", flush=True)
                return None
            time.sleep(min(2.0 ** attempt, 8.0))
    return None


def _clean_variant(text: str) -> str:
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text)
    text = _YEAR.sub(" ", text)
    text = re.sub(r"[^\w\s'-]", " ", text)
    tokens = [t.strip("'-") for t in text.split()]
    tokens = [t for t in tokens if t]
    while tokens and tokens[0].lower() in _STOPWORDS:
        tokens.pop(0)
    while tokens and tokens[-1].lower() in _STOPWORDS:
        tokens.pop()
    return " ".join(tokens)


def _query_variants(query: str, fallbacks: list[str] | None = None) -> list[str]:
    variants: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        value = " ".join(value.split()).strip(" .,:;-'\"")
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            variants.append(value)

    for raw in [query, *(fallbacks or [])]:
        if not raw:
            continue
        add(raw)
        cleaned = _clean_variant(raw)
        add(cleaned)
        words = [w for w in cleaned.split() if w.lower() not in _STOPWORDS]
        add(" ".join(words))
        if len(words) > 2:
            add(" ".join(words[-2:]))
        if len(words) > 3:
            add(" ".join(words[-3:]))
    return variants[:8]


def _commons_candidates(query: str) -> list[list[str]]:
    data = _get_json(COMMONS_API, {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,
        "gsrlimit": 8,
        "prop": "imageinfo",
        "iiprop": "url|mime|size",
        "iiurlwidth": 1400,
        "format": "json",
    })
    if not data:
        return []
    pages = (data.get("query") or {}).get("pages") or {}
    ordered = sorted(pages.values(), key=lambda p: p.get("index", 9999))
    candidates: list[list[str]] = []
    for page in ordered:
        for info in page.get("imageinfo", []):
            if info.get("mime") not in ("image/jpeg", "image/png"):
                continue
            urls: list[str] = []
            title = str(page.get("title", ""))
            if title.startswith("File:"):
                filename = title[5:]
                urls.append(
                    "https://commons.wikimedia.org/w/thumb.php?f="
                    + urllib.parse.quote(filename)
                    + "&w=1400"
                )
            for url in (info.get("url"), info.get("thumburl")):
                if url and url not in urls:
                    urls.append(url)
            if urls:
                candidates.append(urls)
            break
    return candidates


def _wikipedia_candidates(query: str) -> list[str]:
    data = _get_json(WIKIPEDIA_API, {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 0,
        "gsrlimit": 1,
        "prop": "pageimages",
        "piprop": "thumbnail|original|name",
        "pithumbsize": 1400,
        "format": "json",
    })
    if not data:
        return []
    pages = (data.get("query") or {}).get("pages") or {}
    urls: list[str] = []
    for page in pages.values():
        filename = page.get("pageimage")
        if filename:
            urls.append(
                "https://commons.wikimedia.org/w/thumb.php?f="
                + urllib.parse.quote(str(filename))
                + "&w=1400"
            )
        thumb = (page.get("thumbnail") or {}).get("source")
        original = (page.get("original") or {}).get("source")
        for url in (original, thumb):
            if url and url not in urls:
                urls.append(url)
    return urls


def _download_image(url_groups: list[list[str]], out: Path) -> bool:
    rate_retries = 1
    for urls in url_groups:
        for url in urls:
            tried = 0
            while tried < 2:
                tried += 1
                try:
                    r = requests.get(url, headers=HEADERS, timeout=60)
                    if r.status_code == 429 or r.status_code >= 500:
                        if rate_retries > 0:
                            rate_retries -= 1
                            delay = _retry_delay(r, 0)
                            print(f"      image download busy ({r.status_code}); retrying in {delay:.0f}s", flush=True)
                            time.sleep(delay)
                            tried -= 1
                            continue
                        return False
                    r.raise_for_status()
                    img = Image.open(io.BytesIO(r.content)).convert("RGB")
                    if img.width < 200 or img.height < 150:
                        break
                    img.save(out, "PNG")
                    return True
                except requests.RequestException:
                    if tried < 2:
                        time.sleep(1.0)
                        continue
                    break
                except Exception:
                    break
    return False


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


def fetch_image(query: str, out: Path, fallbacks: list[str] | None = None) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    variants = _query_variants(query, fallbacks)
    for variant in variants:
        groups = _commons_candidates(variant)
        if groups and _download_image(groups[:4], out):
            print(f"      image found: {variant!r}", flush=True)
            return out
    for variant in variants[:3]:
        urls = _wikipedia_candidates(variant)
        if urls and _download_image([urls], out):
            print(f"      image found via Wikipedia: {variant!r}", flush=True)
            return out
    print(f"      WARNING: no image found for {query!r}; using text fallback card", flush=True)
    return _gradient_card(query, out)
