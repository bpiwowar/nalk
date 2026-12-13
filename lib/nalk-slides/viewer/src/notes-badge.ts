// The dev builds (dev server, dev site): a 📝 at the top left of the window
// when the slide has speaker notes (Touying's #speaker-note: the
// `p.nalk-note` of its <aside class="notes">, build.py); a click shows
// them, under it, typeset by Typst: the page of the note
// (`data-svg`: svg/<hash>.svg, `data-w` × `data-h` pt; slides.typ
// speaker-notes-pages), else its text. The production build has no notes:
// no icon. M (the work marks masked, the lecture) hides it, like the work
// marks.
import { t } from "./i18n";
import { fetchPage } from "./svg-pages";

const STYLE = `
#notes-badge { position: fixed; left: 10px; top: 8px; z-index: 3400; display: none;
  font: 600 15px/1.4 system-ui, sans-serif; }
#notes-badge.has { display: block; }
body.todo-masked #notes-badge { display: none; }
#notes-badge > button { padding: 3px 10px; border: 0; border-radius: 14px; color: #fff;
  background: #2b6c8f; box-shadow: 0 2px 8px rgb(0 0 0 / 0.25); cursor: pointer; font: inherit; }
#notes-badge > div { display: none; margin-top: 6px; max-width: min(36em, 60vw); max-height: 60vh;
  overflow: auto; padding: 8px 12px; border-radius: 6px; background: #fff; color: #222;
  border: 1px solid #2b6c8f; box-shadow: 0 4px 16px rgb(0 0 0 / 0.25); font-weight: 400; font-size: 14px; }
#notes-badge.open > div { display: block; }
#notes-badge > div p { margin: 0.3em 0; }
#notes-badge .nalk-note-svg { max-width: 100%; margin: 0.3em 0; }
#notes-badge .nalk-note-svg > svg { display: block; width: 100%; height: 100%; }
@media print { #notes-badge { display: none !important; } }
`;

let el: HTMLElement | null = null;
function badge(): HTMLElement {
  if (el) return el;
  const style = document.head.appendChild(document.createElement("style"));
  style.textContent = STYLE;
  el = document.body.appendChild(document.createElement("div"));
  el.id = "notes-badge";
  const button = el.appendChild(document.createElement("button"));
  button.textContent = `📝 ${t("notes.badge")}`;
  button.title = t("notes.title");
  button.addEventListener("click", () => el!.classList.toggle("open"));
  el.appendChild(document.createElement("div"));
  return el;
}

/** A note as the panel shows it: its page typeset (1pt = 4/3 px, as Typst's
 *  SVG export at 96 dpi), else (no page, or not fetched) its text. */
function note(p: HTMLElement): Node {
  const text = p.cloneNode(true);
  const hash = p.dataset.svg;
  const w = Number(p.dataset.w);
  const h = Number(p.dataset.h);
  if (!hash || !(w > 0) || !(h > 0)) return text;
  const box = document.createElement("div");
  box.className = "nalk-note-svg";
  box.style.width = `${(w * 4) / 3}px`;
  box.style.aspectRatio = `${w} / ${h}`;
  fetchPage(hash).then(
    (svg) => (box.innerHTML = svg),
    () => box.replaceWith(text),
  );
  return box;
}

/** The icon for `section` (the current slide): shown if it has notes,
 *  closed unless `keepOpen` (a live update of the same slide). */
export function showNotesBadge(section: HTMLElement | null | undefined, keepOpen = false) {
  const notes = section ? [...section.querySelectorAll<HTMLElement>(":scope > aside.notes p.nalk-note")] : [];
  if (!notes.length && !el) return;
  const b = badge();
  b.classList.toggle("has", notes.length > 0);
  if (!keepOpen || !notes.length) b.classList.remove("open");
  b.lastElementChild!.replaceChildren(...notes.map(note));
}
