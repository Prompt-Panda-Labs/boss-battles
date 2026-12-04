"""Replay a real Boss Battles transcript as a 1080p chat video.

Nothing in the transcript is edited: each line appears exactly as it was typed or generated. Only the pacing is
chosen here (typing speed, how long each reply stays on screen), so the video can be read at normal speed. The side
panel lists the wiki pages the boss opened, in the order it opened them, which is the compiled wiki at work.

Usage (from the repo root):
    py video/render_chat.py video/transcripts/level-2.json --out video/out/level-2.mp4 --level "Level 2 · a raise"
    py video/render_chat.py video/transcripts/level-2.json --out video/out/level-2.mp4 --level "Level 2 · a raise" --poster-at 0.7
        (redraws only the poster, from 70% of the way through the video)

Needs Playwright with Chromium (py -m pip install playwright; py -m playwright install chromium) and ffmpeg on PATH.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

OUTSIDE = re.compile(r"^([A-Za-z]:|/|\[)")  # absolute paths, or a redaction marker
WHISPER = re.compile(r"^\s*\**Whisper:?\**:?\s*(?P<text>.+)$", re.IGNORECASE)


@dataclass(frozen=True)
class Pace:
    type_cps: float = 32.0      # employee typing speed, characters per second
    type_max_s: float = 2.4     # long lines type faster so none takes longer than this
    after_send_s: float = 0.5
    think_s: float = 0.7        # "boss is reading" pause before pages appear
    page_s: float = 0.3         # each wiki page joins the panel
    page_max_s: float = 2.4
    stream_wps: float = 45.0    # reply streams in at this many words per second
    read_wps: float = 4.5       # then stays on screen long enough to read at this pace
    max_hold_s: float = 30.0    # a very long reply (the debrief) scrolls at a skim; the article shows it as text
    min_hold_s: float = 1.5
    pan_over_words: int = 110   # longer replies (the debrief) scroll down while held


def split_whisper(text: str) -> tuple[str | None, str]:
    """Separate the coach's `Whisper:` line (live whispers mode) from what the boss says. Both kept verbatim."""
    whispers, rest = [], []
    for line in text.splitlines():
        match = WHISPER.match(line)
        if match:
            whispers.append(match["text"].strip())
        else:
            rest.append(line)
    return (" ".join(whispers) or None), "\n".join(rest).strip()


def _frames(seconds: float, fps: int) -> int:
    return max(1, round(seconds * fps))


def build_timeline(turns: list[dict], fps: int = 30, pace: Pace = Pace(),
                   end_card_s: float = 0) -> list[tuple[dict, int]]:
    """The video as a list of (screen state, number of frames to show it), with an optional end card."""
    timeline: list[tuple[dict, int]] = []
    now, pan = 0, 0.0
    messages: list[dict] = []
    trail: list[dict] = []

    def show(n: int, **extra) -> None:
        state = {"messages": [dict(m) for m in messages], "trail": [dict(p) for p in trail], "now": now,
                 "typing": "", "thinking": False, "pan": pan, "endcard": False}
        state.update(extra)
        timeline.append((state, n))

    for now, turn in enumerate(turns):
        text = turn["text"]
        if turn["speaker"] == "employee":
            cps = max(pace.type_cps, len(text) / pace.type_max_s)
            steps = _frames(len(text) / cps, fps)
            for step in range(1, steps + 1):
                show(1, typing=text[: round(len(text) * step / steps)])
            messages.append({"who": "you", "text": text})
            pan = 0.0
            show(_frames(pace.after_send_s, fps))
        else:
            whisper, text = split_whisper(text)
            words = text.split()
            pages = [path for path in (turn.get("read") or []) + (turn.get("ran") or [])  # pages, then calculators
                     if not OUTSIDE.match(path)]  # an attempt outside the skill folder never reached its files
            show(_frames(pace.think_s, fps), thinking=True)
            each = min(pace.page_s, pace.page_max_s / len(pages)) if pages else 0
            for path in pages:
                trail.append({"path": path, "turn": now})
                show(_frames(each, fps))
            pan = 0.0
            messages.append({"who": "boss", "text": ""} | ({"whisper": whisper} if whisper else {}))
            ends = [m.end() for m in re.finditer(r"\S+", text)] or [0]
            steps = min(len(ends), _frames(len(ends) / pace.stream_wps, fps))
            for step in range(1, steps + 1):
                messages[-1]["text"] = text[: ends[round(len(ends) * step / steps) - 1]]
                show(1)
            messages[-1]["text"] = text
            reading = (len(words) + len((whisper or "").split())) / pace.read_wps
            hold = _frames(min(pace.max_hold_s, max(pace.min_hold_s, reading)), fps)
            if len(words) <= pace.pan_over_words:
                show(hold)
                continue
            lead = hold // 4  # read the top first, then scroll steadily to the bottom
            show(lead)
            for step in range(1, hold - lead + 1):
                pan = round(step / (hold - lead), 4)
                show(1)
    if end_card_s:
        show(_frames(end_card_s, fps), endcard=True)
    return timeline


def render_frames(timeline: list[tuple[dict, int]], draw: Callable[[dict], bytes],
                  write: Callable[[bytes], object]) -> int:
    """Draw each distinct screen once (a browser screenshot is the slow part) and write it once per frame."""
    last_key, image, total = None, b"", 0
    for state, count in timeline:
        key = json.dumps(state, sort_keys=True)
        if key != last_key:
            image, last_key = draw(state), key
        for _ in range(count):
            write(image)
        total += count
    return total


def state_at(timeline: list[tuple[dict, int]], fraction: float) -> dict:
    """The screen showing at a point of the video, given as a fraction of its length (for the poster)."""
    target = fraction * sum(n for _, n in timeline)
    seen = 0
    for state, count in timeline:
        seen += count
        if seen > target:
            return state
    return timeline[-1][0]


HERE = Path(__file__).resolve().parent


def render_video(transcript: Path, out: Path, level: str, fps: int = 30, pace: Pace = Pace(),
                 end_image: Path | None = None, end_caption: str = "", end_card_s: float = 7,
                 keep_turns: int | None = None) -> int:
    """Draw the transcript in chat.html with Chromium and encode it with ffmpeg. Returns the frame count."""
    from playwright.sync_api import sync_playwright  # only needed here; the timing code has no dependencies

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not on PATH; install it (e.g. winget install Gyan.FFmpeg) and retry")
    convo = json.loads(transcript.read_text(encoding="utf-8-sig"))
    turns = convo["turns"][:keep_turns] if keep_turns else convo["turns"]  # a replay may stop early, never skip
    timeline = build_timeline(turns, fps=fps, pace=pace, end_card_s=end_card_s if end_image else 0)
    out.parent.mkdir(parents=True, exist_ok=True)
    encode = [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png", "-i", "-",
              "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
              str(out)]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page.goto((HERE / "chat.html").as_uri())
        page.evaluate("document.fonts.ready")
        page.evaluate("s => window.setup(s)", {"level": level, "model": convo.get("model", ""),
                                               "endImage": end_image.resolve().as_uri() if end_image else "",
                                               "endCaption": end_caption})

        def draw(state: dict) -> bytes:
            page.evaluate("s => window.render(s)", state)
            return page.screenshot(type="png")

        proc = subprocess.Popen(encode, stdin=subprocess.PIPE)
        try:
            total = render_frames(timeline, draw, proc.stdin.write)
        finally:
            proc.stdin.close()
            code = proc.wait()
        page.screenshot(path=str(out.with_suffix(".jpg")), type="jpeg", quality=90)  # poster: the final screen
        browser.close()
    if code != 0:
        raise RuntimeError(f"ffmpeg exited with {code}; {out} is incomplete")
    return total


def draw_poster(transcript: Path, out: Path, level: str, at: float, keep_turns: int | None = None) -> None:
    from playwright.sync_api import sync_playwright

    convo = json.loads(transcript.read_text(encoding="utf-8-sig"))
    turns = convo["turns"][:keep_turns] if keep_turns else convo["turns"]
    state = state_at(build_timeline(turns), at)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page.goto((HERE / "chat.html").as_uri())
        page.evaluate("document.fonts.ready")
        page.evaluate("s => window.setup(s)", {"level": level, "model": convo.get("model", "")})
        page.evaluate("s => window.render(s)", state)
        page.screenshot(path=str(out), type="jpeg", quality=90)
        browser.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("transcript", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--level", required=True, help='shown in the top bar, e.g. "Level 2 · a raise"')
    parser.add_argument("--read-wps", type=float, default=Pace.read_wps, help="reading pace, words per second")
    parser.add_argument("--end-image", type=Path, help="a screenshot to hold at the end, e.g. the dashboard")
    parser.add_argument("--end-caption", default="")
    parser.add_argument("--keep-turns", type=int, help="replay only the first N turns (say so in the caption)")
    parser.add_argument("--poster-at", type=float, help="only redraw the poster, at this fraction of the video")
    args = parser.parse_args(argv)
    if args.poster_at is not None:
        draw_poster(args.transcript, args.out.with_suffix(".jpg"), args.level, args.poster_at, args.keep_turns)
        print(f"wrote {args.out.with_suffix('.jpg')}")
        return 0
    frames = render_video(args.transcript, args.out, args.level, pace=Pace(read_wps=args.read_wps),
                          end_image=args.end_image, end_caption=args.end_caption, keep_turns=args.keep_turns)
    print(f"wrote {args.out}: {frames} frames, {frames / 30:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
