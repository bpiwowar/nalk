# Restructuring cathedra: a core and resource plugins

Status: **draft, under discussion** (2026-12-10). Nothing here is implemented
yet; this document is the place to revise the design before planning the work.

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
| `cathedra` | the core: course model, variants, plugin interface, site, sync and deploy, assets, provenance | course-level parts of today's `cathedra` |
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

1. Split the repository into a workspace: extract `cathedra` (core) and
   `cathedra-typst` with `cathedra-slides` as the only plugin, **with no
   change in behaviour**.
2. Port jupytext-notebook-helper as `cathedra-notebooks`: the second plugin,
   and the real test of the interface (notebooks differ most from slides).
   Move the variant flags of `course.yaml` to the core's model.
3. `cathedra-documents`, once the interface has survived two plugins.
4. Assets, then browse / import / origins.

## Open questions

- Plugin interface details (see above); incremental builds.
- Versioning: lockstep releases for all packages, or per package.
- `course.yaml` schema: one file for everything, or a per-plugin section
  (today: `site:`, `practical:`).
- Where documents' LaTeX support lives (engine outside Typst: latexmk,
  tectonic?).
- Migration of existing courses (llm@mind, CDiscount): a `cathedra migrate`
  step, or by hand.
