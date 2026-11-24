"""Run everything: resource estimate, base case, sensitivities, Monte Carlo, figures, Excel workbook."""
import json
import sys
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from owfin import excel, model as m, montecarlo as mc, resource  # noqa: E402

RES = ROOT / "results"
FIG = ROOT / "figures"
RES.mkdir(exist_ok=True)
FIG.mkdir(exist_ok=True)
P = m.Params()
HURDLE = P.equity_discount


def eirr(p, **kw):
    return float(m.run(replace(p, **kw))["equity_irr"])


def required_strike(p, target=HURDLE, lo=60.0, hi=170.0, **kw):
    f = lambda s: eirr(p, strike=s, **kw) - target
    return float(brentq(f, lo, hi, xtol=1e-3))


def main():
    # 1. resource
    r = resource.estimate()
    json.dump(r, open(RES / "resource.json", "w"), indent=1)
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.2))
    yrs = sorted(r["annual_fleet_cf"])
    ax[0].bar(yrs, [r["annual_fleet_cf"][y] for y in yrs], color="#4C78A8")
    ax[0].axhline(r["fleet_cf_2019_2025"], color="k", lw=1)
    ax[0].set_title("German offshore fleet, annual capacity factor")
    ax[0].set_ylim(0.25, 0.45)
    ax[1].bar(yrs, [r["capture_ratio_by_year"][y] for y in yrs], color="#F58518")
    ax[1].set_title("Offshore capture ratio (capture price / baseload)")
    ax[1].set_ylim(0.7, 1.0)
    fig.tight_layout()
    fig.savefig(FIG / "fig1_resource_and_capture.png", dpi=150)
    plt.close(fig)

    # 2. base case table
    b = m.run(P)
    tbl = pd.DataFrame({
        "year": P.cod_year + np.arange(P.op_years), "generation_GWh": b["gen"] / 1e3, "price_EUR_MWh": b["price"],
        "revenue_m": b["revenue"] / 1e6, "opex_m": b["opex"] / 1e6, "ebitda_m": b["ebitda"] / 1e6,
        "debt_service_m": b["ds"] / 1e6, "dscr": b["dscr"], "tax_m": b["tax"] / 1e6, "distribution_m": b["dist"] / 1e6,
        "debt_close_m": (b["bal_open"] - b["princ"]) / 1e6,
    })
    tbl.round(3).to_csv(RES / "base_case_annual.csv", index=False)
    base = dict(
        debt_m=b["debt"] / 1e6, equity_m=b["equity_total"] / 1e6, gearing=b["gearing"], min_dscr=float(b["min_dscr"]),
        equity_irr=float(b["equity_irr"]), project_irr=float(b["project_irr"]),
        uses_m={k: float(np.sum(v)) / 1e6 for k, v in b["con"].items() if k in ("capex", "idc", "fees", "uses")},
        dsra_m=b["con"]["dsra0"] / 1e6, debt_capacity_m=b["sizing"]["capacity"] / 1e6,
        p50_dscr_year1=float(b["dscr"][0]),
    )
    # simple LCOE (real 2026 money, 6 % real discount rate, same capex and opex, no financing or tax)
    rr = 0.06
    t_c = np.arange(1, 4)
    pv_cost = float(np.sum(P.capacity_mw * P.capex_per_mw * np.array(P.capex_profile) / (1 + rr) ** (t_c - 1)))
    opex_real = P.opex_per_mw * P.capacity_mw
    j = np.arange(1, P.op_years + 1)
    pv_cost += float(np.sum(opex_real / (1 + rr) ** (3 + j - 1)))
    pv_mwh = float(np.sum(P.capacity_mw * 8760 * P.mean_cf / (1 + rr) ** (3 + j - 1)))
    base["lcoe_real_eur_mwh_simple"] = pv_cost / pv_mwh
    json.dump(base, open(RES / "base_case.json", "w"), indent=1)

    # 3. sensitivities
    fleet_case = dict(mean_cf=r["fleet_cf_2019_2025"], cf_p90_1y=r["fleet_cf_2019_2025"] * (1 - 1.2816 * r["rel_sd"]))
    rows = []
    for name, kw in (("new-build (ERA5-based)", {}), ("existing fleet record", fleet_case)):
        for capex in (2.4e6, 3.0e6, 3.6e6):
            try:
                s = required_strike(P, capex_per_mw=capex, **kw)
            except ValueError:
                s = float("nan")
            rows.append(dict(yield_case=name, capex_m_per_mw=capex / 1e6, strike_for_9pct_equity_irr=s))
    req = pd.DataFrame(rows)
    req.round(2).to_csv(RES / "required_strike.csv", index=False)

    strikes = [70, 80, 90, 100, 110, 120, 130]
    capexes = [2.4e6, 2.7e6, 3.0e6, 3.3e6, 3.6e6]
    grid = pd.DataFrame([[eirr(P, strike=s, capex_per_mw=c) for s in strikes] for c in capexes],
                        index=[f"{c / 1e6:.1f}" for c in capexes], columns=strikes)
    grid.round(4).to_csv(RES / "equity_irr_grid_strike_capex.csv")

    base_irr = eirr(P)
    tor = []
    def add(label, lo_kw, hi_kw):
        tor.append((label, eirr(P, **lo_kw), eirr(P, **hi_kw)))
    add("capex per MW -20% / +20%", dict(capex_per_mw=P.capex_per_mw * 0.8), dict(capex_per_mw=P.capex_per_mw * 1.2))
    add("opex +20% / -20%", dict(opex_per_mw=P.opex_per_mw * 1.2), dict(opex_per_mw=P.opex_per_mw * 0.8))
    add("fixed price -10 / +10 EUR/MWh", dict(strike=P.strike - 10), dict(strike=P.strike + 10))
    add("baseload 2026 -20% / +20% (merchant tail)", dict(baseload_2026_real=P.baseload_2026_real * 0.8), dict(baseload_2026_real=P.baseload_2026_real * 1.2))
    add("capture drift 0.4 pp / 0 per year", dict(capture_drift=0.004), dict(capture_drift=0.0))
    add("tax rate 35% / 25%", dict(tax_rate=0.35), dict(tax_rate=0.25))
    add("debt margin +100 bp / -100 bp", dict(margin=P.margin + 0.01), dict(margin=P.margin - 0.01))
    add("target DSCR 1.50 / 1.20", dict(dscr_sizing=1.50), dict(dscr_sizing=1.20))
    # yield shocks hit the actual generation only (debt stays as sized)
    lo = float(m.run(P, cf=np.full(P.op_years, P.mean_cf * 0.9))["equity_irr"])
    hi = float(m.run(P, cf=np.full(P.op_years, P.mean_cf * 1.1))["equity_irr"])
    tor.append(("yield -10% / +10% (debt as sized)", lo, hi))
    tor.sort(key=lambda x: -abs(x[2] - x[1]))
    pd.DataFrame(tor, columns=["driver", "equity_irr_low_case", "equity_irr_high_case"]).round(4).to_csv(RES / "tornado.csv", index=False)
    fig, ax = plt.subplots(figsize=(8, 3.8))
    for i, (lab, a, c) in enumerate(reversed(tor)):
        ax.barh(i, a - base_irr, left=base_irr, color="#E45756")
        ax.barh(i, c - base_irr, left=base_irr, color="#54A24B")
    ax.set_yticks(range(len(tor)))
    ax.set_yticklabels([t[0] for t in reversed(tor)], fontsize=8)
    ax.axvline(base_irr, color="k", lw=1)
    ax.set_xlabel("equity IRR (base %.1f%%)" % (100 * base_irr))
    fig.tight_layout()
    fig.savefig(FIG / "fig4_tornado.png", dpi=150)
    plt.close(fig)

    # 4. Monte Carlo
    S = 5000
    out = {}
    store = {}
    for name, q in mc.cases(P).items():
        s, res = mc.run_case(q, S=S, seed=11)
        out[name] = s
        store[name] = res
    json.dump(out, open(RES / "mc_summary.json", "w"), indent=1)
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    for name, res in store.items():
        irr = res["equity_irr"][~np.isnan(res["equity_irr"])]
        ax[0].hist(irr, bins=60, alpha=0.45, label=name, density=True)
    ax[0].axvline(HURDLE, color="k", ls="--", lw=1)
    ax[0].set_xlabel("equity IRR")
    ax[0].legend(fontsize=7)
    d = store["fixed15_hedged"]["dscr"][:, : P.tenor]
    yrs = np.arange(1, P.tenor + 1)
    p10, p50, p90 = [np.nanpercentile(d, q_, axis=0) for q_ in (10, 50, 90)]
    ax[1].fill_between(yrs, p10, p90, alpha=0.3)
    ax[1].plot(yrs, p50, color="C0")
    ax[1].axhline(P.lockup_dscr, color="r", ls="--", lw=1)
    ax[1].axhline(P.default_dscr, color="k", ls=":", lw=1)
    ax[1].set_xlabel("debt year")
    ax[1].set_title("DSCR, fixed price 15 years, hedged: P10-P90")
    fig.tight_layout()
    fig.savefig(FIG / "fig3_monte_carlo.png", dpi=150)
    plt.close(fig)

    # 5. workbook
    notes = [
        "Offshore wind project finance model (illustrative). All inputs on the Inputs sheet are assumptions, derived values or SMARD data as labelled.",
        "Wind: ERA5 wind at six German offshore clusters through a generic power curve, assumed losses, corrected to the fleet record 2019-2025 (resource.py).",
        "Debt is sculpted on the P90 one-year case at the target DSCR; cap on debt at a share of capex; interest during construction paid by equity.",
        "CFADS is before tax; tax is paid after debt service; book and tax depreciation are equal; no VAT or working capital.",
        "Interest-rate paths and Monte Carlo are in Python only (the workbook uses a flat euribor equal to the swap rate).",
    ]
    sens = [
        ("Fixed price (EUR/MWh) needed for a 9% equity IRR", [list(req.columns)] + req.round(1).values.tolist()),
        ("Equity IRR by fixed price (columns) and capex EUR m/MW (rows)", [["capex"] + strikes] + [[i] + [round(float(v), 4) for v in grid.loc[i]] for i in grid.index]),
        ("Monte Carlo (5000 paths): " + ", ".join(out), [["case", "IRR P10", "IRR P50", "IRR P90", "P(lock-up)", "P(min DSCR < 1.05)"]] +
         [[k, round(v["eq_irr_p10"], 4), round(v["eq_irr_p50"], 4), round(v["eq_irr_p90"], 4), round(v["p_lockup_any"], 3), round(v["p_min_dscr_below_default"], 3)] for k, v in out.items()]),
    ]
    excel.build(P, str(RES / "offshore_wind_finance.xlsx"), sensitivity=sens, notes=notes)
    print(json.dumps(dict(base=base, required=req.round(1).values.tolist(), mc={k: {kk: round(vv, 3) for kk, vv in v.items() if kk in ('eq_irr_p10','eq_irr_p50','eq_irr_p90','p_lockup_any','p_min_dscr_below_default')} for k, v in out.items()}), indent=1))


if __name__ == "__main__":
    main()
