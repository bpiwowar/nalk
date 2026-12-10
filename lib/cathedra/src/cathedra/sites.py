"""Sites: what the course publishes, where, and for whom.

A course has any number of named sites (`sites:` in `course.yaml`), each
saying what it includes and how it differs from the others::

    sites:
      main:                               # what students see
        url: https://example.org/course/
        deploy: host:public_html/course
        include: {exclude-tags: [dev]}
      dev:
        include: all
      ta:                                 # teaching assistants
        include: all
        audience: teacher
        solutions: all
      preview:
        include: {lectures: [lecture-1], tags: [fc]}

Without a `sites:` block (or for the names it leaves out) there are two:
`main` (`include: {exclude-tags: [dev]}`) and `dev` (`include: all`):
the production and the development site.

**Tags**: any entry of the course file (a lecture, a practical, any list
entry the templates see, in `pages.data` files too) may have `tags: [...]`
(or a single tag as a string); `dev: true` is short for the tag `dev`.

**The rule** (`include`): `all`, or a mapping combining

- `tags`: the lectures / practicals having any of these tags;
- `lectures`: these lectures (by id), with the practicals they introduce;
- `exclude-tags`: never an entry having any of these tags (wins).

Without `tags` nor `lectures`, everything not excluded is in. A practical
follows its lecture, unless its own tags decide (one of `exclude-tags`: out;
one of `tags`: in). Other list entries (in the course file's other keys, in
`pages.data`) are left out only by their tags: one in `exclude-tags`, or tags
none of which a `tags` selection names; an entry without tags stays. A site
without `include` leaves the `dev` entries out (the `dev` site: includes
everything).

**Other keys**: `url` (the public URL), `deploy` (rsync's destination),
`audience` (`student`, the default, or `teacher`: the teacher's versions of
the resources, e.g. the notes in the decks, the teacher notebooks),
`solutions` (`course`: as the course and each practical say, the default;
`all`; `none`), `dev` (whether it is a development site: the decks' work
notes and the outline's times; default: whether it includes the `dev`
entries); any other key is for the templates (`site.<key>`) and replaces the
course's top-level key of the same name where one is read (`lang`, `index`
— merged, the site's words winning —, `timing`, `timePerSlide`).

**Dates**: a practical's `solution:` (or the course's `practicals: {solution:
...}`) may be a date (`2027-01-15`): released when the build's date is that
day or later. The build's date is today, or `$CATHEDRA_TODAY` (YYYY-MM-DD),
or the `--today` of a command (`Site.today`).
"""

from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any, Mapping

#: the environment variable fixing the build's date (YYYY-MM-DD)
TODAY_ENV = "CATHEDRA_TODAY"
#: the tag `dev: true` stands for
DEV_TAG = "dev"
#: the site of a build without a name (`--site`), and the dev one (`--dev`)
MAIN, DEV = "main", "dev"
#: the keys of a site the core reads (the others go to the templates)
RESERVED = ("include", "audience", "solutions", "dev")


class Audience(str, Enum):
    STUDENT = "student"
    TEACHER = "teacher"


class Solutions(str, Enum):
    COURSE = "course"  # as the course and each practical say
    ALL = "all"
    NONE = "none"


class SiteError(ValueError):
    """A `sites:` block that does not make sense."""


# ------------------------------------------------------------------- tags
def tags_of(entry: Any) -> frozenset[str]:
    """An entry's tags: its `tags` (a list, or one string), and `dev` when it
    says `dev: true`. Not a mapping: none."""
    if not isinstance(entry, dict):
        return frozenset()
    raw = entry.get("tags")
    if raw is None:
        tags: set[str] = set()
    elif isinstance(raw, (list, tuple, set, frozenset)):
        tags = {str(t) for t in raw}
    else:
        tags = {str(raw)}
    if entry.get("dev"):
        tags.add(DEV_TAG)
    return frozenset(tags)


def _names(value: Any, what: str) -> frozenset[str]:
    if value is None:
        return frozenset()
    if isinstance(value, (str, int)):
        return frozenset({str(value)})
    if isinstance(value, (list, tuple)):
        return frozenset(str(v) for v in value)
    raise SiteError(f"{what}: a name or a list of names, not {value!r}")


# ------------------------------------------------------------------- rules
@dataclass(frozen=True)
class Rule:
    """What a site includes (see the module's docstring)."""

    all: bool = False
    tags: frozenset[str] = frozenset()
    exclude_tags: frozenset[str] = frozenset()
    lectures: frozenset[str] = frozenset()

    @classmethod
    def parse(cls, value: Any, what: str = "include") -> "Rule":
        if value == "all" or value is True:
            return cls(all=True)
        if not isinstance(value, dict):
            raise SiteError(f"{what}: `all` or a mapping, not {value!r}")
        unknown = set(value) - {"tags", "exclude-tags", "lectures"}
        if unknown:
            raise SiteError(
                f"{what}: unknown key(s) {', '.join(sorted(unknown))} "
                "(tags, exclude-tags, lectures)"
            )
        return cls(
            tags=_names(value.get("tags"), f"{what}.tags"),
            exclude_tags=_names(value.get("exclude-tags"), f"{what}.exclude-tags"),
            lectures=_names(value.get("lectures"), f"{what}.lectures"),
        )

    @property
    def selects(self) -> bool:
        """Whether it names what it includes (`tags`, `lectures`)."""
        return bool(self.tags or self.lectures)

    def lecture(self, tags: frozenset[str], id: str | None) -> bool:
        if self.all:
            return True
        if tags & self.exclude_tags:
            return False
        if not self.selects:
            return True
        return bool(tags & self.tags) or (id is not None and str(id) in self.lectures)

    def practical(self, tags: frozenset[str], lecture: bool) -> bool:
        """A practical with these (own) tags, its lecture included or not."""
        if self.all:
            return True
        if tags & self.exclude_tags:
            return False
        if tags & self.tags:
            return True
        return lecture

    def entry(self, tags: frozenset[str]) -> bool:
        """Any other list entry: out by its tags only."""
        if self.all:
            return True
        if tags & self.exclude_tags:
            return False
        return not (tags and self.tags and not tags & self.tags)

    def describe(self) -> str:
        if self.all:
            return "all"
        sel = []
        if self.lectures:
            sel.append("lectures " + ", ".join(sorted(self.lectures)))
        if self.tags:
            sel.append("tags " + ", ".join(sorted(self.tags)))
        out = " + ".join(sel) or "everything"
        if self.exclude_tags:
            out += " except tags " + ", ".join(sorted(self.exclude_tags))
        return out


RULE_MAIN = Rule(exclude_tags=frozenset({DEV_TAG}))
RULE_ALL = Rule(all=True)


# ------------------------------------------------------------------- dates
def parse_date(value: Any) -> _dt.date | None:
    """A date (YAML's, or an ISO string `YYYY-MM-DD`), else None."""
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, str):
        try:
            return _dt.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def today_from_env() -> _dt.date:
    """$CATHEDRA_TODAY (YYYY-MM-DD) when set, else today."""
    env = os.environ.get(TODAY_ENV, "").strip()
    if env:
        d = parse_date(env)
        if d is None:
            raise SiteError(f"${TODAY_ENV}: not a date (YYYY-MM-DD): {env!r}")
        return d
    return _dt.date.today()


def released(value: Any, today: _dt.date) -> bool:
    """A `solution:` value: a boolean, or a date (released from that day)."""
    d = parse_date(value)
    if d is not None:
        return today >= d
    if isinstance(value, str):
        return value.strip().lower() in ("yes", "y", "true", "on", "1")
    return bool(value)


# ------------------------------------------------------------------- sites
@dataclass(frozen=True)
class Site:
    """A site of the course: its name, what it includes, for whom."""

    name: str = MAIN
    rule: Rule = RULE_MAIN
    audience: Audience = Audience.STUDENT
    solutions: Solutions = Solutions.COURSE
    #: the site's other keys (url, deploy, the templates' ones)
    options: Mapping[str, Any] = field(default_factory=dict, compare=False, hash=False)
    #: the build's date (None: $CATHEDRA_TODAY, else today)
    today: _dt.date | None = None
    #: `dev:` as the site says it (None: whether it includes the dev entries)
    dev_flag: bool | None = None

    # ------------------------------------------------------------ building
    @classmethod
    def default(cls, name: str = MAIN) -> "Site":
        """`main` (no dev entry) or `dev` (everything); another name: like
        main."""
        return cls(name=name, rule=RULE_ALL if name == DEV else RULE_MAIN)

    @classmethod
    def parse(cls, name: str, conf: Any) -> "Site":
        """A site from its `sites:` entry (None: the defaults)."""
        if conf is None:
            conf = {}
        if not isinstance(conf, dict):
            raise SiteError(f"sites.{name}: a mapping, not {conf!r}")
        base = cls.default(name)
        rule = (
            Rule.parse(conf["include"], f"sites.{name}.include")
            if "include" in conf
            else base.rule
        )
        try:
            audience = Audience(str(conf.get("audience", "student")))
        except ValueError:
            raise SiteError(
                f"sites.{name}.audience: student or teacher, not {conf['audience']!r}"
            ) from None
        try:
            solutions = Solutions(str(conf.get("solutions", "course")))
        except ValueError:
            raise SiteError(
                f"sites.{name}.solutions: course, all or none, "
                f"not {conf['solutions']!r}"
            ) from None
        dev = conf.get("dev")
        return cls(
            name=name,
            rule=rule,
            audience=audience,
            solutions=solutions,
            options={k: v for k, v in conf.items() if k not in RESERVED},
            dev_flag=None if dev is None else bool(dev),
        )

    def on(self, today: _dt.date | str | None) -> "Site":
        """The same site, built on `today` (None: unchanged)."""
        if today is None:
            return self
        d = parse_date(today)
        if d is None:
            raise SiteError(f"not a date (YYYY-MM-DD): {today!r}")
        return replace(self, today=d)

    # ---------------------------------------------------------- properties
    @property
    def date(self) -> _dt.date:
        """The build's date: `today`, else $CATHEDRA_TODAY, else today."""
        return self.today or today_from_env()

    @property
    def dev(self) -> bool:
        """A development site: its `dev:`, else whether it includes the
        entries tagged `dev`."""
        if self.dev_flag is not None:
            return self.dev_flag
        return self.rule.all or (
            DEV_TAG not in self.rule.exclude_tags
            and (not self.rule.selects or DEV_TAG in self.rule.tags)
        )

    @property
    def teacher(self) -> bool:
        return self.audience is Audience.TEACHER

    @property
    def notes(self) -> bool:
        """Whether the decks show the teacher's notes (#todo / #to-check,
        speaker notes): a teacher's site, or a development one."""
        return self.teacher or self.dev

    @property
    def url(self) -> str:
        return str(self.options.get("url") or "")

    @property
    def deploy(self) -> str:
        return str(self.options.get("deploy") or "")

    def setting(self, data: Mapping, key: str, default: Any = None) -> Any:
        """A top-level key as this site sees it: the site's, else the
        course's (`data`), else `default`."""
        if key in self.options:
            return self.options[key]
        return data.get(key, default)

    def get(self, key: str) -> Any:
        """A key of the site, as `cathedra sites --get` prints it."""
        return {
            "name": self.name,
            "include": self.rule.describe(),
            "audience": self.audience.value,
            "solutions": self.solutions.value,
            "dev": self.dev,
        }.get(key, self.options.get(key))

    # ---------------------------------------------------------- inclusion
    def includes_lecture(self, lecture: Any) -> bool:
        """A lecture (`course.Lecture`, or its entry: a mapping)."""
        if isinstance(lecture, dict):
            return self.rule.lecture(tags_of(lecture), lecture.get("id"))
        return self.rule.lecture(lecture.tags, lecture.id)

    def includes_practical(self, practical: Any, lecture: Any = None) -> bool:
        """A practical (`course.PracticalRef`, or its entry with the entry of
        its lecture)."""
        if hasattr(practical, "own_tags"):
            lec = practical.lecture
            return self.rule.practical(
                practical.own_tags, lec is None or self.includes_lecture(lec)
            )
        return self.rule.practical(
            tags_of(practical), lecture is None or self.includes_lecture(lecture)
        )

    def includes(self, entry: Any) -> bool:
        """Whether an entry is in this site: a lecture, a practical (the
        course's objects), a lecture's entry (a mapping), or a bool (a
        `dev` flag, as before)."""
        if isinstance(entry, bool) or entry is None:
            return self.rule.entry(frozenset({DEV_TAG} if entry else ()))
        if hasattr(entry, "own_tags"):
            return self.includes_practical(entry)
        return self.includes_lecture(entry)

    # ------------------------------------------------------------- data
    def keep(self, x: Any) -> Any:
        """`x` as this site sees it: without the list entries its rule leaves
        out (by their tags, at any depth)."""
        if self.rule.all:
            return x
        if isinstance(x, list):
            return [self.keep(i) for i in x if self.rule.entry(tags_of(i))]
        if isinstance(x, dict):
            return {k: self.keep(v) for k, v in x.items()}
        return x

    def keep_lecture(self, lecture: dict) -> dict:
        """A lecture's entry as this site sees it: its practicals by the
        practicals' rule, the rest as `keep`."""
        if self.rule.all or not isinstance(lecture, dict):
            return lecture
        out = {}
        for k, v in lecture.items():
            if k == "practicals" and isinstance(v, list):
                lec = self.includes_lecture(lecture)
                out[k] = [
                    self.keep(p) for p in v if self.rule.practical(tags_of(p), lec)
                ]
            else:
                out[k] = self.keep(v)
        return out

    def keep_course(self, data: dict) -> dict:
        """The course file as this site sees it: its lectures by the rule
        (`keep_lecture`), the rest as `keep`."""
        if self.rule.all or not isinstance(data, dict):
            return data
        out = {}
        for k, v in data.items():
            if k == "lectures" and isinstance(v, list):
                out[k] = [
                    self.keep_lecture(lec) if isinstance(lec, dict) else lec
                    for lec in v
                    if not isinstance(lec, dict) or self.includes_lecture(lec)
                ]
            else:
                out[k] = self.keep(v)
        return out

    # ---------------------------------------------------------- solutions
    def releases(self, value: Any) -> bool:
        """Whether a `solution:` value (as the course or a practical says)
        hands the solution out in this site."""
        if self.solutions is Solutions.ALL:
            return True
        if self.solutions is Solutions.NONE:
            return False
        return released(value, self.date)

    def describe(self) -> str:
        parts = [f"include: {self.rule.describe()}"]
        if self.teacher:
            parts.append("audience: teacher")
        if self.solutions is not Solutions.COURSE:
            parts.append(f"solutions: {self.solutions.value}")
        if self.dev_flag is not None:
            parts.append(f"dev: {str(self.dev).lower()}")
        return "; ".join(parts)


#: the default sites (no `sites:` block)
MAIN_SITE = Site.default(MAIN)
DEV_SITE = Site.default(DEV)


def parse_sites(block: Any) -> dict[str, Site]:
    """The sites of a `sites:` block, with `main` and `dev` (the defaults,
    unless it gives them), in its order after those two."""
    if block is None:
        block = {}
    if not isinstance(block, dict):
        raise SiteError(f"sites: a mapping of names, not {block!r}")
    out = {MAIN: MAIN_SITE, DEV: DEV_SITE}
    for name, conf in block.items():
        out[str(name)] = Site.parse(str(name), conf)
    return out


def as_site(x: "Site | bool | None") -> Site:
    """A site, or a `dev` flag (as before: True the dev site, else main)."""
    if isinstance(x, Site):
        return x
    return DEV_SITE if x else MAIN_SITE


def strip_dev(x: Any) -> Any:
    """`x` without the list entries marked `dev: true` (or tagged `dev`), at
    any depth (main's `keep`)."""
    return MAIN_SITE.keep(x)
