"""The full 2x2 at every destination in RUST MODE, master v1.87.1 (calc 1.48.0).

Restarted from the first cell on 2026-11-23 at the user's request, replacing
the Python run in python_attempt/ (three geo cells finished, the fourth
stopped at 45%).  It is also a timing run.

Eight destinations x {raw, benef} x {search off, on} = 32 cells, each
`cell.py <dest> <ore> <search>` in its own process, run IN PLACE from this
checkout.  Destination order: longest since its last completed full-catalog
cell first, as the user set it on 2026-11-20 and before this campaign ran:

    geo            2026-10-02 05:18     mars_orbit     2026-10-03 14:17
    earth_surface  2026-10-02 15:45     gto            2026-11-03 01:14
    leo            2026-10-02 21:33     lunar_surface  2026-11-16 01:03
    mars_surface   2026-10-03 04:25     cislunar       2026-11-18 13:51

Within a destination, cheapest cell first: raw-off, raw-on, benef-off, benef-on.

Archives are campaign/cells/<cell>__calc-1.48.0__rust-0c3ae36.csv.gz, so the
Python cells' archives are never touched.  Where a Python archive of the same
cell exists, the Rust cell must equal it byte for byte (provenance columns
dropped) or the driver halts.

Before every cell: the model code against COMMIT, the two Rust binaries, the
packages, the inputs against the hashes taken at first launch, and the disk.
The code check compares CONTENT with COMMIT rather than HEAD, so a commit
touching only docs does not halt the run.  After every cell the same check
is recorded as `moved_after`: workers import at start, so a later edit only
matters if a worker died and was replaced, and `new_workers` counts those.

Timing, per cell: `seconds` is the process's wall clock (import to exit),
`stage4_s` Stage 4's own Elapsed line, `avg_cores` the process tree's CPU
over that wall clock, `other_cores` what the rest of the machine used,
`suspended_s` wall time lost to sleep.  Archiving and comparing are timed
apart.  The driver sets itself, and so its cells, to normal CPU, IO and memory
priority: the scheduled task starts it below normal.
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
DESTS = ["geo", "earth_surface", "leo", "mars_surface", "mars_orbit", "gto",
         "lunar_surface", "cislunar"]
CELLS = [("raw", "off"), ("raw", "on"), ("benef", "off"), ("benef", "on")]
QUEUE = [(d, o, s) for d in DESTS for (o, s) in CELLS]
STATUS = os.path.join(HERE, "status.json")
CELL_DIR = os.path.join(ROOT, "campaign", "cells")
SUFFIX = "__calc-1.48.0__rust-0c3ae36.csv.gz"
PY_SUFFIX = "__calc-1.48.0.csv.gz"
DROP = ("pipeline_version", "catalog_date")

# What this campaign measures; checked before every cell.
COMMIT = "0c3ae361b3e4505d824ffeb08f3c1bae4f8065c7"
MODEL_PATHS = ["master.py", "modules", "run_pipeline.py", "requirements.txt",
               "requirements-rust.txt"]
PACKAGES = {"spacecost": "0.19.0", "spacevalue": "0.8.7",
            "numpy": "2.2.6", "pandas": "2.3.3"}
BINARIES = {
    "es_core": "b98db5a0c2c9131a51728a0e2d25e9eac7c7485e20e0715701dd0ede3a8bba5b",
    "spacevalue_cargo_rs":
        "e58711b2247f3c10fbe74d411a539e36bebedbcde9eb73140cc573c1c5fb30fa"}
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
    for sub in ("transportation", os.path.join("mineral_value", "prices-2026-11-20")):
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
                                      ECONOMICSPACE_RUST="1"))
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
    return {"stage4_s": float(m.group(1).replace(",", "")) if m else None,
            "rust_on": bool(re.search(r"Rust: on", text)), "rust_report": report}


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
            and entry.get("against_python", {}).get("verdict") != "DIFFER"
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
    ref = os.path.join(CELL_DIR, cell + PY_SUFFIX)
    if os.path.exists(ref):
        t0 = time.time()
        with gzip.open(ref, "rb") as a, gzip.open(archive, "rb") as b:
            result = compare(a, b)
        result["seconds"] = round(time.time() - t0, 1)
        status[cell]["against_python"] = result
        save()
        if result["verdict"] != "IDENTICAL":
            halt(cell, "%s differs from its Python archive" % cell)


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
