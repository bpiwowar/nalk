# Setting up a course

A course's Typst slides live in one directory (Typst's root: `lib/`,
`.cache/`, `out/`), with the sources there or in `SRC` (e.g. `slides/src/`;
see [building](building.md)).

## The engine: package or submodule

The engine is the `cathedra-slides` Python package (a plugin of the
`cathedra` command, which it installs). A course uses it in one of
two ways:

Either way, the decks import the engine's Typst files as Typst packages,
`@local/cathedra:0.2.0` (the library, `slides.typ`) and
`@local/cathedra-academic:0.2.0` (the template): the engine serves them from
the installed package (`typst/packages/local/<name>/0.2.0/`), with no
download and no user package directory. Plain typst finds them with
`--package-path` (`cathedra paths packages`; see
[building](building.md#without-cathedra)). Once they are on Typst Universe,
the imports become `@preview/cathedra:0.2.0`: one line each.

- **The released package** (`uvx --from cathedra-slides cathedra`, nothing
  installed by hand): the Makefile includes the package's `makefile.mk`,
  `include $(shell uvx --from cathedra-slides cathedra paths makefile)`.
  `CATHEDRA` (default `uvx --from cathedra-slides cathedra`) is the command
  the make targets run: pin a version with
  `CATHEDRA := uvx --from cathedra-slides==0.2.0 cathedra`, add the widget
  pictures with `CATHEDRA := uvx --from 'cathedra-slides[browser]' cathedra`.
- **A checkout of cathedra** (a git submodule, e.g. `lib/cathedra` of the
  course's repository, for developing the engine with the course): the
  Makefile includes its `typst/makefile.mk` (e.g. `include
  ../lib/cathedra/typst/makefile.mk`), and the make targets run that
  checkout's own version: `CATHEDRA = uv run --all-extras --project
  <checkout> --package cathedra-slides cathedra`, chosen automatically when
  `makefile.mk` is in a checkout (or the course's own uv environment, when
  the course's workspace has cathedra's packages as members: `CATHEDRA :=
  uv run --quiet cathedra`).
  Its Python files are used in place (an edit applies to the next command);
  an edit of its Rust sources (`lib/cathedra-typst/rust/`, `lib/cathedra-typst/Cargo.toml`) makes `uv run` rebuild
  the native module first (`[tool.uv] cache-keys`; Rust and cargo needed),
  and an edit of the viewer (`lib/cathedra-slides/viewer/`) needs `pnpm run build` there.

## Makefile

```make
# the course file (optional; default: course.yaml here or above)
COURSE_YAML     := ../course.yaml
# the Zotero / Better BibTeX bibliography
BIB             := src/main.bib

include $(shell uvx --from cathedra-slides cathedra paths makefile)
# a submodule: include ../lib/cathedra/typst/makefile.mk
```

The options are listed in [building](building.md#options); `make
update-makefile` writes them into the Makefile as a generated comment block
(around the include line), `make check-makefile` tells whether it is stale.
Then:

```bash
make setup    # the widgets' packages, the bibliography
```

## common/course.typ

What every deck and module imports (`#import "/common/course.typ": *`):

```typst
#import "@local/cathedra:0.2.0": *
#import "@local/cathedra-academic:0.2.0": academic

// the course's generated data, given to the template (see below); the
// widgets' pictures as paths (the engine, a package, reads no course file)
#let course-data = if generated {
  (
    ref-links: json("/lib/refs-links.json"),
    zotero-sources: json("/lib/zotero-sources.json"),
    widget-shots: json("/.cache/widgets/manifest.json").pairs().map(((k, v)) => (k, path(v))).to-dict(),
  )
} else { (:) }

#let (theme: course-theme, title-slide: title-slide) = academic(
  course: [Statistical Learning],
  background: read("/common/background.svg", encoding: none),
  data: course-data,
)

// the course notation, for maths: $tf(t, d)$
#let tf = math.upright("tf")
```

The engine and the template read no file of the course: `common/course.typ`
reads what the tools generate and gives it to the template (`data:`), which
passes it on to the engine (`course-setup` in the library's `slides.typ`): the
reference links (`lib/refs-links.json`, `cathedra sync`), the sources
of the figures taken from Zotero (`lib/zotero-sources.json`, `cathedra
sync --zotero`, see [sources](sources.md)) and the
widgets' pictures for print (`.cache/widgets/manifest.json`, `make
snapshots`). These files are gitignored and optional: the course reads them
only when cathedra compiles (`generated`, true with `--input
cathedra=1`, which cathedra passes; it writes the missing ones,
empty). Plain `typst compile` and an editor read none of them, and compile
from the files git keeps (see [building](building.md#without-cathedra)).

With the `ZOTERO` option, `cathedra sync` also keeps `lib/zotero.json`, the
author's own Zotero items (see [citations](citations.md)): gitignore it too
(`lib/` as a whole, or `lib/refs-links.json`, `lib/zotero.json` and
`lib/zotero-sources.json`).
So is `timings.jsonl`, the slide times recorded while presenting (see
[timing](timing.md)).

Everything `slides.typ` defines (and Touying's `#pause`, `#only`…) comes
along. See [templates](templates.md) for the options.

## The schedule

The course file (`course.yaml`, here or above, or `COURSE_YAML`; its format:
cathedra's `docs/course.md`) lists the lectures; each lists its decks in
`slides:`:

```yaml
lectures:
  - id: lecture-1
    title: "Lecture 1: Foundations"
    slides:
      - {deck: lecture-1, target: 2h}   # lectures/lecture-1(/lecture-1).typ;
                                        # make outline compares its time with target
```

Without it, `make outline` takes every `lectures/*.typ`, and the browser tab
shows the file name.

## Widgets

`widgets/index.ts` exports the course's React widgets; see
[widgets](widgets.md).

## Web styling

The browser deck shows the slide on black. A `web.css` at the course's root,
if any, is loaded after the engine's styles; e.g. another colour around the
slide:

```css
:root { --backdrop: #1e1e2e; }
```

## VS Code

`make install-vscode` (or `cathedra install-vscode`) writes what follows:
the task and the two settings. Decks use root-absolute paths (`/common/…`, `/modules/…`, `/main.bib`):
they start from the course's slide directory (the build's `--root`). The
Typst extension, Tinymist, must be told that directory and the fonts; set it
in the workspace's settings (a `.code-workspace` file, or `.vscode/settings.json`
of the folder opened):

```json
"tinymist.rootPath": "/absolute/path/to/course",
"tinymist.fontPaths": ["/absolute/path/to/cathedra/fonts"],
"tinymist.typstExtraArgs": ["--package-path", "/absolute/path/to/cathedra/packages"]
```

(`cathedra paths fonts`, `cathedra paths packages`: where they are; the
package path makes `@local/cathedra:0.2.0` resolve in the editor.)

- `make install-vscode` also adds the task *Show slide in Typst deck*
  (`.vscode/tasks.json`): it runs `make open-slide` on the file and line
  under the cursor, which sends `GET /goto?file=&line=` to the running deck
  (`make serve`, or the sockets of `make serve-course`) and
  moves the open browser tabs to that slide. Bind it to a key with
  `--keybinding` (a user keybinding, active in `.typ` files); from a shell,
  `make open-slide FILE=lectures/lecture-1.typ LINE=42`. The folder's
  settings use `${workspaceFolder}`, so they hold wherever the folder is.
- In a multi-root workspace (a `.code-workspace` file listing the course
  among its folders) the folder's `tinymist.*` settings are ignored, and
  Tinymist expands `${workspaceFolder}` to the *first* folder of the
  workspace: `make install-vscode` therefore also writes absolute paths into
  the `settings` of every `.code-workspace` file, in the course directory or
  an ancestor, that lists it (comments kept). Re-run it after moving the
  course or the engine.
- Without a root, Tinymist takes the open file's own folder:
  `#import "/common/course.typ"` then fails with
  `file not found (searched at …/modules/<topic>/common/course.typ)`.
- The settings apply only to windows of that workspace. A `.typ` file opened
  outside it (from a link, another tool, a window with no folder) gets none
  of them: check the window's title (`… (WORKSPACE)`), or Tinymist's log
  (Output › Tinymist), whose configuration line shows `rootPath`.
- In user settings, the root would hold for every Typst file of every window:
  only if this course is your only Typst project.
- Reload the window (*Developer: Reload Window*) after a change, and run
  `make` once (the editor compiles as plain typst: no generated file needed).

## Housekeeping

```bash
make unused-media          # media files no .typ names (CLEAN=1 deletes them)
make optimize-images       # PNG/JPEG/GIF -> WebP, capped; DRY=1, PRUNE=1
make compute-svg-bb SVG="modules/ir"   # trim SVG canvases (APPLY=1 writes)
```

`unused-media` counts every `"…"` string of a `.typ` that resolves to a file
(relative to it, or `/`-rooted); a name built at run time is not seen, so read
the list before deleting. `optimize-images` rewrites the references to the
`.webp` it writes. Both skip `out/`, `.cache/`, `lib/`.

## Git

The course versions its directory (with its `.bib` and the images
`make images` fetched), and cathedra's submodule if it has one; what the tool
generates is ignored, and optional (see
[building](building.md#without-cathedra)):

```
out/
lib/
.cache/
```

`make check` fails when a deck, compiled as plain typst, reads a file git
ignores.

## The course site

`make site` / `deploy` publish the decks with their pages (by default an
index: deck list, synopsis, outline, PDF links; Jinja2 templates a course can
extend): see [building](building.md#pages-and-templates). A lecture is a
session (`id`, `title`, `summary`, `tags`); its decks are its `slides:`
entries, the slides' course-wide settings the `slides:` block:

```yaml
lang: en                   # the index page's wording (en, fr)
slides:
  root: slides             # where the decks are (from the course file)
  src: src                 # their sources (SRC)
  timePerSlide: 2          # minutes per slide, for the outline's times
  timing: dev              # outline times: true, false, dev (default: development sites only)
lectures:
  - id: lecture-1
    title: "Lecture 1: Foundations"
    summary: "…"           # the decks' synopsis, if they have no #synopsis
    tags: [dev]            # not in main (site-dev, deploy-dev have it)
    slides:
      - {deck: lecture-1, pdf: true}    # pdf: true: make site-pdf compiles it, the index links it
      - {deck: lecture-1b, title: "Part 2", target: 45min, timePerSlide: 3, tags: [extra]}
      - lecture-1c                      # = {deck: lecture-1c}
    practicals: [intro, {id: extra, optional: true}]  # another kind's (cathedra-notebooks)
  - title: "Lecture 2: Guest talk"
    slides:
      - {pdf: pdf/lecture-2.pdf}        # a file of the site (STATIC): a link only
  - title: "Lecture 3: Exam"            # no slides: listed, its title alone
pages:                     # the pages: templates, data files (building.md)
  templates: templates
sites:                     # optional: the sites (default main and dev; cathedra's docs/course.md)
  ta: {include: all, audience: teacher, solutions: all}   # make site-ta
```

A deck's entry follows its lecture in a site, unless its own `tags` decide;
its title is the lecture's unless it has one.
