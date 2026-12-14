// Slide types and work-in-progress markers, as in slide-app
// (slide-app/src/slide-types.ts and todo-mask.ts).
import { t } from "./i18n";
//
// - M hides the todo and to-check markers (the red / amber frame, the 🚧 note, the structure
//   browser's todo badges) and shows them again. The choice is remembered;
//   `?todo=0` / `?todo=1` in the URL starts masked / marked. In the dev
//   server, M switches to the presentation (lecture) mode: the markers hidden,
//   and the author's notices too (overflow bars, error box, toasts but
//   errors, the build spinner, the slide types in the deck: icons in the
//   bottom-right corner while authoring).
// - A slide type (todo, optional, practical, main) can be left out of the deck:
//   checkboxes in the structure browser (T), or `?show=a,b` / `?hide=a` in the
//   URL, which beat what the browser remembered (per deck). A change reloads.
//   Hidden slides are removed before Reveal starts (and from a live update's
//   new sections), so numbering and navigation skip them, and so do the
//   (sub)sections they leave empty, unless "empty sections" is ticked
//   (`?show=empty`).

export const SLIDE_TYPES: Record<string, { label: string; icon: string; show: boolean }> = {
  // a slide with no other type (title and section pages are never left out)
  main: { label: "main", icon: "📄", show: true },
  todo: { label: "work in progress", icon: "🚧", show: true },
  check: { label: "to check", icon: "👀", show: true },
  optional: { label: "optional", icon: "◇", show: true },
  practical: { label: "practical", icon: "💻", show: true },
  // the slides of the "in detail" appendix (#details)
  details: { label: "in detail", icon: "🔍", show: true },
  // the lists of references and of sources at the end of the deck
  references: { label: "references", icon: "📚", show: true },
};

const MASK_KEY = "typst-slides.todo-masked";
const typesKey = () => "typst-slides.slide-types:" + window.location.pathname;

function read<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    return raw === null ? fallback : JSON.parse(raw);
  } catch {
    return fallback;
  }
}
function write(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* not fatal: the choice just does not survive a reload */
  }
}

// ------------------------------------------------------------- todo mask
let masked = false;

const isDev = () => document.body.dataset.dev === "true";
function applyMask() {
  document.body.classList.toggle("todo-masked", masked);
  document.body.classList.toggle("presenting", masked && isDev());
  showDeckTypes();
}
export function initTodoMask() {
  const v = new URLSearchParams(window.location.search).get("todo");
  masked = v !== null ? /^(0|no|off|false|hidden)$/i.test(v) : read<boolean>(MASK_KEY, false) === true;
  applyMask();
}
export const isTodoMasked = () => masked;
/** Whether the dev server's presentation mode is on (M). */
export const isPresenting = () => masked && isDev();
let introTimer: number | undefined;
export function toggleTodoMask() {
  masked = !masked;
  applyMask();
  write(MASK_KEY, masked);
  if (isDev() && !masked) {
    const el = document.getElementById("deck-types")!;
    el.classList.add("intro");
    window.clearTimeout(introTimer);
    introTimer = window.setTimeout(() => el.classList.remove("intro"), 2500);
  }
  return masked;
}

// ------------------------------------- authoring mode: the deck's types
const PRESENT_STYLE = `
body.presenting .reveal .slides section > .page > .overflow-bar,
body.presenting #typst-errors,
body.presenting #toasts .toast:not(.error),
body.presenting #deck-types,
body.presenting #deck-building { display: none; }
#deck-types { position: fixed; right: 10px; bottom: 8px; z-index: 3400; display: none; gap: 6px;
  padding: 2px 8px; border-radius: 6px; background: rgb(20 20 30 / 0.55); color: #fff;
  font: 14px/1.5 system-ui, sans-serif; opacity: 0.55; cursor: pointer;
  transition: opacity 0.4s, font-size 0.4s, padding 0.4s, gap 0.4s; }
#deck-types:hover { opacity: 1; }
/* back to authoring: big for a moment, so that it is seen */
#deck-types.intro { font-size: 44px; gap: 14px; padding: 6px 18px; opacity: 1; }
#deck-types .off { opacity: 0.45; text-decoration: line-through; }
/* the current slide's types: framed */
#deck-types span { padding: 0 3px; border: 1.5px solid transparent; border-radius: 5px; }
#deck-types span.cur { border-color: #fff; background: rgb(255 255 255 / 0.15); }
#deck-types span.why { cursor: help; }
/* dev server: alt-click on the todo / to-check icon changes the work state */
body.alt-down #deck-types span.work { cursor: pointer; }
body[data-dev="true"]:not(.presenting) #deck-types:not(:empty) { display: flex; }
@media print { #deck-types { display: none !important; } }
`;
const typeName = (type: string) => {
  const s = t("type." + type);
  return s === "type." + type ? SLIDE_TYPES[type]?.label ?? type : s;
};

/** Authoring mode (dev server): the slide types of the deck as icons in
 *  the bottom-right corner, those left out struck through, those of the
 *  current slide framed; `types`, every
 *  type of the deck (from the outline: hidden slides are no longer in the
 *  DOM). Called again on a live update. */
let deckTypes: string[] = [];
let currentSection: HTMLElement | null = null;
let onDeckTypesClick: (() => void) | null = null;
/** What a click on the icons does (main.tsx: the types dialog). */
export function setDeckTypesClick(fn: () => void) {
  onDeckTypesClick = fn;
}
export function showDeckTypes(types?: string[]) {
  if (types) deckTypes = types;
  if (!isDev()) return;
  let el = document.getElementById("deck-types");
  if (!el) {
    const style = document.createElement("style");
    style.textContent = PRESENT_STYLE;
    document.head.append(style);
    el = document.body.appendChild(document.createElement("div"));
    el.id = "deck-types";
    el.onclick = () => onDeckTypesClick?.();
  }
  // in SLIDE_TYPES' order
  const shown = Object.keys(SLIDE_TYPES).filter((x) => deckTypes.includes(x));
  const section = currentSection;
  const current =
    !section || section.dataset.level !== undefined
      ? []
      : typesOf({ kind: "slide", types: (section.dataset.types ?? "").split(" ").filter(Boolean) });
  el.replaceChildren(
    ...shown.map((x) => {
      const span = document.createElement("span");
      span.textContent = SLIDE_TYPES[x].icon;
      const classes = isShown(x) ? [] : ["off"];
      const title = [`${typeName(x)}: ${t(isShown(x) ? "present.in" : "present.out")}`];
      if (current.includes(x) && section) {
        classes.push("cur");
        // hover: why the slide has the type (a note, a reference not in the .bib)
        const why = whyOf(Number(section.dataset.g)).filter((w) => w.type === x && w.text);
        if (why.length) {
          title.push(...new Set(why.map((w) => w.text)));
          classes.push("why");
        }
        // the work state (#todo / #to-check): alt-click to change it
        // (onWorkClick read at click time: the first slide is shown before
        // main.tsx sets it)
        if (x === "todo" || x === "check") {
          const g = Number(section.dataset.g);
          classes.push("work");
          title.push(t("work.altClick"));
          span.onclick = (e) => {
            if (!e.altKey) return;
            e.preventDefault();
            e.stopPropagation();
            onWorkClick?.(g);
          };
        }
      }
      span.className = classes.join(" ");
      span.title = title.join("\n");
      return span;
    }),
  );
  el.title = t("present.title");
}

// ---------------------------------------------------------- slide types
let overrides: Record<string, boolean> = {};

function fromUrl() {
  const params = new URLSearchParams(window.location.search);
  const out: Record<string, boolean> = {};
  for (const [param, shown] of [["show", true], ["hide", false]] as const)
    for (const value of params.getAll(param))
      for (const name of value.split(",").map((s) => s.trim()).filter(Boolean)) out[name] = shown;
  return out;
}

export function initSlideTypes() {
  overrides = { ...read<Record<string, boolean>>(typesKey(), {}), ...fromUrl() };
}
// options stored with the types: "empty" keeps the sections whose slides are
// all left out (off by default: they go too)
const OPTION_DEFAULTS: Record<string, boolean> = { empty: false };
const byDefault = (type: string) => SLIDE_TYPES[type]?.show ?? OPTION_DEFAULTS[type] ?? true;
export const isShown = (type: string) => overrides[type] ?? byDefault(type);
/** Whether the sections left empty by the hidden types go too. */
export const dropEmpty = () => !isShown("empty");
/** A slide's types, "main" when it has none (title and section pages: none). */
export const typesOf = (n: { kind: string; types: string[] }) =>
  n.kind === "slide" && n.types.length === 0 ? ["main"] : n.types;
export const hiddenTypes = () => Object.keys(SLIDE_TYPES).filter((t) => !isShown(t));

/** Remove the leaf slides of hidden types under `root`, the (sub)sections
 *  they leave empty (unless kept), and the stacks left empty; returns the removed g. */
export function removeHidden(root: ParentNode): Set<number> {
  const removed = new Set<number>();
  // the section / subsection pages open at each leaf, with their slide counts
  const open: { el: HTMLElement; level: number; total: number; kept: number }[] = [];
  const headings: typeof open = [];
  root.querySelectorAll<HTMLElement>("section[data-g]").forEach((el) => {
    const level = el.dataset.level;
    if (level !== undefined) {
      const lv = Number(level);
      while (open.length && open[open.length - 1].level >= lv) open.pop();
      if (lv > 0) {
        const h = { el, level: lv, total: 0, kept: 0 };
        open.push(h);
        headings.push(h);
      }
      return;
    }
    const hidden = (el.dataset.types ?? "").split(" ").some((t) => t && !isShown(t));
    for (const h of open) {
      h.total++;
      if (!hidden) h.kept++;
    }
    if (hidden) {
      removed.add(Number(el.dataset.g));
      el.remove();
    }
  });
  if (dropEmpty())
    for (const h of headings)
      if (h.total > 0 && h.kept === 0) {
        removed.add(Number(h.el.dataset.g));
        h.el.remove();
      }
  root.querySelectorAll<HTMLElement>("section:not([data-g])").forEach((stack) => {
    if (!stack.querySelector("section[data-g]")) stack.remove();
  });
  return removed;
}

/** Show or hide types, remember it for this deck, and reload (on the same hash). */
export function applyShown(choice: Record<string, boolean>) {
  const stored = { ...read<Record<string, boolean>>(typesKey(), {}), ...fromUrl(), ...choice };
  for (const [t, v] of Object.entries(stored)) if (byDefault(t) === v) delete stored[t];
  write(typesKey(), stored);
  const url = new URL(window.location.href);
  url.searchParams.delete("show");
  url.searchParams.delete("hide");
  if (url.toString() === window.location.href) window.location.reload();
  else window.location.replace(url.toString());
}

// ----------------------------------------------------------------- toast
let flashTimer: number | undefined;
export function flash(message: string) {
  let el = document.getElementById("flash");
  if (!el) {
    el = document.body.appendChild(document.createElement("div"));
    el.id = "flash";
  }
  el.textContent = message;
  el.classList.add("on");
  window.clearTimeout(flashTimer);
  flashTimer = window.setTimeout(() => el!.classList.remove("on"), 1600);
}

let whyOf: (g: number) => { type: string; text: string }[] = () => [];
/** Where the reasons of a slide's types come from (main.tsx: the outline). */
export function setWhyLookup(fn: (g: number) => { type: string; text: string }[]) {
  whyOf = fn;
}

let onWorkClick: ((g: number) => void) | null = null;
/** What an alt-click on the todo / to-check badge does (main.tsx: the
 *  work-state dialog, extras.tsx). */
export function setWorkClick(fn: (g: number) => void) {
  onWorkClick = fn;
  // the pointer cursor only while alt is down: a plain click does nothing
  const alt = (e: KeyboardEvent) => document.body.classList.toggle("alt-down", e.altKey);
  window.addEventListener("keydown", alt);
  window.addEventListener("keyup", alt);
  window.addEventListener("blur", () => document.body.classList.remove("alt-down"));
}

/** Authoring mode (dev server): frame the types of the current slide in the
 *  deck's icons (title and section pages: none). */
export function showSlideType(section: HTMLElement | null | undefined) {
  currentSection = section ?? null;
  showDeckTypes();
}
