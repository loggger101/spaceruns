"""Where the model, its inputs, the archives and the scratch space are."""
import argparse
import io
import os
import types

import pytest

from runtool import places
from runtool.places import fetch, find_places, in_synced_folder, online_only


def model_at(folder):
    """A folder that looks enough like economicspace."""
    (folder / "modules").mkdir(parents=True)
    (folder / "modules" / "calc.py").write_text("", encoding="utf-8")
    (folder / "master.py").write_text("", encoding="utf-8")
    return str(folder)


def args(**given):
    """Parsed arguments with nothing given but what is named."""
    names = ("economicspace", "inputs", "cells", "work")
    return argparse.Namespace(**{n: given.get(n) for n in names})


def test_the_flag_beats_the_variable_beats_the_sibling(tmp_path):
    """Where economicspace is, in that order."""
    here = tmp_path / "spaceruns"
    here.mkdir()
    a, b = model_at(tmp_path / "a"), model_at(tmp_path / "b")
    c = model_at(tmp_path / "economicspace")
    work = str(tmp_path / "work")
    env = {"ECONOMICSPACE_DIR": b}
    assert find_places(args(economicspace=a, work=work), env, str(here)).model == a
    assert find_places(args(work=work), env, str(here)).model == b
    got = find_places(args(work=work), {}, str(here))
    assert got.model == c
    assert got.inputs == os.path.join(c, "asteroid_pipeline")
    assert got.cells == os.path.join(c, "campaign", "cells")
    assert got.work == work


def test_nothing_is_downloaded_unless_asked(tmp_path):
    """`--download` is off until given."""
    model, here = model_at(tmp_path / "economicspace"), str(tmp_path / "spaceruns")
    given = args(economicspace=model, work=str(tmp_path / "work"))
    assert find_places(given, {}, here).download is False
    given.download = True
    assert find_places(given, {}, here).download is True


def test_a_wrong_flag_never_falls_through(tmp_path):
    """A folder that is not one is named, not replaced."""
    here = tmp_path / "spaceruns"
    here.mkdir()
    model_at(tmp_path / "economicspace")
    with pytest.raises(SystemExit) as e:
        find_places(args(economicspace=str(tmp_path / "gone"), work=str(tmp_path)),
                    {}, str(here))
    assert "gone" in str(e.value)


def test_no_model_anywhere_names_the_three_ways(tmp_path):
    """The refusal says how to answer it."""
    with pytest.raises(SystemExit) as e:
        find_places(args(work=str(tmp_path)), {}, str(tmp_path / "spaceruns"))
    for way in ("--economicspace", "ECONOMICSPACE_DIR", "economicspace"):
        assert way in str(e.value)


def test_work_folder_has_no_default(tmp_path):
    """A place for gigabytes is asked for, not chosen."""
    model = model_at(tmp_path / "economicspace")
    with pytest.raises(SystemExit) as e:
        find_places(args(economicspace=model), {}, str(tmp_path / "spaceruns"))
    assert "SPACERUNS_WORK" in str(e.value) and "--work" in str(e.value)


def test_the_work_folder_may_come_from_the_environment(tmp_path):
    """The variable is enough."""
    model = model_at(tmp_path / "economicspace")
    got = find_places(args(economicspace=model), {"SPACERUNS_WORK": str(tmp_path / "w")},
                      str(tmp_path / "spaceruns"))
    assert got.work == str(tmp_path / "w")


def test_a_work_folder_inside_the_model_is_refused(tmp_path):
    """It would show as changes in that checkout."""
    model = model_at(tmp_path / "economicspace")
    with pytest.raises(SystemExit) as e:
        find_places(args(economicspace=model, work=os.path.join(model, "w")), {},
                    str(tmp_path / "spaceruns"))
    assert "inside" in str(e.value)


@pytest.mark.parametrize("path", [r"C:\Users\x\OneDrive\w", r"C:\Users\x\OneDrive - Work\w",
                                  "/home/x/OneDrive/w"])
def test_a_synced_work_folder_is_refused(path):
    """OneDrive's folders, by their usual names."""
    assert in_synced_folder(path, {})


def test_a_synced_folder_by_another_name():
    """And by the folder OneDrive says it uses."""
    env = {"OneDriveCommercial": os.path.abspath("/data/cloud")}
    assert in_synced_folder(os.path.join(env["OneDriveCommercial"], "w"), env)
    assert not in_synced_folder(os.path.abspath("/data/cloudy/w"), env)


@pytest.mark.parametrize("path", [r"C:\Users\x\es_work\w", r"C:\Users\x\OneDriveless\w"])
def test_an_ordinary_folder_is_not_synced(path):
    """A name that only starts the same is allowed."""
    assert not in_synced_folder(path, {"OneDrive": ""})


def test_find_places_refuses_a_synced_work_folder(tmp_path):
    """The refusal says why."""
    model = model_at(tmp_path / "economicspace")
    with pytest.raises(SystemExit) as e:
        find_places(args(economicspace=model, work=str(tmp_path / "OneDrive" / "w")),
                    {}, str(tmp_path / "spaceruns"))
    assert "synced" in str(e.value)


@pytest.mark.parametrize("bits, away", [(0x400000, True), (0x1000, True),
                                        (0x401620, True), (0x20, False), (0x420, False)])
def test_online_only_reads_attributes(monkeypatch, bits, away):
    """The two bits Windows sets on a file that is not here."""
    monkeypatch.setattr(places.os, "stat",
                        lambda p: types.SimpleNamespace(st_file_attributes=bits))
    assert online_only("x") is away


def test_online_only_where_there_is_no_such_thing(monkeypatch):
    """Elsewhere every file is here."""
    monkeypatch.setattr(places.os, "stat", lambda p: types.SimpleNamespace())
    assert online_only("x") is False


class Cloud:
    """An `open` that refuses a number of times, as OneDrive does while it is busy."""

    def __init__(self, monkeypatch, refusals, partway=False):
        """`partway`: it opens the file, and refuses the first read instead."""
        self.left, self.partway, self.waits = refusals, partway, []
        monkeypatch.setattr(places, "open", self, raising=False)
        monkeypatch.setattr(places.time, "sleep", self.waits.append)

    def __call__(self, path, mode):
        """The file, or OneDrive's answer."""
        fh = open(path, mode)
        if self.left:
            self.left -= 1
            if not self.partway:
                fh.close()
                raise OSError(22, "Invalid argument")
            fh.close()                      # so the read is what fails
            return Refusing()
        return fh


class Refusing(io.BytesIO):
    """A file that opened and then cannot be read."""

    def read(self, *_size):
        """What a download that broke off says."""
        raise OSError(22, "Invalid argument")


@pytest.mark.parametrize("partway", (False, True))
def test_fetch_asks_again(monkeypatch, tmp_path, partway):
    """OneDrive refuses while it is busy, at the open or in the middle."""
    (tmp_path / "a").write_bytes(b"x" * 10)
    cloud = Cloud(monkeypatch, 3, partway)
    fetch(str(tmp_path / "a"))
    assert cloud.left == 0 and len(cloud.waits) == 3


def test_fetch_gives_up_in_the_end(monkeypatch, tmp_path):
    """With the reason it was given, after waiting a good while."""
    (tmp_path / "a").write_bytes(b"x")
    cloud = Cloud(monkeypatch, 10_000)
    with pytest.raises(OSError, match="Invalid argument"):
        fetch(str(tmp_path / "a"))
    assert 300 <= sum(cloud.waits) <= 3600
