"""Tests for recording a demo: scripted employee lines in, Claude's replies captured exactly. Claude is mocked."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "video"))

import record_demo as rd  # noqa: E402


class FakeClaude:
    """Stands in for the claude CLI: one stream-json result per call, with optional tool calls before it."""

    def __init__(self, replies, tools=None):
        self.replies, self.tools, self.calls = list(replies), list(tools or [[]] * len(replies)), []

    def __call__(self, cmd, input, cwd, **_):
        self.calls.append({"cmd": cmd, "input": input, "cwd": cwd})
        events = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": n, "input": i}]}}
                  for n, i in self.tools.pop(0)]
        events.append({"type": "result", "result": self.replies.pop(0), "total_cost_usd": 0.1,
                       "modelUsage": {"claude-sonnet-5-5": {}}})
        return subprocess.CompletedProcess(cmd, 0, "\n".join(json.dumps(e) for e in events), "")


def test_each_scripted_line_is_sent_verbatim_in_one_resumed_session_and_replies_kept_exactly(tmp_path):
    fake = FakeClaude(["Which level?", "Hello. What's this about?\n\n- A list survives."])
    convo = rd.record(["Let's play Boss Battles.", "Level 2, default, whispers off."], tmp_path / "work", fake)
    assert [c["input"] for c in fake.calls] == ["Let's play Boss Battles.", "Level 2, default, whispers off."]
    first, second = fake.calls[0]["cmd"], fake.calls[1]["cmd"]
    session = first[first.index("--session-id") + 1]
    assert second[second.index("--resume") + 1] == session and "--session-id" not in second
    assert [t["text"] for t in convo["turns"]] == ["Let's play Boss Battles.", "Which level?",
                                                    "Level 2, default, whispers off.",
                                                    "Hello. What's this about?\n\n- A list survives."]
    assert convo["model"] == "claude-sonnet-5-5"


def test_pages_read_and_skill_scripts_run_are_kept_per_reply_relative_to_the_working_copy(tmp_path):
    work = tmp_path / "work"
    copy = (work / "boss-battles").resolve()
    tools = [[("Read", {"file_path": str(copy / "wiki" / "index.md")}),
              ("Bash", {"command": "python scripts/pay_gap.py --start 2023 --salary 4317"}),
              ("Read", {"file_path": str(copy / "wiki" / "facts" / "pay-vs-fresh-grad.md")})],
             [("Bash", {"command": "py scripts/progress.py add --file progress.md --level 2"})]]
    convo = rd.record(["hi", "end"], work, FakeClaude(["Hello.", "Debrief."], tools))
    boss = [t for t in convo["turns"] if t["speaker"] == "boss"]
    assert boss[0]["read"] == ["wiki/index.md", "wiki/facts/pay-vs-fresh-grad.md"]
    assert boss[0]["ran"] == ["scripts/pay_gap.py"] and boss[1]["ran"] == ["scripts/progress.py"]


def test_a_script_file_gives_its_numbered_lines_in_order_and_ignores_notes(tmp_path):
    script = tmp_path / "level-1.md"
    script.write_text("# Video 1\n\nShows: setup.\n\n1. Let's play Boss Battles.\n2. Level 1, whispers on.\n"
                      "10. end\n\nExpected shape: a yes.\n", encoding="utf-8")
    assert rd.load_lines(script) == ["Let's play Boss Battles.", "Level 1, whispers on.", "end"]
