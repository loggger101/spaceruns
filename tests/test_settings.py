"""What a run is asked to do, read from run.toml."""
import pytest

from runtool.settings import (Cell, SettingsError, archive_name, cell_name, load,
                              reference_name)

GOOD = {"description": "the default cell", "commit": "0b099a3",
        "destinations": ["geo", "cislunar"], "cells": ["benef/on", "raw/off"],
        "purpose": "results", "label": "", "compare_with": "calc-1.49.13__xenon",
        "compare": "paired"}
CELL = Cell("geo", "benef", "on")


def write(folder, values):
    """A run.toml holding `values`, in a folder named as a run is."""
    run = folder / "run15_test"
    run.mkdir(exist_ok=True)
    lines = []
    for key, value in values.items():
        if isinstance(value, list):
            value = "[%s]" % ", ".join('"%s"' % v for v in value)
        elif isinstance(value, str):
            value = '"%s"' % value
        lines.append("%s = %s" % (key, value))
    path = run / "run.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def test_a_good_file(tmp_path):
    """The settings, and the cells in the order they will run."""
    s = load(write(tmp_path, GOOD))
    assert (s.name, s.commit, s.workers) == ("run15_test", "0b099a3", 12)
    assert s.queue() == [Cell("geo", "benef", "on"), Cell("geo", "raw", "off"),
                         Cell("cislunar", "benef", "on"), Cell("cislunar", "raw", "off")]


def test_the_optional_ones_may_be_left_out(tmp_path):
    """The label and the comparison have defaults."""
    values = {k: v for k, v in GOOD.items()
              if k not in ("label", "compare_with", "compare")}
    s = load(write(tmp_path, values))
    assert (s.label, s.compare_with, s.compare) == ("", "", "paired")


def test_archive_names():
    """An archive's name, with a label and without."""
    assert cell_name(CELL) == "geo__benef__search-on"
    assert archive_name(CELL, "1.50.0") == "geo__benef__search-on__calc-1.50.0.csv.gz"
    assert archive_name(CELL, "1.50.0", "x") == "geo__benef__search-on__calc-1.50.0__x.csv.gz"
    assert (reference_name(CELL, "calc-1.49.13__xenon")
            == "geo__benef__search-on__calc-1.49.13__xenon.csv.gz")


@pytest.mark.parametrize("change, says", [
    ({"cells": ["benef-on"]}, "benef-on"), ({"cells": []}, "cells"),
    ({"cells": ["raw/off", "raw/off"]}, "twice"), ({"purpose": "fun"}, "purpose"),
    ({"compare": "loose"}, "compare"), ({"label": "a b"}, "label"),
    ({"label": "../x"}, "label"), ({"commit": "main"}, "commit"),
    ({"workers": 0}, "workers"), ({"destnations": ["geo"]}, "destnations"),
    ({"destinations": []}, "destinations"), ({"destinations": ["geo", "geo"]}, "twice"),
    ({"destinations": "geo"}, "destinations"), ({"destinations": ["../x"]}, "../x"),
    ({"compare_with": "a/b"}, "compare_with"), ({"description": ""}, "description"),
    ({"compare_with": "."}, "compare_with"), ({"label": ".."}, "label"),
    ({"first_time": ["leo"]}, "leo"), ({"first_time": "geo"}, "first_time"),
    ({"first_time": ["geo"], "compare_with": ""}, "compare_with"),
])
def test_bad_settings_are_refused(tmp_path, change, says):
    """Each is refused with a word that says which."""
    with pytest.raises(SettingsError) as e:
        load(write(tmp_path, {**GOOD, **change}))
    assert says in str(e.value)


def test_a_missing_setting_is_named(tmp_path):
    """One left out is named."""
    with pytest.raises(SettingsError) as e:
        load(write(tmp_path, {k: v for k, v in GOOD.items() if k != "commit"}))
    assert "commit" in str(e.value)


def test_every_problem_is_listed_at_once(tmp_path):
    """Two mistakes are one message, not two tries."""
    with pytest.raises(SettingsError) as e:
        load(write(tmp_path, {**GOOD, "purpose": "fun", "commit": "main"}))
    assert "purpose" in str(e.value) and "commit" in str(e.value)


def test_a_file_that_is_not_toml(tmp_path):
    """A file that does not parse is named."""
    path = tmp_path / "run.toml"
    path.write_text("commit 0b099a3\n", encoding="utf-8")
    with pytest.raises(SettingsError) as e:
        load(str(path))
    assert "run.toml" in str(e.value)


def test_no_such_run(tmp_path):
    """So is one that is not there."""
    with pytest.raises(SettingsError) as e:
        load(str(tmp_path / "gone" / "run.toml"))
    assert "gone" in str(e.value)


def test_a_destination_may_have_nothing_to_compare_with(tmp_path):
    """One the older model could not fly is named, and the others are compared."""
    s = load(write(tmp_path, {**GOOD, "first_time": ["cislunar"]}))
    assert [s.compares(c) for c in s.queue()] == [True, True, False, False]
    assert all(load(write(tmp_path, GOOD)).compares(c) for c in s.queue())


def test_the_solar_system_runs_after_the_hubs_it_is_made_from(tmp_path):
    """Wherever it is listed."""
    s = load(write(tmp_path, {**GOOD, "destinations": ["solar_system", "geo", "leo"],
                              "cells": ["benef/on"]}))
    assert [c.destination for c in s.queue()] == ["geo", "leo", "solar_system"]
    assert [c.destination for c in s.made_from(s.queue()[2], {"geo", "leo", "earth_surface",
                                                             "solar_system"})] == ["geo", "leo"]
    assert s.made_from(s.queue()[2], {"geo", "leo", "gto"}) == []
    assert s.made_from(s.queue()[0], {"geo", "leo"}) == []
