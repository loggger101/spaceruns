"""Full-catalog cislunar DEFAULT cell at master v1.40.0 (calc 1.26.0,
spacecost v0.5.0, catalog data-2026-09-29c, mineral_value 1.12.0), run detached.

One cell through run_pipeline.py --preset full --stages 4, archived as a
suffixed gzip in campaign/cells/ (invisible to the campaign readers, which
build exact names), wall clock recorded in status.json. The output is left as
the live profitability_catalog.csv.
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
NAME = "cislunar__benef__search-on"
SUFFIX = "__calc-1.26.0__spacecost-0.5.0"
status = {}


def save():
    with open(os.path.join(HERE, "status.json"), "w") as f:
        json.dump(status, f, indent=1)


log = os.path.join(HERE, NAME + ".log")
cmd = [sys.executable, "-u", os.path.join(ROOT, "run_pipeline.py"),
       "--preset", "full", "--stages", "4", "--destination", "cislunar", "--yes"]
status[NAME] = {"cmd": cmd, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
save()
t0 = time.time()
with open(log, "w", encoding="utf-8") as out:
    rc = subprocess.call(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                         env=dict(os.environ, PYTHONUTF8="1"))
status[NAME].update(rc=rc, seconds=round(time.time() - t0, 1),
                    finished=time.strftime("%Y-%m-%d %H:%M:%S"))
save()
if rc == 0:
    dest = os.path.join(ROOT, "campaign", "cells", NAME + SUFFIX + ".csv.gz")
    with open(LIVE, "rb") as src, gzip.open(dest, "wb", compresslevel=6) as dst:
        shutil.copyfileobj(src, dst, 1 << 24)
    status[NAME]["archive"] = os.path.relpath(dest, ROOT)
status["done"] = time.strftime("%Y-%m-%d %H:%M:%S")
save()
