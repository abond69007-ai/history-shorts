from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

import requests

from .config import settings

SYSTEM = (
    "You are a writer of viral short-form history videos (YouTube Shorts / TikTok). "
    "You write punchy, accurate, engaging narration for a vertical video of about 45-60 seconds. "
    "Open with a strong hook. Keep each scene to 1-2 sentences. "
    "You always respond with valid JSON only, no markdown fences."
)

SCHEMA_HINT = """{
  "title": "short catchy title",
  "topic": "the historical topic",
  "scenes": [
    {
      "narration": "spoken words for this scene",
      "caption": "short on-screen text (<= 8 words)",
      "image_query": "2-4 simple words naming the historical person, place, event, or object; no years or dates"
    }
  ]
}"""


@dataclass
class Scene:
    narration: str
    caption: str
    image_query: str


@dataclass
class Script:
    title: str
    topic: str
    scenes: list[Scene]


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found in model response")
    return json.loads(text[start : end + 1])


def _prompt(topic: str, n: int) -> str:
    return (
        f"Create a short-form history video about: {topic}.\n"
        f"Use exactly {min(n, 5)} scenes.\n"
        "Rules:\n"
        "- Each scene's narration MUST be 25-35 words (2 sentences). Total 120-160 words.\n"
        "- Each caption MUST be 3-8 words, dramatic, no single-word captions.\n"
        "- Scene 1 must be a hook that creates curiosity.\n"
        "- Include specific dates, names, and numbers.\n"
        "- image_query must be 1-4 simple concrete words for Wikimedia Commons (person, place, event, or object); never include years, dates, or full sentences.\n\n"
        "Example of ONE good scene:\n"
        '{"narration": "On September 2nd, 1666, a spark from Thomas Farriner\'s bakery on Pudding Lane '
        'ignited a city built of wood and pitch. Within hours, London skyline was a wall of flame.", '
        '"caption": "A spark ignites London", "image_query": "Great Fire of London"}\n\n'
        f"Respond with JSON only, matching this shape:\n{SCHEMA_HINT}"
    )


def _anthropic(prompt: str) -> str:
    if not settings.api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Add it to .env")
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": settings.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": settings.model,
            "max_tokens": 2000,
            "system": SYSTEM,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=120,
    )
    if r.status_code != 200:
        try:
            msg = r.json()["error"]["message"]
        except Exception:
            msg = r.text[:300]
        raise RuntimeError(f"Anthropic API error ({r.status_code}): {msg}")
    return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")


def _openai_compat(prompt: str) -> str:
    base = os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "local-model")
    headers = {"content-type": "application/json"}
    key = os.environ.get("OPENAI_API_KEY", "")
    if key:
        headers["authorization"] = f"Bearer {key}"
    r = requests.post(
        f"{base}/chat/completions",
        headers=headers,
        json={
            "model": model,
            "max_tokens": 2000,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=1800,
    )
    if r.status_code != 200:
        raise RuntimeError(f"OpenAI-compatible API error ({r.status_code}): {r.text[:300]}")
    return r.json()["choices"][0]["message"]["content"]


DEMO = Script(
    title="The Rosetta Stone",
    topic="The Rosetta Stone",
    scenes=[
        Scene(
            narration="In 1799, soldiers digging a fort in Egypt stumbled into a wall that would rewrite history.",
            caption="Egypt, 1799",
            image_query="Rosetta Stone",
        ),
        Scene(
            narration="The slab carried the same decree in three scripts: hieroglyphs, Demotic, and ancient Greek.",
            caption="Three scripts, one message",
            image_query="Rosetta Stone hieroglyphs",
        ),
        Scene(
            narration="Scholars could read Greek, so the stone became a key. In 1822, Champollion finally cracked the hieroglyphs.",
            caption="Champollion cracks the code",
            image_query="Jean-Francois Champollion",
        ),
        Scene(
            narration="Overnight, three thousand years of silent Egyptian history could speak again.",
            caption="History speaks again",
            image_query="Ancient Egypt temple",
        ),
    ],
)


def generate_script(topic: str, max_scenes: int | None = None, demo: bool = False) -> Script:
    if demo:
        return DEMO
    n = max_scenes or settings.max_scenes
    prompt = _prompt(topic, n)
    backend = os.environ.get("SCRIPT_BACKEND", "anthropic").lower()
    text = _openai_compat(prompt) if backend == "openai" else _anthropic(prompt)
    data = _extract_json(text)
    scenes = [
        Scene(
            narration=s["narration"].strip(),
            caption=s.get("caption", "").strip(),
            image_query=s.get("image_query", topic).strip(),
        )
        for s in data["scenes"]
    ]
    words = sum(len(s.narration.split()) for s in scenes)
    if words < 90:
        print(f"warning: script is short ({words} words); a larger model may improve quality", flush=True)
    return Script(title=data.get("title", topic), topic=topic, scenes=scenes)