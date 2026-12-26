"""A finished cell's result, compressed, read back, and named once."""
import gzip
import hashlib

import pytest

from runtool import archive
from runtool.archive import (ArchiveDamaged, ArchiveTaken, columns_of, digest,
                             digest_inside, for_comparing, keep_columns, store)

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


TEXT = (b'designation,notes,payload_kg,pipeline_version\r\n'
        b'A1,"a, ""b""\nc",1e-07,1.50.1\r\n1986 DA,,0.10,1.50.1\r\n')


def test_the_small_copy_has_the_columns_asked_for(paths):
    """In the result's order, their text as it was, and the result still there."""
    csv, final = paths
    csv.write_bytes(TEXT)
    keep_columns(str(csv), str(final), {"payload_kg", "designation", "notes", "not_there"})
    small = final.parent / "columns" / final.name
    assert str(small) == columns_of(str(final))
    assert gzip.decompress(small.read_bytes()) == (
        b'designation,notes,payload_kg\r\nA1,"a, ""b""\nc",1e-07\r\n1986 DA,,0.10\r\n')
    assert csv.read_bytes() == TEXT and [p.name for p in small.parent.iterdir()] == [final.name]


def test_a_small_copy_of_an_archive_that_never_was_is_replaced(paths):
    """One left by a kill before the archive had its name is not in the way."""
    csv, final = paths
    keep_columns(str(csv), str(final), {"designation"})
    keep_columns(str(csv), str(final), {"designation", "payload_kg"})
    assert gzip.decompress((final.parent / "columns" / final.name).read_bytes()) == DATA


def test_a_small_copy_that_does_not_read_back_is_dropped(paths, monkeypatch):
    """The same care as the archive's."""
    csv, final = paths
    kept = archive.csv.writer

    def wrong(fh, **how):
        """A writer that loses a digit."""
        out = kept(fh, **how)

        class Out:
            """Its rows, one of them wrong."""
            writerows = staticmethod(lambda rows: out.writerows(
                [x.replace("10", "1") for x in row] for row in rows))
        return Out
    monkeypatch.setattr(archive.csv, "writer", wrong)
    with pytest.raises(ArchiveDamaged):
        keep_columns(str(csv), str(final), {"designation", "payload_kg"})
    assert csv.exists() and list((final.parent / "columns").iterdir()) == []


def test_what_a_comparison_opens(paths):
    """The small copy where there is one, and the archive where there is none."""
    csv, final = paths
    assert for_comparing(str(final)) == str(final)
    keep_columns(str(csv), str(final), {"designation"})
    assert for_comparing(str(final)) == columns_of(str(final))
