# cathedra (core)

The core of cathedra:

- the `cathedra` command: its commands come from the installed plugins,
  entry points of the group `cathedra.plugins`;
- the course model: `course.yaml` (lectures, practicals, `dev`, released
  solutions) and the variants (audiences, dev / published), read once for
  every plugin: [the course file](docs/course.md);
- the course's pages (Jinja2 templates, the `site:` block), fed by the
  plugins' resource kinds: [the course file](docs/course.md#the-pages);
- the plugin interface (resource kinds): [plugins](docs/plugins.md);
  `cathedra resources` lists a course's resources.

The plugins: [cathedra-slides](../cathedra-slides/README.md) (the decks, the
`lectures` of the pages), [cathedra-notebooks](../cathedra-notebooks/README.md)
(the practicals). Where this is going: `design/restructuring.md`.
