# CLAUDE.md: working in this repo

Starts, checks, records and publishes full Stage 4 runs of economicspace. README.md says
how to use it. "calc 1.x" and "master v1.x" are economicspace's releases.

| file | is the authority for |
|---|---|
| `README.md` | the commands, `run.toml`, what a run is held to |
| `runtool/guards.py` | `MODEL_PATHS` and `ENGINE`, what a cell runs, and every check before one |
| `runtool/modelcell.py` | the only file that imports the model |
| `runtool/terms.md` | what a published result has to say about its sources |
| economicspace's `verify_docs.py`, `RUNS_READS` | the names `modelcell.py` may take from it |
| `history/README.md` | what each older run was |

- **Reading an archive downloads it.** Most of economicspace's
  `campaign/cells/` is online-only on a synced machine, and `os.path.exists`
  is true for those. Ask `places.online_only` before opening one, in any
  script here.
- **A record is never edited.** That is everything in `history/` but its
  README and the four scripts that read old archives. `history/scripts/` is
  what ran, not tools, and cannot be run as it stands. A correction goes
  beside a record, not in it.
- **A new run gets a folder in `runs/`**, and a finished run's `run.toml` and
  `record.json` do not change. A run that has to change is a new run.
- **Never import the model outside `modelcell.py`.** Importing it installs the
  packages that checkout pins into the shared Python. `guards.py` reads its
  source instead, and checks the pins first.
- **`columns/` under the archives is a convenience, never the record**: small
  copies, each by its archive's name, for a comparison to open. Add a column to
  `KEPT` in `compare.py` when a comparison comes to read it; `for_comparing` is
  the only way to one, and an archive without one is read whole.
- **`economy/` under the archives is the record too**: the three tables a solar system
  cell writes beside its result, by the archive's name, with their sha256 in the cell's
  state. The model's manifest says what they are; a file it does not describe is not kept.
- **A solar system cell is made from the run's own other cells** (`Settings.made_from`),
  each held to the sha256 this run gave it. The hubs are the priced destinations in space,
  read from the price release, so nothing here lists them.
- **An archive is written once.** Nothing here overwrites or deletes one; two
  releases' results never share a name.
- **A published release's files are never changed**: a correction is a new run, or a new
  release beside it. Publishing sends about 4 GB, so look at `--dry-run` first.
- **A source the catalog gains goes into `runtool/terms.md`** before the next run on
  that catalog is published; economicspace's CITATIONS.md says what each one asks.
- `modelcell.py` sets `ECONOMICSPACE_RUST=1` before anything imports the
  model, and sets the folders after `cfg.apply()`, which points them at the
  live ones.
- A cell imports `modelcell.py` again in every worker, so nothing in it may
  run at import but the environment variable.
- Printed text is ASCII. Every definition has a docstring.
- Tests: `py -m pytest -q`. Change a check, and plant the fault it is for.
- **The model is a package**, `ENGINE` in `guards.py`, wherever the checkout's
  `requirements.txt` pins it, and `modules/calc.py` in an older checkout. Git
  cannot see an edit to an installed file, so `edited` asks pip's record.
- **A warning of the model's is on `DOUBTS` or `NOTED` in `onecell.py`**, by the
  code its manifest gives it, and one on neither list stops the cell. `WARNINGS`
  has the words an older model's log is searched for.
