"""Tests for the progress file and dashboard."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skill" / "boss-battles" / "scripts"))

import progress  # noqa: E402

ROUND = dict(level=2, boss="Budget-blocked", whispers=False, checks=[2, 1, 2, 1, 0, 2],
             outcome="partial", best_line="Here's what I've taken on since my last review.",
             try_next="Name a number before they do.", day="2026-12-03")


def test_saving_a_round_to_a_new_file_creates_a_readable_table(tmp_path):
    path = tmp_path / "progress.md"
    saved = progress.add_round(path, **ROUND)
    text = path.read_text(encoding="utf-8")
    assert saved == {"round": 1, "score": 67}
    assert "| 1 | 2026-12-03 | 2 | Budget-blocked | off | 67 | 2 | 1 | 2 | 1 | 0 | 2 | partial |" in text
    assert "Name a number before they do." in text


def test_second_round_appends_even_after_notepad_saved_the_file(tmp_path):
    path = tmp_path / "progress.md"
    progress.add_round(path, **ROUND)
    raw = path.read_text(encoding="utf-8").replace("\n", "\r\n")
    path.write_bytes(b"\xef\xbb\xbf" + raw.encode("utf-8"))  # BOM + CRLF, as Notepad writes
    saved = progress.add_round(path, **{**ROUND, "level": 3, "checks": [2] * 6, "outcome": "yes"})
    rounds = progress.read_rounds(path)
    assert saved == {"round": 2, "score": 100}
    assert [r["level"] for r in rounds] == [2, 3]
    assert rounds[1]["try_next"] == "Name a number before they do."


def test_dashboard_embeds_rounds_and_cannot_be_broken_by_your_own_words(tmp_path):
    path = tmp_path / "progress.md"
    progress.add_round(path, **{**ROUND, "best_line": "I said </script><b>hi</b> & meant it"})
    out = tmp_path / "dashboard.html"
    progress.write_dashboard(path, out)
    html = out.read_text(encoding="utf-8")
    assert html.startswith("<!doctype html>")
    assert "Budget-blocked" in html
    assert "</script><b>" not in html  # the user's text must not close the data block
    assert html.count("</script>") == html.count("<script")


def test_reading_skips_a_hand_mangled_row_with_a_warning(tmp_path, capsys):
    path = tmp_path / "progress.md"
    progress.add_round(path, **ROUND)
    path.write_text(path.read_text(encoding="utf-8").replace("| partial |", "| partial |\n| 2 | oops |"), encoding="utf-8")
    rounds = progress.read_rounds(path)
    assert len(rounds) == 1
    assert "skipped" in capsys.readouterr().err
