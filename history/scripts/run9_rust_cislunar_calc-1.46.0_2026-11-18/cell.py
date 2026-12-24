"""One default cell (beneficiated, searched), calc 1.46.0, in RUST MODE.

    py cell.py <destination>

Item 7 of rust/es_core/HANDOFF.md: _run8's cell.py byte for byte except that
ECONOMICSPACE_RUST=1 is set before anything imports calc (spawned workers
inherit it and re-import this module), and the run refuses to start unless
calc really installed the Rust ladder and solver.  Its output is compared
with _run8's archived cislunar cell by drive.py.

Goes through run_pipeline.py's own resolve / apply_preset / preflight, so the
settings are `--preset full --stages 4 --destination <d>` exactly, and the
destination guard still runs.  Two fields are then redirected, and only two:

  * calc.mineral_catalog_file -> the pinned price release's own table for
    this destination (asteroid_pipeline/mineral_value/<tag>/), checked against
    the release manifest's sha256 first.  That is the file Stage 2 would
    install, so no Stage 2 runs and the live table is never overwritten;
  * calc.output_dir -> out/<d>/, so no cell overwrites the live
    profitability_catalog.csv.

calc.input_dir is left alone: the catalog and the Stage 3 tables are the live
ones.  SMOKE_ROWS (env) caps the rows and writes to smoke/<d>/ instead.
"""
import hashlib
import json
import os
import sys
import time

os.environ["ECONOMICSPACE_RUST"] = "1"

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


def main(dest):
    """Run the cell; return the process exit code."""
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import run_pipeline as rp
    m = rp.load_master()
    import modules.calc as calc
    if calc._ES_LADDER is None or calc._ES_CORE is None:
        raise SystemExit("ECONOMICSPACE_RUST=1 but calc did not install es_core")
    import es_core
    import spacevalue_cargo_rs
    if es_core.planted_defect() or spacevalue_cargo_rs.planted_defect():
        raise SystemExit("a planted Rust build is installed")
    print("  Rust mode     : es_core %s, spacevalue_cargo_rs from %s"
          % (es_core.__file__, spacevalue_cargo_rs.__file__), flush=True)
    args = rp.build_parser(m.DELIVERY_DESTINATIONS).parse_args(
        ["--preset", "full", "--stages", "4", "--destination", dest, "--yes"])
    settings = rp.resolve(args)
    stages = [4]

    cfg = m.MASTER_CONFIG
    cfg.apply()
    cfg.delivery_destination = dest
    rp.apply_preset(cfg, settings)
    rp.check_defaults_preset(cfg)

    smoke = int(os.environ.get("SMOKE_ROWS", "0") or 0)
    live = os.path.join(ROOT, "asteroid_pipeline")
    assert os.path.normcase(os.path.abspath(cfg.calc.input_dir)) == \
        os.path.normcase(live), cfg.calc.input_dir
    cfg.calc.mineral_catalog_file = release_table(cfg.mineral.price_release, dest)
    cfg.calc.output_dir = os.path.join(HERE, "smoke" if smoke else "out", dest)
    os.makedirs(cfg.calc.output_dir, exist_ok=True)
    if smoke:
        cfg.calc.eval_row_cap = smoke

    rp.print_banner(args, settings, cfg, stages)
    print("  Stage 2 table : %s" % cfg.calc.mineral_catalog_file)
    print("  Output        : %s" % cfg.calc.output_dir, flush=True)
    problem = rp.preflight(cfg, stages, True)
    if problem:
        print("\n".join("  " + p for p in problem))
        return 2

    t0 = time.time()
    df = m.build_profitability_catalog(cfg.calc)
    print("\n  CELL DONE  %s  rows %d  in %.1f s"
          % (dest, len(df), time.time() - t0), flush=True)
    return 0


if __name__ == "__main__":        # required on Windows: workers re-import this
    sys.exit(main(sys.argv[1]))
