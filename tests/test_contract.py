"""What `modelcell.py` takes from economicspace, held to the list its own
`verify_docs.py` check 18 resolves, so neither repository can move alone."""
import ast
import importlib.util
import os
import sys
import types

import pytest

from runtool import guards, modelcell, onecell

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.abspath(os.environ.get("ECONOMICSPACE_DIR")
                        or os.path.join(HERE, os.pardir, "economicspace"))


def agreed():
    """economicspace's `RUNS_READS`, read from its source."""
    with open(os.path.join(MODEL, "verify_docs.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in tree.body:
        targets = getattr(node, "targets", None) or [getattr(node, "target", None)]
        if any(getattr(t, "id", None) == "RUNS_READS" for t in targets):
            return ast.literal_eval(node.value)
    pytest.fail("%s has no RUNS_READS" % os.path.join(MODEL, "verify_docs.py"))


def read_here():
    """The same mapping, from the attributes `modelcell.py` takes."""
    with open(modelcell.__file__, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    found = {"run_pipeline": set(), "master": set(), "calc": set(),
             "CALC_CONFIG": set(modelcell.FIELDS)}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id in found):
            found[node.value.id].add(node.attr)
    return found


def test_both_lists_are_the_same():
    """Each name read here is on economicspace's list, and back."""
    want, have = agreed(), read_here()
    assert {k: sorted(v) for k, v in have.items()} == {k: sorted(v) for k, v in want.items()}
    assert all(have.values())


def test_the_source_reads_find_what_they_look_for():
    """The real checkout has each literal the guards read."""
    assert guards.calc_version(MODEL).count(".") == 2
    assert guards.master_version(MODEL).count(".") == 2
    assert guards.price_release(MODEL).startswith("prices-")
    assert guards.catalog_release(MODEL).startswith("data-")
    assert {"spacecost", "spacevalue"} <= set(guards.pins(MODEL))
    assert "es_core" in guards.binaries(MODEL)


def codes(source):
    """The code of every warning a model's source gives."""
    return {node.args[0].value for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_warn"}


def source_of_the_model():
    """All of it, whichever of its files a warning is in."""
    paths = [os.path.join(MODEL, "modules", "calc.py")]
    if guards.ENGINE in guards.pins(MODEL):
        package = os.path.dirname(importlib.util.find_spec(guards.ENGINE).origin)
        paths = sorted(os.path.join(package, n) for n in os.listdir(package)
                       if n.endswith(".py"))
    text = []
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            text.append(fh.read())
    return "\n".join(text)


def test_the_model_still_says_each_warning():
    """A new warning is on one of the two lists before a run meets it, and a
    reworded one of an older model would let a doubtful result in."""
    text = source_of_the_model()
    assert codes("_warn(\"a\", \"said\")\n_warn(\"b\")\nwarn(\"c\")\n") == {"a", "b"}
    if codes(text):
        assert codes(text) == set(onecell.DOUBTS + onecell.NOTED)
    else:
        assert [w for w in onecell.WARNINGS if w not in text] == []
    assert not set(onecell.DOUBTS) & set(onecell.NOTED)


def test_the_paths_a_cell_runs_are_there():
    """The files a run is held to exist in the real checkout."""
    missing = [p for p in guards.MODEL_PATHS if not os.path.exists(os.path.join(MODEL, p))]
    assert missing == []


def test_a_field_the_model_no_longer_has_stops_the_cell():
    """A renamed setting stops the cell."""
    class Config:
        """A config without `eval_row_cap`."""
        output_dir = ""
    with pytest.raises(SystemExit) as e:
        modelcell.put(Config(), {"output_dir": "x", "eval_row_cap": 0})
    assert "eval_row_cap" in str(e.value)


def test_a_model_without_rust_is_refused_by_its_own_reason():
    """calc names its solver only once Rust has loaded, so ask what is always there."""
    calc = types.SimpleNamespace(_ES_CORE=None, _ES_LOOP=None, _ES_LADDER=None,
                                 _NATIVE_FRAME=True, _NATIVE_LOOP=True,
                                 _RUST_STATUS="off (es_core is not installed)")
    with pytest.raises(SystemExit) as e:
        modelcell.require_rust(calc, ["es_core"])
    assert "es_core is not installed" in str(e.value)


@pytest.mark.parametrize("planted", ["cargo_x", "es_x", None])
def test_a_planted_build_is_refused(monkeypatch, planted):
    """Each compiled module the checkout installs is asked, whatever they are called."""
    calc = types.SimpleNamespace(_ES_CORE=1, _ES_LOOP=1, _ES_LADDER=1, _NATIVE_FRAME=1,
                                 _NATIVE_LOOP=1, _RUST_STATUS="on")
    for name in ("cargo_x", "es_x"):
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(
            planted_defect=lambda name=name: name == planted))
    if planted is None:
        assert modelcell.require_rust(calc, ["cargo_x", "es_x"]) is None
        return
    with pytest.raises(SystemExit) as e:
        modelcell.require_rust(calc, ["cargo_x", "es_x"])
    assert str(e.value).startswith(planted + " is a planted build")
