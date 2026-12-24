"""Full-catalog cislunar cells on the spacecost v0.4.0 inputs, run detached.

Runs the default cell (beneficiated, search on) and then raw at N = 1, each
through run_pipeline.py --stages 4, archives each output as a suffixed gzip in
campaign/cells/ (invisible to the campaign readers, which build exact names),
records wall clocks here, and leaves the DEFAULT cell as the live catalog.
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
LIVE = os.path.join(ROOT, "asteroid_pipeline", "profitability_catalog.csv")
CELLS = [
    ("cislunar__benef__search-on", []),
    ("cislunar__raw__search-off", ["--raw", "--no-search"]),
]
SUFFIX = "__calc-1.23.0__spacecost-0.4.0"
status = {}


def save():
    with open(os.path.join(HERE, "status.json"), "w") as f:
        json.dump(status, f, indent=1)


for name, flags in CELLS:
    log = os.path.join(HERE, name + ".log")
    cmd = [sys.executable, "-u", os.path.join(ROOT, "run_pipeline.py"),
           "--preset", "full", "--stages", "4", "--destination", "cislunar",
           "--yes"] + flags
    status[name] = {"cmd": cmd, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    save()
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as out:
        rc = subprocess.call(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                             env=dict(os.environ, PYTHONUTF8="1"))
    status[name].update(rc=rc, seconds=round(time.time() - t0, 1),
                        finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    save()
    if rc != 0:
        break
    keep = os.path.join(HERE, name + ".csv")
    shutil.copyfile(LIVE, keep)
    dest = os.path.join(ROOT, "campaign", "cells", name + SUFFIX + ".csv.gz")
    with open(keep, "rb") as src, gzip.open(dest, "wb", compresslevel=6) as dst:
        shutil.copyfileobj(src, dst, 1 << 24)
    status[name]["archive"] = os.path.relpath(dest, ROOT)
    save()

default = os.path.join(HERE, CELLS[0][0] + ".csv")
if os.path.exists(default):
    shutil.copyfile(default, LIVE)
    status["live_catalog"] = CELLS[0][0]
status["done"] = time.strftime("%Y-%m-%d %H:%M:%S")
save()
