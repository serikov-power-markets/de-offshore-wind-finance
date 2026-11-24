"""Energy yield of a new German offshore farm: P50 and P90 from ERA5-type wind and the German fleet record.

Method (simple on purpose, every step is checked against data):
 1. Hourly 100 m wind speed at six German offshore clusters (ERA5 via Open-Meteo, 2024-02-20 to 2026-09-30,
    cached by the de-weather-to-power project) -> hub height 120 m by a power law (alpha 0.10) ->
    generic 12 m/s-rated power curve -> gross capacity factor, averaged over the clusters.
 2. Net factor for wakes, availability and electrical losses (assumed 10 %, 5 %, 2.5 %).
 3. Long-term correction by ratio: mean fleet capacity factor 2019-2025 (SMARD offshore generation divided by
    installed capacity) over the fleet capacity factor in the ERA5 window. The window 2024-2026 was a
    below-average wind period for the fleet, so the ratio lifts the estimate.
 4. Inter-annual spread: relative standard deviation of the fleet's annual capacity factors 2019-2025 (seven
    years; includes fleet changes and curtailment, so it overstates the pure weather variation).
 5. P90 for one year and for a ten-year average (Student t with n-1 degrees of freedom for the mean).
"""
from __future__ import annotations

import glob
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from . import data

ERA5_DIR = data.RAW / "weather" / "era5"
LOSS = dict(wake=0.10, availability=0.05, electrical=0.025)


def power_curve(v, cut_in=3.0, rated=12.0, cut_out=25.0):
    v = np.asarray(v, float)
    cf = np.zeros_like(v)
    mid = (v >= cut_in) & (v < rated)
    cf[mid] = ((v[mid] - cut_in) / (rated - cut_in)) ** 3
    cf[(v >= rated) & (v <= cut_out)] = 1.0
    return cf


def gross_cf_series(hub=120.0, alpha=0.10) -> pd.DataFrame:
    out = {}
    for f in sorted(glob.glob(str(ERA5_DIR / "off_*.csv"))):
        d = pd.read_csv(f, parse_dates=["ts_utc"]).set_index("ts_utc")
        v = d.wind_speed_100m * (hub / 100.0) ** alpha
        out[Path(f).stem[4:]] = pd.Series(power_curve(v.values), index=d.index)
    return pd.DataFrame(out)


def estimate() -> dict:
    fleet = data.hourly()
    ann = data.annual(fleet)
    cl = gross_cf_series()
    gross = cl.mean(axis=1)
    net_factor = (1 - LOSS["wake"]) * (1 - LOSS["availability"]) * (1 - LOSS["electrical"])
    common = gross.index.intersection(fleet.index)
    net_window = float(gross.loc[common].mean() * net_factor)
    fleet_window = float(fleet.loc[common].cf.mean())
    years = ann.loc[2019:2025, "cf"]
    fleet_lt = float(years.mean())
    ratio = fleet_lt / fleet_window
    p50 = net_window * ratio
    rel_sd = float(years.std(ddof=1) / years.mean())
    sd1 = p50 * rel_sd
    n = len(years)
    t = stats.t.ppf(0.90, n - 1)
    p90_1y = p50 - stats.norm.ppf(0.90) * sd1
    p90_10y = p50 - t * sd1 / np.sqrt(10) - 0.0
    corr = float(np.corrcoef(fleet.loc[common].cf, gross.loc[common])[0, 1])
    return dict(
        gross_cf_window=float(gross.loc[common].mean()), net_factor=net_factor, net_cf_window=net_window,
        fleet_cf_window=fleet_window, fleet_cf_2019_2025=fleet_lt, ratio=ratio, p50=p50, rel_sd=rel_sd, sd_1y=sd1,
        p90_1y=p90_1y, p90_10y=p90_10y, n_years=n, hourly_corr_fleet_vs_era5=corr,
        window=[str(common.min()), str(common.max())], hours=int(len(common)),
        cluster_gross_cf={k: float(v) for k, v in cl.mean().items()},
        annual_fleet_cf={int(k): float(v) for k, v in years.items()},
        capture_ratio_2019_2025=float(ann.loc[2019:2025, "capture_ratio"].mean()),
        capture_ratio_by_year={int(k): float(v) for k, v in ann.loc[2019:2025, "capture_ratio"].items()},
        baseload_by_year={int(k): float(v) for k, v in ann.loc[2019:2025, "baseload"].items()},
    )
