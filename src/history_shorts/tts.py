from __future__ import annotations

import asyncio
from pathlib import Path

import edge_tts
from mutagen.mp3 import MP3

from .config import settings


async def _synthesize(text: str, out: Path, voice: str) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(out))


def synth_scene(text: str, out: Path, voice: str | None = None) -> float:
    out.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(_synthesize(text, out, voice or settings.voice))
    return float(MP3(str(out)).info.length)