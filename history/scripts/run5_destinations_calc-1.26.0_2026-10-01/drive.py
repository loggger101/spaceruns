"""The six non-cislunar default cells at master v1.40.0, run detached, in turn.

Cheapest first by the 2026-09 campaign's default-cell wall clocks, so results
arrive early.  Each cell is `cell.py <destination>` in its own process; a
finished cell is archived as
campaign/cells/<dest>__benef__search-on__calc-1.26.0__spacecost-0.5.0.csv.gz
(the release-suffixed name the campaign readers cannot see).  A failed cell is
recorded and the next one still runs.  Re-running resumes: a cell whose status
is rc 0 with an archive is skipped.
"""
import gzip
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DESTS = ["lunar_surface", "geo", "earth_surface", "leo", "mars_surface",
         "mars_orbit"]
SUFFIX = "__benef__search-on__calc-1.26.0__spacecost-0.5.0.csv.gz"
STATUS = os.path.join(HERE, "status.json")

status = {}
if os.path.exists(STATUS):
    with open(STATUS) as f:
        status = json.load(f)


def save():
    """Write status.json."""
    with open(STATUS, "w") as f:
        json.dump(status, f, indent=1)


for dest in DESTS:
    archive = os.path.join(ROOT, "campaign", "cells", dest + SUFFIX)
    done = status.get(dest, {})
    if done.get("rc") == 0 and os.path.exists(archive):
        continue
    status[dest] = {"started": time.strftime("%Y-%m-%d %H:%M:%S")}
    save()
    t0 = time.time()
    with open(os.path.join(HERE, dest + ".log"), "w", encoding="utf-8") as out:
        rc = subprocess.call([sys.executable, "-u",
                              os.path.join(HERE, "cell.py"), dest],
                             cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                             env=dict(os.environ, PYTHONUTF8="1"))
    status[dest].update(rc=rc, seconds=round(time.time() - t0, 1),
                        finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    save()
    if rc != 0:
        continue
    src = os.path.join(HERE, "out", dest, "profitability_catalog.csv")
    with open(src, "rb") as a, gzip.open(archive, "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b, 1 << 24)
    status[dest]["archive"] = os.path.relpath(archive, ROOT)
    save()

status["done"] = time.strftime("%Y-%m-%d %H:%M:%S")
save()
