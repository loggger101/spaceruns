"""One cell of run12 (calc 1.49.10 at master 1.99.9), in RUST MODE; run11's cell.py.

    py cell.py <destination> <raw|benef> <off|on>

python_attempt/cell.py (the Python cells of 2026-11-20) except that
ECONOMICSPACE_RUST=1 is set before anything imports calc, so a stale or
missing extension is a refusal and never a quiet fall back to Python (which
is what "auto" does), and the cell refuses to start unless calc really
installed the Rust solver, sizing loop and ladder, and the native frame and
combo loop (calc 1.49.4, 1.49.8) are on.  Spawned workers inherit
the variable.

Goes through run_pipeline.py's own resolve / apply_preset / preflight with
`--preset full --stages 4 --destination <d>` plus `--raw|--beneficiated` and
`--search|--no-search`.  Two fields are then redirected, and only two:

  * calc.mineral_catalog_file -> the pinned price release's own table for
    this destination, checked against the release manifest's sha256 first, so
    no Stage 2 runs and the live table is never overwritten;
  * calc.output_dir -> out/<cell>/, so no cell overwrites the live
    profitability_catalog.csv.

SMOKE_ROWS (env) caps the rows and writes to smoke/<cell>/ instead.
"""
import os

os.environ["ECONOMICSPACE_RUST"] = "1"

import hashlib  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def release_table(tag, dest):
    """The price release's table for `dest`, refused unless its sha256 matches."""
    base = os.path.join(ROOT, "asteroid_pipeline", "mineral_value", tag)
    with open(os.path.join(base, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    name = "mineral_value_catalog.%s.csv" % dest
    entry = manifest["files"][name]
    assert entry["destination"] == dest, entry
    path = os.path.join(base, name)
    with open(path, "rb") as f:
        got = hashlib.sha256(f.read()).hexdigest()
    if got != entry["sha256"]:
        raise SystemExit("%s: sha256 %s, manifest says %s" % (path, got, entry["sha256"]))
    return path


def require_rust():
    """Refuse the cell unless calc is running every Rust component."""
    import modules.calc as calc
    missing = [n for n in ("_ES_CORE", "_ES_SOLVER", "_ES_LOOP", "_ES_LADDER")
               if getattr(calc, n, None) is None]
    if not (getattr(calc, "_NATIVE_FRAME", False) and getattr(calc, "_NATIVE_LOOP", False)):
        missing.append("_NATIVE_FRAME/_NATIVE_LOOP")
    if missing or not calc._RUST_STATUS.startswith("on"):
        raise SystemExit("not in Rust mode: %s; missing %s" % (calc._RUST_STATUS, missing))
    import es_core
    if not (hasattr(es_core, "LoopGrid") and hasattr(es_core, "write_csv")):
        raise SystemExit("es_core has no LoopGrid or write_csv (built before calc 1.49.9)")
    import spacevalue_cargo_rs
    if es_core.planted_defect() or spacevalue_cargo_rs.planted_defect():
        raise SystemExit("a planted Rust build is installed")
    print("  Rust          : %s; es_core %s" % (calc._RUST_STATUS, es_core.__file__),
          flush=True)


def main(dest, ore, search):
    """Run the cell; return the process exit code."""
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import run_pipeline as rp
    m = rp.load_master()
    require_rust()
    args = rp.build_parser(m.DELIVERY_DESTINATIONS).parse_args(
        ["--preset", "full", "--stages", "4", "--destination", dest, "--yes",
         "--raw" if ore == "raw" else "--beneficiated",
         "--search" if search == "on" else "--no-search"])
    settings = rp.resolve(args)
    stages = [4]
    cell = "%s__%s__search-%s" % (dest, ore, search)

    cfg = m.MASTER_CONFIG
    cfg.apply()
    cfg.delivery_destination = dest
    rp.apply_preset(cfg, settings)
    rp.check_defaults_preset(cfg)
    # The cell is what the arguments say, or it does not run.
    assert cfg.calc.use_beneficiation == (ore == "benef"), cfg.calc.use_beneficiation
    assert cfg.calc.optimise_programme_scale == (search == "on"), \
        cfg.calc.optimise_programme_scale

    smoke = int(os.environ.get("SMOKE_ROWS", "0") or 0)
    live = os.path.join(ROOT, "asteroid_pipeline")
    assert os.path.normcase(os.path.abspath(cfg.calc.input_dir)) == \
        os.path.normcase(live), cfg.calc.input_dir
    cfg.calc.mineral_catalog_file = release_table(cfg.mineral.price_release, dest)
    cfg.calc.output_dir = os.path.join(HERE, "smoke" if smoke else "out", cell)
    os.makedirs(cfg.calc.output_dir, exist_ok=True)
    if smoke:
        cfg.calc.eval_row_cap = smoke
    else:
        assert cfg.calc.eval_row_cap == 0, cfg.calc.eval_row_cap

    rp.print_banner(args, settings, cfg, stages)
    print("  Cell          : %s" % cell)
    print("  Stage 2 table : %s" % cfg.calc.mineral_catalog_file)
    print("  Output        : %s" % cfg.calc.output_dir, flush=True)
    problem = rp.preflight(cfg, stages, True)
    if problem:
        print("\n".join("  " + p for p in problem))
        return 2

    t0 = time.time()
    df = m.build_profitability_catalog(cfg.calc)
    print("\n  CELL DONE  %s  rows %d  in %.1f s"
          % (cell, len(df), time.time() - t0), flush=True)
    return 0


if __name__ == "__main__":        # required on Windows: workers re-import this
    assert len(sys.argv) == 4 and sys.argv[2] in ("raw", "benef") \
        and sys.argv[3] in ("off", "on"), sys.argv
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
