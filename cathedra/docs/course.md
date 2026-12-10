[← cathedra](../README.md)

# The course file

One file, `course.yaml`, describes the course for every plugin: the lectures
in order, the practicals each introduces, what is still in development, which
solutions are handed out, and the course's pages. The core reads it once
(`cathedra.course.Course`); the plugins ask it.

```yaml
lang: en                      # the pages' language (en, fr)
index: {lectures: Sessions}   # wording overrides of the pages
site:                         # the course's pages (below)
  templates: slides/templates
practical:                    # the practicals (cathedra-notebooks)
  solution: false             # their solutions handed out by default
  bundle: tp-uv.zip           # (where they are: cathedra_notebooks.practicals)
lectures:
  - id: lecture-1             # a deck: slides/src/lectures/lecture-1/lecture-1.typ
    title: "Lecture 1: Foundations"
    pdf: true
    dev: false
    practicals:
      - tokens                # a source name (pratical/sources/tokens.py)
      - {id: attention, solution: true}
      - {id: extra, optional: true, dev: true}
  - title: "Lecture 2"        # no deck: only a PDF
    externalPdf: pdf/lecture-2.pdf
```

Paths are relative to the file's directory. Any key the core does not read
goes to the plugins and the templates as is.

## Where it is

The commands look for it in this order: `--course FILE`, `$CATHEDRA_COURSE`,
`$SLIDES_SCHEDULE` (what the slides' make rules export), then `course.yaml`
in the working directory or the nearest directory above. The slides' site
commands read only the environment (`SLIDES_SCHEDULE`), as before: without
it, every deck of `lectures/` is listed.

## Variants

`cathedra.variants`: a variant is an **audience** (`student`, `teacher`) and
a **state** (`published`, `dev`). A site shows the students' version,
production (`Variant.site(dev=False)`, `PRODUCTION`) or dev (`DEV`).

- **dev**: `dev: true` on a lecture keeps it, and the practicals it
  introduces, out of the production site; on a practical
  (`{id, dev: true}`), that practical alone. In the pages, any list entry
  with `dev: true`, at any depth, is dropped from the production site (in
  the course file and in the data alike).
- **solutions**: a practical's solution is handed out when it says
  `solution: true`, or, saying nothing, when the course says so
  (`practical: {solution: true}`); a practical's own `solution:` wins. A
  source's header (`solution:` / `publish:` in its percent header) still
  wins over both, as in the notebooks' make build
  (cathedra_notebooks.selection).

The practicals' Makefile reads the same answers through
`python -m cathedra_notebooks.schedule` (ORDER, DEV, SOLUTIONS).

## The pages

`cathedra.site`: Jinja2 templates, fed by the course file and by every
installed plugin's kind (`site_entries`): the slides give `lectures`, the
notebooks `data.practicals`. The `site:` block:

```yaml
site:
  templates: slides/templates   # the course's templates (searched first)
  data:                         # files loaded as data.<name> (JSON / YAML;
    readme: pratical/sources/STUDENT_README.md   # .md, .html, .txt as text)
  pages:                        # default: index.html, and with --decks a
    - {template: index.html, out: index.html}   # redirect in <decks>/
    - {template: cathedra/redirect.html, out: slides/index.html, to: ./}
```

A `site.data` file named like a kind's entry wins over it: a course that
still writes `practicals.json` with `make manifest` keeps it; remove the
line to use the plugin's.

Templates see `lectures`, `schedule` (the course file), `data`, `site`
(`dev`, `url`, `decks`, `live`), `t` (the wording), `lang`, `page`,
`url(path)` (a path from the site's root, as a link from the page),
`edit_url(path, line)` (VS Code links, on the course server's pages only),
the filters `markdown(shift)` and `index_by(key)`. `cathedra/index.html` is
the default index (blocks `head`, `style`, `title`, `lecture`,
`lecture_extra`, `after_lectures`, `scripts`) and `cathedra/redirect.html` a
redirect (`page.to`). The pages are built by the slides' commands
(`cathedra site build / index / serve`, `make site`, `make serve-course`):
they build the decks the pages list.

## Migrating a course from practicals.json

Before, the slides' `make site-data` ran the practicals' `make manifest`
into `slides/practicals.json`, named in `site.data`. With the notebooks
plugin installed next to the slides (`cathedra-slides[notebooks]`: a
checkout's makefile.mk runs `uv run --all-extras`, which has it; with the
released packages, `CATHEDRA = uvx --from 'cathedra-slides[notebooks]'
cathedra` in the slides' Makefile):

1. `course.yaml`: remove `practicals: slides/practicals.json` from
   `site.data`; under `practical:`, give what the practicals' Makefile sets
   differently from tp.mk's defaults: `bundle` (ZIP, in the student tree,
   e.g. `tp-llm-uv.zip`), and if needed `root`, `sources`, `url`
   (`practical/`), `solutionDir`, `solutionBundle`, `colabGit`
   (see cathedra_notebooks.practicals).
2. `slides/Makefile`: remove the `site-data::` rule that ran `make -C
   ../pratical manifest-dev`, and `practicals.json` from `.gitignore`.
3. `pratical/Makefile` (optional): `scripts/course_order.py` can go,
   `python -m cathedra_notebooks.schedule` prints the same (once the
   practicals use cathedra-notebooks rather than jupytext-notebook-helper):

   ```make
   ORDER     := $(shell $(PYTHON) python -m cathedra_notebooks.schedule $(COURSE_YAML))
   DEV       := $(shell $(PYTHON) python -m cathedra_notebooks.schedule --dev $(COURSE_YAML))
   SOLUTIONS := $(shell $(PYTHON) python -m cathedra_notebooks.schedule --solutions $(COURSE_YAML))
   $(OUTLINE_GROUPS): $(COURSE_YAML)
   	@mkdir -p $(@D)
   	@$(PYTHON) python -m cathedra_notebooks.schedule --groups $< > $@
   ```

Check: `cathedra notebooks manifest --dev --base-url practical/` (from the
course's directory) prints what `practicals.json` held; the pages are the
same.
