# spaceruns

Full runs of [economicspace](https://github.com/loggger101/economicspace)'s
Stage 4: a tool that starts, checks, records and publishes them, and the record of
every one finished so far. The results themselves are under
[Releases](https://github.com/loggger101/spaceruns/releases).

economicspace is an asteroid-mining model. A *run* prices its whole catalog
several times over, one *cell* at a time: a destination, with or without
concentrating the ore, with or without searching the fleet. A cell takes from
minutes to hours and writes one archive of a few hundred megabytes.

| here | what |
|---|---|
| `runs.py` | the commands below |
| `runs/<name>/` | one run: `run.toml`, what was asked for, and `record.json`, what came of it |
| `history/` | the runs from before this tool, moved here from economicspace with their git history |

**The archives are not in git.** A published run's are files of its release, whole
and as a small copy that [spaceview](https://github.com/loggger101/spaceview) shows
in the browser. Every run's, tens of GB, are in economicspace's
`campaign/cells/` on the machine that ran it. If that folder is synced most are
online-only, and opening one downloads it: the tool looks before it opens, and
downloads only when it is given `--download`.

## What it needs

- `py -m pip install -r requirements.txt`, once.
- A checkout of economicspace with its inputs and its Rust engine installed;
  [its README](https://github.com/loggger101/economicspace#readme) says how to
  get both.
  The first of these that is given decides: `--economicspace PATH`, the
  `ECONOMICSPACE_DIR` environment variable, a folder named `economicspace`
  beside this one. A path that is not one stops with its name.
- A work folder for scratch and logs, outside any synced folder and outside
  that checkout: `--work PATH` or `SPACERUNS_WORK`. It has no default.

`--inputs PATH` reads the catalogs and tables from somewhere other than
`<economicspace>/asteroid_pipeline`, and `--cells PATH` keeps the archives
somewhere other than `<economicspace>/campaign/cells`.

## A run, start to finish

**1. Say what it is.** `runs/run15/run.toml`:

```toml
description = "all eight destinations after the engine table changed"
commit = "0b099a3"                   # the economicspace commit being measured
destinations = ["lunar_surface", "geo"]
cells = ["benef/on"]                 # raw or benef, search off or on
purpose = "results"                  # or "timing"
compare_with = "calc-1.49.13__xenon" # the archives to compare with, optional
```

`first_time = ["solar_system"]` names the destinations `compare_with` has no archive of,
because no model before could fly them. Any other missing one still stops the run.

**The solar system** is a destination like the others: `"solar_system"`. Where the run has
all seven hubs in space too, its cell runs last and takes each asteroid's mission from
their finished results in place of flying every asteroid to every hub again, which gives
the same file. The record names the archives under `made_from`. In a run without all of
them it flies everything itself, which takes as long as the seven do.

Also optional: `label`, for a name of its own when an archive's is taken;
`compare`, `"paired"` (body by body, the default) or `"identical"` (row by
row); and `workers`, 12 unless given. Commit the file.

**2. Look before starting.**

```
py runs.py check run15       # what it would do, and anything that would stop it
py runs.py smoke run15       # the first cell, and any first_time one, on 200 rows, into scratch
```

**3. Start it.** `start` checks and smokes first, then leaves the run going
with no console, so closing the window does not end it. The same command
starts it again after a restart or a kill: finished cells are skipped, and a
result that was not archived yet is archived, not run again. If only the driver
was ended, the cell it had started finishes and is kept by itself; `start`
refuses until it has, and names the process. A run started with `--cells` is
started again with the same one.

```
py runs.py start run15
py runs.py status run15
```

**4. Record it.** Writes `runs/run15/record.json`, and prints the table for
economicspace's release note. An unfinished run is refused. The commit, the
versions and the pins in it are the ones the run was started with, whatever the
checkout has moved to since; a `run.toml` edited since is refused.

```
py runs.py record run15
```

**5. Publish it**, once the record is on `main`:

```
py -m pip install -r requirements-publish.txt
py runs.py publish run15 --dry-run    # make every file and the text, send nothing
py runs.py publish run15
```

The release is `results-run15`: each cell's archive, held to the record's sha256; its
small copy; what a solar system cell flew to every hub at once (`economy_*.csv`); the
record; the checksums; and what the data's sources ask of whoever uses
it (`runtool/terms.md`). It stays a draft until GitHub's sha256 of every file is the one
here, and a try that was cut short carries on with the same draft. One that is out is
never changed. The small copies are made from the catalog in `--inputs`, which has to be
the one the run read.

`py runs.py compare OLD NEW` compares any two results directly; `--identical`
does it row by row.

## What it holds a run to

Before every cell, not only the first:

- importing the model would not change an installed package, and each package
  the checkout pins to a tag has the files pip installed. Since economicspace's
  master v1.105.0 the model itself is one of them, spacemission;
- the model's files are `commit`'s, with nothing edited and nothing extra.
  Later commits that touch only documents are fine;
- the inputs, the packages, the Rust engine and `run.toml` are what they
  were when the run started;
- the catalog, as one file or split in two, is the release the checkout pins, by
  the manifest Stage 1 leaves beside it. A catalog cut down from it runs, and its
  record names no release;
- the archive's name is free, or the archive is this run's own;
- 8 GB is free where it writes.

After it, the code, the packages and the inputs are asked about again, because
the model's workers read them while it runs. The log must say Rust was on, give
the row count the file has, and Stage 4 must not have warned about inputs it
goes on to use anyway; its other warnings go into the record. The archive is
read back before it gets its name, and an existing one is never replaced. A cell
that fails any of this stops, `status` says why, and the next cell is tried.

Beside each archive, in `columns/` under the same name, is a small copy with the
columns a comparison and `history/population.py` read, about 15% of its size.
`compare = "paired"` and `runs.py compare` open those, so an online-only archive
stays where it is; a row-by-row comparison reads the archives. An archive from
before v0.2.5 has none and is read itself.

Use `purpose = "timing"` when the wall clock is the point. It runs at normal
priority and measures the cores in use and any time asleep. Any other run is
at idle priority and records no time at all, so that a time taken beside other
work cannot be quoted later. economicspace holds the run times it quotes to the
`record.json` of a timing run, copied into its `runtimes/`.

## The older runs

| in `history/` | what |
|---|---|
| `README.md`, `FINDINGS.md`, `ANALYSIS.txt` | the September 2026 campaign, 28 cells: how it was run, and what it found |
| `archive-2026-08_calc-1.17.7/` | the August campaign, 20 cells, with the prices it read |
| `results.csv`, `memory.csv` | one row per cell those campaigns finished; memory in use while they ran |
| `logs/` | each cell's log, and the later runs' records (`run10` to `run14`) |
| `population/` | each cell's population figures, derived from its archive |
| `scripts/` | the scripts each later run was started with |
| `analyse.py`, `population.py`, `extra_checks.py`, `rig_bounds.py` | read old archives again |

What a release changed and why is in economicspace's
[`versions.md`](https://github.com/loggger101/economicspace/blob/main/versions.md).

The last four find the archives by `--cells DIR`, else in the checkout
`ECONOMICSPACE_DIR` names, else in a folder named `economicspace` beside this
one. They leave out an online-only archive, and name it, unless they are given
`--download`.

```
py history/analyse.py cislunar --tag=calc-1.49.10__rust-3d0708b
py history/population.py --report
```

## Tests

`py -m pytest -q`, with `requirements-publish.txt` installed and economicspace beside
this folder or `ECONOMICSPACE_DIR` set. They read its source, run no cell and publish
nothing.
