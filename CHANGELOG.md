# Changelog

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
