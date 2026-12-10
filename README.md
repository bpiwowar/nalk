# cathedra

Teacher-side tools for a course: lecture slides, practicals (notebooks), and
the course's web pages built from them. It is a
[uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/) of
several Python packages, released together (same version).

What the students run (`cs-lab`: `course init / update / lab`) is **not**
part of cathedra: cathedra publishes files in a documented format
([release format](lib/cathedra-notebooks/docs/release-format.md)), cs-lab reads
them.

## The packages

| Package | Directory | Role |
|---|---|---|
| `cathedra` | [`lib/cathedra/`](lib/cathedra/README.md) | **core**: the `cathedra` command, the course model (`course.yaml`), its sites (what each includes, for whom, released solutions), the course's pages, the plugin interface |
| `cathedra-typst` | [`lib/cathedra-typst/`](lib/cathedra-typst/README.md) | the Typst layer: a Typst compiler in Rust (maturin), web fonts, citations by identifier, Zotero |
| `cathedra-slides` | [`lib/cathedra-slides/`](lib/cathedra-slides/README.md) | plugin, kind `slides`: Typst (Touying) decks, the web viewer, PDFs, the site's build / dev server / deploy commands |
| `cathedra-notebooks` | [`lib/cathedra-notebooks/`](lib/cathedra-notebooks/README.md) | plugin, kind `practicals`: percent-format Python sources → student / teacher / solution / Colab notebooks (make rules `tp.mk`), the students' bundle and `release.json` |
| `cathedra-documents` | [`lib/cathedra-documents/`](lib/cathedra-documents/README.md) | plugin (empty for now): documents with several versions (subject / corrigé) |

Dependencies go one way:

```mermaid
graph LR
  slides[cathedra-slides] --> core[cathedra]
  slides --> typst[cathedra-typst]
  notebooks[cathedra-notebooks] --> core
  documents[cathedra-documents] -.-> core
  slides -. "extra [notebooks]" .-> notebooks
```

`cathedra-typst` depends on none of ours. The core knows no plugin by name:
it loads whatever is installed through the entry-point group
`cathedra.plugins` ([plugins and resource kinds](lib/cathedra/docs/plugins.md)).

## A course, and how its pieces are linked

A course using everything looks like this (the llm@mind layout):

```
course/
├── course.yaml          THE schedule: lectures, their practicals, tags, sites, pages
├── deploy.mk            server and paths (included by both Makefiles)
├── slides/
│   ├── Makefile         options + `include cathedra/typst/makefile.mk`
│   ├── cathedra/        this repository (submodule) or a link `cathedra setup` makes
│   ├── src/             lectures/<id>/<id>.typ, modules/, common/, widgets/, main.bib
│   └── templates/       the course's page templates (extend cathedra/index.html)
└── pratical/            (any of practical/, pratical/, practicals/, notebooks/)
    ├── Makefile         options + `include $(python -m cathedra_notebooks.tpmk)`
    ├── pyproject.toml   the notebooks' dependencies + [tool.cathedra-notebooks]
    └── sources/<id>.py  percent-format sources, with a header (title, publish, solution)
```

### The sources of information

Each fact lives in one place; the table says who reads it.

| Where | What it says | Read by |
|---|---|---|
| `course.yaml` → `lectures:` | the lectures in order; `id` = a deck (`slides/src/lectures/<id>/<id>.typ`), else `externalPdf`; `title`, `pdf`, `summary`, `target`, `timePerSlide` | core (`cathedra.course.Course`) → slides kind, pages |
| `course.yaml` → `lectures[].practicals:` | the practicals each lecture introduces, in order: a source name (`pratical/sources/<id>.py`) or `{id, optional, tags, dev, solution}` (`solution`: a boolean or a release date) | core → notebooks kind, pages; the practicals' Makefile (ORDER, DEV, SOLUTIONS via `python -m cathedra_notebooks.schedule`) |
| `course.yaml` → `tags:`, `dev: true` | on a lecture (with its practicals), a practical, any list entry: what the sites' rules select; `dev: true` = the tag `dev` (not in `main`) | core (`cathedra.sites`): every kind and the pages ask it |
| `course.yaml` → `sites:` | the sites (default `main` without the dev entries, `dev` with all): each a rule (`include`), `url`, `deploy`, `audience`, `solutions`, keys for the templates (over the course's top-level ones) | core (`Course.sites()`, `cathedra sites`) → kinds, pages, both Makefiles (`SITE=`; `cathedra sites --get`, `schedule --site`) |
| `course.yaml` → `practical:` | `solution` (default for all), where the practicals are and how they are published (`root`, `url`, `bundle`, `solutionDir`, …) | core (`solution`), notebooks kind ([`practicals.py`](lib/cathedra-notebooks/src/cathedra_notebooks/practicals.py)) |
| `course.yaml` → `site:` | page templates, data files (`data.<name>`), pages to render | core (`cathedra.site`) |
| `course.yaml` → anything else (`lang`, `index`, custom keys) | wording, template data (a site's key of the same name wins) | core → templates as is |
| a source's header (`sources/<id>.py`) | title, `publish:`, `solution:` (wins over `course.yaml`) | notebooks (make build and kind) |
| `pratical/pyproject.toml` `[tool.cathedra-notebooks]` | the student environment: `pip-exclude`, `student-base-deps`, `student-requires-python`, … | notebooks (`config.py`) |
| `pratical/Makefile` | build options of tp.mk (ZIP, SOLUTION_DIR, COURSE_YAML, …): must agree with `practical:` in `course.yaml` | make |
| `slides/Makefile` | engine options (BIB, SLIDES_SCHEDULE → `course.yaml`, DESTDIR, SITE_URL, SITE, …; `make update-makefile` lists them) | make → `cathedra` commands |
| `slides/src/**/*.typ` | the decks: content, outline, timings, references by identifier | slides (compiler, outline) |
| `slides/src/main.bib` | the bibliography (Zotero export, completed by `cathedra sync`) | cathedra-typst (citations) |
| `deploy.mk` | the server and its paths (a site's `deploy` / `url` in `course.yaml` win) | both Makefiles (rsync) |

`course.yaml` is found by every command in this order: `--course FILE`,
`$CATHEDRA_COURSE`, `$SLIDES_SCHEDULE` (exported by the slides' make
rules), then `course.yaml` in the working directory or above.

### How information flows

```mermaid
graph TD
  Y[course.yaml] --> C[core: Course + sites]
  C -->|lectures of a site| SK[slides kind]
  C -->|practicals of a site, released solutions| NK[notebooks kind]
  TYP[slides/src/*.typ] --> SK
  SRC[pratical/sources/*.py + headers] --> NK
  SK -->|lectures: url, pdf, outline| P[core: pages, Jinja2]
  NK -->|data.practicals| P
  T[site.templates + site.data] --> P
  P --> IDX[index.html]
  SK --> DECKS[web decks + PDFs]
  C -->|ORDER, DEV, SOLUTIONS of a site| MK[pratical/Makefile + tp.mk]
  SRC --> MK
  MK --> NB[student / teacher / solution / Colab notebooks]
  MK --> REL[student/release.json + bundle zip]
  REL -->|release format v1| CS[cs-lab: course update]
```

- The **core** reads `course.yaml` once and decides what a site includes
  (`main`, `dev`, any other: its rule, audience, released solutions, as of
  a date). Plugins ask it; they do not read the tags, flags or dates
  themselves.
- Each **kind** describes its resources (`cathedra resources [--kind] [--site NAME]`
  lists them) and gives its entries for the pages: the slides `lectures`, the
  notebooks `data.practicals` (`cathedra notebooks manifest` prints them).
- The **pages** are rendered by the core from the course's templates; the
  slides' commands build them with the decks (`make site`, `make serve-course`).
  A `site.data` file named like a kind's entry wins over it (courses still
  writing `practicals.json`).
- The **notebook build** stays make-driven (`tp.mk`); it reads the same
  schedule through `python -m cathedra_notebooks.schedule`.
- **Deployment** is still each side's make rules (`make deploy SITE=…` in
  `slides/`, `make rsync SITE=…` in the practicals), to the site's `deploy`
  in `course.yaml`, else `deploy.mk`'s paths.

## Sites

A course is published to **sites**: by default `main` (what students see:
no `dev` entry) and `dev` (everything); `sites:` in `course.yaml` changes
them or adds others, each with a rule (`all`, or `tags` / `exclude-tags` /
`lectures`), an audience (`student`, `teacher`), a solutions policy
(`course`, `all`, `none`), its `url` and `deploy`, and keys for the
templates. Each kind builds what a site asks: the slides the decks with or
without the teacher's notes, the notebooks the student / teacher / solution
versions. `cathedra sites` lists them; `--site NAME` (`--dev`) on the
commands, `SITE=NAME` in make. Details: [the course file](lib/cathedra/docs/course.md#sites).

## Documentation map

| Topic | Page |
|---|---|
| `course.yaml`, sites, pages, migrating from `practicals.json` | [lib/cathedra/docs/course.md](lib/cathedra/docs/course.md) |
| writing a plugin, the `ResourceKind` protocol | [lib/cathedra/docs/plugins.md](lib/cathedra/docs/plugins.md) |
| slides: setting up a course, authoring, components, viewer, citations, timing… | [cathedra-slides' README](lib/cathedra-slides/README.md), [`docs/`](docs/README.md) (also **H** in a deck) |
| notebooks: setting up, authoring, exercises, pipeline, testing | [lib/cathedra-notebooks/docs/](lib/cathedra-notebooks/docs/) |
| what cs-lab reads (`release.json`, bundle, cell ids, URLs) | [lib/cathedra-notebooks/docs/release-format.md](lib/cathedra-notebooks/docs/release-format.md) |
| moving from jupytext-notebook-helper | [lib/cathedra-notebooks/breaking.md](lib/cathedra-notebooks/breaking.md) |
| where this is going (and what is decided) | [design/restructuring.md](design/restructuring.md) |
| changes | [CHANGELOG.md](CHANGELOG.md) |

`typst/` and `docs/` at the root are links into `lib/cathedra-slides/`: a course
with cathedra as a submodule imports `/cathedra/typst/lib/slides.typ` and
includes `cathedra/typst/makefile.mk`.

## Using and developing

```bash
uvx --from 'cathedra-slides[notebooks]' cathedra --help   # the released packages

uv sync --all-packages --all-extras    # a checkout: every package (builds the Rust extension)
uv run pytest                          # every package's tests
uv run cathedra --help
```

From a course, a checkout is used through the slides' make rules
(`makefile.mk` runs `uv run --project <checkout> --package cathedra-slides
cathedra` when `slides/cathedra` is a checkout).
