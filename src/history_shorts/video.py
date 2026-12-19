from __future__ import annotations

import math
import subprocess
from pathlib import Path

import imageio_ffmpeg

from .config import settings


def ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{proc.stderr[-2000:]}")


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(caption: str, duration: float, path: Path) -> Path:
    text = caption.replace("\n", " ").strip() or " "
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {settings.width}
PlayResY: {settings.height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,58,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,150,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,{_ass_time(0)},{_ass_time(duration)},Cap,,0,0,0,,{text}
"""
    path.write_text(header, encoding="utf-8")
    return path


def render_scene(image: Path, audio: Path, ass: Path, duration: float, out: Path) -> Path:
    w, h, fps = settings.width, settings.height, settings.fps
    vf = (
        f"scale={int(w*1.5)}:{int(h*1.5)}:force_original_aspect_ratio=increase,"
        f"crop={int(w*1.5)}:{int(h*1.5)},"
        f"zoompan=z='min(zoom+0.0006,1.18)':x='iw/2-(iw/zoom)/2':y='ih/2-(ih/zoom)/2':"
        f"d=1:s={w}x{h}:fps={fps},"
        f"subtitles={ass.as_posix()},"
        f"format=yuv420p"
    )
    cmd = [
        ffmpeg(), "-y",
        "-loop", "1", "-framerate", str(fps), "-i", str(image),
        "-i", str(audio),
        "-vf", vf,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
        "-shortest",
        str(out),
    ]
    _run(cmd)
    return out


def concat(scenes: list[Path], out: Path) -> Path:
    listing = out.parent / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in scenes), encoding="utf-8")
    cmd = [ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(out)]
    _run(cmd)
    return out