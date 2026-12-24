"""The two comparisons, on made-up results of a few rows."""
import gzip
import io

import pytest

from runtool.compare import CompareError, identical, paired, summary, table

HEAD = ("designation,vehicle,total_cost_usd,gross_value_usd,payload_kg,"
        "settle_repairs,pipeline_version,catalog_date")


def text(rows, version="1.0.0", date="2026-12-01", head=HEAD):
    """A result: rows of (designation, vehicle, cost, value, payload, repairs)."""
    lines = [head] + [",".join(map(str, r)) + ",%s,%s" % (version, date) for r in rows]
    return "\r\n".join(lines) + "\r\n"


def same(old, new):
    """`identical` on two texts."""
    return identical(io.BytesIO(old.encode()), io.BytesIO(new.encode()))


def packed(tmp_path, name, content):
    """The path of a gzip archive holding `content`."""
    path = tmp_path / name
    with gzip.open(path, "wb") as fh:
        fh.write(content.encode())
    return str(path)


OLD = [("A1", "X", 200, 100, 10, 0), ("B2", "X", 300, 100, 20, 0),
       ("C3", "Y", 500, 100, 30, 0), ("69260", "Y", 700, 100, 40, 0)]


def test_identical_ignores_only_provenance():
    """Two stamps may differ; the six other columns may not."""
    r = same(text(OLD), text(OLD, "2.0.0", "2026-12-24"))
    assert (r["verdict"], r["rows"], r["shared_columns"]) == ("IDENTICAL", 4, 6)


def test_one_changed_cell_differs():
    """One changed value is a DIFFER that names its row and column."""
    new = [("A1", "X", 200, 100, 11, 0)] + OLD[1:]
    r = same(text(OLD), text(new))
    assert r["verdict"] == "DIFFER" and list(r["columns_differ"]) == ["payload_kg"]
    assert r["columns_differ"]["payload_kg"] == {
        "rows": 1, "first": [{"row": 1, "ref": "10", "new": "11"}]}


def test_a_missing_row_differs():
    """A shorter file differs though every row it has is equal."""
    r = same(text(OLD), text(OLD[:-1]))
    assert (r["verdict"], r["extra_rows"], r["rows_differ"]) == ("DIFFER", 1, 0)


def test_a_new_column_differs_and_says_so():
    """A changed header differs and is reported as that."""
    r = same(text(OLD), text(OLD, head=HEAD.replace("vehicle", "rocket")))
    assert (r["verdict"], r["header_equal"], r["shared_columns"]) == ("DIFFER", False, 5)


def test_two_empty_files_are_not_identical():
    """No rows is no evidence."""
    assert same(text([]), text([]))["verdict"] == "DIFFER"


def test_a_file_with_no_header_is_an_error():
    """A file with nothing in it cannot be compared."""
    with pytest.raises(CompareError):
        same("", text(OLD))


def test_paired_counts(tmp_path):
    """Each body is counted once: better, worse, lost or gained."""
    new = [("A1", "X", 100, 100, 10, 4), ("B2", "X", 303, 100, 20, 0),
           ("C3", "Y", 500, 100, 30, 0), ("D4", "Y", 90, 100, 40, 9)]
    r = paired(packed(tmp_path, "o.gz", text(OLD)),
               packed(tmp_path, "n.gz", text(new, "1.1.0")))
    assert (r["better"], r["worse"], r["lost"], r["gained"]) == (1, 1, 1, 1)
    assert (r["better_1pct"], r["better_10pct"], r["better_half"]) == (1, 1, 0)
    assert (r["rows_old"], r["rows"], r["profitable"], r["rescued"]) == (4, 4, 1, 2)
    assert (r["winner_old"], r["winner"]["designation"]) == ("A1", "D4")
    assert (r["best_old"], r["best"]) == (2.0, 0.9)
    assert r["stamps"] == [["1.0.0"], ["1.1.0"]]
    assert (r["lost_best_r"], r["gained_best_r"]) == (7.0, 0.9)
    assert r["paired_median"] == 1.0 and r["min"] == 0.5
    assert r["worst"][0][0] == "B2"


def test_a_result_without_the_repairs_column(tmp_path):
    """An older result has no rescued count, not zero."""
    a = packed(tmp_path, "o.gz", text(OLD, head=HEAD.replace("settle_repairs", "other")))
    assert paired(a, a)["rescued"] is None


def test_no_shared_body_is_an_error(tmp_path):
    """Two results with no body in common cannot be paired."""
    a = packed(tmp_path, "o.gz", text(OLD[:2]))
    b = packed(tmp_path, "n.gz", text(OLD[2:]))
    with pytest.raises(CompareError) as e:
        paired(a, b)
    assert "no body" in str(e.value)


def test_an_empty_result_is_an_error(tmp_path):
    """An empty result is named, whichever side it is on."""
    a, b = packed(tmp_path, "o.gz", text(OLD)), packed(tmp_path, "n.gz", text([]))
    for pair in ((a, b), (b, a)):
        with pytest.raises(CompareError) as e:
            paired(*pair)
        assert "n.gz" in str(e.value)


def test_a_repeated_body_is_an_error(tmp_path):
    """A body on two rows is named rather than paired twice."""
    a = packed(tmp_path, "o.gz", text(OLD + OLD[:1]))
    with pytest.raises(CompareError) as e:
        paired(a, a)
    assert "A1" in str(e.value)


def test_a_designation_stays_text(tmp_path):
    """A designation of digits keeps its zeros and gains no decimal."""
    digits = [("69260", "Y", 700, 100, 40, 0), ("00123", "Y", 600, 100, 40, 0)]
    a = packed(tmp_path, "o.gz", text(digits))
    r = paired(a, a)
    assert r["winner_old"] == "00123" and r["winner"]["designation"] == "00123"


def test_the_table_is_a_row_per_cell_and_a_total(tmp_path):
    """The release note's table, to the character."""
    a = packed(tmp_path, "o.gz", text(OLD))
    b = packed(tmp_path, "n.gz", text([("A1", "X", 100, 100, 10, 0)] + OLD[1:]))
    got = table({"geo": paired(a, b), "leo": paired(a, a)})
    lines = got.splitlines()
    assert lines[0].startswith("| cell | best before | best now |")
    assert lines[2] == ("| `geo` | 2.0000x | 1.0000x | 4.0000x | 4.0000x | 4 | 0 | 0 | 1 | 0 |")
    assert lines[3].startswith("| `leo` | 2.0000x | 2.0000x |")
    assert lines[4].startswith("| **total** |") and "| 8 | 0 | 0 | 1 | 0 |" in lines[4]
    assert got.isascii()


def test_a_summary(tmp_path):
    """One archive's rows, winner, best and median."""
    got = summary(packed(tmp_path, "o.gz", text(OLD)))
    assert (got["rows_out"], got["winner"], got["best_obj"], got["median_obj"]) == (
        4, "A1", 2.0, 4.0)
    assert (got["vehicle"], got["spectral"], got["fleet_ships"]) == ("X", None, None)
