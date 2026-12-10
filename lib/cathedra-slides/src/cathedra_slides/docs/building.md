# Building and checking

`make help` lists the targets, by section — in colour on a terminal unless
`NO_COLOR` is set (`HELP_COLOR=yes|no` forces it). A course adds its own
section with an exported `HELP_PROJECT` define: a title line, then
`  <target>  <description>` lines.

| Target | |
|---|---|
| `make setup` | the `cathedra` link (unless a submodule), bibliography |
| `make serve DECK=<id>` | dev server on http://localhost:8000 (writes into `OUT`) |
| `make html` | the web decks, `out/<deck>/`: the pages as SVG (`svg/`, `svg.json`), the slide structure, the viewer (see [the viewer](viewer.md#how-the-pages-are-shown)) |
| `make pdf` | printable PDFs, `out/<deck>.pdf`, one page per step |
| `make handout` | handouts, `out/<deck>-handout.pdf`: one page per slide, its last step |
| `make check` | compile every deck; fail on errors, and when plain `typst compile` could not compile a deck from a clone (see [below](#without-cathedra)); report the slides that overflow (`STRICT=1`: fail on them; `OVERFLOW=1`: Touying's check too, see [overflow](#overflow)) |
| `make outline` | deck structure, slide counts, time vs the `target` of `course.yaml` |
| `make outline-slides` | the same, with every slide and its `file:line` |
| `make duplicates` | the files `#include`d more than once, by one deck or across decks, with where |
| `make convert MODULE=<topic>` | port an MDX module (see [conversion](conversion.md)) |
| `make migrate` | migrate the sources to the engine's API version (`DRY=1`: a diff only; see [upgrading](upgrading.md)) |
| `make space` | canonical blank lines between slides |
| `make format` | indent every `.typ` with [typstyle](https://typstyle-rs.github.io/typstyle/) (`brew install typstyle`); the converter runs it too |
| `make live-test` | browser tests of the viewer, against `make serve` (a cathedra checkout, `cathedra-slides[browser]`) |
| `make serve-course` | the site `SITE` (default `main`: no `dev: true` entry), live, on http://localhost:9010: its pages and decks (see [the course site](#the-course-site)) |
| `make serve-dev` | the same for the dev site (`SITE=dev`): the `dev: true` entries too |
| `make site` / `site-dev` | the course site: decks, pages, static files, in `SITE_DIR` (`DESTDIR` / `DESTDIR_DEV`) |
| `make site-pdf` / `site-pdf-dev` | the PDFs of the `pdf: true` decks, `<site>/pdf/<id>.pdf` (MD5-cached) |
| `make deploy` / `deploy-dev` | site + PDFs, rsync to the site's `deploy` (else `DEPLOY_DEST` / `DEPLOY_DEST_DEV`) |
| `make zip` | the site as `ZIP_OUT`, PDFs left out |
| `make update-makefile` / `check-makefile` | refresh / verify the generated option list in the course Makefile |
| `make unused-media` | media files no `.typ` references (`CLEAN=1` deletes them) |
| `make optimize-images` | PNG/JPEG/GIF to WebP, capped in size, references rewritten (`DRY=1`, `PRUNE=1`) |
| `make compute-svg-bb SVG=<paths>` | trim SVGs to their content (`APPLY=1` writes; default `modules common`) |
| `make install-vscode` | VS Code task *Show slide in Typst deck* and the Tinymist settings (see [course](course.md#vs-code)) |
| `make open-slide FILE=<f.typ> LINE=<n>` | move the running deck to the slide at that line |

## Overflow

A slide whose content does not fit is found two ways:

- **The overflow markers**, always on and at no cost: cathedra's slide
  template records where the content ends and where the room ends on each
  page, and the build compares them. Content ending exactly at the bottom of
  the room counts as overflowing (Typst cuts an overflowing list or block
  there), unless an element filling the room on purpose got some height:
  `#v(1fr)` (cathedra's `v` reports it), a step figure, a sidebar. They do
  not see a content too wide, nor placed elements (`#place`).
- **Touying's check**, which lays every page's content out again (up to
  three times): costly (about half the memory of a deck with many figures),
  and it also sees a content too wide. Off unless asked for: `--input
  overflow=1`, `make check OVERFLOW=1`, `make serve OVERFLOW=1` (and
  `serve-course` / `serve-dev`), or **shift-O** in a dev server's viewer,
  which turns it on or off for that deck (a full rebuild; a badge shows
  while it is on).

Both feed the same report: **O** in the viewer, the red bar under an
overflowing step, and `make check`, which lists them and fails on them with
`STRICT=1`.

## The dev server

`make serve` (and `make serve-course`, which starts one per deck) applies
changes live: the deck and its modules, any file the last compilation read
(images, data, the bibliography), the engine's `lib/` and `templates/`, the
course's widgets (the page reloads) and these docs (the help). The server's
own code (Python) and the viewer bundle are not reloaded in place: restart
`make serve` after changing them; the open pages reconnect and reload.

Every make target runs `$(CATHEDRA) <command>` (see
[course](course.md#the-engine-package-or-submodule)); `cathedra --help`
lists the commands, which can also be run by hand from the course directory
(`cathedra check lectures/lecture-1.typ`, `cathedra outline --slides`…).
Decks are compiled in parallel threads in one process (the compilations share
Typst's cache), and every compilation gets the engine's fonts.

## Options

Set in the course Makefile, before the include (see [setting up a
course](course.md)), or on the command line (`make serve DECK=lecture-2`):

| Option | Default | |
|---|---|---|
| `BIB` | (required) | the Zotero / Better BibTeX bibliography |
| `CATHEDRA` | `uvx --from cathedra-slides cathedra`, or `uv run --all-extras --project <checkout> --package cathedra-slides cathedra` in a checkout of cathedra | the command the targets run |
| `SLIDES_SCHEDULE` | none | YAML `lectures: [{id, title, target}]`: titles, order, target times |
| `DECK` | the first deck | what `make serve` shows |
| `DEV` | none | `DEV=1`: `make html` builds for the author — **E** / shift-E open the sources, references link to Zotero — it writes the sources' absolute paths into the output: not for publishing |
| `PORT` | 8000 | dev server port |
| `OUT` | `out` | output directory |
| `SRC` | `.` | where the sources are (`lectures/`, `modules/`, `common/`, `widgets/`); the course directory stays Typst's root (`lib/`, `.cache/`, `out/`), so their paths start with `/$(SRC)/` |
| `DECKS` | every deck of `$(SRC)/lectures/` (`<id>.typ` or `<id>/<id>.typ`) | the decks `html` / `pdf` / `handout` / `check` build |
| `MDX_SRC` | `../src/modules` | cathedra MDX modules, for `make convert` |
| `MDX_MACROS` | `../src/lectures/common/macros.tex` | their MathJax macros |
| `MDX_BACKUP` | none | where `make convert` moves each MDX file it converted |
| `SITE` | `main` | the site the site targets build, serve and deploy (`sites:` in the schedule, `cathedra sites` lists them); the `-dev` targets are `SITE=dev` |
| `DESTDIR` / `DESTDIR_DEV` | `out/site` / `out/site-dev` | the course site (main / dev) |
| `SITE_DIR` | `DESTDIR`, `DESTDIR_DEV`, else `<DESTDIR's directory>/<site>` | the directory of the site `SITE` |
| `STATIC` | none | a directory copied as is into the site (e.g. an `externalPdf`) |
| `SITE_DECKS` | none (the site's root) | the decks' sub-directory of the site (with `STATIC`, the PDFs): the pages stay above it |
| `SITE_URL` / `SITE_URL_DEV` | none | the site's public URL, `site.url` in the templates (the site's `url` in the schedule wins) |
| `DEPLOY_DEST` / `DEPLOY_DEST_DEV` | none | where `deploy` / `deploy-dev` rsync the site (`host:/path/`; the site's `deploy` in the schedule wins) |
| `DEPLOY_PDF` | `yes` | `no`: deploy without (re)compiling the PDFs |
| `ZIP_OUT` | `$(SITE_DIR).zip` | the archive of `make zip` |
| `COURSE_PORT` | 9010 | port of `make serve-course` |

## The course site

`cathedra site` makes what a course publishes, from the schedule
(`SLIDES_SCHEDULE`, see [course](course.md#the-schedule)), for one of its
sites ([sites](https://github.com/bpiwowar/cathedra/blob/main/lib/cathedra/docs/course.md#sites):
`main` and `dev` by default, any other the schedule's `sites:` names; the
make variable `SITE`, the commands' `--site`, `--dev` being `--site dev`):

- `make site` builds every deck the site lists into `SITE_DIR/<id>/`
  (`SITE_DIR/SITE_DECKS/<id>/` when set; `SITE_DIR` is `DESTDIR` for main,
  `DESTDIR_DEV` for dev — `make site-dev` —, `dist/<site>` next to a
  `dist/production` for another: `make site SITE=ta`), copies `STATIC` there, and writes the
  pages (below; by default `index.html`). A deck directory no longer in the
  site is removed. The build fails if a text file of the site holds a local
  absolute path (the course directory, `$HOME`).
- `make site-pdf` / `site-pdf-dev` compile the `pdf: true` decks to
  `<decks>/pdf/<id>.pdf`, the index's PDF links (with the widget pictures,
  `make snapshots`). A PDF is compiled again only when the MD5 of what its
  last compilation read changed: `.cache/pdf/`; `FORCE=1`
  compiles them all.
- `make deploy` / `deploy-dev`: first, the destination directory must exist
  (rsync only creates its last level): if it does not, the deploy asks on the
  terminal whether to create it (`mkdir -p`, over ssh for `host:dir`), and
  stops on anything but yes; never created silently, nor with `DRY=1`. Then
  the `pre-deploy` hook, the site and its PDFs (not with `DEPLOY_PDF=no`),
  then rsync to the site's `deploy` in the schedule, else `DEPLOY_DEST` /
  `DEPLOY_DEST_DEV` (main / dev; an error if none); the URL likewise, the
  site's `url`, else `SITE_URL` / `SITE_URL_DEV` (make asks the schedule with
  `cathedra sites --get SITE KEY`, only when it has a `sites:` block):
  `--delete` for the whole site, or, with `SITE_DECKS`, for the decks'
  directory only — the pages are copied next to what else is there (say a
  `practical/` the course deploys itself), which is left alone. `DRY=1`
  runs `rsync -n`: what would change, nothing sent.
- `make site-force` / `site-dev-force` start from an empty directory; `make
  zip` archives the site (no PDFs).

### Pages and templates

The pages are the core's (`cathedra.site`, see
[the course file](https://github.com/bpiwowar/cathedra/blob/main/lib/cathedra/docs/course.md)): [Jinja2](https://jinja.palletsprojects.com/)
templates, fed by every installed plugin; the slides give the lectures. With
nothing configured, the site has one, `index.html` (cathedra's): the decks in
order, with their PDF link (`pdf: true`), `[dev]` badge, synopsis
(`#synopsis` before the title slide, else the schedule's `summary`) and a
foldable outline (sections, sub-sections, their `#synopsis` and time at
`timePerSlide` minutes per slide, 2 by default; the times only in the
development sites — those including the `dev` entries, or saying `dev:
true` —, unless the schedule's `timing` (or the site's) is `true` or `false`). A lecture with
`externalPdf` (a path in the decks' directory, e.g. from `STATIC`) is only a
link. With `SITE_DECKS`, `<decks>/index.html` redirects to it.

The schedule's `site:` block says more (paths relative to the schedule):

```yaml
site:
  templates: slides/templates   # searched before cathedra's
  data:                         # loaded (JSON, YAML; .md, .html, .txt
    readme: STUDENT_README.md   # as text) as data.<name>
  pages:                        # the default:
    - {template: index.html, out: index.html}
    - {template: cathedra/redirect.html, out: slides/index.html, to: ./}
```

cathedra knows its own keys only; any other key of the schedule (on a
lecture or at the top) goes to the templates as is. Each site sees the
schedule and the data through its rule: in `main`, every list entry with
`dev: true` (or the tag `dev`) is dropped, at any depth. A template sees:

- `lectures`: the listed ones, each its schedule entry plus `deck`, `url`,
  `pdf_url`, `synopsis` (HTML), `outline` (`total`, `sections`: `kind`,
  `title`, `href`, `time`, `synopsis`, `children`);
- `schedule`, `data`, `site` (`name`, `dev`, `url`, `decks`, `live`,
  `audience`, `teacher`, `solutions`, and the site's other keys), `t` (the
  wording), `lang`, `page` (its entry in `pages`, e.g. `page.to`);
- `url(path)`: a path from the site's root (or a URL) as a link from the
  page; the filter `index_by(key)`: a list of mappings by that key.

- `data.practicals`: with the notebooks plugin (cathedra-notebooks,
  `cathedra-slides[notebooks]`), the manifest of the practicals the site
  hands out (`cathedra notebooks manifest`), unless `site.data` names a file
  `practicals`, which wins.

A course's `index.html` extends cathedra's and fills its blocks (`head`,
`style`, `title`, `lecture`, `lecture_extra` — inside a lecture's `<li>`,
after its outline — `after_lectures`, `scripts`). Practicals, say, from the
notebooks plugin (`data.practicals`) and a `practicals:` key on each lecture:

```jinja
{% extends "cathedra/index.html" %}
{% set practicals = data.practicals.practicals | index_by("id") %}
{% block lecture_extra %}
  {% for id in lec.practicals or [] %}
    <div><a href="{{ url(practicals[id].path) }}">{{ practicals[id].name }}</a></div>
  {% endfor %}
{% endblock %}
```

A course that writes data files refreshes them with its own `site-data::`
rule (run before every site build), and may prepare a deploy with
`pre-deploy::`; the practicals no longer need one (they used to: `make -C
../pratical manifest MANIFEST=...`, a `site.data` file):

```make
include ../cathedra/typst/makefile.mk

site-data::
	./tools/refresh-data.sh
```

The wording is English; `lang: fr` at the top of the schedule translates it,
and `index: {lectures: Cours}` overrides a string (`title`, `lectures`,
`practicals`, `optional`, `outline`, `expandAll`, `collapseAll`).

`make serve-course` is the dev server of the whole course (port
`COURSE_PORT`, 9010) as the site `SITE` lists it (main by default), `make
serve-dev` as the dev site does (with the `dev: true` entries): the pages (the index on `/`;
rendered again when a source, a template or a data file changes, the page
reloading), and under `/[SITE_DECKS/]<id>/` the
deck's own dev server
(live reload, E, H…), started on its first request on the socket
`out/<id>.sock` and stopped with this server; a deck server already on that
socket (`make serve DECK=<id> SOCKET=out/<id>.sock`) is used as is. Other
paths are files of `STATIC`, then of the site (another than main: then of
main's) (their `pdf/`).

## Overflow

Touying warns when a slide's content goes past the page; `make check` turns
that into an error. Shorten the slide, split it, or use `#cols`.

## PDF variants

A handout (`make handout`, or `--input handout=1`) keeps the last step of each
slide. Content that should differ there uses `#print[…]` / `#web[…]` (the
handout is a print output), or tests `is-handout`.

The page shape is `"16-9"` by default (841.89pt, A4, wide). The course sets
another with `academic(aspect-ratio: "16-10")`, a deck with
`course-theme.with(aspect-ratio: "16-10", …)`, and a single compile with
`--input aspect-ratio=16-10` (which wins over both). Any `"W-H"` works:
`"16-10"` (WXGA / WUXGA projectors, MacBook screens), `"4-3"`, …

```bash
typst compile --root . --font-path cathedra/fonts lectures/lecture-1.typ out.pdf \
  --input todo=0      # no work-in-progress notes (the typst CLI, if installed)
```

## What the students get

One rule: what is the author's — work marks, `dev: true` entries, outline
times, author tools — stays out of the **students' sites** (`main`: `make
site`, `deploy`, `site-pdf`) and their PDFs; every other build keeps it. A
site's notes (work marks, speaker notes) are on when it is a teacher's
(`audience: teacher`) or a development site (it includes the `dev` entries,
or says `dev: true`); what it lists is its rule's.

| | dev server, `make html` | `make pdf` / `handout` | dev site (`site-dev`, `deploy-dev`, `site-pdf-dev`) | production site (`site`, `deploy`, `site-pdf`) |
|---|---|---|---|---|
| `#todo`, `#to-check`: note, slide type, frame, badge | yes (**M** hides) | slide type only (no note) | the web: yes; PDFs: slide type only | **no** |
| 👀 *not in the bibliography* after a reference | yes | no | the web: yes; PDFs: no | **no** |
| speaker notes (`#speaker-note`): speaker view (**S**), 📝 *notes* icon (**M** hides) | yes | no | the web: yes; PDFs: no | **no** (not in the HTML nor the outline) |
| `dev: true` lectures and list entries (schedule, data) | – | – | yes | **no** |
| outline times on the index | – | – | yes | **no** (`timing:` changes both) |
| author tools (**E** opens the sources, Zotero links) | dev server, `DEV=1` | no | no | no |

The work marks have a single switch, the Typst input `todo`: `show-work`
in lib/slides.typ is false with `--input todo=0`, which the production
site and its PDFs are compiled with, and nothing else is. For a PDF of your
own without them: `typst compile … --input todo=0` (below). The other slide
types (`optional`, `practical`) are content: they stay everywhere.

## Without cathedra

A course does not depend on cathedra being maintained: a clone of it
compiles to PDF with plain `typst compile`, and its authors can stop using
the tool at any time. Typst does all of the typesetting, and the engine's
Typst world is the typst CLI's (the same packages, from Typst Universe, and
the fonts built into Typst, plus the engine's `fonts/`). What the tool adds
is the web version (the viewer, the live widgets), the course site, and
generated files that only improve the PDFs:

| Generated (gitignored) | Without it |
|---|---|
| `lib/refs-links.json` (`make setup`) | the icon of `#reference` has no link |
| `lib/zotero-sources.json` (`make setup`, `ZOTERO`) | a figure from Zotero is listed as "Zotero item KEY" in the deck's sources |
| `.cache/widgets/` (`make snapshots`) | a widget shows its `fallback`, or a dashed frame |

The course reads them only when cathedra compiles (`generated` in
`lib/slides.typ`, set by `--input cathedra=1`): the files git keeps are
enough for the rest. In particular:

- the decks cite the course's `.bib` itself, with the engine's style
  (`bib-style`): see [citations](citations.md) (a duplicate key fails);
- an image fetched by `make images` is written to its path, a file of the
  course to commit: see [images](images.md#fetched-images).

```bash
git clone --recurse-submodules <course> && cd <course>
typst compile --root . --font-path cathedra/typst/fonts \
  src/lectures/lecture-1/lecture-1.typ lecture-1.pdf
```

(`--input handout=1` for the handout.) The engine comes with the course: a
`cathedra` submodule, or a copy of the package's `typst/` directory in
place of the `cathedra` link; once it is published on Typst Universe, the
decks import it as a package.

**Kept that way by `make check`:** besides the normal compilation, it
compiles every deck as plain typst does (no `cathedra` input) and fails
when that compilation fails, or reads a file that git ignores and does not
track (a clone would not have it). Whatever adds such a dependency, a
migration, a tool or a hand edit, is caught there, not on the day the tool
is gone. The engine's tests also compile a made-up course with the typst CLI
(when installed), without its generated files.
