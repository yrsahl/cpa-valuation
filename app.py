"""
app.py – Mittelstand Corporate Valuation (Streamlit)

Run with:  streamlit run app.py
"""

from __future__ import annotations

import math
import re
from datetime import date

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import excel_exporter
import valuation_engine as ve

# ======================================================================================
# Page setup & styling
# ======================================================================================
st.set_page_config(page_title="Mittelstand Valuation", page_icon="📊", layout="wide",
                   initial_sidebar_state="expanded")

NAVY = "#0B1F3A"
SLATE = "#475569"
SLATE_LIGHT = "#94A3B8"
STEEL = "#2F5D8A"
SKY = "#7FA7CF"
POS = "#2E7D5B"
NEG = "#B4453A"
GRID = "#E2E8F0"

st.markdown(
    f"""
    <style>
      html, body, [class*="css"] {{ font-variant-numeric: tabular-nums; }}
      .block-container {{ padding-top: 1.6rem; max-width: 1500px; }}
      h1, h2, h3, h4 {{ color: {NAVY}; letter-spacing: -0.01em; }}
      section[data-testid="stSidebar"] {{ background: #F1F4F8; border-right: 1px solid {GRID}; }}
      section[data-testid="stSidebar"] h2, section[data-testid="stSidebar"] h3 {{ color: {NAVY}; }}
      .app-header {{ background: {NAVY}; color: #fff; padding: 18px 24px; border-radius: 6px; margin-bottom: 14px; }}
      .app-header h1 {{ color: #fff; margin: 0; font-size: 1.55rem; font-weight: 650; }}
      .app-header p {{ color: #CBD5E1; margin: 4px 0 0 0; font-size: 0.88rem; }}
      .kpi {{ border: 1px solid {GRID}; border-top: 3px solid {NAVY}; border-radius: 4px;
              padding: 10px 14px; background: #fff; }}
      .kpi .lbl {{ color: {SLATE}; font-size: 0.74rem; text-transform: uppercase; letter-spacing: .05em; }}
      .kpi .val {{ color: {NAVY}; font-size: 1.45rem; font-weight: 650; font-variant-numeric: tabular-nums; }}
      .kpi .sub {{ color: {SLATE_LIGHT}; font-size: 0.75rem; }}
      .section-label {{ color: {SLATE}; font-size: 0.75rem; text-transform: uppercase; letter-spacing: .06em;
                        border-bottom: 1px solid {GRID}; padding-bottom: 4px; margin: 10px 0 8px 0; }}
      .stTabs [data-baseweb="tab"] {{ font-weight: 600; color: {SLATE}; }}
      .stTabs [aria-selected="true"] {{ color: {NAVY}; }}
      div[data-testid="stDownloadButton"] button {{ background: {NAVY}; color: #fff; border: 0;
              font-weight: 600; padding: 0.6rem 1.2rem; width: 100%; }}
      div[data-testid="stDownloadButton"] button:hover {{ background: {STEEL}; color: #fff; }}
      .note {{ color: {SLATE}; font-size: 0.8rem; }}
    </style>
    """,
    unsafe_allow_html=True,
)


def eur(x: float, decimals: int = 0) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n.m."
    s = f"{abs(x):,.{decimals}f}"
    return f"({s})" if x < 0 else s


def pct(x: float, d: int = 1) -> str:
    return "n.m." if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{d}f}%"


def mult(x: float) -> str:
    return "n.m." if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.1f}x"


def kpi(col, label: str, value: str, sub: str = ""):
    col.markdown(f'<div class="kpi"><div class="lbl">{label}</div><div class="val">{value}</div>'
                 f'<div class="sub">{sub}</div></div>', unsafe_allow_html=True)


def section_label(text: str):
    st.markdown(f'<div class="section-label">{text}</div>', unsafe_allow_html=True)


# ======================================================================================
# Sidebar – target company & assumptions
# ======================================================================================
D = ve.TargetInputs()
DF = ve.ForecastAssumptions()
DC = ve.CapitalAssumptions()

with st.sidebar:
    st.markdown("## Target Company")
    company = st.text_input("Company Name", D.company_name)

    st.markdown("### Base Year Financials (EUR k)")
    revenue = st.number_input("Revenue", min_value=0.0, value=D.revenue, step=500.0, format="%.0f")
    reported_ebitda = st.number_input("Reported EBITDA", value=D.reported_ebitda, step=100.0, format="%.0f")
    da = st.number_input("D&A", min_value=0.0, value=D.da, step=100.0, format="%.0f")
    capex = st.number_input("Capex", min_value=0.0, value=D.capex, step=100.0, format="%.0f")
    nwc = st.number_input("Net Working Capital (NWC)", value=D.nwc, step=100.0, format="%.0f")
    cash = st.number_input("Cash", min_value=0.0, value=D.cash, step=100.0, format="%.0f")
    debt = st.number_input("Financial Debt", min_value=0.0, value=D.financial_debt, step=100.0, format="%.0f")
    dli = st.number_input("Debt-Like Items (e.g. pension provisions)", min_value=0.0,
                          value=D.debt_like_items, step=100.0, format="%.0f")

    st.markdown("### Valuation Parameters")
    tg = st.number_input("Terminal Growth Rate (%)", value=DF.terminal_growth * 100, step=0.1, format="%.2f") / 100
    tax = st.number_input("German Corporate Tax Rate (%)", min_value=0.0, max_value=60.0,
                          value=DF.tax_rate * 100, step=0.5, format="%.1f",
                          help="Körperschaftsteuer + Solidaritätszuschlag + Gewerbesteuer, ~30% typical") / 100
    mid_year = st.toggle("Mid-year discounting convention", value=False,
                         help="Off = standard end-of-year discounting.")

    st.markdown("### Cost of Capital")
    rf = st.number_input("Risk-Free Rate (%)", value=DC.risk_free_rate * 100, step=0.05, format="%.2f",
                         help="German Bund yield curve, Svensson method (IDW S 1 / Bundesbank).") / 100
    mrp = st.number_input("Market Risk Premium (%)", value=DC.market_risk_premium * 100, step=0.25,
                          format="%.2f", help="IDW/FAUB range: 6.0%–8.0% before personal taxes (5.0%–6.5% after personal taxes).") / 100
    kd = st.number_input("Pre-Tax Cost of Debt (%)", value=DC.pre_tax_cost_of_debt * 100, step=0.1,
                         format="%.2f") / 100
    de = st.number_input("Target Debt-to-Equity Ratio (%)", min_value=0.0, value=DC.target_de_ratio * 100,
                         step=5.0, format="%.1f") / 100

target = ve.TargetInputs(company, revenue, reported_ebitda, da, capex, nwc, cash, debt, dli)
capital = ve.CapitalAssumptions(rf, mrp, kd, de)

# ======================================================================================
# Header & placeholders (filled after the model runs)
# ======================================================================================
st.markdown(
    f'<div class="app-header"><h1>{company or "Target Company"} · Corporate Valuation</h1>'
    f'<p>DCF (FCFF, WACC) · Peer trading multiples · IDW S 1-style cost of capital · EUR k · '
    f'{date.today():%d.%m.%Y}</p></div>',
    unsafe_allow_html=True,
)
kpi_area = st.container()
download_area = st.container()

tab_norm, tab_fc, tab_peer, tab_dcf, tab_val = st.tabs(
    ["① EBITDA Normalization", "② Forecast Assumptions", "③ Peer Group & WACC", "④ DCF Model",
     "⑤ Valuation Summary"])

# ======================================================================================
# ① Normalization
# ======================================================================================
with tab_norm:
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        section_label("Owner & non-recurring adjustments (EUR k, + increases EBITDA)")
        adj_input = st.data_editor(
            ve.DEFAULT_ADJUSTMENTS, num_rows="dynamic", width="stretch", key="adjustments",
            column_config={
                "Adjustment": st.column_config.TextColumn("Adjustment", width="large", required=False),
                "Amount (EUR k)": st.column_config.NumberColumn("Amount (EUR k)", format="%,.0f", step=10.0),
            },
        )
    norm_ebitda, adj_clean = ve.normalize_ebitda(reported_ebitda, adj_input)
    with c2:
        section_label("Normalized EBITDA")
        rows = [("Reported EBITDA", reported_ebitda)] + \
               [(f"  {a}", v) for a, v in zip(adj_clean["Adjustment"], adj_clean["Amount (EUR k)"])] + \
               [("Total adjustments", adj_clean["Amount (EUR k)"].sum()), ("Normalized EBITDA", norm_ebitda)]
        st.dataframe(pd.DataFrame({"Item": [r[0] for r in rows], "EUR k": [eur(r[1]) for r in rows]}),
                     hide_index=True, width="stretch")
        m1, m2 = st.columns(2)
        m1.metric("Normalized margin", pct(norm_ebitda / revenue if revenue else float("nan")))
        m2.metric("Uplift vs. reported", pct(norm_ebitda / reported_ebitda - 1 if reported_ebitda else float("nan")))

# ======================================================================================
# ② Forecast assumptions
# ======================================================================================
with tab_fc:
    section_label("Forecast drivers – Years 1–5 (in %)")
    years = [f"Year {i}" for i in range(1, ve.N_YEARS + 1)]
    fc_default = pd.DataFrame(
        [np.array(DF.revenue_growth) * 100, np.array(DF.ebitda_margin) * 100, np.array(DF.da_pct) * 100,
         np.array(DF.capex_pct) * 100, np.array(DF.nwc_pct) * 100],
        index=["Revenue Growth %", "EBITDA Margin %", "D&A % of Revenue", "Capex % of Revenue", "NWC % of Revenue"],
        columns=years,
    )
    fc_input = st.data_editor(
        fc_default, width="stretch", key="forecast",
        column_config={y: st.column_config.NumberColumn(y, format="%.1f%%", step=0.1) for y in years},
    )
    fc = fc_input.apply(pd.to_numeric, errors="coerce").fillna(0.0) / 100
    base_margin = norm_ebitda / revenue if revenue else 0
    st.markdown(f'<p class="note">Reference: base-year normalized EBITDA margin {pct(base_margin)}, '
                f'D&A {pct(da / revenue if revenue else 0)}, Capex {pct(capex / revenue if revenue else 0)}, '
                f'NWC {pct(nwc / revenue if revenue else 0)} of revenue.</p>', unsafe_allow_html=True)

forecast = ve.ForecastAssumptions(
    revenue_growth=fc.iloc[0].tolist(), ebitda_margin=fc.iloc[1].tolist(), da_pct=fc.iloc[2].tolist(),
    capex_pct=fc.iloc[3].tolist(), nwc_pct=fc.iloc[4].tolist(), terminal_growth=tg, tax_rate=tax,
    mid_year=mid_year,
)

# ======================================================================================
# ③ Peer group
# ======================================================================================


@st.cache_data(ttl=3600, show_spinner=False)
def cached_peers(tickers: tuple, use_live: bool) -> pd.DataFrame:
    return ve.fetch_peer_data(list(tickers), use_live=use_live)


with tab_peer:
    c1, c2, c3 = st.columns([4, 1.3, 1])
    tickers_raw = c1.text_input("Peer tickers (Yahoo Finance, comma-separated)", ve.DEFAULT_TICKERS)
    use_live = c2.toggle("Live Yahoo Finance data", value=True,
                         help="Off = use cached fallback data only (offline mode).")
    c3.write("")
    if c3.button("↻ Refresh", width="stretch"):
        cached_peers.clear()
    tickers = tuple(ve.parse_tickers(tickers_raw))
    if not tickers:
        st.error("Enter at least one peer ticker.")
        st.stop()

    with st.spinner("Fetching peer data from Yahoo Finance…" if use_live else "Loading fallback data…"):
        peer_raw = cached_peers(tickers, use_live)

    n_live = peer_raw["Source"].str.startswith("Live").sum()
    n_fb = (peer_raw["Source"] == "Fallback (cached)").sum()
    n_na = (peer_raw["Source"] == "Unavailable").sum()
    if use_live and n_live == 0:
        st.warning("Yahoo Finance could not be reached or rate-limited the request – cached fallback data "
                   "is used for known tickers. Values are illustrative; override them below if needed.")
    elif n_fb or n_na:
        st.info(f"{n_live} peer(s) live, {n_fb} from cached fallback, {n_na} unavailable.")
    if n_na:
        st.caption("Unavailable tickers: " + ", ".join(peer_raw.loc[peer_raw["Source"] == "Unavailable", "Ticker"])
                   + " – enter their figures manually in the table or remove them.")

    section_label("Peer inputs (EUR m) – editable overrides")
    edit_cols = ["Ticker", "Name", "Market Cap", "Total Debt", "Cash", "EBITDA", "EBIT", "Levered Beta", "Source"]
    peer_key = "peers_" + re.sub(r"\W", "_", "_".join(tickers)) + ("_live" if use_live else "_fb")
    peer_edit = st.data_editor(
        peer_raw[edit_cols], width="stretch", hide_index=True, key=peer_key,
        disabled=["Ticker", "Source"],
        column_config={
            **{c: st.column_config.NumberColumn(c, format="%,.0f") for c in
               ["Market Cap", "Total Debt", "Cash", "EBITDA", "EBIT"]},
            "Levered Beta": st.column_config.NumberColumn("Levered Beta", format="%.2f", step=0.01),
            "Source": st.column_config.TextColumn("Source", width="medium"),
        },
    )

# ======================================================================================
# Run model
# ======================================================================================
try:
    res = ve.run_valuation(target, adj_input, forecast, capital, peer_edit)
except ValueError as exc:
    st.error(f"Model cannot be computed: {exc}")
    st.stop()

w = res.wacc
dcf = res.dcf
equity = res.bridge["Implied Equity Value"]

with tab_peer:
    section_label("Peer valuation metrics")
    show = res.peers[["Ticker", "Name", "Net Debt", "Enterprise Value", "EV/EBITDA", "EV/EBIT", "D/E Ratio",
                      "Levered Beta", "Unlevered Beta"]].copy()
    med_row = {"Ticker": "Median", "Name": "", "Net Debt": np.nan, "Enterprise Value": np.nan,
               "EV/EBITDA": res.medians["ev_ebitda"], "EV/EBIT": res.medians["ev_ebit"],
               "D/E Ratio": float(np.nanmedian(res.peers["D/E Ratio"])) if res.peers["D/E Ratio"].notna().any() else np.nan,
               "Levered Beta": float(np.nanmedian(res.peers["Levered Beta"])) if res.peers["Levered Beta"].notna().any() else np.nan,
               "Unlevered Beta": res.medians["unlevered_beta"]}
    show = pd.concat([show, pd.DataFrame([med_row])], ignore_index=True)
    st.dataframe(
        show.style.format({"Net Debt": eur, "Enterprise Value": eur, "EV/EBITDA": mult, "EV/EBIT": mult,
                           "D/E Ratio": pct, "Levered Beta": "{:.2f}", "Unlevered Beta": "{:.2f}"}, na_rep="")
        .apply(lambda r: ["font-weight: 700; background-color: #EEF2F7" if r["Ticker"] == "Median" else ""
                          for _ in r], axis=1),
        hide_index=True, width="stretch",
    )
    st.markdown('<p class="note">Unlevered beta (Hamada): β<sub>U</sub> = β<sub>L</sub> / (1 + (1 − t) × Net Debt / '
                'Market Cap), with net debt floored at zero for net-cash peers. Multiples with non-positive '
                'EBITDA/EBIT are shown as n.m. and excluded from medians.</p>', unsafe_allow_html=True)

    section_label("Cost of capital build-up")
    c1, c2 = st.columns([1, 1], gap="large")
    wacc_tbl = pd.DataFrame({
        "Component": ["Risk-free rate", "Market risk premium", "Peer median unlevered beta",
                      "Target D/E", "Relevered beta", "Cost of equity (CAPM)", "Pre-tax cost of debt",
                      "Tax rate", "After-tax cost of debt", "Equity weight E/V", "Debt weight D/V", "WACC"],
        "Value": [pct(rf, 2), pct(mrp, 2), f"{w.unlevered_beta:.2f}", pct(de), f"{w.relevered_beta:.2f}",
                  pct(w.cost_of_equity, 2), pct(kd, 2), pct(tax), pct(w.after_tax_cost_of_debt, 2),
                  pct(w.weight_equity), pct(w.weight_debt), pct(w.wacc, 2)],
    })
    c1.dataframe(wacc_tbl, hide_index=True, width="stretch", height=458)
    with c2:
        fig = go.Figure(go.Bar(
            x=["Risk-free", "Equity risk premium", "Cost of equity"],
            y=[rf * 100, w.relevered_beta * mrp * 100, w.cost_of_equity * 100],
            marker_color=[SLATE_LIGHT, STEEL, NAVY],
            text=[pct(rf, 2), pct(w.relevered_beta * mrp, 2), pct(w.cost_of_equity, 2)], textposition="outside",
        ))
        fig.add_hline(y=w.wacc * 100, line_dash="dot", line_color=NEG,
                      annotation_text=f"WACC {pct(w.wacc, 2)}", annotation_position="top left")
        fig.update_layout(title="CAPM build-up (%)", height=420, template="simple_white",
                          margin=dict(l=10, r=10, t=50, b=10), yaxis_title="%", showlegend=False,
                          yaxis=dict(gridcolor=GRID, showgrid=True), font=dict(color=SLATE))
        st.plotly_chart(fig, width="stretch")

# ======================================================================================
# ④ DCF
# ======================================================================================
PCT_ROWS = {"Revenue Growth %", "EBITDA Margin %"}
with tab_dcf:
    section_label(f"Free cash flow projection (EUR k) · {'mid-year' if mid_year else 'end-of-year'} convention")
    proj = dcf.projection.copy()
    proj.loc["Discount Factor"] = [np.nan] + dcf.discount_factors
    proj.loc["PV of FCFF"] = [np.nan] + dcf.pv_fcff
    disp = proj.copy().astype(object)
    for idx in disp.index:
        for col in disp.columns:
            v = proj.loc[idx, col]
            if pd.isna(v):
                disp.loc[idx, col] = ""
            elif idx in PCT_ROWS:
                disp.loc[idx, col] = pct(v)
            elif idx == "Discount Factor":
                disp.loc[idx, col] = f"{v:.4f}"
            else:
                disp.loc[idx, col] = eur(v)
    disp = disp.rename(index={"Free Cash Flow to Firm (FCFF)": "Free Cash Flow (FCFF)"})
    bold = {"Revenue", "EBITDA", "EBIT", "NOPAT", "Free Cash Flow (FCFF)", "PV of FCFF"}
    st.dataframe(
        disp.style.apply(lambda r: ["font-weight: 700; background-color: #EEF2F7" if r.name in
                                    ("Free Cash Flow (FCFF)",) else
                                    ("font-weight: 650" if r.name in bold else "") for _ in r], axis=1),
        width="stretch", height=560,
    )

    c1, c2 = st.columns([1, 1.4], gap="large")
    with c1:
        section_label("DCF valuation")
        dcf_tbl = pd.DataFrame({"Item": [
            "Sum of PV of FCFF (Years 1–5)", "Terminal value (Gordon growth)", "PV of terminal value",
            "Enterprise Value (DCF)", "Terminal value share of EV", "Implied EV / normalized EBITDA"],
            "Value": [eur(dcf.sum_pv_fcff), eur(dcf.terminal_value), eur(dcf.pv_terminal_value),
                      eur(dcf.enterprise_value), pct(dcf.tv_share), mult(dcf.enterprise_value / norm_ebitda
                                                                          if norm_ebitda else float("nan"))]})
        st.dataframe(dcf_tbl, hide_index=True, width="stretch")
    with c2:
        fy = [f"Y{i}" for i in range(1, ve.N_YEARS + 1)]
        fcf = dcf.projection.loc["Free Cash Flow to Firm (FCFF)"].iloc[1:].astype(float).tolist()
        fig = go.Figure()
        fig.add_bar(x=fy, y=fcf, name="FCFF", marker_color=SKY)
        fig.add_bar(x=fy, y=dcf.pv_fcff, name="PV of FCFF", marker_color=NAVY)
        fig.update_layout(barmode="group", height=300, template="simple_white", title="FCFF vs. present value (EUR k)",
                          margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=1.12, x=1, xanchor="right"),
                          yaxis=dict(gridcolor=GRID, showgrid=True, tickformat=",.0f"), font=dict(color=SLATE))
        st.plotly_chart(fig, width="stretch")

    section_label("Sensitivity – implied equity value (EUR k): WACC × terminal growth")
    sens = ve.wacc_tg_sensitivity(dcf.projection, w.wacc, forecast, target)
    base_r, base_c = sens.index[len(sens.index) // 2], sens.columns[len(sens.columns) // 2]
    st.dataframe(
        sens.style.format(eur, na_rep="n.m.").apply(
            lambda col: [f"font-weight: 700; background-color: {NAVY}; color: #fff"
                         if (i == base_r and col.name == base_c) else
                         ("background-color: #EEF2F7" if (i == base_r or col.name == base_c) else "")
                         for i in col.index], axis=0),
        width="stretch")

# ======================================================================================
# ⑤ Valuation summary – football field & waterfall
# ======================================================================================
ff = res.football.copy()
with tab_val:
    c1, c2 = st.columns([1.35, 1], gap="large")
    with c1:
        section_label("Football field – implied equity value (EUR k)")
        ffp = ff.dropna(subset=["Low", "High"]).iloc[::-1]
        colors = [NAVY if m.startswith("DCF") else STEEL if "EBITDA" in m else SKY for m in ffp["Method"]]
        fig = go.Figure()
        fig.add_bar(y=ffp["Method"], x=ffp["High"] - ffp["Low"], base=ffp["Low"], orientation="h",
                    marker_color=colors, width=0.5, name="Range",
                    customdata=np.stack([ffp["Low"], ffp["High"]], axis=1),
                    hovertemplate="%{y}<br>Low: %{customdata[0]:,.0f}<br>High: %{customdata[1]:,.0f}<extra></extra>",
                    text=[f"{eur(l)} – {eur(h)}" for l, h in zip(ffp["Low"], ffp["High"])],
                    textposition="outside", textfont=dict(color=SLATE, size=11), cliponaxis=False)
        fig.add_scatter(y=ffp["Method"], x=ffp["Mid"], mode="markers", name="Mid-point",
                        marker=dict(symbol="line-ns", size=26, line=dict(width=3, color="#FFFFFF")),
                        hovertemplate="Mid: %{x:,.0f}<extra></extra>")
        fig.add_vline(x=equity, line_dash="dot", line_color=NEG,
                      annotation_text=f"DCF equity {eur(equity)}", annotation_position="top")
        xmax = float(ffp["High"].max()) if len(ffp) else 1
        xmin = float(ffp["Low"].min()) if len(ffp) else 0
        pad = (xmax - xmin) * 0.45 if xmax > xmin else abs(xmax) * 0.3 + 1
        fig.update_layout(height=380, template="simple_white", showlegend=False,
                          margin=dict(l=10, r=60, t=40, b=10), font=dict(color=SLATE),
                          xaxis=dict(range=[min(0, xmin - pad * 0.3), xmax + pad], tickformat=",.0f",
                                     gridcolor=GRID, showgrid=True, title="EUR k"))
        st.plotly_chart(fig, width="stretch")

    with c2:
        section_label("Enterprise value → equity value bridge (EUR k)")
        labels = ["Enterprise<br>Value", "+ Cash", "– Financial<br>Debt", "– Debt-Like<br>Items", "Implied<br>Equity Value"]
        vals = list(res.bridge.values())
        fig = go.Figure(go.Waterfall(
            orientation="v", measure=["absolute", "relative", "relative", "relative", "total"],
            x=labels, y=vals[:-1] + [0], text=[eur(v) for v in vals], textposition="outside",
            connector=dict(line=dict(color=SLATE_LIGHT, width=1, dash="dot")),
            increasing=dict(marker=dict(color=POS)), decreasing=dict(marker=dict(color=NEG)),
            totals=dict(marker=dict(color=NAVY)),
        ))
        fig.update_layout(height=380, template="simple_white", showlegend=False, font=dict(color=SLATE),
                          margin=dict(l=10, r=10, t=40, b=10), xaxis=dict(tickangle=0),
                          yaxis=dict(tickformat=",.0f", gridcolor=GRID, showgrid=True,
                                     range=[0, max(vals[0], vals[-1]) * 1.15]))
        st.plotly_chart(fig, width="stretch")

    section_label("Valuation range by method (EUR k)")
    tbl = ff.copy()
    tbl.insert(1, "EV Mid", [dcf.enterprise_value] + [m["mid"] for m in res.multiples.values()])
    st.dataframe(
        tbl.rename(columns={"Low": "Equity Low", "Mid": "Equity Mid", "High": "Equity High"})
        .style.format({"EV Mid": eur, "Equity Low": eur, "Equity Mid": eur, "Equity High": eur}, na_rep="n.m."),
        hide_index=True, width="stretch",
    )

# ======================================================================================
# KPI row & Excel download (top of page)
# ======================================================================================
with kpi_area:
    k = st.columns(5)
    kpi(k[0], "Normalized EBITDA", f"€{eur(norm_ebitda)}k", f"Reported €{eur(reported_ebitda)}k")
    kpi(k[1], "WACC", pct(w.wacc, 2), f"β relevered {w.relevered_beta:.2f} · Kₑ {pct(w.cost_of_equity, 2)}")
    kpi(k[2], "Enterprise Value (DCF)", f"€{eur(dcf.enterprise_value)}k",
        f"{mult(dcf.enterprise_value / norm_ebitda if norm_ebitda else float('nan'))} normalized EBITDA")
    kpi(k[3], "Implied Equity Value (DCF)", f"€{eur(equity)}k", f"TV share {pct(dcf.tv_share)}")
    valid = ff.dropna(subset=["Low", "High"])
    rng = (f"€{valid['Low'].min() / 1000:,.1f}–{valid['High'].max() / 1000:,.1f}m" if len(valid) else "n.m.")
    kpi(k[4], "Equity Range (all methods)", rng,
        f"EV/EBITDA {mult(res.medians['ev_ebitda'])} · EV/EBIT {mult(res.medians['ev_ebit'])}")

with download_area:
    st.write("")
    d1, d2 = st.columns([1.3, 3])
    xlsx = excel_exporter.export_to_bytes(res)
    safe = re.sub(r"[^A-Za-z0-9]+", "_", company).strip("_") or "Valuation"
    d1.download_button("⬇  Download Excel Valuation Model (.xlsx)", data=xlsx,
                       file_name=f"{safe}_Valuation_{date.today():%Y%m%d}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       width="stretch")
    d2.markdown('<p class="note" style="margin-top:8px">4-sheet, fully formula-driven model: Executive Summary · '
                'DCF &amp; FCF Model · Peer Group &amp; WACC · Normalization. Blue = inputs, black = formulas, '
                'green = cross-sheet links.</p>', unsafe_allow_html=True)
