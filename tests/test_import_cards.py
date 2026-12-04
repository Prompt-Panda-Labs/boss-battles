"""Tests for turning research story cards into one file per story."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

import import_research_cards as imp  # noqa: E402

NOTES = '''## Story cards

### Level 1: annual leave and first asks as a new hire

### "It's too early to approve" (Level 1, Singapore)
- Situation: Employee wanting to book flights.
- The ask: Leave approval months in advance.
- What the boss said (objection or response): Not yet, "too far in advance".
- What happened next / outcome: Not reported.
- Quote: none usable.
- Source: [tisg-leave-too-early-2024] https://theindependent.sg/employee-asks-is-it-normal, 2024-05-12, read in full (write-up of a Reddit post)

### Asked for S$500, got a raise (Level 2, Singapore, outcome: yes)
- Situation: Analyst, 3 years in.
- The ask: S$500 more.
- What the boss said: Fair, approved from next month.
- What happened: Got it.
- What the employee did that worked: Brought two job ads.
- Quote: "Bring the job ads."
- Source: [ms-raise-yes-2025] https://mustsharenews.com/raise-yes/, 2025-03-01, snippet only

## Boss objection catalogue
'''


def test_reads_each_story_card_and_skips_section_headings():
    cards = imp.parse_cards(NOTES, origin="round-1/anecdotes.md")
    assert [c["level"] for c in cards] == [1, 2]
    first, second = cards
    assert first["title"] == "\"It's too early to approve\""
    assert first["country"] == "Singapore"
    assert first["outlet"] == "theindependent.sg"
    assert first["url"] == "https://theindependent.sg/employee-asks-is-it-normal"
    assert first["date"] == "2024-05-12"
    assert first["quote"] == ""
    assert second["outcome"] == "yes"
    assert second["read"] == "snippet only"
    assert second["fields"]["What the employee did that worked"] == "Brought two job ads."


def test_a_card_spanning_two_levels_files_under_the_first_and_keeps_both():
    cards = imp.parse_cards("### Fresh hire asks about pay at confirmation (Level 1/2, Singapore)\n- Situation: x\n",
                            origin="t")
    assert cards[0]["level"] == 1
    assert cards[0]["levels"] == "1/2"


def test_a_card_citing_an_earlier_cards_source_inherits_its_link():
    notes = ("### Parent (Level 1, Singapore)\n- Source: [tisg-x-2024] https://theindependent.sg/x, 2024-05-12, read in full\n"
             "### Commenter story (Level 1, Singapore)\n- Source: [tisg-x-2024], 2024-05-12, read in full (commenter)\n")
    cards = imp.parse_cards(notes, origin="t")
    assert cards[1]["url"] == "https://theindependent.sg/x"
    assert cards[1]["outlet"] == "theindependent.sg"


def test_a_source_key_defined_in_a_paragraph_lends_its_link_to_cards_that_cite_it():
    notes = ("The next cards all come from one post: [aam-x-2015] https://askamanager.org/2015/10/x.html. Advice follows.\n\n"
             "### Moving goalposts (Level 3, US)\n- Source: [aam-x-2015], 2015-10, read in full\n")
    card = imp.parse_cards(notes, origin="t")[0]
    assert card["url"] == "https://askamanager.org/2015/10/x.html"
    assert card["outlet"] == "askamanager.org"


def test_notes_after_a_semicolon_in_the_heading_become_flags_not_part_of_the_value():
    notes = ("### A (Level 2, Singapore, outcome: yes; SPONSORED BY THE EMPLOYER)\n- Situation: x\n"
             "### B (Level 3, global; evidence against, outcome: fair no with a path)\n- Situation: y\n")
    a, b = imp.parse_cards(notes, origin="t")
    assert (a["outcome"], a["flags"]) == ("yes", ["sponsored by the employer"])
    assert (b["country"], b["outcome"], b["flags"]) == ("global", "fair no with a path", ["evidence against"])


def _card(i, outlet, read="read in full", happened="Got it."):
    return {"id": f"{outlet}-{i}", "outlet": outlet, "url": f"https://{outlet}/{i}", "read": read,
            "fields": {"What happened": happened}, "date": f"2025-01-{i + 1:02d}"}


def test_no_outlet_supplies_more_than_a_quarter_and_weakest_cards_go_first():
    cards = ([_card(0, "a.sg", read="snippet only"), _card(1, "a.sg", happened="Not reported."), _card(2, "a.sg"),
              _card(3, "a.sg"), _card(4, "a.sg", read="snippet only"), _card(5, "a.sg")]
             + [_card(i, f"o{i}.sg") for i in range(4)])
    kept, dropped = imp.select_cards(cards, max_share=0.25)
    kept_a = [c for c in kept if c["outlet"] == "a.sg"]
    assert len(kept_a) / len(kept) <= 0.25
    assert {"a.sg-0", "a.sg-4", "a.sg-1"} <= {c["id"] for c, _ in dropped}  # snippet-only and unknown outcome first
    assert all(reason for _, reason in dropped)


def test_quote_fixes_apply_by_card_id_and_unmatched_fixes_are_reported():
    cards = [{"id": "c1", "quote": '"too far in advance"', "fields": {"What the boss said": 'Not yet, "too far in advance".'}}]
    fixes = [{"id": "c1", "find": "too far in advance", "replace": "too long in advance", "note": "checked 2026-12-03"},
             {"id": "c1", "find": "not on the card", "replace": "x", "note": ""}]
    unmatched = imp.apply_fixes(cards, fixes)
    assert cards[0]["quote"] == '"too long in advance"'
    assert cards[0]["fields"]["What the boss said"] == 'Not yet, "too long in advance".'
    assert unmatched == [fixes[1]]


def test_sponsored_stories_are_flagged():
    notes = "### Promoted at a bank (Level 3, Singapore, outcome: yes)\n- Situation: Sponsored content by the employer.\n"
    assert imp.parse_cards(notes, origin="t")[0]["sponsored"] is True


def test_a_sponsored_note_in_the_heading_alone_flags_the_story():
    notes = "### Promoted at a bank (Level 3, Singapore, outcome: yes; SPONSORED)\n- Situation: A bank analyst.\n"
    assert imp.parse_cards(notes, origin="t")[0]["sponsored"] is True


def test_outlet_names_are_lower_case():
    notes = "### X (Level 2, global)\n- Source: [yt-x-2024] https://WWW.YOURTANGO.COM/x, 2024-01-01, read in full\n"
    assert imp.parse_cards(notes, origin="t")[0]["outlet"] == "yourtango.com"


def test_writes_one_markdown_file_per_card_with_frontmatter(tmp_path):
    cards = imp.parse_cards(NOTES, origin="round-1/anecdotes.md")
    paths = imp.write_cards(cards, tmp_path)
    assert len(paths) == 2
    text = paths[1].read_text(encoding="utf-8")
    assert text.startswith("---\nid: ms-raise-yes-2025\n")
    assert "type: story" in text
    assert "level: 2" in text
    assert "sponsored: no\nflags: none\n" in text
    assert "- **What the employee did that worked:** Brought two job ads." in text
