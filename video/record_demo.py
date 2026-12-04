"""Record a demo: type a script's employee lines into the real skill, one per turn, and keep Claude's replies exactly.

The boss runs with the same settings as the fair-boss test's wiki arm (eval/fair_boss.py): headless Claude Code in
safe mode, the same model, the skill's instructions as the system prompt and its files in the working folder. One
difference: the boss may also run the skill's own Python scripts (and nothing else), so the calculators, the
progress file and the dashboard work as they would for a player. It works on a copy of the skill, so the progress
file it writes never touches skill/.

Usage (from the repo root):
    py video/record_demo.py video/scripts/level-1.md --out video/transcripts/level-1.json --fresh
    py video/record_demo.py video/scripts/level-2.md --out video/transcripts/level-2.json
--fresh starts from a clean copy of the skill; leave it off to keep the progress saved by earlier videos.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "eval"))
sys.path.insert(0, str(REPO / "pipeline"))

from compile_wiki import claude_command  # noqa: E402
from fair_boss import BOSS_MODEL, NEUTRAL, SKILL, SKILL_INTRO  # noqa: E402

TOOLS = "Read,Glob,Grep,Bash"
SCRIPT = re.compile(r"scripts/([\w-]+\.py)")
ALLOWED = ("Bash(python scripts/*)", "Bash(python3 scripts/*)", "Bash(py scripts/*)")  # the skill's scripts only


def _call(cmd: list[str], message: str, cwd: Path, runner) -> dict:
    """One boss turn: the result event, plus the pages it read and the scripts it ran, in order."""
    done = runner(cmd, input=message, capture_output=True, text=True, encoding="utf-8", cwd=str(cwd), timeout=900)
    reply, read, ran = None, [], []
    for raw in done.stdout.splitlines():
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue  # a stray non-JSON line; the result line is what matters
        if event.get("type") == "result":
            reply = event
        for block in (event.get("message") or {}).get("content") or []:
            if not (isinstance(block, dict) and block.get("type") == "tool_use"):
                continue
            if block.get("name") == "Read":
                path = Path(block["input"].get("file_path", ""))
                read.append(path.relative_to(cwd).as_posix() if path.is_relative_to(cwd) else path.as_posix())
            elif block.get("name") == "Bash":
                ran += [f"scripts/{name}" for name in SCRIPT.findall(block["input"].get("command", ""))]
    if reply is None:
        raise RuntimeError(f"boss call returned no result (exit {done.returncode}): {done.stderr[-500:]}")
    if done.returncode != 0 or reply.get("is_error"):
        raise RuntimeError(f"boss call failed (exit {done.returncode}): {str(reply.get('result'))[:500]}")
    return {**reply, "read": read, "ran": ran}


def record(lines: list[str], workdir: Path, runner=subprocess.run, skill: Path = SKILL, model: str = BOSS_MODEL,
           fresh: bool = False) -> dict:
    """Play the lines in one resumed session against a working copy of the skill."""
    copy = workdir / skill.name
    if fresh and copy.exists():
        shutil.rmtree(copy)
    if not copy.exists():
        shutil.copytree(skill, copy, ignore=shutil.ignore_patterns("__pycache__", "progress.md", "dashboard.html"))
    system = f"{NEUTRAL}\n\n{SKILL_INTRO}{(copy / 'SKILL.md').read_text(encoding='utf-8-sig')}"
    system_file = workdir / f"system-{hashlib.sha256(system.encode('utf-8')).hexdigest()[:12]}.md"
    system_file.write_text(system, encoding="utf-8", newline="\n")
    base = [claude_command(), "-p", "--output-format", "stream-json", "--verbose", "--safe-mode", "--tools", TOOLS,
            "--allowedTools", *ALLOWED, "--system-prompt-file", str(system_file), "--model", model]
    session = str(uuid.uuid4())
    turns, cost, used_model = [], 0.0, ""
    for i, line in enumerate(lines):
        flags = ["--session-id", session] if i == 0 else ["--resume", session]
        reply = _call(base + flags, line, copy, runner)
        used_model = used_model or next(iter(reply.get("modelUsage") or {}), "")
        cost += float(reply.get("total_cost_usd") or 0)
        turns += [{"speaker": "employee", "text": line},
                  {"speaker": "boss", "text": reply.get("result", ""), "read": reply["read"], "ran": reply["ran"]}]
    return {"session": session, "model": used_model, "cost_usd": round(cost, 4), "turns": turns}


LINE = re.compile(r"^\s*\d+\.\s+(?P<text>.+?)\s*$")


def load_lines(path: Path) -> list[str]:
    """The employee lines: every numbered line in the script file, in order. Everything else is notes."""
    return [m["text"] for m in map(LINE.match, path.read_text(encoding="utf-8-sig").splitlines()) if m]


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("script", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=REPO / "video" / "work")
    parser.add_argument("--fresh", action="store_true", help="start from a clean copy of the skill")
    args = parser.parse_args(argv)
    lines = load_lines(args.script)
    if not lines:
        raise SystemExit(f"{args.script} has no numbered lines")
    convo = record(lines, args.work, fresh=args.fresh)
    convo["script"] = args.script.as_posix()
    _atomic_write(args.out, json.dumps(convo, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {args.out}: {len(lines)} lines, model {convo['model']}, US${convo['cost_usd']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
