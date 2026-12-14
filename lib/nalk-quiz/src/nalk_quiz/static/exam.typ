// The papers of an exam (nalk-quiz, exam.py): compiled once per part,
// `--input part=subjects|sheets|print|corrige`, `--input data=data.json`.
//
// The answer sheets are read by the scanner (scan_sheets.py): what it needs
// is given as metadata <quiz-layout> (kind: page, marker, answer, id, name,
// idwrite), each with its page and its position (pt, from the page's top
// left corner), queried by the build into layout.json. Their look may
// change; the scanner reads positions from layout.json, never from here.
#import "@preview/cmarker:0.1.10" as cmarker
#import "@preview/mitex:0.2.7": mitex
#import "@preview/tiaoma:0.3.0": qrcode

#let part = sys.inputs.at("part", default: "print")
#let data = json(sys.inputs.at("data", default: "data.json"))
#let exam = data.exam
#let LETTERS = "ABCDEFGHIJ"
#let letter(i) = LETTERS.at(i)

// Markdown with $LaTeX math$; no raw Typst from the questions' text
#let md(s) = if s == none or s == "" { [] } else {
  cmarker.render(s, math: mitex, raw-typst: false, set-document-title: false, h1-level: 3)
}

#set document(title: exam.title)
#set text(size: 10.5pt, lang: "en")
#set par(justify: false)

// ------------------------------------------------------------ the layout
// a point of the layout: where it is laid out (a zero-size element placed at
// the top left of its box)
#let mark(kind, w, h, ..extra) = place(top + left, context {
  let p = here().position()
  [#metadata((
    kind: kind, page: p.page, x: p.x / 1pt, y: p.y / 1pt, w: w / 1pt, h: h / 1pt, ..extra.named(),
  ))<quiz-layout>]
})

// ArUco markers (4x4_50 dictionary, ids 0 to 3): 6x6 cells, black border,
// in the page's corners, with a white margin around them
#let ARUCO = (
  ("111111", "101001", "110101", "111001", "111011", "111111"),
  ("111111", "111111", "100001", "101101", "101011", "111111"),
  ("111111", "111001", "111001", "111011", "100101", "111111"),
  ("111111", "101101", "101101", "110111", "110011", "111111"),
)
#let MARKER = 12mm
#let MARKER_GAP = 7mm // from the page's edges
#let aruco(id) = box(width: MARKER, height: MARKER, {
  mark("marker", MARKER, MARKER, id: id)
  let c = MARKER / 6
  for (r, row) in ARUCO.at(id).enumerate() {
    for (k, b) in row.clusters().enumerate() {
      if b == "1" { place(top + left, dx: k * c, dy: r * c, rect(width: c + 0.05pt, height: c + 0.05pt, fill: black, stroke: none)) }
    }
  }
})
#let markers = {
  place(top + left, dx: MARKER_GAP, dy: MARKER_GAP, aruco(0))
  place(top + right, dx: -MARKER_GAP, dy: MARKER_GAP, aruco(1))
  place(bottom + left, dx: MARKER_GAP, dy: -MARKER_GAP, aruco(2))
  place(bottom + right, dx: -MARKER_GAP, dy: -MARKER_GAP, aruco(3))
}

// a box to fill: its letter (or digit) in light grey, ignored by the scanner
#let BOX = 4.6mm
#let bubble(kind, label, ..extra) = box(width: BOX, height: BOX, baseline: 20%, {
  mark(kind, BOX, BOX, ..extra)
  rect(width: 100%, height: 100%, stroke: 0.7pt + black, radius: 0.5mm, inset: 0pt,
    align(center + horizon, text(size: 6.5pt, fill: luma(185), label)))
})

// ------------------------------------------------------------ answer sheet
#let sheet-page(copy, sheet, nsheets, from, to) = page(
  paper: "a4",
  margin: (x: 22mm, top: 24mm, bottom: 24mm),
  background: markers,
  header: none,
  footer: none,
  {
    context {
      let p = here()
      mark("page", 0pt, 0pt, copy: copy.copy, sheet: sheet, w: page.width / 1pt, h: page.height / 1pt)
    }
    grid(
      columns: (1fr, auto),
      column-gutter: 6mm,
      [
        #text(size: 13pt, weight: "bold", exam.title) \
        #if exam.date != none [#exam.date · ]Answer sheet #if nsheets > 1 [#sheet / #nsheets]
        #v(1mm)
        #text(size: 15pt, weight: "bold")[Copy N° #copy.copy]
      ],
      box(qrcode("nalkquiz|" + exam.id + "|" + str(copy.copy) + "|" + str(sheet), width: 19mm)),
    )
    v(3mm)
    if sheet == 1 {
      // the student: name (handwritten, read by a person if need be) and
      // number (bubbles, read by the scanner; the digits written above)
      let digits = exam.digits
      grid(
        columns: (1fr, auto),
        column-gutter: 8mm,
        [
          #text(weight: "bold")[Name, first name]
          #v(1mm)
          #box(width: 100%, height: 11mm, {
            mark("name", 80mm, 11mm)
            rect(width: 100%, height: 100%, stroke: 0.6pt)
          })
          #v(4mm)
          #text(size: 9pt)[
            Fill the boxes *completely* with a black or blue pen, like this:
            #box(width: BOX, height: BOX, baseline: 20%, rect(width: 100%, height: 100%, fill: black, radius: 0.5mm)).
            To change an answer, cover the box with correction fluid or tape.
            Write your student number in the boxes on the right, one digit
            per column, and fill the box of each digit below it.
            Do not write near the black squares in the corners.
          ]
        ],
        [
          #text(weight: "bold")[Student number]
          #v(1mm)
          #grid(
            columns: digits,
            column-gutter: 1.2mm,
            row-gutter: 1.1mm,
            ..range(digits).map(c => box(width: BOX, height: 6mm, {
              mark("idwrite", BOX, 6mm, col: c)
              rect(width: 100%, height: 100%, stroke: 0.6pt)
            })),
            ..range(10).map(v => range(digits).map(c => bubble("id", str(v), col: c, value: v))).flatten(),
          )
        ],
      )
      v(4mm)
      line(length: 100%, stroke: 0.4pt + luma(150))
      v(2mm)
    }
    // the answers: rows of questions, in columns
    let qs = copy.questions.slice(from, to)
    let cols = exam.columns
    let rows = calc.ceil(qs.len() / cols)
    grid(
      columns: (1fr,) * cols,
      ..range(cols).map(c => {
        let mine = qs.slice(calc.min(qs.len(), c * rows), calc.min(qs.len(), (c + 1) * rows))
        stack(spacing: 2.4mm, ..mine.map(q => box({
          box(width: 7mm, align(right, text(weight: "bold", str(q.n))))
          h(2mm)
          for (i, _) in q.answers.enumerate() {
            bubble("answer", letter(i), q: q.n, a: i, id: q.id)
            h(1.4mm)
          }
        })))
      }),
    )
  },
)

#let sheets(copy) = {
  let n = copy.sheet.len()
  for (i, r) in copy.sheet.enumerate() {
    sheet-page(copy, i + 1, n, r.at(0), r.at(1))
  }
}

// --------------------------------------------------------------- subject
#let subject(copy) = page(
  paper: "a4",
  margin: (x: 20mm, y: 22mm),
  header: context {
    set text(size: 8.5pt, fill: luma(90))
    grid(columns: (1fr, auto), exam.title, [Copy N° #copy.copy])
  },
  footer: context {
    set text(size: 8.5pt, fill: luma(90))
    align(center)[Copy N° #copy.copy — page #counter(page).display()]
  },
  {
    counter(page).update(1)
    text(size: 15pt, weight: "bold", exam.title)
    linebreak()
    if exam.date != none [#exam.date · ]
    [Copy N° #copy.copy: answer on the answer sheet of *copy N° #copy.copy*]
    v(2mm)
    if exam.instructions != none {
      block(fill: luma(245), inset: 3mm, radius: 1mm, width: 100%, md(exam.instructions))
    }
    v(3mm)
    for q in copy.questions {
      block(breakable: false, below: 5mm, {
        grid(
          columns: (8mm, 1fr),
          text(weight: "bold", str(q.n) + "."),
          {
            md(q.text)
            if q.multiple { block(above: 1mm, text(size: 9pt, style: "italic")[(several answers may be right)]) }
            v(1mm)
            grid(
              columns: (6mm, 1fr),
              row-gutter: 1.6mm,
              ..q.answers.enumerate().map(((i, a)) => (text(weight: "bold", letter(i)), md(a))).flatten(),
            )
          },
        )
      })
    }
  },
)

// ---------------------------------------------------------------- corrigé
#let corrige = page(paper: "a4", margin: 18mm, {
  text(size: 15pt, weight: "bold")[#exam.title — corrigé]
  v(3mm)
  [== The copies' answers]
  set text(size: 8.5pt)
  let maxn = calc.max(..data.copies.map(c => c.questions.len()))
  table(
    columns: (auto,) + (1fr,) * maxn,
    inset: 2pt,
    align: center,
    table.header([*copy*], ..range(1, maxn + 1).map(n => [*#n*])),
    ..data.copies.map(c => ([#c.copy],) + c.questions.map(q => q.correct.map(letter).join()) + ([],) * (maxn - c.questions.len())).flatten(),
  )
  set text(size: 10pt)
  pagebreak()
  [== The questions]
  for q in data.bank {
    block(breakable: false, below: 5mm, {
      block(below: 1mm, text(size: 8.5pt, fill: luma(90))[#q.id · #q.category · difficulty #q.difficulty])
      md(q.text)
      for (i, a) in q.answers.enumerate() {
        let ok = i in q.correct
        block(above: 1mm, inset: (left: 3mm), [#if ok [*✔*] else [✗] #md(a)#if q.why.at(i) != none [ — #emph(md(q.why.at(i)))]])
      }
      if q.explanation != none { block(inset: (left: 3mm), text(fill: luma(60), md(q.explanation))) }
    })
  }
})

// ---------------------------------------------------------------- parts
#let new-sheet = if exam.duplex { pagebreak(weak: true, to: "odd") } else { pagebreak(weak: true) }
#if part == "subjects" {
  for c in data.copies { new-sheet; subject(c) }
} else if part == "sheets" {
  for c in data.copies { sheets(c) }
} else if part == "print" {
  for c in data.copies { new-sheet; subject(c); new-sheet; sheets(c) }
} else if part == "corrige" {
  corrige
}
