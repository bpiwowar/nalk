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


@app.command("build")
def build_cmd(
    out: Annotated[Path, typer.Option("--out", help="the site's root directory")],
    course: CourseOpt = None,
    site: Annotated[
        Optional[str], typer.Option("--site", help="the site (default: main)")
    ] = None,
    decks: Annotated[
        str, typer.Option("--decks", help="the decks' directory in the site")
    ] = "slides",
) -> None:
    """The practice page, OUT/<quiz.url>/index.html (the site build writes it
    too)."""
    from nalk.cli import select_site

    from .page import write_page

    c = _course(course)
    dest = write_page(c, select_site(c, site, None), out, decks)
    if dest is None:
        print(
            "no practice page for this site: no quiz directory (quiz.root), the site "
            "leaves the quiz out (quiz.tags), or no question for it",
            file=sys.stderr,
        )
        raise typer.Exit(2)
    print(dest)


@app.command("serve")
def serve_cmd(
    course: CourseOpt = None,
    port: Annotated[int, typer.Option("--port", help="the port (127.0.0.1)")] = 8770,
) -> None:
    """The editor: review, correct, mark checked and write questions, on
    http://127.0.0.1:PORT/ (writes the files, keeping their comments)."""
    try:
        from .serve import serve
    except ImportError:
        print("the editor needs nalk-quiz[serve] (aiohttp)", file=sys.stderr)
        raise typer.Exit(2)
    c, s, _bank = _load(course)
    print(f"quiz editor on http://127.0.0.1:{port}/ ({s.root}) — Ctrl-C to stop")
    serve(c, s, port)


exam_app = typer.Typer(
    help="Exams: a random copy per student, its papers, the scanned sheets.",
    no_args_is_help=True,
)
app.add_typer(exam_app, name="exam")
ExamDir = Annotated[Path, typer.Argument(help="the exam's directory (exam.yaml)")]


def _exam(path: Path, course: Path | None):
    from .exam import ExamError, load_spec

    c, s, bank = _load(course)
    try:
        spec = load_spec(path)
    except ExamError as e:
        print(e, file=sys.stderr)
        raise typer.Exit(2)
    if bank.errors:
        for p in bank.errors:
            print(p, file=sys.stderr)
        print("the bank has errors (nalk quiz check)", file=sys.stderr)
        raise typer.Exit(1)
    return c, s, bank, spec


@exam_app.command("sample")
def exam_sample(
    exam: ExamDir,
    course: CourseOpt = None,
    force: Annotated[
        bool, typer.Option("--force", help="draw again over copies.json")
    ] = False,
    allow_unchecked: Annotated[
        bool, typer.Option("--allow-unchecked", help="draw unchecked questions too")
    ] = False,
) -> None:
    """Draw the copies into EXAM/copies.json (reproducible: the seed)."""
    from .exam import ExamError, sample, usage, write_copies

    _c, _s, bank, spec = _exam(exam, course)
    try:
        data = sample(spec, bank, allow_unchecked)
        f = write_copies(spec, data, force)
    except ExamError as e:
        print(e, file=sys.stderr)
        raise typer.Exit(1)
    use = usage(data)
    print(
        f"{f}: {len(data['copies'])} copies of "
        f"{len(data['copies'][0]['questions'])} questions, from {len(use)} questions "
        f"(each used {min(use.values())} to {max(use.values())} times)"
    )


@exam_app.command("build")
def exam_build(
    exam: ExamDir,
    course: CourseOpt = None,
    part: Annotated[
        Optional[list[str]],
        typer.Option("--part", help="subjects, sheets, print, corrige (default: all)"),
    ] = None,
) -> None:
    """The papers, EXAM/build/: subjects.pdf, sheets.pdf, print.pdf (each copy's
    subject and answer sheet), corrige.pdf; layout.json for the scan."""
    from .exam import PARTS, ExamError, build, changed_questions, read_copies

    _c, _s, bank, spec = _exam(exam, course)
    try:
        changed = changed_questions(read_copies(spec), bank)
        if changed:
            print(
                "warning: changed since the copies were drawn: " + ", ".join(changed),
                file=sys.stderr,
            )
        parts = part or list(PARTS)
        if "print" in parts and "sheets" not in parts:
            parts.append("sheets")  # layout.json
        build(spec, bank, parts, log=lambda m: print(m, file=sys.stderr))
    except ExamError as e:
        print(e, file=sys.stderr)
        raise typer.Exit(1)


def _scan_script() -> Path:
    from importlib import resources

    return Path(str(resources.files("nalk_quiz").joinpath("scan_sheets.py")))


def _run_scan(*args: str) -> None:
    import shutil
    import subprocess

    uv = shutil.which("uv")
    if uv is None:
        print("reading the scans needs uv (its own environment)", file=sys.stderr)
        raise typer.Exit(2)
    r = subprocess.run([uv, "run", "--quiet", "--script", str(_scan_script()), *args])
    if r.returncode:
        raise typer.Exit(r.returncode)


def _grade(spec, bank) -> None:
    from .grade import grade, write_outputs

    scan_dir = spec.dir / "scan"
    results, general = grade(spec, bank, scan_dir)
    marks = write_outputs(spec, bank, scan_dir, results, general)
    if marks["copies"]:
        _run_scan(
            "annotate",
            str(spec.build_dir / "layout.json"),
            str(scan_dir),
            str(scan_dir / "marks.json"),
        )
    n_issues = len(general) + sum(len(r.issues) for r in results)
    done = [r for r in results if not r.absent]
    print(
        f"{len(done)} copies graded: {scan_dir / 'results.csv'}; "
        f"annotated copies in {scan_dir / 'annotated'}/"
    )
    if n_issues:
        print(f"{n_issues} item(s) to review: {scan_dir / 'review.html'}")


@exam_app.command("scan")
def exam_scan(
    exam: ExamDir,
    scans: Annotated[list[Path], typer.Argument(help="scanned PDFs or images")],
    course: CourseOpt = None,
) -> None:
    """Read the scanned answer sheets, then grade them (EXAM/scan/): the
    results, the annotated copies, what to review."""
    _c, _s, bank, spec = _exam(exam, course)
    layout = spec.build_dir / "layout.json"
    if not layout.is_file():
        print(f"no {layout}: `nalk quiz exam build` first", file=sys.stderr)
        raise typer.Exit(2)
    out = spec.dir / "scan"
    out.mkdir(exist_ok=True)
    _run_scan("read", str(layout), str(out), *[str(p) for p in scans])
    _grade(spec, bank)


@exam_app.command("grade")
def exam_grade(exam: ExamDir, course: CourseOpt = None) -> None:
    """Grade again from what was read (EXAM/scan/readings.json), with the
    corrections (EXAM/scan/corrections.yaml)."""
    _c, _s, bank, spec = _exam(exam, course)
    _grade(spec, bank)


class QuizKind:
    """The kind `quiz`: a resource per category; the practice page, written
    into the site (`write_site`)."""

    name = "quiz"
    variants = ("student",)

    def _data(self, course, site, decks: str = "slides"):
        from .bank import load_bank
        from .page import page_data
        from .settings import settings
        from .targets import scan

        s = settings(course)
        if s is None or not s.in_site(site):
            return None, None
        bank = load_bank(s.root, s.scale)
        return s, page_data(course, site, s, bank, scan(s.slides, s.practicals), decks)

    def resources(self, course, site):
        from nalk.kinds import Link, Resource

        s, data = self._data(course, site)
        if data is None:
            return []
        return [
            Resource(
                kind=self.name,
                id=c["id"],
                title=c["title"],
                summary=f"{c['n']} question(s)",
                links=[Link("quiz", f"{s.url}#cat={c['id']}")],
                variants=self.variants,
                extra={"lecture": c["lecture"], "questions": c["n"]},
            )
            for c in data["categories"]
        ]

    def site_entries(self, ctx):
        from nalk.kinds import SiteEntries

        s, data = self._data(ctx.course, ctx.site, ctx.decks or "slides")
        if data is None or not data["questions"]:
            return SiteEntries()
        return SiteEntries(
            data={
                "quiz": {
                    "url": s.url,
                    "questions": len(data["questions"]),
                    "categories": data["categories"],
                }
            }
        )

    def lecture_entries(self, ctx, lectures):
        """Each lecture's categories: {id, title, n, url} (`lec.quiz`)."""
        s, data = self._data(ctx.course, ctx.site, ctx.decks or "slides")
        cats = data["categories"] if data else []
        return [
            [
                {**c, "url": f"{s.url}#cat={c['id']}"}
                for c in cats
                if c["lecture"] == lec.id
            ]
            for lec in lectures
        ]

    def site_files(self, course):
        from .settings import settings

        s = settings(course)
        return sorted(s.root.glob("*.y*ml")) if s else []

    def write_site(self, ctx, out: Path) -> bool:
        """The practice page, in the site (`out`: its root)."""
        from .page import write_page

        dest = write_page(ctx.course, ctx.site, out, ctx.decks or "slides")
        if dest:
            print(f"[site] {dest.relative_to(out)}")
        return True


class QuizPlugin:
    name = "quiz"
    help = "multiple-choice questions (nalk quiz)"
    kinds = (QuizKind(),)

    def register(self, app_: typer.Typer) -> None:
        app_.add_typer(app, name="quiz")


plugin = QuizPlugin()
