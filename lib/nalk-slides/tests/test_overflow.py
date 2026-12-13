"""The overflow markers (overflow.py): which pages overflow."""

from __future__ import annotations

from nalk_slides.overflow import marker_overflows


def _page(n: int, *markers: tuple[str, float]) -> list[dict]:
    return [{"page": n, "kind": k, "y": y} for k, y in markers]


def test_marker_overflows():
    values = [
        # ends above the bottom: fits
        *_page(1, ("bottom", 400.0), ("end", 200.0)),
        # ends below: overflows
        *_page(2, ("bottom", 400.0), ("end", 450.0)),
        # ends at the bottom, nothing filling the room: a block cut there
        *_page(3, ("bottom", 400.0), ("end", 400.0)),
        # ends at the bottom, a `1fr` space with some height: fits
        *_page(
            4,
            ("bottom", 400.0),
            ("fill-start", 300.0),
            ("fill-end", 400.0),
            ("end", 400.0),
        ),
        # ending with columns, their content above the bottom: fits
        *_page(5, ("bottom", 400.0), ("content-end", 220.0), ("end", 400.0)),
        # ending with columns, their content cut at the bottom
        *_page(6, ("bottom", 400.0), ("content-end", 400.0), ("end", 400.0)),
        # two columns: the last one, cut, decides
        *_page(
            7,
            ("bottom", 400.0),
            ("content-end", 150.0),
            ("content-end", 400.0),
            ("end", 400.0),
        ),
        # no markers for the content (a title slide)
        *_page(8, ("bottom", 400.0)),
    ]
    out = marker_overflows(values)
    assert sorted(out) == [2, 3, 6, 7]
    assert "by 50.0pt" in out[2]
    assert "cut at the bottom" in out[6]
