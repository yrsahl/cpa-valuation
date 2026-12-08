"""
app.py – Unternehmensbewertung Mittelstand (Streamlit)

Run with:  streamlit run app.py

Current state: data import from Yahoo Finance. Tabs ②–⑥ are placeholders that
describe the next learning steps.
"""

from __future__ import annotations

import html
import re
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data_import as di
from search_component import company_search
from i18n import DEFAULT_LANG, LANGUAGES, fmt_num, t

# ======================================================================================
# Page setup & styling
# ======================================================================================
st.set_page_config(page_title="Unternehmensbewertung Mittelstand", page_icon="📊", layout="wide",
                   initial_sidebar_state="expanded")

NAVY = "#0B1F3A"
SLATE = "#475569"
SLATE_LIGHT = "#94A3B8"
STEEL = "#2F5D8A"
SKY = "#7FA7CF"
GRID = "#E2E8F0"

st.markdown(
    f"""
    <style>
      html, body, [class*="css"] {{ font-variant-numeric: tabular-nums; }}
      .block-container {{ padding-top: 1.6rem; max-width: 1500px; }}
      h1, h2, h3, h4 {{ color: {NAVY}; letter-spacing: -0.01em; }}
      section[data-testid="stSidebar"] {{ background: #F1F4F8; border-right: 1px solid {GRID}; }}
      .app-header {{ background: {NAVY}; color: #fff; padding: 18px 24px; border-radius: 6px; margin-bottom: 14px; }}
      .app-header h1 {{ color: #fff; margin: 0; font-size: 1.55rem; font-weight: 650; }}
      .app-header p {{ color: #CBD5E1; margin: 4px 0 0 0; font-size: 0.88rem; }}
      /* align the remove button label with the heading text without pushing the search field down */
      .st-key-unload_btn {{ margin-top: 3px; margin-bottom: -10px; }}  /* negative bottom: button must not make the row taller */
      /* company card (sidebar) */
      .cc {{ background: #fff; border: 1px solid {GRID}; border-radius: 6px; overflow: hidden; }}
      .cc-head {{ background: {NAVY}; padding: 12px 14px; }}
      .cc-name {{ color: #fff; font-weight: 650; font-size: 1.0rem; line-height: 1.3; }}
      .cc-tags {{ margin-top: 6px; display: flex; gap: 6px; }}
      .cc-tag {{ background: rgba(255,255,255,.14); color: #E2E8F0; font-size: 0.72rem; font-weight: 600;
                 padding: 1px 7px; border-radius: 3px; letter-spacing: .03em; }}
      .cc-body {{ padding: 12px 14px 14px 14px; }}
      .cc-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px 12px; }}
      .cc-fact.wide {{ grid-column: 1 / -1; }}
      .cc-lbl {{ color: {SLATE}; font-size: 0.68rem; text-transform: uppercase; letter-spacing: .05em; }}
      .cc-val {{ color: {NAVY}; font-size: 0.88rem; font-weight: 600; line-height: 1.35; margin-top: 1px; }}
      .cc-sum-lbl {{ color: {SLATE}; font-size: 0.72rem; text-transform: uppercase; letter-spacing: .04em;
                     margin: 14px 0 4px 0; padding-top: 12px; border-top: 1px solid {GRID}; }}
      .cc-sum {{ color: {SLATE}; font-size: 0.8rem; line-height: 1.5; }}
      .section-label {{ color: {SLATE}; font-size: 0.75rem; text-transform: uppercase; letter-spacing: .06em;
                        border-bottom: 1px solid {GRID}; padding-bottom: 4px; margin: 14px 0 8px 0; }}
      .stTabs [data-baseweb="tab"] {{ font-weight: 600; color: {SLATE}; }}
      .stTabs [aria-selected="true"] {{ color: {NAVY}; }}
      /* breathing room between the main tab bar and its content (not for nested tabs) */
      .stMain .stTabs .stTabs [data-testid="stTabPanel"] {{ padding-top: 1rem; }}
      .stMain .stTabs [data-testid="stTabPanel"] {{ padding-top: 2rem; }}
      .note {{ color: {SLATE}; font-size: 0.8rem; }}
      .placeholder {{ border: 1px dashed {SLATE_LIGHT}; border-radius: 6px; padding: 18px 22px; color: {SLATE}; }}
      .placeholder b {{ color: {NAVY}; }}
    </style>
    """,
    unsafe_allow_html=True,
)


def section_label(text: str):
    st.markdown(f'<div class="section-label">{text}</div>', unsafe_allow_html=True)


def placeholder(text: str):
    st.markdown(f'<div class="placeholder"><b>{T("coming_soon")}:</b> {text}</div>', unsafe_allow_html=True)


# ======================================================================================
# Sidebar – language
# ======================================================================================
with st.sidebar:
    lang = st.segmented_control(
        "🌐", options=list(LANGUAGES), format_func=lambda k: LANGUAGES[k],
        default=DEFAULT_LANG, key="lang", label_visibility="collapsed",
    ) or DEFAULT_LANG


def T(key: str, **kwargs) -> str:
    return t(key, lang, **kwargs)


def num(x, decimals: int = 1) -> str:
    return fmt_num(x, lang, decimals)


# ======================================================================================
# Data loading helpers & company search
# ======================================================================================
@st.cache_data(ttl=3600, show_spinner=False)
def cached_fetch(ticker: str) -> di.CompanyData:
    return di.fetch_company(ticker)


def error_text(exc: di.DataImportError) -> str:
    code = str(exc).split(":")[0]
    return T(f"err_{code}") if code in ("empty_ticker", "not_found", "no_statements", "network") else str(exc)


def statement_table(df: pd.DataFrame) -> pd.DataFrame:
    """Curated statement -> display table in millions with translated labels."""
    out = (df / 1e6).rename(index=lambda k: T(k))
    out.index.name = T("line_item")
    out.columns = [str(c) for c in out.columns]
    return out


@st.cache_resource
def company_list() -> list:
    """German companies for the search, sorted by name (filtered in the browser)."""
    df = di.load_company_list()
    df = df.sort_values("name", key=lambda c: c.str.casefold())
    return df[["ticker", "name"]].to_dict("records")


@st.cache_data(ttl=86400, show_spinner=False)
def cached_yahoo_search(query: str) -> list:
    return di.search_yahoo(query)


@st.fragment
def company_search_block():
    """Typing only reruns this fragment (to fetch Yahoo suggestions), not the whole page."""
    ticker = company_search(
        key="company_search", companies=company_list(), yahoo_search=cached_yahoo_search,
        min_chars=di.MIN_SEARCH_CHARS,
        labels={"placeholder": T("search_placeholder"), "direct": T("search_direct", ticker="{ticker}")},
    )
    if ticker:
        st.session_state["ticker_to_load"] = ticker
        st.rerun(scope="app")  # load the company and refresh the whole page


# ======================================================================================
# Sidebar – company picker & loaded company
# ======================================================================================
with st.sidebar:
    h1, h2 = st.columns([3, 2], vertical_alignment="top")
    h1.markdown(f"### {T('company')}")
    if st.session_state.get("company") and h2.button(
            T("unload"), icon=":material/close:", type="tertiary", help=T("unload_help"), width="stretch",
            key="unload_btn"):
        st.session_state.pop("company", None)
        st.session_state.pop("import_error", None)
        st.rerun()
    company_search_block()

    # pop(): load exactly once per button press
    to_load = st.session_state.pop("ticker_to_load", None)
    if to_load:
        try:
            with st.spinner(T("loading")):
                st.session_state["company"] = cached_fetch(to_load)
            st.session_state["import_error"] = None
            st.rerun()  # redraw the sidebar header (unload button) with the new company
        except di.DataImportError as exc:
            st.session_state["import_error"] = error_text(exc)
    if st.session_state.get("import_error"):
        st.error(st.session_state["import_error"])

    company: di.CompanyData | None = st.session_state.get("company")
    if company:
        p = company.profile
        esc = html.escape
        mcap = (T("mcap_value", value=num(p["market_cap"] / 1e6, 0), cur=p.get("trading_currency") or "")
                if p.get("market_cap") else "–")
        # (label, value, full width?)
        facts = [
            (T("sector"), p.get("sector") or "–", False),
            (T("employees"), num(p.get("employees"), 0), False),
            (T("industry"), p.get("industry") or "–", True),
            (T("country"), ", ".join(x for x in (p.get("city"), p.get("country")) if x) or "–", True),
            (T("market_cap"), mcap, True),
        ]
        rows = "".join(f'<div class="cc-fact{" wide" if wide else ""}"><div class="cc-lbl">{esc(l)}</div>'
                       f'<div class="cc-val">{esc(str(v))}</div></div>' for l, v, wide in facts)
        summary = (f'<div class="cc-sum-lbl">{esc(T("summary_note"))}</div>'
                   f'<div class="cc-sum">{esc(p["summary"])}</div>') if p.get("summary") else ""
        st.markdown(
            f'<div class="cc"><div class="cc-head"><div class="cc-name">{esc(p["name"])}</div>'
            f'<div class="cc-tags"><span class="cc-tag">{esc(company.ticker)}</span>'
            f'<span class="cc-tag">{esc(company.currency)}</span></div></div>'
            f'<div class="cc-body"><div class="cc-grid">{rows}</div>{summary}</div></div>',
            unsafe_allow_html=True,
        )
        if p.get("trading_currency") and p.get("financial_currency") and p["trading_currency"] != p["financial_currency"]:
            st.warning(T("currency_warning", trading=p["trading_currency"], financial=p["financial_currency"]))

# ======================================================================================
# Header & tabs
# ======================================================================================
st.markdown(
    f'<div class="app-header"><h1>{T("app_title")}</h1>'
    f'<p>{T("app_subtitle")} · {date.today():%d.%m.%Y}</p></div>',
    unsafe_allow_html=True,
)

tab_import, tab_norm, tab_fc, tab_wacc, tab_dcf, tab_sum = st.tabs(
    [T("tab_import"), T("tab_norm"), T("tab_forecast"), T("tab_wacc"), T("tab_dcf"), T("tab_summary")])


# ======================================================================================
# ① Company data
# ======================================================================================
with tab_import:
    if not company:
        st.info(T("no_company"))

    if company:
        cur = company.currency

        # ---- chart
        inc = company.curated("income")
        if not inc.empty and inc.notna().any().any():
            section_label(T("chart_title", cur=cur))
            years = [str(c) for c in inc.columns]
            fig = go.Figure()
            for key, color in (("revenue", SKY), ("ebitda", STEEL), ("net_income", NAVY)):
                vals = inc.loc[key] / 1e6
                fig.add_bar(x=years, y=vals, name=T(key), marker_color=color,
                            text=[num(v, 0) for v in vals], textposition="outside")
            sep = (".", ",") if lang == "de" else (",", ".")
            fig.update_layout(barmode="group", height=340, template="simple_white", font=dict(color=SLATE),
                              separators=sep[1] + sep[0], margin=dict(l=10, r=10, t=20, b=10),
                              legend=dict(orientation="h", y=1.1, x=1, xanchor="right"),
                              yaxis=dict(gridcolor=GRID, showgrid=True, tickformat=",.0f"))
            st.plotly_chart(fig, width="stretch")

        # ---- statements
        section_label(T("statements"))
        st.caption(T("unit_note", cur=cur))
        sub = st.tabs([T("stmt_income"), T("stmt_balance"), T("stmt_cashflow")])
        for tab, stmt in zip(sub, ("income", "balance", "cashflow")):
            with tab:
                st.dataframe(statement_table(company.curated(stmt)).style.format(num, na_rep="–"),
                             width="stretch")
                raw = company.raw.get(stmt, pd.DataFrame())
                with st.expander(T("raw_data", n=len(raw))):
                    raw_disp = (raw / 1e6).copy()
                    raw_disp.columns = [str(c) for c in raw_disp.columns]
                    st.dataframe(raw_disp.style.format(num, na_rep="–"), width="stretch")

        safe = re.sub(r"[^A-Za-z0-9]+", "_", company.ticker).strip("_")
        st.download_button(
            T("download_excel"),
            data=di.to_excel_bytes(company, {k: T(k) for items in di.STATEMENTS.values() for k, _ in items},
                                   {s: T(f"stmt_{s}") for s in di.STATEMENTS}),
            file_name=f"{safe}_{date.today():%Y%m%d}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

# ======================================================================================
# ②–⑥ Placeholders for the next learning steps
# ======================================================================================
for tab, key in ((tab_norm, "plan_norm"), (tab_fc, "plan_forecast"), (tab_wacc, "plan_wacc"),
                 (tab_dcf, "plan_dcf"), (tab_sum, "plan_summary")):
    with tab:
        placeholder(T(key))
