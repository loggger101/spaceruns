"""Two results compared: row by row for a release that moved nothing, or body
by body for one that did."""
import csv
import io
import itertools

# Which release and which day wrote a row, not what the row says.
PROVENANCE = ("pipeline_version", "catalog_date")
READ = ["designation", "spectral_type", "vehicle", "propellant", "power_source",
        "concentration_ratio", "total_cost_usd", "gross_value_usd", "payload_kg",
        "programme_missions", "fleet_ships", "settle_repairs", "ep_return_unit_kg",
        "pipeline_version"]
# The small copy of a result: those, what history/population.py reads, and what a
# person asks of a result first.
KEPT = frozenset(READ) | {
    "name", "roi", "profit_usd", "viable", "catalog_date", "max_payload_kg",
    "aerocapture_return", "isru_return", "thrust_scaling", "missions_per_ship",
    "trips_per_ship", "rig_trip_limit_binds", "campaign_cadence_yr",
    "cadence_window_bound", "programme_span_yr", "programme_calendar_multiplier",
    "saturation_multiplier", "market_clearing_fraction", "unsold_payload_kg"}
# A ratio this close to 1 is the same answer.
SAME = 1e-12


class CompareError(Exception):
    """The two cannot be compared, which is never the same as no difference."""


def identical(old, new):
    """Two CSV byte streams row by row, provenance dropped."""
    a, b = (csv.reader(io.TextIOWrapper(fh, encoding="utf-8", newline=""))
            for fh in (old, new))
    ha, hb = next(a, None), next(b, None)
    if not ha or not hb:
        raise CompareError("the %s result has no header" % ("new" if ha else "old"))
    shared = [c for c in ha if c in hb and c not in PROVENANCE]
    ia, ib = [ha.index(c) for c in shared], [hb.index(c) for c in shared]
    rows = differ = extra = 0
    columns = {}
    for ra, rb in itertools.zip_longest(a, b):
        if ra is None or rb is None:
            extra += 1
            continue
        rows += 1
        va, vb = [ra[i] for i in ia], [rb[i] for i in ib]
        if va == vb:
            continue
        differ += 1
        for name, x, y in zip(shared, va, vb):
            if x != y:
                entry = columns.setdefault(name, {"rows": 0, "first": []})
                entry["rows"] += 1
                if len(entry["first"]) < 3:
                    entry["first"].append({"row": rows, "ref": x, "new": y})
    same = not (differ or extra) and ha == hb and rows > 0
    return {"verdict": "IDENTICAL" if same else "DIFFER", "rows": rows,
            "rows_differ": differ, "extra_rows": extra, "header_equal": ha == hb,
            "shared_columns": len(shared), "columns_differ": columns}


def _read(path):
    """A result's rows by body, with `r`, what its mission costs over its value."""
    import pandas as pd
    head = pd.read_csv(path, nrows=0).columns
    frame = pd.read_csv(path, usecols=[c for c in READ if c in head],
                        dtype={"designation": str}, float_precision="round_trip",
                        low_memory=False)
    if frame.empty:
        raise CompareError("%s has no rows" % path)
    frame["r"] = frame.total_cost_usd / frame.gross_value_usd
    twice = frame.designation[frame.designation.duplicated()]
    if len(twice):
        raise CompareError("%s has %d bodies more than once, %s among them"
                           % (path, twice.nunique(), twice.iloc[0]))
    return frame


def summary(path):
    """A result on its own: how many bodies, the best mission, the median one."""
    frame = _read(path)
    best = frame.loc[frame.r.idxmin()]

    def text(name):
        """A column of the best row as text, or None where there is none."""
        return str(best[name]) if name in frame.columns else None

    def number(name):
        """A column of the best row as a number, or None where there is none."""
        value = best[name] if name in frame.columns else None
        return None if value is None or value != value else float(value)

    return {"rows_out": len(frame), "best_obj": float(best.r),
            "median_obj": float(frame.r.median()), "winner": best.designation,
            "spectral": text("spectral_type"), "vehicle": text("vehicle"),
            "propellant": text("propellant"), "power_source": text("power_source"),
            "conc_ratio": number("concentration_ratio"),
            "programme_missions": number("programme_missions"),
            "fleet_ships": number("fleet_ships")}


def paired(old, new):
    """Two result files matched by body: what each body's best mission became."""
    o, n = _read(old), _read(new)
    m = o.merge(n, on="designation", suffixes=("_o", "_n"))
    if m.empty:
        raise CompareError("no body is in both %s and %s" % (old, new))
    m["q"] = m.r_n / m.r_o
    q = m.q
    lost = o[~o.designation.isin(n.designation)]
    gained = n[~n.designation.isin(o.designation)]
    was, now = o.loc[o.r.idxmin()], n.loc[n.r.idxmin()]
    worse = m[q > 1 + SAME]

    def best(frame):
        """The lowest ratio, or None of no rows."""
        return float(frame.r.min()) if len(frame) else None

    def top(frame):
        """The 300 best bodies."""
        return set(frame.nsmallest(300, "r").designation)

    return {
        "stamps": [sorted(map(str, f.pipeline_version.unique())) for f in (o, n)],
        "rows_old": len(o), "rows": len(n),
        "lost": len(lost), "lost_best_r": best(lost),
        "gained": len(gained), "gained_best_r": best(gained),
        "best_old": float(was.r), "best": float(now.r),
        "winner_old": was.designation,
        "winner": {k: str(now[k]) for k in n.columns},
        "median_old": float(o.r.median()), "median": float(n.r.median()),
        "paired_median": float(q.median()),
        "better": int((q < 1 - SAME).sum()), "better_1pct": int((q < .99).sum()),
        "better_10pct": int((q < .9).sum()), "better_half": int((q < .5).sum()),
        "min": float(q.min()),
        "worse": len(worse), "worse_1pct": int((q > 1.01).sum()),
        "max": float(q.max()),
        "worst": worse.nlargest(5, "q")[["designation", "q", "r_n"]].values.tolist(),
        "best_r_among_10pct_better": best(m[q < .9].rename(columns={"r_n": "r"})),
        "top300_kept": len(top(o) & top(n)),
        "profitable": int((n.r < 1).sum()),
        "rescued": (int((n.settle_repairs > 3).sum())
                    if "settle_repairs" in n else None)}


def table(records):
    """A release note's Markdown table from `paired` results, named by cell."""
    counts = ("rows_old", "gained", "lost", "better_1pct", "worse")
    ratios = ("best_old", "best", "median_old", "median")
    head = ("cell", "best before", "best now", "median body before", "now",
            "bodies before", "gained", "no longer close", "better by over 1%", "worse")
    lines = ["| %s |" % " | ".join(head), "|" + "---|" * len(head)]
    for name, record in records.items():
        cells = ["`%s`" % name]
        cells += [format(record[k], ",.4f" if record[k] < 1000 else ",.2f") + "x"
                  for k in ratios]
        lines.append("| %s |" % " | ".join(
            cells + [format(record[k], ",") for k in counts]))
    total = [format(sum(r[k] for r in records.values()), ",") for k in counts]
    lines.append("| %s |" % " | ".join(["**total**"] + [""] * len(ratios) + total))
    return "\n".join(lines)
