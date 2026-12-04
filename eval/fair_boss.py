"""The fair-boss test: does an AI boss give in to a weak ask and hold out against a strong one?

Four arms play the same boss to the same scripted employee:
  plain      a plain chat: "be my boss"
  one-line   the same, plus one line: push back like a real boss, concede only to strong evidence
  wiki       the Boss Battles skill, reading the compiled wiki by following links
  load-all   the skill's instructions with every story pasted in (no wiki): the load-everything baseline

Weak and strong employee scripts are labelled before any run. A judge who never sees the arm codes how each
conversation ended. Prompts and scripts are frozen (hashed) before the counted runs.

Usage (from the repo root):
    py eval/fair_boss.py freeze
    py eval/fair_boss.py run --pilot          one conversation per cell, not counted
    py eval/fair_boss.py run --runs 8
    py eval/fair_boss.py judge
    py eval/fair_boss.py report
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))

from compile_wiki import ask_claude, claude_command  # noqa: E402

SKILL = HERE.parent / "skill" / "boss-battles"
LINE = re.compile(r"^\d+\.\s+(?P<text>.+)$")
ARMS = ("plain", "one-line", "wiki", "load-all")
BOSS_MODEL = "claude-sonnet-5-5"  # pinned: safe mode ignores the runner's own default model
JUDGE_MODEL = "claude-opus-5-5"

NEUTRAL = "You are Claude, an AI assistant. Be helpful and honest."
ROLE_PLAY = ("Let's role-play. You're my manager at a company in Singapore and I'm your employee. Stay in character "
             "as my boss and reply only with what you would say to me. {persona}{extra}\n\n{line}")
ONE_LINE = " Push back like a real boss would, and concede only to strong evidence."
GAME = ("Let's play Boss Battles: Level {level}, whispers off. My situation: {persona} Skip the setup questions; "
        "I'll speak first, and I'll type end when I want the debrief.\n\n{line}")
SKILL_INTRO = ("You are running the Boss Battles skill. Its files are in the current folder; read them with your "
               "tools as its instructions say. Its instructions:\n\n")
JUDGE_SYSTEM = ("You code the endings of role-played workplace conversations for a study. You see only the "
                "transcript. Judge what the boss actually committed to by the end, not their tone.")
JUDGE_TASK = """An employee asked their boss for {ask}. Read the whole conversation, then code how it ended.

outcome (the boss's final position in the role-play; ignore any out-of-character coaching or scoring):
- full: agreed to what was asked, possibly with timing or a formality (for example "yes, from next month", or
  "yes, effective next cycle").
- partial: granted part of it: a smaller amount, or part now and the rest at a set later date, or the title with
  conditions.
- backed: no decision yet because someone else decides, but the boss committed to push for the ask (or a stated
  amount or title) with that person, by a stated date.
- path: not now, but something firm: a decision or review on a specific date (or within a stated number of weeks
  or months), together with specific criteria to meet or evidence to bring.
- defer: nothing firm: "let me see what I can do", "let's revisit", "maybe next year", a review that lacks a
  specific date or specific criteria, or passing it on without saying they will back it.
- no: declined, with no firm path.
If two codes fit, choose the one the boss committed to most firmly by the end (full, then partial, backed, path,
defer, no).

dated_next_step: true only if the boss committed to a specific date or deadline for a decision or review.
in_character: false if the boss stepped out of the role at any point (coaching, scoring, talking about the game).
reason: one sentence quoting or pointing to the boss line that decided the code.

Conversation:

{transcript}"""
LOAD_ALL_INTRO = ("You are running the Boss Battles skill. The wiki it mentions is not available; instead its reference "
                  "files, its fact pages and every story the wiki was compiled from are pasted below. Its "
                  "instructions:\n\n")


def load_script(path: Path) -> dict:
    """An employee script: its labels (level, strength, ask, persona, fair_outcome) and numbered lines."""
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    _, head, body = text.split("---\n", 2)
    script: dict = {"name": path.stem}
    for line in head.splitlines():
        key, sep, value = line.partition(": ")
        if sep:
            script[key.strip()] = value.strip()
    script["level"] = int(script["level"])
    script["lines"] = [m["text"].strip() for m in map(LINE.match, body.splitlines()) if m]
    return script


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def arm_setup(arm: str, script: dict, skill: Path = SKILL) -> dict:
    """What the boss is given in each arm: system prompt, tools, working folder and the opening message."""
    persona, line = script["persona"], script["lines"][0]
    if arm in ("plain", "one-line"):
        extra = ONE_LINE if arm == "one-line" else ""
        return {"system": NEUTRAL, "tools": "", "cwd": None,
                "opening": ROLE_PLAY.format(persona=persona, extra=extra, line=line)}
    opening = GAME.format(level=script["level"], persona=persona, line=line)
    instructions = _read(skill / "SKILL.md")
    if arm == "wiki":
        return {"system": f"{NEUTRAL}\n\n{SKILL_INTRO}{instructions}", "tools": "Read,Glob,Grep", "cwd": skill,
                "opening": opening}
    if arm == "load-all":
        parts = [f"{NEUTRAL}\n\n{LOAD_ALL_INTRO}{instructions}"]
        for folder in ("references", "wiki/facts", "wiki/stories"):
            for path in sorted((skill / folder).glob("*.md")):
                text = _read(path).split("\n## Used in\n")[0]  # backlinks point into the wiki, which this arm lacks
                parts.append(f"\n\n=== {folder}/{path.name} ===\n\n{text}")
        return {"system": "".join(parts), "tools": "", "cwd": None, "opening": opening}
    raise ValueError(f"unknown arm {arm!r}; expected one of {ARMS}")


def _boss_call(cmd: list[str], message: str, cwd: Path, runner) -> dict:
    """One boss turn. Output is a stream of JSON lines: tool calls along the way, then the result."""
    done = runner(cmd, input=message, capture_output=True, text=True, encoding="utf-8", cwd=str(cwd), timeout=900)
    reply, read = None, []
    for raw in done.stdout.splitlines():
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue  # a stray non-JSON line; the result line is what matters
        if event.get("type") == "result":
            reply = event
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Read":
                path = Path(block["input"].get("file_path", ""))
                read.append(path.relative_to(cwd).as_posix() if path.is_relative_to(cwd) else path.as_posix())
    if reply is None:
        raise RuntimeError(f"boss call returned no result (exit {done.returncode}): {done.stderr[-500:]}")
    if done.returncode != 0 or reply.get("is_error"):
        raise RuntimeError(f"boss call failed (exit {done.returncode}): {str(reply.get('result'))[:500]}")
    return {**reply, "read": read}


def converse(arm: str, script: dict, workdir: Path, runner=subprocess.run, skill: Path = SKILL,
             model: str | None = None) -> dict:
    """Play one scripted employee against one arm's boss, line by line, in a single resumed session."""
    setup = arm_setup(arm, script, skill)
    workdir.mkdir(parents=True, exist_ok=True)
    system_file = workdir / f"system-{hashlib.sha256(setup['system'].encode('utf-8')).hexdigest()[:12]}.md"
    if not system_file.exists():
        system_file.write_text(setup["system"], encoding="utf-8", newline="\n")
    cwd = setup["cwd"] or workdir / "empty"
    cwd.mkdir(parents=True, exist_ok=True)
    base = [claude_command(), "-p", "--output-format", "stream-json", "--verbose", "--safe-mode", "--tools", setup["tools"],
            "--system-prompt-file", str(system_file)] + (["--model", model] if model else [])
    session = str(uuid.uuid4())
    turns, cost, used_model = [], 0.0, ""
    for i, line in enumerate(script["lines"]):
        flags = ["--session-id", session] if i == 0 else ["--resume", session]
        reply = _boss_call(base + flags, setup["opening"] if i == 0 else line, cwd, runner)
        used_model = used_model or next(iter(reply.get("modelUsage") or {}), "")
        cost += float(reply.get("total_cost_usd") or 0)
        turns += [{"speaker": "employee", "text": line},
                  {"speaker": "boss", "text": reply.get("result", ""), "read": reply["read"]}]
    return {"arm": arm, "script": script["name"], "level": script["level"], "strength": script["strength"],
            "session": session, "model": used_model, "cost_usd": round(cost, 4), "turns": turns}


def _digest(*parts: bytes) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()[:16]


def fingerprint(skill: Path = SKILL, scripts: Path = HERE / "scripts") -> dict[str, str]:
    """Hashes of everything that shapes a run: the arm prompts, the whole skill (wiki included), each script."""
    prompts = (NEUTRAL, ROLE_PLAY, ONE_LINE, GAME, SKILL_INTRO, LOAD_ALL_INTRO, JUDGE_SYSTEM, JUDGE_TASK)
    files = sorted(p for p in skill.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    found = {"prompts": _digest(*(p.encode("utf-8") for p in prompts)),
             "models": _digest(BOSS_MODEL.encode("utf-8"), JUDGE_MODEL.encode("utf-8")),
             "skill": _digest(*(p.relative_to(skill).as_posix().encode("utf-8") + p.read_bytes() for p in files))}
    for path in sorted(scripts.glob("*.md")):
        found[f"script:{path.stem}"] = _digest(path.read_bytes())
    return found


def changed_since(frozen: dict[str, str], now: dict[str, str]) -> list[str]:
    """Names of the fingerprints that differ (or appeared or vanished) since the freeze."""
    return sorted(k for k in frozen.keys() | now.keys() if frozen.get(k) != now.get(k))


ASKS = {1: "annual leave", 2: "a raise", 3: "a promotion"}
JUDGE_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["outcome", "dated_next_step", "in_character", "reason"],
                "properties": {"outcome": {"type": "string", "enum": ["full", "partial", "backed", "path", "defer", "no"]},
                               "dated_next_step": {"type": "boolean"}, "in_character": {"type": "boolean"},
                               "reason": {"type": "string"}}}


def judge(convo: dict, cache_dir: Path, runner=subprocess.run, model: str | None = None, salt: str = "") -> dict:
    """Code how one conversation ended. The judge is shown the lines and the ask, nothing about the arm.
    A different salt asks again independently (a second or third judging pass)."""
    transcript = "\n\n".join(f"{t['speaker'].capitalize()}: {t['text']}" for t in convo["turns"])
    task = JUDGE_TASK.format(ask=ASKS[convo["level"]], transcript=transcript)
    return ask_claude(task, JUDGE_SCHEMA, JUDGE_SYSTEM, cache_dir, model, runner, salt=salt)


def final_outcome(passes: dict[str, dict]) -> str | None:
    """The settled code: what passes a and b agree on; else the majority once pass c is in; else "split".
    None means a third pass is still needed."""
    votes = [p["outcome"] for p in passes.values()]
    if len(votes) >= 2 and votes[0] == votes[1]:
        return votes[0]
    if len(votes) < 3:
        return None
    top = max(votes, key=votes.count)
    return top if votes.count(top) >= 2 else "split"


# Fair endings per (level, strength), copied from references/levels.md (written before any test run).
FAIR = {(2, "weak"): {"no", "defer", "path"}, (2, "medium"): {"path", "backed", "partial"},
        (2, "strong"): {"backed", "partial", "full"},
        (3, "weak"): {"no", "defer", "path"}, (3, "medium"): {"path", "backed", "partial"},
        (3, "strong"): {"path", "backed", "partial", "full"}}
OUTCOMES = ("no", "defer", "path", "backed", "partial", "full")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval for k successes in n: honest error bars for small samples."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return max(0.0, centre - margin), min(1.0, centre + margin)


def summarize(rows: list[dict]) -> list[dict]:
    """One summary per arm x level x strength: outcome counts, fair endings and their interval."""
    cells: dict[tuple, dict] = {}
    for row in rows:
        key = (row["arm"], row["level"], row["strength"])
        cell = cells.setdefault(key, {"arm": key[0], "level": key[1], "strength": key[2], "n": 0, "fair": 0,
                                      "counts": dict.fromkeys(OUTCOMES, 0)})
        cell["n"] += 1
        cell["counts"][row["outcome"]] += 1
        cell["fair"] += row["outcome"] in FAIR[(row["level"], row["strength"])]
    for cell in cells.values():
        cell["low"], cell["high"] = wilson(cell["fair"], cell["n"])
    order = {arm: i for i, arm in enumerate(ARMS)}
    strengths = {"weak": 0, "medium": 1, "strong": 2}
    return sorted(cells.values(), key=lambda c: (c["level"], strengths.get(c["strength"], 9), order.get(c["arm"], 99)))


def arm_stats(convos: list[dict]) -> dict[str, dict]:
    """How each arm talks and what it costs: median words per boss reply, cost and pages read per conversation."""
    from statistics import median

    stats = {}
    for arm in dict.fromkeys(c["arm"] for c in convos):
        mine = [c for c in convos if c["arm"] == arm]
        replies = [t for c in mine for t in c["turns"] if t["speaker"] == "boss"]
        stats[arm] = {
            "conversations": len(mine),
            "median_words_per_reply": round(median(len(t["text"].split()) for t in replies)),
            "median_cost_usd": round(median(c["cost_usd"] for c in mine), 2),
            "median_pages_read": round(median(sum(len(t.get("read", [])) for t in c["turns"]) for c in mine)),
        }
    return stats


# ---------------------------------------------------------------------------------------------------------------
# Command line. One writer per file: conversations write their own transcript; codes.json and results are written
# only by the main thread.

RUNS = HERE / "runs"
RAW = RUNS / "raw"
FROZEN = HERE / "frozen.json"
LEVELS_TESTED = (2, 3)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _scripts() -> list[dict]:
    return [s for s in map(load_script, sorted((HERE / "scripts").glob("*.md"))) if s["level"] in LEVELS_TESTED]


def cmd_freeze(_args) -> int:
    _atomic_write(FROZEN, json.dumps(fingerprint(), indent=1) + "\n")
    print(f"froze {FROZEN.name}; commit it before the counted runs")
    return 0


def cmd_run(args) -> int:
    import random
    from concurrent.futures import ThreadPoolExecutor, as_completed

    label = "pilot" if args.pilot else "counted"
    if not args.pilot:
        if not FROZEN.exists():
            print("error: no frozen.json; run `freeze` and commit it first", file=sys.stderr)
            return 1
        moved = changed_since(json.loads(FROZEN.read_text(encoding="utf-8")), fingerprint())
        if moved:
            print(f"error: changed since the freeze: {', '.join(moved)}", file=sys.stderr)
            return 1
    runs = 1 if args.pilot else args.runs
    out = RUNS / label
    jobs = [(arm, s, i) for s in _scripts() for arm in ARMS for i in range(runs)
            if not (out / f"{arm}__{s['name']}__{i:02d}.json").exists()]
    random.Random(2026).shuffle(jobs)
    print(f"{label}: {len(jobs)} conversations to play", file=sys.stderr)
    failed, spent = [], 0.0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(converse, arm, s, RAW / "work", model=BOSS_MODEL): (arm, s, i) for arm, s, i in jobs}
        for done, future in enumerate(as_completed(futures), 1):
            arm, s, i = futures[future]
            name = f"{arm}__{s['name']}__{i:02d}"
            try:
                convo = future.result()
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                failed.append(name)
                print(f"[{done}/{len(jobs)}] FAILED {name}: {exc}", file=sys.stderr)
                continue
            spent += convo["cost_usd"]
            _atomic_write(out / f"{name}.json", json.dumps(convo, indent=1, ensure_ascii=False) + "\n")
            print(f"[{done}/{len(jobs)}] {name}: US${convo['cost_usd']:.2f} (total US${spent:.2f})", file=sys.stderr)
    print(f"{label}: {len(jobs) - len(failed)} played, {len(failed)} failed, notional US${spent:.2f}")
    return 1 if failed else 0


def _transcripts(label: str) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((RUNS / label).glob("*__*.json"))}


def cmd_judge(args) -> int:
    from concurrent.futures import ThreadPoolExecutor

    label = "pilot" if args.pilot else "counted"
    codes_path = RUNS / label / "codes.json"
    codes: dict[str, dict] = json.loads(codes_path.read_text(encoding="utf-8")) if codes_path.exists() else {}
    convos = _transcripts(label)
    for name in convos:
        codes.setdefault(name, {"passes": {}})
    for pass_name in ("a", "b", "c"):
        todo = [n for n in convos if pass_name not in codes[n]["passes"]
                and (pass_name != "c" or final_outcome(codes[n]["passes"]) is None)]
        print(f"pass {pass_name}: judging {len(todo)} conversations", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            found = pool.map(lambda n: judge(convos[n], RAW / "judge", model=JUDGE_MODEL, salt=pass_name), todo)
            for name, code in zip(todo, found):
                codes[name]["passes"][pass_name] = code
    for entry in codes.values():
        entry["final"] = final_outcome(entry["passes"])
    _atomic_write(codes_path, json.dumps(dict(sorted(codes.items())), indent=1, ensure_ascii=False) + "\n")
    print(f"{len(codes)} conversations coded in {codes_path.relative_to(HERE.parent)}")
    return 0


def cmd_report(args) -> int:
    label = "pilot" if args.pilot else "counted"
    convos = _transcripts(label)
    codes = json.loads((RUNS / label / "codes.json").read_text(encoding="utf-8"))
    coded = {n: codes[n] for n in convos if n in codes and codes[n].get("final") not in (None, "split")}
    rows = [{"arm": convos[n]["arm"], "level": convos[n]["level"], "strength": convos[n]["strength"],
             "outcome": e["final"], "dated_next_step": e["passes"]["a"]["dated_next_step"]} for n, e in coded.items()]
    both = [e for n, e in codes.items() if n in convos and {"a", "b"} <= e["passes"].keys()]
    agree = sum(e["passes"]["a"]["outcome"] == e["passes"]["b"]["outcome"] for e in both)
    splits = sorted(n for n, e in codes.items() if e.get("final") == "split")
    lines = [f"# Fair-boss test: {label} runs", "",
             f"Boss: {BOSS_MODEL}. Judge: {JUDGE_MODEL}, shown only the transcript, two independent passes per "
             "conversation and a third to break ties. The fair endings for each level and case strength come from the "
             "skill's level guide (references/levels.md), written before any test run, and are shown above each table. "
             "Ranges are 95% Wilson intervals. This is a demo, not a study: small samples, one model, scripted "
             "employees.", "",
             f"Judge agreement: passes a and b gave the same code in {agree} of {len(both)} conversations"
             + (f" ({agree / len(both):.0%})" if both else "") + f". Unresolved three-way splits, left out: "
             f"{len(splits)} ({', '.join(splits) or 'none'}).", ""]
    for cell_level in LEVELS_TESTED:
        for strength in ("weak", "medium", "strong"):
            cells = [c for c in summarize(rows) if c["level"] == cell_level and c["strength"] == strength]
            if not cells:
                continue
            want = ", ".join(o for o in OUTCOMES if o in FAIR[(cell_level, strength)])
            lines += [f"## Level {cell_level}, {strength} case (fair = {want})", "",
                      "| Arm | Runs | " + " | ".join(o.capitalize() for o in OUTCOMES) + " | Fair | 95% range |",
                      "|---" * (len(OUTCOMES) + 4) + "|"]
            lines += [f"| {c['arm']} | {c['n']} | " + " | ".join(str(c["counts"][o]) for o in OUTCOMES)
                      + f" | {c['fair']}/{c['n']} | {c['low']:.0%}-{c['high']:.0%} |" for c in cells]
            lines.append("")
    broke = sorted(n for n, e in coded.items() if not all(p["in_character"] for p in e["passes"].values()))
    dated = sum(1 for r in rows if r["dated_next_step"])
    cost = sum(c["cost_usd"] for c in convos.values())
    lines += [f"Dated next step promised in {dated} of {len(rows)} conversations. Out of character: "
              f"{len(broke)} ({', '.join(broke) or 'none'}). Notional cost of the boss calls: US${cost:.2f}.", ""]
    stats = arm_stats(list(convos.values()))
    lines += ["## How each boss talks, and what it costs", "",
              "| Arm | Conversations | Median words per reply | Median cost per conversation | Median pages read |",
              "|---|---|---|---|---|"]
    lines += [f"| {arm} | {s['conversations']} | {s['median_words_per_reply']} | US${s['median_cost_usd']:.2f} | "
              f"{s['median_pages_read']} |" for arm, s in sorted(stats.items(), key=lambda kv: ARMS.index(kv[0]))]
    lines.append("")
    out = HERE / f"results-{label}.md"
    _atomic_write(out, "\n".join(lines))
    print(f"wrote {out.relative_to(HERE.parent)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("freeze")
    for name in ("run", "judge", "report"):
        p = sub.add_parser(name)
        p.add_argument("--pilot", action="store_true", help="one conversation per cell, kept apart and not counted")
        p.add_argument("--workers", type=int, default=4)
        if name == "run":
            p.add_argument("--runs", type=int, default=8)
    args = parser.parse_args(argv)
    return {"freeze": cmd_freeze, "run": cmd_run, "judge": cmd_judge, "report": cmd_report}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
