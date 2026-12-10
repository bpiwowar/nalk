"""The source tools: annotations, API index, spacing, outline helpers."""

from __future__ import annotations

from cathedra_slides.annot import find_annot_calls, pick_annot_call, set_annot_args
from cathedra_slides.work import find_markers, set_work_state
from cathedra_slides.apidoc import api_markdown
from cathedra_slides.outline import fmt_minutes, parse_duration
from cathedra_slides.spacing import space_slides


def test_annot_rewrite():
    src = '#annot("x", dx: 1pt)[a]\n// annot("y")\n#annot("y", id: "z",\n  width: 3pt,\n)[b]\n'
    calls = find_annot_calls(src)
    assert [c.key for c in calls] == ["x", "y", "z"]  # (comments are not skipped)
    out = set_annot_args(src, calls[0], {"dx": "5pt", "dy": "2pt"})
    assert out.startswith('#annot("x", dx: 5pt, dy: 2pt)[a]')
    call = pick_annot_call(out, "z")
    out = set_annot_args(out, call, {"dx": "1.5pt"})
    assert "width: 3pt, dx: 1.5pt,\n)" in out
    assert "no annot" in pick_annot_call(src, "nope")


def test_api_index():
    md = api_markdown()
    assert md.startswith("# API index")
    assert (
        "## packages/local/cathedra/0.2.0/slides.typ" in md and "#### interactive" in md
    )


def test_spacing_idempotent():
    src = "= A\n=== B\ntext\n=== C\n"
    once = space_slides(src)
    assert space_slides(once) == once
    assert "\n\n\n=== C" in once


def test_durations():
    assert parse_duration("2h30") == 150
    assert parse_duration("90") == 90
    assert fmt_minutes(150) == "2h30"
    assert fmt_minutes(45) == "45 min"
    assert fmt_minutes(7.5) == "7.5 min"


def test_work_state():
    src = (
        "=== One\n\n#to-check()\nbody\n"
        '=== Two\n#todo("fix \\"it\\"")\nbody\n'
        "=== Three\nbody\n"
    )
    # replace, keeping the note
    out, line = set_work_state(src, 1, 5, "todo")
    assert "#todo()\nbody\n=== Two" in out and line == 3
    # replace with a new note (escaped)
    out, _ = set_work_state(src, 5, 8, "check", 'a "b"')
    assert '#to-check("a \\"b\\"")' in out
    # switch kind, note kept
    out, _ = set_work_state(src, 5, 8, "check")
    assert '#to-check("fix \\"it\\"")' in out
    # remove: the whole line goes
    out, line = set_work_state(src, 1, 5, "none")
    assert out.startswith("=== One\n\nbody\n") and line is None
    # add after the heading
    out, line = set_work_state(src, 8, float("inf"), "todo", "later")
    assert out.endswith('=== Three\n#todo("later")\nbody\n') and line == 9
    # empty note
    out, _ = set_work_state(src, 5, 8, "todo", "")
    assert "=== Two\n#todo()\n" in out
    assert isinstance(set_work_state(src, 1, 5, "bogus"), str)
    assert [m.kind for m in find_markers(src)] == ["check", "todo"]


def test_wip(tmp_path, capsys):
    """While cathedra's .wip is fresh, its changes wait; then all at once."""
    from cathedra_slides.paths import REPO, WIP_MAX_AGE, wip_active, wip_gate

    wip = tmp_path / ".wip"
    assert not wip_active(wip)
    wip.touch()
    t = wip.stat().st_mtime
    assert wip_active(wip, now=t + 60)
    assert not wip_active(wip, now=t + WIP_MAX_AGE + 1)  # forgotten: ignored
    assert "ignoring" in capsys.readouterr().out

    engine, deck = (
        REPO
        / "lib/cathedra-slides/src/cathedra_slides/typst/packages/local/cathedra"
        / "0.2.0/slides.typ",
        tmp_path / "a.typ",
    )
    held: set = set()
    assert wip_gate({engine, deck}, held, active=True) == {deck}
    assert wip_gate(set(), held, active=True) == set()
    assert wip_gate({deck}, held, active=False) == {deck, engine}
    assert not held


def test_passthrough_commands_run_their_module():
    """`cathedra images`, `sync-makefile`...: each runs its module's main."""
    from typer.testing import CliRunner

    from cathedra_slides.cli import app

    for name in ("sync-makefile", "unused-media", "install-vscode", "images"):
        r = CliRunner().invoke(app, [name, "--help"])
        assert r.exit_code == 0, (name, r.output, r.exception)
