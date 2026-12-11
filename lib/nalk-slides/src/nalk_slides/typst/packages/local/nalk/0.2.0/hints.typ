// What a deck's body holds, seen without laying it out: the template decides
// from it which appendix slides to add (the references and sources lists,
// lib/slides.typ `sources-appendix`), as those slides must be in the body
// Touying splits into slides, outside any `context`.

/// Whether `c` holds a metadata labelled `lbl` (outside a `context`): in
/// any field of its elements, arrays, dictionaries and arguments (Touying
/// keeps the content of some components in a metadata's value).
#let holds(c, lbl) = {
  let t = type(c)
  if t == array { return c.any(x => holds(x, lbl)) }
  if t == dictionary { return c.values().any(x => holds(x, lbl)) }
  if t == arguments { return holds(c.pos(), lbl) or holds(c.named(), lbl) }
  if t != content { return false }
  if c.func() == metadata and c.at("label", default: none) == lbl { return true }
  c.fields().pairs().any(((k, v)) => k != "label" and holds(v, lbl))
}

/// The labels a hint stands for: a component that draws its body inside a
/// closure (`layout`, `context`), where `holds` cannot see, puts
/// `content-hints(body)` next to it.
#let hinted = (<source>, <reference-src>)

#let content-hints(body) = {
  for l in hinted {
    if holds(body, l) [#metadata(str(l))<content-hint>]
  }
}

/// Whether `c` holds `lbl`, or a hint of it.
#let holds-hinted(c, lbl) = {
  if holds(c, lbl) { return true }
  let found = false
  // the hints are metadata labelled <content-hint> whose value is str(lbl)
  let walk(c) = {
    let t = type(c)
    if t == array { return c.any(walk) }
    if t == dictionary { return c.values().any(walk) }
    if t == arguments { return walk(c.pos()) or walk(c.named()) }
    if t != content { return false }
    if c.func() == metadata and c.at("label", default: none) == <content-hint> { return c.value == str(lbl) }
    c.fields().pairs().any(((k, v)) => k != "label" and walk(v))
  }
  walk(c)
}
