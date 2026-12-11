# nalk (core)

The core of nalk:

- the `nalk` command: its commands come from the installed plugins,
  entry points of the group `nalk.plugins`;
- the course model: `course.yaml`, one block per concern (`sites:`,
  `pages:`, each kind's settings; `lectures:`, neutral sessions listing
  their resources by kind; tags, released solutions) and its sites (`main`, `dev`, any other: what each includes,
  for whom, where it goes; `nalk sites`), read once for every plugin:
  [the course file](docs/course.md), [sites](docs/course.md#sites);
- the course's pages (Jinja2 templates, the `pages:` block): every lecture a
  site includes, each kind attaching its entries (`lec.slides`,
  `lec.practicals`): [the course file](docs/course.md#the-pages);
- the plugin interface (resource kinds): [plugins](docs/plugins.md);
  `nalk resources` lists a course's resources.

The plugins: [nalk-slides](../nalk-slides/README.md) (the decks,
`lec.slides` on the pages), [nalk-notebooks](../nalk-notebooks/README.md)
(the practicals). Where this is going: `design/restructuring.md`.
