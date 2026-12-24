# Offshore wind farm project finance: yield, debt, statements and risk

An illustrative project-finance model of a 500 MW German offshore wind farm, built on open data, with a formula-based Excel workbook that gives the same numbers as the Python model. It is a research and portfolio study, never a bid, a valuation of a real project or an investment recommendation. Every cost, price and financing input is an assumption and is labelled as such (see Assumptions).

## What it does
1. **Energy yield (P50 and P90).** Hourly 100 m wind at six German offshore clusters (ERA5 via Open-Meteo, 2024-02-20 to 2026-09-30, 22896 hours) is turned into a gross capacity factor with a generic 12 m/s power curve at 120 m hub height, reduced by assumed wake (10%), availability (5%) and electrical (2.5%) losses, and corrected to the long-term level with the German offshore fleet record 2019-2025 (SMARD generation over installed capacity). Result: net P50 41.4%, P90 one year 36.7%, P90 ten-year average 39.7%. The ERA5-based hourly series correlates 0.86 with the fleet's hourly capacity factor. The inter-annual spread (8.7% relative) comes from seven fleet years and also contains fleet changes and curtailment, so it overstates the pure weather variation.
2. **Prices.** Day-ahead DE-LU 2019-2025 (SMARD): the offshore capture ratio averaged 0.913 (annual range 0.83-0.96; 2022 was the low). The model has a fixed price (CfD or PPA, pay as produced) for a chosen number of years and a merchant tail at baseload times the capture ratio.
3. **Financing.** Debt sculpted on the lenders' sizing case (P90 one-year yield) at a target DSCR, a swap-fixed share, DSRA, lock-up, loss carry-forward for tax, interest during construction, an upfront fee and a cap on debt as a share of capex. The three statements (profit and loss, balance sheet, cash flow) balance in every year (largest difference below 1e-6 EUR).
4. **Valuation and risk.** Project and equity IRR and NPV, the fixed price required for a given equity return, sensitivities (tornado and grid) and a Monte Carlo of wind, price, capture ratio, opex, capex overrun and interest rates in four financing cases.
5. **Excel.** `results/offshore_wind_finance.xlsx` holds the model in formulas (Inputs, Summary, Model sheets) with static sensitivity tables. A test evaluates the workbook formulas for four scenarios (base, merchant, debt cap binding, lock-up with shortfall) and compares debt, equity, minimum DSCR, equity and project IRR and distributions with the Python model (agreement to 1e-9 relative or better).

## Base case (assumed inputs, fixed price 85 EUR/MWh for 15 years, then merchant)
| Item | Value |
|---|---|
| Capex (excl. grid connection) | 1,500 m EUR (3.0 m EUR/MW) |
| Debt at DSCR 1.35 on P90 | 821 m EUR, gearing 50.9% of total funding |
| Equity | 790 m EUR |
| Total uses incl. interest during construction and fees | 1,611 m EUR plus a DSRA of 35 m EUR |
| Minimum DSCR at P50 | 1.60 |
| Equity IRR / project IRR (after tax) | 5.6% / 5.1% |
| Simple real LCOE (6% real, no financing structure or tax) | 84 EUR/MWh |

At 85 EUR/MWh and 3.0 m EUR/MW the equity return is far below a 9% hurdle. The fixed price needed for a 9% equity IRR:

| Yield case | Capex EUR m/MW | Fixed price for 9% equity IRR (EUR/MWh) |
|---|---|---|
| new-build (ERA5-based) | 2.4 | 89 |
| new-build (ERA5-based) | 3.0 | 112 |
| new-build (ERA5-based) | 3.6 | 135 |
| existing fleet record | 2.4 | 112 |
| existing fleet record | 3.0 | 139 |
| existing fleet record | 3.6 | 166 |

The existing-fleet case uses the fleet's own 2019-2025 capacity factor (older, nearer-shore farms and curtailment included); the new-build case is the ERA5-based estimate above. These are model outputs under assumed costs, not forecasts of an auction price. Germany's second 2025 offshore auction drew no bids and a reform with contracts for difference is under discussion (news reports found on 24 Nov 2026; not a model input).

## Equity IRR by fixed price and capex
| capex EUR m/MW, fixed price EUR/MWh in columns | 70 | 80 | 90 | 100 | 110 | 120 | 130 |
|---|---|---|---|---|---|---|---|
| 2.4 | 6.1% | 7.5% | 9.1% | 10.7% | 12.3% | 14.0% | 15.8% |
| 2.7 | 5.0% | 6.1% | 7.4% | 8.9% | 10.3% | 11.8% | 13.4% |
| 3.0 | 4.2% | 5.1% | 6.1% | 7.4% | 8.7% | 10.0% | 11.4% |
| 3.3 | 3.5% | 4.2% | 5.1% | 6.1% | 7.4% | 8.6% | 9.8% |
| 3.6 | 2.9% | 3.6% | 4.3% | 5.1% | 6.1% | 7.3% | 8.4% |

## Sensitivity of the equity IRR (base 5.6%)
| Driver | Low case | High case |
|---|---|---|
| capex per MW -20% / +20% | 8.3% | 3.9% |
| yield -10% / +10% (debt as sized) | 4.2% | 6.8% |
| baseload 2026 -20% / +20% (merchant tail) | 4.3% | 6.6% |
| fixed price -10 / +10 EUR/MWh | 4.6% | 6.7% |
| opex +20% / -20% | 4.7% | 6.5% |
| debt margin +100 bp / -100 bp | 5.1% | 6.1% |
| capture drift 0.4 pp / 0 per year | 5.0% | 5.5% |
| tax rate 35% / 25% | 5.3% | 5.8% |
| target DSCR 1.50 / 1.20 | 5.5% | 5.7% |

![tornado](figures/fig4_tornado.png)

## Monte Carlo (5,000 paths; assumed spreads except for wind)
| Case | Equity IRR P10 | P50 | P90 | P(a year below lock-up) | P(minimum DSCR below 1.05) |
|---|---|---|---|---|---|
| fixed15_hedged | 3.8% | 5.2% | 6.4% | 55% | 39% |
| fixed15_floating | 3.7% | 5.2% | 6.4% | 60% | 43% |
| merchant_hedged | 3.8% | 5.7% | 7.7% | 89% | 80% |
| merchant_floating | 3.7% | 5.7% | 7.8% | 89% | 81% |

Reading: debt is sized at 1.35 on the P90 one-year case, while the yield varies by 8.7% a year with a further 5% error of the long-term mean, so a lock-up in some year is likely in the model; with a merchant tail, price volatility dominates. Hedging the interest rate changes little because the assumed rate volatility is small against the operating risk. The price spread (20% log, AR(1) 0.6) and the capture-ratio drift are assumptions, not estimates.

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

Code: MIT licence. Data keep the licences of their sources.
