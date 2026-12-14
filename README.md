| `nalk-quiz` | [`lib/nalk-quiz/`](lib/nalk-quiz/README.md) | plugin, kind `quiz`: multiple-choice questions (YAML), the students' practice page, an editor, exams with a random copy per student (Typst papers, scanned sheets read and graded) |
# nalk — numeric chalk

Teacher-side tools for a course: lecture slides, practicals (notebooks), and
the course's web pages built from them. It is a
[uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/) of
several Python packages, released together (same version).

What the students run (`cs-lab`: `course init / update / lab`) is **not**
part of nalk: nalk publishes files in a documented format
([release format](lib/nalk-notebooks/docs/release-format.md)), cs-lab reads
them.

## The packages

| Package | Directory | Role |
|---|---|---|
| `nalk` | [`lib/nalk/`](lib/nalk/README.md) | **core**: the `nalk` command, the course model (`course.yaml`), its sites (what each includes, for whom, released solutions), the course's pages, the plugin interface |
| `nalk-typst` | [`lib/nalk-typst/`](lib/nalk-typst/README.md) | the Typst layer: a Typst compiler in Rust (maturin), web fonts, citations by identifier, Zotero |
| `nalk-slides` | [`lib/nalk-slides/`](lib/nalk-slides/README.md) | plugin, kind `slides`: Typst (Touying) decks, the web viewer, PDFs, the site's build / dev server / deploy commands |
| `nalk-notebooks` | [`lib/nalk-notebooks/`](lib/nalk-notebooks/README.md) | plugin, kind `practicals`: percent-format Python sources → student / teacher / solution / Colab notebooks (make rules `tp.mk`), the students' bundle and `release.json` |
| `nalk-documents` | [`lib/nalk-documents/`](lib/nalk-documents/README.md) | plugin (empty for now): documents with several versions (subject / corrigé) |

Dependencies go one way:

```mermaid
graph LR
  slides[nalk-slides] --> core[nalk]
  slides --> typst[nalk-typst]
  notebooks[nalk-notebooks] --> core
  documents[nalk-documents] -.-> core
  quiz[nalk-quiz] --> core
  quiz -.-> typst
```

`nalk-typst` depends on none of ours. The core knows no plugin by name:
it loads whatever is installed through the entry-point group
`nalk.plugins` ([plugins and resource kinds](lib/nalk/docs/plugins.md)).

## A course, and how its pieces are linked

A course using everything looks like this (the llm@mind layout):

```
course/
├── course.yaml          THE course file: sites, pages, slides, practicals, lectures
├── pyproject.toml       one uv workspace: pratical/ + nalk's packages (uv.lock)
├── lib/nalk/        this repository (submodule; or the released packages, uvx)
├── slides/
│   ├── Makefile         options + `include ../lib/nalk/typst/makefile.mk`
│   ├── src/             lectures/<id>/<id>.typ, modules/, common/, widgets/, main.bib
│   │                    (common/course.typ imports `@local/nalk:0.1.0`)
│   └── templates/       the course's page templates (extend nalk/index.html)
└── pratical/            (any of practical/, pratical/, practicals/, notebooks/)
    ├── Makefile         options + `include $(python -m nalk_notebooks.tpmk)`
    ├── pyproject.toml   the notebooks' dependencies + [tool.nalk-notebooks]
    └── sources/<id>.py  percent-format sources, with a header (title, publish, solution)
```

### The sources of information

Each fact lives in one place; the table says who reads it.

| Where | What it says | Read by |
|---|---|---|
| `course.yaml` → `lectures:` | the lectures in order, neutral sessions: `id`, `title`, `summary`, `tags`; each kind lists its entries under its key | core (`nalk.course.Course`) → every kind, pages (`lec.<kind>`) |
| `course.yaml` → `lectures[].slides:` | the lecture's decks: `{deck, pdf, title, target, timePerSlide, tags}` (`slides/src/lectures/<deck>/<deck>.typ`), `{pdf: PATH}` (a PDF only), or a deck's name | slides kind (`lec.slides` on the pages) |
| `course.yaml` → `lectures[].practicals:` | the practicals each lecture introduces, in order: a source name (`pratical/sources/<id>.py`) or `{id, optional, tags, solution}` (`solution`: a boolean or a release date) | core → notebooks kind (`lec.practicals`, `data.practicals`); the practicals' Makefile (ORDER, DEV, SOLUTIONS via `python -m nalk_notebooks.schedule`) |
| `course.yaml` → `tags:` | on a lecture, a kind's entry, any list entry: what the sites' rules select; `tags: [dev]` = not ready (not in `main`); an entry follows its lecture unless its own tags decide | core (`nalk.sites`): every kind and the pages ask it |
| `course.yaml` → `sites:` | the sites (default `main` without the dev entries, `dev` with all): each a rule (`include`), `url`, `deploy`, `audience`, `solutions`, keys for the templates (over the course's top-level ones) | core (`Course.sites()`, `nalk sites`) → kinds, pages, both Makefiles (`<target>-<site>`; `nalk sites --get`, `schedule --site`) |
| `course.yaml` → `slides:` | where the decks are (`root`, `src`), course-wide `timePerSlide`, `timing` | slides kind |
| `course.yaml` → `practicals:` | `solution` (default for all), where the practicals are and how they are published (`root`, `url`, `bundle`, `solutionDir`, …) | core (`solution`), notebooks kind ([`practicals.py`](lib/nalk-notebooks/src/nalk_notebooks/practicals.py)) |
| `course.yaml` → `pages:` | page templates, data files (`data.<name>`), pages to render | core (`nalk.site`) |
| `course.yaml` → anything else (`lang`, `index`, custom keys) | wording, template data (a site's key of the same name wins) | core → templates as is |
| a source's header (`sources/<id>.py`) | title, `publish:`, `solution:` (wins over `course.yaml`) | notebooks (make build and kind) |
| `pratical/pyproject.toml` `[tool.nalk-notebooks]` | the student environment: `pip-exclude`, `student-base-deps`, `student-requires-python`, … | notebooks (`config.py`) |
| `pratical/Makefile` | build options of tp.mk (ZIP, SOLUTION_DIR, COURSE_YAML, …): must agree with `practicals:` in `course.yaml` | make |
| `slides/Makefile` | engine options (BIB, COURSE_YAML, DESTDIR, SITE_DECKS, STATIC, …; `make update-makefile` lists them) | make → `nalk` commands |
| `slides/src/**/*.typ` | the decks: content, outline, timings, references by identifier | slides (compiler, outline) |
| `slides/src/main.bib` | the bibliography (Zotero export, completed by `nalk sync`) | nalk-typst (citations) |

`course.yaml` is found by every command in this order: `--course FILE`,
`$NALK_COURSE` (exported by both make rules when COURSE_YAML is set),
then `course.yaml` in the working directory or above.

### How information flows

```mermaid
graph TD
  Y[course.yaml] --> C[core: Course + sites]
  C -->|lectures of a site| SK[slides kind]
  C -->|practicals of a site, released solutions| NK[notebooks kind]
  TYP[slides/src/*.typ] --> SK
  SRC[pratical/sources/*.py + headers] --> NK
  C -->|lectures of a site| P[core: pages, Jinja2]
  SK -->|lec.slides: url, pdf, outline| P
  NK -->|lec.practicals, data.practicals| P
  T[pages.templates + pages.data] --> P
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
- Each **kind** describes its resources (`nalk resources [--kind] [--site NAME]`
  lists them) and gives its entries for the pages: the core lists every
  lecture of the site, each kind attaches its entries (`lecture_entries`:
  `lec.slides`, `lec.practicals`), and the notebooks give `data.practicals`
  too (`nalk notebooks manifest` prints it).
- The **pages** are rendered by the core from the course's templates; the
  slides' commands build them with the decks (`make site`, `make serve-course`).
  A `pages.data` file named like a kind's entry is an error.
- The **notebook build** stays make-driven (`tp.mk`); it reads the same
  schedule through `python -m nalk_notebooks.schedule`.
- **Deployment** is still each side's make rules (`make deploy-<site>` in
  `slides/`, `make rsync-<site>` in the practicals; the plain targets: main),
  to the site's `deploy` in `course.yaml`.

## Sites

A course is published to **sites**: by default `main` (what students see:
no `dev` entry) and `dev` (everything); `sites:` in `course.yaml` changes
them or adds others, each with a rule (`all`, or `tags` / `exclude-tags` /
`lectures`), an audience (`student`, `teacher`), a solutions policy
(`course`, `all`, `none`), its `url` and `deploy`, and keys for the
templates. Each kind builds what a site asks: the slides the decks with or
without the teacher's notes, the notebooks the student / teacher / solution
versions. `nalk sites` lists them (`--names`: one per line); `--site
NAME` on the commands (no `--dev`: `--site dev`), and in make a target per
site, `<target>-<site>` (`site-dev`, `deploy-dev`, `rsync-dev`,
`stage-ta`…), generated from the course file. Details: [the course file](lib/nalk/docs/course.md#sites).

## Documentation map

| Topic | Page |
|---|---|
| `course.yaml`, sites, pages | [lib/nalk/docs/course.md](lib/nalk/docs/course.md) |
| moving a course from cathedra and jupytext-notebook-helper | [lib/nalk/docs/migrating.md](lib/nalk/docs/migrating.md) |
| writing a plugin, the `ResourceKind` protocol (`lecture_entries`) | [lib/nalk/docs/plugins.md](lib/nalk/docs/plugins.md) |
| slides: setting up a course, authoring, components, viewer, citations, timing… | [nalk-slides' README](lib/nalk-slides/README.md), [`docs/`](docs/README.md) (also **H** in a deck) |
| notebooks: setting up, authoring, exercises, pipeline, testing | [lib/nalk-notebooks/docs/](lib/nalk-notebooks/docs/) |
| what cs-lab reads (`release.json`, bundle, cell ids, URLs) | [lib/nalk-notebooks/docs/release-format.md](lib/nalk-notebooks/docs/release-format.md) |
| moving from jupytext-notebook-helper | [lib/nalk-notebooks/breaking.md](lib/nalk-notebooks/breaking.md) |
| where this is going (and what is decided) | [design/restructuring.md](design/restructuring.md) |
| changes | [CHANGELOG.md](CHANGELOG.md) |

`typst/` and `docs/` at the root are links into `lib/nalk-slides/`. The
Typst library is two Typst packages, `@local/nalk:0.1.0` and
`@local/nalk-academic:0.1.0`, in `typst/packages/` (the layout of typst's
`--package-path`): the engine serves them itself; plain `typst compile` needs
`--package-path <checkout>/typst/packages` (`nalk paths packages`). A
course with nalk as a submodule in `lib/nalk` includes
`../lib/nalk/typst/makefile.mk` (else `$(shell nalk paths makefile)`).

## Using and developing

```bash
uvx --from nalk-slides --with nalk-notebooks nalk --help   # the released plugins, together

uv sync --all-packages --all-extras    # a checkout: every package (builds the Rust extension)
uv run pytest                          # every package's tests
uv run nalk --help
```

From a course, a checkout is used through the slides' make rules
(`makefile.mk` runs `uv run --project <checkout> --package nalk-slides
nalk` when it is included from a checkout), or through the course's own
uv workspace listing nalk's packages (`lib/nalk/lib/nalk*`, one
by one) as members, as llm@mind does.
