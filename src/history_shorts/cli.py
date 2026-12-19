from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .images import fetch_image
from .script import generate_script
from .tts import synth_scene
from .video import build_ass, concat, render_scene


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "video"


def make_video(topic: str, out_root: Path, max_scenes: int | None, voice: str | None, demo: bool = False) -> Path:
    print(f"[1/4] Writing script for: {topic}", flush=True)
    script = generate_script(topic, max_scenes=max_scenes, demo=demo)
    work = out_root / _slug(script.title)
    work.mkdir(parents=True, exist_ok=True)
    (work / "script.json").write_text(
        json.dumps(
            {
                "title": script.title,
                "topic": script.topic,
                "scenes": [vars(s) for s in script.scenes],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"      {len(script.scenes)} scenes -> {work}", flush=True)

    print("[2/4] Narration + images", flush=True)
    segments = []
    for i, scene in enumerate(script.scenes, start=1):
        audio = work / f"audio_{i:02d}.mp3"
        image = work / f"image_{i:02d}.png"
        ass = work / f"cap_{i:02d}.ass"
        seg = work / f"seg_{i:02d}.mp4"
        dur = synth_scene(scene.narration, audio, voice=voice)
        fetch_image(scene.image_query, image)
        build_ass(scene.caption, dur, ass)
        print(f"      scene {i}: {dur:.1f}s  '{scene.caption}'", flush=True)
        render_scene(image, audio, ass, dur, seg)
        segments.append(seg)

    print("[3/4] Assembling", flush=True)
    final = work / "final.mp4"
    concat(segments, final)

    print("[4/4] Done", flush=True)
    print(f"      {final}", flush=True)
    return final


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="history-shorts", description="Generate short-form history videos.")
    parser.add_argument("topic", help="Historical topic, e.g. 'The fall of the Berlin Wall'")
    parser.add_argument("--out", default="output", help="Output root directory")
    parser.add_argument("--scenes", type=int, default=None, help="Max number of scenes")
    parser.add_argument("--voice", default=None, help="edge-tts voice name")
    parser.add_argument("--demo", action="store_true", help="Use a built-in sample script (no API call)")
    args = parser.parse_args(argv)
    try:
        make_video(args.topic, Path(args.out), args.scenes, args.voice, demo=args.demo)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())