"""Write README.md and the investment committee memo from the results files (numbers are read, not typed)."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
R = json.load(open(RES / "resource.json"))
B = json.load(open(RES / "base_case.json"))
M = json.load(open(RES / "mc_summary.json"))
req = pd.read_csv(RES / "required_strike.csv")
tor = pd.read_csv(RES / "tornado.csv")
grid = pd.read_csv(RES / "equity_irr_grid_strike_capex.csv", index_col=0)


def f(x, d=1):
    return f"{100 * x:.{d}f}%"


reqt = "\n".join(f"| {r.yield_case} | {r.capex_m_per_mw:.1f} | {r.strike_for_9pct_equity_irr:.0f} |" for r in req.itertuples())
tort = "\n".join(f"| {r.driver} | {f(r.equity_irr_low_case)} | {f(r.equity_irr_high_case)} |" for r in tor.itertuples())
gt = ("| capex EUR m/MW, fixed price EUR/MWh in columns | " + " | ".join(grid.columns) + " |\n|---|" + "---|" * len(grid.columns) + "\n" +
      "\n".join(f"| {i} | " + " | ".join(f(v) for v in grid.loc[i]) + " |" for i in grid.index))
mct = "\n".join(f"| {k} | {f(v['eq_irr_p10'])} | {f(v['eq_irr_p50'])} | {f(v['eq_irr_p90'])} | {f(v['p_lockup_any'], 0)} | {f(v['p_min_dscr_below_default'], 0)} |" for k, v in M.items())
w0, w1 = R["window"][0][:10], R["window"][1][:10]

readme = f"""# Offshore wind farm project finance: yield, debt, statements and risk

An illustrative project-finance model of a 500 MW German offshore wind farm, built on open data, with a formula-based Excel workbook that gives the same numbers as the Python model. It is a research and portfolio study, never a bid, a valuation of a real project or an investment recommendation. Every cost, price and financing input is an assumption and is labelled as such (see Assumptions).

## What it does
1. **Energy yield (P50 and P90).** Hourly 100 m wind at six German offshore clusters (ERA5 via Open-Meteo, {w0} to {w1}, {R['hours']} hours) is turned into a gross capacity factor with a generic 12 m/s power curve at 120 m hub height, reduced by assumed wake (10%), availability (5%) and electrical (2.5%) losses, and corrected to the long-term level with the German offshore fleet record 2019-2025 (SMARD generation over installed capacity). Result: net P50 {f(R['p50'])}, P90 one year {f(R['p90_1y'])}, P90 ten-year average {f(R['p90_10y'])}. The ERA5-based hourly series correlates {R['hourly_corr_fleet_vs_era5']:.2f} with the fleet's hourly capacity factor. The inter-annual spread ({f(R['rel_sd'])} relative) comes from seven fleet years and also contains fleet changes and curtailment, so it overstates the pure weather variation.
2. **Prices.** Day-ahead DE-LU 2019-2025 (SMARD): the offshore capture ratio averaged {R['capture_ratio_2019_2025']:.3f} (annual range 0.83-0.96; 2022 was the low). The model has a fixed price (CfD or PPA, pay as produced) for a chosen number of years and a merchant tail at baseload times the capture ratio.
3. **Financing.** Debt sculpted on the lenders' sizing case (P90 one-year yield) at a target DSCR, a swap-fixed share, DSRA, lock-up, loss carry-forward for tax, interest during construction, an upfront fee and a cap on debt as a share of capex. The three statements (profit and loss, balance sheet, cash flow) balance in every year (largest difference below 1e-6 EUR).
4. **Valuation and risk.** Project and equity IRR and NPV, the fixed price required for a given equity return, sensitivities (tornado and grid) and a Monte Carlo of wind, price, capture ratio, opex, capex overrun and interest rates in four financing cases.
5. **Excel.** `results/offshore_wind_finance.xlsx` holds the model in formulas (Inputs, Summary, Model sheets) with static sensitivity tables. A test evaluates the workbook formulas for four scenarios (base, merchant, debt cap binding, lock-up with shortfall) and compares debt, equity, minimum DSCR, equity and project IRR and distributions with the Python model (agreement to 1e-9 relative or better).

## Base case (assumed inputs, fixed price 85 EUR/MWh for 15 years, then merchant)
| Item | Value |
|---|---|
| Capex (excl. grid connection) | {B['uses_m']['capex']:,.0f} m EUR (3.0 m EUR/MW) |
| Debt at DSCR 1.35 on P90 | {B['debt_m']:,.0f} m EUR, gearing {f(B['gearing'])} of total funding |
| Equity | {B['equity_m']:,.0f} m EUR |
| Total uses incl. interest during construction and fees | {B['uses_m']['uses']:,.0f} m EUR plus a DSRA of {B['dsra_m']:.0f} m EUR |
| Minimum DSCR at P50 | {B['min_dscr']:.2f} |
| Equity IRR / project IRR (after tax) | {f(B['equity_irr'])} / {f(B['project_irr'])} |
| Simple real LCOE (6% real, no financing structure or tax) | {B['lcoe_real_eur_mwh_simple']:.0f} EUR/MWh |

At 85 EUR/MWh and 3.0 m EUR/MW the equity return is far below a 9% hurdle. The fixed price needed for a 9% equity IRR:

| Yield case | Capex EUR m/MW | Fixed price for 9% equity IRR (EUR/MWh) |
|---|---|---|
{reqt}

The existing-fleet case uses the fleet's own 2019-2025 capacity factor (older, nearer-shore farms and curtailment included); the new-build case is the ERA5-based estimate above. These are model outputs under assumed costs, not forecasts of an auction price. Germany's second 2025 offshore auction drew no bids and a reform with contracts for difference is under discussion (news reports found on 24 Nov 2026; not a model input).

## Equity IRR by fixed price and capex
{gt}

## Sensitivity of the equity IRR (base {f(B['equity_irr'])})
| Driver | Low case | High case |
|---|---|---|
{tort}

![tornado](figures/fig4_tornado.png)

## Monte Carlo (5,000 paths; assumed spreads except for wind)
| Case | Equity IRR P10 | P50 | P90 | P(a year below lock-up) | P(minimum DSCR below 1.05) |
|---|---|---|---|---|---|
{mct}

Reading: debt is sized at 1.35 on the P90 one-year case, while the yield varies by {f(R['rel_sd'])} a year with a further 5% error of the long-term mean, so a lock-up in some year is likely in the model; with a merchant tail, price volatility dominates. Hedging the interest rate changes little because the assumed rate volatility is small against the operating risk. The price spread (20% log, AR(1) 0.6) and the capture-ratio drift are assumptions, not estimates.

![monte carlo](figures/fig3_monte_carlo.png)
![resource](figures/fig1_resource_and_capture.png)

## Assumptions (not data)
Capex 3.0 m EUR/MW with 2.4-3.6 tested (a Fraunhofer ISE LCOE study of July 2024 is reported to give 2,200-3,400 EUR/kW in a search summary; the PDF itself could not be opened here, so that figure is unverified); opex 75 kEUR/MW/a; inflation 2%; tax 30%; depreciation 25 years; construction 30/40/30% over three years; debt tenor 18 years (an older German offshore financing had 15 years and a Belgian one was sized at an average DSCR of 1.30 on P90, both from IJGlobal); swap rate 2.8%, margin 2.0%; DSRA six months; lock-up 1.15; fixed price 85 EUR/MWh for 15 years; baseload 80 EUR/MWh in 2026 money; hurdle rate 9%. None of these come from a bank, a developer or an auction result.

## Limits
* Illustrative farm; the yield is not a site assessment (no site-specific wake model, no measurements).
* Annual model, year-end flows, no VAT, no working capital, no decommissioning reserve, book equals tax depreciation, no interest barrier.
* CFADS is before tax; debt is sculpted at a fixed all-in rate; shortfalls are shown as negative trapped cash and flagged, with no equity support or default mechanics.
* The Excel workbook uses a flat euribor equal to the swap rate; interest-rate paths and the Monte Carlo are in Python only.
* No transaction work: no M&A, due diligence, tax structuring or lender negotiation.

## Run
```
pip install -e ".[test]"
python scripts/run_all.py     # resource, base case, sensitivities, Monte Carlo, figures, workbook
python scripts/make_docs.py   # README and memo from the results files
pytest -q                     # 13 tests; the Excel parity test takes about 30 seconds
```
Data come from the local cache of the de-weather-to-power project (SMARD, Bundesnetzagentur, CC BY 4.0; Energy-Charts, Fraunhofer ISE; ERA5 via Open-Meteo).
"""
(ROOT / "README.md").write_text(readme, encoding="utf-8")

fx = req.set_index(["yield_case", "capex_m_per_mw"]).strike_for_9pct_equity_irr
memo = f"""# Investment committee note: 500 MW German offshore wind farm (illustrative)

Prepared for discussion of the financing structure. All costs, prices and financing terms are assumptions; yield is derived from open wind and generation data. This is not a bid and not a valuation of a real project.

**Question.** At what fixed price can a 500 MW farm in the German North Sea reach a 9% equity return, and how robust is the debt structure?

**Answer in brief.** With capex of 3.0 m EUR/MW (grid connection excluded), opex of 75 kEUR/MW/a, a net P50 capacity factor of {f(R['p50'])} and a 15-year fixed price followed by merchant sales, a price of about {fx[('new-build (ERA5-based)', 3.0)]:.0f} EUR/MWh is needed for a 9% equity IRR ({fx[('new-build (ERA5-based)', 2.4)]:.0f} at 2.4 m EUR/MW and {fx[('new-build (ERA5-based)', 3.6)]:.0f} at 3.6 m EUR/MW). At 85 EUR/MWh the equity IRR is {f(B['equity_irr'])}. If the yield only matches the existing German fleet's record the required price is about {fx[('existing fleet record', 3.0)]:.0f} EUR/MWh.

**Structure at 85 EUR/MWh.** Debt {B['debt_m']:,.0f} m EUR ({f(B['gearing'], 0)} of funding), sculpted over 18 years to a DSCR of 1.35 on the P90 one-year case, fixed with a swap; equity {B['equity_m']:,.0f} m EUR; minimum DSCR {B['min_dscr']:.2f} at P50. The debt cap (70% of capex) does not bind.

**What drives the return.** Capex (a 20% change moves the equity IRR from {f(tor.set_index('driver').loc['capex per MW -20% / +20%','equity_irr_low_case'])} to {f(tor.set_index('driver').loc['capex per MW -20% / +20%','equity_irr_high_case'])}), yield (10% either way: {f(tor.set_index('driver').loc['yield -10% / +10% (debt as sized)','equity_irr_low_case'])} to {f(tor.set_index('driver').loc['yield -10% / +10% (debt as sized)','equity_irr_high_case'])}), the merchant price level and the fixed price. Interest cost and the DSCR target matter much less.

**Debt risk.** In the Monte Carlo (wind spread from the fleet record, other spreads assumed), a year below the 1.15 lock-up DSCR occurs in {f(M['fixed15_hedged']['p_lockup_any'], 0)} of paths with a 15-year fixed price and {f(M['merchant_hedged']['p_lockup_any'], 0)} with fully merchant revenue; a DSCR below 1.05 in {f(M['fixed15_hedged']['p_min_dscr_below_default'], 0)} and {f(M['merchant_hedged']['p_min_dscr_below_default'], 0)}. Sizing the debt on a lower yield case or a shorter merchant exposure would reduce this; a swap on the full debt changes the picture little.

**Limits.** Illustrative single farm; no site assessment; annual model; no tax structuring, VAT or decommissioning; no transaction work. The price required is an output of assumed costs, not a market forecast.

Model, workbook and tests: this repository (`results/offshore_wind_finance.xlsx`).
"""
(ROOT / "docs" / "investment_committee_note.md").write_text(memo, encoding="utf-8")
print("ok", len(readme), len(memo))
