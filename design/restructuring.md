# Restructuring cathedra: a core and resource plugins

Status: **in progress** (2026-12-10). Steps 1 to 3 of the
[order of work](#order-of-work) are done, then the layout and the course
file were reworked (what was decided: [done so far](#done-so-far); the
later decisions, [after step 3](#after-step-3), supersede the earlier ones
where they differ); the rest is still the place to revise the design.

## Why

cathedra started as a slide engine and grew course-level features (the site,
its index page, deployment, the dev/production split). Next to it,
jupytext-notebook-helper builds the practicals (student / teacher / solution
notebooks) with its own make rules, and the two talk through `course.yaml`
flags that each side reads in its own way, plus a manifest
(`slides/practicals.json`) that one side writes for the other. Course
documents with two versions (subject / corrigé, in LaTeX or Typst) have no
home at all.

The aim: one teacher-side tool that knows the whole course, with each kind of
resource (slides, notebooks, documents) a plugin of it.

## Scope

cathedra is **teacher-side only**: it builds, checks, serves and deploys.
The student side (cs-lab: `course update`, its shared environment on PPTI)
stays as it is, outside cathedra. What cathedra publishes for it (see
[the contract with cs-lab](#the-contract-with-cs-lab)) becomes a documented
format.

## Packages

cathedra has, as far as we know, a single user: the names can be reused and
redistributed freely.

| Package | Role | Takes over |
|---|---|---|
| `cathedra` | the core: course model, sites, plugin interface, site pages, sync and deploy, assets, provenance | course-level parts of today's `cathedra` |
| `cathedra-typst` | the Typst layer shared by slides and documents: the Rust engine (`world.rs`, `pages.rs`), fonts, CSL, citations by identifier, Zotero, common Typst library and theme | `engine.py`, `rust/`, `webfonts.py`, `zotero.py`, `csl/`, `fonts/` |
| `cathedra-slides` | decks: Touying templates, the Reveal.js viewer, widgets and snapshots, overflow, timing, outline, MDX conversion | most of today's `cathedra` |
| `cathedra-notebooks` | Python notebooks: percent-format sources, student / teacher / solution versions, execution checks, Colab / local layouts | jupytext-notebook-helper |
| `cathedra-documents` | LaTeX- or Typst-based documents with several versions (subject / corrigé, ...) | (new) |

Today's grouping of the code, for reference:

| Today | Goes to |
|---|---|
| `site.py`, `site_pages.py`, `site_templates/`, `sync.py`, `course_server.py`, deploy targets | `cathedra` |
| `rust/`, `engine.py`, `webfonts.py`, `zotero.py`, `csl/`, `fonts/` | `cathedra-typst` |
| `images.py`, `optimize_images.py`, `unused_media.py`, `svg_bbox.py` | mostly shared (`cathedra` or `cathedra-typst`) |
| `viewer/`, `widgets.py`, `snapshots.py`, `overflow.py`, `timing.py`, `outline.py`, `spacing.py`, `convert/` | `cathedra-slides` |

Typst packages (Typst Universe) follow the same split: a common library and
theme with `cathedra-typst`, the slide templates (today's `cathedra`,
`cathedra-academic`) with `cathedra-slides`, document templates with
`cathedra-documents`.

**Repository layout**: one repository, several packages, released together: a
uv workspace for the Python packages, the Typst packages and the pnpm viewer
next to them. Separate repositories (or more submodules) would bring back the
version skew already felt with jupytext-notebook-helper.

## Core concepts

### Variants

Every kind of resource exists in several versions, and today each tool has
its own idea of them:

- slides: the audience view and the teacher notes; dev vs production decks
- notebooks: student / teacher / solution; `dev: true`; `solution: true`
- documents: subject / corrigé

The core owns a single model:

- **audiences**: student, teacher (extensible);
- **states**: dev (dev site only) vs published;
- **release rules**: e.g. solutions handed out (now, or from a date), per
  resource or course-wide, a resource's own setting winning.

A plugin only says how to build variant *X* of resource *Y*; which variants
go to which site, when, is decided once, by the core, from `course.yaml`.

Done (step 3) as **sites**: any number of named sites, each an inclusion
rule over tagged entries, an audience, a solutions policy, overrides
(`cathedra.sites`, [the course file](../lib/cathedra/docs/course.md#sites)).

### Plugins with structured access

Each resource kind is a plugin, registered through a Python entry point. It
gives the core:

- **discovery**: its resources in the course (from `course.yaml` and the
  sources);
- **structure**: titles, sections (slide titles, notebook sections), cited
  references, used assets: structured information the core can index,
  search and show (site page, outline, browsing other courses);
- **build**: a variant of a resource, and the list of its outputs;
- **check** and **serve** (optional): validation, a live dev server;
- **site entries**: what the course page shows for each resource.

The core drives everything from `course.yaml`: `cathedra build / serve /
check / deploy`. The make rules (`makefile.mk`, jupytext-notebook-helper's)
shrink to thin wrappers, and manifests passed between slides/ and pratical/
(`practicals.json`) disappear: the core sees every resource.

Open: the exact interface (Python protocol, sync or async, incremental
rebuilds and dependency tracking in the core or in each plugin).

### Assets

Data produced by a script and used by other resources, e.g.:

- `slides/tools/word2vec-data.py` computes coordinates a slide figure reads;
  a practical may compute the same;
- the HuggingFace datasets (`bpiwowar/abo-matching`, `bpiwowar/lotte`, ...)
  are built by scripts, published by hand, loaded by the notebooks.

An asset is declared once, with its script, outputs, and optionally where it
is published:

```yaml
assets:
  - id: word2vec-coords
    script: slides/tools/word2vec-data.py
    outputs: [slides/src/data/word2vec.json]
  - id: abo-matching
    script: datasets/abo-matching.py
    publish: hf://bpiwowar/abo-matching
```

The core reruns a script when it changes, records where each asset comes
from, and resources refer to assets by `id`. Generated data stays optional
for compiling (decks compile from git with plain typst).

### Other courses: explore, copy, track the origin

Courses do not share teaching content "as is": each course is unique
(audience, language, pace, examples). What they share as is is infrastructure
and data: the bibliography setup, the Typst theme, widgets, datasets.

What helps instead is **exploring** other courses and **copying with
provenance**:

- **explore**: with the plugins' structured access, the core lists and
  searches the resources of any course on disk:

  ```
  cathedra browse ~/teaching/years/2026/cdiscount --kind slides --grep agent
  ```

- **copy**: `cathedra import <course>:<resource> [--translate en]` copies the
  files (translated by an LLM if asked) and records where they came from, in
  a sidecar (`.cathedra/origins.yaml`):

  ```yaml
  src/modules/agents/agents.typ:
    from: cdiscount:slides/src/modules/agents/agents.typ
    commit: 698e940
    translated: fr -> en
  ```

- **follow the origin**: `cathedra origins` lists the copies whose origin
  changed since the copy; `cathedra origins diff <file>` shows the upstream
  change, to port a fix by hand or with help; for a translation, only the
  upstream diff is translated, so local edits to the copy are kept. Notebooks,
  with their stable cell ids, could be followed cell by cell.

- **adopt**: `cathedra origins adopt` records the origin of files copied by
  hand before this existed (e.g. the modules llm@mind and the CDiscount
  course already share, some of them translations).

Open: sidecar vs a header comment in the copied file (survives moves, but
clutters sources and is per-format).

## The contract with cs-lab

cs-lab's `course update` depends on what the notebooks plugin publishes:

- the published manifest (resources, versions, files);
- stable cell ids in the notebooks;
- the URL layout (`practical/{local,colab}`, `practical/solution/...`).

This becomes a documented, versioned format in `cathedra-notebooks`, with a
test checking the produced manifest against it, so that a teacher-side
change cannot silently break student updates.

## Order of work

1. ~~Split the repository into a workspace: extract `cathedra` (core) and
   `cathedra-typst` with `cathedra-slides` as the only plugin, **with no
   change in behaviour**.~~ Done.
2. ~~Port jupytext-notebook-helper as `cathedra-notebooks`: the second plugin,
   and the real test of the interface (notebooks differ most from slides).
   Move the variant flags of `course.yaml` to the core's model.~~ Done.
3. ~~Any number of named sites, each saying what it includes, replacing the
   production / dev pair.~~ Done.
4. `cathedra-documents`, once the interface has survived two plugins.
5. Assets, then browse / import / origins.

## Done so far

**Step 1** (workspace): a uv workspace of five packages, released together
(same version): `cathedra` (the command, loading the plugins of the entry
point group `cathedra.plugins`), `cathedra-typst` (the Rust engine, fonts,
citations), `cathedra-slides` (decks, viewer, and the course site for the
time being), `cathedra-notebooks` (jupytext-notebook-helper, unchanged
behaviour: tp.mk, filters, manifest, release), `cathedra-documents` (empty).
The root links `typst` and `docs` into cathedra-slides, for the courses that
include `cathedra/typst/makefile.mk`.

**Step 2** (the core knows the course):

- *Course model* (`cathedra.course`): `course.yaml` read once (lectures,
  the practicals each introduces, `practical:`, `site:`), found through
  `--course`, `$CATHEDRA_COURSE`, `$SLIDES_SCHEDULE`, then `course.yaml`
  here or above. The slides' schedule and the notebooks' readers use it.
- *Variants* (`cathedra.variants`): an audience (student, teacher) and a
  state (published, dev); the flags keep their semantics: `dev: true` on a
  lecture (and its practicals) or a practical; solutions released by a
  practical's own `solution:`, else the course's `practical: {solution:}`;
  a source's header still wins (the notebooks' selection). The core
  answers (`course.practicals(variant)`, `released_solutions()`,
  `variant.keep(data)`); the notebooks' Makefile gets the same answers from
  `python -m cathedra_notebooks.schedule` (replacing the course's
  `course_order.py`).
- *Plugin interface* (`cathedra.kinds`, a `Protocol` + dataclasses): a plugin
  gives `kinds`; a kind has `name`, `variants`, `resources(course,
  variant)` (structure: id, title, summary, sections, dev, links, variants,
  extra), `site_entries(ctx)` (template variables and `data.<name>`),
  optionally `site_files`, `build`, `outputs`. Synchronous, no incremental
  builds in the core. `cathedra resources` lists them.
- *Pages in the core* (`cathedra.site`, templates `cathedra/index.html`,
  `cathedra/redirect.html`): the `site:` block, `data`, `dev` filtering,
  `url()`, wording; the slides give `lectures`, the notebooks
  `data.practicals` (a `site.data` file of the same name wins, for courses
  still writing it). The `cathedra site ...` commands and the course server
  stay in cathedra-slides: they build and serve decks, and call the core
  for the pages.
- *Notebooks as a plugin*: kind `practicals`, `cathedra notebooks manifest
  / schedule`; where the practicals are: `practical:` keys (`root`,
  `bundle`, `url`, ...) with discovery (`pratical/`, `practical/`, ... with
  a `[tool.cathedra-notebooks]` table). `practicals.json` and the slides'
  `site-data` rule are no longer needed (migration:
  `lib/cathedra/docs/course.md`). The make build (tp.mk) is unchanged.
- *The cs-lab contract*: `lib/cathedra-notebooks/docs/release-format.md`
  (version 1: release.json, bundle layout, cell ids, URL layout), checked by
  `cathedra_notebooks.contract` and its tests on a bundle tp.mk builds.

**Step 3** (sites):

- *The model* (`cathedra.sites`): a `Site` is a name, a `Rule`, an audience
  (student / teacher), a solutions policy (`course` / `all` / `none`),
  options (`url`, `deploy`, template keys) and the build's date.
  `cathedra.variants` stays as an alias (`Variant.site(dev)`, `PRODUCTION`,
  `DEV`, `strip_dev`). `Course.sites()` / `site(name)` read `sites:`; without
  it, `main` (`exclude-tags: [dev]`) and `dev` (`all`): the former
  production and dev sites, byte for byte (the llm@mind pages and manifests
  compared).
- *Tags* on any entry; `dev: true` is the tag `dev`. *Rules*: `all`, or
  `tags` / `lectures` / `exclude-tags` combined (exclusion wins; a practical
  follows its lecture unless its own tags decide; other list entries go
  only by their tags, untagged ones stay). No expression language.
- *Defaults and precedence*: `main` and `dev` always exist (a block changes
  them); a site without `include` leaves the dev entries out; a site's key
  replaces the course's top-level key of the same name (`lang`, `timing`,
  `timePerSlide`; `index` merged); a command's `--url` wins over the site's
  `url`, which wins over make's SITE_URL(_DEV); the site's `deploy` wins
  over DEPLOY_DEST(_DEV) / SSH_PATH(_DEV).
- *Release dates*: `solution:` (a practical's or the course's) may be a date;
  judged on `--today`, else `$CATHEDRA_TODAY`, else today.
- *A development site* (`site.dev`): its `dev:` key, else whether its rule
  includes the `dev` entries; it shows the outline's times (`timing: dev`)
  and, with a teacher's site (`site.notes`), the decks' work and speaker
  notes. *Audience teacher*: the slides have a notes build (`DeckBuild(notes=)`,
  Typst input `todo`), used for such a site; the notebooks list the teacher
  notebooks (`"teacher": true` in the manifest, `teacherDir`), and tp.mk
  builds and deploys them in the site's tree.
- *Commands*: `--site NAME` (`--dev` = `--site dev`, `--today`) on `cathedra
  site build / index / pdf / serve / decks`, `cathedra resources`, `cathedra
  notebooks manifest / schedule`, `python -m cathedra_notebooks.schedule`
  (where `--dev` stays the mode printing what a site holds back; new modes
  `--audience`, `--deploy`); `cathedra sites` lists them, `--get SITE KEY`
  for make.
- *Make*: `SITE` (default `main`) in makefile.mk (`site`, `site-pdf`,
  `deploy`, `serve-course`, `zip`; the -dev targets are `SITE=dev`;
  directories `DESTDIR`, `DESTDIR_DEV`, else `<DESTDIR's directory>/<site>`
  or `SITE_DIR`; url / deploy through `cathedra sites --get`, asked only when
  the course file has a `sites:` block) and in tp.mk (a site's own tree
  `$(DESTDIR_TP)-<site>`, `student/` and `student-dev/` unchanged, its
  selection from `COURSE_YAML`, room environment link `current-<site>`).
  The release format is unchanged (`shared_env` names the site's link).

### After step 3

No backward compatibility kept (the former names, `--dev`, `dev: true`,
`practical:`, `site:`, `$SLIDES_SCHEDULE`, `cathedra.variants` are gone):

- *Layout*: the five packages under `lib/` (`lib/cathedra`,
  `lib/cathedra-typst`, `lib/cathedra-slides`, `lib/cathedra-notebooks`,
  `lib/cathedra-documents`); the root links `typst` and `docs` still point
  into cathedra-slides. A course keeps cathedra as a submodule in
  `lib/cathedra` and lists the packages (one by one) as members of its own
  uv workspace, with its practicals (one `uv.lock`, one environment).
- *The course file, one block per concern*: `sites:`, `pages:` (the core's
  pages: `templates`, `data`, `render`), `slides:` (`root`, `src`,
  `timePerSlide`, `timing`), `practicals:` (`root`, `bundle`, `url`,
  `solution`...), `lectures:`; a kind's block is `Course.settings(kind)`. A
  `pages.data` file named like a kind's `data.<name>` is an error.
- *Neutral lectures*: a lecture is a session (`id`, `title`, `summary`,
  `tags`); each kind lists its entries under its own key (`slides: [{deck,
  pdf, title, target, timePerSlide}, {pdf: PATH}, name]`, `practicals:
  [...]`; `Lecture.items(kind)`). The core lists every lecture of a site for
  the pages; a kind attaches its entries with the hook
  `lecture_entries(ctx, lectures)` (`lec.slides`: the decks with their URL,
  PDF, outline; `lec.practicals`: the manifest's entries with `optional`,
  `tags`, `dev`); a lecture without entries of a kind is the templates'
  business. Any entry follows its lecture in a site unless its own tags
  decide (`Rule.item`, `Site.includes_item`).
- *Tags only*: `tags: [dev]`, no `dev: true` shorthand. *No `--dev`*: `--site
  dev` (`cathedra build --author` for the author's build, make `AUTHOR=1`;
  the schedule module's `--held-back`, and `--sites` for the names, as
  `cathedra sites --names`).
- *Make, a target per site*: `<target>-<site>` for every site of the course
  file (names cached until it changes; without one: main and dev):
  makefile.mk `site-`, `site-force-`, `site-pdf-`, `deploy-`, `serve-<site>`;
  tp.mk `rsync-`, `stage-`, `student-`, `teacher-`, `shared-env-`,
  `shared-env-log-<site>`. They run the plain target with `SITE=<site>`,
  which stays the plain targets' variable (main by default). Another site's
  build ignores SSH_PATH from the command line (its `deploy`, else
  SSH_PATH_DEV for dev).
- *Typst packages* (API 5): the library is `@local/cathedra:<version>`
  (slides.typ and what it reads: figures, hints, morph, csl/) and the
  template `@local/cathedra-academic:<version>` (importing the former), in
  `typst/packages/local/<name>/<version>/` (the layout of typst's
  `--package-path`; version: the workspace's). The engine serves them from
  the installed package (a loader of its own in the Rust world, before the
  system's packages); plain `typst compile --package-path <that directory>`
  (`cathedra paths packages`) compiles a clone. No `cathedra` link in a
  course any more; `cathedra migrate` rewrites the imports. Fonts stay
  engine-side (packages cannot ship fonts).
- *Universe, later*: publishing them as `@preview/cathedra` makes the
  courses' import a one-line switch (`@local/` to `@preview/`); the engine
  could then also serve `@preview/cathedra:<installed version>` from the
  installed package (no download, and the same files as the engine's API).

## Open questions

- Plugin interface: incremental builds; `build` / `outputs` are thin (make,
  the deck builder) and not yet what `cathedra build / deploy` would drive;
  whether `cathedra site` (today in the slides, as it builds decks) moves to
  the core once deploy does.
- The `practicals:` keys repeat what the practicals' Makefile sets (ZIP,
  SOLUTION_DIR...): one place (the course file, read by tp.mk) would avoid
  a drift.
- Versioning: lockstep releases for all packages, or per package.
- `course.yaml` schema (validation) for its blocks.
- Where documents' LaTeX support lives (engine outside Typst: latexmk,
  tectonic?).
- Migration of existing courses (llm@mind, CDiscount): a `cathedra migrate`
  step, or by hand.
- Sites (after step 3): the course server and `cathedra site` keep a site
  chosen at start (a `sites:` change needs a restart); tp.mk asks the
  schedule per site at parse time (four short Python runs for a site other
  than main); a site's `deploy` is one destination for the slides' pages
  and (under the practicals' `url`) the practicals — two hosts need two
  sites; a teacher's site has no student-facing marker in the decks beyond
  the notes (no "teacher" slide content of its own); dates are only judged
  when a build runs (no scheduled deploy); `make check-makefile` reports
  the new option list (SITE, SITE_DIR) until `make update-makefile`.
