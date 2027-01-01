"""What a run is asked to do: `run.toml`, read and checked, and what its
cells and archives are called."""
import hashlib
import os
import re
import tomllib
from collections import namedtuple
from dataclasses import dataclass

ORES = ("raw", "benef")
SEARCHES = ("off", "on")
PURPOSES = ("results", "timing")
COMPARISONS = ("paired", "identical")
REQUIRED = ("description", "commit", "destinations", "cells", "purpose")
SOLAR_SYSTEM = "solar_system"       # every place in space at once
OPTIONAL = {"label": "", "compare_with": "", "compare": "paired", "workers": 12,
            "first_time": []}
# Part of a file name: never a separator, a space, or a name of dots alone.
_NAME_PART = re.compile(r"(?!\.+$)[A-Za-z0-9._-]+")

Cell = namedtuple("Cell", "destination ore search")


class SettingsError(Exception):
    """`run.toml` does not say what to run; every reason, one to a line."""


@dataclass(frozen=True)
class Settings:
    """One run, as asked for."""

    name: str
    description: str
    commit: str
    destinations: tuple
    cells: tuple
    purpose: str
    label: str
    compare_with: str
    compare: str
    workers: int
    digest: str         # sha256 of the file these were read from
    first_time: tuple = ()      # destinations `compare_with` has no archive of

    def queue(self):
        """Every cell: destinations in the order written, each with its cells, and the
        solar system last, because it is made from the others."""
        cells = [Cell(d, *pair.split("/")) for d in self.destinations for pair in self.cells]
        return sorted(cells, key=lambda cell: cell.destination == SOLAR_SYSTEM)

    def compares(self, cell):
        """Whether this cell has an older result to be compared with."""
        return bool(self.compare_with) and cell.destination not in self.first_time

    def made_from(self, cell, priced):
        """The cells of this run that a solar system cell takes its asteroids from, or [].

        It flies every asteroid to each hub and keeps the best, so where the run has a
        cell for each of them, flying them again would only give the same rows.  `priced`
        is every destination with prices; the hubs are the ones in space."""
        hubs = set(priced) - {SOLAR_SYSTEM, "earth_surface"}
        if cell.destination != SOLAR_SYSTEM or not hubs <= set(self.destinations):
            return []
        return [cell._replace(destination=d) for d in self.destinations if d in hubs]


def _list_problems(key, value, good, wanted):
    """What is wrong with a list setting."""
    if not (isinstance(value, list) and value
            and all(isinstance(v, str) for v in value)):
        return ["%s must be a list of at least one name" % key]
    out = ["%s: %r is not %s" % (key, v, wanted) for v in value if not good(v)]
    return out + ["%s: %r is there twice" % (key, v)
                  for v in sorted(set(value)) if value.count(v) > 1]


def _problems(got):
    """Everything wrong with the parsed file."""
    out = ["%s is missing" % k for k in REQUIRED if k not in got]
    out += ["%s is not a setting" % k for k in got
            if k not in REQUIRED and k not in OPTIONAL]
    pairs = ["%s/%s" % (o, s) for o in ORES for s in SEARCHES]
    checks = {
        "description": lambda v: [] if isinstance(v, str) and v.strip() else
        ["description must say what the run is for"],
        "commit": lambda v: [] if isinstance(v, str)
        and re.fullmatch(r"[0-9a-f]{7,40}", v) else
        ["commit: %r is not a commit's 7 to 40 hex digits" % (v,)],
        "destinations": lambda v: _list_problems(
            "destinations", v, lambda d: re.fullmatch(r"[a-z][a-z0-9_]*", d),
            "a destination's name"),
        "cells": lambda v: _list_problems(
            "cells", v, lambda c: c in pairs, "one of " + ", ".join(pairs)),
        "purpose": lambda v: [] if v in PURPOSES else
        ["purpose: %r is not one of %s" % (v, ", ".join(PURPOSES))],
        "compare": lambda v: [] if v in COMPARISONS else
        ["compare: %r is not one of %s" % (v, ", ".join(COMPARISONS))],
        "workers": lambda v: [] if type(v) is int and v > 0 else
        ["workers: %r is not a whole number above 0" % (v,)],
        "first_time": lambda v: _list_problems(
            "first_time", v, lambda d: d in (got.get("destinations") or ()),
            "one of this run's destinations") + (
                [] if got.get("compare_with") else
                ["first_time is for a run with compare_with"]),
    }
    for key in ("label", "compare_with"):
        checks[key] = lambda v, key=key: [] if isinstance(v, str) and (
            v == "" or _NAME_PART.fullmatch(v)) else [
                "%s: %r is not letters, digits, dots, dashes and underscores"
                % (key, v)]
    for key, check in checks.items():
        if key in got:
            out += check(got[key])
    return out


def load(path):
    """The run `path` asks for, or SettingsError listing every problem."""
    path = os.path.abspath(path)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        got = tomllib.loads(raw.decode("utf-8"))
    except FileNotFoundError:
        raise SettingsError("no run at %s" % path) from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise SettingsError("%s does not parse: %s" % (path, exc)) from None
    problems = _problems(got)
    if problems:
        raise SettingsError("%s\n  %s" % (path, "\n  ".join(problems)))
    got = {**OPTIONAL, **got}
    return Settings(name=os.path.basename(os.path.dirname(path)),
                    digest=hashlib.sha256(raw).hexdigest(),
                    **{k: tuple(v) if isinstance(v, list) else v
                       for k, v in got.items()})


def cell_name(cell):
    """`geo__benef__search-on`."""
    return "%s__%s__search-%s" % cell


def archive_name(cell, calc_version, label=""):
    """What a cell's archive is called: the cell, calc's version, the label."""
    return "%s__calc-%s%s.csv.gz" % (cell_name(cell), calc_version,
                                     "__" + label if label else "")


def reference_name(cell, compare_with):
    """The archive a cell is compared with, from the suffix the run names."""
    return "%s__%s.csv.gz" % (cell_name(cell), compare_with)
