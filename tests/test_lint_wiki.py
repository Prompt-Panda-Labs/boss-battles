"""Tests for the wiki linter: the checks that stop a compiled wiki from shipping broken or made up."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

import lint_wiki as lw  # noqa: E402

STORY = "---\ntype: story\nurl: https://x.sg/a\n---\n\n# A\n\n- **Quote:** \"Bring the job ads to the meeting.\"\n"


def test_every_link_resolves_and_every_page_is_reachable_from_the_index():
    pages = {
        "index.md": "- [A](stories/a.md)\n- [Gone](moves/gone.md)\n",
        "stories/a.md": STORY,
        "stories/orphan.md": STORY,
    }
    problems = "\n".join(lw.lint(pages))
    assert "index.md links moves/gone.md, which does not exist" in problems
    assert "stories/orphan.md is not linked from index.md" in problems
    assert lw.lint({"index.md": "- [A](stories/a.md)\n", "stories/a.md": STORY}) == []


def test_quotes_must_come_word_for_word_from_a_story_and_stay_under_26_words():
    long_quote = " ".join(["word"] * 26)
    pages = {
        "index.md": "- [A](stories/a.md)\n- [B](stories/b.md)\n- [M](moves/m.md)\n",
        "stories/a.md": STORY,
        "stories/b.md": f"---\ntype: story\n---\n\n- **Quote:** \"{long_quote}\"\n",
        "moves/m.md": ("# M\n\nOne poster put it simply: “Bring the job ads to the meeting.” [A](../stories/a.md)\n"
                       "Another said \"always ask for double and settle\". The boss said \"no\"."),
    }
    problems = "\n".join(lw.lint(pages))
    assert "moves/m.md quotes words found in no story: \"always ask for double and settle\"" in problems
    assert "stories/b.md has a quote over 25 words" in problems
    assert "Bring the job ads" not in problems   # curly quotes still match the story's straight ones
    assert "\"no\"" not in problems              # a quoted word or three is not checked


def test_objection_and_move_pages_must_link_at_least_one_story():
    pages = {
        "index.md": "- [A](stories/a.md)\n- [O](objections/o.md)\n- [M](moves/m.md)\n",
        "stories/a.md": STORY,
        "objections/o.md": "# O\n\nNo evidence here, just [a move](../moves/m.md).\n",
        "moves/m.md": "# M\n\nSee [A](../stories/a.md).\n",
    }
    assert lw.lint(pages) == ["objections/o.md links no story"]
