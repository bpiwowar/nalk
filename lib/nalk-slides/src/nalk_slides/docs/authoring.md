# Writing slides

## Decks and modules

A **deck** (`lectures/<id>.typ`) composes modules and adds nothing but the
overview and the wrap-up:

```typst
#import "/common/course.typ": *

#synopsis[What the lecture covers (index page, outline).]

#show: course-theme.with(config-info(
  title: [Foundations — Models & Efficient Lexical Retrieval],
  author: [Benjamin Piwowarski],
  date: [Lecture 1],
))

#title-slide()

= Lexical ranking models

#include "/modules/vector-space/vector-space.typ"
#include "/modules/bm25/bm25.typ"
```

A **module** (`modules/<topic>/<topic>.typ`) is self-contained: its own
figures, its metadata, and it starts with a sub-section:

```typst
#import "/common/course.typ": *

#module-meta(
  id: "bm25",
  title: "Eliteness, 2-Poisson and BM25",
  minutes: 14,
  prereqs: ("prob-foundations",),
  practicals: ("ranking-models",),
  sources: ("Robertson & Zaragoza 2009",),
)

== BM25

#synopsis[From eliteness to BM25 …]

=== Eliteness: a hidden variable

…
```

`course-theme` and `title-slide` come from the course's template
([templates](templates.md)). Paths are root-absolute (`/common/…`,
`/modules/…`); a module's own files are relative
(`#image("figures/bm25-1.svg")`).

## Headings

| Markup | Where | Gives |
|---|---|---|
| `= Title` | deck only | a main section, with its section slide |
| `== Title` | first line of a module | a sub-section, with its sub-section slide |
| `=== Title` | anywhere | one slide |
| `===` (empty) | after a `=== Title` slide | one more slide, titled `Title (2)`, `Title (3)`… |

Everything until the next heading belongs to the slide. Do not write `---` at
the top level: Touying reads it as a slide break (use `—`).
`make space` puts the canonical blank lines between slides.

The title above a slide (and in a `#sidebar`) is `#slide-title()`: a
template other than `academic` calls it too (and `#set-title-block(f)` to
give the title's look to the pages below).

### A slide that goes on to more pages

Opt-in, like beamer's `allowframebreaks`: content that does not fit goes on to
more pages, titled `Title (2)`, `Title (3)`…, each a slide of its own in the
viewer and the outline. `make check` then reports no overflow for it.

```typst
=== A long list
#allow-breaks[
  - …
]
```

No steps (`#pause`, `#only`…) in such a slide.

## Steps

Touying's animation commands work as usual; each step is one PDF page, and in
the browser every page after the first is a Reveal fragment:

```typst
=== A slide in three steps

First point
#pause
Second point
#only(3)[Only on the third step]
#uncover("2-")[From the second step on]
```

`#pause` works inside a list item and inside the engine's frames
(`#example`, `#definition`…, also nested). Everything after it, down to the
end of the slide, waits one more step (the next list items too), so the
steps need no numbers and inserting one shifts the rest by itself. Below, the
second sentence appears with the readings of the first; to show both
sentences first, use `#frag(n)` for the readings instead:

```typst
=== Pauses inside a frame and a list
#idea[The same sentence can mean two things]
#pause
#example(title: [Sentence level])[
  - "I saw her duck"
    #pause
    - witnessed her lower her head
    - observed her pet waterfowl
  - "The chicken is ready to eat"
    #pause
    - the chicken is cooked
    - the chicken is hungry
]
#pause
#alert[Representations must be contextual]
```

Which command, for which case:

| Case | Use |
|---|---|
| the rest of the slide one step later | `#pause` (also in a list item or a frame) |
| a block at a given step, the content after it not delayed | `#frag(n)[…]` |
| something only on one step (it leaves no room elsewhere) | `#frag(n, only: true)[…]` (`#only(n)` when it does not nest) |
| list items one by one, the list keeping its height | `#items([…], step(n)[…])` |
| steps that should not shift when one is added | `#steps("a", "b")`, then `#frag("a")`, `step("b")` |
| a figure drawn differently at each step | `#at-step(k => …)` (with `#steps(n)`), see [figures](figures.md#a-figure-in-steps) |
| parts of a formula or text framed in turn | `#annot(…, step: n)`, see [annotations](annotations.md) |

`#pause` counts only the `#pause`s before it: after `#frag(3)[…]` (or
`#uncover`, `#items` steps), the next `#pause` still gives step 2, and a
`#frag(n)` is at step n whatever the pauses before it. Mixing them on one
slide therefore means counting by hand; use one or the other, or all
numbers (`#frag`).

`#pause` does not work inside a `#frag` (nor a `context` or a `layout`):
Touying never sees it there, and the compilation stops. Inside a `#frag`,
use `#frag` again (they nest).

Touying's `#uncover` cannot hold another one. Steps that nest (a step inside
a frame that is a step, a list whose items appear one by one inside a column)
use the engine's `#frag`:

```typst
=== Nested steps
#frag(2)[#definition(title: [Later])[
  #items([shown with the frame], step(3)[one step later])
]]
#frag(3, only: true)[only on step 3]
```

The number of steps (pages) is found by itself, from what the slide uses:
`#pause`, `#only`, `#uncover`, `#frag`, `step(n)` in `#items`, `#annot(step:,
until:)`, `#svg-steps`, `#overlay` shapes, `#step-captions`, `#interactive`'s
`snapshots`. `#steps(n)` is still needed, as a minimum, when nothing names
the last steps:

- a figure drawn by `#at-step(k => …)` alone;
- a step function inside a `context`, a `layout` or a CeTZ canvas (Touying
  cannot look inside them; the frames of the engine, `#definition` and the
  others, are seen through). A step the slide does not reach then stops the
  compilation, asking for `#steps(n)`.

A component of your own that lays its body out in a `layout` or a `context`
makes its steps visible with `step-marks(body)`:
`#let my-box(body) = { step-marks(body); layout(size => … body …) }`.

Steps can be named, so that adding one does not shift the others: step 1 is
the slide as it opens, the names follow in order.

```typst
=== Named steps
#steps("frame", "detail")

#frag("frame")[#definition(title: [Later])[
  #items([shown with the frame], step("detail")[one step later])
]]
#frag("detail", only: true)[only on the last step]
```

Figures and captions take the names too: see [figures](figures.md#a-figure-in-steps).

## Metadata (never rendered)

- `#module-meta(id:, title:, minutes:, prereqs:, practicals:, sources:)`:
  `minutes` is what `make outline` adds up against the `target` of
  `course.yaml`; `prereqs`, the modules this one builds on (below).
- `#synopsis[…]`: what a section covers, for the outline and the index.
- `#slide-type("optional")`, `#todo("…")`, `#to-check("…")`: see
  [slide types](slide-types.md).

### What builds on what

Moving a module or a slide must not put it before what it uses. Say what that
is, with a module's `id` or a slide's label (`=== Title <module:name>`; `nalk
label` adds the missing ones):

```typst
#module-meta(id: "ranking", prereqs: ("weights",)) // the whole module

=== A better score
#needs("weights:idf") // this slide only: a slide, or a module
As #see("weights", lecture: 1) showed, … #see("tuning:grid")[more on this later].
```

- `prereqs:` and `#needs(…)`: introduced **before**, and used here. Prefer
  `#needs` when only a slide depends on it; a topic close to this one is not a
  dependency.
- `#see(id, lecture: 2)` shows "lecture 2" (`capital: true`: "Lecture 2"),
  `#see(id)[…]` its body: a reference, before or after.

Ids are literal strings: they are read in the sources by Typst's parser.
`make deps` (`nalk deps`, also part of `make check`) checks them against the
order of `course.yaml`, then of the decks. An unknown id is an error. The rest
only warns (`STRICT=1`: fails): a dependency introduced later, in no lecture,
or missing from a site; a cycle between modules; a wrong lecture number. A
note says when a slide needs an optional one. `nalk deps --json` gives
everything.

The dev servers draw the graph, at `/_deps`: **shift-D** in a deck, or the link
on the course's index. A column per lecture; the broken dependencies are red.

## Web or print only

`#web[…]` and `#print[…]` keep content for one output: the web build compiles
with `--input target=web`, anything else is the printable PDF.

## Maths

Typst maths (`$tf(t, d) dot idf(t)$`), with the notation the course defines
in `common/course.typ` (see [setting up a course](course.md)).
