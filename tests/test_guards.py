"""Everything that must still be true before a cell, on a made-up checkout."""
import base64
import dataclasses
import hashlib
import json
import os
import pathlib
import subprocess
import sys

import pytest

from runtool import guards
from runtool.guards import (calc_version, changed, pin_problem, pins, price_release,
                            problem, snapshot)
from runtool.places import Places
from runtool.settings import Settings

TAGS = {"spacecost": ("0.24.0", "v0.24.0"), "spacevalue": ("0.9.2", "v0.9.2"),
        "numpy": ("2.2.6", None), "pandas": ("2.3.3", None)}


def git(folder, *args):
    """git in `folder`, as nobody in particular."""
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "core.autocrlf=false", *args], cwd=folder,
                          capture_output=True, text=True, check=True)
    return done.stdout.strip()


def put(path, content):
    """Write a file, making its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """(settings, places, model folder): a checkout, its inputs, and the packages."""
    model, inputs = tmp_path / "economicspace", tmp_path / "in"
    put(model / "master.py", "MASTER_VERSION = \"1.102.0\"\n")
    put(model / "modules" / "calc.py",
        "class CalcConfig:\n    # why\n    pipeline_version: str = \"1.50.0\"\n")
    put(model / "modules" / "mineral_value.py",
        "class MineralValueConfig:\n    price_release: str = \"prices-1\"\n")
    put(model / "modules" / "catalog.py",
        "class CatalogConfig:\n    catalog_release: str = \"data-1\"\n")
    put(model / "run_pipeline.py", "")
    put(model / "README.md", "one\n")
    put(model / ".gitignore", "__pycache__/\n")
    put(model / "requirements.txt",
        "# pins\npandas\nspacecost @ git+https://github.com/x/spacecost@v0.24.0\n"
        "spacevalue @ git+https://github.com/x/spacevalue@v0.9.2\n")
    put(model / "requirements-rust.txt", "# es_other @ is a comment\nnumpy\n"
        "cargo_rs @ git+https://github.com/x/spacevalue@v0.9.2#subdirectory=rust\n"
        "es_core @ git+https://github.com/x/spacemission@v0.1.0#subdirectory=rust\n")
    git(model, "init", "-q")
    git(model, "add", ".")
    git(model, "commit", "-qm", "one")
    put(inputs / "asteroid_catalog.csv", "designation\nA1\n")
    put(inputs / "transportation" / "launch_vehicles.csv", "name\nX\n")
    put(inputs / "mineral_value" / "prices-1" / "manifest.json", json.dumps(
        {"files": {"mineral_value_catalog.geo.csv": {"destination": "geo"}}}))
    put(inputs / "mineral_value" / "prices-1" / "mineral_value_catalog.geo.csv", "a\n1\n")
    for name in ("cells", "work"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(guards, "installed", lambda name: TAGS.get(name, (None, None)))
    monkeypatch.setattr(guards, "edited", lambda name: [])
    monkeypatch.setattr(guards, "binary_digest", lambda name: name + "-digest")
    monkeypatch.setattr(guards, "free_gb", lambda path: 100.0)
    settings = Settings("run15", "d", git(model, "rev-parse", "HEAD")[:7], ("geo",),
                        ("benef/on",), "results", "", "", "paired", 12, "digest")
    places = Places(str(model), str(inputs), str(tmp_path / "cells"), str(tmp_path / "work"))
    return settings, places, model


def test_clean_checkout_passes(world):
    """Nothing wrong is None, before a launch and after it."""
    s, p, _model = world
    assert problem(s, p, None) is None
    assert problem(s, p, snapshot(s, p)) is None


def test_versions_are_read_without_importing(world):
    """Versions and pins come from the source as text."""
    _s, p, _model = world
    assert (calc_version(p.model), price_release(p.model)) == ("1.50.0", "prices-1")
    assert pins(p.model) == {"spacecost": "v0.24.0", "spacevalue": "v0.9.2"}
    assert "master" not in sys.modules and "modules.calc" not in sys.modules


def test_a_version_that_is_not_there_is_an_error(world):
    """A version that moved is an error, never a blank."""
    _s, p, model = world
    put(model / "modules" / "calc.py", "class CalcConfig:\n    pass\n")
    with pytest.raises(ValueError) as e:
        calc_version(p.model)
    assert "pipeline_version" in str(e.value)


@pytest.fixture
def engine(world, monkeypatch, tmp_path):
    """The checkout after Stage 4 moved: its calc.py hands over to a pinned package."""
    s, p, model = world
    put(model / "modules" / "calc.py", "import spacemission.calc\n")
    with open(model / "requirements.txt", "a", encoding="utf-8") as fh:
        fh.write("spacemission @ git+https://github.com/x/spacemission@v0.1.0\n")
    git(model, "commit", "-qam", "split")
    site = tmp_path / "site"
    put(site / "spacemission" / "__init__.py", "raise SystemExit('imported')\n")
    put(site / "spacemission" / "calc.py",
        "class CalcConfig:\n    pipeline_version: str = \"1.51.0\"\n")
    monkeypatch.syspath_prepend(str(site))
    monkeypatch.setitem(TAGS, "spacemission", ("0.1.0", "v0.1.0"))
    return dataclasses.replace(s, commit=git(model, "rev-parse", "HEAD")[:7]), p, model


def test_the_version_is_the_pinned_engines(engine):
    """Read from the installed package's source, and nothing is imported."""
    s, p, _model = engine
    assert calc_version(p.model) == "1.51.0"
    assert "spacemission" not in sys.modules
    assert problem(s, p, None) is None
    assert snapshot(s, p)["model"]["pins"]["spacemission"] == "v0.1.0"


def test_the_version_is_in_the_settings_file_where_there_is_one(engine, tmp_path):
    """spacemission 0.2.0 moved the settings; its calc.py still names the field."""
    _s, p, _model = engine
    put(tmp_path / "site" / "spacemission" / "settings.py",
        "class CalcConfig:\n    pipeline_version: str = \"1.52.0\"\n")
    assert calc_version(p.model) == "1.52.0"


def test_another_engine_gives_no_version(engine, monkeypatch):
    """An archive is named by this version, so the wrong engine's is not one."""
    s, p, _model = engine
    monkeypatch.setitem(TAGS, "spacemission", ("0.2.0", "v0.2.0"))
    for said in (str(pytest.raises(ValueError, calc_version, p.model).value),
                 problem(s, p, None)):
        assert "spacemission" in said and "v0.1.0" in said and "v0.2.0" in said


def test_an_edited_engine(engine, monkeypatch):
    """The engine is no longer a file git compares, so pip's record is asked."""
    s, p, _model = engine
    monkeypatch.setattr(guards, "edited", lambda name: (
        ["spacemission/calc.py"] if name == "spacemission" else []))
    assert "spacemission/calc.py" in problem(s, p, None)


def test_edited_reads_pips_own_record(tmp_path, monkeypatch):
    """A changed file and a missing one are named; an untouched one is not."""
    lines = ["demo_pkg/%s.py,sha256=%s,1" % (name, base64.urlsafe_b64encode(
        hashlib.sha256(b"x").digest()).decode().rstrip("=")) for name in ("same", "other", "gone")]
    put(tmp_path / "demo_pkg-1.0.dist-info" / "METADATA", "Name: demo-pkg\nVersion: 1.0\n")
    put(tmp_path / "demo_pkg-1.0.dist-info" / "RECORD",
        "\n".join(lines + ["demo_pkg/__pycache__/same.pyc,,"]) + "\n")
    put(tmp_path / "demo_pkg" / "same.py", "x")
    put(tmp_path / "demo_pkg" / "other.py", "y")
    monkeypatch.syspath_prepend(str(tmp_path))
    assert guards.edited("demo-pkg") == ["demo_pkg/other.py", "demo_pkg/gone.py"]
    assert guards.edited("pytest") == []


def test_edited_model_file(world):
    """An edited model file is named."""
    s, p, model = world
    put(model / "modules" / "calc.py", "x = 1\n")
    assert "modules/calc.py" in problem(s, p, None)


def test_a_staged_model_file(world):
    """A staged one too."""
    s, p, model = world
    put(model / "run_pipeline.py", "x = 1\n")
    git(model, "add", ".")
    assert "run_pipeline.py" in problem(s, p, None)


def test_untracked_model_file(world):
    """And one git has never seen."""
    s, p, model = world
    put(model / "modules" / "json.py", "")
    assert "modules/json.py" in problem(s, p, None)


def test_a_compiled_file_is_not_a_model_file(world):
    """Python's own cache is not a change."""
    s, p, model = world
    put(model / "modules" / "__pycache__" / "calc.pyc", "")
    assert problem(s, p, None) is None


def test_docs_commit_is_fine(world):
    """A later commit that touches no model file may run."""
    s, p, model = world
    put(model / "README.md", "two\n")
    git(model, "commit", "-qam", "docs")
    assert problem(s, p, None) is None


def test_a_model_commit_is_not(world):
    """One that touches a model file may not."""
    s, p, model = world
    put(model / "master.py", "x = 1\n")
    git(model, "commit", "-qam", "model")
    assert "master.py" in problem(s, p, None)


def test_a_commit_this_checkout_lacks(world):
    """A commit that is not here is named."""
    s, p, _model = world
    assert "abcdef0" in problem(dataclasses.replace(s, commit="abcdef0"), p, None)


def test_changed_input(world):
    """An input whose bytes changed since the launch is named."""
    s, p, _model = world
    launched = snapshot(s, p)
    put_path = os.path.join(p.inputs, "transportation", "launch_vehicles.csv")
    with open(put_path, "a", encoding="utf-8") as fh:
        fh.write("Y\n")
    assert "transportation/launch_vehicles.csv" in problem(s, p, launched)


@pytest.mark.parametrize("change", ["added", "removed"])
def test_an_input_that_came_or_went(world, change):
    """So is one that appeared or went."""
    s, p, _model = world
    launched = snapshot(s, p)
    if change == "added":
        with open(os.path.join(p.inputs, "transportation", "new.csv"), "w") as fh:
            fh.write("x\n")
    else:
        os.remove(os.path.join(p.inputs, "transportation", "launch_vehicles.csv"))
    assert "transportation/" in problem(s, p, launched)


def test_a_missing_input_before_any_launch(world):
    """An input a cell needs is asked for before any launch."""
    s, p, _model = world
    os.remove(os.path.join(p.inputs, "asteroid_catalog.csv"))
    assert "asteroid_catalog.csv" in problem(s, p, None)


def test_changed_package(world, monkeypatch):
    """A package that moved is named with both versions."""
    s, p, _model = world
    launched = snapshot(s, p)
    assert launched["packages"]["pandas"] == "2.3.3"
    monkeypatch.setattr(guards, "installed", lambda name: (
        ("3.0.5", None) if name == "pandas" else TAGS[name]))
    said = problem(s, p, launched)
    assert "pandas" in said and "2.3.3" in said and "3.0.5" in said


def test_changed_rust(world, monkeypatch):
    """A rebuilt Rust binary is named, whatever its version says."""
    s, p, _model = world
    launched = snapshot(s, p)
    monkeypatch.setattr(guards, "binary_digest", lambda name: name + "-other")
    assert "es_core" in problem(s, p, launched)


def test_the_compiled_modules_are_the_ones_the_checkout_installs(world):
    """One or several, from a tag or a file; a checkout that names none is refused."""
    s, p, model = world
    assert guards.binaries(p.model) == ["cargo_rs", "es_core"]
    assert snapshot(s, p)["binaries"] == {n: n + "-digest" for n in ("cargo_rs", "es_core")}
    put(model / "requirements-rust.txt",
        "es_core @ https://github.com/x/y/releases/download/v1/es_core-1-win.whl ; os_name=='nt'\n"
        "es_core @ https://github.com/x/y/releases/download/v1/es_core-1-linux.whl\n")
    assert guards.binaries(p.model) == ["es_core"]
    put(model / "requirements-rust.txt", "# es_core @ somewhere\n")
    assert "no compiled module" in str(pytest.raises(ValueError, guards.binaries, p.model).value)


def test_no_rust_at_all(world, monkeypatch):
    """A missing Rust part stops a run."""
    s, p, _model = world
    for gone in ("cargo_rs", "es_core"):
        monkeypatch.setattr(guards, "binary_digest", lambda name: None if name == gone else "d")
        assert problem(s, p, None).startswith(gone + " is not installed")


def test_run_toml_edited_after_launch(world):
    """The run's own settings may not change under it."""
    s, p, _model = world
    launched = snapshot(s, p)
    assert "run.toml" in problem(dataclasses.replace(s, digest="other"), p, launched)


@pytest.mark.parametrize("where", ["work", "cells"])
def test_low_disk(world, monkeypatch, where):
    """Under 8 GB free on either disk stops it and says how much is left."""
    s, p, _model = world
    monkeypatch.setattr(guards, "free_gb",
                        lambda path: 7.9 if path == getattr(p, where) else 100.0)
    said = problem(s, p, None)
    assert "7.9" in said and getattr(p, where) in said


def test_destination_without_prices(world):
    """A destination the price release lacks is named."""
    s, p, _model = world
    assert "leo" in problem(dataclasses.replace(s, destinations=("geo", "leo")), p, None)


def test_a_wrong_pin_is_named_with_both_tags(world, monkeypatch):
    """The tag wanted and the tag installed."""
    _s, p, _model = world
    monkeypatch.setattr(guards, "installed", lambda name: (
        ("0.23.0", "v0.23.0") if name == "spacecost" else TAGS[name]))
    said = pin_problem(p.model)
    assert "spacecost" in said and "v0.24.0" in said and "v0.23.0" in said


def test_a_package_not_installed_from_a_tag(world, monkeypatch):
    """A package with no tag cannot be the pinned one."""
    _s, p, _model = world
    monkeypatch.setattr(guards, "installed", lambda name: (
        ("0.24.0", None) if name == "spacecost" else TAGS[name]))
    assert "spacecost" in pin_problem(p.model)


def test_the_pin_is_checked_first(world, monkeypatch):
    """Pins come first: a wrong one explains the rest."""
    s, p, model = world
    put(model / "modules" / "calc.py", "x = 1\n")
    monkeypatch.setattr(guards, "installed", lambda name: (None, None))
    assert "spacecost" in problem(s, p, None)


def test_the_real_packages_can_be_asked():
    """The real lookup, on a package that is here and one that is not."""
    version, tag = guards.installed.__wrapped__("pytest") if hasattr(
        guards.installed, "__wrapped__") else guards.installed("pytest")
    assert version == pytest.__version__ and tag is None
    assert guards.installed("no-such-package") == (None, None)
    assert guards.binary_digest("no_such_module") is None


def manifest(places, tag, sha=None):
    """Stage 1's note of which release the catalog came from."""
    path = os.path.join(places.inputs, "asteroid_catalog.csv")
    with open(path, "rb") as fh:
        sha = sha or hashlib.sha256(fh.read()).hexdigest()
    with open(os.path.join(places.inputs, "catalog_manifest.json"), "w") as fh:
        json.dump({"release_tag": tag, "catalog_csv": {"sha256": sha}}, fh)


def test_a_catalog_of_another_release(world):
    """A repin without Stage 1 leaves the old catalog, which every stamp accepts."""
    s, p, _model = world
    manifest(p, "data-0")
    said = problem(s, p, None)
    assert "data-0" in said and "data-1" in said
    manifest(p, "data-1")
    assert problem(s, p, None) is None


@pytest.fixture
def split(world):
    """The same checkout, with the catalog as its release cuts it: two files."""
    _s, p, _model = world
    table = os.path.join(p.inputs, "catalog_composition.csv")
    put(pathlib.Path(table), "comp_class\nS\n")
    shas = {}
    for name in ("asteroid_catalog.csv", "catalog_composition.csv"):
        with open(os.path.join(p.inputs, name), "rb") as fh:
            shas[name] = hashlib.sha256(fh.read()).hexdigest()
    with open(os.path.join(p.inputs, "catalog_manifest.json"), "w") as fh:
        json.dump({"release_tag": "data-1", "catalog_csv": {"sha256": "the whole one's"},
                   "working_csv": {"sha256": shas["asteroid_catalog.csv"]},
                   "files": {"composition.csv": {"sha256": shas["catalog_composition.csv"]}}}, fh)
    return world


def test_a_split_catalog_is_its_release_too(split):
    """Both of its files are inputs, and the record names the release."""
    s, p, _model = split
    assert problem(s, p, None) is None
    said = snapshot(s, p)
    assert said["model"]["pins"]["catalog_release"] == "data-1"
    assert {"asteroid_catalog.csv", "catalog_composition.csv"} <= set(said["inputs"])


def test_a_split_catalog_cut_down_is_no_release(split):
    """Its table is still the release's, and its bodies are not."""
    s, p, _model = split
    put(pathlib.Path(p.inputs) / "asteroid_catalog.csv", "designation\nA2\n")
    assert snapshot(s, p)["model"]["pins"]["catalog_release"] is None


def test_a_split_catalog_with_another_table_is_no_release(split):
    """What each class is made of is half of the catalog."""
    s, p, _model = split
    launched = snapshot(s, p)
    put(pathlib.Path(p.inputs) / "catalog_composition.csv", "comp_class\nC\n")
    assert snapshot(s, p)["model"]["pins"]["catalog_release"] is None
    assert "catalog_composition.csv" in problem(s, p, launched)
    os.remove(os.path.join(p.inputs, "catalog_composition.csv"))
    assert snapshot(s, p)["model"]["pins"]["catalog_release"] is None


def test_the_snapshot_names_the_release_only_of_its_own_bytes(world):
    """A cut-down catalog runs, and is not recorded as the release it came from."""
    s, p, _model = world
    manifest(p, "data-1")
    said = snapshot(s, p)["model"]
    assert said["master_version"] == "1.102.0"
    assert said["pins"] == {"catalog_release": "data-1", "price_release": "prices-1",
                            "spacecost": "v0.24.0", "spacevalue": "v0.9.2"}
    manifest(p, "data-1", sha="0" * 64)
    assert problem(s, p, None) is None
    assert snapshot(s, p)["model"]["pins"]["catalog_release"] is None


def test_a_later_docs_release_is_not_a_change(world):
    """What the run is described by is noted, not held: only its code is."""
    s, p, model = world
    launched = snapshot(s, p)
    launched["model"]["master_version"] = "1.0.0"
    assert problem(s, p, launched) is None and changed(s, p, launched) is None


def test_changed_does_not_ask_about_the_disk(world, monkeypatch):
    """After a cell: the code, the packages and the inputs, not the free space."""
    s, p, model = world
    launched = snapshot(s, p)
    monkeypatch.setattr(guards, "free_gb", lambda path: 0.1)
    assert changed(s, p, launched) is None and changed(s, p, None) is None
    put(model / "modules" / "calc.py", "x = 1\n")
    assert "modules/calc.py" in changed(s, p, launched)


def test_free_space_of_a_drive_that_is_not_there(monkeypatch):
    """Not looked for forever."""
    monkeypatch.setattr(guards.os.path, "exists", lambda path: False)
    assert guards.free_gb(os.path.join("Q:" + os.sep, "archives")) is None


def test_a_drive_that_is_not_there(world, monkeypatch):
    """Named."""
    s, p, _model = world
    monkeypatch.setattr(guards, "free_gb", lambda path: None if path == p.cells else 100.0)
    said = problem(s, p, None)
    assert p.cells in said and "drive" in said
