"""
data_import.py
--------------
Loads company data (profile + annual financial statements) from Yahoo Finance and
condenses the raw statements into a short, curated set of line items.

No Streamlit code in here, so this module can be tested and reused on its own.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

# --------------------------------------------------------------------------------------
# Curated line items
# --------------------------------------------------------------------------------------
# Each entry: (key, [Yahoo row labels to try, in order of preference]).
# Yahoo is inconsistent between companies (e.g. Krones reports "Operating Revenue"
# instead of "Total Revenue"), so every item has fallbacks. The key is translated
# into a display label in i18n.py.

INCOME_ITEMS: List[Tuple[str, List[str]]] = [
    ("revenue", ["Total Revenue", "Operating Revenue"]),
    ("cost_of_revenue", ["Cost Of Revenue", "Reconciled Cost Of Revenue"]),
    ("gross_profit", ["Gross Profit"]),
    ("ebitda", ["EBITDA", "Normalized EBITDA"]),
    ("depreciation", ["Depreciation And Amortization In Income Statement", "Reconciled Depreciation"]),
    ("ebit", ["EBIT", "Operating Income"]),
    ("interest_expense", ["Interest Expense", "Interest Expense Non Operating"]),
    ("pretax_income", ["Pretax Income"]),
    ("tax", ["Tax Provision"]),
    ("net_income", ["Net Income", "Net Income Common Stockholders"]),
]

BALANCE_ITEMS: List[Tuple[str, List[str]]] = [
    ("intangibles", ["Goodwill And Other Intangible Assets"]),
    ("ppe", ["Net PPE"]),
    ("inventory", ["Inventory"]),
    ("receivables", ["Accounts Receivable", "Receivables"]),
    ("cash", ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"]),
    ("total_assets", ["Total Assets"]),
    ("equity", ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"]),
    ("pensions", ["Non Current Pension And Other Postretirement Benefit Plans",
                  "Pensionand Other Post Retirement Benefit Plans Current"]),
    ("total_debt", ["Total Debt"]),
    ("payables", ["Accounts Payable", "Payables"]),
    ("working_capital", ["Working Capital"]),
]

CASHFLOW_ITEMS: List[Tuple[str, List[str]]] = [
    ("operating_cf", ["Operating Cash Flow"]),
    ("cf_depreciation", ["Depreciation And Amortization", "Depreciation"]),
    ("change_wc", ["Change In Working Capital"]),
    ("capex", ["Capital Expenditure", "Purchase Of PPE"]),
    ("investing_cf", ["Investing Cash Flow"]),
    ("dividends", ["Cash Dividends Paid"]),
    ("financing_cf", ["Financing Cash Flow"]),
    ("free_cf", ["Free Cash Flow"]),
]

STATEMENTS = {
    "income": INCOME_ITEMS,
    "balance": BALANCE_ITEMS,
    "cashflow": CASHFLOW_ITEMS,
}


# --------------------------------------------------------------------------------------
# Data container
# --------------------------------------------------------------------------------------


@dataclass
class CompanyData:
    ticker: str
    profile: Dict[str, Optional[object]]
    # Raw Yahoo statements: rows = Yahoo labels, columns = fiscal year (int), values in reporting currency
    raw: Dict[str, pd.DataFrame] = field(default_factory=dict)

    def curated(self, statement: str) -> pd.DataFrame:
        """Curated statement: rows = item keys, columns = fiscal years (oldest -> newest)."""
        return curate_statement(self.raw.get(statement), STATEMENTS[statement])

    @property
    def currency(self) -> str:
        return str(self.profile.get("financial_currency") or "EUR")


# --------------------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------------------


def normalize_ticker(raw: str) -> str:
    return (raw or "").strip().upper()


def clean_statement(df: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Drop empty years, label columns by fiscal year, sort oldest -> newest."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame()
    out = df.apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all")
    out.columns = [pd.Timestamp(c).year for c in out.columns]
    out = out.loc[:, ~pd.Index(out.columns).duplicated()]  # keep first if two dates share a year
    return out[sorted(out.columns)]


def curate_statement(raw: Optional[pd.DataFrame], items: List[Tuple[str, List[str]]]) -> pd.DataFrame:
    """Pick one Yahoo row per item (first label that exists and has data). Missing items -> NaN row."""
    if raw is None or raw.empty:
        return pd.DataFrame(index=[k for k, _ in items], dtype=float)
    rows = {}
    for key, labels in items:
        row = None
        for label in labels:
            if label in raw.index and raw.loc[label].notna().any():
                row = raw.loc[label]
                break
        rows[key] = row if row is not None else pd.Series(float("nan"), index=raw.columns)
    return pd.DataFrame(rows).T.astype(float)


# --------------------------------------------------------------------------------------
# Yahoo Finance
# --------------------------------------------------------------------------------------


class DataImportError(Exception):
    """Raised when no usable data could be retrieved for a ticker."""


def fetch_company(ticker: str) -> CompanyData:
    """Load profile and annual statements for one ticker from Yahoo Finance."""
    import yfinance as yf  # lazy import: tests and offline code don't need it

    ticker = normalize_ticker(ticker)
    if not ticker:
        raise DataImportError("empty_ticker")

    try:
        tk = yf.Ticker(ticker)
        info = tk.info or {}
    except Exception as exc:  # network error, rate limit, ...
        raise DataImportError(f"network: {exc}") from exc

    if not info or (info.get("longName") is None and info.get("shortName") is None):
        raise DataImportError("not_found")

    raw = {}
    for key, attr in (("income", "income_stmt"), ("balance", "balance_sheet"), ("cashflow", "cashflow")):
        try:
            raw[key] = clean_statement(getattr(tk, attr))
        except Exception:
            raw[key] = pd.DataFrame()

    if all(df.empty for df in raw.values()):
        raise DataImportError("no_statements")

    profile = {
        "name": info.get("longName") or info.get("shortName") or ticker,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "country": info.get("country"),
        "city": info.get("city"),
        "employees": info.get("fullTimeEmployees"),
        "website": info.get("website"),
        "summary": info.get("longBusinessSummary"),
        "financial_currency": info.get("financialCurrency") or info.get("currency"),
        "trading_currency": info.get("currency"),
        "market_cap": info.get("marketCap"),
        "shares": info.get("sharesOutstanding"),
        "price": info.get("currentPrice") or info.get("regularMarketPrice"),
    }
    return CompanyData(ticker=ticker, profile=profile, raw=raw)


# --------------------------------------------------------------------------------------
# Company search (autocomplete)
# --------------------------------------------------------------------------------------

COMPANY_LIST_PATH = Path(__file__).parent / "data" / "german_equities.csv"
MIN_SEARCH_CHARS = 2


def _fold(s: str) -> str:
    """Case- and accent-insensitive form: 'Dürr' -> 'durr'."""
    s = unicodedata.normalize("NFKD", str(s).casefold())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def load_company_list(path: Path = COMPANY_LIST_PATH) -> pd.DataFrame:
    """Local list of German listed companies (columns: ticker, name)."""
    return pd.read_csv(path, dtype=str)


def search_local(query: str, companies: pd.DataFrame) -> List[Dict[str, str]]:
    """All companies whose ticker or name starts with the query, sorted by name."""
    q = _fold(query.strip())
    if len(q) < MIN_SEARCH_CHARS:
        return []
    mask = companies["ticker"].map(_fold).str.startswith(q) | companies["name"].map(_fold).str.startswith(q)
    hits = companies[mask].sort_values("name", key=lambda s: s.map(_fold))
    return [{"ticker": r.ticker, "name": r.name, "exchange": "XETRA", "source": "local"}
            for r in hits.itertuples(index=False)]


def search_yahoo(query: str, max_results: int = 10) -> List[Dict[str, str]]:
    """Yahoo Finance search, shares only. Returns [] on any error (offline, rate limit)."""
    import yfinance as yf

    try:
        quotes = yf.Search(query, max_results=max_results, news_count=0, lists_count=0,
                           raise_errors=False).quotes
    except Exception:
        return []
    out = []
    for q in quotes or []:
        if q.get("quoteType") != "EQUITY" or not q.get("symbol"):
            continue
        name = " ".join(str(q.get("longname") or q.get("shortname") or q["symbol"]).split())
        out.append({"ticker": q["symbol"], "name": name, "exchange": q.get("exchDisp") or q.get("exchange") or "",
                    "source": "yahoo"})
    return out


def search_companies(query: str, companies: pd.DataFrame,
                     yahoo_search: Optional[Callable[[str], List[Dict[str, str]]]] = search_yahoo
                     ) -> List[Dict[str, str]]:
    """Local prefix matches first, then additional Yahoo results (no duplicates)."""
    if len(query.strip()) < MIN_SEARCH_CHARS:
        return []
    results = search_local(query, companies)
    seen = {r["ticker"] for r in results}
    if yahoo_search is not None:
        for r in yahoo_search(query.strip()):
            if r["ticker"] not in seen:
                seen.add(r["ticker"])
                results.append(r)
    return results


def to_excel_bytes(company: CompanyData, labels: Dict[str, str], sheet_names: Dict[str, str]) -> bytes:
    """Curated statements as a plain Excel file (values in reporting currency, one sheet per statement)."""
    import io

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for stmt in STATEMENTS:
            df = company.curated(stmt).rename(index=labels)
            df.to_excel(xw, sheet_name=sheet_names[stmt][:31])
    return buf.getvalue()
