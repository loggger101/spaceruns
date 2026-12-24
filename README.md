# spaceruns

The record of every full run of
[economicspace](https://github.com/loggger101/economicspace)'s Stage 4, moved
here from its `campaign/` folder with their git history.

economicspace is an asteroid-mining model. A *run* prices its whole catalog
several times over, one *cell* at a time: a destination, with or without
concentrating the ore, with or without searching the fleet. A cell takes from
minutes to hours and writes one archive of a few hundred megabytes.

| here | what |
|---|---|
| `history/README.md`, `FINDINGS.md`, `ANALYSIS.txt` | the September 2026 campaign, 28 cells: how it was run, and what it found |
| `history/archive-2026-08_calc-1.17.7/` | the August campaign, 20 cells, with the prices it read |
| `history/results.csv`, `memory.csv` | one row per cell those campaigns finished; memory in use while they ran |
| `history/logs/` | each cell's log, and the later runs' records (`run10` to `run14`) |
| `history/population/` | each cell's population figures, derived from its archive |
| `history/scripts/` | the scripts each later run was started with |
| `history/analyse.py`, `population.py`, `extra_checks.py`, `rig_bounds.py` | read old archives again |

What a release changed and why is in economicspace's
[`versions.md`](https://github.com/loggger101/economicspace/blob/main/versions.md).

**The archives are not here.** They are 40 GB, live in economicspace's
`campaign/cells/`, and on a synced machine most are online-only: opening one
downloads it. The four scripts find that folder by `--cells DIR`, else in the
checkout `ECONOMICSPACE_DIR` names, else in a folder named `economicspace`
beside this one. An online-only archive is named and left out unless
`--download` is given.

```
py -m pip install -r requirements.txt
py history/analyse.py cislunar --tag=calc-1.49.10__rust-3d0708b
py history/population.py --report
```

Tests: `py -m pytest -q`. They read no archive.
