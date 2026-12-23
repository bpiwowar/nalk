# The viewer

## Keys

| Key | |
|---|---|
| → ← ↑ ↓, space | Reveal navigation (steps are fragments) |
| **T** | structure browser: outline, times, badges, slide types to show |
| **M** | hide / show the work-in-progress markers; in the dev server, the presentation mode (below) |
| **E** | open the slide's source in VS Code (dev server) |
| **shift-E** | the `#include` chain down to the slide (dev server) |
| **shift-M** | move an annotation's label, written into the source (dev server, see [annotations](annotations.md)) |
| **shift-O** | Touying's overflow check on or off (dev server; costly, also sees a content too wide; see [overflow](building.md#overflow)) |
| **shift-D** | the graph of what builds on what in the course, the broken dependencies in red (dev server, see [writing slides](authoring.md#what-builds-on-what)) |
| **O** | the slides that overflow (Touying's warnings), to go to or edit; **Esc** still shows the overview |
| **W** | the slides marked work in progress (`#todo` 🚧) or to check (`#to-check` 👀), to go to, edit, or change (**S**) |
| **shift-W** | change the slide's work state (work in progress, to check, done) and its note, written into the source (dev server); a click on the note, or an alt-click on the framed 🚧 / 👀 icon (bottom right), does the same |
| **Z** | open the Zotero item(s) of the slide's figures and references (dev server; always a picker first) |
| **I** | open the slide's ["in detail" slides](details.md); in them, **I** or **Esc** goes back |
| **H** | this help (dev server); `/` searches it, the API index lists every function |
| **shift-H** | back to the course index |
| **C**, **B** | chalkboard: notes on the slide, blackboard |
| **S** | speaker view: next slide, clock, late or not against the `#target`s, notes, a *record time* button (see [slide times](timing.md#speaker-view-s)) |
| **ctrl-alt-T** | record the time spent on each slide, on or off (served decks only; a small clock bottom right while on; see [slide times](timing.md)) |
| **?** | Reveal's list of keys |

## Overflowing slides (O)

The compiler's overflow warnings (Touying: *detecting slide content
overflow at page n*) are listed by **O**, one row per slide: Enter (or a
click) goes to it, at the overflowing step; **E** (or *edit*) opens its
source in VS Code (dev server). In the dev server, a notification says how
many slides overflow after each build that changes the count, and an
overflowing step has a red bar at its bottom with the excess (*height
+92pt*). `make check` fails on the same warnings.

## Work in progress (W)

**W** lists the slides marked `#todo` (🚧) or `#to-check` (👀), in deck
order, like **O**: Enter (or a click) goes to it, **E** (or *edit*) opens
its source in VS Code, **S** (or *state*) changes its work state (dev
server). See [slide types and todo markers](slide-types.md).

**shift-W**, a click on a slide's 🚧 / 👀 note or an alt-click on its
framed 🚧 / 👀 icon (bottom right), opens the slide's work
state: ↑ ↓ (or a click) picks *work in progress* (`#todo`), *to check*
(`#to-check`) or *done* (no marker), the field is the note (optional; left
untouched, the source's note is kept), Enter saves. The dev server writes it
into the source (POST `/work`): the marker between the slide's heading and
the next one is replaced or removed, or a new one goes on the line after the
heading; the deck then rebuilds.

## Zotero (Z)

In the dev server, an `#img(…, origin: "zotero://…")` and the icon of a
`#reference` are links to Zotero. **Z** lists those of the step shown (the
reference's text, or *figure* and the item key), even when there is one,
to pick with ↑ ↓ / 1–9 and Enter: Zotero opens only on that choice.

With the course's ZOTERO option, **Z** also lists (⚠) the references cited in
the course and not in the .bib, and a *Recheck Zotero* row (or **R**): the
dev server looks them up in Zotero again (a reference not found is otherwise
not looked up again until the server restarts: add it to Zotero, then
recheck), appends those found to the .bib and rebuilds the deck.

## Speaker notes (📝)

A slide with speaker notes (Touying's `#speaker-note[…]`) shows a 📝 *notes*
button at the top left of the window, in every build but the production
site (which has no notes at all): a click shows them under it, typeset by
Typst (math, bold, lists, links: as on a slide). They are also in the
speaker view (**S**), as text (Touying's: no math). **M** hides the button,
as the work marks. In the dev server, the panel stays open while the note is
edited (each save shows the new note).

How: the web builds with notes compile with `--input speaker-notes=1`;
then the template puts each slide's notes in it as metadata
(`speaker-notes-meta`) and, after the deck, typesets each note once on a
page of its own, 340pt wide and as high as the note
(`speaker-notes-pages`). The build takes those pages out of the deck
(`svg.json` does not list them) and writes them as the other pages
(`svg/<hash>.svg`, the glyphs in the shared file); a note's `<p
class="nalk-note">` (its text, which the speaker view shows) names its page
(`data-svg`, `data-w`, `data-h`: the size in pt), paired by the text of
Touying's note. A note whose page is missing shows as text. Without that
input (PDFs, plain typst, the production site) there are no such pages.

## Presentation mode (M, dev server)

In the dev server, **M** switches between authoring and presenting (the
lecture). While authoring, the slide types of the deck (📄 🚧 👀 ◇ 💻 🔍, as in
**T**'s *In the deck*) show as icons in the bottom-right corner, those left
out struck through: big for a moment when authoring resumes, then small; a
click on them opens a small dialog to change them (as **T** does). The
current slide's types are framed among them.
Presenting hides both, and the other author's aids: the work-in-progress
markers (as M does elsewhere), overflow bars, the Typst error box, the toasts
(but errors) and the build spinner. The mode is remembered, like the
markers' choice.

## Language

The viewer's strings (help, structure browser, pickers, notices, key list)
follow the template's `lang` (`academic(lang: "fr")`): English and French
(`src/i18n.ts`; another language falls back to English).

## Notifications

Notices for the author appear in the bottom-right corner (`src/toasts.ts`,
`toast(message, {kind, ms, id, action})`): build errors and their fix, the
deck server lost and found again, the overflow count. The centred notice
(`flash`) is kept for what happens during the talk (M, the ends of details).

## Slide addresses

The address is numeric: `#/5/1` (the column, then the slide in it), then the
step (`#/5/1/2`), so that it stays valid while titles are edited.

A link can also name the slide by its title, which does not move when slides
are added above: `#/tokenization-algorithms-wordpiece`, with a step
`#/marks/2` (the deck then shows the numeric address). An untitled slide
takes the previous title with `-2`, `-3`…; a title used twice gets `-2` too. Reveal updates the address at
most once a second.

## Structure browser (T)

Every section and slide with its time and badges; type to filter, Enter or a
click goes to the slide. The *In the deck* checkboxes leave a slide type out
(see [slide types](slide-types.md)).

## Live reload

`make serve` keeps the Typst compiler warm: saving a `.typ` file recompiles
in about 100 ms and the browser re-renders only the pages that changed. The
position in the deck, widget states and chalkboard drawings survive. Errors
show at the bottom, one line each; a click on them (or *show* on their
notice) opens them in full: the message, the source excerpt, the hints, and
the place in the file then the calls leading to it, each a link that opens
VS Code at that line (Enter: the first one). A small spinning circle at the top left shows while the
deck recompiles.

Changes to nalk itself rebuild the deck too (its Typst files) and
restart `make serve-course` / `serve-dev` (its Python code). While editing
nalk, `touch nalk/.wip`: its changes then wait, and are acted on
once, when `.wip` is removed. A `.wip` older than 15 minutes is taken as
forgotten and ignored (touch it again to keep waiting). The course's own
sources rebuild as usual meanwhile.

From VS Code, a task can move the open decks to the slide under the cursor:
`GET /goto?file=<path>&line=<n>` on the deck's server (port 8000, or the
socket `out/<deck>.sock` under slide-app's dev server). The RITAL course's
`.vscode/tasks.json` has one (*Show slide in Typst deck*) that tries both.
The other way, **E** opens the slide's source.

## Links

References and links are clickable (the SVG pages' own links). `zotero://`
links open the Zotero app.

## How the pages are shown

The pages are inline SVG, from Typst's own SVG export, completed by the
engine (the printable PDFs are `make pdf`'s, see [building](building.md)):

- the build writes `svg/<hash>.svg` (one per page, named by content),
  `svg/glyphs-<hash>.svg` (the glyph outlines, shared, loaded once) and
  `svg/img-<hash>.*` (each image once); `svg.json` lists them. A live update
  fetches the changed pages only.
- The viewer (`lib/nalk-slides/viewer/src/svg-pages.ts`) mounts the pages around the current slide
  and unmounts the others: a page is about a thousand DOM nodes. The
  overview (**Esc**) mounts only the slides on screen (the step shown),
  and unmounts them when they leave it.
- Text selection and find-in-page use a transparent text layer; a copy
  joins the pieces of a line (with a space where they are apart) and puts a
  line break between lines.
- Links are the SVG's own (internal ones go through `details.ts`).
- Morphing moves the parts' SVG elements (see [figures](figures.md)).

On lecture-1 (179 pages): 2.0 MB to transfer for every page (gzip), and only
the pages shown are fetched; the overview opens with a few thousand DOM
nodes.

## SVG pages

What the build gives the viewer, whatever renders the pages (today: Typst's
SVG export plus the engine's native module, `lib/nalk-typst/rust/pages.rs`; a backend change
must keep this):

- `svg.json`: `{w, h, glyphs, pages}`: the page size in pt (the page
  markers' exact size), the glyph file (`svg/glyphs-<hash>.svg`) and the page
  hashes in page order.
- A page, `svg/<hash>.svg` (the hash names its content): `<svg
  class="typst-svg" viewBox="0 0 w h" preserveAspectRatio="none">` holding
  one `<g class="typst-page">` (the page's content, in page units: 1 = 1pt),
  then the page's own definitions (clip paths, gradients) if any.
- Glyphs: `<use xlink:href="#g…">` referring to the `<symbol id="g…">` of the
  glyph file, which the viewer puts once in the document.
- Images: `xlink:href="svg/img-<hash>.<ext>"` files, not data URIs.
- Text layer: inside the page's group, after its content, one
  `<foreignObject transform="matrix(…)" x y width height>` per run of text,
  holding `<div class="tsel" style="font-size: Npx">text</div>`
  (transparent; the page's CSS lays it out, `index.html`). Selection,
  find-in-page, copy (`svg-pages.ts`) and the Zotero labels (Z,
  `zotero.ts`) read these.
- Links, after the text layer (so that it does not cover them): `<a
  transform="matrix(…)"><rect width height fill="transparent"/></a>`. An
  external link has `target="_blank"` and its URL in `href` / `xlink:href`
  (a `zotero:` one no target: it goes to the app); an internal one is
  `xlink:href="#" onclick="handleTypstLocation(this, page, x, y); return
  false"` (1-based page; `details.ts` follows it).
- Morphing (`morph-svg.ts`) works on the geometry of the page's elements,
  with the boxes of `morph.json`.
