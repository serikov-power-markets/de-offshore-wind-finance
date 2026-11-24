"""The Excel workbook must give the same numbers as the Python model (formulas evaluated without Excel)."""
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

formulas = pytest.importorskip("formulas")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from owfin import excel, model as m  # noqa: E402

CASES = {
    "base": m.Params(),
    "merchant": replace(m.Params(), ppa_years=0),
    "debt_cap_binds": replace(m.Params(), strike=200.0),
    "lockup_and_shortfall": replace(m.Params(), mean_cf=0.30, ppa_years=10),
}


def _get(sol, name, sheet, cell):
    v = sol[f"'[{name}]{sheet.upper()}'!{cell}"].value
    return float(v[0, 0]) if hasattr(v, "shape") else float(v)


@pytest.mark.parametrize("label", list(CASES))
def test_excel_matches_python(label):
    p = CASES[label]
    with tempfile.TemporaryDirectory() as d:
        path = str(Path(d) / "wb.xlsx")
        excel.build(p, path)
        sol = formulas.ExcelModel().loads(path).finish().calculate()
    r = m.run(p)
    g = lambda row: _get(sol, "wb.xlsx", "Summary", f"C{row}")
    assert g(5) == pytest.approx(r["debt"], rel=1e-9)
    assert g(8) == pytest.approx(r["equity_total"], rel=1e-9)
    assert g(10) == pytest.approx(float(r["min_dscr"]), rel=1e-9)
    assert g(12) == pytest.approx(float(r["equity_irr"]), abs=1e-8)
    assert g(13) == pytest.approx(float(r["project_irr"]), abs=1e-8)
    assert g(16) == pytest.approx(float(np.sum(r["dist"])), rel=1e-9)
    assert g(18) == pytest.approx(float(r["lockup_years"]))
    assert abs(g(17)) < 1e-2
