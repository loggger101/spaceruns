"""Price Stage 2 for every destination by REPLAYING the live table's quotes.

The live mineral_value_catalog.csv (1.12.0, cislunar, 2026-09-29) records the
five yfinance quotes it used in `live_price_*`.  Feeding those back in as the
live frame rebuilds the table for any destination with the network untouched,
so every destination is priced at the SAME quotes as the recorded cislunar
default cell.  Nothing under asteroid_pipeline/ is overwritten: each table is
written to stage2/<destination>/.

Proof the replay is faithful: cislunar is rebuilt too and must equal the live
table in every column but `catalog_date`.  The script exits 1 if it does not.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import pandas as pd
import master as m

LIVE = os.path.join(ROOT, "asteroid_pipeline", "mineral_value_catalog.csv")
live = pd.read_csv(LIVE)
assert set(live["delivery_destination"]) == {"cislunar"}, "live table moved"
quotes = live.loc[live["live_price_usd_per_kg"].notna(),
                  ["name", "live_price_usd_per_kg", "live_price_date",
                   "live_price_source"]].reset_index(drop=True)
print("replaying %d recorded quotes:" % len(quotes))
print(quotes.to_string(index=False))


def recorded(_config):
    """Stands in for fetch_yfinance: the quotes the live table recorded."""
    print("\n  yfinance  REPLAYED from %s (no network)" % LIVE)
    return quotes.copy()


m.fetch_yfinance = recorded
cfg = m.MINERAL_CONFIG
cfg.use_metals_api = False

for dest in sorted(m.DELIVERY_DESTINATIONS):
    out = os.path.join(HERE, "stage2", dest)
    os.makedirs(out, exist_ok=True)
    cfg.output_dir = out
    cfg.delivery_destination = dest
    m.build_mineral_value_catalog(cfg)

rebuilt = pd.read_csv(os.path.join(HERE, "stage2", "cislunar",
                                   cfg.catalog_filename))
cols = [c for c in live.columns if c != "catalog_date"]
a = live[cols].sort_values(["kind", "name"]).reset_index(drop=True)
b = rebuilt[cols].sort_values(["kind", "name"]).reset_index(drop=True)
same = (list(a.columns) == list(b.columns) and len(a) == len(b)
        and a.astype(str).equals(b.astype(str)))
print("\nREPLAY CHECK  cislunar rebuilt vs live: %d rows x %d columns, %s"
      % (len(b), len(cols), "IDENTICAL" if same else "*** DIFFER ***"))
if not same:
    diff = (a.astype(str) != b.astype(str))
    print(diff.sum()[diff.sum() > 0])
sys.exit(0 if same else 1)
