"""Full runs of economicspace's Stage 4: checked, resumable, and recorded.

    py runs.py check NAME      everything a cell checks, and the size of the job
    py runs.py smoke NAME      the first cell, and any first_time one, on 200 rows, into scratch
    py runs.py start NAME      start it with no console; safe to repeat
    py runs.py status NAME     done, running, failed, and why
    py runs.py record NAME     write record.json; print the release note's table
    py runs.py publish NAME    put a recorded run on GitHub for anyone to download
    py runs.py compare OLD NEW compare two results directly

NAME is a folder in `runs/` holding a committed `run.toml`.  README.md has a
run from its first file to its release note.
"""
import argparse
import csv
import gzip
import json
import os
import subprocess
import sys
import threading

from quietqueue import Job, already_running, run_queue, supervise

from runtool.archive import for_comparing
from runtool.compare import CompareError, identical, paired
from runtool.guards import calc_version, problem, snapshot
from runtool.onecell import (Folders, Unreadable, now, read_json, run_cell,
                             write_json)
from runtool.places import fetch, find_places, online_only
from runtool.publish import (PublishError, archives, economies, notes, release, small_copies,
                             tag_of, write_down)
from runtool.record import RecordError, finished, make_record, release_note
from runtool.settings import (SettingsError, archive_name, cell_name, load,
                              reference_name)

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVER = "_drive_run.py"
SMOKE_ROWS = 200


def name_of(pid):
    """The run a driver process is on, read from its environment, or None."""
    import psutil
    try:
        return psutil.Process(pid).environ().get("SPACERUNS_RUN")
    except (psutil.Error, OSError):
        return None


def going():
    """(run, pid) of the driver that is running, or None."""
    pid = already_running(DRIVER, self_names=("runs.py",))
    return (name_of(pid) or "a run", pid) if pid else None


def cells_running():
    """(run, pid) of every process that is a cell: the model, or the job around it."""
    import psutil
    for proc in psutil.process_iter(["cmdline"]):
        words = [os.path.basename(w) for w in proc.info["cmdline"] or ()]
        job = "runs.py" in words and words[words.index("runs.py") + 1:][:1] == ["cell"]
        if job or "modelcell.py" in words:
            yield name_of(proc.pid) or "a run", proc.pid


def left_behind():
    """(run, pid) of a cell still going, or None.  Ending only the driver leaves
    one, and a second copy would write into the same folders."""
    return next(cells_running(), None)


def _settings(name):
    """A run's settings, by its name."""
    return load(os.path.join(HERE, "runs", name, "run.toml"))


def _ledger(folders):
    """The last exit code of each cell that has one."""
    if not os.path.exists(folders.ledger):
        return {}
    with open(folders.ledger, newline="", encoding="utf-8") as fh:
        return {row["cell"]: row["rc"] for row in csv.DictReader(fh)}


def _states(settings, folders):
    """What is known of each cell."""
    return {cell_name(c): read_json(os.path.join(folders.state, cell_name(c) + ".json"), {})
            for c in settings.queue()}


def check(settings, places):
    """Print what this run would do; whether it could."""
    folders = Folders(settings, places)
    states = _states(settings, folders)
    try:
        version = calc_version(places.model)
    except ValueError as exc:
        print("  PROBLEM  %s" % exc)
        return False
    left = [c for c in settings.queue() if not finished(states[cell_name(c)])]
    print("%s: %s" % (settings.name, settings.description))
    print("  %d cell%s, %d finished; calc %s; model %s"
          % (len(states), "" if len(states) == 1 else "s", len(states) - len(left),
             version, places.model))
    bad, away = [], []
    for cell in left:
        name = archive_name(cell, version, settings.label)
        print("  %s" % name)
        ours = states[cell_name(cell)].get("gz_sha256")
        if os.path.exists(os.path.join(places.cells, name)) and not ours:
            bad.append("%s is there already; a label gives this run's a name of its own" % name)
        if settings.compare_with:
            other = os.path.join(places.cells, reference_name(cell, settings.compare_with))
            if not settings.compares(cell):
                if os.path.exists(other):
                    bad.append("%s is there to compare with, and first_time says there is none"
                               % other)
                continue
            if not os.path.exists(other):
                bad.append("%s is not there to compare with" % other)
                continue
            if settings.compare == "paired":
                other = for_comparing(other)
            if online_only(other):
                away.append(os.path.getsize(other))
    if away:
        print("  comparing downloads %d online-only files, %.0f MB"
              % (len(away), sum(away) / 1e6))
        if not places.download:
            bad.append("downloading them needs --download")
    launched = read_json(folders.launch)
    kept = (launched or {}).get("cells", places.cells)
    if os.path.normcase(kept) != os.path.normcase(places.cells):
        bad.append("this run keeps its archives in another folder: --cells %s" % kept)
    why = left and problem(settings, places, launched)
    for line in bad + ([why] if why else []):
        print("  PROBLEM  %s" % line)
    if not bad and not why:
        print("  nothing stops it")
    return not bad and not why


def smoke(settings, places):
    """The first cell on a few rows, through every step, and the first of each
    destination flown for the first time; whether they worked."""
    cells = settings.queue()
    tried = [cells[0]] + [next(c for c in cells if c.destination == d)
                          for d in settings.first_time if d != cells[0].destination]
    for cell in tried:
        print("smoke test: %s, %d rows" % (cell_name(cell), SMOKE_ROWS), flush=True)
        code = run_cell(settings, places, cell, rows=SMOKE_ROWS)
        print("smoke test %s" % ("passed" if code == 0 else "FAILED with %d" % code))
        if code:
            return False
    return True


def _committed(settings, name="run.toml"):
    """Whether this file of the run is in git as it is on disk."""
    path = os.path.join("runs", settings.name, name)
    done = subprocess.run(["git", "status", "--porcelain", "--ignored", "--", path], cwd=HERE,
                          capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return done.returncode == 0 and not done.stdout.strip()


def _environment(settings, places):
    """The variables the driver and its cells read the run from."""
    return {"SPACERUNS_RUN": settings.name, "SPACERUNS_WORK": places.work,
            "ECONOMICSPACE_DIR": places.model, "SPACERUNS_INPUTS": places.inputs,
            "SPACERUNS_CELLS": places.cells,
            "SPACERUNS_DOWNLOAD": "1" if places.download else ""}


def start(settings, places):
    """Check, smoke, and leave the driver running; the exit code."""
    busy = going()
    if busy:
        print("%s is running, as pid %d; nothing started" % busy)
        return 1
    alone = left_behind()
    if alone:
        print("%s has a cell going, as pid %d, without its driver; nothing started. It "
              "finishes and is kept by itself: start again when `status` says it is done"
              % alone)
        return 1
    folders = Folders(settings, places)
    if all(finished(s) for s in _states(settings, folders).values()):
        print("%s is finished; `record` writes it down" % settings.name)
        return 0
    if not _committed(settings):
        print("commit runs/%s/run.toml first, so what was asked for is on record"
              % settings.name)
        return 1
    if not check(settings, places):
        return 1
    if not os.path.exists(folders.launch):
        if not smoke(settings, places):
            return 1
        write_json(folders.launch, {"at": now(), "cells": places.cells,
                                    **snapshot(settings, places)})
    os.makedirs(folders.run, exist_ok=True)
    os.environ.update(_environment(settings, places))
    pid = supervise(os.path.join(HERE, DRIVER), os.path.join(folders.run, "queue.log"),
                    cwd=HERE, self_names=("runs.py",))
    return 0 if pid else 1


def _quiet_python():
    """An interpreter that opens no console window.

    The driver has no console, so a console program it starts gets a new,
    visible one, and closing that window kills the cell.
    """
    quiet = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return quiet if os.path.exists(quiet) else sys.executable


def drive(watch=True):
    """Every outstanding cell, one job each; what the driver runs."""
    args = argparse.Namespace(economicspace=None, work=None,
                              inputs=os.environ.get("SPACERUNS_INPUTS"),
                              cells=os.environ.get("SPACERUNS_CELLS"),
                              download=bool(os.environ.get("SPACERUNS_DOWNLOAD")))
    settings = _settings(os.environ["SPACERUNS_RUN"])
    folders = Folders(settings, find_places(args, os.environ, HERE))
    states = _states(settings, folders)
    if watch:
        from quietqueue.memwatch import watch as sample
        os.makedirs(folders.logs, exist_ok=True)
        threading.Thread(target=sample, daemon=True, args=(
            os.path.join(folders.run, "memory.csv"), folders.logs)).start()
    jobs = [Job(cell_name(c), c.destination, c,
                [_quiet_python(), os.path.join(HERE, "runs.py"), "cell", settings.name,
                 cell_name(c)])
            for c in settings.queue() if not finished(states[cell_name(c)])]
    # No ledger: the states decide what is done, and two answers can disagree.
    return run_queue(jobs, "", key="cell", cwd=HERE, argv=[], unit="cell",
                     group_noun="destinations")


def status(settings, places):
    """Print where each cell is."""
    folders = Folders(settings, places)
    states, codes, busy = _states(settings, folders), _ledger(folders), going()
    alone = None if busy else left_behind()
    here = (busy or alone or [None])[0] == settings.name
    going_on = "not running"
    if here:
        going_on = ("running, as pid %d" % busy[1] if busy else
                    "no driver, and one cell going, as pid %d" % alone[1])
    print("%s: %d of %d cells finished; %s" % (
        settings.name, sum(map(finished, states.values())), len(states), going_on))
    for name, state in states.items():
        if finished(state):
            verdict = (state.get("compare") or {}).get("verdict")
            said = "done %s" % state["finished"] + (
                ", %s with %s" % (verdict, state["compared_with"]) if verdict else "")
        elif state.get("stopped"):
            said = "stopped, %s: %s" % (codes.get(name, "?"), state["stopped"])
        elif state.get("started"):
            said = "%s %s" % ("running since" if here else "interrupted; started",
                                    state["started"])
        else:
            said = "waiting"
        print("  %-36s %s" % (name, said))
    return 0


def record(settings, places):
    """Write record.json and print the release note's table; the exit code."""
    folders = Folders(settings, places)
    try:
        launched = read_json(folders.launch)
        if not launched:
            raise RecordError("%s was never started" % settings.name)
        got = make_record(settings, launched, _states(settings, folders))
    except RecordError as exc:
        print(exc)
        return 1
    write_json(os.path.join(HERE, "runs", settings.name, "record.json"), got)
    print(release_note(got))
    return 0


def publish(settings, places, dry_run):
    """Put a recorded run on GitHub, or only get it ready; the exit code."""
    path = os.path.join(HERE, "runs", settings.name, "record.json")
    got = read_json(path)
    if not got or not _committed(settings, "record.json"):
        print("%s has no record in git yet: `record` writes it, and it goes on main first"
              % settings.name)
        return 1
    folder = os.path.join(Folders(settings, places).run, "publish")
    try:
        whole = archives(got, places)
        small = small_copies(got, places, folder)
        economy = economies(got, places)
        files = whole + small + economy
        files += write_down(got, path, files, folder)
        text = os.path.join(folder, "notes.md")
        with open(text, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(notes(got, whole, small, economy))
        size = sum(os.path.getsize(p) for p, _ in files) / 1e6
        print("%s: %d files, %.0f MB; its text is %s" % (tag_of(settings.name), len(files),
                                                          size, text))
        if not dry_run:
            commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, text=True,
                                    capture_output=True, check=True).stdout.strip()
            print(release(HERE, tag_of(settings.name), "%s: %s" % (settings.name, got["campaign"]),
                          text, files, commit))
    except (PublishError, OSError) as exc:
        print(exc)
        return 1
    return 0


def compare(args):
    """Print a comparison of two results as JSON; the exit code."""
    gone = [p for p in (args.old, args.new) if not os.path.isfile(p)]
    if gone:
        print("there is no %s" % " and no ".join(gone))
        return 1
    if not args.identical:
        args.old, args.new = for_comparing(args.old), for_comparing(args.new)
    away = [p for p in (args.old, args.new) if online_only(p)]
    if away and not args.download:
        print("online-only, so comparing downloads %.0f MB and needs --download: %s"
              % (sum(map(os.path.getsize, away)) / 1e6, ", ".join(away)))
        return 1
    try:
        for path in away:
            fetch(path)
    except OSError as exc:
        print("cannot download %s: %s" % (path, exc))
        return 1
    try:
        if args.identical:
            old, new = (gzip.open(p, "rb") if p.endswith(".gz") else open(p, "rb")
                        for p in (args.old, args.new))
            with old, new:
                got = identical(old, new)
        else:
            got = paired(args.old, args.new)
    except CompareError as exc:
        print("cannot compare: %s" % exc)
        return 1
    print(json.dumps(got, indent=1))
    return 0


def _parser():
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name, does in (("check", "say what it would do, and what stops it"),
                       ("smoke", "run its first cell, and any first_time one, on %d rows"
                                 % SMOKE_ROWS),
                       ("start", "start or resume it, with no console"),
                       ("status", "say where each cell is"),
                       ("record", "write record.json, once every cell is done"),
                       ("publish", "put a recorded run on GitHub for anyone to download"),
                       ("cell", None)):
        # `cell` is what the driver runs, not a command to type.
        sub = commands.add_parser(name, **({"help": does} if does else {}))
        sub.add_argument("name", metavar="NAME", help="a folder in runs/")
        if name == "cell":
            sub.add_argument("cell")
        if name == "publish":
            sub.add_argument("--dry-run", action="store_true",
                             help="get every file and the text ready, and send nothing")
        for flag, what in (
                ("economicspace", "the model (ECONOMICSPACE_DIR, or the folder beside this)"),
                ("inputs", "the catalogs and tables (<economicspace>/asteroid_pipeline)"),
                ("cells", "the archives (<economicspace>/campaign/cells)"),
                ("work", "scratch, outside any synced folder (SPACERUNS_WORK)")):
            sub.add_argument("--" + flag, metavar="PATH", help=what)
        sub.add_argument("--download", action="store_true",
                         help="allow online-only archives to be downloaded")
    sub = commands.add_parser("compare", help="compare two results")
    sub.add_argument("old", metavar="OLD")
    sub.add_argument("new", metavar="NEW")
    sub.add_argument("--identical", action="store_true", help="row by row, not body by body")
    sub.add_argument("--download", action="store_true",
                     help="allow online-only archives to be downloaded")
    return ap


def main(argv=None):
    """Run one command; the exit code."""
    args = _parser().parse_args(argv)
    if args.command == "compare":
        return compare(args)
    if args.command == "cell":
        args.inputs = args.inputs or os.environ.get("SPACERUNS_INPUTS")
        args.cells = args.cells or os.environ.get("SPACERUNS_CELLS")
        args.download = args.download or bool(os.environ.get("SPACERUNS_DOWNLOAD"))
    try:
        return _on_a_run(args, _settings(args.name))
    except (SettingsError, Unreadable) as exc:
        print(exc)
        return 1


def _on_a_run(args, settings):
    """Run one of the commands that take a run; the exit code."""
    places = find_places(args, os.environ, HERE)
    if args.command == "check":
        return 0 if check(settings, places) else 1
    if args.command == "smoke":
        return 0 if check(settings, places) and smoke(settings, places) else 1
    if args.command == "cell":
        wanted = {cell_name(c): c for c in settings.queue()}
        return run_cell(settings, places, wanted[args.cell])
    if args.command == "publish":
        return publish(settings, places, args.dry_run)
    return {"start": start, "status": status, "record": record}[args.command](settings, places)


if __name__ == "__main__":
    if sys.stdout is None:          # pythonw, under the driver: nowhere to print
        sys.stdout = sys.stderr = open(os.devnull, "w")
    sys.exit(main())
