"""Shorten the still stretches in the rendered demo videos, so they keep moving.

render_chat.py holds each boss reply on screen long enough to read every word at 4.5 words a second, which left
about two thirds of each video as a still frame. This keeps every frame where something changes and cuts each still
stretch down: the first BASE_S seconds stay, plus SHARE of the rest, up to MAX_S. Only repeated frames are dropped,
so no word or movement is lost; a longer reply still gets a longer pause than a short one.

The untouched renders are kept in video/out/untrimmed/ and are always the input, so running this twice gives the
same result. Delete a file there only if you re-render that video.

Usage (from the repo root):
    py video/tighten.py [level-1 level-2 level-3]

Needs ffmpeg and ffprobe on PATH.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
KEEP = OUT / "untrimmed"
VIDEOS = ("level-1", "level-2", "level-3")

DETECT_S = 1.5     # a still stretch shorter than this is left alone
NOISE = 0.0005     # how different two frames may be and still count as the same (compression noise)
BASE_S = 2.0       # every pause keeps at least this long
SHARE = 0.2        # plus this share of the rest of the pause
MAX_S = 5.0        # but never more than this


def keep_seconds(still: float) -> float:
    """How much of a still stretch to keep."""
    if still <= BASE_S:
        return still
    return min(MAX_S, BASE_S + SHARE * (still - BASE_S))


def cut_plan(stills: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The time ranges to drop: the tail of each still stretch, after the part that's kept."""
    cuts = []
    for start, end in stills:
        keep_until = start + keep_seconds(end - start)
        if end - keep_until > 0.05:
            cuts.append((round(keep_until, 3), round(end, 3)))
    return cuts


def parse_stills(log: str, duration: float) -> list[tuple[float, float]]:
    """Read ffmpeg's freezedetect log. A still stretch that runs to the end has no freeze_end."""
    stills, start = [], None
    for key, value in re.findall(r"lavfi\.freezedetect\.freeze_(start|end): ([0-9.]+)", log):
        if key == "start":
            start = float(value)
        elif start is not None:
            stills.append((start, float(value)))
            start = None
    if start is not None:
        stills.append((start, duration))
    return stills


def duration_of(path: Path) -> float:
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, check=True)
    return float(probe.stdout.strip())


def find_stills(path: Path) -> list[tuple[float, float]]:
    run = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf", f"freezedetect=n={NOISE}:d={DETECT_S}",
                          "-map", "0:v", "-f", "null", "-"], capture_output=True, text=True, check=True)
    return parse_stills(run.stderr, duration_of(path))


def tighten(source: Path, out: Path) -> tuple[float, float]:
    """Write the tightened video. Returns the durations before and after, in seconds."""
    cuts = cut_plan(find_stills(source))
    drop = "+".join(f"between(t,{a},{b})" for a, b in cuts) or "0"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source),
                    "-vf", f"select='not({drop})',setpts=N/FRAME_RATE/TB", "-r", "30",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    "-an", str(out)], check=True)
    return duration_of(source), duration_of(out)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", default=list(VIDEOS))
    args = parser.parse_args(argv)
    KEEP.mkdir(parents=True, exist_ok=True)
    for name in args.names:
        source, out = KEEP / f"{name}.mp4", OUT / f"{name}.mp4"
        if not source.exists():  # first run: keep the untouched render before writing over it
            shutil.copy2(out, source)
            print(f"kept the untouched render in {source}")
        before, after = tighten(source, out)
        print(f"{name}: {before:.0f}s -> {after:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
