# -*- coding: utf-8 -*-
"""Rig bound split and cadence, per cell.

CLAUDE.md carried this table for cislunar only, where beneficiation swaps the
two bounds over. This extended it to every destination; the result is now in
versions.md under "The rig's two bounds, and the cadence, at every destination",
where mars_surface inverts both splits.

SUPERSEDED BY population.py, WHICH IS THE AUTHORITY FOR THIS TABLE.  That one
derives the bound split, the cadence, the shares, the ceiling diagnostic and the
replicated ranks in ONE pass over the cells instead of a pass each, and it is
what produced the 2026-09 figures now in versions.md.  This file is kept only
because archive-2026-08_calc-1.17.7/FINDINGS.md names it as a script that
produced the 2026-08 record; do not add to it, and do not quote a figure from it
as current.

It reads the 2026-08 cells where they now live,
`campaign/cells/archive-2026-08_calc-1.17.7/`, so it reproduces that record
(`campaign/logs/_rig_bounds.log`).  The top level of `campaign/cells/` holds the
later campaigns' cells, which this file was never written for.
"""
import glob, gzip, os, sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from archives import readable, take  # noqa: E402

CELLS, DOWNLOAD = take(sys.argv)

print(f"{'cell':42s} {'cycle%':>8s} {'cal%':>8s} {'window%':>9s} {'dig%':>7s} "
      f"{'cadence med':>12s} {'span med':>9s} {'W<trips':>9s}")
for p in sorted(glob.glob(os.path.join(CELLS, 'archive-2026-08_calc-1.17.7',
                                       '*.csv.gz'))):
    if not readable(p, DOWNLOAD):
        continue
    cell = os.path.basename(p)[:-7]
    cols = ['rig_trip_limit_binds', 'cadence_window_bound', 'campaign_cadence_yr',
            'programme_span_yr', 'missions_per_ship', 'trips_per_ship']
    with gzip.open(p, 'rb') as fh:
        head = pd.read_csv(fh, nrows=0)
    use = [c for c in cols if c in head.columns]
    with gzip.open(p, 'rb') as fh:
        d = pd.read_csv(fh, low_memory=False, usecols=use)

    def pct(col, val):
        """Percentage of rows where `col` equals `val`, tolerating a CSV bool.

        A flag read back from CSV arrives as the STRING "True", and
        `.astype(bool)` reads that, and `NaN`, as True. This tests the strings
        explicitly instead, the same trap the pipeline's own `_truthy` exists
        for.
        """
        if col not in d.columns:
            return float('nan')
        s = d[col]
        if s.dtype.kind in "OU":     # pandas 3 reads text as `str`, not object
            return 100.0 * s.astype(str).str.lower().isin(['true', '1', '1.0']).mean()
        return 100.0 * (s == val).mean()

    cyc = pct('rig_trip_limit_binds', True)
    win = pct('cadence_window_bound', True)
    cad = d['campaign_cadence_yr'].median() if 'campaign_cadence_yr' in d else float('nan')
    spn = d['programme_span_yr'].median() if 'programme_span_yr' in d else float('nan')
    wlt = (100.0 * (d['missions_per_ship'] < d['trips_per_ship']).mean()
           if {'missions_per_ship', 'trips_per_ship'} <= set(d.columns) else float('nan'))
    print(f"{cell:42s} {cyc:7.2f}% {100-cyc:7.2f}% {win:8.2f}% {100-win:6.2f}% "
          f"{cad:11.4f} {spn:8.4f} {wlt:8.3f}%")
