"""The practicals of a course, as the core sees them (cathedra.course).

Where they are, and how they are published, from the course file's
`practical:` block (every key optional)::

    practical:
      solution: false         # solutions handed out by default (the core's)
      root: pratical          # the practicals' directory (Makefile, pyproject)
      sources: sources        # their sources, in it (tp.mk's SOURCES_DIR)
      url: practical/         # where the site serves them, from its root
      bundle: tp-uv.zip       # the students' archive, in the student tree (ZIP)
      solutionBundle: null    # the solutions' archive, likewise (SOLUTION_ZIP)
      solutionDir: solution   # the solutions, in the student tree; "" for none
      teacherDir: teacher     # a teacher's site: the teacher notebooks, in it
      exercises: exercises    # the Typst exercise sheets, in root (EXERCISES_DIR)
      colabGit: {url: ..., branch: main}   # GIT_PUBLISH_URL / _BRANCH

The paths of the student tree must agree with the practicals' Makefile
(tp.mk's variables in parentheses): they say where `make rsync` puts the
files, and the site links to them. The defaults are tp.mk's, except
`solutionDir` (tp.mk's SOLUTION_DIR is outside the student tree by default:
no solutions listed) and `url`, the layout of a course site whose
practicals are in `practical/` next to its pages (the cs-lab contract,
docs/release-format.md).

Without `root`, the first of `practical/`, `pratical/`, `practicals/`,
`notebooks/` and the course file's own directory that has a pyproject.toml
with a `[tool.cathedra-notebooks]` (or the former
`[tool.jupytext-notebook-helper]`) table, else a `sources/` directory of
`.py` files. No such directory: the course has no practicals.

What the core decides for each site (cathedra.course, cathedra.sites), and
the make build reads too (ORDER, DEV, SOLUTIONS: see
`cathedra_notebooks.schedule`): the order, the practicals a site holds back
(main: the `dev` ones), the solutions it hands out (by the course, a date, the
site's `solutions:`). What the sources' headers say (`publish:`,
`solution:`) still wins, as in the make build (cathedra_notebooks.selection).

A teacher's site (`audience: teacher`) lists the teacher notebooks too
(`teacherDir`, under the site's student tree: tp.mk builds them there for
such a site), each marked `"teacher": true` in the manifest.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cathedra.course import Course
from cathedra.sites import Site, as_site

#: where the practicals are looked for, from the course file's directory
CANDIDATES = ("practical", "pratical", "practicals", "notebooks", ".")
#: the tables of the practicals' pyproject.toml that mark them
TABLES = ("cathedra-notebooks", "jupytext-notebook-helper")


@dataclass
class Layout:
    """Where a course's practicals are, and where they are published."""

    root: Path
    sources: Path
    url: str = "practical/"
    bundle: str | None = "tp-uv.zip"
    solution_bundle: str | None = None
    solution_dir: str | None = "solution"
    teacher_dir: str = "teacher"
    exercises: Path | None = None
    local: str = "local"
    colab: str = "colab"
    colab_git_url: str | None = None
    colab_git_branch: str = "main"


def _has_table(d: Path) -> bool:
    f = d / "pyproject.toml"
    if not f.is_file():
        return False
    try:
        tools = tomllib.loads(f.read_text(encoding="utf-8")).get("tool", {})
    except (OSError, ValueError):
        return False
    return any(t in tools for t in TABLES)


def find_root(course: Course) -> Path | None:
    """The practicals' directory: `practical.root`, else discovered."""
    conf = course.settings("practical")
    if conf.get("root"):
        d = course.resolve(conf["root"])
        return d if d.is_dir() else None
    dirs = [(course.root / c).resolve() for c in CANDIDATES]
    for d in dirs:
        if _has_table(d):
            return d
    sources = conf.get("sources") or "sources"
    for d in dirs:
        if any((d / sources).glob("*.py")):
            return d
    return None


def layout(course: Course) -> Layout | None:
    """The course's practicals, or None when it has none."""
    root = find_root(course)
    if root is None:
        return None
    conf = course.settings("practical")
    url = conf.get("url", "practical/") or ""
    git = conf.get("colabGit") or {}
    exercises = root / (conf.get("exercises") or "exercises")
    return Layout(
        root=root,
        sources=root / (conf.get("sources") or "sources"),
        url=url if not url or url.endswith("/") else url + "/",
        bundle=conf.get("bundle", "tp-uv.zip") or None,
        solution_bundle=conf.get("solutionBundle") or None,
        solution_dir=(conf.get("solutionDir", "solution") or "").strip("/") or None,
        teacher_dir=(conf.get("teacherDir") or "teacher").strip("/"),
        exercises=exercises if any(exercises.glob("*.typ")) else None,
        colab_git_url=git.get("url") or None,
        colab_git_branch=git.get("branch") or "main",
    )


def selection(course: Course, lay: Layout, site: "Site | bool") -> dict[str, Any]:
    """What a site hands out, as tp.mk computes it: `order`, `exclude` (the
    practicals it holds back: main, the `dev` ones), `released` (the
    solutions it hands out), and `solution_names` (the published sources
    whose solution is out, after the headers). `site`: or the former `dev`
    flag."""
    from cathedra_notebooks import selection as sel

    site = as_site(site)
    order = course.practical_order()
    released = course.released_solutions(site)
    exclude = course.held_back(site)
    _, solutions = sel.select(
        lay.sources, solutions_default=False, order=order, released=released
    )
    solution_names = [s.stem for s in solutions if s.stem not in exclude]
    return {
        "order": order,
        "exclude": exclude,
        "released": released,
        "solution_names": solution_names,
    }


def manifest(
    course: Course,
    site: "Site | bool",
    base_url: str | None = None,
    lay: Layout | None = None,
) -> dict[str, Any] | None:
    """The manifest of the practicals (cathedra_notebooks.manifest) a site
    hands out: what `make manifest` writes (`make manifest-dev` for the dev
    site); a teacher's site lists the teacher notebooks too. `base_url`: the
    manifest's, default the layout's `url`."""
    from cathedra_notebooks import manifest as mf

    lay = lay or layout(course)
    if lay is None:
        return None
    site = as_site(site)
    s = selection(course, lay, site)
    bundles = []
    if lay.bundle:
        bundles.append({"id": "student", "path": lay.bundle})
    if lay.solution_bundle and s["solution_names"]:
        bundles.append({"id": "solution", "path": lay.solution_bundle})
    prefix = None
    if lay.colab_git_url:
        prefix = mf.github_colab_prefix(lay.colab_git_url, lay.colab_git_branch)
    return mf.build(
        sources_dir=lay.sources,
        order=s["order"],
        exclude=s["exclude"],
        local_subdir=lay.local,
        colab_subdir=lay.colab,
        local_label="Notebook",
        colab_label="Colab",
        name_key="practical_name",
        description_key="practical_description",
        bundles=bundles,
        solution_subdir=lay.solution_dir,
        solutions_default=False,
        solutions=s["released"],
        colab_url_prefix=prefix,
        exercises_dir=lay.exercises,
        teacher_subdir=lay.teacher_dir if site.teacher else None,
        url=lay.url if base_url is None else base_url,
    )


def source_files(lay: Layout) -> list[Path]:
    """The files the manifest is made from."""
    files = sorted(lay.sources.glob("*.py")) + [lay.root / "pyproject.toml"]
    if lay.exercises:
        files += sorted(lay.exercises.glob("*.typ"))
    return files
