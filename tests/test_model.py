import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import numpy_financial as npf
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from owfin import model as m, montecarlo as mc  # noqa: E402

P = m.Params()


def test_debt_repaid_and_principal_nonnegative():
    sz = m.size_debt(P)
    assert abs(sz["bal_plan"][P.tenor]) < 1.0
    assert (sz["princ_plan"][: P.tenor] >= 0).all()
    assert (sz["princ_plan"][P.tenor:] == 0).all()


def test_debt_equals_present_value_of_debt_service():
    sz = m.size_debt(P)
    t = np.arange(1, P.op_years + 1)
    assert sz["debt"] == pytest.approx(np.sum(sz["ds_plan"] / (1 + sz["r_fixed"]) ** t), rel=1e-12)


def test_sizing_case_hits_target_dscr_exactly():
    res = m.run(P, cf=np.full(P.op_years, P.cf_p90_1y))
    d = res["dscr"][: P.tenor]
    assert np.allclose(d, P.dscr_sizing, atol=1e-9)


def test_balance_sheet_balances_every_year():
    for q in (P, replace(P, ppa_years=0), replace(P, strike=120.0)):
        res = m.run(q)
        chk = m.statements(q, res)["check"]
        assert np.abs(chk).max() < 1e-3


def test_irr_matches_numpy_financial():
    res = m.run(P)
    assert float(res["equity_irr"]) == pytest.approx(npf.irr(res["equity_flows"]), abs=1e-7)


def test_gearing_cap_binds_at_high_strike():
    q = replace(P, strike=200.0)
    sz = m.size_debt(q)
    assert sz["scale"] < 1.0
    assert sz["debt"] == pytest.approx(q.max_debt_to_capex * q.capacity_mw * q.capex_per_mw)
    assert m.run(q)["min_dscr"] > P.dscr_sizing


def test_monte_carlo_without_noise_equals_deterministic():
    sp = mc.Spreads(cf_rel_sd=1e-9, resource_bias_sd=1e-9, price_sd=1e-9, capture_sd=1e-9, capture_drift_max=1e-9,
                    opex_sd=1e-9, capex_mean=1.0, capex_sd=1e-9, euribor_sd=1e-9)
    s, res = mc.run_case(P, S=50, sp=sp)
    base = m.run(P)
    assert np.allclose(res["equity_irr"], base["equity_irr"], atol=1e-6)
    assert np.allclose(res["min_dscr"], base["min_dscr"], atol=1e-6)


def test_hedging_matters_only_when_rates_move():
    flat = m.run(replace(P, hedge_share=0.0))
    assert float(flat["equity_irr"]) == pytest.approx(float(m.run(P)["equity_irr"]), abs=1e-9)
    up = np.full(P.op_years, 0.05)
    assert m.run(replace(P, hedge_share=0.0), euribor=up)["min_dscr"] < m.run(replace(P, hedge_share=1.0), euribor=up)["min_dscr"]


def test_defaults_match_resource_estimate():
    f = Path(__file__).resolve().parents[1] / "results" / "resource.json"
    if not f.exists():
        pytest.skip("run scripts/run_resource.py first")
    r = json.load(open(f))
    assert P.mean_cf == pytest.approx(r["p50"], abs=0.002)
    assert P.cf_p90_1y == pytest.approx(r["p90_1y"], abs=0.002)
    assert P.capture_ratio == pytest.approx(r["capture_ratio_2019_2025"], abs=0.002)
