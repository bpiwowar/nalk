# Changelog

The Typst engine's changes, by **API version**: the integer in
[`VERSION`](src/typst_slides/typst/VERSION). A course records the version its sources are migrated
to in `.slide-app-version` (missing = 1); `make migrate` brings it up to date
(see [docs/upgrading.md](docs/upgrading.md)). The format follows
[Keep a Changelog](https://keepachangelog.com/).

## Unreleased

### Added

- What builds on what: `#module-meta(prereqs:)` is now checked, with
  `#needs(…)` (what a slide uses) and `#see(…)` (a reference, with its
  lecture's number). `make deps` / `nalk deps`, also run by `nalk check`:
  unknown ids are errors, a broken order warns. The dev servers draw the
  graph (`/_deps`, **shift-D**). See docs/authoring.md.
- `make fix-refs` / `nalk fix-refs`: the references that `nalk sync` cannot
  complete, fixed one by one, after asking: an old entry of the .bib replaced,
  a preprint updated in the local Zotero (10) into the version cited. The
  messages of `sync` tell the two cases apart. See docs/citations.md.
- `nalk label` finds the headings and labels with Typst's parser.
- `#sourced(..sources, fact)`: a fact with its source(s), a publication (as
  `#reference`) or a web page (as `#source`). On the web, hovering a
  reference line or an entry of the ⓒ list outlines the facts it backs,
  and hovering a fact names its sources (docs/sources.md).
- The deck's references list a paper once, whether given by its identifier
  alone or with its text.
- Slide titles: a light rule from the title to the right margin; `#subhead`
  has a square marker, smaller and lighter at each level (`marker: none`).

### Changed (API 5)

- The Typst files are two Typst packages, `@local/nalk:0.1.0` (the
  library: `slides.typ`, its CSL styles) and `@local/nalk-academic:0.1.0`
  (the template), in `typst/packages/local/<name>/0.1.0/` (the layout of
  typst's `--package-path`). The engine serves them from the installed
  package; plain typst: `--package-path "$(nalk paths packages)"` (a
  submodule: `<submodule>/typst/packages`). `make install-vscode` gives
  Tinymist the package path. Typst Universe later: `@preview/…`, one line.
- No `nalk` link in a course: `nalk setup` (`make setup`) makes
  none; a course includes `makefile.mk` from its path, or `include $(shell
  uvx --from nalk-slides nalk paths makefile)`. `nalk paths
  makefile|packages|fonts` prints where they are.
- The course file: a lecture lists its decks, `slides: [{deck, pdf, title,
  target, timePerSlide, tags}]` (`{pdf: PATH}`: a PDF only, was
  `externalPdf`; a name alone: a deck); the course-wide `timePerSlide` and
  `timing` go in the `slides:` block. The pages list every lecture
  (nalk's core), each with its decks in `lec.slides` (`deck`, `title`,
  `url`, `pdf_url`, `synopsis`, `outline`, `recorded`); a lecture without
  slides shows its title. A deck follows its lecture in a site unless its
  own tags decide.
- No `dev: true` (the tag `dev`) and no `--dev` option (`--site dev`);
  `nalk build --author` (make `AUTHOR=1`, was `--dev` / `DEV=1`).
- Each site of the course file has its make targets, `site-<site>`,
  `site-pdf-<site>`, `site-force-<site>`, `deploy-<site>`, `serve-<site>`
  (`site-dev`, `deploy-dev`, `serve-dev` among them; `site-dev-force` is
  `site-force-dev`); `SITE` stays the plain targets' variable.
- `SLIDES_SCHEDULE` is gone: `COURSE_YAML` (default: `course.yaml` here or
  above).

### Migration (API 5)

`make migrate` rewrites the imports by path (`/nalk/typst/lib/slides.typ`,
`/nalk/lib/slides.typ`, the academic template) to the packages, and
gives the widgets' pictures as paths in `common/course.typ`. Then: the
Makefile's `include` (above), `--package-path` for plain typst, the course
file's lectures (`slides:` entries, tags; docs/course.md).

### Added

- Sources (docs/sources.md): `#source(title:, author:, url:)` and
  `#img(…, source:)` (by default the `origin`'s: its URL, or the Zotero item
  of the annotation) say where a slide's material comes from. The academic
  template shows a ⓒ at the top right of a page with sources (`sources-mark`:
  on the web a list of them, in print a link to the list) and adds an
  appendix *References and sources* (`sources-appendix`): every `#reference`
  and every source of the deck, once, with the slides it is on.
  `nalk sync --zotero` keeps the figures' Zotero items in
  `lib/zotero-sources.json` (gitignored), given to `course-setup` as
  `zotero-sources:` by the course's `common/course.typ`. A source's `date:`
  (when the page was seen) is shown, with a link to the page's copy in the
  Wayback Machine nearest to that date (`wayback-url`). On the web, the ©
  list says what each source is for (its images are outlined, the one under
  the mouse highlighted); a figure from Zotero is a publication, linked as
  `#reference` is (the Zotero item in dev, else its DOI / URL; its .bib
  entry in the lists when there).
- Slide times (docs/timing.md):
  - **ctrl-alt-T**, in a deck served by nalk, records the time each slide
    is on screen into the course's `timings.jsonl` (append-only, locked);
  - `make timings` / `make timing-apply` (`nalk timing show|apply`), or
    the live index page's *write timings*, write the times into the slides
    as `#timing("<day>", "4m30s")`, one per day the lecture was given;
  - a slide needs its latest `#timing`, else the estimate: the times of
    `make outline` and of the index page add them up.
- `#target("25m")` after a section's heading (the deck's: at the top): the
  time to spend on it. The budgets are shared down to the slides in
  proportion to their times, with a warning when parts' targets do not fit
  their parent's (`make outline`, the build log).
- Speaker view (**S**, Reveal's notes plugin), with a panel that says whether
  the talk and its current sections are late against their budgets, and the
  slide's notes (Touying's `#speaker-note`) and times. The outline carries
  `timings`, `notes`, `plan` (slides), `target`, `budget` (outline format 3).
- The 📝 *notes* panel shows the speaker notes typeset by Typst (math, bold,
  lists), the speaker view their text as before: the web builds with notes
  compile with `--input speaker-notes=1`, the template collects each slide's
  notes (`speaker-notes-meta`) and typesets them after the deck, a page
  each (`speaker-notes-pages`), which the build takes out of the deck and
  names in the note's `<p class="nalk-note" data-svg>`. A template of
  one's own calls both (docs/templates.md); PDFs, plain typst and the
  production site are unchanged.

- `step-figure(fig, ..captions)` (lib/slides.typ): a step figure and its
  captions, the figure scaled to the space the slide leaves (the same at
  every step; in a handout, above all the captions), with an optional
  `corner:` (e.g. a mini-map); no per-figure scale factor for slides and
  handouts. `fig-fit(body, max: 150%)` (lib/figures.typ): the scaling alone.
  The figure's room is that of all its steps, measured once per slide;
  `size-from:` takes it from some steps only (numbers or names).
- The site's pages are Jinja2 templates (site_pages.py): by default
  nalk's `index.html` (the decks, their PDFs, synopses and outlines); the
  schedule's `site:` block adds the course's templates (`site.templates`,
  extending `nalk/index.html` and filling its blocks), data files
  (`site.data`, as `data.<name>`) and pages (`site.pages`). Any schedule key
  nalk does not know goes to the templates as is; `dev: true` list
  entries are dropped from the production site at any depth.
- `SITE_DECKS`: the decks (with `STATIC`, the PDFs) in a sub-directory of the
  site, the pages above it (a redirect in it); deploy rsyncs that directory
  with `--delete` and the pages without, leaving the rest of `DEPLOY_DEST`
  alone. `SITE_URL` / `SITE_URL_DEV`: `site.url` in the templates.
  `nalk site build|index|serve --decks --url`.

- The production site and its PDFs are compiled with `--input todo=0`: no
  `#todo` / `#to-check` note or slide type, no 👀 *not in the bibliography*
  (lib/slides.typ: `show-work`); the dev site keeps them.
  docs/building.md "What the students get": what each build includes.
- Data files in `.md` / `.html` / `.txt` are text in the templates; filter
  `markdown(shift=0)`.

### Changed

- The `#todo` / `#to-check` notes and the 👀 *not in the bibliography* are
  drawn on the web only: a PDF or a handout keeps the slide types alone.
- `target` (lib/slides.typ), the output's name (`--input target=…`), is now
  `output-target`: `#target(…)` is the time target.
- The tools that read or rewrite the sources use Typst's parser
  (`nalk_typst.calls`: `find_calls`, `find_nodes`, from the native module)
  instead of regular expressions and hand-written scanners: references
  (`nalk sync`, annotate), `#timing`, `annot`, `#todo` / `#to-check`, `img`,
  the outline, `nalk space`, `nalk label`. Fixed with it: a `#reference`
  with a comment or a named argument between its arguments was not fetched;
  calls in comments were found (`annot`, `img`: commented images produced);
  a bare `===` was not a heading for `nalk space`; a heading's label was in
  its outline text.
- References: an entry appended twice to the .bib (fetched while a commit
  had stashed the changes) is dropped again; no fetch while git commits.

### Removed

- The built-in practicals: `PRACTICAL_MANIFEST`, `--practicals`, the
  schedule's `practicals:` handling. A course renders them in its own
  template (see docs/building.md "Pages and templates"). The hooks are
  renamed: `practical-manifest::` -> `site-data::`, `practical::` ->
  `pre-deploy::`. With `SITE_DECKS`, `make site-force` once (deck builds
  left at the site's root are removed, other old files are not).

## API 4 (typst-slides 0.1.0)

A clone of a course compiles with plain `typst compile`: nothing it needs is
generated and gitignored (docs/building.md, "Without typst-slides").

### Changed

- The course's generated data is read only when typst-slides compiles:
  `generated` (lib/slides.typ) is true with `--input typst-slides=1`, which
  every typst-slides compilation passes; `common/course.typ` reads
  `if generated { (…json(…)…) } else { (:) }`. Without it: no link on the
  references' icon, the widgets' fallbacks.
- The decks cite the course's `.bib` itself, with the engine's style:
  `bibliography("/src/main.bib", style: bib-style)`. `typst-slides sync`
  only writes `lib/refs-links.json`, and fails on a duplicate key (listed,
  with its lines) instead of writing a deduplicated `lib/refs.bib`; fix
  duplicates in Zotero. `lib/refs.bib` and `lib/refs.csl` are no longer
  written.
- `make images` writes a fetched image to its `path(…)`, a file of the course
  to commit (format from its extension), instead of `.cache/images/` and a
  manifest. `#img("https://…")` (a URL as the image) and `filename:` are
  gone: give `path(…)` and `origin:`.
- `make check` also compiles each deck as plain typst does, and fails when
  that fails or reads a file git ignores and does not track.

### Migration

`make migrate` (it passes the Makefile's `BIB` as `SLIDES_BIB`):
`course-data` gated by `generated` (its `image-cache` line removed),
`style: "/lib/refs.csl"` -> `style: bib-style`, `"/lib/refs.bib"` -> the
course's `.bib`. Reported, by hand: `#img("https://…")` (download the image,
or give `path(…)` and `origin:`, then `make images` and commit it). Then
`make setup`: it fails on duplicate keys until they are fixed in Zotero.

## API 3

### Added

- An empty `===` continues the previous slide's title, numbered:
  `Title (2)`, `Title (3)`… (`slide-title()` in `lib/slides.typ`, used by
  the template and `#sidebar`).
- `#allow-breaks[…]`: an opt-in slide whose content goes on to more pages
  (beamer's `allowframebreaks`), titled `Title (2)`…, each page a slide of
  its own in the viewer and the outline (`cont` in the page markers).
- `academic(list-spacing: 0.9em)`: more space between list and enumeration
  items (was Typst's line spacing, 0.65em).

### Changed

- `make serve-course` shows the production site (no `dev: true` deck or
  practical); the new `make serve-dev` shows the dev site, as
  `serve-course` did before (`typst-slides site serve --dev`).

- The engine and the templates read no file of the course: the course's
  `common/course.typ` reads its generated data (`lib/refs-links.json`,
  `.cache/images/manifest.json`, `.cache/widgets/manifest.json`) and gives it
  to the template, `academic(data: course-data)` (`course-setup` in
  `lib/slides.typ` for another template). The `img-cache` and `widget-shots`
  inputs are gone: a plain `typst compile` shows the fetched images and the
  widget pictures.
- The `academic` template is a package directory,
  `templates/academic/academic.typ` (`typst.toml`: `slides-academic` 1.0.0,
  `[tool.typst-slides] api = ">=3, <4"`); `templates/academic.typ` still
  imports it (deprecated).

### Added

- `api-version` and `assert-api(min, before, who:)` in `lib/slides.typ`: a
  template checks the engine API at compile time; `make check` checks the
  `api` range of the templates in use.

### Migration

`make migrate` rewrites the template import and adds the course data to
`common/course.typ` (`#let course-data = (…)` after the imports, `data:
course-data` in the `academic(…)` call).

## typst-slides 0.1.0 (the engine as a Python package)

### Changed

- The engine is the `typst-slides` Python package (`uvx typst-slides`, or a
  slide-app checkout through `uv run --project`): the make targets run
  `$(TYPST_SLIDES) <command>` instead of `node build.mjs` / `tools/*.mjs` and
  the typst CLI. No Node at run time: Typst is built in (crates.io Typst
  0.15.1, a native module), the viewer is shipped prebuilt, a course's
  widgets are bundled by an esbuild binary fetched once.
- The web pages come from Typst's own SVG export (with a text layer and the
  links added by the engine) instead of typst.ts's: same viewer, same
  behaviour; the SVG contract is in docs/viewer.md.
- Widget pictures (`make snapshots`) and the viewer tests use Playwright
  (`typst-slides[browser]`) instead of Puppeteer.
- Decks are compiled in parallel threads of one process (`check`, `pdf`,
  `site`, `outline`), sharing Typst's cache.
- The help (H) reads `docs.json`, written next to the dev decks.

### Removed

- The MDX engine (webpack, Reveal MDX decks, the `slide-app` Node CLI): the
  last version with it is slide-app `d84f011`. `make convert` (MDX to Typst)
  stays (`typst-slides convert`).

## API 2

### Added

- A slide's number of steps is found by itself: `#frag`, `step(n)` in
  `#items`, `#annot(step:, until:)`, `#svg-steps`, `#overlay` shapes,
  `#step-captions` and `#interactive(snapshots:)` are counted as Touying's
  `#pause` / `#only` / `#uncover` are, at any depth (frames included).
  `#steps(n)` is only needed for an `#at-step` figure alone, or a step
  function inside a `context` / `layout` / CeTZ canvas (a step the slide does
  not reach stops the compilation, saying so); `#steps("a", "b")` still names
  steps. `#steps(n)` keeps working (a minimum). `step-marks(body)` makes the
  steps of a component's own `layout`-ed body visible.
- Dev server: a red bar at the bottom of a step that overflows, with the
  excess (*height +92pt*).
- `academic(aspect-ratio: "16-10")` (or a deck's `course-theme.with(aspect-ratio: …)`,
  or `--input aspect-ratio=16-10`): any `"W-H"` page shape, 841.89pt wide.
- `tools/migrate.py` and `make migrate` (`DRY=1`): migrate a course's sources
  to the engine's API version; `make` warns when the course is behind.
- `VERSION` (the engine's API version) and `.slide-app-version` (the course's).
- Native term lists: `/ Term: description` (and `#set terms(spacing: …)`),
  styled by the template.
- Block quotes are Typst's own: `#quote(block: true, attribution: …)[…]`
  (the attribution can be a label, which cites).
- Figure captions are Typst's own: `#figure(img(…), caption: […])` (small,
  centred, not numbered).
- `#img` with only `vh:` or `vw:` scales the whole image (proportions kept,
  smaller if wider than the space), never cropped.

### Changed

- The web viewer shows the pages as SVG only (the PDF.js viewer is gone); the
  PDF mode of the viewer no longer exists.
- `#img` without a size is inline, so images side by side stay on one line.
- `make clean` also removes the fetched images cache (`.cache/images`).

### Deprecated

- `#dt[term]` + `#dd[description]` (and `#dt(above: …)`): use
  `/ Term: description`. Aliases kept.
- `#citation(source: X)[…]`: use `#quote(block: true, attribution: X)[…]`.
  Alias kept.

### Removed

- `#img(…, caption: […])`: use `#figure(img(…), caption: […])`.
- `#ext(url)[…]`: use `#link(url)[…]`.

### Migration

`make migrate` rewrites: `#img(caption:)` to `#figure`, `#dt`/`#dd` to term
lists (including the pair split over two `#frag` blocks), `#citation` to
`#quote`, `#ext` to `#link`. A `#dt` followed by several `#dd`, or with no
`#dd` right after it, is reported and left as is. The spacing of the old
`#dt(above: …)` becomes a `#set terms(spacing: …)` inside a `#[ … ]` block
around the group (or inside the `#frag`): left open in a module, a `#set`
makes Touying add a blank page after the last slide of the file.

## Earlier (API 1)

The engine before versioning, newest first:

- SVG pages viewer; morphing figures (`#morph`) moving parts between step
  pages, computed in the viewer.
- Course site without webpack: index page, `make site`, `site-pdf`, `deploy`,
  `zip`, `serve-course`.
- Images fetched at build time (URL / Zotero origin), downsampled
  (`make images`, `check-images`); `unused-media`, `optimize-images`,
  `install-vscode`, `open-slide`.
- "In detail" slides (`#details`, `#details-link`), `#overlay` shapes over
  images, `#svg-object`, `#svg-steps`; viewer keys O (overflowing slides),
  Z (Zotero items), details navigation, i18n, toasts.
- Pictures of React widgets in the PDFs and handouts (headless Chrome,
  cached; `make snapshots`); widget snapshots of any state.
- `#task`, `#summary`, `#hypothesis`, `#exercise`, `#codeframe`, `#prompt`,
  `#placeholder`, `#circled`.
- Element annotations `#mark` / `#annot`, drawn by Typst, moved with shift-O.
- `mdx2typ` conversion of MDX modules and decks; `make outline`,
  `duplicates`, `space`, `format`, `live-test`.
