"""Tests for compiling story cards into the linked markdown wiki the boss reads."""

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

import compile_wiki as cw  # noqa: E402


def _story(folder, sid, level="2", sponsored="no", outcome="yes"):
    (folder / f"{sid}.md").write_text(
        f"---\nid: {sid}\ntype: story\ntitle: Story {sid}\nlevel: {level}\nlevels: {level}\ncountry: Singapore\n"
        f"outcome: {outcome}\noutlet: x.sg\nurl: https://x.sg/{sid}\ndate: 2025-01-01\nread: read in full\n"
        f"sponsored: {sponsored}\nflags: none\nimported_from: t\n---\n\n# Story {sid}\n\n- **Quote:** \"Bring the job ads.\"\n",
        encoding="utf-8")


def test_loads_story_files_with_their_frontmatter_and_skips_the_selection_report(tmp_path):
    _story(tmp_path, "a-2025", level="1")
    _story(tmp_path, "b-2025", sponsored="yes")
    (tmp_path / "_selection.md").write_text("# Story selection\n", encoding="utf-8")
    stories = cw.load_stories(tmp_path)
    assert [s["id"] for s in stories] == ["a-2025", "b-2025"]
    assert stories[0]["level"] == "1"
    assert stories[1]["sponsored"] == "yes"
    assert stories[0]["body"].startswith("# Story a-2025")


def test_the_plan_check_names_every_problem_before_any_page_is_written(tmp_path):
    for sid, sp in (("a", "no"), ("b", "no"), ("s", "yes")):
        _story(tmp_path, sid, sponsored=sp)
    stories = cw.load_stories(tmp_path)
    good = {"slug": "no-budget", "title": "No budget", "levels": [2], "summary": "x", "stories": ["a", "b"]}
    plan = {
        "objections": [good, {**good, "slug": "No Budget!", "stories": ["a"]}],
        "moves": [{**good, "slug": "no-budget", "stories": ["ghost"]}, {**good, "slug": "bank-only", "stories": ["s"]},
                  {**good, "slug": "empty", "stories": []}],
        "levels": [{"level": 2, "summary": "x", "objections": ["no-budget"], "moves": ["missing-move"]}],
    }
    problems = "\n".join(cw.check_plan(plan, stories))
    assert "No Budget!" in problems            # slug must be lower-case-with-hyphens
    assert "duplicate slug no-budget" in problems
    assert "unknown story ghost" in problems
    assert "bank-only rests only on sponsored stories" in problems
    assert "empty cites no stories" in problems
    assert "level 2 links missing-move" in problems
    assert cw.check_plan({"objections": [good], "moves": [], "levels": []}, stories) == []


def test_assembles_linked_pages_with_backlinks_on_stories_and_an_index_of_everything(tmp_path):
    _story(tmp_path, "a")
    _story(tmp_path, "b")
    stories = cw.load_stories(tmp_path)
    entry = {"slug": "no-budget", "title": "No budget", "levels": [2], "summary": "The freeze answer", "stories": ["a"]}
    plan = {"objections": [entry], "moves": [{**entry, "slug": "bring-data", "title": "Bring data", "summary": "Numbers"}],
            "levels": [{"level": 2, "summary": "Raise after 3 years", "objections": ["no-budget"], "moves": ["bring-data"]}]}
    bodies = {"objections/no-budget.md": "# No budget\n\nSee [a](../stories/a.md).",
              "moves/bring-data.md": "# Bring data\n", "levels/level-2.md": "# Level 2\n"}
    pages = cw.assemble(plan, bodies, stories)
    assert pages["objections/no-budget.md"].startswith("---\ntype: objection\ntitle: No budget\nlevels: 2\n")
    assert "stories: a\n" in pages["objections/no-budget.md"]
    story_a = pages["stories/a.md"]
    assert "## Used in" in story_a
    assert "- [No budget](../objections/no-budget.md)" in story_a and "- [Bring data](../moves/bring-data.md)" in story_a
    assert "## Used in" not in pages["stories/b.md"]
    index = pages["index.md"]
    for link in ("(levels/level-2.md)", "(objections/no-budget.md)", "(moves/bring-data.md)",
                 "(facts/leave-entitlement.md)", "(stories/a.md)", "(stories/b.md)"):
        assert link in index
    assert "The freeze answer" in index


def _scripted_claude(calls):
    """A fake Claude that plans one objection and one move, then writes pages that cite story a."""
    plan = {"objections": [{"slug": "no-budget", "title": "No budget", "levels": [2], "summary": "Freeze", "stories": ["a"]}],
            "moves": [{"slug": "bring-data", "title": "Bring data", "levels": [2], "summary": "Numbers", "stories": ["a", "b"]}],
            "levels": [{"level": n, "summary": f"L{n}", "objections": ["no-budget"] if n == 2 else [], "moves": []}
                       for n in (1, 2, 3)],
            "unused": []}

    def run(cmd, **kw):
        prompt = kw["input"]
        calls.append(prompt.splitlines()[0])
        if prompt.startswith("Task: plan"):
            answer = plan
        else:
            paths = re.findall(r"^PAGE (\S+)$", prompt, flags=re.M)
            answer = {"pages": [{"path": p, "body": f"# {p}\n\nAs one story put it, \"Bring the job ads.\" [a](../stories/a.md)"}
                                for p in paths]}
        out = {"is_error": False, "structured_output": answer, "total_cost_usd": 0.1}
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")
    return run


def test_compiles_a_linted_wiki_end_to_end_and_keeps_the_plan(tmp_path):
    stories = tmp_path / "stories"
    stories.mkdir()
    _story(stories, "a")
    _story(stories, "b")
    out, calls = tmp_path / "wiki", []
    (out / "moves").mkdir(parents=True)
    (out / "moves" / "stale.md").write_text("old page", encoding="utf-8")
    written = cw.compile_wiki(stories, out, tmp_path / "raw", tmp_path / "plan.json", runner=_scripted_claude(calls))
    assert calls == ["Task: plan the wiki", "Task: write objection pages", "Task: write move pages", "Task: write level pages"]
    assert (out / "index.md").exists() and (out / "objections" / "no-budget.md").exists()
    assert (out / "levels" / "level-3.md").exists() and (out / "stories" / "a.md").exists()
    assert not (out / "moves" / "stale.md").exists()
    assert written == len(list(out.rglob("*.md")))
    assert json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))["moves"][0]["slug"] == "bring-data"


def _fake_claude(answer, calls, is_error=False):
    def run(cmd, **kw):
        calls.append((cmd, kw.get("input")))
        out = {"is_error": is_error, "result": "boom" if is_error else "", "structured_output": answer, "total_cost_usd": 0.25}
        return SimpleNamespace(returncode=1 if is_error else 0, stdout=json.dumps(out), stderr="")
    return run


def test_asks_claude_through_stdin_and_reuses_the_cached_answer(tmp_path):
    calls = []
    run = _fake_claude({"pages": []}, calls)
    first = cw.ask_claude("PROMPT", {"type": "object"}, "SYSTEM", tmp_path, runner=run)
    again = cw.ask_claude("PROMPT", {"type": "object"}, "SYSTEM", tmp_path, runner=run)
    assert first == again == {"pages": []}
    assert len(calls) == 1
    cmd, stdin = calls[0]
    assert stdin == "PROMPT"
    assert "--json-schema" in cmd and "--tools" in cmd
    assert "--safe-mode" in cmd  # the runner's own CLAUDE.md, skills and plugins must not shape the wiki


def test_an_npm_cmd_shim_resolves_to_the_native_claude_exe_behind_it(tmp_path, monkeypatch):
    exe = tmp_path / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setattr(cw.shutil, "which", lambda name: str(tmp_path / "claude.CMD"))
    assert cw.claude_command() == str(exe)
    monkeypatch.setattr(cw.shutil, "which", lambda name: "/usr/local/bin/claude")
    assert cw.claude_command() == "/usr/local/bin/claude"


def test_a_salt_gets_an_independent_answer_to_the_same_prompt(tmp_path):
    calls = []
    run = _fake_claude({"outcome": "no"}, calls)
    cw.ask_claude("PROMPT", {}, "SYSTEM", tmp_path, runner=run, salt="a")
    cw.ask_claude("PROMPT", {}, "SYSTEM", tmp_path, runner=run, salt="b")
    cw.ask_claude("PROMPT", {}, "SYSTEM", tmp_path, runner=run, salt="a")
    assert len(calls) == 2 and calls[0][1] == calls[1][1] == "PROMPT"


def test_a_failed_claude_call_stops_the_run_and_is_not_cached(tmp_path):
    calls = []
    with pytest.raises(RuntimeError, match="boom"):
        cw.ask_claude("PROMPT", {}, "SYSTEM", tmp_path, runner=_fake_claude(None, calls, is_error=True))
    assert list(tmp_path.iterdir()) == []


def test_fact_pages_tabulate_leave_and_pay_from_the_calculators():
    pages = cw.fact_pages()
    leave = pages["facts/leave-entitlement.md"]
    assert "| 2 | no | 0 |" in leave
    assert "| 4 | yes | 2 |" in leave
    pay = pages["facts/pay-vs-fresh-grad.md"]
    assert "| 2% | S$4,581 | S$3 (0.1%) behind |" in pay
    assert "S$4,584" in pay
