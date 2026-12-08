"""
excel_exporter.py
-----------------
Builds a fully formula-driven valuation workbook with openpyxl.

Sheets:
  1. Executive Summary   – football field table and headline values (links + formulas)
  2. DCF & FCF Model     – base-year inputs, forecast drivers, FCFF build, NPV, TV, bridge
  3. Peer Group & WACC   – peer inputs, multiples, Hamada unlevering, relevering, CAPM, WACC
  4. Normalization       – reported EBITDA, owner adjustments, normalized EBITDA

Formatting convention (banking standard):
  blue font  = hard-coded input
  black font = formula on the same sheet
  green font = formula linking to another sheet
"""

from __future__ import annotations

import io
import math
from datetime import date
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from valuation_engine import N_YEARS, ValuationResult

# ------------------------------------------------------------------ styles
NAVY = "0B1F3A"
FONT_NAME = "Calibri"
F_INPUT = Font(name=FONT_NAME, size=10, color="0000FF")
F_CALC = Font(name=FONT_NAME, size=10, color="000000")
F_LINK = Font(name=FONT_NAME, size=10, color="008000")
F_CALC_B = Font(name=FONT_NAME, size=10, color="000000", bold=True)
F_LINK_B = Font(name=FONT_NAME, size=10, color="008000", bold=True)
F_LABEL = Font(name=FONT_NAME, size=10, color="000000")
F_LABEL_B = Font(name=FONT_NAME, size=10, color="000000", bold=True)
F_HEADER = Font(name=FONT_NAME, size=10, color="000000", bold=True)
F_TITLE = Font(name=FONT_NAME, size=14, color="FFFFFF", bold=True)
F_SUB = Font(name=FONT_NAME, size=9, color="595959", italic=True)
FILL_HEADER = PatternFill("solid", fgColor="D9D9D9")
FILL_TITLE = PatternFill("solid", fgColor=NAVY)
FILL_KEY = PatternFill("solid", fgColor="EEF2F7")
THIN = Side(style="thin", color="7F7F7F")
B_TOP = Border(top=THIN)
B_TOTAL = Border(top=THIN, bottom=Side(style="double", color="7F7F7F"))

FMT_EUR = '#,##0;(#,##0);"–"'
FMT_PCT = '0.0%'
FMT_PCT2 = '0.00%'
FMT_MULT = '0.0"x"'
FMT_BETA = '0.00'
FMT_FACTOR = '0.0000'

S_SUM = "Executive Summary"
S_DCF = "DCF & FCF Model"
S_PEER = "Peer Group & WACC"
S_NORM = "Normalization"


def ref(sheet: str, cell: str) -> str:
    """Absolute cross-sheet reference, e.g. 'DCF & FCF Model'!$B$5."""
    col = "".join(ch for ch in cell if ch.isalpha())
    row = "".join(ch for ch in cell if ch.isdigit())
    return f"'{sheet}'!${col}${row}"


def _num(v) -> Optional[float]:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def put(ws: Worksheet, cell: str, value, font=F_CALC, fmt: Optional[str] = None, fill=None, border=None,
        align: Optional[str] = None):
    c = ws[cell]
    c.value = value
    c.font = font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if border:
        c.border = border
    if align:
        c.alignment = Alignment(horizontal=align)
    return c


def title(ws: Worksheet, text: str, subtitle: str, width_cols: int):
    for col in range(1, width_cols + 1):
        ws.cell(row=1, column=col).fill = FILL_TITLE
    put(ws, "A1", text, F_TITLE, fill=FILL_TITLE)
    ws.row_dimensions[1].height = 24
    put(ws, "A2", subtitle, F_SUB)


def header_row(ws: Worksheet, row: int, labels, start_col: int = 1, fmt: Optional[str] = None):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=start_col + i, value=lab)
        c.font = F_HEADER
        c.fill = FILL_HEADER
        c.alignment = Alignment(horizontal="left" if i == 0 else "right")
        if fmt and isinstance(lab, (int, float)):
            c.number_format = fmt


def section(ws: Worksheet, row: int, text: str, width_cols: int):
    for col in range(1, width_cols + 1):
        ws.cell(row=row, column=col).fill = FILL_HEADER
    put(ws, f"A{row}", text, F_HEADER, fill=FILL_HEADER)


def legend(ws: Worksheet, row: int):
    put(ws, f"A{row}", "Legend:", F_SUB)
    put(ws, f"B{row}", "Input", Font(name=FONT_NAME, size=9, color="0000FF", italic=True))
    put(ws, f"C{row}", "Formula", Font(name=FONT_NAME, size=9, color="000000", italic=True))
    put(ws, f"D{row}", "Cross-sheet link", Font(name=FONT_NAME, size=9, color="008000", italic=True))


# ------------------------------------------------------------------ Normalization
def _build_normalization(ws: Worksheet, res: ValuationResult) -> dict:
    title(ws, "EBITDA Normalization", f"{res.target.company_name} · EUR k", 3)
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 14
    header_row(ws, 4, ["Item", "EUR k", "% of Revenue"])

    put(ws, "A5", "Reported EBITDA", F_LABEL_B)
    put(ws, "B5", float(res.target.reported_ebitda), F_INPUT, FMT_EUR)
    put(ws, "C5", f"=IFERROR(B5/{ref(S_DCF, 'B6')},0)", F_LINK, FMT_PCT)

    put(ws, "A6", "Owner / non-recurring adjustments:", F_SUB)
    r = 7
    first_adj = r
    for _, row in res.adjustments.iterrows():
        put(ws, f"A{r}", f"  {row['Adjustment']}", F_LABEL)
        put(ws, f"B{r}", float(row["Amount (EUR k)"]), F_INPUT, FMT_EUR)
        r += 1
    last_adj = r - 1
    if last_adj < first_adj:  # no adjustments – keep a zero row so formulas stay valid
        put(ws, f"A{r}", "  (no adjustments)", F_LABEL)
        put(ws, f"B{r}", 0, F_INPUT, FMT_EUR)
        last_adj = r
        r += 1

    tot = r
    put(ws, f"A{tot}", "Total adjustments", F_LABEL_B)
    put(ws, f"B{tot}", f"=SUM(B{first_adj}:B{last_adj})", F_CALC_B, FMT_EUR, border=B_TOP)
    norm = tot + 1
    put(ws, f"A{norm}", "Normalized EBITDA", F_LABEL_B, fill=FILL_KEY)
    put(ws, f"B{norm}", f"=B5+B{tot}", F_CALC_B, FMT_EUR, fill=FILL_KEY, border=B_TOTAL)
    put(ws, f"C{norm}", f"=IFERROR(B{norm}/{ref(S_DCF, 'B6')},0)", F_LINK, FMT_PCT, fill=FILL_KEY)
    put(ws, f"A{norm + 1}", "Normalization uplift vs. reported", F_LABEL)
    put(ws, f"B{norm + 1}", f"=IFERROR(B{norm}/B5-1,0)", F_CALC, FMT_PCT)
    legend(ws, norm + 3)
    ws.freeze_panes = "A5"
    return {"reported": "B5", "normalized": f"B{norm}"}


# ------------------------------------------------------------------ DCF
def _build_dcf(ws: Worksheet, res: ValuationResult, norm_cells: dict, wacc_cell_ref: str) -> dict:
    t, fa = res.target, res.forecast
    yc = [get_column_letter(3 + i) for i in range(N_YEARS)]  # C..G
    last = yc[-1]
    title(ws, "DCF & Free Cash Flow Model", f"{t.company_name} · EUR k · "
          f"{'mid-year' if fa.mid_year else 'end-of-year'} discounting", 2 + N_YEARS)
    ws.column_dimensions["A"].width = 38
    for col in ["B"] + yc:
        ws.column_dimensions[col].width = 14

    # ---- base year inputs
    section(ws, 4, "Base Year Inputs (EUR k)", 2 + N_YEARS)
    put(ws, "A6", "Revenue");                     put(ws, "B6", float(t.revenue), F_INPUT, FMT_EUR)
    put(ws, "A7", "Normalized EBITDA");           put(ws, "B7", f"={ref(S_NORM, norm_cells['normalized'])}", F_LINK, FMT_EUR)
    put(ws, "A8", "D&A");                         put(ws, "B8", float(t.da), F_INPUT, FMT_EUR)
    put(ws, "A9", "Capex");                       put(ws, "B9", float(t.capex), F_INPUT, FMT_EUR)
    put(ws, "A10", "Net Working Capital");        put(ws, "B10", float(t.nwc), F_INPUT, FMT_EUR)
    put(ws, "A11", "Cash");                       put(ws, "B11", float(t.cash), F_INPUT, FMT_EUR)
    put(ws, "A12", "Financial Debt");             put(ws, "B12", float(t.financial_debt), F_INPUT, FMT_EUR)
    put(ws, "A13", "Debt-Like Items (e.g. pensions)"); put(ws, "B13", float(t.debt_like_items), F_INPUT, FMT_EUR)
    put(ws, "A5", "Item", F_SUB)

    # ---- forecast drivers
    section(ws, 15, "Forecast Assumptions", 2 + N_YEARS)
    put(ws, "A16", "Year", F_HEADER, fill=FILL_HEADER)
    put(ws, "B16", None, fill=FILL_HEADER)
    for i, c in enumerate(yc):
        put(ws, f"{c}16", i + 1, F_HEADER, '"Year "0', fill=FILL_HEADER, align="right")
    drivers = [
        (17, "Revenue Growth %", fa.revenue_growth),
        (18, "EBITDA Margin %", fa.ebitda_margin),
        (19, "D&A % of Revenue", fa.da_pct),
        (20, "Capex % of Revenue", fa.capex_pct),
        (21, "NWC % of Revenue", fa.nwc_pct),
    ]
    for r, label, vals in drivers:
        put(ws, f"A{r}", label)
        for c, v in zip(yc, vals):
            put(ws, f"{c}{r}", float(v), F_INPUT, FMT_PCT)

    put(ws, "A23", "Corporate Tax Rate (KSt + SolZ + GewSt)"); put(ws, "B23", float(fa.tax_rate), F_INPUT, FMT_PCT)
    put(ws, "A24", "Terminal Growth Rate");                    put(ws, "B24", float(fa.terminal_growth), F_INPUT, FMT_PCT)
    put(ws, "A25", "Mid-Year Convention (1 = on, 0 = off)");   put(ws, "B25", 1 if fa.mid_year else 0, F_INPUT, "0")
    put(ws, "A26", "WACC");                                    put(ws, "B26", f"={wacc_cell_ref}", F_LINK_B, FMT_PCT2)

    # ---- projection
    section(ws, 28, "Free Cash Flow Projection (EUR k)", 2 + N_YEARS)
    H = 29
    put(ws, f"A{H}", "Line item", F_HEADER, fill=FILL_HEADER)
    put(ws, f"B{H}", 0, F_HEADER, '"Base Year"', fill=FILL_HEADER, align="right")
    for i, c in enumerate(yc):
        put(ws, f"{c}{H}", i + 1, F_HEADER, '"Year "0', fill=FILL_HEADER, align="right")

    R = {name: H + 1 + i for i, name in enumerate([
        "rev", "growth", "ebitda", "margin", "da", "ebit", "tax", "nopat", "add_da", "capex",
        "nwc", "dnwc", "fcff", "period", "df", "pv"])}

    labels = {
        "rev": ("Revenue", F_LABEL_B), "growth": ("  Growth %", F_SUB), "ebitda": ("EBITDA", F_LABEL_B),
        "margin": ("  EBITDA Margin %", F_SUB), "da": ("– D&A", F_LABEL), "ebit": ("EBIT", F_LABEL_B),
        "tax": ("– Taxes on EBIT", F_LABEL), "nopat": ("NOPAT", F_LABEL_B), "add_da": ("+ D&A", F_LABEL),
        "capex": ("– Capex", F_LABEL), "nwc": ("  Net Working Capital (level)", F_SUB),
        "dnwc": ("– Change in NWC", F_LABEL), "fcff": ("Free Cash Flow to Firm (FCFF)", F_LABEL_B),
        "period": ("  Discount Period (years)", F_SUB), "df": ("  Discount Factor", F_SUB),
        "pv": ("PV of FCFF", F_LABEL_B),
    }
    for k, (lab, f) in labels.items():
        put(ws, f"A{R[k]}", lab, f, fill=FILL_KEY if k == "fcff" else None)

    # base year column (B)
    put(ws, f"B{R['rev']}", "=B6", F_CALC, FMT_EUR)
    put(ws, f"B{R['ebitda']}", "=B7", F_CALC, FMT_EUR)
    put(ws, f"B{R['margin']}", f"=IFERROR(B{R['ebitda']}/B{R['rev']},0)", F_CALC, FMT_PCT)
    put(ws, f"B{R['da']}", "=-B8", F_CALC, FMT_EUR)
    put(ws, f"B{R['ebit']}", f"=B{R['ebitda']}+B{R['da']}", F_CALC_B, FMT_EUR, border=B_TOP)
    put(ws, f"B{R['tax']}", f"=-MAX(B{R['ebit']},0)*$B$23", F_CALC, FMT_EUR)
    put(ws, f"B{R['nopat']}", f"=B{R['ebit']}+B{R['tax']}", F_CALC_B, FMT_EUR, border=B_TOP)
    put(ws, f"B{R['add_da']}", f"=-B{R['da']}", F_CALC, FMT_EUR)
    put(ws, f"B{R['capex']}", "=-B9", F_CALC, FMT_EUR)
    put(ws, f"B{R['nwc']}", "=B10", F_CALC, FMT_EUR)

    prev = "B"
    for c in yc:
        put(ws, f"{c}{R['rev']}", f"={prev}{R['rev']}*(1+{c}17)", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['growth']}", f"=IFERROR({c}{R['rev']}/{prev}{R['rev']}-1,0)", F_CALC, FMT_PCT)
        put(ws, f"{c}{R['ebitda']}", f"={c}{R['rev']}*{c}18", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['margin']}", f"=IFERROR({c}{R['ebitda']}/{c}{R['rev']},0)", F_CALC, FMT_PCT)
        put(ws, f"{c}{R['da']}", f"=-{c}{R['rev']}*{c}19", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['ebit']}", f"={c}{R['ebitda']}+{c}{R['da']}", F_CALC_B, FMT_EUR, border=B_TOP)
        put(ws, f"{c}{R['tax']}", f"=-MAX({c}{R['ebit']},0)*$B$23", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['nopat']}", f"={c}{R['ebit']}+{c}{R['tax']}", F_CALC_B, FMT_EUR, border=B_TOP)
        put(ws, f"{c}{R['add_da']}", f"=-{c}{R['da']}", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['capex']}", f"=-{c}{R['rev']}*{c}20", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['nwc']}", f"={c}{R['rev']}*{c}21", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['dnwc']}", f"=-({c}{R['nwc']}-{prev}{R['nwc']})", F_CALC, FMT_EUR)
        put(ws, f"{c}{R['fcff']}",
            f"=SUM({c}{R['nopat']}:{c}{R['capex']},{c}{R['dnwc']})", F_CALC_B, FMT_EUR,
            fill=FILL_KEY, border=B_TOTAL)
        put(ws, f"{c}{R['period']}", f"={c}${H}-0.5*$B$25", F_CALC, "0.0")
        put(ws, f"{c}{R['df']}", f"=1/(1+$B$26)^{c}{R['period']}", F_CALC, FMT_FACTOR)
        put(ws, f"{c}{R['pv']}", f"={c}{R['fcff']}*{c}{R['df']}", F_CALC_B, FMT_EUR)
        prev = c

    fcff_rng = f"$C${R['fcff']}:${last}${R['fcff']}"

    # ---- valuation
    v0 = R["pv"] + 2
    section(ws, v0, "DCF Valuation (EUR k)", 2 + N_YEARS)
    V = {k: v0 + 1 + i for i, k in enumerate(["npv", "check", "tfcf", "tv", "pvtv", "ev", "tvshare"])}
    put(ws, f"A{V['npv']}", "Sum of PV of FCFF (=NPV)", F_LABEL)
    put(ws, f"B{V['npv']}", f"=NPV($B$26,{fcff_rng})*(1+$B$26)^(0.5*$B$25)", F_CALC, FMT_EUR)
    put(ws, f"A{V['check']}", "  Check: SUM of PV row", F_SUB)
    put(ws, f"B{V['check']}", f"=SUM(C{R['pv']}:{last}{R['pv']})", F_CALC, FMT_EUR)
    put(ws, f"A{V['tfcf']}", "Terminal Year FCFF × (1 + g)", F_LABEL)
    put(ws, f"B{V['tfcf']}", f"={last}{R['fcff']}*(1+$B$24)", F_CALC, FMT_EUR)
    put(ws, f"A{V['tv']}", "Terminal Value (Gordon Growth)", F_LABEL)
    put(ws, f"B{V['tv']}", f"=B{V['tfcf']}/($B$26-$B$24)", F_CALC, FMT_EUR)
    put(ws, f"A{V['pvtv']}", "PV of Terminal Value", F_LABEL)
    put(ws, f"B{V['pvtv']}", f"=B{V['tv']}/(1+$B$26)^${last}${H}", F_CALC, FMT_EUR)
    put(ws, f"A{V['ev']}", "Enterprise Value (DCF)", F_LABEL_B, fill=FILL_KEY)
    put(ws, f"B{V['ev']}", f"=B{V['npv']}+B{V['pvtv']}", F_CALC_B, FMT_EUR, fill=FILL_KEY, border=B_TOTAL)
    put(ws, f"A{V['tvshare']}", "  Terminal Value as % of EV", F_SUB)
    put(ws, f"B{V['tvshare']}", f"=IFERROR(B{V['pvtv']}/B{V['ev']},0)", F_CALC, FMT_PCT)

    # ---- bridge
    b0 = V["tvshare"] + 2
    section(ws, b0, "Equity Value Bridge (EUR k)", 2 + N_YEARS)
    Bm = {k: b0 + 1 + i for i, k in enumerate(["ev", "cash", "debt", "dli", "eq"])}
    put(ws, f"A{Bm['ev']}", "Enterprise Value (DCF)");  put(ws, f"B{Bm['ev']}", f"=B{V['ev']}", F_CALC, FMT_EUR)
    put(ws, f"A{Bm['cash']}", "+ Cash");                put(ws, f"B{Bm['cash']}", "=B11", F_CALC, FMT_EUR)
    put(ws, f"A{Bm['debt']}", "– Financial Debt");      put(ws, f"B{Bm['debt']}", "=-B12", F_CALC, FMT_EUR)
    put(ws, f"A{Bm['dli']}", "– Debt-Like Items");      put(ws, f"B{Bm['dli']}", "=-B13", F_CALC, FMT_EUR)
    put(ws, f"A{Bm['eq']}", "Implied Equity Value", F_LABEL_B, fill=FILL_KEY)
    put(ws, f"B{Bm['eq']}", f"=SUM(B{Bm['ev']}:B{Bm['dli']})", F_CALC_B, FMT_EUR, fill=FILL_KEY, border=B_TOTAL)

    # ---- WACC sensitivity (feeds football field)
    s0 = Bm["eq"] + 2
    section(ws, s0, "WACC Sensitivity (football field input)", 2 + N_YEARS)
    put(ws, f"A{s0 + 1}", "WACC step (+/-)");  put(ws, f"B{s0 + 1}", 0.005, F_INPUT, FMT_PCT2)
    header_row(ws, s0 + 2, ["Case", "WACC", "Enterprise Value", "Equity Value"])
    cases = [("High value (WACC – step)", f"=$B$26-$B${s0 + 1}"),
             ("Base (WACC)", "=$B$26"),
             ("Low value (WACC + step)", f"=$B$26+$B${s0 + 1}")]
    sens_rows = {}
    for i, (lab, wf) in enumerate(cases):
        r = s0 + 3 + i
        put(ws, f"A{r}", lab)
        put(ws, f"B{r}", wf, F_CALC, FMT_PCT2)
        put(ws, f"C{r}",
            f"=NPV(B{r},{fcff_rng})*(1+B{r})^(0.5*$B$25)"
            f"+${last}${R['fcff']}*(1+$B$24)/(B{r}-$B$24)/(1+B{r})^${last}${H}",
            F_CALC, FMT_EUR)
        put(ws, f"D{r}", f"=C{r}+$B$11-$B$12-$B$13", F_CALC, FMT_EUR)
        sens_rows[["high", "base", "low"][i]] = r

    legend(ws, s0 + 7)
    ws.freeze_panes = "B5"
    return {
        "revenue": "B6", "norm_ebitda": "B7", "da": "B8", "cash": "B11", "debt": "B12", "dli": "B13",
        "tax": "B23", "tg": "B24", "wacc": "B26", "ev": f"B{V['ev']}", "equity": f"B{Bm['eq']}",
        "pvtv": f"B{V['pvtv']}", "npv": f"B{V['npv']}", "tvshare": f"B{V['tvshare']}",
        "ev_high": f"C{sens_rows['high']}", "ev_base": f"C{sens_rows['base']}", "ev_low": f"C{sens_rows['low']}",
        "wacc_high": f"B{sens_rows['high']}", "wacc_low": f"B{sens_rows['low']}",
    }


# ------------------------------------------------------------------ Peers & WACC
def _build_peers(ws: Worksheet, res: ValuationResult, dcf_tax_ref: str) -> dict:
    cols = ["Ticker", "Name", "Market Cap", "Total Debt", "Cash", "EBITDA", "EBIT", "Levered Beta",
            "Net Debt", "Enterprise Value", "EV/EBITDA", "EV/EBIT", "D/E Ratio", "Net Debt / Equity",
            "Unlevered Beta", "Data Source"]
    title(ws, "Peer Group Analysis & WACC", "Peer financials in EUR m (Yahoo Finance / cached fallback) · "
          "Hamada unlevering on net debt (floored at 0)", len(cols))
    widths = [11, 26, 12, 12, 11, 11, 11, 11, 11, 14, 11, 10, 10, 13, 12, 34]
    for i, w in enumerate(widths):
        ws.column_dimensions[get_column_letter(i + 1)].width = w

    put(ws, "A4", "Tax rate for unlevering"); put(ws, "C4", f"={dcf_tax_ref}", F_LINK, FMT_PCT)
    H = 6
    header_row(ws, H, cols)
    first = H + 1
    peers = res.peers.reset_index(drop=True)
    for i, p in peers.iterrows():
        r = first + i
        put(ws, f"A{r}", p["Ticker"], F_INPUT)
        put(ws, f"B{r}", str(p["Name"]), F_INPUT)
        for col, key, fmt in (("C", "Market Cap", FMT_EUR), ("D", "Total Debt", FMT_EUR), ("E", "Cash", FMT_EUR),
                              ("F", "EBITDA", FMT_EUR), ("G", "EBIT", FMT_EUR), ("H", "Levered Beta", FMT_BETA)):
            put(ws, f"{col}{r}", _num(p[key]), F_INPUT, fmt)
        put(ws, f"I{r}", f"=IFERROR(D{r}-E{r},\"n.m.\")", F_CALC, FMT_EUR)
        put(ws, f"J{r}", f"=IFERROR(C{r}+I{r},\"n.m.\")", F_CALC, FMT_EUR)
        put(ws, f"K{r}", f"=IFERROR(IF(F{r}>0,J{r}/F{r},\"n.m.\"),\"n.m.\")", F_CALC, FMT_MULT)
        put(ws, f"L{r}", f"=IFERROR(IF(G{r}>0,J{r}/G{r},\"n.m.\"),\"n.m.\")", F_CALC, FMT_MULT)
        put(ws, f"M{r}", f"=IFERROR(D{r}/C{r},\"n.m.\")", F_CALC, FMT_PCT)
        put(ws, f"N{r}", f"=IFERROR(I{r}/C{r},\"n.m.\")", F_CALC, FMT_PCT)
        put(ws, f"O{r}", f"=IFERROR(IF(ISNUMBER(H{r}),H{r}/(1+(1-$C$4)*MAX(0,N{r})),\"n.m.\"),\"n.m.\")",
            F_CALC, FMT_BETA)
        put(ws, f"P{r}", str(p["Source"]), F_SUB)
        for col in "IJKLMNO":
            ws[f"{col}{r}"].alignment = Alignment(horizontal="right")
    last = first + max(len(peers), 1) - 1

    med = last + 1
    put(ws, f"A{med}", "Peer Median", F_LABEL_B, fill=FILL_KEY)
    for col in "BCDEFGHIJ":
        ws[f"{col}{med}"].fill = FILL_KEY
    for col, fmt in (("K", FMT_MULT), ("L", FMT_MULT), ("M", FMT_PCT), ("N", FMT_PCT), ("O", FMT_BETA)):
        put(ws, f"{col}{med}", f"=IFERROR(MEDIAN({col}{first}:{col}{last}),\"n.m.\")", F_CALC_B, fmt,
            fill=FILL_KEY, border=B_TOTAL)
    ws[f"P{med}"].fill = FILL_KEY
    put(ws, f"A{med + 1}", "Peer Mean", F_LABEL)
    for col, fmt in (("K", FMT_MULT), ("L", FMT_MULT), ("O", FMT_BETA)):
        put(ws, f"{col}{med + 1}", f"=IFERROR(AVERAGE({col}{first}:{col}{last}),\"n.m.\")", F_CALC, fmt)

    # ---- WACC block
    w0 = med + 3
    section(ws, w0, "Cost of Capital (CAPM / WACC)", 4)
    ws.column_dimensions["A"].width = 30
    rows = [
        ("tax", "Corporate Tax Rate", f"={dcf_tax_ref}", F_LINK, FMT_PCT),
        ("rf", "Risk-Free Rate (Svensson / Bund proxy)", float(res.capital.risk_free_rate), F_INPUT, FMT_PCT2),
        ("mrp", "Market Risk Premium (IDW S 1)", float(res.capital.market_risk_premium), F_INPUT, FMT_PCT2),
        ("kd", "Pre-Tax Cost of Debt", float(res.capital.pre_tax_cost_of_debt), F_INPUT, FMT_PCT2),
        ("de", "Target Debt-to-Equity Ratio", float(res.capital.target_de_ratio), F_INPUT, FMT_PCT),
        ("bu", "Peer Median Unlevered Beta", None, F_CALC, FMT_BETA),
        ("bl", "Relevered Beta", None, F_CALC, FMT_BETA),
        ("ke", "Cost of Equity (CAPM)", None, F_CALC, FMT_PCT2),
        ("kdat", "After-Tax Cost of Debt", None, F_CALC, FMT_PCT2),
        ("we", "Equity Weight E/(D+E)", None, F_CALC, FMT_PCT),
        ("wd", "Debt Weight D/(D+E)", None, F_CALC, FMT_PCT),
        ("wacc", "WACC", None, F_CALC_B, FMT_PCT2),
    ]
    W = {k: w0 + 1 + i for i, (k, *_rest) in enumerate(rows)}
    formulas = {
        "bu": f"=O{med}",
        "bl": f"=C{W['bu']}*(1+(1-C{W['tax']})*C{W['de']})",
        "ke": f"=C{W['rf']}+C{W['bl']}*C{W['mrp']}",
        "kdat": f"=C{W['kd']}*(1-C{W['tax']})",
        "we": f"=1/(1+C{W['de']})",
        "wd": f"=C{W['de']}/(1+C{W['de']})",
        "wacc": f"=C{W['we']}*C{W['ke']}+C{W['wd']}*C{W['kdat']}",
    }
    for k, label, val, font, fmt in rows:
        r = W[k]
        is_key = k == "wacc"
        put(ws, f"A{r}", label, F_LABEL_B if is_key else F_LABEL, fill=FILL_KEY if is_key else None)
        if is_key:
            ws[f"B{r}"].fill = FILL_KEY
        put(ws, f"C{r}", formulas.get(k, val), font, fmt, fill=FILL_KEY if is_key else None,
            border=B_TOTAL if is_key else None)
    legend(ws, W["wacc"] + 2)
    ws.freeze_panes = f"C{H + 1}"
    return {"wacc": f"C{W['wacc']}", "ev_ebitda": f"K{med}", "ev_ebit": f"L{med}", "beta_u": f"O{med}",
            "beta_l": f"C{W['bl']}", "ke": f"C{W['ke']}"}


# ------------------------------------------------------------------ Executive summary
def _build_summary(ws: Worksheet, res: ValuationResult, dcf: dict, peer: dict, norm: dict):
    title(ws, f"{res.target.company_name} – Valuation Summary",
          f"EUR k · prepared {date.today():%d.%m.%Y} · all figures formula-linked to model sheets", 8)
    ws.column_dimensions["A"].width = 40
    for col in "BCDEFGH":
        ws.column_dimensions[col].width = 15

    section(ws, 4, "Key Metrics", 8)
    rows = [
        (5, "Normalized EBITDA (Base Year)", f"={ref(S_NORM, norm['normalized'])}", FMT_EUR),
        (6, "Normalized EBIT (Base Year)", f"={ref(S_NORM, norm['normalized'])}-{ref(S_DCF, dcf['da'])}", FMT_EUR),
        (7, "Peer Median Unlevered Beta", f"={ref(S_PEER, peer['beta_u'])}", FMT_BETA),
        (8, "Relevered Beta", f"={ref(S_PEER, peer['beta_l'])}", FMT_BETA),
        (9, "Cost of Equity (CAPM)", f"={ref(S_PEER, peer['ke'])}", FMT_PCT2),
        (10, "WACC", f"={ref(S_PEER, peer['wacc'])}", FMT_PCT2),
        (11, "Enterprise Value (DCF)", f"={ref(S_DCF, dcf['ev'])}", FMT_EUR),
        (12, "Implied Equity Value (DCF)", f"={ref(S_DCF, dcf['equity'])}", FMT_EUR),
        (13, "Terminal Value as % of EV", f"={ref(S_DCF, dcf['tvshare'])}", FMT_PCT),
    ]
    for r, lab, f, fmt in rows:
        key = r in (11, 12)
        put(ws, f"A{r}", lab, F_LABEL_B if key else F_LABEL, fill=FILL_KEY if key else None)
        put(ws, f"B{r}", f, F_LINK_B if key else F_LINK, fmt, fill=FILL_KEY if key else None)

    put(ws, "A15", "Multiple sensitivity (+/-)"); put(ws, "B15", 0.10, F_INPUT, FMT_PCT)

    section(ws, 17, "Football Field – Valuation Range (EUR k)", 8)
    header_row(ws, 18, ["Method", "Multiple / WACC", "EV Low", "EV Mid", "EV High",
                        "Equity Low", "Equity Mid", "Equity High"])
    # DCF row
    put(ws, "A19", "DCF (WACC +/- 0.5%)")
    put(ws, "B19", f"={ref(S_DCF, dcf['wacc'])}", F_LINK, FMT_PCT2)
    put(ws, "C19", f"={ref(S_DCF, dcf['ev_low'])}", F_LINK, FMT_EUR)
    put(ws, "D19", f"={ref(S_DCF, dcf['ev_base'])}", F_LINK, FMT_EUR)
    put(ws, "E19", f"={ref(S_DCF, dcf['ev_high'])}", F_LINK, FMT_EUR)
    # Multiples rows
    put(ws, "A20", "Peer EV/EBITDA (+/- 10%)")
    put(ws, "B20", f"={ref(S_PEER, peer['ev_ebitda'])}", F_LINK, FMT_MULT)
    put(ws, "A21", "Peer EV/EBIT (+/- 10%)")
    put(ws, "B21", f"={ref(S_PEER, peer['ev_ebit'])}", F_LINK, FMT_MULT)
    for r, metric in ((20, "$B$5"), (21, "$B$6")):
        put(ws, f"C{r}", f"=IFERROR({metric}*B{r}*(1-$B$15),0)", F_CALC, FMT_EUR)
        put(ws, f"D{r}", f"=IFERROR({metric}*B{r},0)", F_CALC, FMT_EUR)
        put(ws, f"E{r}", f"=IFERROR({metric}*B{r}*(1+$B$15),0)", F_CALC, FMT_EUR)
    bridge = f"+{ref(S_DCF, dcf['cash'])}-{ref(S_DCF, dcf['debt'])}-{ref(S_DCF, dcf['dli'])}"
    for r in (19, 20, 21):
        for src, dst in (("C", "F"), ("D", "G"), ("E", "H")):
            put(ws, f"{dst}{r}", f"={src}{r}{bridge}", F_LINK, FMT_EUR)

    section(ws, 23, "Equity Value Bridge – DCF (EUR k)", 8)
    put(ws, "A24", "Enterprise Value (DCF)");   put(ws, "B24", f"={ref(S_DCF, dcf['ev'])}", F_LINK, FMT_EUR)
    put(ws, "A25", "+ Cash");                   put(ws, "B25", f"={ref(S_DCF, dcf['cash'])}", F_LINK, FMT_EUR)
    put(ws, "A26", "– Financial Debt");         put(ws, "B26", f"=-{ref(S_DCF, dcf['debt'])}", F_LINK, FMT_EUR)
    put(ws, "A27", "– Debt-Like Items");        put(ws, "B27", f"=-{ref(S_DCF, dcf['dli'])}", F_LINK, FMT_EUR)
    put(ws, "A28", "Implied Equity Value", F_LABEL_B, fill=FILL_KEY)
    put(ws, "B28", "=SUM(B24:B27)", F_CALC_B, FMT_EUR, fill=FILL_KEY, border=B_TOTAL)

    section(ws, 30, "Valuation Range Summary (Equity, EUR k)", 8)
    put(ws, "A31", "Low (min across methods)");  put(ws, "B31", "=MIN(F19:F21)", F_CALC, FMT_EUR)
    put(ws, "A32", "Midpoint (average of mids)"); put(ws, "B32", "=AVERAGE(G19:G21)", F_CALC_B, FMT_EUR)
    put(ws, "A33", "High (max across methods)"); put(ws, "B33", "=MAX(H19:H21)", F_CALC, FMT_EUR)
    legend(ws, 35)
    put(ws, "A36", "Peer data source: Yahoo Finance where available, otherwise cached illustrative fallback "
                   "(see 'Peer Group & WACC', column P).", F_SUB)


# ------------------------------------------------------------------ public API
def build_workbook(res: ValuationResult) -> Workbook:
    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = S_SUM
    ws_dcf = wb.create_sheet(S_DCF)
    ws_peer = wb.create_sheet(S_PEER)
    ws_norm = wb.create_sheet(S_NORM)

    norm = _build_normalization(ws_norm, res)
    # DCF WACC cell lives on the peer sheet; we know its address only after building it,
    # so build peers first with a forward reference to the DCF tax cell (fixed at B23).
    peer = _build_peers(ws_peer, res, ref(S_DCF, "B23"))
    dcf = _build_dcf(ws_dcf, res, norm, ref(S_PEER, peer["wacc"]))
    _build_summary(ws_sum, res, dcf, peer, norm)

    for ws in (ws_sum, ws_dcf, ws_peer, ws_norm):
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.tabColor = NAVY
    wb.calculation.fullCalcOnLoad = True  # force Excel to compute every formula on open
    return wb


def export_to_bytes(res: ValuationResult) -> bytes:
    buf = io.BytesIO()
    build_workbook(res).save(buf)
    return buf.getvalue()
