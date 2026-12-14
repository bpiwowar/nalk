# Sources

Where a slide's material comes from: a figure taken from a paper, from
someone else's deck, from a web site. Each source is listed with the slides
it is on, and a slide that has one shows a **ⓒ** at the top right.

## Giving a source

An image fetched from somewhere (`#img(…, origin:)`, see
[images](images.md#fetched-images)) is a source by itself:

- `origin: "https://…"`: the web page or image, by its URL;
- `origin: "zotero://open-pdf/…/items/KEY…"`: the Zotero item the
  annotation comes from (its title, authors, year and DOI / URL, see below).

`source:` changes that:

```typst
#img(path("images/x.webp"), origin: "https://…", source: (title: [The Deck], author: "J. Doe"))
#img(path("images/y.webp"), origin: "https://…", source: none)   // not listed
#img(path("images/z.webp"), source: "https://example.org/talk")  // a source, no origin
```

`source:` is `auto` (the origin's), `none`, a URL, or `(title:, author:,
url:, date:)`, whose fields win over what the origin gives.

Anything else (a figure redrawn from a deck, a table taken from a site)
takes a `#source` on its slide:

```typst
=== Attention, step by step
#source(title: [CS 101, lecture 7], author: "J. Doe", url: "https://example.org/cs101")
```

`#source(title: none, author: none, url: none, date: none)`: at least a
title, an author or a url; `title`, `author` are text or content (`author`
also an array). It shows nothing where it is written.

## Sourced facts

A fact on a slide (a number, a claim, a table cell) can name what backs it:

```typst
#reference("arXiv:2503.19786 Gemma Team 2025, Gemma 3 Technical Report")
#let llama4 = (title: [Welcome Llama 4], author: "Hugging Face",
  url: "https://huggingface.co/blog/llama4-release", date: "2026-12-14")
…
[Gemma 3], [#sourced("arXiv:2503.19786")[5 : 1]], [#sourced(llama4)[8K chunks]]
#sourced("doi://10.…", "arXiv:…", block: true)[A whole sentence, backed by two papers.]
```

`#sourced(..sources, fact)`: a source is what `#reference` takes (a DOI,
an arXiv id, a URL, `<key>`: a publication), or a dictionary as
`#source`'s (`title:`, `author:`, `url:`, `date:`: a web page). On the web:

- hovering a `#reference` line of the slide outlines the facts it backs;
- the page's ⓒ list (the web pages: a `#sourced` dictionary is a source of
  the page, no `#source` needed) counts them ("3 facts"), and hovering an
  entry outlines them;
- hovering a fact highlights its reference line(s) and names its sources in
  a tooltip.

A publication is matched by its bib key, else by its identifier however
written (`arXiv:…`, the arxiv.org link, its DOI): the fact can give the
identifier alone, the slide's `#reference` its text. It is also listed in
the deck's references. In print a fact shows nothing more.

Inline, a fact is a box: it does not break across lines (short facts,
table cells). A paragraph or a list item: `block: true`.

## Dates and archived copies

A web page changes or goes away: give the day you saw it, `date:
"2026-12-04"` (or a `datetime`), on `#source` or in `#img(…, source: (date:
"2026-12-04"))`. The lists show it (*accessed 2026-12-04*) with a link to
the page's copy in the [Wayback Machine](https://web.archive.org), the one
nearest to that date (`https://web.archive.org/web/20261204/<url>`; without
a date, the latest). A DOI or arXiv link has no archived copy: it lasts.
The Wayback Machine has a copy only if someone saved the page: save it
yourself at <https://web.archive.org/save> when you take something from it.
`wayback-url(url, date: none)` gives that link.

## Where they show

- **ⓒ at the top right**, after the slide types (`sources-mark()`,
  called by the template's header), on the
  pages that have a source: on the web, a click lists them with their links
  (Esc closes), each saying what it is the source of (*image*, or *slide*
  for a `#source`); with the list open, the images are outlined, and the one
  of the entry under the mouse is highlighted. In the PDF, the ⓒ links to
  the first one in the list of sources.
- A figure from Zotero is a publication: it has the newspaper icon of
  `#reference`, with the same links (the Zotero item in the dev server, else
  its DOI / URL), and when its item is in the .bib, the lists show the .bib's
  full reference.
- **The appendix** (`sources-appendix`, added by the template after the
  deck, before the ["in detail"](details.md) slides): a section *References
  and sources* with a slide listing every `#reference` of the deck and one
  listing every source, each once (a source is the same when it has the same
  URL, else the same Zotero item, else the same title and author), with the
  slides it is on, linked. They are `allow-breaks` slides: as many pages as
  needed.

A list is there when the deck has a `#reference` (a source): the template
looks for them in the deck's content, including in the engine's components
(`#frame` and the other blocks, `#cols`, `#overlay`, `fig-fit`); one written
only inside a `context` or a step function (`#at-step`, `step-figure`) is
listed, but does not by itself make the list appear.

## Figures from Zotero

What a Zotero figure cites is the item of the PDF the annotation is on:
its title, authors, year and link (DOI, else URL, else arXiv page). Like the
Zotero links of the references (`lib/zotero.json`), it is local to your
library, so it is not in the sources: `nalk sync --zotero` (the
course's `ZOTERO` option, run by `make`; the dev server as you write)
looks up the items of the figures' origins and keeps them in
`lib/zotero-sources.json` (gitignored): item key → `{zotero, title, author,
year, url}` (`zotero`: the item's link, which also finds its .bib entry), or
`null` when not found (looked up again with `--refresh`;
the slide is then marked `check`). The course's `common/course.typ` reads
it (`zotero-sources: json("/lib/zotero-sources.json")`, see
[setting up a course](course.md#commoncoursetyp)).

Without it (plain `typst compile`, Zotero not synced), such a figure is
listed as *Zotero item KEY*.
