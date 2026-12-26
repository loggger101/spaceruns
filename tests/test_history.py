"""The scripts that read old archives, on made-up ones."""
import csv
import gzip
import os
import re
import shutil
import subprocess
import sys

import pytest
from samebytes import source

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HISTORY = os.path.join(HERE, "history")
sys.path.insert(0, HISTORY)
import archives  # noqa: E402
from runtool import compare  # noqa: E402

AUGUST = "archive-2026-08_calc-1.17.7"
ROW = {"designation": "A1", "spectral_type": "M", "total_cost_usd": 4.0, "gross_value_usd": 2.0,
       "propellant": "FEEP", "vehicle": "V", "thrust_scaling": "replicated",
       "max_payload_kg": 1.0, "rig_trip_limit_binds": True, "cadence_window_bound": False,
       "campaign_cadence_yr": 1.0, "programme_span_yr": 2.0, "missions_per_ship": 1,
       "trips_per_ship": 2, "fleet_ships": 1, "programme_missions": 1,
       "programme_calendar_multiplier": 1.0, "saturation_multiplier": 1.0,
       "market_clearing_fraction": 1.0, "unsold_payload_kg": 0.0, "aerocapture_return": True,
       "isru_return": False, "concentration_ratio": 1.0, "hardware_total_kg": 2003.0,
       "power_system_kg": 1.0, "ep_system_kg": 2.0}
SCRIPTS = (["analyse.py", "cislunar"], ["population.py", "--force"], ["extra_checks.py"],
           ["rig_bounds.py"])
# Reads as online-only every file whose name says so, and fails if one is opened.
AWAY = '''
import gzip, os, runpy, sys
sys.path.insert(0, %r)
import archives
archives.online_only = lambda path: "raw" in os.path.basename(path)
real = gzip.open
def opened(path, *a, **k):
    if "raw" in os.path.basename(str(path)):
        print("OPENED", path)
    return real(path, *a, **k)
gzip.open = opened
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


@pytest.fixture
def cells(tmp_path):
    """One raw and one concentrated cell, in both places a script looks."""
    for folder in (tmp_path / "cells", tmp_path / "cells" / AUGUST):
        folder.mkdir()
        for ore in ("raw", "benef"):
            with gzip.open(folder / ("cislunar__%s__search-off.csv.gz" % ore), "wt",
                           newline="", encoding="utf-8") as fh:
                rows = csv.DictWriter(fh, list(ROW))
                rows.writeheader()
                rows.writerow(ROW)
    return tmp_path / "cells"


def run(tmp_path, script, *args, code=None):
    """Run a copy of one script, so what it writes stays out of here."""
    copy = tmp_path / "history"
    for name in ("history/archives.py", "history/" + script,
                 "runtool/__init__.py", "runtool/places.py", "runtool/archive.py"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(os.path.join(HERE, name), tmp_path / name)
    command = [sys.executable] + (["-c", code % str(copy)] if code else [])
    done = subprocess.run(command + [str(copy / script), *args], capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def test_destinations_are_the_september_queue():
    """The order the documents' tables are in."""
    assert archives.DESTS == ["cislunar", "lunar_surface", "geo", "mars_orbit",
                              "leo", "mars_surface", "earth_surface", "gto"]


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda s: s[0])
def test_each_script_reads_the_folder_it_is_given(script, cells, tmp_path):
    """`--cells`, on all four, with figures from the row in it."""
    code, said = run(tmp_path, *script, "--cells", str(cells))
    assert code == 0, said
    assert "online-only" not in said and ("2.0000" in said or "100.00%" in said)


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda s: s[0])
def test_an_online_only_archive_is_not_opened(script, cells, tmp_path):
    """It is named and left out, because opening it downloads it."""
    _code, said = run(tmp_path, *script, "--cells", str(cells), code=AWAY)
    assert "online-only" in said and "cislunar__raw__search-off.csv.gz" in said
    assert "OPENED" not in said


def test_download_opens_it(cells, tmp_path):
    """`--download` is the way past that."""
    _code, said = run(tmp_path, "rig_bounds.py", "--cells", str(cells), "--download", code=AWAY)
    assert "OPENED" in said


def test_population_reads_the_small_copy(cells, tmp_path):
    """And then an online-only archive is no reason to leave a cell out."""
    name = "cislunar__raw__search-off.csv.gz"
    (cells / "columns").mkdir()
    shutil.move(cells / name, cells / "columns" / name)
    (cells / name).write_bytes(b"not on this disk")
    code, said = run(tmp_path, "population.py", "--force", "--cells", str(cells))
    assert code == 0, said
    assert os.path.exists(tmp_path / "history" / "population" / (name[:-7] + ".json"))


def test_the_small_copy_has_every_column_population_reads():
    """It raises on a column that is not there, so a missing one would be found
    only when somebody ran it."""
    with open(os.path.join(HISTORY, "population.py"), encoding="utf-8") as fh:
        listed = re.search(r"^COLS = \[(.*?)\]", fh.read(), re.S | re.M).group(1)
    wanted = set(re.findall(r'"(\w+)"', listed))
    assert len(wanted) > 20 and wanted | set(compare.READ) <= compare.KEPT


def test_a_missing_archives_folder_is_named(tmp_path):
    """A wrong `--cells` stops with the path tried."""
    code, said = run(tmp_path, "analyse.py", "cislunar", "--cells", str(tmp_path / "nowhere"))
    assert code == 1 and "nowhere" in said


def test_take_leaves_the_other_arguments(cells):
    """The scripts read their own arguments by position."""
    argv = ["x", "cislunar", "--cells=%s" % cells, "--tag=t", "--download"]
    assert archives.take(argv, {}) == (str(cells), True)
    assert argv == ["x", "cislunar", "--tag=t"]


def test_the_archives_are_economicspaces_unless_named(tmp_path):
    """The default folder, through ECONOMICSPACE_DIR."""
    (tmp_path / "campaign" / "cells").mkdir(parents=True)
    got = archives.take(["x"], {"ECONOMICSPACE_DIR": str(tmp_path)})
    assert got == (str(tmp_path / "campaign" / "cells"), False)


def found(ending):
    """Every file here with this ending, hidden and environment folders left out."""
    for folder, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "venv"]
        yield from (os.path.join(folder, f) for f in files if f.endswith(ending))


def test_no_relative_link_is_broken_or_leaves_the_repository():
    """The documents came from a repository with more in it."""
    bad = []
    for path in found(".md"):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for target in re.findall(r"\]\(([^)#\s]+)[^)]*\)", text):
            if "://" in target or target.startswith("mailto:"):
                continue
            full = os.path.normpath(os.path.join(os.path.dirname(path), target))
            if not full.startswith(HERE + os.sep) or not os.path.exists(full):
                bad.append("%s: %s" % (os.path.relpath(path, HERE), target))
    assert bad == []


def test_every_definition_has_a_docstring():
    """Every one but those in `history/scripts/`, which are kept as they ran."""
    files = [os.path.relpath(p, HERE).replace(os.sep, "/") for p in found(".py")]
    files = [f for f in files if not f.startswith("history/scripts/")]
    assert {"history/archives.py", "runs.py", "tests/test_guards.py"} <= set(files)
    assert source.docstrings(HERE, files)[0] == []
