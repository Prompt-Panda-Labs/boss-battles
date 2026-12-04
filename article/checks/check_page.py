"""Open the built page in a real browser, desktop and phone width, and check what a reader would hit.

Checks: every image loads; every video loads its metadata and poster; the four fonts are in use; nothing is wider
than a phone screen; local links and downloads exist. Saves full-page screenshots to checks/shots/.
Exit code 1 if anything fails.

Usage: py checks/check_page.py [dist/offline/index.html]
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent.parent
SHOTS = HERE / "checks" / "shots"
WIDTHS = {"desktop": (1280, 900), "phone": (390, 844)}
FAMILIES = ("Space Grotesk", "Inter", "JetBrains Mono", "Fraunces")

PROBE = """async () => {
  await document.fonts.ready;
  const vids = [...document.querySelectorAll('video')];
  await Promise.all(vids.map(v => v.readyState >= 1 ? 0 : new Promise(r => {
    v.addEventListener('loadedmetadata', r, {once: true}); v.addEventListener('error', r, {once: true});
    v.load(); setTimeout(r, 15000); })));
  const posters = await Promise.all(vids.map(v => new Promise(r => { const i = new Image();
    i.onload = () => r(i.naturalWidth > 0); i.onerror = () => r(false); i.src = v.poster; })));
  for (const img of document.querySelectorAll('img')) { img.loading = 'eager'; }
  await Promise.all([...document.images].map(i => i.complete ? 0 : new Promise(r => { i.onload = i.onerror = r; })));
  return {
    images: [...document.images].map(i => ({src: i.getAttribute('src'), ok: i.naturalWidth > 0})),
    videos: vids.map((v, n) => ({src: v.getAttribute('src'), duration: v.duration, ok: v.readyState >= 1 && v.duration > 0,
                                 poster: posters[n]})),
    fonts: [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/"/g, '')),
    scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth,
    wide: [...document.querySelectorAll('article *')].filter(e => e.getBoundingClientRect().right > window.innerWidth + 1
           && !e.closest('.ppbb-scroll')).slice(0, 5).map(e => e.tagName + '.' + e.className),
    links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
  };
}"""


def main(argv: list[str]) -> int:
    from playwright.sync_api import sync_playwright

    page_path = Path(argv[0]) if argv else HERE / "dist" / "offline" / "index.html"
    SHOTS.mkdir(parents=True, exist_ok=True)
    fails: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name, (w, h) in WIDTHS.items():
            page = browser.new_page(viewport={"width": w, "height": h})
            page.goto(page_path.as_uri())
            res = page.evaluate(PROBE)
            page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)
            height = page.evaluate("document.documentElement.scrollHeight")
            print(f"{name}: {w}px wide, page {height}px tall, screenshot {SHOTS / f'{name}.png'}")
            fails += [f"{name}: image failed to load: {i['src']}" for i in res["images"] if not i["ok"]]
            fails += [f"{name}: video failed to load: {v['src']}" for v in res["videos"] if not v["ok"]]
            fails += [f"{name}: poster failed to load for {v['src']}" for v in res["videos"] if not v["poster"]]
            missing = [f for f in FAMILIES if f not in res["fonts"]]
            fails += [f"{name}: font not loaded: {f}" for f in missing]
            if res["scrollWidth"] > res["innerWidth"]:
                fails.append(f"{name}: page scrolls sideways ({res['scrollWidth']}px > {res['innerWidth']}px): {res['wide']}")
            if name == "desktop":
                print("  videos: " + ", ".join(f"{v['src']} {v['duration']:.0f}s" for v in res["videos"]))
                print(f"  images: {len(res['images'])}, fonts loaded: {sorted(set(res['fonts']))}")
                for href in res["links"]:
                    if urlparse(href).scheme in ("http", "https", "mailto") or href.startswith("#"):
                        continue
                    if not (page_path.parent / unquote(href)).exists():
                        fails.append(f"broken local link: {href}")
            page.close()
        browser.close()
    for f in fails:
        print("FAIL", f)
    print("page checks pass" if not fails else f"{len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
