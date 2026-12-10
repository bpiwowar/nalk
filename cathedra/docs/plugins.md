[← cathedra](../README.md)

# Plugins and resource kinds

cathedra's core knows the course (`course.yaml`, [the course file](course.md))
and its pages; everything else comes from plugins: the slides
([cathedra-slides](../../cathedra-slides/README.md)), the practicals
([cathedra-notebooks](../../cathedra-notebooks/README.md)).

## A plugin

An object registered as an entry point of the group `cathedra.plugins`:

```toml
[project.entry-points."cathedra.plugins"]
notebooks = "cathedra_notebooks.plugin:plugin"
```

| Attribute | |
|---|---|
| `name: str` | a short name |
| `register(app)` | adds its commands to the `cathedra` command (a Typer app) |
| `help: str` (optional) | a line for `cathedra --help` |
| `prepare(ctx)` (optional) | run before any command |
| `version() -> str` (optional) | printed after cathedra's version |
| `kinds` (optional) | its kinds of resources (below) |

Loading a plugin happens on every `cathedra` command: its module stays cheap
and imports the heavy parts on use. While the entry points load,
`cathedra.plugins.loading` is true (cathedra-notebooks then skips its
notebook runtime's set-up).

`cathedra.plugins.installed()` gives the installed plugins,
`cathedra.plugins.kinds()` their kinds, `kind(name)` one of them.

## A resource kind

`cathedra.kinds.ResourceKind` (a `Protocol`):

```python
class ResourceKind(Protocol):
    name: str  # "slides", "practicals"
    variants: tuple[str, ...]  # what it builds: "student", "teacher", ...

    def resources(self, course: Course, site: Site) -> list[Resource]: ...
    def site_entries(self, ctx: SiteContext) -> SiteEntries: ...

    # optional
    def site_files(self, course: Course) -> list[Path]: ...
    def build(
        self, course: Course, variant: str, ids: list[str] | None = None
    ) -> bool: ...
    def outputs(self, course: Course, variant: str) -> list[Path]: ...
```

- `resources`: the resources a site includes (cathedra.sites.`Site`), with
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

  `cathedra resources [--kind K] [--site NAME | --dev] [--today D] [--json]`
  lists them.

- `site_entries(ctx)`: what the course's pages get from the kind,
  `SiteEntries(variables={...}, data={...})`: template variables (the
  slides: `lectures`) and `data.<name>` entries (the notebooks:
  `data.practicals`). `ctx` (`SiteContext`): the `course`, the `site` (a
  `Site`: its name, rule, audience, solutions policy, options, date;
  `ctx.variant` is its former name), `decks` (the decks' sub-directory of the site),
  `url` (the public URL), `live` (a page of the course server), `out` (the
  site's directory, where the kind finds what it built), `live_dir` and
  `fresh_after` (the course server's outputs, and how old they may be).

- `site_files(course)`: the files the entries are made from; the course
  server renders the pages again when one changes.

- `build`, `outputs`: build a variant (the notebooks run `make <variant>`,
  the slides build the web decks in `out/`), and what that writes. The
  site and deployment still go through each side's make rules for now.

The core decides what a site includes and hands out: a kind asks the course
and the site (`course.practicals(site)`, `course.lectures_in(site)`,
`course.held_back(site)`, `course.released_solutions(site)`,
`site.includes(entry)`, `site.keep(data)`, `site.keep_lecture(entry)`),
it does not read the flags, tags or dates itself. For its own choices it
asks the site's audience and kind (`site.teacher`: the teacher's versions;
`site.notes`: the author's notes, a teacher's or development site;
`site.dev`), and the site's keys over the course's (`site.setting(data,
key)`, `site.options`). A command of a plugin takes the site with
`cathedra.cli.SiteName`, `DevFlag`, `Today` and `select_site(course, site,
dev, today)`, as the core's do.

What the kinds do with the audience today: the slides build the decks with
the notes for a teacher's (or a development) site; the notebooks list (and
tp.mk builds and deploys) the teacher notebooks.

Everything is synchronous; there are no incremental builds or dependency
tracking in the core (each kind keeps its own: make for the notebooks, the
deck compiler's caches for the slides).

## The kinds today

| Kind | Plugin | Resources | Site entries |
|---|---|---|---|
| `slides` | cathedra-slides | the decks of the schedule (run from the slides' directory) | `lectures` (with `url`, `pdf_url`, `deck`, `synopsis`, `outline`, `recorded`) |
| `practicals` | cathedra-notebooks | the practicals handed out (sections: the notebooks' headings) | `data.practicals`: the manifest (`cathedra notebooks manifest`) |
