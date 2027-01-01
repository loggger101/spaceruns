"""What a finished run leaves in git: `record.json`, and the release note's
table made from it."""
from .compare import table
from .settings import cell_name

# Of a cell's state, what the record keeps as it is.
KEPT = ("started", "finished", "wall_s", "avg_cores", "other_cores", "suspended_s",
        "rc", "archive", "gz_sha256", "calc_version", "warnings", "compare",
        "compared_with", "economy", "made_from")


class RecordError(Exception):
    """The run is not finished, so there is nothing to record yet."""


def finished(state):
    """Whether a cell's state is that of a finished one."""
    return bool(state) and state.get("rc") == 0 and bool(state.get("archive")) \
        and "stopped" not in state


def make_record(settings, launched, states):
    """`record.json`'s content: run 12's keys, which economicspace's
    `run_times.py` reads, with each cell's comparison beside it.
    What ran is taken from the launch, never from the checkout as it is now."""
    if launched["run_toml"] != settings.digest:
        raise RecordError("run.toml was edited after this run started, so it no longer "
                          "says what ran; git has the one that does")
    names = [cell_name(c) for c in settings.queue()]
    left = [n for n in names if not finished(states.get(n))]
    if left:
        raise RecordError("%d of %d cells are not finished: %s"
                          % (len(left), len(names), ", ".join(left)))
    done = []
    for cell in settings.queue():
        state = states[cell_name(cell)]
        entry = {"phase": "done", "cell": cell_name(cell),
                 "destination": cell.destination, "ore": cell.ore, "search": cell.search}
        entry.update({k: state[k] for k in KEPT if k in state})
        # Run 12's name for the sha256 of the result inside the archive.
        entry.update(state["summary"], sha256=state["csv_sha256"], rust=True,
                     restarts=len(state.get("attempts", [])))
        done.append(entry)
    counts = {states[n].get("catalog_rows") for n in names}
    return {"campaign": settings.description, "run": settings.name,
            "purpose": settings.purpose, "commit": settings.commit,
            "master_version": launched["model"]["master_version"], "mode": "rust",
            "workers": settings.workers,
            "catalog_rows_evaluated": counts.pop() if len(counts) == 1 else None,
            "pins": launched["model"]["pins"], "packages": launched["packages"],
            "binaries": launched["binaries"], "inputs": launched["inputs"],
            "launched": launched["at"],
            "finished": max(d["finished"] for d in done), "done": done}


def _alone(name, d):
    """A cell's row where nothing was compared, or its comparison has no numbers."""
    said = d.get("compare")
    return "| `%s` | %sx | %s | %sx | %s |" % (
        name, format(d["best_obj"], ",.4f"), d["winner"],
        format(d["median_obj"], ",.4f") if d.get("median_obj") else "-",
        "%s with `%s`" % (said["verdict"], d["compared_with"]) if said else "-")


def release_note(record):
    """The Markdown tables for economicspace's release note."""
    cells = {d["cell"]: d for d in record["done"]}
    pairs = {n: d["compare"] for n, d in cells.items() if "best_old" in (d.get("compare") or {})}
    parts = [table(pairs)] if pairs else []
    rest = [_alone(n, d) for n, d in cells.items() if n not in pairs]
    if rest:
        parts.append("\n".join(["| cell | best mission | body | median body | compared |",
                                "|---|---|---|---|---|"] + rest))
    for name, d in cells.items():
        flown = d.get("economy")
        if flown:
            best = flown["best_programmes"]
            parts.append("`%s` as one economy: cost over revenue %sx with %d programme%s, the "
                         "best of the %d flown." % (name, format(flown["best_ratio"], ",.4f"),
                                                    best, "" if best == 1 else "s",
                                                    flown["programmes"]))
    return "\n\n".join(parts)
