[← nalk](../README.md)

# The course file

One file, `course.yaml`, describes the course for every plugin, one block
per concern: where it is published (`sites:`), its pages (`pages:`), each
kind's settings (`slides:`, `practicals:`), and its schedule (`lectures:`):
the lectures in order, each listing its resources by kind. The core reads
it once (`nalk.course.Course`); the plugins ask it.

```yaml
lang: en                      # the pages' language (en, fr)
index: {lectures: Sessions}   # wording overrides of the pages
sites:                        # where it is published, for whom (below;
  main: {url: "https://example.org/course/"}   # default: main and dev)
pages:                        # the course's pages (below)
  templates: slides/templates
slides:                       # the decks' settings (nalk-slides)
  root: slides                # where the decks are (Typst's root) ...
  src: src                    # ... and their sources, under it
  timePerSlide: 2             # minutes, for the outlines
practicals:                   # the practicals' settings (nalk-notebooks)
  root: pratical
  solution: false             # their solutions handed out by default
  bundle: tp-uv.zip           # (see nalk_notebooks.practicals)
quiz:                         # the questions' settings (nalk-quiz)
  root: quiz                  # quiz/<category>.yaml
  difficulty: 5               # the scale (see nalk_quiz.settings)
lectures:
  - id: lecture-1             # a session: id, title, summary, tags
    title: "Lecture 1: Foundations"
    summary: Tokens, attention, the transformer.
    tags: [fc]                # any tags, for the sites' rules
    slides:                   # its decks (nalk-slides)
      - {deck: lecture-1, pdf: true}   # src/lectures/lecture-1(/lecture-1).typ
    practicals:               # its practicals (nalk-notebooks)
      - tokens                # a source name (pratical/sources/tokens.py)
      - {id: attention, solution: true}
      - {id: lora, solution: 2027-01-15}    # released from that day
      - {id: extra, optional: true, tags: [dev]}
    quiz: [attention]         # its categories (nalk-quiz), besides
                              # those whose file names the lecture
  - id: lecture-2
    title: "Lecture 2"
    tags: [dev]               # not ready: in the dev site only
    slides:
      - {pdf: pdf/lecture-2.pdf}   # a PDF only (from the decks' STATIC)
```

Paths are relative to the file's directory. Any key the core does not read
goes to the plugins and the templates as is.

## Lectures

A lecture is a neutral session: `id`, `title`, `summary`, `tags` (and any
other key, for the templates). Each kind lists its entries of the lecture
under its own key — `slides:`, `practicals:`, later `documents:` — and
reads its course-wide settings from the block of the same name at the top
(`Course.settings(kind)`). An entry is a mapping, or a name standing for
one (`- tokens` is `{id: tokens}` for the practicals, `- lecture-1` is
`{deck: lecture-1}` for the slides); what its keys mean is the kind's
(nalk-slides' course.md, nalk-notebooks' course set-up).

For a plugin: `course.lectures`, `course.lectures_in(site)` (the lectures a
site includes, in order), `lecture.items(kind)` (a kind's entries, as
mappings), `lecture.tags`, `lecture.dev`, `lecture.data` (the entry as
written); the practicals have their own model (`lecture.practicals`,
`course.practicals(site)`).

## Where it is

The commands look for it in this order: `--course FILE`, `$NALK_COURSE`
(what the make rules export from their `COURSE_YAML`), then `course.yaml` in
the working directory or the nearest directory above. Without one, the
slides list every deck of `lectures/`.

## Sites

`nalk.sites`: a course is published to any number of **sites**, each a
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
sites. A `sites:` block changes or adds to them (it does not remove them); a
site it gives without `include` leaves the `dev` entries out, except `dev`,
which includes everything. The commands build `main` unless told otherwise,
with `--site NAME` (`nalk site build / index / pdf / serve / decks`,
`nalk resources`, `nalk notebooks manifest`, `python -m
nalk_notebooks.schedule`). The make rules have targets of their own for
each site of the course file: `site-<site>`, `deploy-<site>`,
`serve-<site>`... for the slides, `rsync-<site>`, `stage-<site>`,
`student-<site>`... for the practicals (`make deploy-dev`, `make rsync-ta`);
the plain targets are `main`'s. `nalk sites` lists the sites (`--names`:
their names; `--get SITE KEY` prints one key, for make).

**Tags.** Any entry may have `tags: [...]` (or one tag as a string): a
lecture, an entry of a lecture (a deck, a practical), any list entry the
templates see, in the course file or in a `pages.data` file. The tag `dev`
marks what is not ready.

**Rules** (`include`): `all`, or a mapping combining

| key | includes |
|---|---|
| `tags` | the lectures, and their entries, having any of these tags |
| `lectures` | these lectures (by id), with their entries |
| `exclude-tags` | never an entry having one of these tags (wins over the others) |

- without `tags` nor `lectures`, everything not excluded is in;
- a lecture's entry, of any kind (a deck, a practical), follows its
  lecture, unless its own tags decide: one of `exclude-tags`, it is out;
  one of `tags`, it is in (even if its lecture is not);
- other list entries (the course file's other keys, `pages.data` files): out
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
| anything else | for the templates, `site.<key>`; and it **replaces the setting** of the same name where the core or a plugin reads one: `lang`, the slides' `timing` and `timePerSlide`; `index` (the wording) is merged, the site's words winning |

**Solutions.** A practical's solution is handed out when it says `solution:
true`, or a date that has come (`solution: 2027-01-15`, a YAML date or an
ISO string); saying nothing, when the course says so (`practicals:
{solution: ...}`, a boolean or a date). A practical's own `solution:` wins;
a source's header (`solution:` / `publish:` in its percent header) still
wins over both, as in the notebooks' make build
(nalk_notebooks.selection). Then the site's `solutions:`: `all` hands
every one out (a header saying `solution: no` still wins), `none` none.

**The date** a build judges release dates on is today, or
`$NALK_TODAY` (`YYYY-MM-DD`), or a command's `--today`: for
reproducible builds and tests. Nothing is deployed by itself on that day: a
build has to run.

For a plugin: `course.sites()`, `course.site(name)`, `course.lectures_in(site)`,
`course.practicals(site)`, `course.held_back(site)`,
`course.released_solutions(site)`, `site.includes(entry)`,
`site.includes_item(entry, lecture)` (a lecture's entry, by the rule
above), `site.keep(data)` (the data as the site sees it),
`site.keep_lecture(entry)`, `site.keep_course(data)`, `site.teacher`,
`site.notes`, `site.setting(data, key)` (the site's key, else the data's).

The practicals' Makefile reads the same answers through
`python -m nalk_notebooks.schedule` (ORDER; `--held-back`: DEV, what a
site holds back; `--solutions`: SOLUTIONS; `--site NAME`, `--audience`,
`--deploy`, `--sites`, `--groups`).

## The pages

`nalk.site`: Jinja2 templates, fed by the course file and by every
installed plugin's kind. The core lists the lectures a site includes; each
kind gives its entries of each lecture (`lecture_entries`: the slides
`lec.slides`, the notebooks `lec.practicals`) and its data (`site_entries`:
the notebooks' `data.practicals`). The `pages:` block:

```yaml
pages:
  templates: slides/templates   # the course's templates (searched first)
  data:                         # files loaded as data.<name> (JSON / YAML;
    readme: pratical/sources/STUDENT_README.md   # .md, .html, .txt as text)
  render:                       # default: index.html, and with --decks a
    - {template: index.html, out: index.html}   # redirect in <decks>/
    - {template: nalk/redirect.html, out: slides/index.html, to: ./}
```

A `pages.data` file named like a kind's entry (`practicals`) is an error.

Templates see `lectures` (every lecture the site includes, as the site sees
it, with `tags`, `dev`, and each kind's entries in its key: `lec.slides`,
each deck with `deck`, `title`, `url`, `pdf_url`, `synopsis`, `outline`;
`lec.practicals`, each with `id`, `name`, `files`, `baseUrl`, `optional`,
`dev`), `schedule` (the course file, as the site sees it), `data`, `site`
(`name`, `dev`, `url`, `decks`, `live`, `audience`, `teacher`, `solutions`,
and the site's other keys), `t` (the wording), `lang`, `page`, `url(path)`
(a path from the site's root, as a link from the page), `edit_url(path,
line)` (VS Code links, on the course server's pages only), the filters
`markdown(shift)` and `index_by(key)`. `nalk/index.html` is the default
index (each lecture: its decks, or its title alone without any; blocks
`head`, `style`, `title`, `lecture`, `lecture_extra`, `after_lectures`,
`scripts`) and `nalk/redirect.html` a redirect (`page.to`). The pages
are built by the slides' commands (`nalk site build / index / serve`,
`make site`, `make serve-course`): they build the decks the pages list.
