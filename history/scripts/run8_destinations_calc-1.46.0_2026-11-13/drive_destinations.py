"""Every destination's default cell at master v1.76.0 (calc 1.46.0), run detached.

The eight destinations in `DELIVERY_DESTINATIONS`, in the order of the calc
1.34.0 run (_run7), cislunar first (the user's choice on the 2026-11-13
restart; the first launch put mars_surface and lunar_surface first and was
stopped at mars_surface 9% for a reboot).  Each cell is `cell.py <destination>` in its own
process; a finished cell is summarised into status.json, archived as
campaign/cells/<dest>__benef__search-on__calc-1.46.0.csv.gz (the
release-suffixed name the campaign readers cannot see), the archive is
re-read and checked against the source's sha256, and only then is the
uncompressed output deleted (disk).  A failed cell is recorded and the next
one still runs.  Re-running resumes: a cell whose status is rc 0 with an
archive is skipped.
"""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DESTS = ["cislunar", "lunar_surface", "gto", "leo", "mars_surface", "geo",
         "mars_orbit", "earth_surface"]
SUFFIX = "__benef__search-on__calc-1.46.0.csv.gz"
STATUS = os.path.join(HERE, "status.json")

status = {}
if os.path.exists(STATUS):
    with open(STATUS) as f:
        status = json.load(f)


def save():
    """Write status.json atomically."""
    tmp = STATUS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(status, f, indent=1)
    os.replace(tmp, STATUS)


def summarise(path):
    """Winner (min total_cost / gross_value), next four, evaluable, median."""
    import pandas as pd
    cols = ["designation", "name", "spectral_type", "total_cost_usd",
            "gross_value_usd", "vehicle", "propellant", "power_source",
            "programme_missions", "fleet_ships", "concentration_ratio",
            "pipeline_version", "catalog_date"]
    head = pd.read_csv(path, nrows=0).columns
    p = pd.read_csv(path, usecols=[c for c in cols if c in head],
                    dtype={"designation": str}, low_memory=False)
    p["obj"] = p["total_cost_usd"] / p["gross_value_usd"]
    ok = p[p["obj"].notna() & (p["obj"] > 0)]
    top = ok.nsmallest(5, "obj")
    rows = []
    for _, r in top.iterrows():
        rows.append({k: (None if pd.isna(r.get(k)) else
                         (float(r[k]) if isinstance(r[k], float) else str(r[k])))
                     for k in ["designation", "name", "spectral_type", "obj",
                               "vehicle", "propellant", "power_source",
                               "programme_missions", "fleet_ships",
                               "concentration_ratio"] if k in r})
    return {"rows_out": int(len(p)), "evaluable": int(len(ok)),
            "median_obj": float(ok["obj"].median()),
            "best_obj": float(top["obj"].iloc[0]), "top5": rows,
            "calc_version": str(p["pipeline_version"].iloc[0]),
            "catalog_date": str(p["catalog_date"].iloc[0])}


def sha(fh):
    """sha256 of an open binary stream."""
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(1 << 24), b""):
        h.update(chunk)
    return h.hexdigest()


for dest in DESTS:
    archive = os.path.join(ROOT, "campaign", "cells", dest + SUFFIX)
    done = status.get(dest, {})
    if done.get("rc") == 0 and os.path.exists(archive):
        continue
    tries = done.get("attempts", []) + ([{k: v for k, v in done.items()
                                          if k != "attempts"}] if done else [])
    status[dest] = {"started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if tries:
        status[dest]["attempts"] = tries
    save()
    t0 = time.time()
    with open(os.path.join(HERE, dest + ".log"), "w", encoding="utf-8") as out:
        # CREATE_NO_WINDOW: this driver has no console, so without it Windows
        # gives each cell a NEW console window -- and closing that window, or a
        # Ctrl+C in it, killed the first cislunar attempt at 17% with
        # 0xC000013A (2026-10-29 20:17, 42 s after the display woke).
        rc = subprocess.call([sys.executable, "-u",
                              os.path.join(HERE, "cell.py"), dest],
                             cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                             env=dict(os.environ, PYTHONUTF8="1"))
    status[dest].update(rc=rc, seconds=round(time.time() - t0, 1),
                        finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    save()
    if rc != 0:
        continue
    src = os.path.join(HERE, "out", dest, "profitability_catalog.csv")
    try:
        status[dest]["summary"] = summarise(src)
    except Exception as exc:                          # noqa: BLE001
        status[dest]["summary_error"] = repr(exc)
    save()
    with open(src, "rb") as a, gzip.open(archive, "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b, 1 << 24)
    with open(src, "rb") as a:
        want = sha(a)
    with gzip.open(archive, "rb") as b:
        got = sha(b)
    status[dest]["archive"] = os.path.relpath(archive, ROOT)
    status[dest]["sha256"] = want
    if got == want:
        os.remove(src)
        status[dest]["uncompressed_deleted"] = True
    else:
        status[dest]["archive_mismatch"] = got
    save()

status["done"] = time.strftime("%Y-%m-%d %H:%M:%S")
save()
