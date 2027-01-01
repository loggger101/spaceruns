"""One cell, with a stand-in for the model: a script that writes a result."""
import csv
import gzip
import json
import os
import sys

import pytest

from runtool import onecell
from runtool.archive import digest
from runtool.onecell import run_cell
from runtool.places import Places
from runtool.settings import Cell, Settings

CELL = Cell("geo", "benef", "on")
NAME = "geo__benef__search-on"
ARCHIVE = NAME + "__calc-1.50.0.csv.gz"
HEAD = "designation,total_cost_usd,gross_value_usd,settle_repairs,pipeline_version\r\n"
OLD = HEAD + "A1,200,100,0,1.49.0\r\nB2,300,100,0,1.49.0\r\n"
NEW = HEAD + "A1,100,100,0,1.50.0\r\nB2,300,100,0,1.50.0\r\n"
GOOD_LOG = "Evaluating 1,234 asteroids\nRust: on (ECONOMICSPACE_RUST=1)\nCELL DONE %s rows 2\n" % NAME

CHILD = '''
import json, os, sys
job = json.loads(sys.argv[1])
with open(os.path.join(%(folder)r, "ran.txt"), "a") as fh:
    fh.write(json.dumps(job) + "\\n")
if %(write)r:
    with open(os.path.join(job["output"], "profitability_catalog.csv"), "wb") as fh:
        fh.write(%(result)r.encode())
if %(manifest)r is not None:
    with open(os.path.join(job["output"], "profitability_catalog.manifest.json"), "w") as fh:
        json.dump(%(manifest)r, fh)
sys.stdout.write(%(log)r)
sys.exit(%(code)d)
'''


class World:
    """A run's folders, and a child whose behaviour a test may change."""

    def __init__(self, tmp_path, monkeypatch):
        """Everything a clean cell needs."""
        self.folder, self.patch = tmp_path, monkeypatch
        for name in ("cells", "work", "in"):
            (tmp_path / name).mkdir()
        self.settings = Settings("run15", "d", "0b099a3", ("geo",), ("benef/on",),
                                 "results", "", "", "paired", 3, "digest")
        self.places = Places(str(tmp_path / "model"), str(tmp_path / "in"),
                             str(tmp_path / "cells"), str(tmp_path / "work"))
        monkeypatch.setattr(onecell, "problem", lambda s, p, launched: None)
        monkeypatch.setattr(onecell, "changed", lambda s, p, launched: None)
        monkeypatch.setattr(onecell, "calc_version", lambda model: "1.50.0")
        monkeypatch.setattr(onecell, "binaries", lambda model: ["es_core"])
        monkeypatch.setattr(onecell, "priced", lambda places: {
            "geo", "leo", "earth_surface", "solar_system"})
        self.child()

    def child(self, result=NEW, log=GOOD_LOG, code=0, write=True, manifest=None):
        """What the stand-in model does."""
        path = self.folder / "child.py"
        path.write_text(CHILD % {"folder": str(self.folder), "result": result, "log": log,
                                 "code": code, "write": write, "manifest": manifest},
                        encoding="utf-8")
        self.patch.setattr(onecell, "CHILD", [sys.executable, "-u", str(path)])

    def set(self, **changes):
        """The settings with some changed."""
        import dataclasses
        self.settings = dataclasses.replace(self.settings, **changes)

    def run(self, **given):
        """Run the cell; the exit code."""
        return run_cell(self.settings, self.places, CELL, **given)

    @property
    def ran(self):
        """The jobs the child was given, one per start."""
        path = self.folder / "ran.txt"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    @property
    def state(self):
        """The cell's state file."""
        path = self.folder / "work" / "run15" / "state" / (NAME + ".json")
        return json.loads(path.read_text(encoding="utf-8"))

    @property
    def archive(self):
        """The cell's archive."""
        return self.folder / "cells" / ARCHIVE

    @property
    def ledger(self):
        """(cell, rc) rows the queue reads."""
        path = self.folder / "work" / "run15" / "cells.csv"
        with open(path, newline="", encoding="utf-8") as fh:
            return [(r["cell"], r["rc"]) for r in csv.DictReader(fh)]


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A clean run."""
    return World(tmp_path, monkeypatch)


def test_a_clean_cell(world):
    """The job the model gets, the archive it leaves and the state that says so."""
    assert world.run() == 0
    assert gzip.decompress(world.archive.read_bytes()).decode() == NEW
    job, = world.ran
    assert (job["destination"], job["ore"], job["search"], job["workers"], job["rows"]) == (
        "geo", "benef", "on", 3, 0)
    assert job["inputs"] == world.places.inputs and world.places.work in job["output"]
    assert job["binaries"] == ["es_core"]
    assert world.state["rc"] == 0 and world.state["archive"] == ARCHIVE
    assert world.state["calc_version"] == "1.50.0"
    assert (world.state["summary"]["winner"], world.state["summary"]["best_obj"]) == ("A1", 1.0)
    assert world.ledger == [(NAME, "0")] and world.state["catalog_rows"] == 1234
    assert not os.path.exists(os.path.join(job["output"], "profitability_catalog.csv"))


def test_it_is_compared(world):
    """A cell is paired with the archive its run names."""
    world.set(compare_with="calc-1.49.0")
    with gzip.open(world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz"), "wb") as fh:
        fh.write(OLD.encode())
    assert world.run() == 0
    assert (world.state["compare"]["better"], world.state["compare"]["worse"]) == (1, 0)
    assert world.state["compared_with"] == NAME + "__calc-1.49.0.csv.gz"


def small(path):
    """An archive's small copy."""
    return path.parent / "columns" / path.name


def test_a_cell_leaves_its_small_copy(world):
    """Every column of this result is one a comparison reads."""
    assert world.run() == 0
    assert gzip.decompress(small(world.archive).read_bytes()) == NEW.encode()
    assert sorted(p.name for p in (world.folder / "cells").iterdir()) == ["columns", ARCHIVE]


def test_the_small_copy_is_what_is_downloaded_and_read(world, monkeypatch):
    """A comparison of missions leaves an online-only archive where it is."""
    world.set(compare_with="calc-1.49.0")
    ref = world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz")
    ref.write_bytes(b"not on this disk")
    small(ref).parent.mkdir()
    small(ref).write_bytes(gzip.compress(OLD.encode()))
    monkeypatch.setattr(onecell, "online_only", lambda path: path == str(ref))
    assert world.run() == 0
    assert world.state["compare"]["better"] == 1
    assert world.state["compared_with"] == ref.name


def test_row_by_row_reads_the_whole_archives(world):
    """The small copies cannot say that two results are identical."""
    def told(kg):
        """A result with a column the small copy leaves out."""
        return NEW.replace("\r\n", ",%s\r\n" % kg).replace(kg, "rig_kg", 1)
    world.set(compare_with="calc-1.49.0", compare="identical")
    world.child(result=told("7"))
    ref = world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz")
    ref.write_bytes(gzip.compress(told("8").encode()))
    small(ref).parent.mkdir()
    small(ref).write_bytes(gzip.compress(NEW.encode()))
    assert world.run() == 0
    assert list(world.state["compare"]["columns_differ"]) == ["rig_kg"]
    assert b"rig_kg" not in gzip.decompress(small(world.archive).read_bytes())


def test_a_small_copy_without_its_archive_is_not_compared_with(world):
    """The archive is the record; the copy only stands in for it."""
    world.set(compare_with="calc-1.49.0")
    ref = world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz")
    small(ref).parent.mkdir()
    small(ref).write_bytes(gzip.compress(OLD.encode()))
    assert world.run() == 3 and "not there" in world.state["stopped"]


def test_it_is_compared_row_by_row(world):
    """Or compared for identity, when the run asks that."""
    world.set(compare_with="calc-1.49.0", compare="identical")
    with gzip.open(world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz"), "wb") as fh:
        fh.write(OLD.encode())
    assert world.run() == 0
    assert world.state["compare"]["verdict"] == "DIFFER"


def test_a_missing_reference_stops_before_the_child_runs(world):
    """It is not found out hours later."""
    world.set(compare_with="calc-1.49.0")
    assert world.run() == 3 and world.ran == []
    assert "calc-1.49.0" in world.state["stopped"]


def test_reference_online_only_needs_download(world, monkeypatch):
    """Fetching from the cloud is asked for, not assumed."""
    world.set(compare_with="calc-1.49.0")
    ref = world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz")
    with gzip.open(ref, "wb") as fh:
        fh.write(OLD.encode())
    monkeypatch.setattr(onecell, "online_only", lambda path: path == str(ref))
    assert world.run() == 3 and world.ran == []
    assert "--download" in world.state["stopped"]
    world.places = world.places._replace(download=True)
    fetched = []
    monkeypatch.setattr(onecell, "fetch", fetched.append)
    assert world.run() == 0
    assert fetched == [str(ref)]


def test_a_reference_that_will_not_download_keeps_the_result(world, monkeypatch):
    """The cell is archived, says so, and is only compared when started again."""
    world.set(compare_with="calc-1.49.0")
    ref = world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz")
    with gzip.open(ref, "wb") as fh:
        fh.write(OLD.encode())
    world.places = world.places._replace(download=True)
    monkeypatch.setattr(onecell, "online_only", lambda path: path == str(ref))

    def refuse(_path):
        """OneDrive, for as long as it was asked."""
        raise OSError(22, "Invalid argument")
    monkeypatch.setattr(onecell, "fetch", refuse)
    assert world.run() == 3
    said = world.state["stopped"]
    assert ref.name in said and "Invalid argument" in said and "again" in said
    assert world.archive.exists() and len(world.ran) == 1
    monkeypatch.setattr(onecell, "fetch", lambda path: None)
    assert world.run() == 0 and len(world.ran) == 1
    assert world.state["compare"] and "stopped" not in world.state


def test_a_comparison_that_cannot_be_made_is_not_a_pass(world):
    """The archive is kept and the code is 4."""
    world.set(compare_with="calc-1.49.0")
    with gzip.open(world.folder / "cells" / (NAME + "__calc-1.49.0.csv.gz"), "wb") as fh:
        fh.write((HEAD + "Z9,1,1,0,1.49.0\r\n").encode())
    assert world.run() == 4
    assert "no body" in world.state["stopped"] and "compare" not in world.state
    assert world.archive.exists()


def test_taken_name_stops_before_the_child_runs(world):
    """An archive name in use stops the cell untouched."""
    world.archive.write_bytes(b"theirs")
    assert world.run() == 3 and world.ran == []
    assert world.archive.read_bytes() == b"theirs"
    assert ARCHIVE in world.state["stopped"]


def test_a_guard_stops_it_and_says_why(world, monkeypatch):
    """The reason goes in the state, the 3 in the ledger."""
    monkeypatch.setattr(onecell, "problem", lambda s, p, launched: "pandas moved")
    assert world.run() == 3 and world.ran == []
    assert world.state["stopped"] == "pandas moved" and world.ledger == [(NAME, "3")]


def test_an_engine_of_another_release_stops_the_cell(world, monkeypatch):
    """Its version would name the archive, so there is no name to look for."""
    def wrong(_model):
        """What `guards.calc_version` does then."""
        raise ValueError("spacemission is v0.2.0 here, and this checkout pins v0.1.0")
    monkeypatch.setattr(onecell, "calc_version", wrong)
    assert world.run() == onecell.STOPPED
    assert "v0.2.0" in world.state["stopped"] and not world.ran


def test_the_guards_see_what_was_launched(world, monkeypatch):
    """The guards are handed the launch file."""
    seen = []
    monkeypatch.setattr(onecell, "problem", lambda s, p, launched: seen.append(launched))
    os.makedirs(world.folder / "work" / "run15")
    (world.folder / "work" / "run15" / "launch.json").write_text('{"a": 1}')
    assert world.run() == 0 and seen == [{"a": 1}]


def test_killed_after_rename_is_recognised(world):
    """An archive with the noted digest is this cell's own."""
    assert world.run() == 0
    state = world.folder / "work" / "run15" / "state" / (NAME + ".json")
    kept = {k: v for k, v in world.state.items() if k != "archive"}
    state.write_text(json.dumps(kept))
    os.remove(world.folder / "work" / "run15" / "cells.csv")
    assert world.run() == 0
    assert len(world.ran) == 1 and world.ledger == [(NAME, "0")]
    assert world.state["archive"] == ARCHIVE


def test_killed_while_compressing_is_archived_not_rerun(world, monkeypatch):
    """The finished result is compressed again."""
    def killed(*args):
        """As if the process ended here."""
        raise KeyboardInterrupt
    real = onecell.store
    monkeypatch.setattr(onecell, "store", killed)
    with pytest.raises(KeyboardInterrupt):
        world.run()
    monkeypatch.setattr(onecell, "store", real)
    assert world.run() == 0
    assert len(world.ran) == 1 and gzip.decompress(world.archive.read_bytes()).decode() == NEW


def test_a_stop_before_archiving_does_not_run_it_again(world, monkeypatch):
    """Nor does a guard's stop lose the result."""
    real = onecell.store
    monkeypatch.setattr(onecell, "store", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        world.run()
    monkeypatch.setattr(onecell, "store", real)
    monkeypatch.setattr(onecell, "problem", lambda s, p, launched: "the disk is full")
    assert world.run() == 3 and world.state["stopped"] == "the disk is full"
    monkeypatch.setattr(onecell, "problem", lambda s, p, launched: None)
    assert world.run() == 0
    assert len(world.ran) == 1 and "stopped" not in world.state


def test_killed_while_running_starts_again(world, monkeypatch):
    """Half a result is thrown away and the cell run whole."""
    real = onecell.launch
    monkeypatch.setattr(onecell, "launch", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        world.run()
    monkeypatch.setattr(onecell, "launch", real)
    out = world.folder / "work" / "run15" / "out" / NAME
    (out / "profitability_catalog.csv").write_text("half")
    assert world.run() == 0
    assert gzip.decompress(world.archive.read_bytes()).decode() == NEW
    assert len(world.state["attempts"]) == 1


def test_a_foreign_archive_is_not_adopted(world):
    """An archive with another digest is someone else's."""
    assert world.run() == 0
    world.archive.write_bytes(gzip.compress(OLD.encode()))
    assert world.run() == 3
    assert len(world.ran) == 1


def test_a_failed_child_is_its_code(world):
    """The model's exit code is kept, and the cell can run again."""
    world.child(code=2, write=False, log="it broke\n")
    assert world.run() == 2
    assert world.ledger == [(NAME, "2")] and not world.archive.exists()
    world.child()
    assert world.run() == 0 and len(world.ran) == 2


@pytest.mark.parametrize("log, says", [
    ("CELL DONE %s rows 2\n" % NAME, "Rust"),
    ("Rust: off\nCELL DONE %s rows 2\n" % NAME, "Rust"),
    (GOOD_LOG + "WARN  1 upstream CSV(s) were written by a different build of the module\n",
     "different build"),
    (GOOD_LOG + "WARN  Module 3 catalog is STALE - 2 column(s)\n", "STALE"),
    (GOOD_LOG + "FAIL  DESTINATION MISMATCH - the prices disagree.\n", "MISMATCH"),
    (GOOD_LOG + "FAIL  3 mineral(s) named by Module 1 but ABSENT in Module 2:\n", "ABSENT"),
    (GOOD_LOG + "WARN   Module 2 catalog carries no `delivery_destination` column\n",
     "carries no"),
    (GOOD_LOG + "WARN   every ratio search call fell back to Python\n", "fell back"),
    ("Rust: on\n", "CELL DONE"),
    (GOOD_LOG.replace("rows 2", "rows 3"), "3"),
])
def test_a_result_that_cannot_be_trusted(world, log, says):
    """A log that says so keeps the result out of the archives."""
    world.child(log=log)
    assert world.run() == 4
    assert says in world.state["stopped"] and not world.archive.exists()


def warnings(*codes):
    """The manifest of a model that lists its warnings."""
    return {"warnings": [{"code": code, "text": "words about it"} for code in codes]}


@pytest.mark.parametrize("code", onecell.DOUBTS + ("a_code_nobody_here_has_seen",))
def test_a_warning_by_its_code(world, code):
    """One that says the inputs or the engine were not right, or a new one."""
    world.child(manifest=warnings("rows_at_max_fleet", code))
    assert world.run() == 4 and not world.archive.exists()
    assert "(%s): words about it" % code in world.state["stopped"]


def test_a_warning_about_the_answer_is_kept_with_it(world):
    """The result is what it says it is, and its record says the rest."""
    world.child(manifest=warnings(*onecell.NOTED))
    assert world.run() == 0 and world.archive.exists()
    assert world.state["warnings"] == list(onecell.NOTED)


def test_the_log_is_searched_only_where_no_codes_are_given(world):
    """A body or a table could be named like a warning; an older model has no codes."""
    log = GOOD_LOG + "best target: MISMATCH\n"
    world.child(log=log, manifest={"rows": 2})
    assert world.run() == 4 and "warnings" not in world.state
    world.child(log=log, manifest=warnings())
    assert world.run() == 0 and world.state["warnings"] == []


def test_a_manifest_from_an_earlier_try_is_not_this_ones(world):
    """The first try's manifest is gone before the second starts."""
    world.child(manifest=warnings("stale_tables"))
    assert world.run() == 4
    world.child()
    assert world.run() == 0 and "warnings" not in world.state


def test_no_result_file_is_not_trusted(world):
    """A model that ends well and writes nothing has failed."""
    world.child(write=False)
    assert world.run() == 4


def test_results_run_records_no_wall_clock(world):
    """A run whose time means nothing records none."""
    assert world.run() == 0
    assert world.state["wall_s"] is None


def test_timing_run_records_one(world):
    """A timing run records it, with what else the computer was doing."""
    world.set(purpose="timing")
    assert world.run() == 0
    assert world.state["wall_s"] >= 0        # to a tenth, and this child is quick
    assert {"avg_cores", "other_cores", "suspended_s"} <= set(world.state)


def test_a_smoke_test_touches_nothing_real(world):
    """No archive, state or ledger, and it always runs."""
    assert world.run(rows=200) == 0
    assert world.ran[0]["rows"] == 200
    assert list((world.folder / "cells").iterdir()) == []
    assert not (world.folder / "work" / "run15" / "state").exists()
    assert not (world.folder / "work" / "run15" / "cells.csv").exists()
    assert world.run(rows=200) == 0 and len(world.ran) == 2      # it always runs


def test_a_smoke_test_reports_its_failure(world):
    """A smoke test is held to the same log."""
    world.child(log="CELL DONE %s rows 2\n" % NAME)
    assert world.run(rows=200) == 4


def test_the_digests_are_the_archives(world):
    """The digest in the state is the archive's on disk."""
    assert world.run() == 0
    assert world.state["gz_sha256"] == digest(str(world.archive))


def test_code_edited_while_the_cell_ran(world):
    """The workers read the model from disk after the parent has: not kept."""
    world.patch.setattr(onecell, "changed", lambda s, p, launched: (
        "the model's files are not 0b099a3's: modules/calc.py" if world.ran else None))
    assert world.run() == 4
    assert "while it ran" in world.state["stopped"] and "calc.py" in world.state["stopped"]
    assert not world.archive.exists() and "rc" not in world.state
    world.patch.setattr(onecell, "changed", lambda s, p, launched: None)
    assert world.run() == 0 and len(world.ran) == 2


def test_an_error_nobody_expected_is_the_reason(world):
    """A full disk is written down like any other stop, and the result is kept."""
    def full(*_args):
        """No room for the archive."""
        raise OSError(28, "No space left on device")
    real = onecell.store
    world.patch.setattr(onecell, "store", full)
    assert world.run() == 5
    assert "No space left" in world.state["stopped"] and world.ledger == [(NAME, "5")]
    world.patch.setattr(onecell, "store", real)
    assert world.run() == 0 and len(world.ran) == 1     # archived, not run again
    assert "stopped" not in world.state


def test_a_first_time_destination_runs_without_an_older_result(world):
    """Without being named so, the cell stops before the model starts."""
    world.set(compare_with="calc-1.49.0")
    assert world.run() == onecell.STOPPED and world.ran == []
    world.set(first_time=("geo",))
    assert world.run() == 0
    assert "compare" not in world.state and world.archive.exists()


HUBS = b"place,size\r\nleo,1.5\r\n"


def economy(sha=None):
    """The manifest of a run that flew every hub at once and wrote one file of it."""
    import hashlib
    return {"warnings": [], "economy": {"best_ratio": 2.5, "best_programmes": 2, "programmes": 40,
            "files": {"hubs": {"name": "economy_hubs.csv", "rows": 1,
                               "sha256": sha or hashlib.sha256(HUBS).hexdigest()}}}}


def flies_hubs(world, manifest, write=True):
    """The stand-in model writes an economy file too."""
    world.child(manifest=manifest)
    path = world.folder / "child.py"
    if write:
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("sys.stdout.write(", "open(os.path.join(job['output'], "
                        "'economy_hubs.csv'), 'wb').write(%r)\nsys.stdout.write(" % HUBS, 1),
                        encoding="utf-8")


def test_what_was_flown_to_every_hub_at_once_is_kept(world):
    """Beside the archive, by its name, and on the record."""
    flies_hubs(world, economy())
    assert world.run() == 0
    kept = world.folder / "cells" / "economy" / (NAME + "__calc-1.50.0__economy_hubs.csv")
    assert kept.read_bytes() == HUBS
    assert world.state["economy"] == {"best_ratio": 2.5, "best_programmes": 2, "programmes": 40,
                                      "files": {kept.name: digest(kept)}}


@pytest.mark.parametrize("sha, write", [("0" * 64, True), (None, False)])
def test_an_economy_file_that_is_not_the_models_is_not_trusted(world, sha, write):
    """One that changed, or that an earlier try alone could have left."""
    flies_hubs(world, economy(sha), write)
    assert world.run() == onecell.NOT_TRUSTED
    assert "economy_hubs.csv" in world.state["stopped"] and not world.archive.exists()


def test_an_earlier_trys_files_are_gone_before_the_next(world):
    """Or the manifest's word on them is checked against another run's."""
    out = world.folder / "work" / "run15" / "out" / NAME
    out.mkdir(parents=True)
    (out / "economy_hubs.csv").write_bytes(HUBS)
    flies_hubs(world, economy(), write=False)
    assert world.run() == onecell.NOT_TRUSTED


SOLAR = Cell("solar_system", "benef", "on")


def solar(world, **given):
    """Run the solar system's cell; its exit code and its state."""
    world.child(log=GOOD_LOG.replace("geo", "solar_system"))
    code = run_cell(world.settings, world.places, SOLAR, **given)
    path = world.folder / "work" / "run15" / "state" / "solar_system__benef__search-on.json"
    return code, json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_the_solar_system_is_made_from_the_runs_own_hubs(world):
    """Once each of them is finished, and not before."""
    world.set(destinations=("geo", "leo", "solar_system"))
    code, state = solar(world)
    assert code == onecell.STOPPED and "geo__" in state["stopped"] and world.ran == []
    for hub in ("geo", "leo"):
        world.child(log=GOOD_LOG.replace("geo", hub))
        assert run_cell(world.settings, world.places, Cell(hub, "benef", "on")) == 0
    code, state = solar(world)
    assert code == 0
    job = world.ran[-1]
    assert [os.path.exists(job["hub_results"].format(hub)) for hub in ("geo", "leo")] == [True] * 2
    assert sorted(state["made_from"]) == [ARCHIVE, ARCHIVE.replace("geo", "leo")]
    assert state["made_from"][ARCHIVE] == digest(world.archive)
    assert all("hub_results" not in job for job in world.ran[:-1])


def test_a_hub_that_changed_since_is_not_made_from(world):
    """Its archive is the one on record, or the cell stops."""
    world.set(destinations=("geo", "leo", "solar_system"))
    for hub in ("geo", "leo"):
        world.child(log=GOOD_LOG.replace("geo", hub))
        assert run_cell(world.settings, world.places, Cell(hub, "benef", "on")) == 0
    world.archive.write_bytes(gzip.compress(OLD.encode()))
    code, state = solar(world)
    assert code == onecell.STOPPED and ARCHIVE in state["stopped"]


@pytest.mark.parametrize("has, rows", [(("geo", "solar_system"), 0),
                                       (("geo", "leo", "solar_system"), 200)])
def test_the_solar_system_flies_itself_where_it_has_to(world, has, rows):
    """A run without every hub, and a smoke test, which has no results yet."""
    world.set(destinations=has)
    code, state = solar(world, rows=rows)
    assert code == 0 and "made_from" not in state and "hub_results" not in world.ran[-1]
