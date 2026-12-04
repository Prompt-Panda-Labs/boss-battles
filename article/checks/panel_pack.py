"""Make a reader pack for one round of the simulated reader panel: what a phone reader would see, in order.

Writes to <out>/:
  phone-NN.png   the built page at 390px wide, one screen per image, top to bottom (small overlap)
  video-N.png    four frames from each demo video, tiled 2x2
  video-N.txt    the words in each demo video, from its transcript
  article.txt    the article as plain text (checks/to_text.py)

Usage: py checks/panel_pack.py <out> [dist/offline/index.html]
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent / "repo" if (HERE.parent / "repo").is_dir() else HERE.parent  # beside the repo, or inside it
W, H, STEP = 390, 844, 780


def screens(page_path: Path, out: Path) -> int:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1.5)
        page.goto(page_path.as_uri())
        page.evaluate("document.fonts.ready")
        page.evaluate("for (const i of document.images) i.loading = 'eager'")
        page.wait_for_timeout(800)
        height = page.evaluate("document.documentElement.scrollHeight")
        n = 0
        for n, y in enumerate(range(0, height, STEP), 1):
            page.evaluate(f"window.scrollTo(0, {y})")
            page.wait_for_timeout(120)
            page.screenshot(path=str(out / f"phone-{n:02d}.png"))
        browser.close()
    return n


def video_strips(out: Path) -> None:
    for level in (1, 2, 3):
        mp4 = REPO / "video" / "out" / f"level-{level}.mp4"
        seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                        str(mp4)], capture_output=True, text=True, check=True).stdout)
        every = seconds / 4
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{every / 2:.1f}", "-i", str(mp4), "-vf",
                        f"fps=1/{every:.2f},scale=960:540,tile=2x2", "-frames:v", "1", str(out / f"video-{level}.png")],
                       check=True)
        turns = json.loads((REPO / "video" / "transcripts" / f"level-{level}.json").read_text(encoding="utf-8"))["turns"]
        lines = [f"Level {level} demo video, {int(seconds) // 60}:{int(seconds) % 60:02d} long. The words in it:", ""]
        lines += [f"{'YOU' if t['speaker'] == 'employee' else 'BOSS/COACH'}: {t['text']}" for t in turns if t["text"].strip()]
        (out / f"video-{level}.txt").write_text("\n\n".join(lines), encoding="utf-8")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("phone-*.png"):
        old.unlink()
    page_path = Path(argv[1]) if len(argv) > 1 else HERE / "dist" / "offline" / "index.html"
    n = screens(page_path, out)
    video_strips(out)
    text = subprocess.run(["py", str(HERE / "checks" / "to_text.py"), str(page_path)], capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout
    (out / "article.txt").write_text(text, encoding="utf-8")
    print(f"{n} phone screens, 3 video strips, article.txt ({len(text.split())} words) in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
