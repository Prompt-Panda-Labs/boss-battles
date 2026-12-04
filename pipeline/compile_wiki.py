"""Step 3 of the pipeline: compile the story cards into the linked markdown wiki the boss reads.

This is the "LLM wiki" pattern: instead of searching raw stories at practice time, Claude reads them all once,
here, and writes a small set of linked pages (levels, objections, moves). The boss then follows links from
wiki/index.md. Numbers are never left to the model: fact pages are computed by the same calculators the skill
ships, and every page's metadata comes from a plan this script checks before any page is written.

Usage (from the repo root):
    py pipeline/compile_wiki.py --stories pipeline/stories --out skill/boss-battles/wiki
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skill" / "boss-battles" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import leave_days  # noqa: E402
import pay_gap  # noqa: E402


SPEND: list[float] = []  # notional US$ per live call, reported at the end of a run


def claude_command() -> str:
    """The claude executable. On Windows npm installs a .cmd shim, which mangles multi-line arguments, so use the
    native exe the shim points to when it is there."""
    found = shutil.which("claude")
    if found and found.lower().endswith(".cmd"):
        exe = Path(found).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if exe.exists():
            return str(exe)
    return found or "claude"


def ask_claude(prompt: str, schema: dict, system: str, cache_dir: Path, model: str | None = None,
               runner=subprocess.run, salt: str = "") -> dict:
    """One headless Claude Code call with no tools, returning its JSON-schema output.

    The prompt goes through stdin (it is bigger than a Windows command line allows). Answers are cached by a
    hash of everything sent, so re-running the pipeline costs nothing unless an input changed.
    """
    cmd = [claude_command(), "-p", "--output-format", "json", "--tools", "", "--no-session-persistence",
           "--setting-sources", "project", "--safe-mode", "--system-prompt", system, "--json-schema", json.dumps(schema)]
    if model:
        cmd += ["--model", model]
    parts = [cmd[1:], prompt] + ([salt] if salt else [])  # a salt asks again independently; no salt keeps old keys
    key = hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:16]
    cached = cache_dir / f"{key}.json"
    if cached.exists():
        print(f"  claude: cached answer {cached.name}", file=sys.stderr)
        return json.loads(cached.read_text(encoding="utf-8"))["structured_output"]
    done = runner(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=1800)
    try:
        reply = json.loads(done.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"claude returned no JSON (exit {done.returncode}): {done.stderr[-500:]}") from exc
    SPEND.append(float(reply.get("total_cost_usd") or 0))
    if done.returncode != 0 or reply.get("is_error") or reply.get("structured_output") is None:
        raise RuntimeError(f"claude call failed (exit {done.returncode}): {str(reply.get('result'))[:500]}")
    print(f"  claude: live call, notional US${SPEND[-1]:.2f}", file=sys.stderr)
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = cached.with_suffix(".tmp")
    tmp.write_text(json.dumps(reply, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, cached)
    return reply["structured_output"]


def read_page(text: str) -> tuple[dict, str]:
    """Split a markdown page into its frontmatter (flat key: value) and body."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return {}, text
    head, _, body = text[4:].partition("\n---\n")
    front = {}
    for line in head.splitlines():
        key, sep, value = line.partition(": ")
        if sep:
            front[key.strip()] = value.strip()
    return front, body.lstrip("\n")


def load_stories(folder: Path) -> list[dict]:
    """Every story file in the folder (files starting with _ are reports, not stories), sorted by id."""
    stories = []
    for path in sorted(folder.glob("*.md")):
        if path.name.startswith("_"):
            continue
        front, body = read_page(path.read_text(encoding="utf-8-sig"))
        stories.append({**front, "body": body})
    return stories


SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def check_plan(plan: dict, stories: list[dict]) -> list[str]:
    """Problems with the model's outline; an empty list means pages can be written from it."""
    by_id = {s["id"]: s for s in stories}
    problems, seen = [], set()
    for kind in ("objections", "moves"):
        for entry in plan.get(kind, []):
            slug = entry["slug"]
            if not SLUG.match(slug):
                problems.append(f"{kind}: slug {slug!r} must be lower-case words joined by hyphens")
            if slug in seen:
                problems.append(f"{kind}: duplicate slug {slug}")
            seen.add(slug)
            cited = entry.get("stories", [])
            if not cited:
                problems.append(f"{kind}: {slug} cites no stories")
            for sid in cited:
                if sid not in by_id:
                    problems.append(f"{kind}: {slug} cites unknown story {sid}")
            known = [by_id[s] for s in cited if s in by_id]
            if known and all(s.get("sponsored") == "yes" for s in known):
                problems.append(f"{kind}: {slug} rests only on sponsored stories")
    for level in plan.get("levels", []):
        for slug in level.get("objections", []) + level.get("moves", []):
            if slug not in seen:
                problems.append(f"levels: level {level['level']} links {slug}, which the plan doesn't define")
    return problems


def _page(front: dict, body: str) -> str:
    lines = ["---"] + [f"{k}: {v}" for k, v in front.items()] + ["---", "", body.strip(), ""]
    return "\n".join(lines)


def _leave_page() -> str:
    months = "\n".join(
        f"| {p['completed_months']} | {'yes' if p['can_apply'] else 'no'} | {p['days_earned_so_far']} |"
        for p in (leave_days.leave_position(m) for m in range(0, 12))
    )
    years = "\n".join(f"| {y}{'+' if y == 8 else ''} | {leave_days.statutory_days(y)} |" for y in range(1, 9))
    source = leave_days.leave_position(0)["source"]
    body = f"""# Annual leave: what the law gives a new hire

Legal minimums under Singapore's Employment Act. Contracts often give more; the law never gives less.

## First year, month by month

| Completed months | Can apply? | Days earned so far |
|---|---|---|
{months}

First-year leave is pro-rated: completed months / 12 x 7 days, rounded half up. No leave can be claimed before
3 completed months.

## After the first year

| Year of service | Days a year |
|---|---|
{years}

## What the law does and doesn't settle

- It sets how many days. It does not set which dates: those are agreed with the employer, so *not that week*
  can be a fair answer.
- *No leave at all* after 3 months is not a fair answer: the days are the employee's.

Source: Ministry of Manpower, [annual leave eligibility and entitlement]({source}). Computed by
`scripts/leave_days.py`; run it with `--months N` for any other case.
"""
    front = {"type": "fact", "title": "Annual leave entitlement (Singapore)", "levels": "1",
             "summary": "Statutory leave by completed month and year of service, from MOM rules", "source": source}
    return _page(front, body)


def _money(x: float) -> str:
    return f"S${x:,.0f}"


def _pay_page() -> str:
    data = pay_gap.load_data()
    start_year = 2023
    start = pay_gap.series(data, "ges_overall_median_monthly_sgd")[start_year]
    reviews = len(range(start_year + 1, max(pay_gap.series(data, "cpi_all_items_2024_base")) + 1))
    rows, first = [], None
    for pct in (0, 1, 2, 3, 4, 5):
        r = pay_gap.compare(start, start_year, raises_pct=[pct] * reviews, data=data)
        first = first or r
        gap = r["gap_monthly_sgd"]
        where = "level" if gap == 0 else f"{_money(abs(gap))} ({abs(r['gap_pct']):g}%) {'ahead' if gap > 0 else 'behind'}"
        rows.append(f"| {pct}% | {_money(r['your_pay_now'])} | {where} |")
    typical = pay_gap.compare(start, start_year, data=data)
    now, grad = first["in_dollars_of"], first["latest_fresh_grad_median"]
    caveats = "\n".join(f"- {c}" for c in typical["caveats"])
    body = f"""# Pay after three years vs a fresh graduate's start

Someone who started in {start_year} on that year's median fresh-graduate pay ({_money(start)} a month), after
{reviews} annual raises, compared with the latest fresh-graduate median ({grad['year']}: {_money(grad['nominal'])},
which is {_money(grad['in_today_dollars'])} in {now} dollars). All figures in {now} dollars, adjusted with
Singapore's consumer price index.

| Raise each year | Your pay now ({now} S$) | vs a fresh graduate's start |
|---|---|---|
{chr(10).join(rows)}

On typical Singapore raises ({typical['your_pay_now_basis'].split('(')[1].rstrip(')')}), pay would be
{_money(typical['your_pay_now'])}: {_money(typical['gap_monthly_sgd'])} ({typical['gap_pct']:g}%) ahead. So *a fresh
grad earns what I earn* is true for someone on about 2% a year; on typical raises they would be about
{typical['gap_pct']:.0f}% ahead. Both are medians: fields and companies vary far more than these gaps.

Caveats:
{caveats}

Sources: SingStat consumer price index (table M213801); Graduate Employment Survey medians; employer salary
budget surveys. Computed by `scripts/pay_gap.py`; run it with your own numbers.
"""
    front = {"type": "fact", "title": "Pay vs a fresh graduate's start (Singapore)", "levels": "2",
             "summary": "Three years of raises at 0-5% compared with the latest fresh-grad median, in today's dollars",
             "source": "SingStat M213801; MOE Graduate Employment Survey; employer salary budget surveys"}
    return _page(front, body)


def fact_pages() -> dict[str, str]:
    """Fact pages, computed from the calculators the skill ships (never written by the model)."""
    return {"facts/leave-entitlement.md": _leave_page(), "facts/pay-vs-fresh-grad.md": _pay_page()}


LEVEL_TITLES = {1: "Level 1: annual leave as a new hire", 2: "Level 2: a raise after three years",
                3: "Level 3: a promotion after five years"}
KIND_DIR = {"objections": "objections", "moves": "moves"}


def assemble(plan: dict, bodies: dict[str, str], stories: list[dict]) -> dict[str, str]:
    """Every wiki page as path -> markdown: metadata from the checked plan, bodies from the model."""
    pages: dict[str, str] = {}
    used_in: dict[str, list[tuple[str, str]]] = {}
    summaries: list[tuple[str, str, str, str]] = []  # (section, path, title, summary)
    for level in plan.get("levels", []):
        n = level["level"]
        path = f"levels/level-{n}.md"
        front = {"type": "level", "title": LEVEL_TITLES[n], "level": n, "summary": level["summary"],
                 "objections": ", ".join(level.get("objections", [])), "moves": ", ".join(level.get("moves", []))}
        pages[path] = _page(front, bodies[path])
        summaries.append(("Levels", path, LEVEL_TITLES[n], level["summary"]))
    for kind, section in (("objections", "Objections bosses raise"), ("moves", "Moves that work")):
        for entry in plan.get(kind, []):
            path = f"{KIND_DIR[kind]}/{entry['slug']}.md"
            front = {"type": kind[:-1], "title": entry["title"], "levels": ", ".join(str(x) for x in entry["levels"]),
                     "summary": entry["summary"], "stories": ", ".join(entry["stories"])}
            pages[path] = _page(front, bodies[path])
            summaries.append((section, path, entry["title"], entry["summary"]))
            for sid in entry["stories"]:
                used_in.setdefault(sid, []).append((entry["title"], f"../{path}"))
    for path, text in fact_pages().items():
        front, _ = read_page(text)
        pages[path] = text
        summaries.append(("Facts", path, front["title"], front["summary"]))
    for story in stories:
        front = {k: v for k, v in story.items() if k != "body"}
        body = story["body"].rstrip()
        if story["id"] in used_in:
            body += "\n\n## Used in\n\n" + "\n".join(f"- [{t}]({link})" for t, link in used_in[story["id"]])
        path = f"stories/{story['id']}.md"
        pages[path] = _page(front, body)
        what = f"Level {story.get('levels', story.get('level'))}, {story.get('country', '')}, outcome: {story.get('outcome', '')}"
        if story.get("sponsored") == "yes":
            what += " (sponsored)"
        summaries.append(("Stories", path, story["title"], what))
    pages["index.md"] = _index(summaries, len(stories))
    return pages


def _index(summaries: list[tuple[str, str, str, str]], n_stories: int) -> str:
    lines = ["# Boss Battles wiki", "",
             f"Compiled from {n_stories} real workplace stories (paraphrased, each linked to its source) and Singapore",
             "facts computed by the skill's calculators. Start at your level's page and follow its links; open a",
             "story when you need a real example.", ""]
    for section in ("Levels", "Objections bosses raise", "Moves that work", "Facts", "Stories"):
        rows = [s for s in summaries if s[0] == section]
        if rows:
            lines += [f"## {section}", ""] + [f"- [{title}]({path}): {summary}" for _, path, title, summary in rows] + [""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------------------------
# Prompts. The model plans and writes prose; the script owns paths, metadata, numbers and the checks.

REFERENCES = SCRIPTS.parent / "references"

SYSTEM = """You compile a small markdown wiki for Boss Battles, a practice game in which an AI plays a fair boss in
Singapore and a coach scores the player. Three levels: (1) a new hire asking for annual leave, (2) a raise after
three years, (3) a promotion after five years. The AI boss and coach read this wiki during practice, so every page
must be practical: what real bosses say, what is usually behind it, what a fair boss needs before saying yes, and
what has actually worked.

Rules:
- Use only the stories and guides you are given. Never invent a story, a number, a law or an outcome.
- Paraphrase. Quote at most once per page: copy the words exactly from a story (its Quote field, or a phrase the
  story itself puts in quotation marks), at most 25 words, inside straight double quotes, followed by a link to that
  story. Use double quotation marks for nothing else; write example lines for the player in italics, unquoted.
- Most stories have no known outcome. Say so plainly; never imply something worked unless the story says it did.
- A sponsored story may illustrate a point but is never its only support; write "(sponsored)" when you cite one.
- A story whose "read" says "snippet only" was seen only as a search snippet. It is weak evidence: never call it
  the clearest or strongest example, and write "(from a snippet)" when you cite it.
- Singapore stories first. Label global stories (for example Ask a Manager) as from outside Singapore.
- American spelling, plain English, short sentences. Use only the headings in the template. No emoji.
- Links are relative markdown links using exactly the paths you are given. Link text is a story's title or a
  few words describing it, never its id."""

ENTRY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["slug", "title", "levels", "summary", "stories"],
                "properties": {"slug": {"type": "string"}, "title": {"type": "string"},
                               "levels": {"type": "array", "items": {"type": "integer", "enum": [1, 2, 3]}},
                               "summary": {"type": "string"}, "stories": {"type": "array", "items": {"type": "string"}}}}
PLAN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["objections", "moves", "levels", "unused"],
               "properties": {
                   "objections": {"type": "array", "items": ENTRY_SCHEMA},
                   "moves": {"type": "array", "items": ENTRY_SCHEMA},
                   "levels": {"type": "array", "items": {
                       "type": "object", "additionalProperties": False, "required": ["level", "summary", "objections", "moves"],
                       "properties": {"level": {"type": "integer", "enum": [1, 2, 3]}, "summary": {"type": "string"},
                                      "objections": {"type": "array", "items": {"type": "string"}},
                                      "moves": {"type": "array", "items": {"type": "string"}}}}},
                   "unused": {"type": "array", "items": {
                       "type": "object", "additionalProperties": False, "required": ["id", "reason"],
                       "properties": {"id": {"type": "string"}, "reason": {"type": "string"}}}}}}
PAGES_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["pages"],
                "properties": {"pages": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["path", "body"],
                    "properties": {"path": {"type": "string"}, "body": {"type": "string"}}}}}}

PLAN_TASK = """Task: plan the wiki

Read the guides and all {n} stories below, then plan the wiki.

- objections: 6 to 12 pages, one per distinct thing bosses say to stall or refuse (merge near-duplicates across
  levels). title: the objection as a boss would say it, under 8 words. summary: one line, under 20 words, on what it
  usually means. stories: 2 to 8 story ids that show it, strongest and Singapore first.
- moves: 5 to 10 pages, one per distinct thing an employee can do that a fair boss responds to (from the stories'
  "what worked" details and the level guide). title: an instruction under 7 words. summary: one line under 20 words.
  stories: 2 to 8 ids, preferring stories where it is known to have worked.
- levels: one entry for each of levels 1, 2 and 3: a one-line summary, and the slugs of the 3 to 7 objections and
  3 to 7 moves that matter most at that level.
- unused: every story id you cite nowhere, with a one-line reason. Aim to cite every useful story.
Slugs are lower-case words joined by hyphens, unique across objections and moves. Each page's levels are the
levels where it applies."""

REPAIR_PLAN_TASK = """Task: repair the plan

The plan below breaks these rules. Return the whole plan, corrected, changing nothing else.

Problems:
{problems}

Plan:
{plan}"""

TEMPLATES = {
    "objection": """# <title>

<Two sentences: what bosses mean by it and at which levels it comes up.>

## How bosses say it
<2 to 4 bullets, each a paraphrased variant from a story, with a link to the story.>

## What's usually behind it
<2 to 4 bullets: the real constraints the stories show, mapped to the boss types and hidden constraints in the
guide where they fit.>

## How a fair boss handles it
<Weak, medium and strong case: one bullet each, consistent with the level guide.>

## What has moved it
<Bullets linking move pages and stories. Say plainly if no story shows it being overcome.>

## Stories
<One bullet per story cited: link, then a few words on what happened and the outcome (or "outcome not reported").>""",
    "move": """# <title>

<One or two sentences: what the move is and when to use it.>

## What it sounds like
<2 or 3 example lines the player could say, in italics, unquoted, written by you and clearly examples.>

## Why it works
<Two to four sentences: which boss types and constraints it answers, from the guide and stories.>

## Where it has worked, and where it hasn't
<Bullets with story links. Be honest about unknown outcomes and sponsored stories.>

## Objections it answers
<Bullets linking objection pages.>

## Stories
<One bullet per story cited: link, then a few words on what happened and the outcome.>""",
    "level": """# <level title>

<Two or three sentences: the situation and what makes this ask hard.>

## What the record shows
<Two to four sentences using only the outcome counts given: how many stories, how many outcomes are known, what
they show. No other numbers.>

## Objections you'll hear
<One bullet per objection page for this level: link and one line.>

## Moves that work
<One bullet per move page for this level: link and one line.>

## Facts
<Link the fact pages given for this level and say in one line what each settles. If none: say there are no
official figures and the level rests on stories.>

## Stories to know
<3 to 6 bullets: the most useful stories for this level, linked, one line each.>""",
}

WRITE_TASK = """Task: write {kind} pages

Write the {kind} pages listed below for the Boss Battles wiki. Return one entry per page: its exact path and its
markdown body (no frontmatter; the script adds it). Follow the template exactly.

Template:
{template}

Pages to write (each with what the plan says it covers):
{pages}

Every page in the wiki, for links. From any page, link as ../<folder>/<file>.md:
{link_table}
{extra}
"""


def _story_block(story: dict) -> str:
    keep = ("title", "levels", "country", "outcome", "sponsored", "flags", "read", "url")
    head = "\n".join(f"{k}: {story.get(k, '')}" for k in keep)
    return f"## Story {story['id']} (link: ../stories/{story['id']}.md)\n{head}\n\n{story['body'].strip()}\n"


def _context(stories: list[dict]) -> str:
    guide = (REFERENCES / "levels.md").read_text(encoding="utf-8-sig")
    bosses = (REFERENCES / "boss-types.md").read_text(encoding="utf-8-sig")
    return (f"\n# Level guide\n\n{guide}\n# Boss types\n\n{bosses}\n# Stories\n\n"
            + "\n".join(_story_block(s) for s in stories))


def outcome_counts(stories: list[dict], level: int) -> dict[str, int]:
    """Outcomes of the stories that touch a level ("1/2" counts for both)."""
    counts: dict[str, int] = {}
    for s in stories:
        if str(level) in s.get("levels", s.get("level", "")).split("/"):
            counts[s.get("outcome", "unknown")] = counts.get(s.get("outcome", "unknown"), 0) + 1
    return counts


FACTS_FOR_LEVEL = {1: ["facts/leave-entitlement.md"], 2: ["facts/pay-vs-fresh-grad.md"], 3: []}


def _write_pages(kind: str, targets: list[tuple[str, str]], link_table: str, extra: str, context: str,
                 cache_dir: Path, model: str | None, runner) -> dict[str, str]:
    pages = "\n".join(f"PAGE {path}\n{what}\n" for path, what in targets)
    prompt = WRITE_TASK.format(kind=kind, template=TEMPLATES[kind], pages=pages, link_table=link_table, extra=extra) + context
    answer = ask_claude(prompt, PAGES_SCHEMA, SYSTEM, cache_dir, model, runner)
    bodies = {p["path"]: p["body"] for p in answer["pages"]}
    missing = [path for path, _ in targets if path not in bodies]
    if missing:
        raise RuntimeError(f"claude did not write: {', '.join(missing)}")
    return {path: bodies[path] for path, _ in targets}


def compile_wiki(stories_dir: Path, out: Path, cache_dir: Path, plan_file: Path, model: str | None = None,
                 runner=subprocess.run) -> int:
    """Plan, check, write, assemble and lint the wiki; write it to `out` only if it passes. Returns pages written."""
    import lint_wiki  # same folder as this script

    stories = load_stories(stories_dir)
    context = _context(stories)
    print(f"planning from {len(stories)} stories", file=sys.stderr)
    plan = ask_claude(PLAN_TASK.format(n=len(stories)) + context, PLAN_SCHEMA, SYSTEM, cache_dir, model, runner)
    problems = check_plan(plan, stories)
    if problems:
        print(f"plan has {len(problems)} problems; asking for one repair", file=sys.stderr)
        task = REPAIR_PLAN_TASK.format(problems="\n".join(problems), plan=json.dumps(plan, indent=1)) + context
        plan = ask_claude(task, PLAN_SCHEMA, SYSTEM, cache_dir, model, runner)
        problems = check_plan(plan, stories)
        if problems:
            raise RuntimeError("plan still has problems:\n" + "\n".join(problems))

    table = [f"- levels/level-{lv['level']}.md: {LEVEL_TITLES[lv['level']]}" for lv in plan["levels"]]
    for kind in ("objections", "moves"):
        table += [f"- {kind}/{e['slug']}.md: {e['title']} ({e['summary']})" for e in plan[kind]]
    table += [f"- {path}" for path in fact_pages()]
    table += [f"- stories/{s['id']}.md: {s['title']}" for s in stories]
    link_table = "\n".join(table)

    bodies: dict[str, str] = {}
    for kind in ("objections", "moves"):
        targets = [(f"{kind}/{e['slug']}.md",
                    f"title: {e['title']}\nlevels: {e['levels']}\nsummary: {e['summary']}\nstories to cite: {', '.join(e['stories'])}")
                   for e in plan[kind]]
        bodies |= _write_pages(kind[:-1], targets, link_table, "", context, cache_dir, model, runner)
    level_targets, record = [], []
    for lv in plan["levels"]:
        n = lv["level"]
        level_targets.append((f"levels/level-{n}.md",
                              f"title: {LEVEL_TITLES[n]}\nsummary: {lv['summary']}\nobjections: {', '.join(lv['objections'])}\n"
                              f"moves: {', '.join(lv['moves'])}\nfact pages: {', '.join(FACTS_FOR_LEVEL[n]) or 'none'}"))
        counts = ", ".join(f"{k}: {v}" for k, v in sorted(outcome_counts(stories, n).items()))
        record.append(f"- Level {n}: {counts}")
    extra = "\nOutcome counts among the stories at each level (use only these numbers):\n" + "\n".join(record)
    bodies |= _write_pages("level", level_targets, link_table, extra, context, cache_dir, model, runner)

    pages = assemble(plan, bodies, stories)
    problems = lint_wiki.lint(pages)
    if problems:
        draft = cache_dir / "wiki-draft"
        _write_tree(pages, draft)
        raise RuntimeError(f"wiki failed lint ({len(problems)} problems); draft kept in {draft}:\n" + "\n".join(problems))
    _write_tree(pages, out)
    plan_file.write_text(json.dumps(plan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return len(pages)


def _write_tree(pages: dict[str, str], out: Path) -> None:
    """Replace every .md page under `out` with `pages` (the wiki is fully regenerated each run)."""
    for old in out.rglob("*.md"):
        old.unlink()
    for path, text in pages.items():
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, target)


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stories", type=Path, default=Path("pipeline/stories"))
    parser.add_argument("--out", type=Path, default=Path("skill/boss-battles/wiki"))
    parser.add_argument("--cache", type=Path, default=Path("pipeline/raw/claude"), help="cached Claude answers (gitignored)")
    parser.add_argument("--plan", type=Path, default=Path("pipeline/wiki_plan.json"))
    parser.add_argument("--model", default=None, help="Claude model; default is Claude Code's default")
    args = parser.parse_args(argv)
    try:
        written = compile_wiki(args.stories, args.out, args.cache, args.plan, args.model)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {written} wiki pages to {args.out}; live Claude calls: {len(SPEND)}, "
          f"notional US${sum(SPEND):.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
