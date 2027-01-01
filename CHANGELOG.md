# Changelog

## v0.4.0 (2027-01-01)

- **The solar system can be part of a run.** Its programmes, hubs and goods
  (`economy_*.csv`) are kept beside its archive, held to the model's own checksums,
  recorded and published; before, only its main result was. `first_time` in `run.toml`
  names a destination that `compare_with` has no archive of, and `smoke` tries it too.
- **It is made from the other seven's results** where the run has them, in place of flying
  every asteroid to every hub again. Needs spacemission 0.7.0 (`hub_results`).
- What an ended try left in the scratch folder is cleared before the next, all of it.
- spaceview v0.2.0, whose small copies hold what a run of calc 1.52.0 adds.

## v0.3.1 (2026-12-26)

- spaceview v0.1.2, so the command in a published run's text opens a file on a computer
  that never ran Streamlit. The small copies are the same: only its launcher and its
  page changed.

## v0.3.0 (2026-12-26)

- **`runs.py publish NAME` puts a recorded run on GitHub**: every archive, a small copy
  of each that [spaceview](https://github.com/loggger101/spaceview) opens, the record,
  the checksums and the terms its sources ask for. It is a draft until GitHub's sha256 of
  every file is the one here, and one that is out is never changed. `--dry-run` makes it
  all and sends nothing. It needs `requirements-publish.txt`.
- The test that holds the model's warnings to the two lists here reads every file of the
  model, since spacemission 0.4.0 gives some of them outside `calc.py`.

## v0.2.6 (2026-12-26)

- **A split catalog is recognised.** economicspace's Stage 1 can install the
  catalog as two files, the bodies and what each class of them is made of
  (`catalog_composition.csv`). Both are held like any other input, and a record
  names the catalog release only when both are its bytes.

## v0.2.5 (2026-12-25)

- **A comparison no longer needs the archives.** Beside each new one, in
  `columns/`, is a small copy with the columns a comparison of missions and
  `history/population.py` read: 15% of its size, so about 70 MB to download in
  place of 470. The archive is unchanged and whole. From the copies, three pairs
  of real results compare exactly as from the archives. A row-by-row comparison
  still reads the archives, and an older archive has no copy and is read itself.

## v0.2.4 (2026-12-25)

Reads a checkout from before spacemission 0.2.0 or after it.

- **Warnings are read by their codes.** spacemission 0.2.0 lists what a run
  warned of in the manifest beside its result. A code about the inputs, the
  engine or a check that could not be made keeps the result out of the archives,
  as before; so does one this tool does not know. The others go into
  `record.json`. The log of an older model is still searched for the words.
- **The compiled modules are the ones the checkout's `requirements-rust.txt`
  names**, not two names typed here, since there will be one.
- The model's version is read from its `settings.py` where it has one.
- A record is held to economicspace's `run_times.py`, which has the run times
  since master v1.108.1, so no spacemission checkout is needed to test this.

## v0.2.3 (2026-12-25)

- **A comparison waits for OneDrive.** It refuses an online-only archive while
  it is busy, with an "Invalid argument", and run 15's first cell stopped on
  that with its result already archived. The download is asked for again for ten
  minutes; if it still will not come the cell says so, and starting the run
  again redoes the comparison alone, as it did before.
- pandas stays below 3.1, as economicspace asks, and samebytes is v0.6.0.

## v0.2.2 (2026-12-24)

What the review of the run tool left open.

- **Three more warnings stop a result**: minerals Stage 2 has no price for, a
  Stage 2 table that names no destination, and a Rust call that fell back to
  Python every time. A test holds each phrase to the model's own source.
- **A run started with `--cells` wants the same folder when it is started
  again**, instead of leaving the rest of its archives in the default one.
- An unreadable state file and a missing file given to `compare` are named, not
  a traceback. State files reach the disk before they get their names.

## v0.2.1 (2026-12-24)

economicspace's Stage 4 moves to a package, spacemission, that its
`requirements.txt` pins. This reads a checkout from before the move or after.

- **The version in an archive's name** is read from the installed engine, and
  only where that engine is the pinned one. Otherwise `check` and a cell stop
  and name both tags.
- **A package edited where it is installed stops a run.** The model used to be
  files git compares with the run's commit; now each pinned package's files are
  held to the sha256 pip recorded for them. That covers spacecost and
  spacevalue too, which nothing looked at before.

## v0.2.0 (2026-12-24)

`runs.py` starts, checks, resumes, compares and records a full run, which until
now took a folder of scripts written for each one.

- **The commands**: `check`, `smoke`, `start`, `status`, `record`, `compare`.
  README.md has a run from first file to release note.
- **The model is read by name** in one file, `runtool/modelcell.py`, and the
  names are on economicspace's own list, `RUNS_READS`. Each side's tests fail
  if the other moves.
- **`history/archives.py`** takes `online_only` from the tool instead of
  holding a second copy.

What it was held to:

- **A cell is the cell `run_pipeline.py` gives**: four cislunar cells on a
  small catalog, the same bytes both ways.
- **The paired comparison** gives run 14's own records again: eight
  destinations, 27 fields each, from the sixteen archives.
- **Nine faults planted one at a time** each stopped the cell, named their
  cause and left no archive: an edited model file, a changed input, another
  package version, Python in place of Rust, too little disk, a name in use, a
  damaged archive, an online-only comparison, a work folder inside OneDrive.
- **One run, three interruptions**: the console window that started it closed,
  then the run killed inside a cell and again while compressing. It went on, or
  resumed, each time; no finished cell ran twice, and its four archives match
  an undisturbed run's row by row.
- **One full cell of run 14 again**, lunar surface: all 644,394 rows IDENTICAL
  over their 153 columns, in 23 minutes beside other work. Its archive was
  deleted once it had matched; `runs/run14_check/record.json` keeps its sha256.

It has not been run on Linux beyond its tests, nor on the DGX Spark.

## v0.1.0 (2026-12-24)

The records of economicspace's full Stage 4 runs, split out of its `campaign/`
folder with their history.

- **Every byte moved as it was**, checked by git hash against economicspace
  before anything here was edited. Afterwards only the links in the two
  `FINDINGS.md` and the four reading scripts changed.
- **The scripts of runs 3 to 14**, 28 files that were never in git, are in
  `history/scripts/` as they ran.
- **The four scripts that read old archives** take the archive folder from
  `--cells`, and leave out an online-only archive unless `--download` is
  given. Old and new were run on every archived cell, cut to 2,868 bodies:
  `analyse.py` with a tag and with `--all`, `extra_checks.py`,
  `rig_bounds.py`, `population.py` and its `--report` print the same, and 64
  population files are the same bytes. They were not run on the whole
  archives, most of which are online-only.
