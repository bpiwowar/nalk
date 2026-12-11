[← nalk](../README.md)

# Moving a course to nalk

For a course built by **cathedra** (the slides, a submodule such as
`slides/cathedra`, API 4 or earlier) and **jupytext-notebook-helper** (the
practicals, a submodule such as `tools/jupytext-notebook-helper`, with its
own `uv.lock` in the practicals' directory). After the move, the course has
one submodule, `lib/nalk`, one uv environment at its root, and one course
file that both sides read.

The steps below were run on such a course (decks in `slides/src/`,
practicals in `practicals/` with exercise sheets, every lecture still in
development). Its examples use those names; adapt them to yours.

| Before | After |
|---|---|
| submodules `slides/cathedra`, `tools/jupytext-notebook-helper` | one submodule, `lib/nalk` |
| `practicals/uv.lock`, `practicals/.python-version` | `uv.lock`, `.python-version` at the root; `pyproject.toml` there is a uv workspace |
| `jupytext-notebook-helper`, `jupytext_notebook_helper`, `[tool.jupytext-notebook-helper]` | `nalk-notebooks`, `nalk_notebooks`, `[tool.nalk-notebooks]` |
| `scripts/course_order.py` (ORDER, DEV, outline groups) | `python -m nalk_notebooks.schedule` (`--held-back`, `--groups`) |
| `SLIDES_SCHEDULE`, `DEPLOY_DEST(_DEV)`, `SSH_HOST`, `SSH_PATH(_DEV)` | `sites:` in `course.yaml` |
| `practicals.json` and its `practical-manifest` rule | nothing: the notebooks plugin gives the pages the practicals |
| `dev: true` | `tags: [dev]` |
| `format: typst`, `target:` on a lecture | gone; `target:` on the lecture's deck entry |
| `include cathedra/typst/makefile.mk` | `include ../lib/nalk/typst/makefile.mk` |
| `/cathedra/typst/lib/slides.typ`, `.../templates/academic/academic.typ` | `@local/nalk:0.1.0`, `@local/nalk-academic:0.1.0` (`make migrate`) |
| `.cathedra-version` | `.nalk-version` |
| `CATHEDRA_*` environment variables | `NALK_*` |
| the course page at `<site>/slides/` | at the site's root, `<site>/`; `slides/index.html` redirects to it |

Work on a branch, with a clean working tree (commit or stash first): the
steps move files around.

## 1. The submodules

The cathedra repository no longer exists (the engine is
`github.com/bpiwowar/nalk`), so `git submodule update` fails on the old
one. Replace both:

```bash
git rm slides/cathedra tools/jupytext-notebook-helper
git submodule add -b main https://github.com/bpiwowar/nalk.git lib/nalk
```

Remove what is left of the old ones in `.git/modules/` once the move is
committed (`git submodule deinit` before the `git rm`, or `rm -rf
.git/modules/<name>`).

## 2. One uv environment

Move the practicals' lock and Python version to the root, without
re-resolving anything (the lock pins what the students get):

```bash
git mv practicals/uv.lock uv.lock
git mv practicals/.python-version .python-version
```

The root `pyproject.toml` (new) makes the practicals and nalk's packages one
workspace:

```toml
[tool.uv.workspace]
members = [
    "practicals",
    "lib/nalk/lib/nalk",
    "lib/nalk/lib/nalk-typst",
    "lib/nalk/lib/nalk-slides",
    "lib/nalk/lib/nalk-notebooks",
    "lib/nalk/lib/nalk-documents",
]

[dependency-groups]
# installed by a plain `uv sync`: the `nalk` command the slides' Makefile
# runs, headless Chromium for the widgets' pictures in the PDFs (`browser`).
# The notebooks plugin comes with practicals/.
dev = ["nalk-slides[browser]"]

[tool.uv.sources]
nalk-slides = { workspace = true }
```

Each member is listed: nalk's own root (`lib/nalk/pyproject.toml`) is a
workspace too and cannot be a member.

In `practicals/pyproject.toml`:

- the dependency `jupytext-notebook-helper>=3.2.0,<4.0.0` becomes
  `nalk-notebooks>=0.1` (a lower version: the package restarted at 0.1.0),
  and its source `{ path = "../tools/jupytext-notebook-helper", editable =
  true }` becomes `nalk-notebooks = { workspace = true }`;
- `[tool.jupytext-notebook-helper]` becomes `[tool.nalk-notebooks]`, and in
  its `pip-exclude`, `jupytext-notebook-helper` becomes `nalk-notebooks`
  (keep the course's own package there: it is inlined, never installed);
- `scripts/course_order.py` goes (step 4): drop `scripts*` from
  `[tool.setuptools.packages.find]`, and `"."` from its `where` if it was
  there only for it.

Then lock and install, **without `--upgrade`**:

```bash
uv lock
uv sync
```

`uv lock` adds nalk's packages and their dependencies, and drops
`jupytext-notebook-helper`; no other version should change. To check it:

```bash
python3 - <<'EOF'
import subprocess, tomllib
old = tomllib.loads(subprocess.check_output(
    ["git", "show", "HEAD:practicals/uv.lock"], text=True))
new = tomllib.load(open("uv.lock", "rb"))
v = lambda lock: {p["name"]: p.get("version") for p in lock["package"]}
o, n = v(old), v(new)
print("changed:", {k: (o[k], n[k]) for k in o.keys() & n.keys() if o[k] != n[k]})
print("removed:", sorted(o.keys() - n.keys()))
EOF
```

## 3. The course file

`course.yaml` gets one block per concern. The schedule keeps its lectures;
what each lists moves under its kind:

```yaml
# Each site is the course's root on the server: index.html, slides/,
# practical/. `deploy`: rsync's destination (an `@` in the path is fine).
sites:
  main:
    url: https://<server>/<course>/
    deploy: <user>@<server>:public_html/<course>/
  dev:
    url: https://<server>/<course>-<suffix>/
    deploy: <user>@<server>:public_html/<course>-<suffix>/

pages:
  templates: slides/templates      # step 5

slides:
  root: slides
  src: src

practicals:
  root: practicals
  bundle: tp-ri-uv.zip             # the practicals Makefile's ZIP

lectures:
  - id: lecture-1
    title: "Lecture 1: Foundations"
    tags: [dev]
    slides:
      - {deck: lecture-1, pdf: true, target: 2h}
    practicals:
      - indexing
      - {id: pagerank, optional: true}
```

- **The sites' `deploy`** is the directory that holds both sides: the old
  `DEPLOY_DEST` without its `slides/` (which was next to `SSH_PATH`'s
  `practical`). The `url` is where that directory is served.
- **`dev: true`** becomes `tags: [dev]`. An entry follows its lecture
  unless its own tags decide, so a lecture in development needs no tag on
  its practicals.
- **`target:`** moves to the deck entry. `format: typst` goes; nothing
  reads it.
- `uv run nalk sites` shows what each site includes and where it goes.

The format: [the course file](course.md).

## 4. The practicals

In `practicals/Makefile`:

```make
# SSH_HOST, SSH_PATH, SSH_PATH_DEV: gone, each site's `deploy` says it
COURSE_YAML  := ../course.yaml
SCHEDULE     := $(PYTHON) python -m nalk_notebooks.schedule
ORDER        := $(shell $(SCHEDULE) $(COURSE_YAML))
ORDER_STRICT := yes
DEV          := $(shell $(SCHEDULE) --held-back $(COURSE_YAML))

OUTLINE_GROUPS := .deps/outline-groups.json

include $(shell $(PYTHON) python -m nalk_notebooks.tpmk)

outline: $(OUTLINE_GROUPS)
$(OUTLINE_GROUPS): $(COURSE_YAML)
	@mkdir -p $(@D)
	@$(SCHEDULE) --groups $< > $@
```

then `git rm practicals/scripts/course_order.py`. With `COURSE_YAML` set,
`tp.mk` reads the sites: `rsync` deploys to the main site's
`<deploy>/practical`, and every site gets its targets (`rsync-dev`,
`stage-dev`, `student-dev`, ...).

In the sources, the instructor cell's `from jupytext_notebook_helper import
*` becomes `from nalk_notebooks import *`:

```bash
sed -i '' 's/from jupytext_notebook_helper import \*/from nalk_notebooks import */' practicals/sources/*.py
```

(`-i ''` is macOS's sed; GNU sed takes `-i` alone.) The exercise sheets
(`exercises/`) need nothing: they are still compiled by the `typst`
command, as before.

`make show-selection` reports what the sources' headers say, not the `dev`
tags: with every lecture tagged `dev`, `make student` builds nothing and
`make student-dev` builds everything.

## 5. The slides

In `slides/Makefile`:

- remove `SLIDES_SCHEDULE` (nalk finds `../course.yaml` itself),
  `DEPLOY_DEST`, `DEPLOY_DEST_DEV`, `PRACTICAL_MANIFEST` and the
  `practical-manifest::` rule;
- add the command the targets run (the course's environment, step 2) and
  the place of the decks in each site:

  ```make
  NALK       := uv run --quiet nalk
  SITE_DECKS := slides
  ```
- the include becomes `include ../lib/nalk/typst/makefile.mk`, then `make
  update-makefile` refreshes the generated option block around it (`make
  check-makefile` fails until then).

The decks, to API 5:

```bash
cd slides
git mv .cathedra-version .nalk-version   # else nalk reads version 1
make migrate DRY=1                       # what would change
make migrate                             # src/common/course.typ: the packages
```

Rename the version file **first**: nalk does not read `.cathedra-version`,
and without a version file it starts from API 1 and runs every migration
again. To API 5, only `src/common/course.typ` changes (its two imports, the
widgets' pictures as paths); see [upgrading](../../nalk-slides/src/nalk_slides/docs/upgrading.md).

**The course page.** cathedra's page listed each lecture's practicals from
`practicals.json`; nalk's lists the decks only, and a course adds its
practicals with a template. `slides/templates/index.html` (the
`pages.templates` of step 3):

```jinja
{% extends "nalk/index.html" %}

{% block style %}
{{ super() }}
    .practical-link { color: #009900; font-size: 0.85em; margin-left: 0.5rem; }
    .practical-list { margin-top: 0.5rem; margin-left: 1.5rem; }
    .practical-item { font-size: 0.85em; color: #555; margin-bottom: 0.25rem; }
    .practical-optional { color: #888; font-style: italic; }
    .practical-bundle {
      margin: 1rem 0; padding: 0.75rem 1rem; background: #f3f8f3;
      border-left: 4px solid #009900; font-size: 0.9em; color: #333;
    }
    .practical-bundle a { font-weight: 600; }
{% endblock %}

{% block lecture_extra %}
{% if lec.practicals %}
      <div class="practical-list">
{% for p in lec.practicals %}
        <div class="practical-item">{{ p.name or p.id }}
          {%- if p.optional %} <span class="practical-optional">({{ t.optional }})</span>{% endif %}
          {%- if p.dev %} <span class="dev-badge">[dev]</span>{% endif %}:
          {%- for f in p.files %} <a href="{{ url(p.baseUrl ~ f.path) }}" class="practical-link">[{{ f.label }}]</a>{% endfor %}</div>
{% endfor %}
      </div>
{% endif %}
{% endblock %}

{% block after_lectures %}
{% for b in (data.practicals or {}).bundles or [] %}
  <p class="practical-bundle">
    <a href="{{ url(data.practicals.baseUrl ~ b.path) }}" download>{{ b.path.split("/") | last }}</a>
  </p>
{% endfor %}
{% endblock %}
```

It gives the same links as before (notebook, Colab, exercise sheet, and
the students' archive). The page is now the site's root, `index.html`
next to `slides/` and `practical/`; `slides/index.html` redirects to it, so
the old address still works.

In `slides/.gitignore`, `practicals.json` goes.

## 6. The top-level Makefile and the hooks

- `setup`: `uv sync` at the root, instead of `cd practicals && uv sync`,
  before `$(SLIDES) setup`.
- `cathedra-pull` becomes `nalk-pull`: `git submodule update --remote
  lib/nalk`, then `uv sync` and commit the pointer.
- `dev` serves the site's root: the page is `index.html` there.

  ```make
  dev-build:
  	$(SLIDES) site-dev
  	$(PRACTICALS) stage-dev STAGE_DIR=$(CURDIR)/$(DEV_SITE)/practical
  	ln -sfn ../slides/dist/dev/slides $(DEV_SITE)/slides
  	ln -sf ../slides/dist/dev/index.html $(DEV_SITE)/index.html

  dev: dev-build
  	python3 -m http.server --directory $(DEV_SITE) $(DEV_PORT)
  ```
- `.pre-commit-config.yaml`: `exclude: ^lib/nalk/` instead of the two old
  submodules.

## 7. Checks

```bash
make -C slides check-makefile   # the generated block is current
make -C slides check            # every deck compiles
make outline                    # decks (with their target) and practicals
make -C practicals check-order  # every source is in course.yaml
make -C practicals student-dev  # the notebooks, the sheets, the archive
make dev-build                  # the dev site: index.html, slides/, practical/
uv run nalk sites               # what each site holds, where it goes
make -n deploy-dev              # the destinations, without sending anything
```

The notebooks should be the same as before the move (compare the cells of
`student-dev/` with a build of the previous commit). The overflow warnings
of `make check` should not change.

Last, the names in the course's own text: `git grep -nE
'cathedra|jupytext.notebook.helper|SLIDES_SCHEDULE|course_order'` lists
what is left (comments, `CLAUDE.md` files, the exercise template's
comment, the course package's docstring). The jupytext *format* headers of
the sources (`jupytext:` in each file's metadata) stay: they are
jupytext's, not the helper's.
