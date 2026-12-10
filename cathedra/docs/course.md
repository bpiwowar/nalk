[← cathedra](../README.md)

# The course file

One file, `course.yaml`, describes the course for every plugin: the lectures
in order, the practicals each introduces, what is still in development, which
solutions are handed out, the sites the course is published to, and the
course's pages. The core reads it once
(`cathedra.course.Course`); the plugins ask it.

```yaml
lang: en                      # the pages' language (en, fr)
index: {lectures: Sessions}   # wording overrides of the pages
site:                         # the course's pages (below)
  templates: slides/templates
sites:                        # where it is published, for whom (below;
  main: {url: "https://example.org/course/"}   # default: main and dev)
practical:                    # the practicals (cathedra-notebooks)
  solution: false             # their solutions handed out by default
  bundle: tp-uv.zip           # (where they are: cathedra_notebooks.practicals)
lectures:
  - id: lecture-1             # a deck: slides/src/lectures/lecture-1/lecture-1.typ
    title: "Lecture 1: Foundations"
    pdf: true
    dev: false                # true: = tags: [dev]
    tags: [fc]                # any tags, for the sites' rules
    practicals:
      - tokens                # a source name (pratical/sources/tokens.py)
      - {id: attention, solution: true}
      - {id: lora, solution: 2027-01-15}    # released from that day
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

## Sites

`cathedra.sites`: a course is published to any number of **sites**, each a
name, a rule saying what it includes, and what makes it differ:

```yaml
sites:
  main:                                  # what students see
    url: https://example.org/2026-27/course/
    deploy: host:public_html/2026-27/course
    include: {exclude-tags: [dev]}
  dev:
    url: https://example.org/course-dev/
    deploy: host:public_html/course-dev
    include: all
    timing: true
  ta:                                    # teaching assistants
    include: all
    audience: teacher
    solutions: all
  fc-preview:
    include: {lectures: [lecture-1, lecture-5], tags: [fc]}
```

**Defaults.** Without `sites:`, there are two: `main` (`include:
{exclude-tags: [dev]}`) and `dev` (`include: all`), the production and dev
sites of before. A `sites:` block changes or adds to them (it does not
remove them); a site it gives without `include` leaves the `dev` entries
out, except `dev`, which includes everything. The commands build `main`
unless told otherwise: `--site NAME`, `--dev` being `--site dev` (`cathedra
site build / index / pdf / serve / decks`, `cathedra resources`, `cathedra
notebooks manifest`, `python -m cathedra_notebooks.schedule`); the make
rules take `SITE=NAME` (`make site SITE=ta`, `make deploy SITE=ta`, `make
serve-course SITE=ta`, `make rsync SITE=ta` in the practicals), the `-dev`
targets being `SITE=dev`. `cathedra sites` lists them (`--get SITE KEY`
prints one key, for make).

**Tags.** Any entry may have `tags: [...]` (or one tag as a string): a
lecture, a practical (`{id, tags}`), any list entry the templates see, in
the course file or in a `site.data` file. `dev: true` is short for the tag
`dev`, everywhere.

**Rules** (`include`): `all`, or a mapping combining

| key | includes |
|---|---|
| `tags` | the lectures and practicals having any of these tags |
| `lectures` | these lectures (by id), with the practicals they introduce |
| `exclude-tags` | never an entry having one of these tags (wins over the others) |

- without `tags` nor `lectures`, everything not excluded is in;
- a practical follows its lecture, unless its own tags decide: one of
  `exclude-tags`, it is out; one of `tags`, it is in (even if its lecture is
  not);
- other list entries (the course file's other keys, `site.data` files): out
  by their tags only, when one is in `exclude-tags`, or when the rule
  selects `tags` and the entry has tags, none of them selected; an entry
  without tags stays.

There is no expression language: a site needing more gets a tag.

**Other keys of a site:**

| key | |
|---|---|
| `url` | its public URL (`site.url` in the templates; a command's `--url` wins; make's `SITE_URL` / `SITE_URL_DEV` only when the site has none) |
| `deploy` | where it is deployed (rsync: `host:path`, the site's root: the slides' pages there, the practicals under the practicals' `url`); make's `DEPLOY_DEST(_DEV)` / `SSH_PATH(_DEV)` only when the site has none |
| `audience` | `student` (default) or `teacher`: the teacher's versions (the decks with the work and speaker notes, the teacher notebooks listed and deployed) |
| `solutions` | `course` (default: as the course and each practical say), `all`, `none` |
| `dev` | whether it is a development site (the decks' work notes, the outline's times with `timing: dev`); default: whether its rule includes the `dev` entries |
| anything else | for the templates, `site.<key>`; and it **replaces the course's top-level key** of the same name where the core or a plugin reads one: `lang`, `timing`, `timePerSlide`; `index` (the wording) is merged, the site's words winning |

**Solutions.** A practical's solution is handed out when it says `solution:
true`, or a date that has come (`solution: 2027-01-15`, a YAML date or an
ISO string); saying nothing, when the course says so (`practical:
{solution: ...}`, a boolean or a date). A practical's own `solution:` wins;
a source's header (`solution:` / `publish:` in its percent header) still
wins over both, as in the notebooks' make build
(cathedra_notebooks.selection). Then the site's `solutions:`: `all` hands
every one out (a header saying `solution: no` still wins), `none` none.

**The date** a build judges release dates on is today, or
`$CATHEDRA_TODAY` (`YYYY-MM-DD`), or a command's `--today`: for
reproducible builds and tests. Nothing is deployed by itself on that day: a
build has to run.

For a plugin: `course.sites()`, `course.site(name)`, `course.lectures_in(site)`,
`course.practicals(site)`, `course.held_back(site)`,
`course.released_solutions(site)`, `site.includes(entry)`, `site.keep(data)`
(the data as the site sees it), `site.keep_course(data)`, `site.teacher`,
`site.notes`, `site.setting(data, key)` (the site's key, else the
course's). `cathedra.variants` (`Variant.site(dev)`, `PRODUCTION`, `DEV`,
`strip_dev`) is the former name, kept.

The practicals' Makefile reads the same answers through
`python -m cathedra_notebooks.schedule` (ORDER, DEV — what a site holds
back —, SOLUTIONS; `--site NAME`, `--audience`, `--deploy`).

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

Templates see `lectures`, `schedule` (the course file, as the site sees
it), `data`, `site` (`name`, `dev`, `url`, `decks`, `live`, `audience`,
`teacher`, `solutions`, and the site's other keys), `t` (the wording),
`lang`, `page`,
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

Then (optional), in the practicals' Makefile, the dev site's paths may move
to `course.yaml` (`sites: {dev: {deploy: ...}}`), and the selection per site
comes from `COURSE_YAML` (tp.mk reads it for `SITE=<site>`: see
cathedra-notebooks' course set-up).
