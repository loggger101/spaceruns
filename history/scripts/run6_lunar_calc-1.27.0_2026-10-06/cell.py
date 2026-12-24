"""One default cell (beneficiated, searched) for one destination, calc 1.27.0.

    py cell.py <destination>

Goes through run_pipeline.py's own resolve / apply_preset / preflight, so the
settings are `--preset full --stages 4 --destination <d>` exactly, and the
destination guard still runs.  Two fields are then redirected, and only two:

  * calc.mineral_catalog_file -> stage2/<d>/, the table stage2.py priced for
    this destination by replaying the live table's recorded quotes, so no
    destination re-fetches and none overwrites the live cislunar table;
  * calc.output_dir -> out/<d>/, so no cell overwrites the live cislunar
    profitability_catalog.csv.

calc.input_dir is left alone: the catalog and the Stage 3 tables are the live
ones.  SMOKE_ROWS (env) caps the rows and writes to smoke/<d>/ instead.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def main(dest):
    """Run the cell; return the process exit code."""
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import run_pipeline as rp
    m = rp.load_master()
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
    cfg.calc.mineral_catalog_file = os.path.join(
        HERE, "stage2", dest, "mineral_value_catalog.csv")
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
