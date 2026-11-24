"""Monte Carlo on the project model: wind, price, capture, cost and interest-rate uncertainty.

All spreads are assumptions except the wind spread (derived in resource.py from the German fleet record).
Debt is sized once on the lenders' sizing case; the random draws only change what actually happens.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from . import model as m


@dataclass(frozen=True)
class Spreads:
    cf_rel_sd: float = 0.0875          # inter-annual, from the fleet record 2019-2025
    resource_bias_sd: float = 0.05     # error of the long-term mean (assumed)
    price_sd: float = 0.20             # log sd of the baseload deviation (assumed, below 2019-2025 history)
    price_rho: float = 0.60
    capture_sd: float = 0.03
    capture_drift_max: float = 0.004   # cannibalisation, uniform 0..max per year
    opex_sd: float = 0.10
    capex_mean: float = 1.05
    capex_sd: float = 0.12
    euribor_mean: float = 0.028
    euribor_sd: float = 0.012
    euribor_rho: float = 0.80


def _ar1(rng, S, N, rho, sd):
    x = np.zeros((S, N))
    x[:, 0] = rng.normal(0, sd, S)
    s_inn = sd * np.sqrt(1 - rho ** 2)
    for k in range(1, N):
        x[:, k] = rho * x[:, k - 1] + rng.normal(0, s_inn, S)
    return x


def draws(p: m.Params, S: int, seed: int = 7, sp: Spreads = Spreads()):
    rng = np.random.default_rng(seed)
    N = p.op_years
    bias = rng.normal(0, sp.resource_bias_sd, S)
    cf = p.mean_cf * (1 + bias)[:, None] * (1 + rng.normal(0, sp.cf_rel_sd, (S, N)))
    cf = np.clip(cf, 0.20, 0.60)
    x = _ar1(rng, S, N, sp.price_rho, sp.price_sd)
    baseload = m.price_path(p)[None, :] * np.exp(x - sp.price_sd ** 2 / 2)
    j = np.arange(N)
    r0 = rng.normal(p.capture_ratio, sp.capture_sd, S)
    drift = rng.uniform(0, sp.capture_drift_max, S)
    capture = np.clip(r0[:, None] - drift[:, None] * j[None, :], 0.5, 1.0)
    opex = np.exp(rng.normal(-sp.opex_sd ** 2 / 2, sp.opex_sd, S))
    capex = np.maximum(0.9, rng.lognormal(np.log(sp.capex_mean) - sp.capex_sd ** 2 / 2, sp.capex_sd, S))
    eur = np.maximum(-0.005, sp.euribor_mean + _ar1(rng, S, N, sp.euribor_rho, sp.euribor_sd))
    return dict(cf=cf, baseload=baseload, capture=capture, opex_factor=opex, capex_factor=capex, euribor=eur)


def summarise(res: dict, p: m.Params) -> dict:
    irr = res["equity_irr"]
    ok = ~np.isnan(irr)
    q = lambda a, x: float(np.nanpercentile(a, x))
    return dict(
        n=int(len(irr)), irr_nan_share=float(1 - ok.mean()),
        eq_irr_p10=q(irr, 10), eq_irr_p50=q(irr, 50), eq_irr_p90=q(irr, 90), eq_irr_mean=float(np.nanmean(irr)),
        p_irr_below_hurdle=float(np.mean(np.where(ok, irr < p.equity_discount, True))),
        p_irr_negative=float(np.mean(np.where(ok, irr < 0, True))),
        p_lockup_any=float(np.mean(res["lockup_years"] > 0)), mean_lockup_years=float(np.mean(res["lockup_years"])),
        p_min_dscr_below_default=float(np.mean(res["default_flag"])),
        min_dscr_p10=q(res["min_dscr"], 10), min_dscr_p50=q(res["min_dscr"], 50),
        p_shortfall=float(np.mean(np.min(res["trapped"], axis=-1) < -1.0)),
    )


def run_case(p: m.Params, S: int = 4000, seed: int = 7, sp: Spreads = Spreads()) -> dict:
    d = draws(p, S, seed, sp)
    res = m.run(p, cf=d["cf"], baseload=d["baseload"], euribor=d["euribor"], opex_factor=d["opex_factor"],
                capex_factor=d["capex_factor"], capture=d["capture"])
    out = summarise(res, p)
    out["equity_total_eur"] = res["equity_total"]
    return out, res


def cases(p: m.Params):
    """The four cases of the study: fixed price for 15 years or merchant, debt fully hedged or floating."""
    return {
        "fixed15_hedged": replace(p, ppa_years=15, hedge_share=1.0),
        "fixed15_floating": replace(p, ppa_years=15, hedge_share=0.0),
        "merchant_hedged": replace(p, ppa_years=0, hedge_share=1.0),
        "merchant_floating": replace(p, ppa_years=0, hedge_share=0.0),
    }
