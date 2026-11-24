"""Annual project-finance model of an illustrative German offshore wind farm.

Everything is vectorised: cf, baseload, euribor, opex_factor may carry a leading sample axis (S, N)
for the Monte Carlo; with plain (N,) arrays the model is deterministic.

Timeline: three construction years (t = 1..3, capex tranches), COD at the end of year 3, N operating
years. All cash flows fall at year end. All figures nominal EUR. Every input in `Params` is an
assumption, not data (see README for sources and ranges).

Simplifications (also stated in the README):
  * CFADS is before tax (tax is paid after debt service); no VAT, no working capital.
  * Book and tax depreciation are the same straight line.
  * Debt is sculpted on a sizing case (P90 one-year generation, base prices) at a fixed all-in rate.
  * Interest during construction (IDC) is paid by equity and capitalised; the debt is drawn pro rata.
  * A shortfall after debt service is carried as negative trapped cash (flagged), no equity support.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Params:
    capacity_mw: float = 500.0
    capex_per_mw: float = 3.0e6            # EUR/MW, grid connection by the TSO (not included): assumption
    capex_profile: tuple = (0.30, 0.40, 0.30)
    opex_per_mw: float = 75_000.0          # EUR/MW/a in 2026 money (O&M, insurance, lease, admin): assumption
    inflation: float = 0.02
    base_year: int = 2026
    cod_year: int = 2031
    op_years: int = 30
    tax_rate: float = 0.30                 # corporate + trade tax, simplified
    dep_years: int = 25
    # debt
    tenor: int = 18
    dscr_sizing: float = 1.35              # on the sizing case
    swap_rate: float = 0.028
    margin: float = 0.020
    hedge_share: float = 1.0               # share of debt fixed with a swap
    fee_pct: float = 0.02
    dsra_months: int = 6
    lockup_dscr: float = 1.15
    default_dscr: float = 1.05
    max_debt_to_capex: float = 0.70        # cap on the sculpted debt, as a share of the capex budget
    # revenue
    strike: float = 85.0                   # EUR/MWh, fixed nominal, pay as produced
    ppa_years: int = 15                    # 0 = fully merchant
    baseload_2026_real: float = 80.0       # EUR/MWh in 2026 money
    capture_ratio: float = 0.913
    capture_drift: float = 0.0             # fall of the capture ratio per operating year
    mean_cf: float = 0.414
    cf_p90_1y: float = 0.367
    equity_discount: float = 0.09
    project_discount: float = 0.06


def _offset(p: Params):
    j = np.arange(1, p.op_years + 1)
    return j, p.cod_year - p.base_year - 1 + j


def price_path(p: Params, baseload_factor=1.0):
    """Nominal baseload path (EUR/MWh) for operating years 1..N, before random deviations."""
    _, off = _offset(p)
    return p.baseload_2026_real * (1 + p.inflation) ** off * baseload_factor


def opex_path(p: Params):
    _, off = _offset(p)
    return p.opex_per_mw * p.capacity_mw * (1 + p.inflation) ** off


def revenue(p: Params, cf, baseload, capture=None):
    j = np.arange(1, p.op_years + 1)
    gen = p.capacity_mw * 8760.0 * cf
    ratio = np.clip(p.capture_ratio - p.capture_drift * (j - 1), 0.5, 1.0) if capture is None else capture
    merchant = baseload * ratio
    price = np.where(j <= p.ppa_years, p.strike, merchant)
    return gen, price, gen * price


def size_debt(p: Params):
    """Sculpted debt at close: DS_t = CFADS_sizing_t / DSCR, debt = PV of DS at the all-in fixed rate."""
    r = p.swap_rate + p.margin
    _, _, rev = revenue(p, np.full(p.op_years, p.cf_p90_1y), price_path(p))
    cfads = rev - opex_path(p)
    t = np.arange(1, p.op_years + 1)
    ds = np.where(t <= p.tenor, cfads / p.dscr_sizing, 0.0)
    capacity = float(np.sum(ds / (1 + r) ** t))
    cap = p.max_debt_to_capex * p.capacity_mw * p.capex_per_mw
    scale = min(1.0, cap / capacity)
    ds = ds * scale
    debt = capacity * scale
    bal = np.zeros(p.op_years + 1)
    bal[0] = debt
    princ = np.zeros(p.op_years)
    for j in range(p.op_years):
        interest = bal[j] * r
        princ[j] = ds[j] - interest if j < p.tenor else 0.0
        bal[j + 1] = bal[j] - princ[j]
    return dict(debt=debt, ds_plan=ds, princ_plan=princ, bal_plan=bal, r_fixed=r, cfads_sizing=cfads,
                capacity=capacity, scale=scale)


def construction(p: Params, debt, ds1, capex_factor=1.0):
    """Capex tranches, IDC, fees, DSRA and equity per tranche (length-3 arrays)."""
    share = np.array(p.capex_profile)
    capex = p.capacity_mw * p.capex_per_mw * capex_factor * share
    draw = debt * share
    r = p.swap_rate + p.margin
    cum_prev = np.concatenate([[0.0], np.cumsum(draw)[:-1]])
    idc = (cum_prev + draw / 2) * r
    fees = p.fee_pct * debt * share
    dsra0 = p.dsra_months / 12.0 * ds1
    uses = capex + idc + fees
    uses[-1] += dsra0
    equity = uses - draw
    return dict(capex=capex, draw=draw, idc=idc, fees=fees, dsra0=dsra0, uses=uses, equity=equity,
                capitalised=float(np.sum(capex + idc + fees)))


def irr(flows, lo=-0.9, hi=1.0, it=80):
    """Vectorised IRR by bisection; flows have shape (..., T). NaN when there is no sign change."""
    f = np.asarray(flows, float)
    t = np.arange(f.shape[-1])

    def npv(r):
        return np.sum(f / (1 + r[..., None]) ** t, axis=-1)

    a = np.full(f.shape[:-1], lo)
    b = np.full(f.shape[:-1], hi)
    fa, fb = npv(a), npv(b)
    ok = fa * fb < 0
    for _ in range(it):
        m = (a + b) / 2
        fm = npv(m)
        left = fa * fm <= 0
        b = np.where(left, m, b)
        a = np.where(left, a, m)
        fa = np.where(left, fa, fm)
    return np.where(ok, (a + b) / 2, np.nan)


def run(p: Params, cf=None, baseload=None, euribor=None, opex_factor=1.0, capex_factor=1.0, capture=None,
        sizing=None):
    """Full model. Returns a dict of arrays; a leading sample axis is preserved where inputs carry one."""
    N = p.op_years
    cf = np.full(N, p.mean_cf) if cf is None else np.asarray(cf, float)
    baseload = price_path(p) if baseload is None else np.asarray(baseload, float)
    sz = size_debt(p) if sizing is None else sizing
    debt, princ, ds_plan = sz["debt"], sz["princ_plan"], sz["ds_plan"]
    con = construction(p, debt, ds_plan[0])
    capex_scale = np.asarray(capex_factor, float)
    gen, price, rev = revenue(p, cf, baseload, capture)
    opex = opex_path(p) * np.asarray(opex_factor, float)[..., None] if np.ndim(opex_factor) else opex_path(p) * opex_factor
    ebitda = rev - opex
    j = np.arange(1, N + 1)
    r_fix = p.swap_rate + p.margin
    shape = np.broadcast(ebitda, princ).shape
    eur = np.broadcast_to(np.full(N, p.swap_rate) if euribor is None else np.asarray(euribor, float), shape)
    bal_open = np.zeros(shape)
    interest = np.zeros(shape)
    bal = np.full(shape[:-1], debt)
    for k in range(N):
        bal_open[..., k] = bal
        rate = p.hedge_share * r_fix + (1 - p.hedge_share) * (eur[..., k] + p.margin)
        interest[..., k] = bal * rate
        bal = bal - princ[k]
    ds_act = np.where(j <= p.tenor, interest + princ, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        dscr = np.where(j <= p.tenor, ebitda / np.where(ds_act > 0, ds_act, np.nan), np.nan)
    # capex overrun changes the capitalised base (equity pays); the debt stays at its sized amount
    extra_capex = con["capex"].sum() * (capex_scale - 1.0)
    cap_base = con["capitalised"] + extra_capex
    dep = np.where(j <= p.dep_years, np.asarray(cap_base)[..., None] / p.dep_years, 0.0) if np.ndim(cap_base) else np.where(j <= p.dep_years, cap_base / p.dep_years, 0.0)
    taxable_pre = ebitda - dep - interest
    nol = np.zeros(shape[:-1])
    tax = np.zeros(shape)
    nol_close = np.zeros(shape)
    for k in range(N):
        tp = taxable_pre[..., k]
        use = np.where(tp > 0, np.minimum(nol, tp), 0.0)
        tax[..., k] = np.where(tp > 0, (tp - use) * p.tax_rate, 0.0)
        nol = np.where(tp < 0, nol - tp, nol - use)
        nol_close[..., k] = nol
    after_ds = ebitda - ds_act - tax
    trapped = np.zeros(shape[:-1])
    dist = np.zeros(shape)
    trapped_close = np.zeros(shape)
    for k in range(N):
        avail = after_ds[..., k] + trapped
        ok = np.where(j[k] <= p.tenor, dscr[..., k] >= p.lockup_dscr, True)
        pay = np.where(ok & (avail > 0), avail, 0.0)
        if k == N - 1:
            pay = np.where(avail > 0, avail, 0.0)
        d = pay + (con["dsra0"] if k == p.tenor - 1 else 0.0)
        dist[..., k] = d
        trapped = avail - pay
        trapped_close[..., k] = trapped
    eq_constr = con["equity"] + con["capex"] * (capex_scale[..., None] - 1.0) * (np.array(p.capex_profile) / np.array(p.capex_profile).sum()) \
        if np.ndim(capex_scale) else con["equity"] + con["capex"] * (capex_scale - 1.0)
    z = np.zeros(shape[:-1] + (1,))
    eq_flows = np.concatenate([z, -np.broadcast_to(eq_constr, shape[:-1] + (3,)), dist], axis=-1)
    unlev_tax = np.maximum(ebitda - dep, 0) * p.tax_rate
    proj_constr = con["capex"] * (capex_scale[..., None] if np.ndim(capex_scale) else capex_scale)
    proj = np.concatenate([z, -np.broadcast_to(proj_constr, shape[:-1] + (3,)), ebitda - unlev_tax], axis=-1)
    out = dict(gen=gen, price=price, revenue=rev, opex=opex, ebitda=ebitda, interest=interest, princ=princ,
               ds=ds_act, dscr=dscr, dep=dep, tax=tax, after_ds=after_ds, dist=dist, trapped=trapped_close,
               nol=nol_close, debt=debt, con=con, sizing=sz, equity_flows=eq_flows, project_flows=proj,
               equity_irr=irr(eq_flows), project_irr=irr(proj), bal_open=bal_open)
    with np.errstate(all="ignore"):
        out["min_dscr"] = np.nanmin(dscr, axis=-1)
        out["lockup_years"] = np.nansum(np.where(j <= p.tenor, dscr < p.lockup_dscr, False), axis=-1)
        out["default_flag"] = out["min_dscr"] < p.default_dscr
    out["equity_total"] = float(np.sum(con["equity"]))
    out["gearing"] = debt / (debt + out["equity_total"])
    return out


def statements(p: Params, res: dict):
    """Three-statement check for a deterministic run: balance sheet items per year (construction first)."""
    con = res["con"]
    N = p.op_years
    T = 3 + N
    ppe = np.zeros(T)
    cash = np.zeros(T)
    debt = np.zeros(T)
    equity_paid = np.zeros(T)
    retained = np.zeros(T)
    ni = np.zeros(T)
    cum_cap = np.cumsum(con["capex"] + con["idc"] + con["fees"])
    cum_draw = np.cumsum(con["draw"])
    cum_eq = np.cumsum(con["equity"])
    for k in range(3):
        ppe[k] = cum_cap[k]
        debt[k] = cum_draw[k]
        equity_paid[k] = cum_eq[k]
        cash[k] = con["dsra0"] if k == 2 else 0.0
    ret = cumdist = dep_cum = 0.0
    for k in range(N):
        i = 3 + k
        ebt = res["ebitda"][k] - res["dep"][k] - res["interest"][k]
        ni[i] = ebt - res["tax"][k]
        ret += ni[i]
        cumdist += res["dist"][k]
        dep_cum += res["dep"][k]
        ppe[i] = cum_cap[-1] - dep_cum
        debt[i] = res["bal_open"][k] - res["princ"][k]
        dsra = con["dsra0"] if (k + 1) < p.tenor else 0.0
        cash[i] = res["trapped"][k] + dsra
        equity_paid[i] = cum_eq[-1]
        retained[i] = ret - cumdist
    assets = ppe + cash
    liab_eq = debt + equity_paid + retained
    return dict(ppe=ppe, cash=cash, debt=debt, equity_paid=equity_paid, retained=retained, ni=ni,
                assets=assets, liab_eq=liab_eq, check=assets - liab_eq)
