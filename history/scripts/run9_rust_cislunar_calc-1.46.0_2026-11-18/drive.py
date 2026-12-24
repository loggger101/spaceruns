"""Item 7: the full cislunar default cell in Rust mode, against _run8's archive.

    python.exe campaign/_supervisor.py <abs path to this file>

Runs `cell.py cislunar` (Rust mode, otherwise _run8's cell exactly), archives
the output as campaign/cells/cislunar__benef__search-on__calc-1.46.0__rust-<sha>.csv.gz
(suffixed, so no reader sees it and the Python archive is never touched),
checks the archive against the source's sha256, then compares the two cells
row by row.  status.json records each step; compare.json the comparison.

The comparison streams both files through the csv module (a full cell is
1.4 M rows; two pandas frames of it would not fit comfortably) and drops the
two provenance columns, pipeline_version and catalog_date (the run date).
Every other field is compared as the bytes written: stricter than a frame
comparison, which treats "" and NaN alike, so IDENTICAL here implies a
samebytes frames MATCH.  It records the rows, the rows that differ, the
columns that differ with their first few rows, and a sha256 of each side's
stripped stream.
"""
import csv
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DEST = "cislunar"
COMMIT = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                        capture_output=True, text=True).stdout.strip()
REF = os.path.join(ROOT, "campaign", "cells",
                   DEST + "__benef__search-on__calc-1.46.0.csv.gz")
ARCHIVE = os.path.join(ROOT, "campaign", "cells", DEST
                       + "__benef__search-on__calc-1.46.0__rust-%s.csv.gz" % COMMIT)
STATUS = os.path.join(HERE, "status.json")
COMPARE = os.path.join(HERE, "compare.json")
DROP = ("pipeline_version", "catalog_date")

status = {}
if os.path.exists(STATUS):
    with open(STATUS) as f:
        status = json.load(f)


def save(obj=None, path=STATUS):
    """Write a JSON file atomically."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(status if obj is None else obj, f, indent=1)
    os.replace(tmp, path)


def sha(fh):
    """sha256 of an open binary stream."""
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(1 << 24), b""):
        h.update(chunk)
    return h.hexdigest()


def compare(ref_bin, new_bin):
    """Row-by-row comparison of two CSV byte streams, provenance dropped."""
    a = csv.reader(io.TextIOWrapper(ref_bin, encoding="utf-8", newline=""))
    b = csv.reader(io.TextIOWrapper(new_bin, encoding="utf-8", newline=""))
    ha, hb = next(a), next(b)
    out = {"ref": os.path.relpath(REF, ROOT), "new": os.path.relpath(ARCHIVE, ROOT),
           "dropped": list(DROP), "header_equal": ha == hb,
           "only_ref": [c for c in ha if c not in hb],
           "only_new": [c for c in hb if c not in ha]}
    shared = [c for c in ha if c in hb and c not in DROP]
    ia = [ha.index(c) for c in shared]
    ib = [hb.index(c) for c in shared]
    sa, sb = hashlib.sha256(), hashlib.sha256()
    sa.update(repr(shared).encode())
    sb.update(repr(shared).encode())
    rows = differ = 0
    cols = {}
    extra_ref = extra_new = 0
    while True:
        ra = next(a, None)
        rb = next(b, None)
        if ra is None and rb is None:
            break
        if ra is None:
            extra_new += 1
            continue
        if rb is None:
            extra_ref += 1
            continue
        rows += 1
        va = [ra[i] for i in ia]
        vb = [rb[i] for i in ib]
        sa.update(("\x1f".join(va) + "\n").encode())
        sb.update(("\x1f".join(vb) + "\n").encode())
        if va != vb:
            differ += 1
            for c, x, y in zip(shared, va, vb):
                if x != y:
                    e = cols.setdefault(c, {"rows": 0, "first": []})
                    e["rows"] += 1
                    if len(e["first"]) < 5:
                        e["first"].append({"row": rows, "ref": x, "new": y})
    out.update(shared_columns=len(shared), rows_compared=rows,
               rows_differ=differ, extra_rows_ref=extra_ref,
               extra_rows_new=extra_new, columns_differ=cols,
               sha_ref=sa.hexdigest()[:16], sha_new=sb.hexdigest()[:16])
    out["verdict"] = ("IDENTICAL" if differ == 0 and not extra_ref and not extra_new
                      and not out["only_ref"] and not out["only_new"] else "DIFFER")
    return out


def main():
    """Run, archive, compare; each step recorded before the next starts."""
    src = os.path.join(HERE, "out", DEST, "profitability_catalog.csv")
    ran = status.get("rc") == 0 and (os.path.exists(src) or status.get("archive"))
    if not ran:
        status.clear()
        status.update(commit=COMMIT, started=time.strftime("%Y-%m-%d %H:%M:%S"))
        save()
        t0 = time.time()
        with open(os.path.join(HERE, DEST + ".log"), "w", encoding="utf-8") as out:
            # CREATE_NO_WINDOW: see _run8's driver (a console window's Ctrl+C
            # or close killed a cell there).
            rc = subprocess.call([sys.executable, "-u",
                                  os.path.join(HERE, "cell.py"), DEST],
                                 cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                 env=dict(os.environ, PYTHONUTF8="1",
                                          ECONOMICSPACE_RUST="1"))
        status.update(rc=rc, seconds=round(time.time() - t0, 1),
                      finished=time.strftime("%Y-%m-%d %H:%M:%S"))
        save()
        if rc != 0:
            return rc
    if not status.get("archive"):
        with open(src, "rb") as a, gzip.open(ARCHIVE, "wb", compresslevel=6) as b:
            shutil.copyfileobj(a, b, 1 << 24)
        with open(src, "rb") as a:
            want = sha(a)
        with gzip.open(ARCHIVE, "rb") as b:
            got = sha(b)
        if got != want:
            status["archive_mismatch"] = got
            save()
            return 3
        status.update(archive=os.path.relpath(ARCHIVE, ROOT), sha256=want)
        save()
    with gzip.open(REF, "rb") as a, gzip.open(ARCHIVE, "rb") as b:
        result = compare(a, b)
    save(result, COMPARE)
    status["verdict"] = result["verdict"]
    if os.path.exists(src):
        os.remove(src)
        status["uncompressed_deleted"] = True
    status["done"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
