"""Where the archived cells are, for the scripts here that read them.

The archives stay in economicspace's `campaign/cells/`.  Most of them are
online-only on a synced machine: they exist, and opening one downloads it.  So
a script here names such a file and leaves it out, unless it is given
`--download`.
"""
import os
import sys

# The campaign's destinations, in the order its queue ran them.
DESTS = ["cislunar", "lunar_surface", "geo", "mars_orbit",
         "leo", "mars_surface", "earth_surface", "gto"]

HERE = os.path.dirname(os.path.abspath(__file__))
# Recall on data access, or offline: the sync client holds the bytes.
ONLINE_ONLY = 0x400000 | 0x1000


def online_only(path):
    """Whether opening this file would download it first."""
    return bool(getattr(os.stat(path), "st_file_attributes", 0) & ONLINE_ONLY)


def take(argv, env=os.environ):
    """(folder, download) from `--cells DIR` and `--download`, removed from
    `argv`; the folder is economicspace's when none is named."""
    download = "--download" in argv
    if download:
        argv.remove("--download")
    for n, word in enumerate(argv):
        if word == "--cells" or word.startswith("--cells="):
            given = word.partition("=")[2] if "=" in word else "".join(argv[n + 1:n + 2])
            del argv[n:n + (1 if "=" in word else 2)]
            break
    else:
        model = env.get("ECONOMICSPACE_DIR") or os.path.join(
            HERE, os.pardir, os.pardir, "economicspace")
        given = os.path.join(model, "campaign", "cells")
    if not os.path.isdir(given):
        sys.exit("no archives folder at %r: name one with --cells DIR, or an "
                 "economicspace checkout with ECONOMICSPACE_DIR" % given)
    return os.path.abspath(given), download


def readable(path, download):
    """Whether to open an archive: it is there, and here or allowed to be
    fetched.  One left out for being online-only is named."""
    if not os.path.exists(path):
        return False
    if download or not online_only(path):
        return True
    print("  left out, online-only (%.0f MB; --download fetches it): %s"
          % (os.path.getsize(path) / 1e6, os.path.basename(path)))
    return False
