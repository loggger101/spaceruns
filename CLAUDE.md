# CLAUDE.md: working in this repo

The records of economicspace's full Stage 4 runs. "calc 1.x" and "master v1.x"
are economicspace's releases.

- **Reading an archive downloads it.** Most of economicspace's
  `campaign/cells/` is online-only on a synced machine, and `os.path.exists`
  is true for those. Ask `archives.online_only` before opening one, in any
  script here.
- **A record is never edited.** That is everything in `history/` but its
  README and the four scripts that read old archives. `history/scripts/` is
  what ran, not tools, and cannot be run as it stands. A correction goes
  beside a record, not in it.
- `history/README.md` and both `FINDINGS.md` keep the paths and releases they
  were written with; only their links were changed when they moved.
- Every definition has a docstring. Tests: `py -m pytest -q`.
