# nalk-quiz

Multiple-choice questions for a course, a plugin of [nalk](../README.md):
one bank of questions, a practice page for the students, an editor for the
teacher, and exams with a random copy per student, printed, scanned and
graded.

```bash
nalk quiz check                 # the questions: format, sources, what exams can draw
nalk quiz serve                 # the editor, http://127.0.0.1:8770/
nalk quiz build --out DIR       # the practice page alone (the site build writes it too)
nalk quiz exam sample EXAM      # draw the copies (EXAM/copies.json)
nalk quiz exam build EXAM       # the papers (EXAM/build/)
nalk quiz exam scan EXAM SCAN…  # read the scans, grade (EXAM/scan/)
nalk quiz exam grade EXAM       # grade again, with EXAM/scan/corrections.yaml
```

## The questions

One YAML file per category, in the quiz's directory (`quiz/` by default):

```yaml
category: {id: attention, title: Attention, lecture: lecture-1}
questions:
  - id: attn-scaling            # unique, never changed: progress, copies, scans
    type: single                # single (default) | multiple
    difficulty: 2               # on the course's scale (default 1 to 5)
    question: Why are scores divided by $\sqrt{d_k}$?   # Markdown, $math$
    answers:
      - {text: "Keep the softmax out of saturation", correct: true}
      - {text: "Make the weights sum to 1", why: "the softmax already does"}
    explanation: "..."          # shown once answered, and in the corrigé
    sources:                    # where the course says it
      - slides: transformers-intro:self-attention-model   # a slide's label
      - practical: attention:exercise-2                   # a notebook's anchor
      - ref: doi://10.48550/arXiv.1706.03762              # as #reference
    exam: both                  # both (default) | only (exams only) | never
    checked: false              # reviewed by the teacher (default: false)
    origin: llm                 # llm | teacher (default)
```

The details: `src/nalk_quiz/bank.py`. `checked: false` marks a question
nobody has reviewed yet (one an LLM wrote, say): the students' site leaves it
out (the dev sites show it, flagged), exams do not draw it.

**Sources.** A slide is named by the Typst label of its heading,
`=== Scaled dot-product <attention:scaled-dot-product>` (the module's id, a
colon, a name): `nalk label` adds one to the headings that have none, and
the web deck answers `<deck>/#/<label>`. A practical's section is a cell
with an anchor, `# %% [markdown] anchor="exercise-2"`. `nalk quiz check`
fails on a source that points nowhere.

## The course file

```yaml
quiz:
  root: quiz          # the question files
  url: quiz/          # where the sites serve the practice page
  difficulty: 5       # the scale: n levels, or their names [easy, medium, hard]
  unchecked: dev      # the sites showing unchecked questions: dev, all, none
  tags: [dev]         # as a lecture's: [dev] = on the dev site only
```

All optional (`src/nalk_quiz/settings.py`). A category belongs to the lecture
of its file (`category.lecture`); a lecture may also list them, `quiz:
[attention]`.

## The practice page

`<site>/quiz/index.html`, written by the site build: one HTML file, the
questions inlined (only those for practice: never `exam: only`; the
unchecked ones on dev sites only; what is left out is not in the page).
The students pick lectures, topics, difficulties, and "the ones I have not
tried" or "got wrong"; once answered, the explanation and the sources
(links to the slides). Their progress stays in their browser
(localStorage), with an export / import as a JSON file. KaTeX (from
jsDelivr) typesets the math; without it, the TeX shows.

## The editor

`nalk quiz serve`: the questions with filters (unchecked first), a form,
a preview as the students see it, the problems `check` finds. `⌘↵` marks
the question checked, saves it and opens the next unchecked one. The files
are written back keeping their comments and layout: a change makes a small
diff.

## Exams

An exam is a directory with `exam.yaml` (all keys: `src/nalk_quiz/exam.py`):

```yaml
id: llm-2027-01
title: Large Language Models — final exam
date: 2027-01-15
seed: 2027
roster: students.csv          # column `id` (student numbers), `name`
spares: 10                    # copies: the roster's size + spares (or `copies: n`)
studentId: {digits: 8}
draws:                        # every copy: the same profile
  - {category: attention, difficulty: [1, 2], count: 2}
  - {categories: [quantization, lora], difficulty: 3, count: 1}
scoring: {correct: 1, wrong: -0.25, blank: 0, multiple: exact}
scan: {ticked: 0.40, blank: 0.12}
```

1. `exam sample` draws the copies: each draw deals its questions over the
   copies in turn, so every question is used about as often; a copy never
   has a question twice; questions and answers are shuffled per copy.
   `copies.json` is never drawn again unless `--force`d (the copies may be
   printed).
2. `exam build` writes `build/`: `print.pdf` (each copy's subject, then its
   answer sheet: print this), `subjects.pdf`, `sheets.pdf`, `corrige.pdf`
   (each copy's key, then every question with its answers and
   explanation), `layout.json` (where each box is: the scan reads it).
3. The students write their name and their student number (digits and
   bubbles) and fill the boxes; the answer sheets are scanned (any order,
   any orientation, PDF or images).
4. `exam scan EXAM scans.pdf` reads them, in an environment of its own
   (`scan_sheets.py`, a uv script: OpenCV, zxing-cpp, PyMuPDF): the four
   corner markers straighten the page, the QR code says which copy and
   page it is. Then it grades: `scan/results.csv` (a line per copy:
   student, score), `scan/details.csv`, `scan/annotated/copy-<n>.pdf` (the
   scanned sheet with the right / wrong / missed boxes circled, the score).
5. What it could not decide goes to `scan/review.html`, with the pictures:
   doubtful boxes, unreadable student numbers, numbers not in the roster or
   on two copies, students without a copy, pages missing. Write the fixes in
   `scan/corrections.yaml` (the page gives a start), then `exam grade`.

`build/` and `scan/` hold the students' answers and names: keep them out of
git, as the roster.

Tests: `uv run pytest lib/nalk-quiz/tests` (made-up data only);
`NALK_QUIZ_SCAN=1` adds an end-to-end run (papers built, scans faked by
`tests/make_scans.py`, read and graded).
