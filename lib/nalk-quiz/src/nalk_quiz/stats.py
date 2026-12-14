"""What the bank holds, by category and difficulty."""

from __future__ import annotations

from collections import Counter

from .bank import Bank
from .settings import Scale


def counts(bank: Bank) -> dict[tuple[str, int | None], Counter]:
    """(category, difficulty) -> Counter of: all, checked, exam (checked and
    examinable), practice (checked and practised)."""
    out: dict[tuple[str, int | None], Counter] = {}
    for q in bank:
        c = out.setdefault((q.category, q.difficulty), Counter())
        c["all"] += 1
        if q.checked:
            c["checked"] += 1
            if q.examinable:
                c["exam"] += 1
            if q.practice:
                c["practice"] += 1
    return out


def table(bank: Bank, scale: Scale) -> str:
    """A text table: one row per category, one column per difficulty level,
    each cell `exam/all` (checked questions an exam may draw / all)."""
    data = counts(bank)
    levels = list(scale.levels)
    head = ["category"] + [scale.name(lv) for lv in levels] + ["?", "total"]
    rows = []
    for cat in bank.categories:
        row = [cat.id]
        tot = Counter()
        for lv in [*levels, None]:
            c = data.get((cat.id, lv), Counter())
            tot += c
            row.append(f"{c['exam']}/{c['all']}" if c["all"] else "·")
        row.append(f"{tot['exam']}/{tot['all']}")
        rows.append(row)
    widths = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
    fmt = "  ".join(
        f"{{:<{w}}}" if i == 0 else f"{{:>{w}}}" for i, w in enumerate(widths)
    )
    lines = [fmt.format(*head)] + [fmt.format(*r) for r in rows]
    lines.append("(cells: checked questions an exam may draw / all questions)")
    return "\n".join(lines)
