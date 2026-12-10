# ruff: noqa: T201
"""The notebooks plugin of `cathedra` (entry point `cathedra.plugins`:
notebooks): the kind `practicals` (`PracticalsKind`), and the commands
`cathedra notebooks ...`.

The course's pages get `data.practicals` from it: the manifest of the
practicals the site hands out (cathedra_notebooks.manifest), which a course
used to write with `make manifest` and name in `site.data` (a `site.data`
file of that name still wins: cathedra.site). Where the practicals are:
cathedra_notebooks.practicals.

The notebooks themselves are still built by make (tp.mk): `build` runs it.

Loading this module stays cheap: what it needs is imported on use.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Annotated, Optional

import typer


class PracticalsKind:
    name = "practicals"
    variants = ("student", "teacher", "solution")

    def resources(self, course, site):
        from cathedra.kinds import Link, Resource, Section

        from . import practicals as pr
        from .header import display_name, metadata_value
        from .outline import extract_items

        lay = pr.layout(course)
        if lay is None:
            return []
        manifest = pr.manifest(course, site, lay=lay) or {}
        refs = {p.id: p for p in course.practicals()}
        out = []
        for entry in manifest.get("practicals", []):
            source = lay.sources / f"{entry['id']}.py"
            ref = refs.get(entry["id"])
            links = [
                Link(
                    f["label"],
                    manifest["baseUrl"] + f["path"],
                    "teacher"
                    if f.get("teacher")
                    else "solution"
                    if f.get("solution")
                    else "student",
                    f.get("url"),
                )
                for f in entry["files"]
            ]
            sections = [
                Section(i.text, i.level)
                for i in extract_items(source)
                if i.kind == "header"
            ]
            solution = any(f.get("solution") for f in entry["files"])
            out.append(
                Resource(
                    kind=self.name,
                    id=entry["id"],
                    title=display_name(source, "practical_name"),
                    summary=metadata_value(source, "practical_description"),
                    dev=bool(ref and ref.dev),
                    sections=sections,
                    links=links,
                    variants=self.variants if solution else self.variants[:2],
                    source=source,
                    extra={
                        "lecture": ref.lecture.id if ref and ref.lecture else None,
                        "optional": bool(ref and ref.optional),
                        "solution": solution,
                    },
                )
            )
        return out

    def site_entries(self, ctx):
        from cathedra.kinds import SiteEntries

        from . import practicals as pr

        manifest = pr.manifest(ctx.course, ctx.site)
        return SiteEntries(data={"practicals": manifest} if manifest else {})

    def site_files(self, course) -> list[Path]:
        from . import practicals as pr

        lay = pr.layout(course)
        return pr.source_files(lay) if lay else []

    def build(self, course, variant: str, ids=None) -> bool:
        """`make <variant>` in the practicals' directory (tp.mk)."""
        from . import practicals as pr

        lay = pr.layout(course)
        if lay is None:
            return True
        return subprocess.run(["make", "-C", str(lay.root), variant]).returncode == 0

    def outputs(self, course, variant: str) -> list[Path]:
        """The notebooks `make <variant>` writes (student/teacher/solution
        trees of the default layout: tp.mk's DESTDIR_TP, TEACHER_DIR...
        may differ)."""
        from . import practicals as pr

        lay = pr.layout(course)
        if lay is None:
            return []
        base = {"student": "student", "teacher": "teacher"}.get(
            variant, f"student/{lay.solution_dir or 'solution'}"
        )
        manifest = pr.manifest(course, course.site("dev"), lay=lay) or {}
        return [
            lay.root / base / sub / f"{p['id']}.ipynb"
            for p in manifest.get("practicals", [])
            for sub in (lay.local, lay.colab)
        ]


# ------------------------------------------------------------------ commands
app = typer.Typer(
    help="The practicals (Python notebooks): manifest, schedule.",
    no_args_is_help=True,
)

CourseOpt = Annotated[
    Optional[Path],
    typer.Option(
        "--course",
        help="the course file (default: $CATHEDRA_COURSE, $SLIDES_SCHEDULE, "
        "else course.yaml here or above)",
    ),
]


def _course(path: Path | None):
    from cathedra.course import find_course_file, load_course

    f = path or find_course_file()
    if f is None or not Path(f).is_file():
        print("no course file (course.yaml): give --course", file=sys.stderr)
        raise typer.Exit(2)
    return load_course(f)


@app.command("manifest")
def manifest_cmd(
    course: CourseOpt = None,
    site: Annotated[
        Optional[str],
        typer.Option(
            "--site", help="the site's (course.yaml's `sites:`; default: main)"
        ),
    ] = None,
    dev: Annotated[
        bool, typer.Option("--dev", help="the dev site's (= --site dev)")
    ] = False,
    today: Annotated[
        Optional[str],
        typer.Option(
            "--today",
            help="the build's date, YYYY-MM-DD (solutions released from a date; "
            "default: $CATHEDRA_TODAY, else today)",
        ),
    ] = None,
    base_url: Annotated[
        str,
        typer.Option(
            "--base-url",
            help="the manifest's baseUrl (default: none, as `make manifest`; "
            "the site uses `practical.url`)",
        ),
    ] = "",
    output: Annotated[
        Optional[Path], typer.Option("--output", "-o", help="write it there")
    ] = None,
) -> None:
    """The practicals' manifest (JSON): what `make manifest` writes."""
    import json

    from cathedra.cli import select_site

    from . import manifest as mf
    from . import practicals as pr

    c = _course(course)
    m = pr.manifest(c, select_site(c, site, dev, today), base_url=base_url)
    if m is None:
        print("no practicals in this course", file=sys.stderr)
        raise typer.Exit(1)
    if output:
        changed = mf.write_if_changed(output, m)
        state = "written" if changed else "unchanged"
        print(f"{output}: {len(m['practicals'])} practicals, {state}")
    else:
        print(json.dumps(m, indent=2, ensure_ascii=False))


@app.command("schedule")
def schedule_cmd(
    course: CourseOpt = None,
    mode: Annotated[
        str,
        typer.Argument(help="order, dev (held back), solutions, groups or audience"),
    ] = "order",
    site: Annotated[
        Optional[str],
        typer.Option("--site", help="the site (default: main)"),
    ] = None,
    today: Annotated[
        Optional[str], typer.Option("--today", help="the build's date, YYYY-MM-DD")
    ] = None,
) -> None:
    """The practicals of the schedule, for make (ORDER, DEV, SOLUTIONS)."""
    from cathedra.cli import select_site

    from .schedule import MODES, text

    if mode not in MODES:
        print(f"{mode}: one of {', '.join(MODES)}", file=sys.stderr)
        raise typer.Exit(2)
    c = _course(course)
    print(text(c, mode, select_site(c, site, False, today)))


class NotebooksPlugin:
    name = "notebooks"
    help = None
    kinds = (PracticalsKind(),)

    def register(self, app_: typer.Typer) -> None:
        app_.add_typer(app, name="notebooks")


plugin = NotebooksPlugin()
