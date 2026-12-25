"""Where the model, its inputs, the archives and the scratch space are."""
import os
import re
import sys
import time
from collections import namedtuple

# Recall on data access, or offline: OneDrive holds the bytes, not this disk.
ONLINE_ONLY = 0x400000 | 0x1000
# How often `fetch` asks, and the seconds between: ten minutes in all.
_ASKED, _PAUSE = 31, 20

# `download`: whether an online-only archive may be opened, and so downloaded.
Places = namedtuple("Places", "model inputs cells work download", defaults=(False,))


def _full(path, base=None):
    """`path` as an absolute path."""
    return os.path.abspath(os.path.join(base, path) if base else path)


def _find_model(given, env, here):
    """The economicspace checkout, or exit; a wrong one given never falls through."""
    if given:
        path, how = given, "--economicspace"
    elif env.get("ECONOMICSPACE_DIR"):
        path, how = env["ECONOMICSPACE_DIR"], "ECONOMICSPACE_DIR"
    else:
        path, how = os.path.join(here, os.pardir, "economicspace"), "the default"
    full = _full(path)
    if not (os.path.isfile(os.path.join(full, "master.py"))
            and os.path.isfile(os.path.join(full, "modules", "calc.py"))):
        sys.exit("no economicspace checkout at %s (from %s): it has no "
                 "master.py and modules/calc.py.\nName one with --economicspace "
                 "PATH or the ECONOMICSPACE_DIR environment variable, or clone "
                 "it beside this repository as `economicspace`." % (full, how))
    return full


def _within(path, base):
    """Whether `path` is `base` or inside it."""
    path, base = (os.path.normcase(_full(p)) for p in (path, base))
    return path == base or path.startswith(base.rstrip(os.sep) + os.sep)


def in_synced_folder(path, env):
    """Whether OneDrive would be copying what is written under `path`."""
    bases = [env.get(k) for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    if any(b and _within(path, b) for b in bases):
        return True
    return any(part == "OneDrive" or part.startswith("OneDrive - ")
               for part in re.split(r"[\\/]", path))


def online_only(path):
    """Whether opening this file would download it first."""
    return bool(getattr(os.stat(path), "st_file_attributes", 0) & ONLINE_ONLY)


def fetch(path):
    """Put an online-only file on this disk, by reading it through.

    OneDrive refuses one while it is busy, with an "Invalid argument" that says
    nothing about why, and gives it a minute later; run 15's first comparison
    met that beside its own upload.  So it is asked again before it is believed.
    """
    for left in range(_ASKED - 1, -1, -1):
        try:
            with open(path, "rb") as fh:
                while fh.read(1 << 22):
                    pass
            return
        except OSError:
            if not left:
                raise
            time.sleep(_PAUSE)


def find_places(args, env, here):
    """The four folders, from the flags, the environment and the defaults."""
    model = _find_model(args.economicspace, env, here)
    work = args.work or env.get("SPACERUNS_WORK")
    if not work:
        sys.exit("no work folder: name one with --work PATH or the "
                 "SPACERUNS_WORK environment variable.  A cell writes a few GB "
                 "there, so it has no default.")
    work = _full(work)
    if in_synced_folder(work, env):
        sys.exit("%s is in a synced folder, which would upload every result as "
                 "it is written; name a work folder outside it" % work)
    if _within(work, model):
        sys.exit("%s is inside the economicspace checkout; name a work folder "
                 "outside it" % work)
    return Places(model=model,
                  inputs=_full(args.inputs or os.path.join(model, "asteroid_pipeline")),
                  cells=_full(args.cells or os.path.join(model, "campaign", "cells")),
                  work=work, download=bool(getattr(args, "download", False)))
