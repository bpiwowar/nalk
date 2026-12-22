"""The course's schedule, as the practicals' Makefile reads it (tp.mk's ORDER,
DEV, SOLUTIONS, `outline --groups`), from the core's course model
(nalk.course) and its sites (nalk.sites)::

    python -m nalk_notebooks.schedule ../course.yaml              # ORDER
    python -m nalk_notebooks.schedule --held-back ../course.yaml  # DEV
    python -m nalk_notebooks.schedule --solutions ../course.yaml  # SOLUTIONS
    python -m nalk_notebooks.schedule --groups ../course.yaml     # JSON
    python -m nalk_notebooks.schedule --audience --site ta ../course.yaml
    python -m nalk_notebooks.schedule --sites ../course.yaml      # names

The same output as the `scripts/course_order.py` courses carried (blank
separated names; `--groups`: `[{title, names}]`, the lectures with
practicals, `names` as written), so a Makefile switches by changing the
command only:

    ORDER     := $(shell $(PYTHON) python -m nalk_notebooks.schedule $(COURSE_YAML))
    DEV       := $(shell $(PYTHON) python -m nalk_notebooks.schedule --held-back $(COURSE_YAML))
    SOLUTIONS := $(shell $(PYTHON) python -m nalk_notebooks.schedule --solutions $(COURSE_YAML))

`--site NAME` (default `main`): the site whose selection is printed;
`--held-back` prints the practicals it holds back (main: the ones tagged
`dev`; tp.mk's DEV), `--solutions` those whose solution it hands out (dates
evaluated on `--today`, else $NALK_TODAY, else today), `--audience` its
audience (student, teacher), `--deploy` where its practicals are deployed
(the site's `deploy`, with the practicals' `url` under it; empty: unset),
`--sites` the course's sites (names; tp.mk's per-site targets). The order and the groups are the course's,
whatever the site. tp.mk's site builds (`make rsync SITE=ta`) pass
`--site` themselves when COURSE_YAML is set.

`nalk notebooks schedule` prints the same.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from nalk.course import Course
from nalk.sites import Site, SiteError

MODES = ("order", "held-back", "solutions", "groups", "audience", "deploy", "sites")


def deploy(course: Course, site: Site) -> str:
    """Where the site's practicals are deployed: its `deploy` (host:path),
    with the practicals' `url` (`practicals:`, default `practical/`) under
    it; empty when the site says nothing."""
    root = site.deploy.rstrip("/")
    if not root:
        return ""
    url = str(course.settings("practicals").get("url", "practical/") or "")
    url = url.strip("/")
    return f"{root}/{url}" if url and "://" not in url else root


def text(course: Course, mode: str = "order", site: Site | None = None) -> str:
    if mode == "groups":
        return json.dumps(course.practical_groups(), indent=2, ensure_ascii=False)
    if mode == "sites":
        return "\n".join(course.sites())
    site = site or course.site()
    if mode == "audience":
        return site.audience.value
    if mode == "deploy":
        return deploy(course, site)
    names = {
        "order": course.practical_order,
        "held-back": lambda: course.held_back(site),
        "solutions": lambda: course.released_solutions(site),
    }[mode]()
    return " ".join(names)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m nalk_notebooks.schedule",
        description="The practicals of the course schedule, for make",
    )
    group = parser.add_mutually_exclusive_group()
    for mode in MODES[1:]:
        group.add_argument(f"--{mode}", dest="mode", action="store_const", const=mode)
    group.add_argument(
        "--lecture", metavar="ID", help="the practicals of one lecture, by its id"
    )
    parser.add_argument("--site", help="the site (default: main)")
    parser.add_argument("--today", help="the build's date, YYYY-MM-DD (default: today)")
    parser.add_argument("course", help="the course file (course.yaml)")
    args = parser.parse_args(argv)
    course = Course.load(args.course)
    if args.lecture:
        lectures = {lec.id: lec for lec in course.lectures if lec.id}
        if args.lecture not in lectures:
            parser.error(f"no lecture {args.lecture!r} (known: {', '.join(lectures)})")
        print(" ".join(p.id for p in lectures[args.lecture].practicals))  # noqa: T201
        return 0
    try:
        site = course.site(args.site, args.today)
    except SiteError as e:
        parser.error(str(e))
    print(text(course, args.mode or "order", site))  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
