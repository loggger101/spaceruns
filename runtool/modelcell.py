"""One cell of the model, in a process of its own; the only file here that
imports the model.

    py modelcell.py '{"model": ..., "inputs": ..., "output": ..., "destination": ...,
                      "ore": "raw", "search": "off", "workers": 12, "rows": 0,
                      "binaries": ["es_core"]}'

Goes through run_pipeline.py's own settings and refusals, with `--preset full
--stages 4`.  Three things are then redirected: where the catalogs and tables
are, where the result goes, and Stage 2's table, which is the pinned price
release's own for this destination.  So a cell never runs Stage 2 and never
writes over a live result.
"""
import hashlib
import json
import os
import sys
import time

# Before anything imports the model.  Unset means "Rust if it is there"; a run
# would rather stop than quietly take a day in Python.
os.environ["ECONOMICSPACE_RUST"] = "1"
# Every Stage 4 setting a cell decides or checks.
FIELDS = ("input_dir", "output_dir", "mineral_catalog_file", "parallel_workers",
          "eval_row_cap", "delivery_destination", "use_beneficiation",
          "optimise_programme_scale")


def release_table(inputs, tag, destination):
    """The price release's table for a destination, once its sha256 is right."""
    base = os.path.join(inputs, "mineral_value", tag)
    with open(os.path.join(base, "manifest.json"), encoding="utf-8") as fh:
        files = json.load(fh)["files"]
    name = "mineral_value_catalog.%s.csv" % destination
    path = os.path.join(base, name)
    with open(path, "rb") as fh:
        got = hashlib.file_digest(fh, "sha256").hexdigest()
    if got != files[name]["sha256"] or files[name]["destination"] != destination:
        sys.exit("%s is not the table its manifest describes" % path)
    return path


def require_rust(calc, binaries):
    """Stop unless every Rust part of Stage 4 is on, and none is a planted build."""
    off = [part for part, on in (
        ("solver", calc._ES_CORE), ("sizing loop", calc._ES_LOOP),
        ("ladder", calc._ES_LADDER), ("frame", calc._NATIVE_FRAME),
        ("combo loop", calc._NATIVE_LOOP)) if not on]
    if off or not calc._RUST_STATUS.startswith("on"):
        sys.exit("not in Rust: %s; off: %s" % (calc._RUST_STATUS, ", ".join(off) or "none"))
    for name in binaries:
        module = __import__(name)
        if module.planted_defect():
            sys.exit("%s is a planted build; reinstall it" % name)


def put(config, values):
    """Set fields that must already exist: a dataclass takes any name, so a
    renamed one would be set, ignored, and the cell run without it."""
    for field, value in values.items():
        if not hasattr(config, field):
            sys.exit("this model has no setting named %s" % field)
        setattr(config, field, value)


def main(job):
    """Run the cell a job describes; the exit code."""
    inputs, output = os.path.abspath(job["inputs"]), os.path.abspath(job["output"])
    # The model makes this folder, wherever it is, as it is imported.
    os.environ["ASTEROID_PIPELINE_OUTPUT_DIR"] = inputs
    sys.path.insert(0, job["model"])
    os.chdir(job["model"])
    import run_pipeline
    master = run_pipeline.load_master()
    import modules.calc as calc
    require_rust(calc, job["binaries"])

    args = run_pipeline.build_parser(master.DELIVERY_DESTINATIONS).parse_args(
        ["--preset", "full", "--stages", "4", "--yes",
         "--destination", job["destination"],
         "--raw" if job["ore"] == "raw" else "--beneficiated",
         "--search" if job["search"] == "on" else "--no-search"])
    settings = run_pipeline.resolve(args)
    cfg = master.MASTER_CONFIG
    cfg.output_dir = inputs
    cfg.apply()
    cfg.delivery_destination = job["destination"]
    run_pipeline.apply_preset(cfg, settings)
    run_pipeline.check_defaults_preset(cfg)
    # `apply` points both at the inputs, so these come after it.
    put(cfg.calc, {"output_dir": output, "parallel_workers": job["workers"],
                   "eval_row_cap": job["rows"],
                   "mineral_catalog_file": release_table(
                       inputs, cfg.mineral.price_release, job["destination"])})
    if job.get("hub_results"):
        put(cfg.calc, {"hub_results": job["hub_results"]})
    asked = {"input_dir": inputs, "output_dir": output,
             "delivery_destination": job["destination"],
             "use_beneficiation": job["ore"] == "benef",
             "optimise_programme_scale": job["search"] == "on"}
    for field, wanted in asked.items():
        if getattr(cfg.calc, field, None) != wanted:
            sys.exit("%s is %r, and this cell is %r"
                     % (field, getattr(cfg.calc, field, None), wanted))

    run_pipeline.print_banner(args, settings, cfg, [4])
    refused = run_pipeline.preflight(cfg, [4], True)
    if refused:
        print("\n".join(refused))
        return 2
    start = time.time()
    frame = master.build_profitability_catalog(cfg.calc)
    print("CELL DONE %s__%s__search-%s rows %d in %.0f s"
          % (job["destination"], job["ore"], job["search"], len(frame),
             time.time() - start), flush=True)
    return 0


if __name__ == "__main__":        # the model's workers re-import this file
    sys.exit(main(json.loads(sys.argv[1])))
