"""One queue job: check everything, run one cell, keep its result, compare it,
and write down what happened.

Exit codes: 0 done, 3 a check stopped it, 4 its result or its comparison
cannot be trusted, 5 this tool failed, and otherwise the model's own.
"""
import csv
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback

from .archive import (ArchiveDamaged, ArchiveTaken, digest, for_comparing, keep_columns,
                      keep_economy, patiently, store)
from .compare import KEPT, CompareError, identical, paired, summary
from .guards import binaries, calc_version, changed, priced, problem
from .places import fetch, online_only
from .settings import archive_name, cell_name, reference_name

DONE, STOPPED, NOT_TRUSTED, FAILED = 0, 3, 4, 5
CHILD = [sys.executable, "-u",
         os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelcell.py")]
RESULT = "profitability_catalog.csv"
MANIFEST = "profitability_catalog.manifest.json"
# Stage 4's warnings, by the codes its manifest gives them from spacemission
# 0.2.0 on.  The first are about inputs it goes on to use anyway, a check it
# could not make, or a run that was not what its name says: the result is kept
# out of the archives.  The rest describe a result that is what it says it is,
# and go into the record.  One that is on neither list counts as the first kind.
DOUBTS = ("destination_mismatch", "destination_unknown", "different_build",
          "minerals_unchecked", "minerals_unpriced", "rust_unused",
          "search_refused", "stale_tables", "stamps_unchecked")
NOTED = ("few_ceilings_bound", "no_ceiling_bound", "no_workers",
         "nothing_bounds_the_search", "rows_at_max_fleet")
# What the same warnings say in the log of a model before that.
WARNINGS = ("MISMATCH", "different build", "is STALE", "ABSENT in Module 2",
            "carries no `delivery_destination`", "fell back to Python")
SAMPLE_S = 30
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Folders:
    """Where one run keeps things; a smoke test keeps them all to itself."""

    def __init__(self, settings, places, smoke=False):
        """The run's folder in the work folder, or its `smoke` folder."""
        self.run = os.path.join(places.work, settings.name)
        base = os.path.join(self.run, "smoke") if smoke else self.run
        self.base = base
        self.state = os.path.join(base, "state")
        self.logs = os.path.join(base, "logs")
        self.out = os.path.join(base, "out")
        self.cells = os.path.join(base, "archives") if smoke else places.cells
        self.ledger = None if smoke else os.path.join(self.run, "cells.csv")
        self.launch = os.path.join(self.run, "launch.json")


class Unreadable(Exception):
    """A file of this tool's own that no longer holds what it wrote."""


def read_json(path, default=None):
    """What a JSON file holds, or `default` where there is none."""
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        try:
            return json.load(fh)
        except ValueError as exc:
            raise Unreadable("%s is not JSON any more: %s" % (path, exc)) from exc


def write_json(path, value):
    """Write a JSON file whole or not at all, waiting out anyone reading it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(value, fh, indent=1)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())       # or a power cut can leave the name and no content
    patiently(os.replace, path + ".part", path)


def now():
    """Local time, to the second."""
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _usage(process, seen):
    """Add this process tree's CPU seconds to `seen`, by process."""
    import psutil
    try:
        tree = [process] + process.children(recursive=True)
    except psutil.Error:
        return
    for proc in tree:
        try:
            times = proc.cpu_times()
            seen[proc.pid, proc.create_time()] = times.user + times.system
        except psutil.Error:
            continue


def launch(command, log_path, timing):
    """Run the model; (exit code, what was measured).

    A timing run is at normal priority and samples its own tree; any other is
    at idle priority and measures nothing.
    """
    flags = _NO_WINDOW | (0 if timing else getattr(subprocess, "IDLE_PRIORITY_CLASS", 0))
    env = dict(os.environ, PYTHONUTF8="1", ECONOMICSPACE_RUST="1")
    import psutil
    if timing:
        # Children inherit it, and a scheduled task starts below normal.
        psutil.Process().nice(getattr(psutil, "NORMAL_PRIORITY_CLASS", 0))
    seen, suspended = {}, 0.0
    before, start = psutil.cpu_times(), time.time()
    last = start
    with open(log_path, "w", encoding="utf-8") as log:
        child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, creationflags=flags, env=env)
        try:
            process = psutil.Process(child.pid)
            while True:
                if timing:
                    _usage(process, seen)
                try:
                    code = child.wait(timeout=SAMPLE_S)
                    break
                except subprocess.TimeoutExpired:
                    pass
                if time.time() - last > 4 * SAMPLE_S:       # the PC slept
                    suspended += time.time() - last - SAMPLE_S
                last = time.time()
        except psutil.NoSuchProcess:
            code = child.wait()
    if not timing:
        return code, {"wall_s": None}
    wall, after = time.time() - start, psutil.cpu_times()
    mine = sum(seen.values())
    busy = after.user + after.system - before.user - before.system
    return code, {"wall_s": round(wall, 1), "avg_cores": round(mine / wall, 2),
                  "other_cores": round(max(0.0, busy - mine) / wall, 2),
                  "suspended_s": round(suspended, 1)}


def _lines(path):
    """How many lines a file has."""
    with open(path, "rb") as fh:
        return sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 22), b""))


def _evaluated(log_path):
    """How many bodies the model says it looked at, or None."""
    with open(log_path, encoding="utf-8", errors="replace") as fh:
        found = re.search(r"Evaluating ([\d,]+) asteroids", fh.read())
    return int(found.group(1).replace(",", "")) if found else None


def warned(result):
    """What the model warned of as it made this result, as its manifest lists
    it; None where the manifest is from a model that did not list them."""
    return read_json(os.path.join(os.path.dirname(result), MANIFEST), {}).get("warnings")


def economy_of(result):
    """What the model says of the economy it flew after this result, or None."""
    return read_json(os.path.join(os.path.dirname(result), MANIFEST), {}).get("economy")


def doubt(log_path, name, result):
    """Why a finished cell's result is not to be trusted, or None."""
    with open(log_path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    if not re.search(r"Rust: on\b", text):
        return "the log does not say Rust was on"
    said = warned(result)
    for warning in said or ():
        if warning["code"] not in NOTED:
            return "the model warned (%s): %s" % (warning["code"], warning["text"])
    for word in WARNINGS if said is None else ():
        for line in text.splitlines():
            if word in line:
                return "the log says: %s" % line.strip()
    done = re.search(r"^CELL DONE %s rows (\d+)" % re.escape(name), text, re.M)
    if not done:
        return "the log has no CELL DONE line for %s" % name
    if not os.path.exists(result):
        return "there is no %s" % result
    rows = _lines(result) - 1
    if rows != int(done.group(1)):
        return "the log says %s rows and %s has %d" % (done.group(1), result, rows)
    for one in ((economy_of(result) or {}).get("files") or {}).values():
        path = os.path.join(os.path.dirname(result), one["name"])
        if not os.path.exists(path) or digest(path) != one["sha256"]:
            return "%s is not the file the manifest describes" % path
    return None


def _compare(settings, old, new):
    """The run's comparison, of two files `_opened` gave."""
    if settings.compare == "paired":
        return paired(old, new)
    with gzip.open(old, "rb") as a, gzip.open(new, "rb") as b:
        return identical(a, b)


class _Stop(Exception):
    """Why this cell goes no further, and the exit code that says so."""

    def __init__(self, code, why):
        """`why` goes to the state file and the log."""
        super().__init__(why)
        self.code = code


def _opened(settings, archive):
    """The file this run's comparison reads of an archive."""
    return for_comparing(archive) if settings.compare == "paired" else archive


def _reference(settings, places, cell):
    """What to read of the archive to compare with, or None; stops the cell when
    it is no use."""
    if not settings.compares(cell):
        return None
    path = os.path.join(places.cells, reference_name(cell, settings.compare_with))
    if not os.path.exists(path):
        raise _Stop(STOPPED, "%s is not there to compare with" % path)
    path = _opened(settings, path)
    if online_only(path) and not places.download:
        raise _Stop(STOPPED, "%s is online-only; comparing with it downloads "
                             "%.0f MB, which needs --download"
                    % (path, os.path.getsize(path) / 1e6))
    return path


def _fetch(reference):
    """Download the archive to compare with; the result is kept if it will not come."""
    try:
        fetch(reference)
    except OSError as exc:
        raise _Stop(STOPPED, "not compared: %s would not download (%s).  The result is "
                             "archived; start the run again and only this is done again"
                    % (reference, exc)) from None


def _ours(archive, state):
    """Whether an archive of this cell's name is the one this run wrote."""
    return bool(state.get("gz_sha256")) and digest(archive) == state["gz_sha256"]


def _hubs(settings, places, cell, folders, rows):
    """{archive: sha256} a solar system cell is made from, or {} where it flies itself;
    stops the cell when one of them is not finished or not this run's any more."""
    found = {}
    for hub in [] if rows else settings.made_from(cell, priced(places)):
        name = cell_name(hub)
        state = read_json(os.path.join(folders.state, name + ".json"), {})
        path = os.path.join(folders.cells, state.get("archive") or name)
        if state.get("rc") != 0 or not os.path.exists(path):
            raise _Stop(STOPPED, "it is made from %s, which is not finished; start the run "
                                 "again and it follows that" % name)
        if not _ours(path, state):
            raise _Stop(STOPPED, "it is made from %s, and that is not the file this run "
                                 "archived" % path)
        found[state["archive"]] = state["gz_sha256"]
    return found


def _model(settings, places, cell, folders, state, save, rows):
    """Run the model for this cell, unless its result is already waiting."""
    name = cell_name(cell)
    out = os.path.join(folders.out, name)
    result, log = os.path.join(out, RESULT), os.path.join(folders.logs, name + ".log")
    if state.get("rc") == 0 and os.path.exists(result):
        state.pop("stopped", None)      # killed between running and archiving
        save()
        return result
    made_from = _hubs(settings, places, cell, folders, rows)
    before = {k: v for k, v in state.items() if k != "attempts"}
    attempts = state.get("attempts", []) + ([before] if before else [])
    state.clear()
    if attempts:
        state["attempts"] = attempts
    state.update(started=now(), calc_version=calc_version(places.model),
                 destination=cell.destination, ore=cell.ore, search=cell.search)
    save()
    os.makedirs(out, exist_ok=True)
    os.makedirs(folders.logs, exist_ok=True)
    for left in os.listdir(out):            # a try that was ended leaves its own
        if left.endswith((".csv", ".json")):
            patiently(os.remove, os.path.join(out, left))
    job = {"model": places.model, "inputs": places.inputs, "output": out,
           "destination": cell.destination, "ore": cell.ore, "search": cell.search,
           "workers": settings.workers, "rows": rows, "binaries": binaries(places.model)}
    if made_from:
        job["hub_results"] = os.path.join(folders.cells, archive_name(
            cell._replace(destination="{}"), state["calc_version"], settings.label))
        state["made_from"] = made_from
    code, measured = launch(CHILD + [json.dumps(job)], log, settings.purpose == "timing")
    if code:
        state.update(finished=now(), rc=code, **measured)
        raise _Stop(code, "the model stopped with %d; see %s" % (code, log))
    why = doubt(log, name, result)
    moved = not why and changed(settings, places, read_json(folders.launch))
    if moved:
        why = "something changed while it ran: %s" % moved
    if why:
        state.update(finished=now(), **measured)
        raise _Stop(NOT_TRUSTED, why)
    said = warned(result)
    if said is not None:
        state["warnings"] = [warning["code"] for warning in said]
    state.update(finished=now(), rc=0, catalog_rows=_evaluated(log), **measured)
    save()
    return result


def _cell(settings, places, cell, folders, state, save, rows):
    """Everything between being asked for a cell and having it compared."""
    try:
        name = archive_name(cell, calc_version(places.model), settings.label)
    except ValueError as exc:
        raise _Stop(STOPPED, str(exc)) from exc
    final = os.path.join(folders.cells, name)
    reference = None if rows else _reference(settings, places, cell)
    if os.path.exists(final):
        if not _ours(final, state):
            raise _Stop(STOPPED, "%s is there already and is not this run's; "
                                 "a label gives this run's a name of its own" % final)
        state.pop("stopped", None)
    else:
        why = problem(settings, places, read_json(folders.launch))
        if why:
            raise _Stop(STOPPED, why)
        result = _model(settings, places, cell, folders, state, save, rows)
        os.makedirs(folders.cells, exist_ok=True)

        def note(got):
            """Record whose archive it is before it has its name."""
            state.update(got)
            save()
        try:
            economy = economy_of(result)
            if economy:
                state["economy"] = keep_economy(os.path.dirname(result), final, economy)
            keep_columns(result, final, KEPT)
            store(result, final, note)
        except ArchiveTaken:
            raise _Stop(STOPPED, "%s appeared while this cell ran" % final) from None
        except ArchiveDamaged as exc:
            raise _Stop(NOT_TRUSTED, str(exc)) from None
    state["archive"] = name
    save()
    against = _opened(settings, final) if rows else reference
    try:
        state["summary"] = summary(for_comparing(final))
        if against:
            if online_only(against):
                _fetch(against)
            state["compare"] = _compare(settings, against, _opened(settings, final))
            state["compared_with"] = os.path.basename(against)
    except CompareError as exc:
        raise _Stop(NOT_TRUSTED, "not compared: %s" % exc) from None


def run_cell(settings, places, cell, rows=0):
    """Run one cell of a run, or with `rows` a smoke test of it; the exit code."""
    folders = Folders(settings, places, smoke=bool(rows))
    if rows and os.path.isdir(folders.base):
        shutil.rmtree(folders.base)
    path = os.path.join(folders.state, cell_name(cell) + ".json")
    state = read_json(path, {})

    def save():
        """Write the state file."""
        write_json(path, state)
    code = DONE
    try:
        _cell(settings, places, cell, folders, state, save, rows)
    except _Stop as stop:
        code, state["stopped"] = stop.code, str(stop)
        print("%s stopped: %s" % (cell_name(cell), stop), flush=True)
    except Exception as exc:  # noqa: BLE001 - `status` is where the reason is looked for
        traceback.print_exc()
        code, state["stopped"] = FAILED, "%s: %s" % (type(exc).__name__, exc)
    save()
    if folders.ledger:
        new = not os.path.exists(folders.ledger)
        with patiently(lambda: open(folders.ledger, "a", newline="", encoding="utf-8")) as fh:
            rows_out = csv.writer(fh)
            if new:
                rows_out.writerow(["cell", "rc"])
            rows_out.writerow([cell_name(cell), code])
    return code
