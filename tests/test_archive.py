"""A finished cell's result, compressed, read back, and named once."""
import gzip
import hashlib

import pytest

from runtool import archive
from runtool.archive import ArchiveDamaged, ArchiveTaken, digest, digest_inside, store

DATA = b"designation,payload_kg\r\nA1,10\r\n" * 50


@pytest.fixture
def paths(tmp_path):
    """(the raw result, the archive's name): the result exists."""
    csv = tmp_path / "out" / "profitability_catalog.csv"
    csv.parent.mkdir()
    csv.write_bytes(DATA)
    (tmp_path / "cells").mkdir()
    return csv, tmp_path / "cells" / "geo__calc-1.csv.gz"


def test_store(paths):
    """The csv becomes the archive, its digests are noted first, nothing else is left."""
    csv, final = paths
    noted = []
    got = store(str(csv), str(final), noted.append)
    assert gzip.decompress(final.read_bytes()) == DATA
    assert got == {"csv_sha256": hashlib.sha256(DATA).hexdigest(),
                   "gz_sha256": hashlib.sha256(final.read_bytes()).hexdigest()}
    assert noted == [got] and not csv.exists()
    assert [p.name for p in final.parent.iterdir()] == [final.name]


def test_store_never_replaces(paths):
    """A name that is taken stops it, and both files are as they were."""
    csv, final = paths
    final.write_bytes(b"someone else's")
    with pytest.raises(ArchiveTaken):
        store(str(csv), str(final), lambda got: None)
    assert final.read_bytes() == b"someone else's" and csv.exists()


def test_a_name_taken_while_compressing_is_not_replaced(paths):
    """The last moment counts too: another's archive stays."""
    csv, final = paths
    with pytest.raises(ArchiveTaken):
        store(str(csv), str(final), lambda got: final.write_bytes(b"theirs"))
    assert final.read_bytes() == b"theirs" and csv.exists()


def test_store_refuses_a_damaged_copy(paths, monkeypatch):
    """A copy that does not read back is dropped, and the csv kept."""
    csv, final = paths
    monkeypatch.setattr(archive, "digest_inside", lambda path: "0" * 64)
    noted = []
    with pytest.raises(ArchiveDamaged):
        store(str(csv), str(final), noted.append)
    assert csv.exists() and noted == [] and list(final.parent.iterdir()) == []


def test_a_part_left_by_a_kill_is_written_over(paths):
    """Half a copy from a killed run is not in the way."""
    csv, final = paths
    (final.parent / (final.name + ".part")).write_bytes(b"half")
    store(str(csv), str(final), lambda got: None)
    assert gzip.decompress(final.read_bytes()) == DATA
    assert [p.name for p in final.parent.iterdir()] == [final.name]


def test_digests(paths):
    """The digest inside an archive is the digest of what was compressed."""
    csv, final = paths
    final.write_bytes(gzip.compress(DATA))
    assert digest(str(csv)) == digest_inside(str(final)) == hashlib.sha256(DATA).hexdigest()


def test_a_file_held_for_a_moment_is_retried(paths, monkeypatch):
    """A rename the system refuses for a moment is tried again."""
    csv, final = paths
    real, tries = archive.rename_once, []

    def held(old, new):
        """Refused twice, as a sync client does, then allowed."""
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError(5, "held")
        real(old, new)
    monkeypatch.setattr(archive, "rename_once", held)
    monkeypatch.setattr(archive.time, "sleep", lambda s: None)
    store(str(csv), str(final), lambda got: None)
    assert len(tries) == 3 and final.exists() and not csv.exists()
