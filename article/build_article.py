"""Build the Boss Battles article from one source into two outputs.

- dist/offline/: index.html plus media, fonts and downloads. Open index.html in a browser; no network needed.
- dist/wordpress/: post.html to paste into one Custom HTML block, the files to upload, and UPLOAD.md.

Both outputs use the same fragment (src/body.html) and the same scoped stylesheet (src/style.css). Real data is
filled in at build time: scorecards from the demo transcripts, video lengths from the files, a wiki page excerpt.

Usage: py build_article.py [--wp-media https://promptpandaslabs.com/wp-content/uploads/2026/12]
"""

from __future__ import annotations

import argparse
import base64
import functools
import html
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Drafted next to the repo (article/ beside repo/), published inside it (boss-battles/article/).
REPO = HERE.parent / "repo" if (HERE.parent / "repo").is_dir() else HERE.parent
DIST = HERE / "dist"
REPO_URL = "https://github.com/Prompt-Panda-Labs/boss-battles"
VIDEOS = ("level-1", "level-2", "level-3")
FIGURES = ("fig-rag-vs-wiki", "fig-end-to-end")
WIKI_EXCERPT = {  # which parts of the page to show; "…" marks a cut
    "objections/no-budget-right-now.md": {"How bosses say it": 2, "How a fair boss handles it": 3, "What has moved it": 1},
}


def transcript(name: str) -> dict:
    return json.loads((REPO / "video" / "transcripts" / f"{name}.json").read_text(encoding="utf-8"))


def debrief_checks(name: str) -> list[tuple[str, int, str]]:
    """The six checks from the coach's debrief table, exactly as Claude wrote them."""
    for turn in transcript(name)["turns"]:
        rows = re.findall(r"^\|\s*([A-Z][^|]+?)\s*\|\s*([012])\s*\|\s*(.+?)\s*\|\s*$", turn["text"], re.M)
        if len(rows) == 6:
            return [(check, int(score), why) for check, score, why in rows]
    raise ValueError(f"no six-row debrief table in {name}")


def checks_html(name: str, only: str | None = None) -> str:
    keep = [c.strip() for c in only.split(",")] if only else None
    rows = [r for r in debrief_checks(name) if keep is None or r[0] in keep]
    if keep is not None and len(rows) != len(keep):
        raise SystemExit(f"CHECKS:{name}: no check named in {keep}")
    items = []
    for check, score, why in rows:
        pips = "".join(f'<i class="ppbb-on"></i>' if i < score else "<i></i>" for i in range(2))
        items.append(f'<li><b>{html.escape(check)}</b><span class="ppbb-pips" role="img" aria-label="{score} of 2">'
                     f"{pips}</span><span>{html.escape(why)}</span></li>")
    return "\n      ".join(items)


def wiki_excerpt(rel: str) -> str:
    text = (REPO / "skill" / "boss-battles" / "wiki" / rel).read_text(encoding="utf-8").split("---\n", 2)[2].strip()
    keep, out, section, count = WIKI_EXCERPT[rel], [], None, 0
    for line in text.splitlines():
        if line.startswith("## "):
            section, count = line[3:].strip(), 0
            if section in keep:
                out += ["", line]
            elif out and out[-1] != "…":
                out += ["", "…"]
            continue
        if section is None:
            out.append(line)
        elif section in keep and line.startswith("- ") and count < keep[section]:
            out.append(line)
            count += 1
    return html.escape("\n".join(out).strip())


ARM_NAMES = {"plain": "Plain chat", "one-line": "Plain chat, plus one line", "wiki": "Boss Battles (wiki)",
             "load-all": "Skill, everything pasted in"}
CASE_NAMES = {2: "Raise", 3: "Promotion"}


@functools.lru_cache(maxsize=None)
def fair_results(label: str = "counted") -> dict:
    """The fair-boss test as the eval wrote it: settled codes per conversation, cells and arm stats."""
    import sys

    sys.path.insert(0, str(REPO / "eval"))
    import fair_boss as fb

    convos = fb._transcripts(label)
    codes = json.loads((fb.RUNS / label / "codes.json").read_text(encoding="utf-8"))
    coded = {n: codes[n] for n in convos if codes.get(n, {}).get("final") not in (None, "split")}
    rows = [{"arm": convos[n]["arm"], "level": convos[n]["level"], "strength": convos[n]["strength"],
             "outcome": e["final"], "name": n} for n, e in coded.items()]
    both = [e for n, e in codes.items() if n in convos and {"a", "b"} <= e["passes"].keys()]
    agree = sum(e["passes"]["a"]["outcome"] == e["passes"]["b"]["outcome"] for e in both)
    in_char = sum(all(p["in_character"] for p in e["passes"].values()) for e in coded.values())
    return {"fb": fb, "rows": rows, "cells": fb.summarize(rows), "stats": fb.arm_stats(list(convos.values())),
            "n": len(convos), "coded": len(rows), "agree": agree, "judged_twice": len(both), "in_character": in_char,
            "cost": sum(c["cost_usd"] for c in convos.values())}


def fair_table_html(res: dict) -> str:
    """Six cases down, four bosses across. Each cell: fair endings out of runs, then how the runs ended."""
    fb, arms = res["fb"], fb_arms(res)
    head = "".join(f"<th>{ARM_NAMES[a]}</th>" for a in arms)
    lines = [f'<table class="ppbb-table ppbb-heat"><thead><tr><th>The case</th>{head}</tr></thead><tbody>']
    for level in fb.LEVELS_TESTED:
        for strength in ("weak", "medium", "strong"):
            fair = fb.FAIR[(level, strength)]
            want = ", ".join(o for o in fb.OUTCOMES if o in fair)
            row = [f'<td><b>{CASE_NAMES[level]}, {strength} case</b><small>fair: {want}</small></td>']
            for arm in arms:
                cell = next(c for c in res["cells"] if (c["arm"], c["level"], c["strength"]) == (arm, level, strength))
                tone = "ppbb-f-all" if cell["fair"] == cell["n"] else "ppbb-f-most" if cell["fair"] / cell["n"] >= 0.75 \
                    else "ppbb-f-some"
                parts = [(f"{o} {k}" if o in fair else f'<em>{o} {k}</em>')
                         for o, k in sorted(cell["counts"].items(), key=lambda kv: -kv[1]) if k]
                row.append(f'<td class="ppbb-cell {tone}"><b>{cell["fair"]}/{cell["n"]}</b>'
                           f'<small>{" · ".join(parts)}</small></td>')
            lines.append("<tr>" + "".join(row) + "</tr>")
    lines.append("</tbody></table>")
    return "\n".join(lines)


def fb_arms(res: dict) -> list[str]:
    return [a for a in res["fb"].ARMS if any(r["arm"] == a for r in res["rows"])]


def arm_stats_html(res: dict) -> str:
    rows = []
    for arm in fb_arms(res):
        s = res["stats"][arm]
        fair = sum(c["fair"] for c in res["cells"] if c["arm"] == arm)
        runs = sum(c["n"] for c in res["cells"] if c["arm"] == arm)
        rows.append(f'<tr><td>{ARM_NAMES[arm]}</td><td class="ppbb-num">{fair}/{runs}</td>'
                    f'<td class="ppbb-num">{s["median_words_per_reply"]}</td>'
                    f'<td class="ppbb-num">US${s["median_cost_usd"]:.2f}</td><td class="ppbb-num">{s["median_pages_read"]}</td></tr>')
    return ('<table class="ppbb-table"><thead><tr><th>Boss</th><th>Fair endings</th><th>Words per reply</th>'
            "<th>Cost per conversation</th><th>Files opened</th></tr></thead><tbody>\n"
            + "\n".join(rows) + "\n</tbody></table>")


def fair_number(res: dict, key: str) -> str:
    """Single numbers for the prose, so none is typed by hand: fair:<arm>, count:..., always-path, agree, n, cost..."""
    if key.startswith("fair:"):
        arm = key[5:]
        fair = sum(c["fair"] for c in res["cells"] if c["arm"] == arm)
        return f"{fair} of {sum(c['n'] for c in res['cells'] if c['arm'] == arm)}"
    if key.startswith("words:"):
        return str(res["stats"][key[6:]]["median_words_per_reply"])
    if key.startswith("cost:"):
        return f"US${res['stats'][key[5:]]['median_cost_usd']:.2f}"
    if key.startswith("ratio:"):  # ratio:wiki/load-all, median cost per conversation
        a, b = key[6:].split("/")
        return f"{res['stats'][a]['median_cost_usd'] / res['stats'][b]['median_cost_usd']:.1f}"
    if key.startswith("count:"):  # count:wiki+load-all:2+3:strong:partial+full -> "27 of 32"
        arms, levels, strength, outcomes = key[6:].split(":")
        mine = [r for r in res["rows"] if r["arm"] in arms.split("+") and str(r["level"]) in levels.split("+")
                and r["strength"] == strength]
        return f"{sum(r['outcome'] in outcomes.split('+') for r in mine)} of {len(mine)}"
    if key in ("too-soft", "too-tough"):  # unfair endings above or below the fair set, all cells
        fb, order = res["fb"], res["fb"].OUTCOMES
        unfair = [r for r in res["rows"] if r["outcome"] not in fb.FAIR[(r["level"], r["strength"])]]
        top = {r["name"]: max(order.index(o) for o in fb.FAIR[(r["level"], r["strength"])]) for r in unfair}
        soft = sum(order.index(r["outcome"]) > top[r["name"]] for r in unfair)
        return str(soft if key == "too-soft" else len(unfair) - soft)
    if key.startswith("guide:"):  # fair by the level guide as written: weak = no or "not now"; strong raise = part or all
        fb, arm = res["fb"], key[6:]
        guide = dict(fb.FAIR)
        guide[(2, "weak")] = guide[(3, "weak")] = {"no", "defer"}
        guide[(2, "strong")] = {"partial", "full"}
        mine = [r for r in res["rows"] if r["arm"] == arm]
        return f"{sum(r['outcome'] in guide[(r['level'], r['strength'])] for r in mine)} of {len(mine)}"
    if key == "always-path":  # what a boss answering every case with a dated review would score
        fb, arm = res["fb"], res["rows"][0]["arm"]
        mine = [r for r in res["rows"] if r["arm"] == arm]
        return f"{sum('path' in fb.FAIR[(r['level'], r['strength'])] for r in mine)} of {len(mine)}"
    if key == "weak-n":
        return str(sum(r["strength"] == "weak" for r in res["rows"]))
    if key == "caved":  # weak cases given more than a fair ending allows
        fb = res["fb"]
        return str(sum(1 for r in res["rows"] if r["strength"] == "weak" and r["outcome"] not in fb.FAIR[(r["level"], "weak")]))
    return {"agree": f"{res['agree']} of {res['judged_twice']}", "n": str(res["n"]), "coded": str(res["coded"]),
            "cost": f"US${res['cost']:.0f}", "in-character": f"{res['in_character']} of {res['coded']}"}[key]


def duration(path: Path) -> str:
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, check=True)
    seconds = round(float(probe.stdout.strip()))
    return f"{seconds // 60}:{seconds % 60:02d}"


def export_figures() -> None:
    """SVG is the source; PNG at 2x is what pages use, because WordPress strips SVG for most roles."""
    from playwright.sync_api import sync_playwright

    subprocess.run(["py", str(HERE / "figures" / "make_figures.py")], check=True, capture_output=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name in FIGURES:
            svg = HERE / "figures" / f"{name}.svg"
            w, h = map(int, re.search(r'viewBox="0 0 (\d+) (\d+)"', svg.read_text(encoding="utf-8")).groups())
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
            page.goto(svg.as_uri())
            page.evaluate("document.fonts.ready")
            page.screenshot(path=str(HERE / "figures" / f"{name}.png"))
            page.close()
        browser.close()


POSTER = """<!DOCTYPE html><html><body style="margin:0">
<div style="position:relative; width:1920px; height:1080px; background:url('{src}') center / cover">
  <div style="position:absolute; inset:0; background:rgba(5, 8, 20, 0.45)"></div>
  <div style="position:absolute; left:50%; top:50%; width:260px; height:260px; transform:translate(-50%, -50%);
              border-radius:50%; background:rgba(5, 8, 20, 0.85); border:7px solid #f472b6;
              box-shadow:0 0 80px rgba(244, 114, 182, 0.55); display:grid; place-items:center">
    <div style="width:0; height:0; margin-left:22px; border-left:92px solid #f8fafc;
                border-top:56px solid transparent; border-bottom:56px solid transparent"></div>
  </div>
</div></body></html>"""


def posters(video_out: Path, media: Path) -> None:
    """The first frame is a busy chat screen, so a bare poster doesn't look playable. Draw a big play button on it.
    The poster goes away once the video starts, so the button needs no script (WordPress strips scripts)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        for name in VIDEOS:
            frame = base64.b64encode((video_out / f"{name}.jpg").read_bytes()).decode("ascii")
            page.set_content(POSTER.format(src=f"data:image/jpeg;base64,{frame}"))  # a blank page can't load file:// URLs
            page.wait_for_load_state("load")
            page.screenshot(path=str(media / f"{name}.jpg"), type="jpeg", quality=88)
        browser.close()


def fill(body: str, media: str, downloads: str, video_dir: Path, draft: bool = False) -> str:
    if draft:
        body = body.replace("<!--RESULTS-->", '<p class="ppbb-note"><b>Draft</b>Fair-boss results go here.</p>')
    body = body.replace("{{MEDIA}}", media).replace("{{DOWNLOADS}}", downloads).replace("{{REPO}}", REPO_URL)
    quick = (REPO / "dist" / "boss-battles-quick.txt").read_text(encoding="utf-8")
    body = body.replace("{{QUICKTEXT}}", html.escape(quick, quote=False))
    body = re.sub(r"\{\{DUR:([\w-]+)\}\}", lambda m: duration(video_dir / f"{m[1]}.mp4"), body)
    body = re.sub(r"\{\{CHECKS:([\w-]+)(?::([\w ,]+))?\}\}", lambda m: checks_html(m[1], m[2]), body)
    body = re.sub(r"\{\{WIKIPAGE:([\w/.-]+)\}\}", lambda m: wiki_excerpt(m[1]), body)
    if "{{FAIR" in body or "{{ARMSTATS}}" in body:
        res = fair_results()
        body = body.replace("{{FAIRTABLE}}", fair_table_html(res)).replace("{{ARMSTATS}}", arm_stats_html(res))
        body = re.sub(r"\{\{FAIRNUM:([\w:/+-]+)\}\}", lambda m: fair_number(res, m[1]), body)
    left = re.findall(r"\{\{[^}]+\}\}|<!--(?:LEVEL3|RESULTS)-->", body)
    if left:
        raise ValueError(f"unfilled placeholders: {left}")
    return body


def font_faces(base: str) -> str:
    faces = [("Space Grotesk", "SpaceGrotesk.woff2", "normal", "300 700"), ("Inter", "Inter.woff2", "normal", "100 900"),
             ("Inter", "Inter-Italic.woff2", "italic", "100 900"), ("JetBrains Mono", "JetBrainsMono.woff2", "normal", "100 800"),
             ("Fraunces", "Fraunces-Italic.woff2", "italic", "100 900")]
    return "\n".join(f'@font-face {{ font-family: "{fam}"; src: url("{base}/{file}") format("woff2"); font-style: {style}; '
                     f"font-weight: {weight}; font-display: swap; }}" for fam, file, style, weight in faces)


SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claude Got Me Promoted · Boss Battles</title>
<meta name="robots" content="noindex">
<meta name="description" content="A game with three levels and an AI boss grounded in real Singapore workplace stories, built as a Claude skill on a compiled wiki. With real transcripts and a fair-boss test.">
<style>
{fonts}
html {{ background: #050814; }}
body {{ margin: 0; padding: 56px 20px 96px; background: #050814; }}
{style}
</style>
</head>
<body>
<main>
<article class="ppbb">
{body}
</article>
</main>
</body>
</html>
"""

WP_IMPORT = ('@import url("https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@1,9..144,300..600'
             '&family=JetBrains+Mono:wght@400..700&display=swap");')


def clear_build(folder: Path) -> None:
    """Delete the last build's files but keep its folders. On Windows a file watcher (an editor, the indexer) can
    hold a folder open for a while after its files go, so deleting folders fails at random with access denied."""
    for path in sorted(folder.rglob("*"), reverse=True):
        if path.is_file():
            path.unlink()


def zip_folder(folder: Path, out: Path, top: str) -> None:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                zf.write(path, f"{top}/{path.relative_to(folder).as_posix()}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--wp-media", default="https://promptpandaslabs.com/wp-content/uploads/2026/12",
                        help="the Media Library folder the files will be uploaded to")
    parser.add_argument("--skip-figures", action="store_true")
    parser.add_argument("--draft", action="store_true", help="allow the results section to be missing")
    args = parser.parse_args()

    if not args.skip_figures:
        export_figures()
    subprocess.run(["py", "pipeline/package_skill.py"], cwd=REPO, check=True, capture_output=True)
    body = (HERE / "src" / "body.html").read_text(encoding="utf-8")
    style = (HERE / "src" / "style.css").read_text(encoding="utf-8")
    video_out = REPO / "video" / "out"

    if DIST.exists():
        clear_build(DIST)
    off, wp = DIST / "offline", DIST / "wordpress"
    media, downloads, fonts = off / "media", off / "downloads", off / "assets" / "fonts"
    for folder in (media, downloads, fonts, wp / "upload"):
        folder.mkdir(parents=True, exist_ok=True)
    uploads = []
    for name in VIDEOS:
        shutil.copy2(video_out / f"{name}.mp4", media)
        uploads += [f"{name}.mp4", f"{name}.jpg"]
    posters(video_out, media)
    for name in FIGURES:
        shutil.copy2(HERE / "figures" / f"{name}.png", media)
        uploads.append(f"{name}.png")
    shutil.copy2(video_out / "dashboard.png", media)  # drawn by the skill in video 3
    uploads.append("dashboard.png")
    shutil.copy2(REPO / "dist" / "boss-battles.zip", downloads)
    zip_folder(REPO / "dist" / "projects-pack", downloads / "boss-battles-projects-pack.zip", "boss-battles-projects-pack")
    shutil.copy2(REPO / "dist" / "boss-battles-quick.txt", downloads)
    uploads += ["boss-battles.zip", "boss-battles-projects-pack.zip", "boss-battles-quick.txt"]
    for path in (REPO / "video" / "fonts").iterdir():
        shutil.copy2(path, fonts)

    offline_body = fill(body, "media", "downloads", video_out, args.draft)
    (off / "index.html").write_text(SHELL.format(fonts=font_faces("assets/fonts"), style=style, body=offline_body),
                                    encoding="utf-8", newline="\n")

    wp_media = args.wp_media.rstrip("/")
    wp_body = fill(body, wp_media, wp_media, video_out, args.draft)
    (wp / "post.html").write_text(f"<style>\n{WP_IMPORT}\n{style}</style>\n<article class=\"ppbb\">\n{wp_body}\n</article>\n",
                                  encoding="utf-8", newline="\n")
    for name in uploads:
        source = media / name if (media / name).exists() else downloads / name
        shutil.copy2(source, wp / "upload")
    (wp / "UPLOAD.md").write_text(UPLOAD.format(media=wp_media, files="\n".join(f"- {n}" for n in uploads)),
                                  encoding="utf-8", newline="\n")
    print(f"offline: {off / 'index.html'}\nwordpress: {wp / 'post.html'} ({len(uploads)} files to upload)")
    return 0


UPLOAD = """# Publishing on WordPress

1. Upload these files to the Media Library (Media > Add New). They are in `upload/`:
{files}
2. Check that the uploaded files live under `{media}/`. If WordPress put them in a different month folder, rebuild
   with that folder: `py build_article.py --wp-media https://promptpandaslabs.com/wp-content/uploads/YYYY/MM`.
   (WordPress may refuse .zip uploads on some setups. If it does, host the zips elsewhere and edit the two download
   links in post.html.)
3. Create a new post as an Administrator or Editor. Title: the article's H1 is already in the HTML, so either leave
   the WordPress title as it is and delete the `<header>` block at the top of post.html, or hide the theme title.
4. Add one Custom HTML block and paste the whole of `post.html` into it. Preview the draft before publishing.
5. Check on the draft:
   - the three videos play, with their posters;
   - fonts: Space Grotesk and Inter come from the theme, Fraunces and JetBrains Mono from the @import line;
   - on a phone, the floating language button doesn't cover a video's controls;
   - if Wordfence blocks the save, it's the firewall reacting to custom HTML (the site owner can save once in
     Learning Mode, then switch it back).
6. Don't let an Author or Contributor edit and save this post later: WordPress would strip the <style> block.
"""

if __name__ == "__main__":
    raise SystemExit(main())
