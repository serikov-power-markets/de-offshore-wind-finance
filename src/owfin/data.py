"""Offshore wind generation, day-ahead prices and installed capacity for Germany (open data).

Sources (all read from the local cache of the de-weather-to-power project, which fetched them):
  SMARD, Bundesnetzagentur (CC BY 4.0): filter 1225 offshore wind generation, 4169 day-ahead price DE-LU, hourly.
  Energy-Charts (Fraunhofer ISE): monthly installed offshore wind capacity (GW).
The generation series is the whole German offshore fleet (curtailment, wakes and availability included),
not a single wind farm.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path(__file__).resolve().parents[3] / "de-weather-to-power" / "data" / "raw"


def _smard(filter_id: int) -> pd.Series:
    rows: list = []
    for p in sorted(glob.glob(str(RAW / "smard" / f"{filter_id}_DE-LU" / "*.json"))):
        rows += json.load(open(p))["series"]
    s = pd.DataFrame(rows, columns=["ms", "v"]).dropna().drop_duplicates("ms")
    s.index = pd.to_datetime(s.ms, unit="ms", utc=True)
    return s.v.sort_index()


def installed_offshore_gw() -> pd.Series:
    cap = json.load(open(RAW / "capacity_energy_charts.json"))
    d = next(t["data"] for t in cap["production_types"] if t["name"] == "Wind offshore")
    idx = pd.to_datetime(["01." + t for t in cap["time"]], format="%d.%m.%Y", utc=True)
    s = pd.Series(d, index=idx, dtype=float).dropna()
    return s


def hourly() -> pd.DataFrame:
    gen = _smard(1225)
    price = _smard(4169)
    df = pd.concat({"gen_mwh": gen, "price": price}, axis=1).dropna()
    cap = installed_offshore_gw().sort_index()
    month_start = pd.DatetimeIndex(df.index.strftime("%Y-%m-01")).tz_localize("UTC")
    full = cap.reindex(cap.index.union(month_start.unique())).ffill()
    df["cap_mw"] = full.loc[month_start].values * 1000.0
    df["cf"] = (df.gen_mwh / df.cap_mw).clip(0, 1.0)
    return df


def annual(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per calendar year: capacity factor, baseload price, offshore capture price and capture ratio."""
    df = hourly() if df is None else df
    g = df.groupby(df.index.year)
    out = pd.DataFrame({
        "hours": g.size(),
        "cf": g.apply(lambda x: x.gen_mwh.sum() / x.cap_mw.sum()),
        "baseload": g.price.mean(),
        "capture": g.apply(lambda x: (x.price * x.gen_mwh).sum() / x.gen_mwh.sum()),
    })
    out["capture_ratio"] = out.capture / out.baseload
    return out
