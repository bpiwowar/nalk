# ruff: noqa: T201
"""The commands of the slides plugin of `nalk` (run from the course
directory: Typst's root), at the top level of the command (plugin.py).

The course's makefile.mk calls it; `nalk --help` lists the commands.
"""

from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, Optional

import typer

from .paths import Course

HELP = "Lecture slides in Typst: web decks (live reload), PDFs, course sites."
# the commands, added to `nalk` by the plugin (plugin.py); run alone
# (`python -m nalk_slides`), the same commands without the other plugins'
app = typer.Typer(
    help=HELP,
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="markdown",
    context_settings={"help_option_names": ["-h", "--help"]},
)
site_app = typer.Typer(
    help="The course site: decks of the schedule, index page, PDFs.",
    no_args_is_help=True,
)

# the panels of `nalk --help`
SETUP, BUILD, AUTHOR, MEDIA, MIGRATE = (
    "Set up",
    "Build & publish",
    "Authoring",
    "Media",
    "Migration",
)
app.add_typer(site_app, name="site", rich_help_panel=BUILD)

PASS = {"allow_extra_args": True, "ignore_unknown_options": True}
Decks = Annotated[
    Optional[list[str]],
    typer.Argument(help="deck ids or .typ files (default: every deck)"),
]
Out = Annotated[Path, typer.Option("--out", help="output directory")]


def course() -> Course:
    return Course()


def decks_of(c: Course, decks: list[str] | None) -> list[Path]:
    if not decks:
        return [c.deck_file(i) for i in c.deck_ids()]
    return [c.resolve_deck(d) for d in decks]


# ------------------------------------------------------------------ set up
@app.command(rich_help_panel=SETUP)
def setup(
    bib: Annotated[
        Optional[Path], typer.Argument(help="the course's bibliography")
    ] = None,
) -> None:
    """The widgets' packages (package.json), the bibliography."""
    from .widgets import install_packages

    c = course()
    install_packages(c.root)
    if bib:
        sync(bib)


@app.command(rich_help_panel=SETUP)
def sync(
    bib: Annotated[Path, typer.Argument(help="the course's bibliography")],
    zotero: Annotated[
        bool,
        typer.Option(
            "--zotero",
            help="use the local Zotero app: fetch the references cited by DOI / URL "
            "into the .bib, the dev links (lib/zotero.json)",
        ),
    ] = False,
    src: Annotated[
        Optional[Path], typer.Option(help="the sources, scanned for #reference")
    ] = None,
    refresh: Annotated[
        bool, typer.Option(help="look up again the entries Zotero did not have")
    ] = False,
    annotate: Annotated[
        bool,
        typer.Option(
            "--annotate",
            help="give the #reference of the sources (--src) their text "
            "(Author et al. year, Title) from the .bib",
        ),
    ] = False,
    migrate: Annotated[
        bool,
        typer.Option(
            "--migrate",
            help="move the slide-app `zotero` fields of the .bib to lib/zotero.json, "
            "drop its `file` fields",
        ),
    ] = False,
) -> None:
    """lib/refs-links.json (the links of #reference); fails on a duplicate key."""
    from nalk_typst import sync as s

    if migrate:
        s.migrate(str(bib))
        return
    if annotate:
        if not src:
            raise typer.BadParameter("--annotate needs --src")
        s.annotate(str(bib), src)
        return
    if s.main(
        str(bib), use_zotero=zotero, src=str(src) if src else None, refresh=refresh
    ):
        raise typer.Exit(1)


@app.command("fix-refs", rich_help_panel=AUTHOR)
def fix_refs(
    bib: Annotated[Path, typer.Argument(help="the course's bibliography")],
    src: Annotated[Path, typer.Option(help="the sources, scanned for #reference")],
    dry: Annotated[
        bool, typer.Option("--dry-run", help="only say what is wrong, and the fix")
    ] = False,
) -> None:
    """The references cited that `sync` could not complete, one by one: replace
    an old entry of the .bib, or update the item in the local Zotero (a
    preprint into the published version cited). Asks before each change."""
    from nalk_typst import sync as s

    from .fix_refs import run

    before = bib.read_text()
    run(bib, src, dry)
    if bib.read_text() != before:
        # the links of #reference (lib/refs-links.json)
        raise typer.Exit(s.main(str(bib), use_zotero=True))


@app.command(rich_help_panel=SETUP)
def fonts() -> None:
    """Where the engine's fonts are (passed to every compilation)."""
    from .paths import FONTS

    print(FONTS)


@app.command("paths", rich_help_panel=SETUP)
def paths_cmd(
    what: Annotated[
        str,
        typer.Argument(help="makefile, packages (Typst's --package-path), or fonts"),
    ],
) -> None:
    """Where the engine's files are: its make targets (`include $(shell
    nalk paths makefile)` in a course without nalk as a submodule),
    its Typst packages (`typst compile --package-path ...`), its fonts."""
    from .paths import FONTS, PACKAGES, TYPST

    found = {"makefile": TYPST / "makefile.mk", "packages": PACKAGES, "fonts": FONTS}
    if what not in found:
        print(f"{what}: one of {', '.join(found)}", file=sys.stderr)
        raise typer.Exit(2)
    print(found[what])


# -------------------------------------------------------------- the decks
@app.command(rich_help_panel=BUILD)
def build(
    decks: Decks = None,  # type: ignore[assignment]
    out: Out = Path("out"),
    dev: Annotated[
        bool,
        typer.Option(
            "--author",
            help="for the author: E opens the sources, references link to Zotero, help",
        ),
    ] = False,
    jobs: Annotated[
        int, typer.Option("--jobs", "-j", help="decks built in parallel (0: CPUs)")
    ] = 0,
) -> None:
    """The web decks, `OUT/<deck>/`."""
    from .build import DeckBuild

    c = course()
    files = decks_of(c, decks)

    def one(f: Path) -> bool:
        return DeckBuild(c, f, out, dev=dev).build_all()

    # The decks compile in parallel in this process, sharing comemo's caches,
    # one lock per memoized function: https://github.com/typst/comemo/issues/26
    with ThreadPoolExecutor(jobs or min(8, os.cpu_count() or 4)) as ex:
        ok = all(list(ex.map(one, files)))
    raise typer.Exit(0 if ok else 1)


@app.command(rich_help_panel=BUILD)
def serve(
    deck: Annotated[
        Optional[str], typer.Argument(help="deck id or .typ file (default: the first)")
    ] = None,
    out: Out = Path("out"),
    port: Annotated[int, typer.Option(help="port")] = 8000,
    socket: Annotated[
        Optional[str], typer.Option(help="serve on this Unix socket instead")
    ] = None,
    zotero_bib: Annotated[
        Optional[str],
        typer.Option(
            envvar="NALK_ZOTERO_BIB",
            help="fetch the references cited while editing from the local "
            "Zotero into this .bib (on each change of the sources)",
        ),
    ] = None,
) -> None:
    """Dev server of a deck: live reload, H help, E edit…"""
    from .serve import serve as run

    c = course()
    f = c.resolve_deck(deck) if deck else decks_of(c, None)[0]
    run(c, f, out, port=port, socket=socket, zotero_bib=zotero_bib)


@app.command(rich_help_panel=BUILD)
def pdf(
    decks: Decks = None,  # type: ignore[assignment]
    out: Out = Path("out"),
    handout: Annotated[
        bool,
        typer.Option(
            "--handout",
            help="the last step of each slide only: `OUT/<deck>-handout.pdf`",
        ),
    ] = False,
    jobs: Annotated[int, typer.Option("--jobs", "-j")] = 0,
) -> None:
    """Printable PDFs, `OUT/<deck>.pdf` (with the widgets' snapshots)."""
    from .engine import DeckCompiler

    c = course()
    out.mkdir(parents=True, exist_ok=True)

    def one(f: Path) -> bool:
        inputs: dict[str, str] = {}
        if handout:
            inputs["handout"] = "1"
        target = out / f"{f.stem}{'-handout' if handout else ''}.pdf"
        comp = DeckCompiler(c, f, inputs).compile()
        for d in comp.diagnostics:
            print(d.text, file=sys.stderr)
        if comp.ok:
            target.write_bytes(comp.pdf())
            print(target)
        return comp.ok

    with ThreadPoolExecutor(jobs or min(8, os.cpu_count() or 4)) as ex:
        ok = all(list(ex.map(one, decks_of(c, decks))))
    raise typer.Exit(0 if ok else 1)


@app.command(rich_help_panel=BUILD)
def check(
    decks: Decks = None,  # type: ignore[assignment]
    out: Out = Path("out"),
    jobs: Annotated[int, typer.Option("--jobs", "-j")] = 0,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict", help="Fail on overflowing slides and on `nalk deps` too."
        ),
    ] = False,
    touying_overflow: Annotated[
        bool,
        typer.Option(
            "--touying-overflow",
            help="Touying's overflow check too (costly; also sees a content too wide).",
        ),
    ] = False,
) -> None:
    """Compile every deck (`OUT/<deck>.pdf`); fail on errors, and when plain
    `typst compile` could not compile it from a clone (docs/building.md).
    Overflowing slides (overflow.py) are reported, and what the course's order
    breaks (deps.py, whatever the decks given); with `--strict`, they fail the
    check too."""
    from . import deps
    from .engine import DeckCompiler
    from .outline import brief_errors
    from .overflow import MARKER_LABEL, marker_overflows, touying_overflows
    from .standalone import plain_problems

    c = course()
    out.mkdir(parents=True, exist_ok=True)
    files = decks_of(c, decks)
    inputs = {"overflow": "1"} if touying_overflow else {}

    def one(f: Path):
        comp = DeckCompiler(c, f, inputs).compile()
        problems = plain_problems(c, f)
        if comp.ok:
            (out / f"{f.stem}.pdf").write_bytes(comp.pdf())
            # as a handout too (`is-handout` code paths): the course index
            # compiles the decks' outlines that way
            handout = DeckCompiler(c, f, {"handout": "1"}).compile()
            if not handout.ok:
                problems = problems + [
                    f"{c.rel(f)} does not compile as a handout: {line}"
                    for line in brief_errors(handout.errors)
                ]
        return comp, problems

    t0 = time.perf_counter()
    with ThreadPoolExecutor(jobs or min(8, os.cpu_count() or 4)) as ex:
        pairs = list(ex.map(one, files))
    results = [comp for comp, _ in pairs]
    status = 0
    for _, problems in pairs:
        for problem in problems:
            print(f"error: {problem}")
            status = 1
    from .compat import api_problems

    read = sorted({p for comp in results for p in comp.dependencies})
    for problem in api_problems(read):
        print(f"error: {problem}")
        status = 1
    from .site import schedule

    graph = deps.build(c, schedule(c))
    if deps.report(graph, strict):
        status = 1
    overflowing = 0
    for f, comp in zip(files, results):
        if not comp.ok:
            status = 1
        for d in comp.diagnostics:
            if "ligature component" in d.text:
                continue
            if d.severity == "warning" and "overflow" in d.message.lower():
                continue  # Touying's: with the markers' below
            # the message and the location, as the make target printed them
            print("\n".join(d.text.split("\n")[:5]))
        if comp.ok:
            found = {
                **marker_overflows(comp.labels([MARKER_LABEL])[MARKER_LABEL]),
                **touying_overflows([d.text for d in comp.warnings]),
            }
            for msg in found.values():
                print(f"warning: {c.rel(f)}: {msg}")
            overflowing += len(found)
            declared = comp.labels(["module-meta", "needs", "see"])
            for msg in deps.missed(graph, declared, c.rel(f)):
                print(f"warning: {msg}")
                status = 1 if strict else status
    took = time.perf_counter() - t0
    if overflowing and strict:
        status = 1
    if status == 0:
        what = (
            f"{overflowing} overflowing page(s) (--strict: an error)"
            if overflowing
            else "no overflow"
        )
        print(
            "check: all decks compile (also as plain typst and as handouts), "
            f"{what} ({took:.1f} s)"
        )
    else:
        print(f"check: FAILED ({took:.1f} s)")
    raise typer.Exit(status)


@app.command(rich_help_panel=BUILD)
def snapshots(decks: Decks = None) -> None:  # type: ignore[assignment]
    """Pictures of the React widgets for the PDFs (headless Chromium)."""
    from .snapshots import snapshots as run

    c = course()
    run(c, decks_of(c, decks))


@app.command(rich_help_panel=AUTHOR)
def outline(
    decks: Decks = None,  # type: ignore[assignment]
    slides: Annotated[
        bool, typer.Option("--slides", help="every slide, with its file:line")
    ] = False,
    json_: Annotated[bool, typer.Option("--json", help="the outlines as JSON")] = False,
    duplicates: Annotated[
        bool, typer.Option("--duplicates", help="the files included more than once")
    ] = False,
    time_per_slide: Annotated[float, typer.Option("--time-per-slide")] = 2,
) -> None:
    """Deck structure, slide counts and time vs the schedule's target."""
    import json

    from .outline import (
        compile_outlines,
        print_duplicates,
        print_outlines,
        schedule_decks,
    )

    c = course()
    selected = schedule_decks(c, decks or [])
    if duplicates:
        print_duplicates(c, selected)
        return
    results = compile_outlines(c, selected)
    if json_:
        data = [{"id": d["id"], "target": d.get("target"), **o} for d, o in results]
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    print_outlines(results, time_per_slide, slides)
    if len(results) < len(selected):
        raise typer.Exit(1)


timing_app = typer.Typer(
    help="Slide times recorded while presenting (ctrl-alt-T in a served deck).",
    no_args_is_help=True,
)
app.add_typer(timing_app, name="timing", rich_help_panel=AUTHOR)


@timing_app.command("apply")
def timing_apply(
    decks: Decks = None,  # type: ignore[assignment]
    date: Annotated[
        Optional[str], typer.Option("--date", help="only that day (YYYY-MM-DD)")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", "-n", help="say what, write nothing")
    ] = False,
    drop: Annotated[
        bool,
        typer.Option(
            "--drop", help="archive what cannot be written too (its time is lost)"
        ),
    ] = False,
) -> None:
    """Write the recorded times into the slides, as #timing("<day>", "4m30s")."""
    from .timing import apply, report_lines, valid_date

    if not valid_date(date):
        raise typer.BadParameter("--date: YYYY-MM-DD")
    ids = [course().resolve_deck(d).stem for d in decks] if decks else None
    reports = apply(course(), ids, date, dry_run, drop)
    if not reports:
        print("timings.jsonl: nothing new recorded for these decks")
    for line in report_lines(reports, dry_run, drop):
        print(line)
    if not drop and any(r.skipped for r in reports):
        raise typer.Exit(1)


@timing_app.command("show")
def timing_show() -> None:
    """The days recorded per deck, their total time, and whether applied."""
    from .timing import fmt_duration, log_path, read_all, totals

    c = course()
    applied, pending = read_all(c)
    t, new = totals(applied + pending), totals(pending)
    if not t:
        print(f"{c.rel(log_path(c))}: nothing recorded")
    for (deck, day), secs in sorted(t.items()):
        state = "to apply" if (deck, day) in new else "applied"
        print(f"{deck:<16} {day}  {fmt_duration(secs):>9}  {state}")


@app.command("open-slide", context_settings=PASS, rich_help_panel=AUTHOR)
def open_slide(ctx: typer.Context) -> None:
    """FILE LINE: move the running deck(s) to the slide of that line."""
    from .open_slide import main

    raise typer.Exit(main(ctx.args))


@app.command(rich_help_panel=AUTHOR)
def contact(
    deck: Annotated[str, typer.Argument()],
    outdir: Annotated[Path, typer.Argument()],
    per: Annotated[int, typer.Argument()] = 20,
) -> None:
    """Contact sheets of a deck's pages (PNG), for reviewing."""
    from .contact import contact_sheets

    c = course()
    n = contact_sheets(c, c.resolve_deck(deck), outdir, per)
    print(f"{n} pages", file=sys.stderr)


@app.command(rich_help_panel=AUTHOR)
def deps(
    strict: Annotated[
        bool, typer.Option("--strict", help="fail on warnings too")
    ] = False,
    json_: Annotated[
        bool, typer.Option("--json", help="the modules, slides and dependencies")
    ] = False,
) -> None:
    """Check that what a module or a slide needs (`prereqs:`, `#needs`) comes
    before it in the course, and the lectures' numbers of `#see`."""
    import json

    from .deps import build, report
    from .site import schedule

    c = course()
    g = build(c, schedule(c))
    if json_:
        print(json.dumps(g.to_dict(), indent=2, ensure_ascii=False))
        return
    raise typer.Exit(1 if report(g, strict) else 0)


@app.command(rich_help_panel=AUTHOR)
def label(
    files: Annotated[
        Optional[list[Path]],
        typer.Argument(help="Typst files (default: every module, SRC/modules)"),
    ] = None,
    levels: Annotated[
        str, typer.Option("--levels", help="heading levels labelled, e.g. 2,3")
    ] = "3",
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="print the changes, write nothing")
    ] = False,
) -> None:
    """Label the slides' headings that have none, `=== Title <module:slug>`:
    a stable address (deck#/<label>) for links from elsewhere (quizzes)."""
    from .labels import label_files

    c = course()
    targets = files or sorted(
        p for p in (c.src / "modules").rglob("*.typ") if "figures" not in p.parts
    )
    lv = tuple(int(x) for x in levels.split(",") if x.strip())
    changes = label_files(targets, lv, write=not dry_run)
    for f, cs in changes.items():
        for ch in cs:
            print(f"{os.path.relpath(f)}:{ch.line}: {ch.new.strip()}")
    n = sum(len(cs) for cs in changes.values())
    print(
        f"{n} heading(s) {'to label' if dry_run else 'labelled'} in {len(changes)} file(s)",
        file=sys.stderr,
    )


@app.command("api-doc", rich_help_panel=AUTHOR)
def api_doc(
    src: Annotated[
        Optional[Path], typer.Argument(help="the course's sources (its common/)")
    ] = None,
) -> None:
    """The API index (docs/api.md of the help) on stdout."""
    from .apidoc import api_markdown

    c = course()
    sys.stdout.write(api_markdown(course=src.resolve() if src else c.src, root=c.root))


# --------------------------------------------------------------- sources
@app.command(rich_help_panel=MIGRATE)
def migrate(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="print a diff, write nothing")
    ] = False,
    check_only: Annotated[
        bool, typer.Option("--check", help="only say whether the course is behind")
    ] = False,
) -> None:
    """Migrate the sources to the engine's API version (docs/upgrading.md)."""
    from .migrate import main

    raise typer.Exit(
        main(
            [*(["--dry-run"] if dry_run else []), *(["--check"] if check_only else [])]
        )
    )


@app.command(rich_help_panel=AUTHOR)
def space(files: Annotated[list[Path], typer.Argument()]) -> None:
    """Blank lines between slides (idempotent)."""
    from .spacing import main

    main([str(f) for f in files])


@app.command(context_settings=PASS, rich_help_panel=MIGRATE)
def convert(ctx: typer.Context) -> None:
    """MDX -> Typst (pandoc; `nalk-slides[convert]`): see docs/conversion.md."""
    from .convert.mdx2typ import main

    raise typer.Exit(main(ctx.args))


# ------------------------------------------------------- media, makefile
def _passthrough(name: str, module: str, doc: str, panel: str) -> None:
    def command(ctx: typer.Context) -> None:
        import importlib

        raise typer.Exit(
            importlib.import_module(f"nalk_slides.{module}").main(ctx.args) or 0
        )

    command.__doc__ = doc
    app.command(
        name, context_settings=PASS, add_help_option=False, rich_help_panel=panel
    )(command)


_passthrough(
    "images",
    "images",
    "Fetch the missing images given by an origin, to their path (--check: heavy images).",
    MEDIA,
)
_passthrough(
    "unused-media",
    "unused_media",
    "Media files no .typ references (--clean removes them).",
    MEDIA,
)
_passthrough(
    "optimize-images",
    "optimize_images",
    "PNG/JPEG/GIF -> WebP, references rewritten (--dry, --prune).",
    MEDIA,
)
_passthrough(
    "compute-svg-bb", "svg_bbox", "Trim SVGs to their content (--apply writes).", MEDIA
)
_passthrough(
    "install-vscode",
    "vscode",
    "VS Code task (show the slide under the cursor) and Tinymist settings.",
    SETUP,
)
_passthrough(
    "sync-makefile",
    "makefile_sync",
    "Refresh (or --check) the generated option list of the course Makefile.",
    SETUP,
)


# ------------------------------------------------------------------- site
SiteOut = Annotated[Optional[Path], typer.Option("--out", help="the site's directory")]
SiteName = Annotated[
    Optional[str],
    typer.Option("--site", help="the site (course.yaml's `sites:`; default: main)"),
]
Today = Annotated[
    Optional[str],
    typer.Option(
        "--today",
        help="the build's date, YYYY-MM-DD (solutions released from a date; "
        "default: $NALK_TODAY, else today)",
    ),
]
Static = Annotated[
    Optional[list[Path]], typer.Option("--static", help="directories copied as is")
]
SiteDecks = Annotated[
    str,
    typer.Option(
        "--decks", help="the decks' sub-directory of the site (the pages above it)"
    ),
]
SiteUrl = Annotated[
    str,
    typer.Option(
        "--url",
        help="the site's public URL (site.url in templates; default: the "
        "site's `url` in course.yaml)",
    ),
]


def _need(out: Path | None) -> Path:
    if not out:
        print("--out=DIR is required", file=sys.stderr)
        raise typer.Exit(2)
    return out.resolve()


def _site(sched: dict, site: str | None, today: str | None):
    """The site a command builds (`--site`, `--today`), from the course
    file."""
    from nalk.cli import select_site

    from .site_pages import course_model

    return select_site(course_model(sched), site, today)


@site_app.command("decks")
def site_decks(
    site: SiteName = None,
    today: Today = None,
    pdf_: Annotated[bool, typer.Option("--pdf")] = False,
) -> None:
    """Ids of the decks to build."""
    from .site import deck_ids, schedule

    c = course()
    sched = schedule(c)
    print(" ".join(deck_ids(c, sched, _site(sched, site, today), pdf_)))


@site_app.command("build")
def site_build(
    out: SiteOut = None,
    site: SiteName = None,
    today: Today = None,
    static: Static = None,
    decks: SiteDecks = "",
    url: SiteUrl = "",
) -> None:
    """The decks (`DIR/[PATH/]<id>/`), the static files, the pages."""
    from .site import build_site, schedule

    c = course()
    sched = schedule(c)
    ok = build_site(
        c,
        sched,
        _need(out),
        _site(sched, site, today),
        [s.resolve() for s in static or []],
        decks=decks,
        site_url=url,
    )
    raise typer.Exit(0 if ok else 1)


@site_app.command("index")
def site_index(
    out: SiteOut = None,
    site: SiteName = None,
    today: Today = None,
    decks: SiteDecks = "",
    url: SiteUrl = "",
) -> None:
    """The pages alone (DIR/index.html by default)."""
    from .site import schedule, write_index

    c = course()
    sched = schedule(c)
    write_index(c, sched, _need(out), _site(sched, site, today), decks, url)


@site_app.command("pdf")
def site_pdf(
    out: SiteOut = None,
    site: SiteName = None,
    today: Today = None,
    force: Annotated[bool, typer.Option("--force")] = False,
) -> None:
    """`DIR/<id>.pdf` of the `pdf: true` decks (MD5-cached)."""
    from .site import build_pdfs, deck_ids, schedule

    c = course()
    sched = schedule(c)
    s = _site(sched, site, today)
    ids = deck_ids(c, sched, s, pdf=True)
    if not ids:
        extra = "" if s.dev else " (the dev decks are in the dev site: site-pdf-dev)"
        print(f"no deck with pdf: true in the site {s.name}{extra}")
    # a students' site's PDFs: no #todo / #to-check notes
    raise typer.Exit(0 if build_pdfs(c, ids, _need(out), force, notes=s.notes) else 1)


@site_app.command("check")
def site_check(out: SiteOut = None) -> None:
    """No local absolute path in the site."""
    from .site import check_paths

    c = course()
    o = _need(out)
    if not check_paths(c, o):
        raise typer.Exit(1)
    print(f"{c.rel(o) or '.'}: no local absolute path")


@site_app.command("serve")
def site_serve(
    port: Annotated[int, typer.Option()] = 9010,
    static: Static = None,
    decks: SiteDecks = "",
    url: SiteUrl = "",
    sockets: Annotated[
        Path, typer.Option(help="where the decks' dev servers listen")
    ] = Path("out"),
    site: SiteName = None,
    today: Today = None,
    idle: Annotated[
        float,
        typer.Option(
            help="stop a deck's dev server once none of its pages has been "
            "open for that many seconds (0: never)"
        ),
    ] = 300,
) -> None:
    """Dev server of the whole course: index + the decks of a site."""
    from .course_server import serve_course
    from .site import schedule

    c = course()
    serve_course(
        c,
        port,
        [s.resolve() for s in static or []],
        sockets,
        _site(schedule(c), site, today),
        decks,
        url,
        idle,
    )


def main() -> None:
    from nalk.cli import main as nalk_main

    nalk_main()


if __name__ == "__main__":
    main()
