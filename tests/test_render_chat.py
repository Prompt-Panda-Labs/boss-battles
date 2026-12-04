"""Tests for replaying a real transcript as a chat video: timing first, the browser and ffmpeg are boundaries."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "video"))

import render_chat as rc  # noqa: E402

FPS = 30


def _turns(reply_words=90):
    return [{"speaker": "employee", "text": "I'd like to ask for a raise.", "read": None},
            {"speaker": "boss", "text": " ".join(["word"] * reply_words), "read": ["wiki/index.md"]}]


def test_a_boss_reply_stays_on_screen_long_enough_to_read_at_the_set_pace():
    pace = rc.Pace(read_wps=4.5)
    timeline = rc.build_timeline(_turns(90), fps=FPS, pace=pace)
    full = " ".join(["word"] * 90)
    held = sum(n for state, n in timeline
               if state["messages"] and state["messages"][-1]["text"] == full)
    assert held >= 90 / 4.5 * FPS


def test_the_employee_line_is_typed_out_before_it_is_sent():
    timeline = rc.build_timeline(_turns(), fps=FPS)
    typed = [state["typing"] for state, _ in timeline if state["typing"]]
    assert typed and typed[-1] == "I'd like to ask for a raise."
    assert all(b.startswith(a) for a, b in zip(typed, typed[1:]))  # grows a little each frame
    first_sent = next(i for i, (s, _) in enumerate(timeline) if s["messages"])
    last_typing = max(i for i, (s, _) in enumerate(timeline) if s["typing"])
    assert last_typing < first_sent


def test_pages_the_boss_opened_join_the_panel_one_by_one_before_its_reply_appears():
    turns = _turns()
    turns[1]["read"] = ["wiki/index.md", "wiki/levels/level-2.md", "wiki/objections/no-budget-right-now.md"]
    timeline = rc.build_timeline(turns, fps=FPS)
    counts = [len(state["trail"]) for state, _ in timeline]
    assert counts == sorted(counts) and counts[-1] == 3
    reply_shown = next(i for i, (s, _) in enumerate(timeline) if any(m["who"] == "boss" for m in s["messages"]))
    assert len(timeline[reply_shown][0]["trail"]) == 3
    assert timeline[-1][0]["trail"][0] == {"path": "wiki/index.md", "turn": 1}


def test_a_whisper_line_is_split_from_the_boss_reply_and_kept_word_for_word():
    turns = _turns()
    turns[1]["text"] = "Whisper: Lead with the number, then the evidence.\n\nThanks. What is the number based on?"
    final = rc.build_timeline(turns, fps=FPS)[-1][0]["messages"][-1]
    assert final == {"who": "boss", "whisper": "Lead with the number, then the evidence.",
                     "text": "Thanks. What is the number based on?"}


def test_the_reply_streams_in_word_by_word_and_ends_exactly_as_generated():
    text = "Thanks for raising it.\n\n- One: the budget.\n- Two: the timing."
    turns = [{"speaker": "boss", "text": text, "read": []}]
    shown = [s["messages"][-1]["text"] for s, _ in rc.build_timeline(turns, fps=FPS) if s["messages"]]
    assert len(set(shown)) > 3 and all(text.startswith(part) for part in shown)
    assert shown[-1] == text  # line breaks and list markers survive streaming


def test_each_distinct_screen_is_drawn_once_and_repeated_for_its_frames():
    timeline = [({"a": 1}, 3), ({"a": 1}, 2), ({"a": 2}, 1)]
    drawn, written = [], []
    total = rc.render_frames(timeline, draw=lambda s: drawn.append(s) or f"png{s['a']}", write=written.append)
    assert drawn == [{"a": 1}, {"a": 2}]
    assert written == ["png1"] * 5 + ["png2"] and total == 6


def test_a_reply_too_long_for_the_screen_pans_from_its_top_to_its_bottom_while_held():
    long = [{"speaker": "boss", "text": " ".join(["word"] * 300), "read": []}]
    pans = [s["pan"] for s, _ in rc.build_timeline(long, fps=FPS)
            if s["messages"] and s["messages"][-1]["text"].count("word") == 300]
    assert pans[0] == 0.0 and pans[-1] == 1.0 and pans == sorted(pans)
    short = [{"speaker": "boss", "text": "Fine, take the day.", "read": []}]
    assert {s["pan"] for s, _ in rc.build_timeline(short, fps=FPS)} == {0.0}


def test_calculators_the_boss_ran_join_the_panel_after_the_pages_it_read():
    turns = _turns()
    turns[1]["read"], turns[1]["ran"] = ["wiki/index.md"], ["scripts/pay_gap.py"]
    trail = rc.build_timeline(turns, fps=FPS)[-1][0]["trail"]
    assert [p["path"] for p in trail] == ["wiki/index.md", "scripts/pay_gap.py"]


def test_an_end_card_holds_after_the_last_reply_for_the_given_seconds():
    timeline = rc.build_timeline(_turns(), fps=FPS, end_card_s=6)
    last, frames = timeline[-1]
    assert last["endcard"] is True and frames == 6 * FPS
    assert not any(s.get("endcard") for s, _ in timeline[:-1])


def test_a_whisper_counts_toward_reading_time_and_no_reply_holds_longer_than_the_cap():
    pace = rc.Pace(read_wps=4.0, max_hold_s=30.0, min_hold_s=0.1)
    plain = [{"speaker": "boss", "text": " ".join(["word"] * 40), "read": []}]
    whispered = [{"speaker": "boss", "text": "Whisper: " + " ".join(["tip"] * 12) + "\n\n" + " ".join(["word"] * 40),
                  "read": []}]
    held = lambda turns: sum(n for s, n in rc.build_timeline(turns, fps=FPS, pace=pace)
                             if s["messages"] and s["messages"][-1]["text"].count("word") == 40)
    assert held(whispered) >= held(plain) + 12 / 4.0 * FPS - 1
    huge = [{"speaker": "boss", "text": " ".join(["word"] * 1000), "read": []}]
    total = sum(n for s, n in rc.build_timeline(huge, fps=FPS, pace=pace) if s["messages"])
    assert total <= 31 * FPS + 1000 / pace.stream_wps * FPS


def test_files_outside_the_skill_folder_are_left_off_the_panel():
    turns = _turns()
    turns[1]["read"] = ["wiki/index.md", "C:/Users/someone/elsewhere/wiki/stories/x.md", "[local path removed]/y.md"]
    trail = rc.build_timeline(turns, fps=FPS)[-1][0]["trail"]
    assert [p["path"] for p in trail] == ["wiki/index.md"]


def test_the_poster_is_the_screen_showing_at_the_chosen_point_of_the_video():
    timeline = [({"a": 1}, 10), ({"a": 2}, 10), ({"a": 3}, 80)]
    assert rc.state_at(timeline, 0.05) == {"a": 1}
    assert rc.state_at(timeline, 0.15) == {"a": 2}
    assert rc.state_at(timeline, 0.99) == {"a": 3}
