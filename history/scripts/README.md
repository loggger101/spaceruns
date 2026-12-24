# The scripts each run was made with

History, not tools. Each folder holds the scripts one full run was started
with, byte for byte as they ran. They name folders and releases that have
moved since, so they do not run as they stand; `runs.py` replaces them.

| folder | what ran |
|---|---|
| `run3_v0.4.0_2026-09-24` | two cislunar cells on spacecost v0.4.0 |
| `run4_calc-1.26.0_2026-09-30` | the default cislunar cell at calc 1.26.0 |
| `run5_destinations_calc-1.26.0_2026-10-01` | the default cell at the other six destinations |
| `run6_lunar_calc-1.27.0_2026-10-06` | the default cell at `lunar_surface`, calc 1.27.0 |
| `run7_destinations_calc-1.34.0_2026-10-29` | the default cell at eight destinations; ended early, three archived |
| `run8_destinations_calc-1.46.0_2026-11-13` | the default cell at eight destinations, calc 1.46.0 |
| `run9_rust_cislunar_calc-1.46.0_2026-11-18` | the default cislunar cell in Rust, against run 8's |
| `run10_2x2_calc-1.48.0_2026-11-20` | four cells at each of eight destinations, in Rust |
| `run11_cislunar_calc-1.49.8_2026-12-19` | the four cislunar cells, timed |
| `run12_alldest_calc-1.49.10_2026-12-19` | all thirty-two cells, timed |
| `run13_xenon` | the default cell at eight destinations with the heavier xenon tank |
| `run14_layout` | the default cell at eight destinations after calc 1.50.0 |

Runs 1 and 2 left no script. What each run found is in economicspace's
[`versions.md`](https://github.com/loggger101/economicspace/blob/notes-v1.105.0/versions.md),
and its machine-readable record, where there is one, in [`../logs/`](../logs/).
