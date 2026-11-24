"""Write the project-finance model as a formula workbook (Excel), mirroring owfin.model.

The workbook holds formulas, not pasted values: change a yellow input on the Inputs sheet and the
Model and Summary sheets recalculate. Parity with the Python model is tested in tests/test_excel.py
(cells evaluated with the `formulas` package, no Excel needed).
"""
from __future__ import annotations

from dataclasses import fields

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L

from . import model as m

YELLOW = PatternFill("solid", fgColor="FFF2CC")
HEAD = PatternFill("solid", fgColor="D9E1F2")
BOLD = Font(bold=True)

# parameter name -> (label, unit, status, source/comment)
META = {
    "capacity_mw": ("Installed capacity", "MW", "assumption", "Illustrative single farm"),
    "capex_per_mw": ("Capex per MW (excl. grid connection)", "EUR/MW", "assumption", "Range 2.4-3.6 m EUR/MW tested; grid connection built by the TSO in Germany"),
    "opex_per_mw": ("Opex per MW and year (2026 money)", "EUR/MW/a", "assumption", "O&M, insurance, lease, admin"),
    "inflation": ("Inflation (opex, merchant prices)", "p.a.", "assumption", ""),
    "base_year": ("Price base year", "year", "assumption", ""),
    "cod_year": ("Commercial operation year", "year", "assumption", ""),
    "op_years": ("Operating years", "years", "assumption", "Model sheet has 30 operating rows"),
    "tax_rate": ("Tax rate (corporate + trade, simplified)", "share", "assumption", ""),
    "dep_years": ("Depreciation years (book = tax)", "years", "assumption", ""),
    "tenor": ("Debt tenor from COD", "years", "assumption", "An older German offshore deal had 15 years (IJGlobal)"),
    "dscr_sizing": ("Target DSCR on sizing case", "x", "assumption", "A Belgian offshore deal was sized at an average DSCR of 1.30 on P90 (IJGlobal)"),
    "swap_rate": ("Swap rate", "p.a.", "assumption", ""),
    "margin": ("Credit margin", "p.a.", "assumption", ""),
    "hedge_share": ("Share of debt fixed by an interest swap", "share", "assumption", "0 = floating"),
    "fee_pct": ("Upfront fee on debt", "share", "assumption", ""),
    "dsra_months": ("DSRA, months of debt service", "months", "assumption", ""),
    "lockup_dscr": ("Lock-up DSCR", "x", "assumption", ""),
    "default_dscr": ("Default DSCR (reporting only)", "x", "assumption", ""),
    "max_debt_to_capex": ("Debt cap as share of capex", "share", "assumption", ""),
    "strike": ("Fixed price (CfD or PPA), pay as produced", "EUR/MWh", "assumption", "Implied strike for a 9% equity IRR is on the Summary sheet of the README"),
    "ppa_years": ("Years at the fixed price (0 = merchant)", "years", "assumption", ""),
    "baseload_2026_real": ("Baseload price in 2026 money", "EUR/MWh", "assumption", "Day-ahead DE-LU averaged 78-96 in 2023-2025 (SMARD)"),
    "capture_ratio": ("Offshore capture ratio", "share", "data", "SMARD 2019-2025 mean of annual ratios"),
    "capture_drift": ("Fall of the capture ratio per year", "per year", "assumption", "Cannibalisation"),
    "mean_cf": ("P50 net capacity factor", "share", "derived", "resource.py: ERA5 wind, losses assumed, fleet ratio"),
    "cf_p90_1y": ("P90 (one year) net capacity factor, sizing case", "share", "derived", "resource.py"),
    "equity_discount": ("Equity hurdle rate", "p.a.", "assumption", ""),
    "project_discount": ("Project discount rate", "p.a.", "assumption", ""),
}

NOW = 6          # first Model row = t 0
NCON = 3
NOPS = 30


def build(p: m.Params, path: str, sensitivity: list[tuple[str, list[list]]] | None = None, notes: list[str] | None = None):
    wb = Workbook()
    inp = wb.active
    inp.title = "Inputs"
    inp["A1"] = "Offshore wind project finance model: inputs (illustrative; every yellow cell is an assumption or a derived input)"
    inp["A1"].font = BOLD
    inp.append([])
    inp.append(["Parameter", "Label", "Value", "Unit", "Status", "Source or comment"])
    for c in range(1, 7):
        inp.cell(row=3, column=c).fill = HEAD
        inp.cell(row=3, column=c).font = BOLD
    ref: dict[str, str] = {}
    row = 4
    for f in fields(p):
        if f.name not in META:
            continue
        lab, unit, status, src = META[f.name]
        v = getattr(p, f.name)
        inp.cell(row=row, column=1, value=f.name)
        inp.cell(row=row, column=2, value=lab)
        c = inp.cell(row=row, column=3, value=v)
        c.fill = YELLOW
        inp.cell(row=row, column=4, value=unit)
        inp.cell(row=row, column=5, value=status)
        inp.cell(row=row, column=6, value=src)
        ref[f.name] = f"Inputs!$C${row}"
        row += 1
    # capex profile
    for k, s in enumerate(p.capex_profile):
        inp.cell(row=row, column=1, value=f"capex_share_{k + 1}")
        inp.cell(row=row, column=2, value=f"Capex share, construction year {k + 1}")
        c = inp.cell(row=row, column=3, value=s)
        c.fill = YELLOW
        inp.cell(row=row, column=4, value="share")
        inp.cell(row=row, column=5, value="assumption")
        ref[f"share{k + 1}"] = f"Inputs!$C${row}"
        row += 1
    inp.column_dimensions["A"].width = 22
    inp.column_dimensions["B"].width = 50
    inp.column_dimensions["C"].width = 14
    inp.column_dimensions["F"].width = 80
    R = ref

    ws = wb.create_sheet("Model")
    ws["A1"] = "Annual model, nominal EUR; rows t = 1..3 construction, then operating years (year-end flows)"
    ws["A1"].font = BOLD
    heads = ["t", "phase", "j", "year", "price offset", "cf (P50)", "generation MWh", "baseload EUR/MWh", "capture ratio",
             "price EUR/MWh", "revenue", "opex", "EBITDA = CFADS", "sizing CFADS", "DS unscaled", "DS planned",
             "debt open", "euribor", "interest", "principal", "DS actual", "debt close", "DSCR", "depreciation",
             "taxable pre NOL", "NOL open", "NOL used", "tax", "NOL close", "cash after DS", "available",
             "distribution allowed", "paid out", "distribution", "trapped cash", "DSRA balance",
             "capex share", "capex", "debt draw", "IDC", "fees", "DSRA funding", "uses", "equity",
             "PPE", "cash", "debt", "paid-in equity", "retained earnings", "net income", "assets", "liabilities+equity",
             "balance check", "equity flow", "project flow"]
    hr = NOW - 1
    for i, h in enumerate(heads, start=1):
        c = ws.cell(row=hr, column=i, value=h)
        c.fill = HEAD
        c.font = BOLD
        c.alignment = Alignment(wrap_text=True)
    col = {h: L(i) for i, h in enumerate(heads, start=1)}
    c_ = lambda name, r: f"{col[name]}{r}"
    first_op = NOW + 1 + NCON
    last_op = first_op + NOPS - 1
    rng = lambda name: f"Model!{col[name]}${first_op}:{col[name]}${last_op}"

    # t = 0 row
    ws.cell(row=NOW, column=1, value=0)
    ws.cell(row=NOW, column=2, value="close")
    ws.cell(row=NOW, column=heads.index("equity flow") + 1, value=0)
    ws.cell(row=NOW, column=heads.index("project flow") + 1, value=0)
    # construction rows
    for k in range(NCON):
        r = NOW + 1 + k
        ws.cell(row=r, column=1, value=k + 1)
        ws.cell(row=r, column=2, value="construction")
        ws[c_("capex share", r)] = f"={R['share' + str(k + 1)]}"
        ws[c_("capex", r)] = f"={R['capacity_mw']}*{R['capex_per_mw']}*{c_('capex share', r)}"
        ws[c_("debt draw", r)] = f"=Summary!$C$5*{c_('capex share', r)}"
        prev_draw = "0" if k == 0 else f"SUM({col['debt draw']}${NOW + 1}:{col['debt draw']}{r - 1})"
        ws[c_("IDC", r)] = f"=({prev_draw}+{c_('debt draw', r)}/2)*({R['swap_rate']}+{R['margin']})"
        ws[c_("fees", r)] = f"={R['fee_pct']}*Summary!$C$5*{c_('capex share', r)}"
        ws[c_("DSRA funding", r)] = f"={R['dsra_months']}/12*{col['DS planned']}{first_op}" if k == NCON - 1 else 0
        ws[c_("uses", r)] = f"={c_('capex', r)}+{c_('IDC', r)}+{c_('fees', r)}+{c_('DSRA funding', r)}"
        ws[c_("equity", r)] = f"={c_('uses', r)}-{c_('debt draw', r)}"
        ws[c_("PPE", r)] = f"=SUM({col['capex']}${NOW + 1}:{col['capex']}{r})+SUM({col['IDC']}${NOW + 1}:{col['IDC']}{r})+SUM({col['fees']}${NOW + 1}:{col['fees']}{r})"
        ws[c_("cash", r)] = f"={c_('DSRA funding', r)}"
        ws[c_("debt", r)] = f"=SUM({col['debt draw']}${NOW + 1}:{col['debt draw']}{r})"
        ws[c_("paid-in equity", r)] = f"=SUM({col['equity']}${NOW + 1}:{col['equity']}{r})"
        ws[c_("retained earnings", r)] = 0
        ws[c_("assets", r)] = f"={c_('PPE', r)}+{c_('cash', r)}"
        ws[c_("liabilities+equity", r)] = f"={c_('debt', r)}+{c_('paid-in equity', r)}+{c_('retained earnings', r)}"
        ws[c_("balance check", r)] = f"={c_('assets', r)}-{c_('liabilities+equity', r)}"
        ws[c_("equity flow", r)] = f"=-{c_('equity', r)}"
        ws[c_("project flow", r)] = f"=-{c_('capex', r)}"
    cap_sum = f"SUM({col['capex']}${NOW + 1}:{col['capex']}${NOW + NCON})+SUM({col['IDC']}${NOW + 1}:{col['IDC']}${NOW + NCON})+SUM({col['fees']}${NOW + 1}:{col['fees']}${NOW + NCON})"
    rfix = f"({R['swap_rate']}+{R['margin']})"
    for j in range(1, NOPS + 1):
        r = first_op + j - 1
        pr = r - 1
        ws.cell(row=r, column=1, value=NCON + j)
        ws.cell(row=r, column=2, value="operation")
        ws.cell(row=r, column=3, value=j)
        ws[c_("year", r)] = f"={R['cod_year']}+{c_('j', r)}-1"
        ws[c_("price offset", r)] = f"={R['cod_year']}-{R['base_year']}-1+{c_('j', r)}"
        ws[c_("cf (P50)", r)] = f"={R['mean_cf']}"
        ws[c_("generation MWh", r)] = f"={R['capacity_mw']}*8760*{c_('cf (P50)', r)}"
        ws[c_("baseload EUR/MWh", r)] = f"={R['baseload_2026_real']}*(1+{R['inflation']})^{c_('price offset', r)}"
        ws[c_("capture ratio", r)] = f"=MAX(0.5,MIN(1,{R['capture_ratio']}-{R['capture_drift']}*({c_('j', r)}-1)))"
        ws[c_("price EUR/MWh", r)] = f"=IF({c_('j', r)}<={R['ppa_years']},{R['strike']},{c_('baseload EUR/MWh', r)}*{c_('capture ratio', r)})"
        ws[c_("revenue", r)] = f"={c_('generation MWh', r)}*{c_('price EUR/MWh', r)}"
        ws[c_("opex", r)] = f"={R['opex_per_mw']}*{R['capacity_mw']}*(1+{R['inflation']})^{c_('price offset', r)}"
        ws[c_("EBITDA = CFADS", r)] = f"={c_('revenue', r)}-{c_('opex', r)}"
        ws[c_("sizing CFADS", r)] = f"={R['capacity_mw']}*8760*{R['cf_p90_1y']}*{c_('price EUR/MWh', r)}-{c_('opex', r)}"
        ws[c_("DS unscaled", r)] = f"=IF({c_('j', r)}<={R['tenor']},{c_('sizing CFADS', r)}/{R['dscr_sizing']},0)"
        ws[c_("DS planned", r)] = f"={c_('DS unscaled', r)}*Summary!$C$6"
        ws[c_("debt open", r)] = "=Summary!$C$5" if j == 1 else f"={c_('debt close', pr)}"
        ws[c_("euribor", r)] = f"={R['swap_rate']}"
        ws[c_("interest", r)] = f"={c_('debt open', r)}*({R['hedge_share']}*{rfix}+(1-{R['hedge_share']})*({c_('euribor', r)}+{R['margin']}))"
        ws[c_("principal", r)] = f"=IF({c_('j', r)}<={R['tenor']},{c_('DS planned', r)}-{c_('debt open', r)}*{rfix},0)"
        ws[c_("DS actual", r)] = f"=IF({c_('j', r)}<={R['tenor']},{c_('interest', r)}+{c_('principal', r)},0)"
        ws[c_("debt close", r)] = f"={c_('debt open', r)}-{c_('principal', r)}"
        ws[c_("DSCR", r)] = f"=IF({c_('j', r)}<={R['tenor']},{c_('EBITDA = CFADS', r)}/{c_('DS actual', r)},\"\")"
        ws[c_("depreciation", r)] = f"=IF({c_('j', r)}<={R['dep_years']},({cap_sum})/{R['dep_years']},0)"
        ws[c_("taxable pre NOL", r)] = f"={c_('EBITDA = CFADS', r)}-{c_('depreciation', r)}-{c_('interest', r)}"
        ws[c_("NOL open", r)] = 0 if j == 1 else f"={c_('NOL close', pr)}"
        ws[c_("NOL used", r)] = f"=IF({c_('taxable pre NOL', r)}>0,MIN({c_('NOL open', r)},{c_('taxable pre NOL', r)}),0)"
        ws[c_("tax", r)] = f"=IF({c_('taxable pre NOL', r)}>0,({c_('taxable pre NOL', r)}-{c_('NOL used', r)})*{R['tax_rate']},0)"
        ws[c_("NOL close", r)] = f"=IF({c_('taxable pre NOL', r)}<0,{c_('NOL open', r)}-{c_('taxable pre NOL', r)},{c_('NOL open', r)}-{c_('NOL used', r)})"
        ws[c_("cash after DS", r)] = f"={c_('EBITDA = CFADS', r)}-{c_('DS actual', r)}-{c_('tax', r)}"
        ws[c_("available", r)] = f"={c_('cash after DS', r)}" + ("" if j == 1 else f"+{c_('trapped cash', pr)}")
        ws[c_("distribution allowed", r)] = f"=IF({c_('j', r)}<={R['tenor']},IF({c_('DSCR', r)}>={R['lockup_dscr']},1,0),1)"
        last = j == NOPS
        ws[c_("paid out", r)] = (f"=IF({c_('available', r)}>0,{c_('available', r)},0)" if last else
                                 f"=IF(AND({c_('distribution allowed', r)}=1,{c_('available', r)}>0),{c_('available', r)},0)")
        ws[c_("distribution", r)] = f"={c_('paid out', r)}+IF({c_('j', r)}={R['tenor']},{col['DSRA funding']}${NOW + NCON},0)"
        ws[c_("trapped cash", r)] = f"={c_('available', r)}-{c_('paid out', r)}"
        ws[c_("DSRA balance", r)] = f"=IF({c_('j', r)}<{R['tenor']},{col['DSRA funding']}${NOW + NCON},0)"
        ws[c_("PPE", r)] = f"={cap_sum}-SUM({col['depreciation']}${first_op}:{col['depreciation']}{r})"
        ws[c_("cash", r)] = f"={c_('trapped cash', r)}+{c_('DSRA balance', r)}"
        ws[c_("debt", r)] = f"={c_('debt close', r)}"
        ws[c_("paid-in equity", r)] = f"=SUM({col['equity']}${NOW + 1}:{col['equity']}${NOW + NCON})"
        ws[c_("net income", r)] = f"={c_('taxable pre NOL', r)}-{c_('tax', r)}"
        ws[c_("retained earnings", r)] = f"=SUM({col['net income']}${first_op}:{col['net income']}{r})-SUM({col['distribution']}${first_op}:{col['distribution']}{r})"
        ws[c_("assets", r)] = f"={c_('PPE', r)}+{c_('cash', r)}"
        ws[c_("liabilities+equity", r)] = f"={c_('debt', r)}+{c_('paid-in equity', r)}+{c_('retained earnings', r)}"
        ws[c_("balance check", r)] = f"={c_('assets', r)}-{c_('liabilities+equity', r)}"
        ws[c_("equity flow", r)] = f"={c_('distribution', r)}"
        ws[c_("project flow", r)] = f"={c_('EBITDA = CFADS', r)}-MAX({c_('EBITDA = CFADS', r)}-{c_('depreciation', r)},0)*{R['tax_rate']}"
    for i in range(1, len(heads) + 1):
        ws.column_dimensions[L(i)].width = 14
    ws.freeze_panes = ws.cell(row=NOW, column=4)

    sm = wb.create_sheet("Summary", 1)
    sm["A1"] = "Summary (formulas)"
    sm["A1"].font = BOLD
    gsum = f"SUMPRODUCT({rng('DS unscaled')}/(1+{rfix})^{rng('j')})"
    cap = f"{R['max_debt_to_capex']}*{R['capacity_mw']}*{R['capex_per_mw']}"
    M = lambda name, a, b: f"Model!{col[name]}{a}:{col[name]}{b}"
    rows = [
        (4, "Debt capacity at DSCR target (EUR)", f"={gsum}"),
        (5, "Debt raised (EUR)", f"=MIN(C4,{cap})"),
        (6, "Debt scale factor (cap on debt)", f"=MIN(1,{cap}/C4)"),
        (7, "Total capex budget (EUR)", f"={R['capacity_mw']}*{R['capex_per_mw']}"),
        (8, "Equity invested (EUR)", f"=SUM({M('equity', NOW + 1, NOW + NCON)})"),
        (9, "Gearing (debt / (debt + equity))", "=C5/(C5+C8)"),
        (10, "Minimum DSCR (operating years in tenor)", f"=MIN({rng('DSCR')})"),
        (11, "Average DSCR", f"=AVERAGE({rng('DSCR')})"),
        (12, "Equity IRR", f"=IRR({M('equity flow', NOW, last_op)},0.05)"),
        (13, "Project IRR (post tax, unlevered)", f"=IRR({M('project flow', NOW, last_op)},0.05)"),
        (14, "Equity NPV at hurdle (EUR, t = 0 at close)", f"=NPV({R['equity_discount']},{M('equity flow', NOW + 1, last_op)})"),
        (15, "Project NPV at project discount rate (EUR)", f"=NPV({R['project_discount']},{M('project flow', NOW + 1, last_op)})"),
        (16, "Total distributions (EUR)", f"=SUM({rng('distribution')})"),
        (17, "Largest balance sheet check (EUR)", f"=MAX(MAX({M('balance check', NOW + 1, last_op)}),-MIN({M('balance check', NOW + 1, last_op)}))"),
        (18, "Years below lock-up DSCR", f"=COUNTIF({rng('distribution allowed')},0)"),
    ]
    sm["A3"], sm["B3"], sm["C3"] = "Key", "Label", "Value"
    for r, lab, fml in rows:
        sm.cell(row=r, column=2, value=lab)
        sm.cell(row=r, column=3, value=fml)
        sm.cell(row=r, column=1, value=r)
    sm.column_dimensions["B"].width = 50
    sm.column_dimensions["C"].width = 20
    for r in (4, 5, 7, 8, 14, 15, 16):
        sm.cell(row=r, column=3).number_format = "#,##0"
    for r in (9, 12, 13):
        sm.cell(row=r, column=3).number_format = "0.0%"

    if sensitivity:
        ss = wb.create_sheet("Sensitivity (static)")
        ss["A1"] = "Results from the Python model at the time of writing; static values, not formulas"
        ss["A1"].font = BOLD
        r = 3
        for title, table in sensitivity:
            ss.cell(row=r, column=1, value=title).font = BOLD
            r += 1
            for line in table:
                for ci, v in enumerate(line, start=1):
                    ss.cell(row=r, column=ci, value=v)
                r += 1
            r += 1
        ss.column_dimensions["A"].width = 38
    if notes:
        nt = wb.create_sheet("Notes")
        for i, line in enumerate(notes, start=1):
            nt.cell(row=i, column=1, value=line)
        nt.column_dimensions["A"].width = 140
    wb.save(path)
    return dict(first_op=first_op, last_op=last_op, col=col, summary_rows={lab: r for r, lab, _ in rows})
