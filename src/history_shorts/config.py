from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT / ".env")


@dataclass
class Settings:
    api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))
    model: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"))
    voice: str = field(default_factory=lambda: os.environ.get("TTS_VOICE", "en-US-GuyNeural"))
    width: int = 1080
    height: int = 1920
    fps: int = 30
    max_scenes: int = 6


settings = Settings()