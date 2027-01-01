"""Publishing a recorded run, with GitHub played by a dictionary."""
import gzip
import json
import os
import subprocess

import pytest
from spaceview.columns import FROM_CATALOG, NEEDED

import runs
from runtool import publish
from runtool.archive import digest
from runtool.places import Places
from runtool.publish import (PublishError, archives, economies, notes, release, small_copies, small_name,
                             write_down)

CELL = "geo__benef__search-on"
ARCHIVE = CELL + "__calc-1.50.1.csv.gz"
HEAD = list(NEEDED) + ["semi_major_axis_au", "launch_cost_usd"]


def run_of(tmp_path, rows=("A1", "B2")):
    """A recorded run of one cell, its archive and the catalog it read."""
    cells, inputs = tmp_path / "cells", tmp_path / "inputs"
    cells.mkdir()
    inputs.mkdir()
    values = {"total_cost_usd": "9.5", "gross_value_usd": "2.5", "semi_major_axis_au": "1.25"}
    lines = [HEAD] + [[body if c == "designation" else values.get(c, "7") for c in HEAD]
                      for body in rows]
    with gzip.open(cells / ARCHIVE, "wt", encoding="utf-8", newline="") as fh:
        fh.write("".join(",".join(r) + "\r\n" for r in lines))
    names = ["designation", "semi_major_axis_au"] + [
        c for c in FROM_CATALOG if c not in ("designation", "semi_major_axis_au")]
    (inputs / "asteroid_catalog.csv").write_text("".join(
        ",".join(r) + "\n" for r in [names] + [
            [body, "1.25"] + ["0.5"] * (len(names) - 2) for body in rows]))
    record = {"campaign": "after the price change", "run": "run15", "commit": "6a09488",
              "master_version": "1.107.0",
              "pins": {"catalog_release": "data-1", "price_release": "prices-1"},
              "done": [{"cell": CELL, "archive": ARCHIVE, "calc_version": "1.50.1",
                        "gz_sha256": digest(cells / ARCHIVE), "rows_out": len(rows),
                        "best_obj": 3.8, "median_obj": 5887.40591, "winner": "A1"}]}
    return record, Places(str(tmp_path), str(inputs), str(cells), str(tmp_path / "work"))


class GitHub:
    """`gh` as far as publishing goes: one repository's releases."""

    def __init__(self, monkeypatch):
        """Nothing is published, and every upload arrives whole."""
        self.releases, self.sent, self.spoil = {}, [], ()
        monkeypatch.setattr(publish, "_gh", self)

    def __call__(self, here, _release, verb, tag, *rest):
        """One `gh release` command."""
        if verb == "view":
            if tag not in self.releases:
                raise PublishError("gh release view: release not found")
            got = self.releases[tag]
            return json.dumps({"isDraft": got["draft"], "url": "https://x/" + tag, "assets": [
                {"name": n, "digest": "sha256:" + s} for n, s in got["assets"].items()]})
        if verb == "create":
            assert "--draft" in rest and tag not in self.releases
            self.releases[tag] = {"draft": True, "assets": {}}
        elif verb == "upload":
            name = os.path.basename(rest[0])
            self.sent.append(name)
            assert self.releases[tag]["draft"]
            self.releases[tag]["assets"][name] = "0" if name in self.spoil else digest(rest[0])
        elif verb == "edit":
            assert "--draft=false" in rest
            self.releases[tag]["draft"] = False
        return ""


def ready(tmp_path):
    """The run's files, as they are sent."""
    record, places = run_of(tmp_path)
    folder = tmp_path / "work" / "publish"
    whole, small = archives(record, places), small_copies(record, places, str(folder))
    (tmp_path / "record.json").write_text(json.dumps(record))
    return record, whole, small, whole + small + write_down(
        record, str(tmp_path / "record.json"), whole + small, str(folder))


def test_a_run_goes_out_whole(monkeypatch, tmp_path):
    """Every file, as a draft until all of them are there; then never again."""
    hub, (_record, _whole, _small, files) = GitHub(monkeypatch), ready(tmp_path)
    assert release(".", "results-run15", "t", "n", files, "c") == "https://x/results-run15"
    out = hub.releases["results-run15"]
    assert not out["draft"]
    assert sorted(out["assets"]) == sorted(
        [ARCHIVE, small_name(ARCHIVE), "record.json", "SHA256SUMS"])
    hub.sent.clear()
    assert release(".", "results-run15", "t", "n", files, "c") and hub.sent == []


def test_a_spoiled_upload_leaves_a_draft(monkeypatch, tmp_path):
    """And the next try sends that file and no other."""
    hub, (*_, files) = GitHub(monkeypatch), ready(tmp_path)
    hub.spoil = (ARCHIVE,)
    with pytest.raises(PublishError, match="still a draft.*" + ARCHIVE):
        release(".", "results-run15", "t", "n", files, "c")
    assert hub.releases["results-run15"]["draft"]
    hub.spoil, hub.sent = (), []
    release(".", "results-run15", "t", "n", files, "c")
    assert hub.sent == [ARCHIVE] and not hub.releases["results-run15"]["draft"]


def test_a_published_run_is_not_changed(monkeypatch, tmp_path):
    """Other bytes under its name are refused, not sent."""
    hub, (*_, files) = GitHub(monkeypatch), ready(tmp_path)
    release(".", "results-run15", "t", "n", files, "c")
    hub.sent.clear()
    with pytest.raises(PublishError, match="out already.*SHA256SUMS"):
        release(".", "results-run15", "t", "n", files[:-1] + [(files[-1][0], "other")], "c")
    assert hub.sent == []


def test_only_not_found_means_there_is_none(monkeypatch):
    """No answer from GitHub is not an empty one."""
    def gone(*_args):
        """A machine that is offline."""
        raise PublishError("gh release view: error connecting to api.github.com")
    monkeypatch.setattr(publish, "_gh", gone)
    with pytest.raises(PublishError, match="connecting"):
        release(".", "results-run15", "t", "n", [], "c")


def test_an_archive_is_the_one_on_record(monkeypatch, tmp_path):
    """Missing, changed and online-only ones are each named."""
    record, places = run_of(tmp_path)
    path = os.path.join(places.cells, ARCHIVE)
    monkeypatch.setattr(publish, "online_only", lambda p: True)
    with pytest.raises(PublishError, match="--download"):
        archives(record, places)
    asked = []
    monkeypatch.setattr(publish, "fetch", asked.append)
    archives(record, places._replace(download=True))
    assert asked == [path]
    monkeypatch.setattr(publish, "online_only", lambda p: False)
    with open(path, "ab") as fh:
        fh.write(b"x")
    with pytest.raises(PublishError, match="not the archive the record names"):
        archives(record, places)
    os.remove(path)
    with pytest.raises(PublishError, match="not there"):
        archives(record, places)


def test_a_small_copy_has_every_body_on_record(tmp_path):
    """One of another length is not kept, nor one another catalog would give."""
    record, places = run_of(tmp_path)
    record["done"][0]["rows_out"] = 3
    with pytest.raises(PublishError, match="2 rows and the record says 3"):
        small_copies(record, places, str(tmp_path / "small"))
    record["done"][0]["rows_out"] = 2
    catalog = tmp_path / "inputs" / "asteroid_catalog.csv"
    right = catalog.read_text()
    catalog.write_text(right.replace("1.25", "1.26"))
    with pytest.raises(PublishError, match="not the catalog of this result"):
        small_copies(record, places, str(tmp_path / "small"))
    catalog.write_text(right)
    (path, sha), = small_copies(record, places, str(tmp_path / "small"))
    assert digest(path) == sha
    os.remove(catalog)                  # and it is made once
    assert small_copies(record, places, str(tmp_path / "small")) == [(path, sha)]


def test_the_text_names_every_file_and_its_terms(tmp_path):
    """What is there, what it is worth, and whose it is."""
    record, whole, small, files = ready(tmp_path)
    text = notes(record, whole, small)
    for path, sha in whole + small:
        assert "| `%s` | %s | `%s` |" % (os.path.basename(path),
                                         format(os.path.getsize(path), ","), sha) in text
    assert "| `%s` | 2 | 3.8000x | A1 | 5,887.4059x |" % CELL in text
    for said in ("CC BY-NC 3.0 IGO", "10.1051/0004-6361/202244878", "10.26033/18S3-2Z54",
                 "mission Gaia", "Minor Planet Center", "MP3C", "ISAS/JAXA", "data-1", "prices-1"):
        assert said in text
    with open(files[-1][0], encoding="utf-8") as fh:
        assert fh.read() == "".join("%s  %s\n" % (sha, os.path.basename(p))
                                    for p, sha in whole + small)


def test_the_command(monkeypatch, tmp_path, capsys):
    """An uncommitted record is refused; `--dry-run` sends nothing."""
    record, places = run_of(tmp_path)
    here = tmp_path / "spaceruns"
    folder = here / "runs" / "run15"
    folder.mkdir(parents=True)
    (tmp_path / "modules").mkdir()
    for name in ("master.py", "modules/calc.py"):
        (tmp_path / name).write_text("")
    (folder / "run.toml").write_text(
        'description = "d"\ncommit = "6a09488"\ndestinations = ["geo"]\n'
        'cells = ["benef/on"]\npurpose = "results"\n')
    monkeypatch.setattr(runs, "HERE", str(here))
    hub, work = GitHub(monkeypatch), tmp_path.parent / (tmp_path.name + "_work")
    ask = ["publish", "run15", "--economicspace", str(tmp_path), "--inputs", places.inputs,
           "--cells", places.cells, "--work", str(work)]
    assert runs.main(ask) == 1 and "`record` writes it" in capsys.readouterr().out
    (folder / "record.json").write_text(json.dumps(record))
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(git + ["init", "-q"], cwd=here, check=True)
    assert runs.main(ask) == 1 and hub.sent == []
    for args in (["add", "."], ["commit", "-qm", "x"]):
        subprocess.run(git + args, cwd=here, check=True, capture_output=True)
    assert runs.main(ask + ["--dry-run"]) == 0
    assert hub.releases == {} and "4 files" in capsys.readouterr().out
    assert runs.main(ask) == 0
    assert "https://x/results-run15" in capsys.readouterr().out and len(hub.sent) == 4


def test_the_economys_files_go_out_with_it(tmp_path):
    """Held to the record, and named in the text."""
    record, places = run_of(tmp_path)
    folder = tmp_path / "cells" / "economy"
    folder.mkdir()
    path = folder / (CELL + "__calc-1.50.1__economy_hubs.csv")
    path.write_text("place,size\n")
    assert economies(record, places) == []
    record["done"][0]["economy"] = {"files": {path.name: digest(path)}}
    (kept, sha), = economies(record, places)
    text = notes(record, [(kept, sha)], [(kept, sha)], [(kept, sha)])
    assert "every hub at once" in text and "| `%s` |" % path.name in text
    path.write_text("place,size\nleo,2\n")
    with pytest.raises(PublishError):
        economies(record, places)
    path.unlink()
    with pytest.raises(PublishError):
        economies(record, places)
