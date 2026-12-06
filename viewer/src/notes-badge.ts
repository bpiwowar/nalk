// The dev builds (dev server, dev site): a 📝 at the top left of the window
// when the slide has speaker notes (Touying's #speaker-note: the
// `p.cathedra-note` of its <aside class="notes">, build.py); a click shows
// them, under it. The production build has no notes: no icon. M (the
// work marks masked, the lecture) hides it, like the work marks.
import { t } from "./i18n";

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

/** The icon for `section` (the current slide): shown if it has notes, closed. */
export function showNotesBadge(section: HTMLElement | null | undefined) {
  const notes = section ? [...section.querySelectorAll<HTMLElement>(":scope > aside.notes p.cathedra-note")] : [];
  if (!notes.length && !el) return;
  const b = badge();
  b.classList.toggle("has", notes.length > 0);
  b.classList.remove("open");
  b.lastElementChild!.replaceChildren(...notes.map((p) => p.cloneNode(true)));
}
