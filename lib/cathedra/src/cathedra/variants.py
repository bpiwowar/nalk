"""The former name of `cathedra.sites` (variants: production / dev), kept for
the code that imports it: `Variant.site(dev)` is the `main` or the `dev`
site, `PRODUCTION` and `DEV` those two, `strip_dev` main's `keep`."""

from __future__ import annotations

from enum import Enum

from .sites import DEV_SITE, MAIN_SITE, Audience, Site, as_site, strip_dev

__all__ = ["Audience", "State", "Variant", "PRODUCTION", "DEV", "strip_dev"]


class State(str, Enum):
    PUBLISHED = "published"
    DEV = "dev"


class Variant(Site):
    """A site (cathedra.sites.Site), by its former name."""

    @staticmethod
    def site(dev: bool = False) -> Site:
        """The `main` site, or with `dev` the `dev` one."""
        return as_site(dev)


PRODUCTION = MAIN_SITE
DEV = DEV_SITE
