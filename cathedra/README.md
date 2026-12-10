# cathedra (core)

The core of cathedra:

- the `cathedra` command: its commands come from the installed plugins,
  entry points of the group `cathedra.plugins`;
- the course model: `course.yaml` (lectures, practicals, tags, released
  solutions) and its sites (`main`, `dev`, any other: what each includes,
  for whom, where it goes; `cathedra sites`), read once for every plugin:
  [the course file](docs/course.md), [sites](docs/course.md#sites);
- the course's pages (Jinja2 templates, the `site:` block), fed by the
  plugins' resource kinds: [the course file](docs/course.md#the-pages);
- the plugin interface (resource kinds): [plugins](docs/plugins.md);
  `cathedra resources` lists a course's resources.

The plugins: [cathedra-slides](../cathedra-slides/README.md) (the decks, the
`lectures` of the pages), [cathedra-notebooks](../cathedra-notebooks/README.md)
(the practicals). Where this is going: `design/restructuring.md`.
