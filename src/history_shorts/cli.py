from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .images import fetch_image
from .script import generate_script
from .tts import synth_scene
from .video import build_ass, concat, render_scene
from .youtube import (
    LEDGER,
    authorize,
    load_ledger,
    next_topic,
    pending_videos,
    refresh_stats,
    save_ledger,
    slugify,
    upload_video,
)

COMMANDS = {"make", "yt-auth", "upload", "stats", "next-topic"}


def make_video(topic: str, out_root: Path, max_scenes: int | None, voice: str | None, demo: bool = False) -> Path:
    print(f"[1/4] Writing script for: {topic}", flush=True)
    script = generate_script(topic, max_scenes=max_scenes, demo=demo)
    work = out_root / slugify(script.title)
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
        fetch_image(scene.image_query, image, fallbacks=[script.topic, script.title])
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


def cmd_upload(args: argparse.Namespace) -> int:
    ledger = load_ledger()
    out_root = Path(args.out)
    if args.slug:
        works = [out_root / args.slug]
        if not works[0].is_dir():
            raise RuntimeError(f"{works[0]} not found")
    else:
        works = pending_videos(out_root, ledger)
    if not works:
        print("Nothing to upload.")
        return 0
    for work in works:
        record = upload_video(work, privacy=args.privacy, dry_run=args.dry_run)
        if record:
            ledger[work.name] = record
            save_ledger(ledger)
            print(f"uploaded {work.name}: {record['url']}")
    if not args.dry_run:
        print(f"Ledger: {LEDGER} (commit it so CI never double-posts)")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in COMMANDS and argv[0] not in ("-h", "--help"):
        argv = ["make", *argv]

    parser = argparse.ArgumentParser(prog="history-shorts", description="Generate and post short-form history videos.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_make = sub.add_parser("make", help="Generate a video (default when a topic is given)")
    p_make.add_argument("topic", help="Historical topic, e.g. 'The fall of the Berlin Wall'")
    p_make.add_argument("--out", default="output", help="Output root directory")
    p_make.add_argument("--scenes", type=int, default=None, help="Max number of scenes")
    p_make.add_argument("--voice", default=None, help="edge-tts voice name")
    p_make.add_argument("--demo", action="store_true", help="Use a built-in sample script (no API call)")

    p_auth = sub.add_parser("yt-auth", help="One-time YouTube OAuth; prints secrets for GitHub Actions")
    p_auth.add_argument("client_secret", nargs="?", default="client_secret.json", help="OAuth client JSON from Google Cloud")

    p_upload = sub.add_parser("upload", help="Upload rendered videos to YouTube (skips already-posted)")
    p_upload.add_argument("slug", nargs="?", default=None, help="Specific output folder; default: all pending")
    p_upload.add_argument("--out", default="output", help="Output root directory")
    p_upload.add_argument("--privacy", choices=["public", "unlisted", "private"], default="public")
    p_upload.add_argument("--dry-run", action="store_true", help="Show metadata without uploading")

    sub.add_parser("stats", help="Fetch view/like counts for posted videos into state/stats.json")

    p_next = sub.add_parser("next-topic", help="Print the next unposted topic from topics.txt")
    p_next.add_argument("--topics", default="topics.txt", help="Topic queue file")

    args = parser.parse_args(argv)
    try:
        if args.command == "make":
            make_video(args.topic, Path(args.out), args.scenes, args.voice, demo=args.demo)
        elif args.command == "yt-auth":
            authorize(Path(args.client_secret))
        elif args.command == "upload":
            return cmd_upload(args)
        elif args.command == "stats":
            refresh_stats()
        elif args.command == "next-topic":
            print(next_topic(Path(args.topics), load_ledger()))
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())