"""What a finished run leaves in git."""
import importlib.util
import json
import os

import pytest

from runtool.record import RecordError, make_record, release_note
from runtool.settings import Cell, Settings, cell_name

QUEUE = [("cislunar", o, s) for o in ("raw", "benef") for s in ("off", "on")]
PAIR = {"best_old": 5.0, "best": 4.0, "median_old": 100.0, "median": 90.0, "rows_old": 10,
        "gained": 1, "lost": 2, "better_1pct": 3, "worse": 4}


def settings(**changes):
    """A run of the four cislunar cells."""
    base = dict(name="run15", description="after the change", commit="0b099a3",
                destinations=("cislunar",),
                cells=("raw/off", "raw/on", "benef/off", "benef/on"), purpose="timing",
                label="", compare_with="calc-1.49.0", compare="paired", workers=12,
                digest="d")
    return Settings(**{**base, **changes})


def states(wall=100.5):
    """A finished state for each cell."""
    return {cell_name(Cell(*q)): {
        "started": "2026-12-24 01:00:00", "finished": "2026-12-24 02:00:00", "rc": 0,
        "calc_version": "1.50.0", "destination": q[0], "ore": q[1], "search": q[2],
        "wall_s": wall, "csv_sha256": "a", "gz_sha256": "b", "catalog_rows": 1596882,
        "archive": cell_name(Cell(*q)) + "__calc-1.50.0.csv.gz",
        "summary": {"rows_out": 5, "winner": "A1", "best_obj": 4.0},
        "attempts": [{"stopped": r"C:\Users\x\es_work\thing is not there"}],
        "compare": PAIR, "compared_with": "x.csv.gz"} for q in QUEUE}


LAUNCHED = {"at": "2026-12-24 00:59:00", "binaries": {"es_core": "e"},
            "packages": {"pandas": "2.3.3"}, "inputs": {"asteroid_catalog.csv": "c"},
            "run_toml": "d",
            "model": {"master_version": "1.102.0", "pins": {"spacecost": "v0.24.0"}}}


def test_the_record():
    """The run, its pins and each cell, in the order they ran."""
    r = make_record(settings(), LAUNCHED, states())
    assert (r["campaign"], r["commit"], r["mode"], r["workers"], r["master_version"]) == (
        "after the change", "0b099a3", "rust", 12, "1.102.0")
    assert (r["launched"], r["finished"]) == ("2026-12-24 00:59:00", "2026-12-24 02:00:00")
    assert r["catalog_rows_evaluated"] == 1596882 and r["pins"] == {"spacecost": "v0.24.0"}
    assert r["binaries"] == {"es_core": "e"}
    assert [d["cell"] for d in r["done"]] == [cell_name(Cell(*q)) for q in QUEUE]
    first = r["done"][0]
    assert (first["rc"], first["winner"], first["compare"]) == (0, "A1", PAIR)


@pytest.mark.parametrize("change", [{"rc": 1}, {"archive": None}, {"stopped": "not compared"}])
def test_record_refuses_an_unfinished_run(change):
    """A cell that did not finish is named."""
    got = states()
    got["cislunar__raw__search-on"].update(change)
    with pytest.raises(RecordError) as e:
        make_record(settings(), LAUNCHED, got)
    assert "cislunar__raw__search-on" in str(e.value)


def test_record_refuses_settings_edited_since():
    """The commit and the workers it would write are not the run's any more."""
    with pytest.raises(RecordError) as e:
        make_record(settings(digest="other", workers=3), LAUNCHED, states())
    assert "run.toml" in str(e.value)


def test_a_cell_never_started_is_unfinished():
    """So is one with no state at all."""
    got = states()
    del got["cislunar__benef__search-on"]
    with pytest.raises(RecordError) as e:
        make_record(settings(), LAUNCHED, got)
    assert "cislunar__benef__search-on" in str(e.value)


def test_record_holds_no_local_path():
    """Nothing in it says whose computer it ran on."""
    text = json.dumps(make_record(settings(), LAUNCHED, states()))
    assert "Users" not in text and ":\\" not in text and "es_work" not in text


def test_the_release_note_is_a_table():
    """A row for each cell and a total."""
    note = release_note(make_record(settings(), LAUNCHED, states()))
    assert note.count("| `cislunar__") == 4 and "| **total** |" in note


def test_an_identical_run_says_so_for_each_cell():
    """An identity run's note has a verdict per cell."""
    got = states()
    for state in got.values():
        state["compare"] = {"verdict": "IDENTICAL", "rows": 5, "rows_differ": 0,
                            "extra_rows": 0, "header_equal": True, "shared_columns": 6,
                            "columns_differ": {}}
    note = release_note(make_record(settings(compare="identical"), LAUNCHED, got))
    assert note.count("IDENTICAL") == 4


def test_a_run_compared_with_nothing_still_has_a_note():
    """It gives each cell's winner."""
    got = states()
    for state in got.values():
        del state["compare"], state["compared_with"]
    note = release_note(make_record(settings(compare_with=""), LAUNCHED, got))
    assert note.count("| `cislunar__") == 4 and "A1" in note


def timed_cells(path):
    """What economicspace's own reader of these records takes from one.

    The run times it quotes are held to records copied from here, so its reader
    is run.  It needs only the standard library, and nothing is installed.
    """
    model = os.environ.get("ECONOMICSPACE_DIR") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.pardir, "economicspace")
    spec = importlib.util.spec_from_file_location(
        "economicspace_run_times", os.path.join(model, "run_times.py"))
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    return reader.timed_cells([str(path)])


def test_economicspace_reads_a_timing_record(tmp_path):
    """Its runtime check can read this record."""
    record = tmp_path / "record.json"
    record.write_text(json.dumps(make_record(settings(), LAUNCHED, states())), encoding="utf-8")
    assert timed_cells(record) == {("1.50.0", "cislunar", ore, search): 100.5
                                   for ore in (True, False) for search in (True, False)}


def test_economicspace_takes_no_time_from_a_results_record(tmp_path):
    """And no time from one that measured none."""
    record = tmp_path / "record.json"
    record.write_text(json.dumps(make_record(settings(purpose="results"), LAUNCHED, states(None))),
                      encoding="utf-8")
    assert timed_cells(record) == {}


def test_a_destination_flown_the_first_time_is_in_the_note():
    """Beside the table of the ones that were compared, with what its economy came to."""
    got, name = states(), "cislunar__benef__search-on"
    del got[name]["compare"], got[name]["compared_with"]
    got[name]["economy"] = {"best_ratio": 2.5437, "best_programmes": 2, "programmes": 40,
                            "files": {"x__economy_hubs.csv": "e"}}
    record = make_record(settings(first_time=("cislunar",)), LAUNCHED, got)
    assert record["done"][3]["economy"]["files"] == {"x__economy_hubs.csv": "e"}
    note = release_note(record)
    assert note.count("| `cislunar__") == 4 and "| **total** |" in note and "2.5437x" in note
    assert "2 programmes, the best of the 40 flown" in note
