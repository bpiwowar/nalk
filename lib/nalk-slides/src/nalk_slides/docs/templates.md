# Templates

A template is what a course looks like: the title slide, the section cards,
the slide frame, the fonts. It is configured once, in the course's
`common/course.typ`, and returns the functions the decks use.

## academic

The `academic` template: the title slide on the course artwork, the
course line and the title in dark red; section and sub-section cards; on
every slide the main section › sub-section above and the slide number below.

```typst
#import "@local/nalk-academic:0.1.0": academic

#let (theme: course-theme, title-slide: title-slide) = academic(
  course: [Information Retrieval],
  background: read("/common/background.svg", encoding: none),
  url: "https://example.org/slides",
  data: course-data,      // the course's generated data (see course.md)
)
```

| Option | Default | |
|---|---|---|
| `course` | none | the course line above the deck title |
| `background` | none | the title-slide artwork, as bytes |
| `background-ratio` | `4 / 3` | the artwork's width / height |
| `url` | none | printed under the title (the decks' home page) |
| `title-color` | dark red | course line and title |
| `font`, `math-font` | Libertinus Serif, New Computer Modern Math | |
| `font-size` | `20pt` | body text; 16–17pt for denser slides |
| `list-spacing` | `0.9em` | space between the items of a list (`-`) or an enumeration (`+`); `0.65em` is Typst's (the line spacing). A slide can set its own: `#set list(spacing: 0.6em)` |
| `lang` | `"en"` | hyphenation, quotes, the viewer's language (`"fr"`, `"en"`), the title of the "in detail" appendix |
| `details-title` | `auto` | the title of the ["in detail"](details.md) appendix (*In detail*, *Compléments* in French) |
| `slide-types` | `auto` | how the [slide types](slide-types.md) show at the top right: `auto` (small grey icons), `none` (hidden), or a function of the types (an array of strings) |
| `data` | `(:)` | the course's generated data (`ref-links`, `widget-shots`), read by `common/course.typ` when nalk compiles (see [course](course.md#commoncoursetyp)) |

The artwork is drawn at the slide height; with content in its corners only,
its left half is anchored left and its right half right, so that a 4:3
artwork is not cropped on a 16:9 slide.

A deck then uses what it returns:

```typst
#show: course-theme.with(config-info(
  title: [Linear models],
  author: [A. Author],
  date: [Lecture 2],
))

#title-slide()     // or #title-slide(url: …) to override the option
```

## Writing a template

A template is a function returning `(theme: …, title-slide: …)`. It builds on
the `nalk` package (`@local/nalk:0.1.0`) and Touying, and must keep
what the viewer relies on:

- every page calls `page-marker(kind: …)` (in its footer): `"title"`,
  `"section"`, `"subsection"` or `"slide"`. The web build groups pages into
  Reveal slides with it, and the outline reads the structure from it;
- `slide-level: 3` (`=` section, `==` sub-section, `===` slide);
- for the speaker notes typeset in the viewer's 📝 panel (optional: without
  them, the panel shows the notes' text): each slide function puts
  `speaker-notes-meta(self, ..bodies)` in its slide (the academic template:
  in its `setting`), and the theme puts `speaker-notes-pages()` after the
  deck, outside `touying-slides` (`{ show: touying-slides.with(…); body };
  speaker-notes-pages()`). Both are nothing unless the build asks for the
  notes typeset (`--input speaker-notes=1`), see [the viewer](viewer.md#speaker-notes-).

## Templates and the engine

A template is a Typst package, with its `typst.toml`: its name
(`nalk-academic`), its version (`0.1.0`, the engine's for those it
ships), its entry point, and the engine API versions it works with:

```toml
[tool.nalk]
api = ">=5, <6"
```

The engine's API version is `VERSION` (`api-version` in the library's
`slides.typ`). A template imports the library as a package
(`#import "@local/nalk:0.1.0": *`), uses only its public API (no
`_`-prefixed name), reads no course file (the course gives it its data, the
files as `path(…)` values: a package resolves a string path in its own
directory), and asserts the API at compile time (`#assert-api(5, 6, who:
"nalk-academic 0.1.0")`, a clear error otherwise); `nalk check`
(`make check`) also checks the `api` range of the templates the decks use.

### The packages

The engine ships two packages, in the layout of typst's `--package-path`
(`typst/packages/<namespace>/<name>/<version>/`):

| Package | Directory | |
|---|---|---|
| `@local/nalk:0.1.0` | `typst/packages/local/nalk/0.1.0/` | the library: `slides.typ` (entry point), `figures.typ`, `hints.typ`, `morph.typ`, `csl/` |
| `@local/nalk-academic:0.1.0` | `typst/packages/local/nalk-academic/0.1.0/` | the `academic` template |

The engine serves them itself, from the installed package, before any other
package directory: no download, no user package directory, no link in the
course. Plain typst finds them with `--package-path` that directory
(`nalk paths packages`; a nalk submodule's `typst/packages`), as
`make check`'s plain compilation does. Fonts are not package files (Typst
packages cannot ship fonts): they stay the engine's, `--font-path` (`nalk
paths fonts`). A course written before API 5 imported them by path
(`/nalk/typst/lib/slides.typ`, `/nalk/templates/academic/...`):
`make migrate` rewrites the imports.

### Where this is going

Three layers, so that templates evolve on their own:

1. **the engine**: the Python package (the command, the viewer);
2. **the core API**: the `nalk` package, versioned by the API version;
3. **template packages**: `academic` and others, each with its own version
   and API range, possibly in a repository of their own.

Done: the name (**nalk**: the core is the Typst package `nalk`, the
templates `nalk-<name>`; Typst Universe refuses "typst" in a name, and
`lectern` is taken), the course files given as `path`, and the packages
(API 5, above). Next, in order:

1. **Icons as SVG (API 6).** Packages cannot ship fonts, so `fa` and its
   Font Awesome font go: `fa-icon(name, solid: true, ..text-args)` (the
   signature of `@preview/fontawesome`) draws an SVG in the text colour. The
   engine's icons live in the core package (`icons/`), a course's in
   `src/icons/{solid,regular,brands}/`, given by `course.typ`.
   `nalk icon add [NAME…] [--regular] [--brands]` downloads them from
   `@fortawesome/fontawesome-free` at the version pinned in
   `src/icons/VERSION` (`--upgrade` moves it); without names, it adds the
   icons the decks use and lack (a missing icon leaves a `<fa-missing>`
   marker that `typst query` finds; `check` fails on one). `icon search`
   looks names up, `migrate` turns code points into names. Licence: the
   icons are CC BY 4.0 (fonts OFL, code MIT); each SVG keeps its
   `<!--! Font Awesome … -->` attribution comment, an `icons/LICENSE` and the
   README say so; brand icons stand only for their brand.
2. **Typst Universe.** `nalk` and `nalk-academic` published as
   `@preview` packages (licence file `LICENSE`, the SPDX expression covering
   the icons, a `[template]` section for `typst init`). A course then imports
   `@preview/nalk:<version>` and `@preview/nalk-academic:<version>`
   (the namespace changes: one line per import, `make migrate`), compiles
   from a plain clone with no `--package-path`, and needs the engine only
   for the web decks and the site.

A template also declares in `[tool.nalk]` what the engine should add
to the web decks (e.g. a `viewer.css`).
