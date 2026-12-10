"""The course's schedule, as the practicals' Makefile reads it (tp.mk's ORDER,
DEV, SOLUTIONS, `outline --groups`), from the core's course model
(cathedra.course)::

    python -m cathedra_notebooks.schedule ../course.yaml              # ORDER
    python -m cathedra_notebooks.schedule --dev ../course.yaml        # DEV
    python -m cathedra_notebooks.schedule --solutions ../course.yaml  # SOLUTIONS
    python -m cathedra_notebooks.schedule --groups ../course.yaml     # JSON

The same output as the `scripts/course_order.py` courses carried (blank
separated names; `--groups`: `[{title, names}]`, the lectures with
practicals, `names` as written), so a Makefile switches by changing the
command only:

    ORDER     := $(shell $(PYTHON) python -m cathedra_notebooks.schedule $(COURSE_YAML))
    DEV       := $(shell $(PYTHON) python -m cathedra_notebooks.schedule --dev $(COURSE_YAML))
    SOLUTIONS := $(shell $(PYTHON) python -m cathedra_notebooks.schedule --solutions $(COURSE_YAML))

`cathedra notebooks schedule` prints the same.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from cathedra.course import Course

MODES = ("order", "dev", "solutions", "groups")


def text(course: Course, mode: str = "order") -> str:
    if mode == "groups":
        return json.dumps(course.practical_groups(), indent=2, ensure_ascii=False)
    names = {
        "order": course.practical_order,
        "dev": course.dev_practicals,
        "solutions": course.released_solutions,
    }[mode]()
    return " ".join(names)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m cathedra_notebooks.schedule",
        description="The practicals of the course schedule, for make",
    )
    group = parser.add_mutually_exclusive_group()
    for mode in MODES[1:]:
        group.add_argument(f"--{mode}", dest="mode", action="store_const", const=mode)
    parser.add_argument("course", help="the course file (course.yaml)")
    args = parser.parse_args(argv)
    print(text(Course.load(args.course), args.mode or "order"))  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
