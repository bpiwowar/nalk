"""Slide times: the log, its segments, finding slides again, #timing."""

from __future__ import annotations

import json
import multiprocessing
from pathlib import Path

from nalk_slides.build import DeckBuild
from nalk_slides.outline import allocate, plan
from nalk_slides.timing import (
    append,
    apply_deck,
    find_timings,
    fmt_duration,
    parse_duration,
    read_log,
    resolve,
    segments,
    set_timing,
)


def rec(t: str, ev: str, session="s1", deck="demo", **kw) -> dict:
    return {
        "t": f"2026-01-15T10:{t}+01:00",
        "deck": deck,
        "session": session,
        "ev": ev,
        **kw,
    }


def test_durations():
    assert parse_duration("4m30s") == 270
    assert parse_duration("45s") == 45
    assert parse_duration("1h2m") == 3720
    assert parse_duration(12) == 12
    assert parse_duration("soon") is None
    assert fmt_duration(270) == "4m30s"
    assert fmt_duration(45) == "45s"
    assert fmt_duration(3720) == "1h02m00s"


def test_segments():
    log = [
        rec("00:00", "show", title="A"),
        rec("00:15", "tick"),
        rec("01:00", "show", title="B"),
        rec("01:02", "show", title="C"),  # 2 s: paging through, dropped
        rec("02:00", "stop"),
        rec("03:00", "show", title="A"),  # shown again
        rec("03:15", "tick"),
        rec("03:30", "tick"),  # then silence: ends at the last tick
        rec("00:00", "show", session="s2", title="Z"),  # another page load
        rec("00:10", "stop", session="s2"),
    ]
    got = [(s.rec["title"], s.seconds) for s in segments(log)]
    assert got == [("A", 60), ("C", 58), ("A", 30), ("Z", 10)]
    # B lasted 2 s: dropped
    assert "B" not in [t for t, _ in got]
    assert {s.date for s in segments(log)} == {"2026-01-15"}


def test_segments_gap():
    log = [
        rec("00:00", "show", title="A"),
        rec("00:15", "tick"),
        rec("05:00", "show", title="B"),
        rec("05:20", "stop"),
    ]
    assert [(s.rec["title"], s.seconds) for s in segments(log)] == [
        ("A", 15),
        ("B", 20),
    ]


def test_resolve():
    nodes = [
        {"g": 1, "title": "Intro", "id": "intro", "src": {"file": "a.typ", "line": 3}},
        {
            "g": 2,
            "title": "Method",
            "id": "method",
            "src": {"file": "a.typ", "line": 10},
        },
        {
            "g": 3,
            "title": "Method",
            "id": "method-2",
            "src": {"file": "a.typ", "line": 40},
        },
    ]
    headings = {1: "=== Intro", 2: "=== Method", 3: "=== Method"}
    h = lambda n: headings[n["g"]]  # noqa: E731
    # the lines moved: the nearest one with that heading
    assert (
        resolve({"file": "a.typ", "line": 35, "heading": "=== Method"}, nodes, h)["g"]
        == 3
    )
    # the title changed (heading and title): by its id
    headings[1] = "=== Introduction"
    nodes[0]["title"] = "Introduction"
    assert (
        resolve(
            {
                "file": "a.typ",
                "line": 3,
                "heading": "=== Intro",
                "title": "Intro",
                "id": "intro",
            },
            nodes,
            h,
        )["g"]
        == 1
    )
    assert (
        resolve({"file": "b.typ", "line": 3, "title": "Gone", "id": "gone"}, nodes, h)
        is None
    )


def test_set_timing():
    src = "=== A\n#to-check()\nText\n=== B\nMore\n"
    out, line = set_timing(src, 1, 4, "2026-01-15", "4m30s")
    assert (
        out.startswith('=== A\n#timing("2026-01-15", "4m30s")\n#to-check()')
        and line == 2
    )
    # same day: replaced (idempotent)
    again, _ = set_timing(out, 1, 5, "2026-01-15", "5m00s")
    assert again.count("#timing") == 1 and '"5m00s"' in again
    # an earlier day: before it; a later one: after it
    two, _ = set_timing(again, 1, 5, "2025-01-10", "3m00s")
    three, _ = set_timing(two, 1, 6, "2027-01-20", "1m00s")
    assert [c.date for c in find_timings(three)] == [
        "2025-01-10",
        "2026-01-15",
        "2027-01-20",
    ]
    assert "=== B" in three and "no heading" in set_timing(
        src, 3, 4, "2026-01-15", "1s"
    )
    # an indented heading (#details[…]): the call takes its indentation
    out, _ = set_timing("#details[\n  === D\n  x\n]\n", 2, 5, "2026-01-15", "10s")
    assert '  === D\n  #timing("2026-01-15", "10s")\n' in out


def _write(path: str, n: int) -> None:
    append(
        Path(path),
        [{"t": "2026-01-15T10:00:00+01:00", "ev": "tick", "n": n, "pad": "x" * 2000}]
        * 20,
    )


def test_append_concurrent(tmp_path):
    log = tmp_path / "timings.jsonl"
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        pool.starmap(_write, [(str(log), i) for i in range(8)])
    lines = log.read_text().splitlines()
    assert len(lines) == 160 and all(json.loads(x)["ev"] == "tick" for x in lines)
    assert len(read_log(log)) == 160


def test_deck_timings(course, course_dir):
    """#timing and Touying's speaker notes reach the outline, the speaker
    view's data; recorded times are written into the sources."""
    deck_file = course_dir / "lectures" / "demo" / "demo.typ"
    src = deck_file.read_text()
    deck_file.write_text(
        src.replace("#show:", '#target("25m")\n\n#show:')
        .replace("= First part\n", '= First part\n#target("25m")\n')
        .replace(
            "=== A slide with steps\n",
            '=== A slide with steps\n#timing("2025-01-10", "3m00s")\n#speaker-note[Say hello]\n',
        )
    )
    intro_file = course_dir / "modules" / "intro" / "intro.typ"
    intro_file.write_text(
        intro_file.read_text().replace(
            "== Introduction\n", '== Introduction\n#target("25m")\n'
        )
    )
    deck = DeckBuild(course, deck_file, course_dir / "out", dev=True)
    assert deck.build_all()
    # #target: the deck's (at the top, as its #synopsis), a section's, a sub-section's
    assert deck.outline["target"] == 1500 and deck.target_warnings == []
    first = next(n for n in deck.outline["children"] if n["title"] == "First part")
    assert first["target"] == 1500
    sub = next(n for n in first["children"] if n["title"] == "Introduction")
    assert sub["target"] == 1500 and sub["budget"] == 1500
    # the slides' times: the #timing, else the estimate (2 min)
    p = plan(first, 2)
    assert p["measured"] == 1 and p["seconds"] == 180 + 120 * (p["slides"] - 1)
    steps = next(n for n in _slides(deck.outline) if n["title"] == "A slide with steps")
    assert steps["timings"] == [{"date": "2025-01-10", "seconds": 180}]
    assert steps["notes"] == ["Say hello"]
    skeleton = (course_dir / "out" / "demo" / "slides.html").read_text()
    # its 25 min shared by its 3 slides in proportion: 2 min estimated,
    # 3 min measured, 2 min estimated
    assert steps["plan"] == 1500 * 180 / 420
    # the note's text (the speaker view), and its page typeset (the 📝 panel)
    h = deck.note_svgs["Say hello"][0]
    assert (
        f'<aside class="notes"><p class="nalk-note" data-svg="{h}" ' in skeleton
        and '">Say hello</p>' in skeleton
    )
    assert "2025-01-10: 3m00s" in skeleton

    hello = next(n for n in _slides(deck.outline) if n["title"] == "Hello")
    ident = deck.slide_identity(hello["g"])
    assert (
        ident["heading"] == "=== Hello" and ident["file"] == "modules/intro/intro.typ"
    )
    # the title page: no source heading, only what it is
    assert deck.slide_identity(0) == {"kind": "title", "title": "Title"}
    log = [
        rec("00:00", "show", g=hello["g"], **ident),
        rec("00:45", "tick"),  # every 15 s, in fact
        rec("01:30", "tick"),
        rec("02:00", "show", g=steps["g"], **deck.slide_identity(steps["g"])),
        rec("02:45", "tick"),
        rec("03:00", "stop"),
        rec("05:00", "show", g=hello["g"], **ident),  # again
        rec("05:30", "stop"),
        rec("06:00", "show", title="Removed slide", file="modules/x.typ", line=3),
        rec("06:45", "tick"),
        rec("07:00", "stop"),
    ]
    report = apply_deck(course_dir, "demo", deck.outline, log)
    assert {(w["title"], w["duration"]) for w in report.written} == {
        ("Hello", "2m30s"),
        ("A slide with steps", "1m00s"),
    }
    assert [s["title"] for s in report.skipped] == ["Removed slide"]
    intro = (course_dir / "modules" / "intro" / "intro.typ").read_text()
    assert '=== Hello\n#timing("2026-01-15", "2m30s")\n' in intro
    out = deck_file.read_text()
    assert '#timing("2025-01-10", "3m00s")\n#timing("2026-01-15", "1m00s")' in out
    # applied again: nothing changes
    apply_deck(course_dir, "demo", deck.outline, log)
    assert (course_dir / "modules" / "intro" / "intro.typ").read_text() == intro
    # and the deck still compiles, with both days
    assert deck.build().ok
    steps = next(n for n in _slides(deck.outline) if n["title"] == "A slide with steps")
    assert [t["date"] for t in steps["timings"]] == ["2025-01-10", "2026-01-15"]


def _slides(outline: dict) -> list[dict]:
    out = []

    def walk(n):
        if n.get("kind") == "slide":
            out.append(n)
        for c in n.get("children") or []:
            walk(c)

    walk(outline)
    return out


def _slide(title: str, seconds: int | None = None) -> dict:
    return {
        "kind": "slide",
        "title": title,
        "types": [],
        "children": [],
        "timings": [{"date": "2026-01-15", "seconds": seconds}] if seconds else [],
    }


def _part(kind: str, title: str, children: list, target=None) -> dict:
    n = {"kind": kind, "title": title, "types": [], "children": children}
    if target is not None:
        n["target"] = target
    return n


def test_allocate():
    # slides need 60 + 120 (estimate: 2 min) | 60 + 60
    a = _part("section", "A", [_slide("a1", 60), _slide("a2")])
    b = _part("section", "B", [_slide("b1", 60), _slide("b2", 60)])
    deck = {"title": "D", "children": [a, b], "target": 600}
    assert allocate(deck, 2) == []
    # no part target: in proportion to the slides' times (180 / 120)
    assert (a["budget"], b["budget"]) == (360, 240)
    assert [s["plan"] for s in a["children"]] == [120, 240]
    # one part target: the rest takes what is left
    a["target"] = 400
    assert allocate(deck, 2) == [] and b["budget"] == 200
    assert [s["plan"] for s in b["children"]] == [100, 100]
    # targets that do not fit: a warning, the deck's 600 s shared in proportion
    b["target"] = 400
    warnings = allocate(deck, 2)
    assert len(warnings) == 1 and "add up to 13m20s" in warnings[0]
    assert (a["budget"], b["budget"]) == (360, 240)
    # no deck target: the parts' targets (else their slides' times) add up
    del deck["target"]
    assert allocate(deck, 2) == [] and deck["budget"] == 800
    # a part without a target above parts with one: theirs, no warning
    sub = _part("subsection", "S", [_slide("s1", 60)], target=300)
    c = _part("section", "C", [sub, _slide("c2", 60)])
    deck2 = {"title": "D2", "children": [c]}
    assert allocate(deck2, 2) == [] and c["budget"] == 360
