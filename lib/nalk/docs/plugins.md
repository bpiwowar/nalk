[← nalk](../README.md)

# Plugins and resource kinds

nalk's core knows the course (`course.yaml`, [the course file](course.md))
and its pages; everything else comes from plugins: the slides
([nalk-slides](../../nalk-slides/README.md)), the practicals
([nalk-notebooks](../../nalk-notebooks/README.md)).

## A plugin

An object registered as an entry point of the group `nalk.plugins`:

```toml
[project.entry-points."nalk.plugins"]
notebooks = "nalk_notebooks.plugin:plugin"
```

| Attribute | |
|---|---|
| `name: str` | a short name |
| `register(app)` | adds its commands to the `nalk` command (a Typer app) |
| `help: str` (optional) | a line for `nalk --help` |
| `prepare(ctx)` (optional) | run before any command |
| `version() -> str` (optional) | printed after nalk's version |
| `kinds` (optional) | its kinds of resources (below) |

Loading a plugin happens on every `nalk` command: its module stays cheap
and imports the heavy parts on use. While the entry points load,
`nalk.plugins.loading` is true (nalk-notebooks then skips its
notebook runtime's set-up).

`nalk.plugins.installed()` gives the installed plugins,
`nalk.plugins.kinds()` their kinds, `kind(name)` one of them.

## A resource kind

`nalk.kinds.ResourceKind` (a `Protocol`):

```python
class ResourceKind(Protocol):
    name: str  # "slides", "practicals"
    variants: tuple[str, ...]  # what it builds: "student", "teacher", ...

    def resources(self, course: Course, site: Site) -> list[Resource]: ...
    def site_entries(self, ctx: SiteContext) -> SiteEntries: ...

    # optional
    def lecture_entries(
        self, ctx: SiteContext, lectures: list[Lecture]
    ) -> list[list[dict]]: ...
    def site_files(self, course: Course) -> list[Path]: ...
    def build(
        self, course: Course, variant: str, ids: list[str] | None = None
    ) -> bool: ...
    def outputs(self, course: Course, variant: str) -> list[Path]: ...
```

- `resources`: the resources a site includes (nalk.sites.`Site`), with
  their structure, cheaply (no build):

  ```python
  @dataclass
  class Resource:
      kind: str
      id: str
      title: str | None = None
      summary: str | None = None
      dev: bool = False  # tagged dev (not in main)
      sections: list[Section] = []  # Section(title, level, anchor, children)
      links: list[Link] = []  # Link(label, path, variant, url): path from the site's root
      variants: tuple[str, ...] = ()  # the variants it exists in
      source: Path | None = None  # its main source file
      extra: dict = {}  # anything else (templates, tools)
  ```

  `nalk resources [--kind K] [--site NAME] [--today D] [--json]`
  lists them.

- `lecture_entries(ctx, lectures)`: the kind's entries of each lecture,
  for the pages. The core lists the lectures a site includes
  (`course.lectures_in(site)`, `course.Lecture`), in order, and gives them
  to every kind having the hook; it returns one list per lecture, each
  entry a mapping, which the templates get as `lec.<name>` (the kind's
  `name`): the slides' `lec.slides` (each deck with its `url`, `pdf_url`,
  `synopsis`, `outline`...), the notebooks' `lec.practicals` (each
  practical with its `name`, `files`, `baseUrl`, `optional`, `dev`). The
  kind reads its own key of the lecture (`lecture.items(name)`) and decides
  which entries the site includes with `site.includes_item(entry,
  lecture)` (an entry follows its lecture unless its own tags decide).
  Without the hook, `lec.<name>` is the lecture's key as written, as the
  site sees it (`site.keep_lecture`). A lecture without entries of any
  kind is still listed: the template decides how to show it.

- `site_entries(ctx)`: what else the course's pages get from the kind,
  `SiteEntries(variables={...}, data={...})`: template variables and
  `data.<name>` entries (the notebooks: `data.practicals`, the manifest).
  `ctx` (`SiteContext`): the `course`, the `site` (a `Site`: its name,
  rule, audience, solutions policy, options, date), `decks` (the decks'
  sub-directory of the site), `url` (the public URL), `live` (a page of the
  course server), `out` (the site's directory, where the kind finds what it
  built), `live_dir` and `fresh_after` (the course server's outputs, and
  how old they may be).

- `site_files(course)`: the files the entries are made from; the course
  server renders the pages again when one changes.

- `build`, `outputs`: build a variant (the notebooks run `make <variant>`,
  the slides build the web decks in `out/`), and what that writes. The
  site and deployment still go through each side's make rules for now.

- `write_site(ctx, out)`: files the kind writes into a site being built
  (`out`: the site's root), before its pages: the quiz's practice page,
  `quiz/index.html`. The slides' site build calls it (`build_site`), so the
  files are deployed with the site. Returns whether it went well.

The core decides what a site includes and hands out: a kind asks the course
and the site (`course.practicals(site)`, `course.lectures_in(site)`,
`course.held_back(site)`, `course.released_solutions(site)`,
`site.includes(entry)`, `site.includes_item(entry, lecture)`,
`site.keep(data)`, `site.keep_lecture(entry)`),
it does not read the flags, tags or dates itself. For its own choices it
asks the site's audience and kind (`site.teacher`: the teacher's versions;
`site.notes`: the author's notes, a teacher's or development site;
`site.dev`), and the site's keys over the course's (`site.setting(data,
key)`, `site.options`). A command of a plugin takes the site with
`nalk.cli.SiteName`, `Today` and `select_site(course, site, today)`, as
the core's do (`--site NAME`; there is no `--dev`).

What the kinds do with the audience today: the slides build the decks with
the notes for a teacher's (or a development) site; the notebooks list (and
tp.mk builds and deploys) the teacher notebooks.

Everything is synchronous; there are no incremental builds or dependency
tracking in the core (each kind keeps its own: make for the notebooks, the
deck compiler's caches for the slides).

## The kinds today

| Kind | Plugin | Resources | Lecture entries | Site entries |
|---|---|---|---|---|
| `slides` | nalk-slides | the decks of the lectures' `slides:` (where the `slides:` block says) | `lec.slides` (`deck`, `title`, `url`, `pdf_url`, `synopsis`, `outline`, `recorded`) | none |
| `practicals` | nalk-notebooks | the practicals handed out (sections: the notebooks' headings) | `lec.practicals` (the manifest's entry, `baseUrl`, `optional`, `tags`, `dev`) | `data.practicals`: the manifest (`nalk notebooks manifest`) |
