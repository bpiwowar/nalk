# Slide times, targets and the speaker view

- **`#timing`**: how long each slide needs, measured while presenting and
  kept in the sources. It is what a presentation's time adds up from (and
  the data a better estimate could learn from).
- **`#target`**: how long you want to spend on a part.
- **The speaker view**: says whether you are late against the targets, using
  the timings to know how much of each part is done.

## Recording (ctrl-alt-T)

When a deck is served by nalk (`make serve`, `make serve-course` /
`serve-dev`, `make dev`), **ctrl-alt-T** (⌃⌥T on macOS) turns recording on or
off. So does the speaker view's **Record time** button. The chord is far from
the viewer's own keys on purpose, and it is listed in Reveal's **?**.
Recording is off by default, and the state survives reloads of the tab.

While recording, a small dim clock shows in the bottom-right corner. You can
see it on the laptop screen, but it is hardly noticeable on the projector.
Nothing else changes. A deck opened as files or from a static site (the
deployed one) has no recording: the chord does nothing there.

The viewer sends the server what is on screen:

- **show**: a slide is shown;
- **tick**: it still is, every 15 s;
- **stop**: recording is turned off, the tab is hidden, or the page is closed.

The server appends each event to **`timings.jsonl`** in the course
directory, with the time and what identifies the slide at that moment: its
file, the line and text of its heading, its title and its id. The log is
written under a lock, because each deck of `serve-course` has its own
server process. Applying moves what it wrote to **`timings.applied.jsonl`**,
so the log holds only what is still to apply. Keep both out of git
(gitignore them): what is kept is what `make timing-apply` writes into the
slides.

## Writing the times into the slides

```bash
make timings                       # days recorded, per deck (applied or not)
make timing-apply                  # write them all
make timing-apply DECKS=lecture-2 DATE=2026-12-03 DRY=1   # one deck, one day, only say
```

The live index page (`serve-course`) shows the same thing: under each
lecture, the days recorded (✓ once they are in the slides), and a **write
timings** button.

Applying turns the log into durations:

- a `show` lasts until the next `show` or `stop`, or else until its last
  `tick`;
- a silence of more than a minute ends it;
- under 3 s it is paging through and is dropped.

A slide shown several times adds up. The total per deck, day and slide is
written after the slide's heading:

```typst
=== Attention
#timing("2025-12-04", "3m10s")
#timing("2026-12-03", "4m30s")
```

There is one call per day the lecture was given, sorted by date, so the
years add up.

Once written, a page load's records (a session) move from the log to
`timings.applied.jsonl`. A session stays in the log if one of its slides
could not be placed or it may still be recording (less than a minute old).
Only the days with records left in the log are written. A day's value is
computed from both files and replaces the one in the slides. So applying
again changes nothing, and a lecture recorded in several goes adds up.
`DATE=<day>` writes that day again even with nothing new, for instance
after moving slides around.

Each recorded slide is found again in the current sources, in this order:

1. the same heading line in the same file, nearest to where it was;
2. the same title in the same file;
3. the same id.

Edits made since the lecture are fine as long as one of these still matches.
A slide that cannot be found is reported (`NOT written`) and its session
stays in the log. If it is gone for good (deleted), `make timing-apply
DROP=1` archives the session anyway: its time is not written anywhere. Apply soon after the lecture, before reworking the slides. Time spent
on title and section pages is reported but not written.

`#timing(date, duration)` is metadata only: it never shows in the deck.

## What a slide needs

A slide needs its latest `#timing`. Without one, it needs the estimate:
the deck's time per slide (its `timePerSlide` in the course file's
`slides:` entry, else the `slides:` block's, 2 min by default), or 0 for the slide types that are not timed: `practical`,
`details` (the in-detail appendix) and `references` (the lists of
references and of sources at the end of the deck). Title and section pages
are not slides and never count. This is `outline.slide_time`, the one place
a better estimate would go.

A deck, section or sub-section needs the sum of its slides:

- `make outline` shows these sums, with ⏱N for the slides measured, and ⏱
  per slide with `--slides`;
- the index page shows them too, when it shows times.

## Targets (#target)

`#target` says how much time you want to spend on a part. It goes right
after the part's heading. For the whole deck, it goes at the top, before
`#show:`, like the deck's `#synopsis`. Otherwise the schedule's `target` is
used.

```typst
#target("1h30m")          // the deck (top of the file)
#show: course-theme.with(…)
…
= Attention
#target("25m")
== Self-attention
#target("10m")
```

The budgets are shared down to the slides, level by level:

- a part with a `#target` gets it;
- the others share what is left, in proportion to what their slides need.

So within a part, the slides' times say how far through it you are. They
don't say how long it lasts.

When the parts' targets don't fit their parent's budget, there is a
**warning**, in the build log and in `make outline`. This happens when they
add up to more than the parent's budget. It also happens when the parent has
nothing else to give the rest to and they add up to less. The parent's budget
is then used, shared in proportion between all its parts.

A part without a target, under no budget, takes its parts' targets, else
what its slides need. `make outline` compares each target with what its
slides need (🎯 … over / under).

## Speaker view (S)

**S** opens Reveal's speaker view in a new window, on every build including
the static site. It shows:

- the current and the next slide;
- the clock and the elapsed time (click to reset);
- a panel, **late or not**. It has one row for the talk and one for each
  section and sub-section around the current slide. Each row shows the time
  spent, the budget, and *late*, *ahead* or *on time* (within 30 s):

  ```
  late = time spent − (plan of the slides already covered
                       + min(time on this slide, its plan))
  ```

  The talk's time spent is the speaker view's timer. A part's time spent is
  the time it was on screen since the speaker view was opened (a reset of
  the timer resets them too). Title and section pages have no plan: time
  spent on them counts as late;
- the **notes**: Touying's `#speaker-note[…]` of the slide, then its measured
  times (or its estimate).

```typst
=== Attention
#speaker-note[Start from the dictionary lookup analogy.]
```

Its **● Record time** button turns recording on or off, like ctrl-alt-T. The
button is shown only when a nalk server serves the deck, and reads
**■ Stop recording** while on. The chord also works from the speaker window.

The previews in the speaker view never record and do not live-reload: the
main window drives them. While the main window records, they show the clock,
larger and red.
