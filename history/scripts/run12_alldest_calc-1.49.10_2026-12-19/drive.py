"""All eight destinations x four cells at master v1.99.9 (calc 1.49.10), RUST MODE: run12.

Launched 2026-12-19 to re-measure `MEASURED_DEST_SECONDS` (every destination
at one release; last measured at calc 1.48.0, run10, before the ratio-search
port, L1/L2, the native CSV writer and the catalog cache) and
`MEASURED_CELL_SECONDS` (cislunar; run11 measured calc 1.49.8).

ECONOMICSPACE_CATALOG_CACHE is set for every cell (a local, unsynced
directory), so the first cell parses the catalog and writes the entry and
every later cell loads it.  Nothing that sets a number moved since run11
(calc 1.49.9 and 1.49.10 are output-identical), so each cislunar cell is
also compared byte for byte, provenance dropped, against run11's archive.

Destinations cheapest first by the run10 table, each raw-off, raw-on,
benef-off, benef-on; each `cell.py <dest> <ore> <search>` in its own process,
IN PLACE from this checkout.  Archives are
campaign/cells/<cell>__calc-1.49.10__rust-3d0708b.csv.gz.

Before every cell: the model code against COMMIT (content, so a docs-only
commit does not halt it), the two Rust binaries, the packages, the inputs
against the hashes taken at first launch, and the disk.  Timing fields as
in run10's drive.py: `seconds`, `stage4_s`, `avg_cores`, `other_cores`,
`suspended_s`, `new_workers`.
"""
import csv
import ctypes
import gzip
import hashlib
import importlib.metadata as md
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

import psutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DESTS = ["lunar_surface", "cislunar", "earth_surface", "geo", "leo",
         "mars_surface", "gto", "mars_orbit"]
CELLS = [("raw", "off"), ("raw", "on"), ("benef", "off"), ("benef", "on")]
QUEUE = [(d, o, s) for d in DESTS for (o, s) in CELLS]
STATUS = os.path.join(HERE, "status.json")
CELL_DIR = os.path.join(ROOT, "campaign", "cells")
SUFFIX = "__calc-1.49.10__rust-3d0708b.csv.gz"
REF_SUFFIX = "__calc-1.49.8__rust-071d9bf.csv.gz"     # run11, cislunar only
CACHE_DIR = r"C:\Users\Owner\es_work\catcache"
DROP = ("pipeline_version", "catalog_date")

# What this campaign measures; checked before every cell.
COMMIT = "3d0708bd19e5733b253615de87f59b98aa207e68"
MODEL_PATHS = ["master.py", "modules", "run_pipeline.py", "requirements.txt",
               "requirements-rust.txt"]
PACKAGES = {"spacecost": "0.23.0", "spacevalue": "0.9.0",
            "numpy": "2.2.6", "pandas": "2.3.3"}
BINARIES = {
    "es_core": "ff59e068ba528b260974884f66e3d20d746eff4b031c219200306ef349226b70",
    "spacevalue_cargo_rs":
        "b2e5ae91c88d51a0a5cf1d41dad171dd056c1f90a2e6539517defa4d79dea8c6"}
MIN_FREE_GB = 8.0
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

status = {}


def save():
    """Write status.json atomically."""
    tmp = STATUS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(status, f, indent=1)
    # OneDrive (or a reader) can hold status.json open for a moment; WinError 5
    # on the rename killed the driver on 2026-12-03 22:28. Retry for ~10 min.
    for attempt in range(600):
        try:
            os.replace(tmp, STATUS)
            return
        except PermissionError:
            if attempt == 599:
                raise
            time.sleep(1.0)


def now():
    """Local time, to the second."""
    return time.strftime("%Y-%m-%d %H:%M:%S")


def sha_stream(fh):
    """sha256 of an open binary stream."""
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(1 << 24), b""):
        h.update(chunk)
    return h.hexdigest()


def sha_file(path):
    """sha256 of a file on disk."""
    with open(path, "rb") as f:
        return sha_stream(f)


def input_hashes():
    """sha256 of every file a cell reads that is not code."""
    base = os.path.join(ROOT, "asteroid_pipeline")
    paths = [os.path.join(base, "asteroid_catalog.csv")]
    for sub in ("transportation", os.path.join("mineral_value", "prices-2026-12-02b")):
        for dirpath, _, names in os.walk(os.path.join(base, sub)):
            paths += [os.path.join(dirpath, n) for n in names]
    return {os.path.relpath(p, base).replace("\\", "/"): sha_file(p)
            for p in sorted(paths)}


def git(*args):
    """Run git in the repo; (returncode, stdout)."""
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    return p.returncode, p.stdout.strip()


def moved():
    """Why the code or build under measurement is not the campaign's, or None."""
    rc, out = git("diff", "--name-only", COMMIT, "--", *MODEL_PATHS)
    if rc != 0 or out:
        return "model files differ from %s: %s" % (COMMIT[:7], out or "git rc %d" % rc)
    for pkg, want in PACKAGES.items():
        try:
            got = md.version(pkg)
        except md.PackageNotFoundError:
            got = None
        if got != want:
            return "%s is %s, the campaign measures %s" % (pkg, got, want)
    for mod, want in BINARIES.items():
        spec = importlib.util.find_spec(mod)
        base = os.path.dirname(spec.origin) if spec and spec.origin else None
        pyds = [n for n in os.listdir(base) if n.endswith(".pyd")] if base else []
        got = sha_file(os.path.join(base, pyds[0])) if len(pyds) == 1 else None
        if got != want:
            return "%s binary is %s, the campaign measures %s" % (mod, got, want)
    return None


def not_ready():
    """Why the next cell must not start, or None."""
    why = moved()
    if why:
        return why
    now_in = input_hashes()
    want = status.setdefault("inputs", now_in)
    if now_in != want:
        bad = sorted(k for k in set(now_in) | set(want) if now_in.get(k) != want.get(k))
        return "inputs changed since launch: %s" % ", ".join(bad[:6])
    free = shutil.disk_usage(ROOT).free / 1e9
    if free < MIN_FREE_GB:
        return "%.1f GB free, a cell needs %.0f" % (free, MIN_FREE_GB)
    return None


def normal_priority():
    """CPU, IO and memory priority to normal; children inherit all three."""
    me = psutil.Process()
    me.nice(psutil.NORMAL_PRIORITY_CLASS)
    me.ionice(psutil.IOPRIO_NORMAL)
    level = ctypes.c_ulong(5)                # MEMORY_PRIORITY_NORMAL
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                          ctypes.c_void_p, ctypes.c_ulong]
    ok = k32.SetProcessInformation(k32.GetCurrentProcess(), 0,
                                   ctypes.byref(level), ctypes.sizeof(level))
    return {"cpu": int(me.nice()), "io": int(me.ionice()), "memory_set": bool(ok)}


def timed_run(cmd, log_path):
    """Run a cell; (rc, timing dict), sampling its tree every 30 s."""
    t0 = time.time()
    cpu, pids, suspended, last = {}, set(), 0.0, t0
    first_workers, new_workers = None, 0
    busy0 = psutil.cpu_times()
    with open(log_path, "w", encoding="utf-8") as out:
        # CREATE_NO_WINDOW: a console window's Ctrl+C or close killed a cell
        # on 2026-10-29.
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
                             env=dict(os.environ, PYTHONUTF8="1",
                                      ECONOMICSPACE_RUST="1",
                                      ECONOMICSPACE_CATALOG_CACHE=CACHE_DIR))
        proc = psutil.Process(p.pid)
        while True:
            try:
                rc = p.wait(timeout=30)
                break
            except subprocess.TimeoutExpired:
                pass
            t = time.time()
            if t - last > 120:
                suspended += t - last - 30
            last = t
            try:
                tree = [proc] + proc.children(recursive=True)
            except psutil.Error:
                continue
            workers = set()
            for q in tree:
                try:
                    c = q.cpu_times()
                    key = (q.pid, q.create_time())
                    cpu[key] = c.user + c.system
                    if q.pid != p.pid and q.name().lower().startswith("python"):
                        workers.add(key)
                except psutil.Error:
                    continue
            if len(workers) >= 12 and first_workers is None:
                first_workers = set(workers)
                pids = set(workers)
            elif first_workers is not None:
                new_workers += len(workers - pids)
                pids |= workers
    seconds = time.time() - t0
    busy1 = psutil.cpu_times()
    total = busy1.user - busy0.user + busy1.system - busy0.system
    mine = sum(cpu.values())
    return rc, {"seconds": round(seconds, 1),
                "avg_cores": round(mine / seconds, 2),
                "other_cores": round(max(0.0, total - mine) / seconds, 2),
                "suspended_s": round(suspended, 1), "new_workers": new_workers}


def log_facts(path):
    """Stage 4's own clock and its Rust report, read from the cell's log."""
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    m = re.search(r"Elapsed\s*:\s*([\d.,]+)s", text)
    at = text.find("Rust mode, summed over every process")
    report = [ln.strip() for ln in text[at:].splitlines()[1:8] if "in Rust" in ln] if at >= 0 else []
    c = re.search(r"(parsed copy from|parsed and saved to|parsed;) ECONOMICSPACE_CATALOG_CACHE", text)
    return {"stage4_s": float(m.group(1).replace(",", "")) if m else None,
            "rust_on": bool(re.search(r"Rust: on", text)), "rust_report": report,
            "catalog_cache": c.group(1) if c else None}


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


def compare(ref_bin, new_bin):
    """Two CSV byte streams row by row, provenance dropped (run9's comparison)."""
    a = csv.reader(io.TextIOWrapper(ref_bin, encoding="utf-8", newline=""))
    b = csv.reader(io.TextIOWrapper(new_bin, encoding="utf-8", newline=""))
    ha, hb = next(a), next(b)
    shared = [c for c in ha if c in hb and c not in DROP]
    ia, ib = [ha.index(c) for c in shared], [hb.index(c) for c in shared]
    rows = differ = extra = 0
    cols = {}
    while True:
        ra, rb = next(a, None), next(b, None)
        if ra is None and rb is None:
            break
        if ra is None or rb is None:
            extra += 1
            continue
        rows += 1
        va, vb = [ra[i] for i in ia], [rb[i] for i in ib]
        if va != vb:
            differ += 1
            for c, x, y in zip(shared, va, vb):
                if x != y:
                    e = cols.setdefault(c, {"rows": 0, "first": []})
                    e["rows"] += 1
                    if len(e["first"]) < 3:
                        e["first"].append({"row": rows, "ref": x, "new": y})
    same = not (differ or extra) and ha == hb and rows > 0
    return {"verdict": "IDENTICAL" if same else "DIFFER", "rows": rows,
            "rows_differ": differ, "extra_rows": extra, "header_equal": ha == hb,
            "shared_columns": len(shared), "columns_differ": cols}


def halt(before, why):
    """Record why the campaign stopped, and stop."""
    status["halted"] = {"at": now(), "before": before, "reason": why}
    save()
    sys.exit(3)


def finished(entry, archive):
    """Whether a cell is done: run, archived, verified, and not refuted."""
    return (entry.get("rc") == 0 and entry.get("archive_ok") is True
            and entry.get("rust_on") is True
            and os.path.exists(archive))


def run_one(dest, ore, search):
    """One cell: run, time, summarise, archive, verify, compare."""
    cell = "%s__%s__search-%s" % (dest, ore, search)
    archive = os.path.join(CELL_DIR, cell + SUFFIX)
    src = os.path.join(HERE, "out", cell, "profitability_catalog.csv")
    log = os.path.join(HERE, cell + ".log")
    done = status.get(cell, {})
    if finished(done, archive):
        return
    why = not_ready()
    if why:
        halt(cell, why)
    # A cell that ran and was killed while archiving is archived, not re-run.
    if not (done.get("rc") == 0 and done.get("rust_on") and os.path.exists(src)):
        tries = done.get("attempts", []) + (
            [{k: v for k, v in done.items() if k != "attempts"}] if done else [])
        if os.path.exists(src):
            os.remove(src)
        status[cell] = {"started": now()}
        if tries:
            status[cell]["attempts"] = tries
        save()
        rc, timing = timed_run([sys.executable, "-u", os.path.join(HERE, "cell.py"),
                                dest, ore, search], log)
        status[cell].update(rc=rc, finished=now(), **timing)
        status[cell].update(log_facts(log), moved_after=moved())
        save()
        if rc != 0:
            return
        if not status[cell]["rust_on"]:
            halt(cell, "%s ran without Rust; see its log" % cell)
    try:
        status[cell]["summary"] = summarise(src)
    except Exception as exc:                          # noqa: BLE001
        status[cell]["summary_error"] = repr(exc)
    save()
    t0 = time.time()
    part = archive + ".part"
    with open(src, "rb") as a, gzip.open(part, "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b, 1 << 24)
    want = sha_file(src)
    with gzip.open(part, "rb") as b:
        ok = sha_stream(b) == want
    status[cell].update(sha256=want, archive_ok=ok,
                        archive_s=round(time.time() - t0, 1))
    if not ok:
        save()
        halt(cell, "archive of %s does not read back" % cell)
    os.replace(part, archive)
    status[cell]["archive"] = os.path.relpath(archive, ROOT)
    os.remove(src)
    save()
    ref = os.path.join(CELL_DIR, cell + REF_SUFFIX)
    if os.path.exists(ref):
        t0 = time.time()
        with gzip.open(ref, "rb") as a, gzip.open(archive, "rb") as b:
            status[cell]["vs_run11"] = compare(a, b)
        status[cell]["vs_run11"]["seconds"] = round(time.time() - t0, 1)
        save()


def main():
    """Every cell in order."""
    if os.path.exists(STATUS):
        with open(STATUS) as f:
            status.update(json.load(f))
    status.pop("halted", None)
    status.pop("done", None)
    status.setdefault("order", ["%s__%s__search-%s" % q for q in QUEUE])
    status.update(commit=COMMIT, mode="rust", binaries=BINARIES)
    status["launches"] = status.get("launches", []) + [
        {"at": now(), "pid": os.getpid(), "priority": normal_priority()}]
    save()
    for q in QUEUE:
        run_one(*q)
    status["done"] = now()
    save()


if __name__ == "__main__":
    main()
