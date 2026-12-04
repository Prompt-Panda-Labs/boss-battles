"""Smoke-test the quick version: paste it into a plain chat (no tools, no files) and play one short round.

It checks that the paste alone is enough to play: setup questions, an in-character boss, whispers when asked for,
and a scored debrief at `end`. It is not part of the fair-boss test and isn't counted anywhere.

Usage (from the repo root):
    py eval/quick_smoke.py [--level 1] [--model claude-sonnet-5-5] [--out eval/runs/quick/level-1.json]

Levels: 1, 2 and 3 play the default situations; 2-own brings the player's own pay, to see whether the chat invents
figures it doesn't have; 3-own opens with a one-line own situation, the example the article shows.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import fair_boss as fb  # noqa: E402

LINES = {
    1: ["Level 1, the default situation, whispers on.",
        "Hi, sorry to bother you. Can I take the 13th to the 15th next month off? My cousin is getting married.",
        "I've checked, I have two days of leave so far, so one day would be no-pay. Wei Ling has agreed to cover.",
        "I'll put it in the system today and send you a handover note by Friday.",
        "end"],
    2: ["Level 2, the default situation, whispers off.",
        "I'd like to talk about my pay. A fresh grad now starts on what I earn after inflation.",
        "I'm asking for S$5,200 a month. I've taken on vendor reporting and cut our month-end close from eight days to five.",
        "I understand the budget is set above you. What could be decided now, and what would need to go upstairs?",
        "end"],
    3: ["Level 3, the default situation, whispers off.",
        "I'd like to be put forward for manager in the next cycle.",
        "I've cut our reporting cycle from ten days to six, and I mentor the two juniors on the team.",
        "What exactly would you need to see to put me forward, and who makes the final decision?",
        "Could you put that in writing, with a date for us to review it?",
        "end"],
    "2-own": ["Level 2, my own situation, whispers off.",
              "I'm a marketing executive at a 30-person furniture company. I started in mid-2024 on S$3,400 a month "
              "and I'm still on S$3,400 after probation. How far behind inflation am I?",
              "I'd like to ask for S$3,700 from next month. I've taken over the social media accounts since a "
              "colleague left.",
              "What could you decide now, and what would need someone else's approval?",
              "end"],
    "3-own": ['Level 3, my own situation: senior analyst at a bank, told "not yet" last cycle.',
              "Six years at the bank, four at my grade. My results are strong, but my boss's boss barely knows my "
              "name. Whispers off.",
              "I'd like to be put forward for promotion at the next cycle.",
              "What exactly would you need to see to put me forward, and who makes the final decision?",
              "end"],
}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--level", default="1", choices=[str(k) for k in LINES])
    parser.add_argument("--model", default=fb.BOSS_MODEL)
    parser.add_argument("--quick", type=Path, default=HERE.parent / "dist" / "boss-battles-quick.txt")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # replies can hold characters the Windows console can't print
    level = int(args.level) if args.level.isdigit() else args.level
    suffix = "" if args.model == fb.BOSS_MODEL else "-" + args.model.split("-")[1]
    out = args.out or HERE / "runs" / "quick" / f"level-{args.level}{suffix}.json"
    work = HERE / "runs" / "quick" / "work"
    (work / "empty").mkdir(parents=True, exist_ok=True)
    system = work / "system-neutral.md"
    system.write_text(fb.NEUTRAL, encoding="utf-8", newline="\n")
    base = [fb.claude_command(), "-p", "--output-format", "stream-json", "--verbose", "--safe-mode", "--tools", "",
            "--system-prompt-file", str(system), "--model", args.model]
    session = str(uuid.uuid4())
    messages = [args.quick.read_text(encoding="utf-8")] + LINES[level]
    turns, cost = [], 0.0
    for i, message in enumerate(messages):
        flags = ["--session-id", session] if i == 0 else ["--resume", session]
        reply = fb._boss_call(base + flags, message, work / "empty", fb.subprocess.run)
        cost += float(reply.get("total_cost_usd") or 0)
        turns += [{"speaker": "player", "text": "[the quick version, pasted]" if i == 0 else message},
                  {"speaker": "chat", "text": reply.get("result", "")}]
        print(f"--- {turns[-2]['text'][:80]}\n{turns[-1]['text']}\n", flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"level": args.level, "model": args.model, "session": session,
                               "cost_usd": round(cost, 4), "turns": turns}, indent=2, ensure_ascii=False),
                   encoding="utf-8", newline="\n")
    print(f"saved {out} (US${cost:.2f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
