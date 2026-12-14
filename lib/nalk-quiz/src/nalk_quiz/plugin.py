# ruff: noqa: T201
"""The quiz plugin of `nalk` (entry point `nalk.plugins`: quiz): the
commands `nalk quiz ...`.

Loading this module stays cheap: what a command needs is imported on use.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer

app = typer.Typer(
    help="Multiple-choice questions: check, practice page, editor, exams.",
    no_args_is_help=True,
)

CourseOpt = Annotated[
    Optional[Path],
    typer.Option(
        "--course",
        help="the course file (default: $NALK_COURSE, else course.yaml here or above)",
    ),
]


def _course(path: Path | None):
    from nalk.course import find_course_file, load_course

    f = path or find_course_file()
    if f is None or not Path(f).is_file():
        print("no course file (course.yaml): give --course", file=sys.stderr)
        raise typer.Exit(2)
    return load_course(f)


def _load(course_path: Path | None):
    """The course, its quiz settings and its bank (exits if it has none)."""
    from .bank import load_bank
    from .settings import settings

    c = _course(course_path)
    s = settings(c)
    if s is None:
        print("the course has no quiz directory (quiz.root)", file=sys.stderr)
        raise typer.Exit(2)
    return c, s, load_bank(s.root, s.scale)


@app.command("check")
def check_cmd(
    course: CourseOpt = None,
    strict: Annotated[
        bool, typer.Option("--strict", help="fail on warnings too")
    ] = False,
) -> None:
    """Check the questions: format, unique ids, answers, sources; then what
    the exams can draw from (checked questions by category and difficulty)."""
    from .stats import table
    from .targets import check_sources, scan

    c, s, bank = _load(course)
    targets = scan(s.slides, s.practicals)
    problems = bank.problems + targets.problems + check_sources(bank, targets)
    for p in problems:
        print(p, file=sys.stderr)
    print(table(bank, s.scale))
    errors = [p for p in problems if p.error or strict]
    if errors:
        print(f"{len(errors)} problem(s)", file=sys.stderr)
        raise typer.Exit(1)


class QuizPlugin:
    name = "quiz"
    help = "multiple-choice questions (nalk quiz)"
    kinds = ()

    def register(self, app_: typer.Typer) -> None:
        app_.add_typer(app, name="quiz")


plugin = QuizPlugin()
