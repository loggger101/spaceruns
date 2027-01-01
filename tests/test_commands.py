"""The commands, with no model and nothing detached."""
import csv
import gzip
import json
import os
import subprocess
import sys

import pytest

import runs
from runtool import guards, onecell
from runtool.archive import columns_of

TOML = '''description = "a test"
commit = "0b099a3"
destinations = ["geo", "leo"]
cells = ["benef/on"]
purpose = "results"
compare_with = "%s"
'''
GEO, LEO = "geo__benef__search-on", "leo__benef__search-on"
HEAD = "designation,total_cost_usd,gross_value_usd,pipeline_version\r\n"


class Desk:
    """A `spaceruns` of its own, a model that is only two empty files, and a
    note of anything that would have been started."""

    def __init__(self, tmp_path, monkeypatch):
        """Everything passes until a test says otherwise."""
        self.here, self.patch = tmp_path / "spaceruns", monkeypatch
        self.model = tmp_path / "economicspace"
        (self.model / "modules").mkdir(parents=True)
        (self.model / "campaign" / "cells").mkdir(parents=True)
        (self.model / "master.py").write_text('MASTER_VERSION = "1.102.0"\n')
        (self.model / "modules" / "calc.py").write_text(
            'class C:\n    pipeline_version: str = "1.50.0"\n')
        (self.model / "modules" / "mineral_value.py").write_text(
            'class C:\n    price_release: str = "prices-1"\n')
        (self.model / "modules" / "catalog.py").write_text(
            'class C:\n    catalog_release: str = "data-1"\n')
        (self.model / "requirements.txt").write_text(
            "spacecost @ git+https://github.com/x/spacecost@v0.24.0\n")
        self.work, self.started, self.smoked = tmp_path / "work", [], []
        monkeypatch.setattr(runs, "HERE", str(self.here))
        monkeypatch.setattr(runs, "supervise",
                            lambda target, log, **k: self.started.append(
                                (os.path.basename(target), dict(os.environ))) or 4321)
        monkeypatch.setattr(runs, "going", lambda: None)
        monkeypatch.setattr(runs, "left_behind", lambda: None)
        monkeypatch.setattr(runs, "problem", lambda s, p, launched: None)
        monkeypatch.setattr(runs, "snapshot", lambda s, p: {
            "run_toml": s.digest, "packages": {}, "binaries": {}, "inputs": {},
            "model": {"master_version": "1.102.0", "pins": {"spacecost": "v0.24.0"}}})
        monkeypatch.setattr(runs, "run_cell", self.smoke)
        # `start` sets these for the driver it leaves.  Setting each first makes
        # monkeypatch put back an unset one, which `delenv` alone does not.
        for key in ("ECONOMICSPACE_DIR", "SPACERUNS_RUN", "SPACERUNS_WORK",
                    "SPACERUNS_INPUTS", "SPACERUNS_CELLS", "SPACERUNS_DOWNLOAD"):
            monkeypatch.setenv(key, "")
            monkeypatch.delenv(key)
        self.smoke_code = 0
        self.ask()

    def smoke(self, settings, places, cell, rows=0):
        """Stands for running a cell."""
        self.smoked.append((cell.destination, rows))
        return self.smoke_code

    def ask(self, compare_with="", commit=True):
        """Write, and commit, run15's run.toml."""
        folder = self.here / "runs" / "run15"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "run.toml").write_text(TOML % compare_with, encoding="utf-8")
        if commit:
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x", "--allow-empty"]):
                subprocess.run(git + args, cwd=self.here, check=True, capture_output=True)

    def say(self, *words):
        """Run a command; its exit code."""
        return runs.main([*words, "--work", str(self.work)])

    def finish(self, name, code=0, **state):
        """Leave a cell as its job would have."""
        base = self.work / "run15"
        (base / "state").mkdir(parents=True, exist_ok=True)
        new = not (base / "cells.csv").exists()
        with open(base / "cells.csv", "a", newline="") as fh:
            rows = csv.writer(fh)
            if new:
                rows.writerow(["cell", "rc"])
            rows.writerow([name, code])
        archive = name + "__calc-1.50.0.csv.gz"
        kept = {"rc": 0, "archive": archive, "csv_sha256": "a", "gz_sha256": "b",
                "started": "2026-12-24 01:00:00", "finished": "2026-12-24 02:00:00",
                "calc_version": "1.50.0", "wall_s": None, "catalog_rows": 5,
                "summary": {"rows_out": 1, "winner": "A1", "best_obj": 4.0, "median_obj": 5.0}}
        if code:
            kept = {}
        (base / "state" / (name + ".json")).write_text(json.dumps({**kept, **state}))

    def reference(self, name, suffix):
        """An archive to compare with."""
        path = self.model / "campaign" / "cells" / ("%s__%s.csv.gz" % (name, suffix))
        with gzip.open(path, "wb") as fh:
            fh.write((HEAD + "A1,2,1,1\r\n").encode())
        return str(path)

    @staticmethod
    def shrink(path):
        """Leave an archive's small copy, and of the archive only its name."""
        os.makedirs(os.path.dirname(columns_of(path)), exist_ok=True)
        os.replace(path, columns_of(path))
        with open(path, "wb") as fh:
            fh.write(b"not on this disk")


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A run15 that is ready to start."""
    return Desk(tmp_path, monkeypatch)


def test_check_runs_nothing(desk, capsys):
    """`check` names every archive and starts, smokes and writes nothing."""
    assert desk.say("check", "run15") == 0
    said = capsys.readouterr().out
    assert GEO + "__calc-1.50.0.csv.gz" in said and "2 cells" in said
    assert desk.started == [] and desk.smoked == [] and not desk.work.exists()
    assert said.isascii()


def test_a_run_of_one_cell_is_one_cell(desk, capsys):
    """Not `1 cells`."""
    path = desk.here / "runs" / "run15" / "run.toml"
    path.write_text(path.read_text().replace('"geo", "leo"', '"geo"'))
    assert desk.say("check", "run15") == 0
    assert " 1 cell, 0 finished" in capsys.readouterr().out


def test_check_exits_1_on_a_problem(desk, capsys):
    """What a guard says is printed, and the code is 1."""
    desk.patch.setattr(runs, "problem", lambda s, p, launched: "pandas moved")
    assert desk.say("check", "run15") == 1
    assert "pandas moved" in capsys.readouterr().out


def test_check_names_an_engine_of_another_release(desk, capsys, monkeypatch):
    """No archive has a name without the pinned engine; say so, no traceback."""
    def wrong(_model):
        """What `guards.calc_version` does then."""
        raise ValueError("spacemission is v0.2.0 here, and this checkout pins v0.1.0")
    monkeypatch.setattr(runs, "calc_version", wrong)
    assert desk.say("check", "run15") == 1
    assert "PROBLEM  spacemission is v0.2.0 here" in capsys.readouterr().out


def test_check_exits_1_on_a_taken_name(desk, capsys):
    """An archive name in use is found before the run."""
    desk.reference(LEO, "calc-1.50.0")
    assert desk.say("check", "run15") == 1
    assert LEO + "__calc-1.50.0.csv.gz" in capsys.readouterr().out


def test_check_exits_1_on_a_missing_reference(desk, capsys):
    """So is an archive to compare with that is not there."""
    desk.ask("calc-1.49.0")
    desk.reference(GEO, "calc-1.49.0")
    assert desk.say("check", "run15") == 1
    assert LEO + "__calc-1.49.0.csv.gz" in capsys.readouterr().out


def test_check_says_how_much_would_be_downloaded(desk, capsys):
    """Online-only references are sized, and need `--download`."""
    desk.ask("calc-1.49.0")
    for name in (GEO, LEO):
        with open(desk.reference(name, "calc-1.49.0"), "ab") as fh:
            fh.write(b"\0" * 3_000_000)
    desk.patch.setattr(runs, "online_only", lambda path: True)
    assert desk.say("check", "run15") == 1
    said = capsys.readouterr().out
    assert "6 MB" in said and "--download" in said
    assert desk.say("check", "run15", "--download") == 0
    assert "6 MB" in capsys.readouterr().out


def test_check_counts_the_small_copies(desk, capsys):
    """Missions are compared from those, so the archives stay in the cloud."""
    desk.ask("calc-1.49.0")
    away = [desk.reference(name, "calc-1.49.0") for name in (GEO, LEO)]
    desk.patch.setattr(runs, "online_only", lambda path: path in away)
    assert desk.say("check", "run15") == 1
    for path in away:
        desk.shrink(path)
    capsys.readouterr()
    assert desk.say("check", "run15") == 0
    assert "download" not in capsys.readouterr().out


def test_a_bad_run_toml_is_an_answer_not_a_traceback(desk, capsys):
    """A wrong file and a wrong name are both explained."""
    (desk.here / "runs" / "run15" / "run.toml").write_text('commit = "main"\n')
    assert desk.say("check", "run15") == 1
    assert "commit" in capsys.readouterr().out
    assert desk.say("check", "run99") == 1


def test_smoke_runs_the_first_cell(desk):
    """`smoke` runs the first cell on 200 rows and starts nothing."""
    assert desk.say("smoke", "run15") == 0
    assert desk.smoked == [("geo", 200)] and desk.started == []


def test_smoke_runs_a_first_time_destination_too(desk):
    """Nothing has shown yet that the model can fly it."""
    desk.ask("calc-1.49.0")
    desk.reference(GEO, "calc-1.49.0")
    path = desk.here / "runs" / "run15" / "run.toml"
    path.write_text(path.read_text() + 'first_time = ["leo"]\n')
    assert desk.say("smoke", "run15") == 0
    assert desk.smoked == [("geo", 200), ("leo", 200)]


def test_start(desk):
    """`start` smokes, notes what was launched, and starts the driver detached."""
    assert desk.say("start", "run15") == 0
    assert desk.smoked == [("geo", 200)]
    (target, env), = desk.started
    assert target == "_drive_run.py" and env["SPACERUNS_RUN"] == "run15"
    assert env["SPACERUNS_WORK"] == str(desk.work)
    launched = json.loads((desk.work / "run15" / "launch.json").read_text())
    assert launched["run_toml"] and launched["at"]


def test_start_smokes_first(desk, capsys):
    """A failed smoke test starts nothing and notes nothing."""
    desk.smoke_code = 4
    assert desk.say("start", "run15") == 1
    assert desk.started == [] and not (desk.work / "run15" / "launch.json").exists()


def test_start_checks_before_it_smokes(desk):
    """A guard's problem comes before any model run."""
    desk.patch.setattr(runs, "problem", lambda s, p, launched: "pandas moved")
    assert desk.say("start", "run15") == 1
    assert desk.smoked == [] and desk.started == []


def test_start_wants_run_toml_committed(desk, capsys):
    """An uncommitted run.toml is not started."""
    desk.ask("calc-1.49.0", commit=False)
    assert desk.say("start", "run15") == 1
    assert "commit" in capsys.readouterr().out and desk.started == []


def test_start_twice_starts_once(desk, capsys):
    """While a run is going, a second start names it and stops."""
    desk.patch.setattr(runs, "going", lambda: ("run14", 99))
    assert desk.say("start", "run15") == 1
    said = capsys.readouterr().out
    assert "run14" in said and "99" in said
    assert desk.started == [] and desk.smoked == []


def test_starting_again_keeps_the_first_launch(desk):
    """A resumed run is held to what it was launched with."""
    assert desk.say("start", "run15") == 0
    path = desk.work / "run15" / "launch.json"
    first = path.read_text()
    desk.finish(GEO)
    desk.patch.setattr(runs, "snapshot", lambda s, p: {"other": 1})
    assert desk.say("start", "run15") == 0
    assert path.read_text() == first and len(desk.started) == 2
    assert desk.smoked == [("geo", 200)]


def test_starting_again_wants_the_same_archives_folder(desk, tmp_path, capsys):
    """Half a run's archives in another folder is not found out until `record`."""
    kept = str(tmp_path / "kept")
    assert desk.say("start", "run15", "--cells", kept) == 0
    capsys.readouterr()
    assert desk.say("start", "run15") == 1
    assert "--cells %s" % kept in capsys.readouterr().out and len(desk.started) == 1
    assert desk.say("start", "run15", "--cells", kept) == 0 and len(desk.started) == 2


def test_a_state_file_that_is_not_json_is_named(desk, capsys):
    """A power cut can leave one empty."""
    desk.finish(GEO)
    path = desk.work / "run15" / "state" / (GEO + ".json")
    path.write_text("")
    assert desk.say("status", "run15") == 1
    assert str(path) in capsys.readouterr().out


def test_a_finished_run_is_not_started(desk, capsys):
    """With every cell done there is nothing to start."""
    for name in (GEO, LEO):
        desk.finish(name)
    assert desk.say("start", "run15") == 0
    assert desk.started == [] and "finished" in capsys.readouterr().out


def test_driver_skips_finished_cells(desk, monkeypatch, capfd):
    """The driver runs only the cells the ledger does not have."""
    desk.finish(GEO)
    import quietqueue.runner
    ran = []
    monkeypatch.setattr(quietqueue.runner.subprocess, "call",
                        lambda command, cwd=None: ran.append(command) or 0)
    monkeypatch.setenv("SPACERUNS_RUN", "run15")
    monkeypatch.setenv("SPACERUNS_WORK", str(desk.work))
    assert runs.drive(watch=False) == 0
    assert [c[-1] for c in ran] == [LEO]


def test_a_stopped_guard_fails_every_later_cell_fast(desk, monkeypatch):
    """A guard's stop repeats per cell; no model runs."""
    monkeypatch.setattr(runs, "run_cell", onecell.run_cell)
    monkeypatch.setattr(onecell, "problem", lambda s, p, launched: "pandas moved")
    monkeypatch.setattr(onecell, "launch", lambda *a: pytest.fail("the model ran"))
    for name in (GEO, LEO):
        assert desk.say("cell", "run15", name) == 3
    with open(desk.work / "run15" / "cells.csv", newline="") as fh:
        assert [(r["cell"], r["rc"]) for r in csv.DictReader(fh)] == [(GEO, "3"), (LEO, "3")]


def test_status_names_the_reason(desk, capsys):
    """`status` says why a cell stopped."""
    desk.finish(GEO)
    desk.finish(LEO, 3, stopped="pandas moved")
    assert desk.say("status", "run15") == 0
    said = capsys.readouterr().out
    assert "1 of 2" in said and "pandas moved" in said and "not running" in said


def test_status_of_a_running_cell(desk, capsys):
    """`status` says which cell is running and which wait."""
    desk.patch.setattr(runs, "going", lambda: ("run15", 99))
    (desk.work / "run15" / "state").mkdir(parents=True)
    (desk.work / "run15" / "state" / (GEO + ".json")).write_text(
        '{"started": "2026-12-24 01:00:00"}')
    assert desk.say("status", "run15") == 0
    said = capsys.readouterr().out
    assert "running since 2026-12-24 01:00:00" in said and "waiting" in said


def test_record(desk, capsys):
    """`record` refuses an unfinished run, then writes the pins and the note."""
    assert desk.say("start", "run15") == 0
    capsys.readouterr()
    desk.finish(GEO)
    assert desk.say("record", "run15") == 1
    assert LEO in capsys.readouterr().out
    desk.finish(LEO)
    # A release pulled between finishing and recording is not what ran.
    (desk.model / "master.py").write_text('MASTER_VERSION = "9.9.9"\n')
    (desk.model / "requirements.txt").write_text(
        "spacecost @ git+https://github.com/x/spacecost@v9.9.9\n")
    assert desk.say("record", "run15") == 0
    record = json.loads((desk.here / "runs" / "run15" / "record.json").read_text())
    assert record["pins"] == {"spacecost": "v0.24.0"}
    assert record["master_version"] == "1.102.0"
    assert "| `%s` |" % GEO in capsys.readouterr().out


def test_compare(desk, capsys):
    """`compare` prints a paired result, or a row by row verdict."""
    a, b = desk.reference(GEO, "one"), desk.reference(GEO, "two")
    assert runs.main(["compare", a, b]) == 0
    assert json.loads(capsys.readouterr().out)["paired_median"] == 1.0
    assert runs.main(["compare", a, b, "--identical"]) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "IDENTICAL"


def test_compare_names_a_file_that_is_not_there(desk, capsys):
    """An answer, not a traceback."""
    a = desk.reference(GEO, "one")
    assert runs.main(["compare", a, a + "x"]) == 1
    assert a + "x" in capsys.readouterr().out


def test_compare_does_not_download_unasked(desk, capsys):
    """An online-only archive is not fetched unasked."""
    a = desk.reference(GEO, "one")
    desk.patch.setattr(runs, "online_only", lambda path: True)
    assert runs.main(["compare", a, a]) == 1
    assert "--download" in capsys.readouterr().out


def test_compare_opens_the_small_copies(desk, capsys):
    """But a row by row comparison needs the archives themselves."""
    a, b = desk.reference(GEO, "one"), desk.reference(GEO, "two")
    for path in (a, b):
        desk.shrink(path)
    desk.patch.setattr(runs, "online_only", lambda path: path in (a, b))
    assert runs.main(["compare", a, b]) == 0
    assert json.loads(capsys.readouterr().out)["paired_median"] == 1.0
    assert runs.main(["compare", a, b, "--identical"]) == 1
    assert "--download" in capsys.readouterr().out


def test_the_other_run_is_named_from_its_process():
    """Asking about a process that is not a run is safe."""
    assert runs.name_of(os.getpid()) is None or isinstance(runs.name_of(os.getpid()), str)
    assert guards.free_gb(os.getcwd()) > 0


def test_a_cell_whose_driver_is_gone_is_not_run_twice(desk, capsys):
    """Ending only the driver leaves the cell going; a second one would share
    its folders."""
    desk.patch.setattr(runs, "left_behind", lambda: ("run15", 77))
    assert desk.say("start", "run15") == 1
    assert "77" in capsys.readouterr().out
    assert desk.started == [] and desk.smoked == []
    (desk.work / "run15" / "state").mkdir(parents=True)
    (desk.work / "run15" / "state" / (GEO + ".json")).write_text(
        '{"started": "2026-12-24 01:00:00"}')
    assert desk.say("status", "run15") == 0
    said = capsys.readouterr().out
    assert "77" in said and "running since 2026-12-24 01:00:00" in said
    assert "not running" not in said


@pytest.mark.parametrize("script,words,found", [
    ("modelcell.py", ["{}"], True), ("runs.py", ["cell", "run15", GEO], True),
    ("runs.py", ["status", "run15"], False)])
def test_left_behind_finds_a_cell_by_its_process(tmp_path, script, words, found):
    """The model and the job around it, and not another command."""
    path = tmp_path / script
    path.write_text("import sys\nprint('up', flush=True)\nsys.stdin.read()\n")
    child = subprocess.Popen([sys.executable, str(path), *words], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, env=dict(os.environ, SPACERUNS_RUN="run15"))
    try:
        assert child.stdout.readline().strip() == b"up"
        pids = {pid for _run, pid in runs.cells_running()}
        assert (child.pid in pids) == found
        assert not found or ("run15", child.pid) in list(runs.cells_running())
    finally:
        child.communicate()


def test_the_state_says_what_is_done_not_the_ledger(desk, monkeypatch):
    """A cell the ledger calls done and its state does not is run."""
    desk.finish(GEO)
    desk.finish(LEO)
    desk.finish(LEO, 3, stopped="appeared while this cell ran")
    import quietqueue.runner
    ran = []
    monkeypatch.setattr(quietqueue.runner.subprocess, "call",
                        lambda command, cwd=None: ran.append(command) or 0)
    monkeypatch.setenv("SPACERUNS_RUN", "run15")
    monkeypatch.setenv("SPACERUNS_WORK", str(desk.work))
    assert runs.drive(watch=False) == 0
    assert [c[-1] for c in ran] == [LEO]


def test_status_says_when_a_result_is_not_identical(desk, capsys):
    """`done` alone would read as proved."""
    desk.finish(GEO, compare={"verdict": "DIFFER", "rows_differ": 3}, compared_with="x.csv.gz")
    desk.finish(LEO, compare={"verdict": "IDENTICAL"}, compared_with="y.csv.gz")
    assert desk.say("status", "run15") == 0
    geo, leo = capsys.readouterr().out.splitlines()[1:]
    assert "DIFFER" in geo and "x.csv.gz" in geo and "IDENTICAL" in leo


def test_check_takes_a_first_time_destination(desk, capsys):
    """It wants no archive of it, and says so where there is one after all."""
    desk.ask("calc-1.49.0")
    desk.reference(GEO, "calc-1.49.0")
    path = desk.here / "runs" / "run15" / "run.toml"
    path.write_text(path.read_text() + 'first_time = ["leo"]\n')
    assert desk.say("check", "run15") == 0
    desk.reference(LEO, "calc-1.49.0")
    capsys.readouterr()
    assert desk.say("check", "run15") == 1
    assert "first_time" in capsys.readouterr().out
