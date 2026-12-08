"""
valuation_engine.py
-------------------
Pure-Python valuation engine for German Mittelstand companies.

Contains:
  * EBITDA normalization
  * Peer-group data retrieval (yfinance) with cached fallback data
  * Peer metrics (EV, EV/EBITDA, EV/EBIT, D/E, Hamada unlevered beta)
  * Beta relevering, CAPM cost of equity and WACC
  * 5-year FCFF projection and DCF (end-of-year or mid-year convention)
  * Multiples valuation with +/-10% sensitivity
  * Equity value bridge and football-field ranges

All target-company figures are in EUR thousands (EUR k). Peer figures are held
in EUR millions; only ratios (multiples, D/E, betas) cross between the two.
"""

from __future__ import annotations

import concurrent.futures
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

N_YEARS = 5

# --------------------------------------------------------------------------------------
# Input containers
# --------------------------------------------------------------------------------------


@dataclass
class TargetInputs:
    company_name: str = "Mittelstand Maschinenbau GmbH"
    revenue: float = 85_000.0
    reported_ebitda: float = 10_200.0
    da: float = 3_000.0
    capex: float = 3_400.0
    nwc: float = 15_300.0
    cash: float = 6_500.0
    financial_debt: float = 14_000.0
    debt_like_items: float = 4_200.0


@dataclass
class ForecastAssumptions:
    revenue_growth: List[float] = field(default_factory=lambda: [0.050, 0.045, 0.040, 0.035, 0.030])
    ebitda_margin: List[float] = field(default_factory=lambda: [0.130, 0.135, 0.140, 0.140, 0.145])
    da_pct: List[float] = field(default_factory=lambda: [0.035, 0.035, 0.035, 0.035, 0.035])
    capex_pct: List[float] = field(default_factory=lambda: [0.040, 0.040, 0.040, 0.038, 0.038])
    nwc_pct: List[float] = field(default_factory=lambda: [0.180, 0.180, 0.178, 0.176, 0.175])
    terminal_growth: float = 0.015
    tax_rate: float = 0.30
    mid_year: bool = False

    def validate(self) -> None:
        for name in ("revenue_growth", "ebitda_margin", "da_pct", "capex_pct", "nwc_pct"):
            if len(getattr(self, name)) != N_YEARS:
                raise ValueError(f"{name} must contain exactly {N_YEARS} values")


@dataclass
class CapitalAssumptions:
    risk_free_rate: float = 0.025
    market_risk_premium: float = 0.070
    pre_tax_cost_of_debt: float = 0.045
    target_de_ratio: float = 0.30


DEFAULT_ADJUSTMENTS = pd.DataFrame(
    {
        "Adjustment": [
            "Excess Managing Director Salary",
            "One-off Legal Costs",
            "Below-market Rent (Shareholder Property)",
        ],
        "Amount (EUR k)": [350.0, 280.0, -120.0],
    }
)

DEFAULT_TICKERS = "RAA.DE, JUN3.DE, KGX.DE, DUE.DE, KRN.DE"

# --------------------------------------------------------------------------------------
# 1. EBITDA normalization
# --------------------------------------------------------------------------------------


def clean_adjustments(adjustments: pd.DataFrame) -> pd.DataFrame:
    """Drop empty rows and coerce amounts to float."""
    if adjustments is None or adjustments.empty:
        return pd.DataFrame({"Adjustment": [], "Amount (EUR k)": []})
    df = adjustments.copy()
    df["Adjustment"] = df["Adjustment"].fillna("").astype(str).str.strip()
    df["Amount (EUR k)"] = pd.to_numeric(df["Amount (EUR k)"], errors="coerce").fillna(0.0)
    df = df[(df["Adjustment"] != "") | (df["Amount (EUR k)"] != 0)]
    df.loc[df["Adjustment"] == "", "Adjustment"] = "Unlabelled adjustment"
    return df.reset_index(drop=True)


def normalize_ebitda(reported_ebitda: float, adjustments: pd.DataFrame) -> Tuple[float, pd.DataFrame]:
    df = clean_adjustments(adjustments)
    return float(reported_ebitda + df["Amount (EUR k)"].sum()), df


# --------------------------------------------------------------------------------------
# 2. Peer group data (yfinance + fallback)
# --------------------------------------------------------------------------------------

# Illustrative fallback data in EUR m (approximate, rounded; EBITDA excludes lease-fleet
# financing effects so multiples are comparable). Not a substitute for live data.
# Used when Yahoo Finance rate-limits, times out, or the machine is offline.
FALLBACK_PEER_DATA: Dict[str, Dict[str, float]] = {
    "RAA.DE": {"name": "Rational AG", "market_cap": 7_500.0, "total_debt": 15.0, "cash": 350.0,
               "ebitda": 330.0, "ebit": 300.0, "beta": 0.85},
    "JUN3.DE": {"name": "Jungheinrich AG", "market_cap": 3_300.0, "total_debt": 1_600.0, "cash": 500.0,
                "ebitda": 600.0, "ebit": 390.0, "beta": 1.10},
    "KGX.DE": {"name": "KION Group AG", "market_cap": 4_800.0, "total_debt": 5_900.0, "cash": 750.0,
               "ebitda": 1_300.0, "ebit": 780.0, "beta": 1.45},
    "DUE.DE": {"name": "Duerr AG", "market_cap": 1_700.0, "total_debt": 1_000.0, "cash": 600.0,
               "ebitda": 300.0, "ebit": 190.0, "beta": 1.25},
    "KRN.DE": {"name": "Krones AG", "market_cap": 4_600.0, "total_debt": 100.0, "cash": 450.0,
               "ebitda": 640.0, "ebit": 430.0, "beta": 0.95},
}

PEER_FIELDS = ["market_cap", "total_debt", "cash", "ebitda", "ebit", "beta"]


def parse_tickers(raw: str) -> List[str]:
    seen, out = set(), []
    for t in (raw or "").replace(";", ",").split(","):
        t = t.strip().upper()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _first_valid(*values) -> Optional[float]:
    for v in values:
        try:
            if v is None:
                continue
            f = float(v)
            if not math.isnan(f):
                return f
        except (TypeError, ValueError):
            continue
    return None


def _statement_value(stmt: Optional[pd.DataFrame], labels: List[str]) -> Optional[float]:
    if stmt is None or not isinstance(stmt, pd.DataFrame) or stmt.empty:
        return None
    for label in labels:
        if label in stmt.index:
            row = stmt.loc[label].dropna()
            if not row.empty:
                return float(row.iloc[0])
    return None


def _fetch_single_ticker(ticker: str) -> Dict[str, Optional[float]]:
    """Fetch one ticker from Yahoo Finance. Values returned in EUR m (raw / 1e6)."""
    import yfinance as yf  # imported lazily so the engine works without network libs

    tk = yf.Ticker(ticker)
    info = tk.info or {}
    if not info or (info.get("marketCap") is None and info.get("regularMarketPrice") is None):
        raise RuntimeError(f"No data returned for {ticker}")

    income = None
    try:
        income = tk.income_stmt
    except Exception:
        income = None
    balance = None
    try:
        balance = tk.balance_sheet
    except Exception:
        balance = None

    ebit = _first_valid(
        _statement_value(income, ["EBIT", "Operating Income", "Total Operating Income As Reported"])
    )
    ebitda = _first_valid(info.get("ebitda"), _statement_value(income, ["EBITDA", "Normalized EBITDA"]))
    total_debt = _first_valid(info.get("totalDebt"), _statement_value(balance, ["Total Debt"]))
    cash = _first_valid(
        info.get("totalCash"),
        _statement_value(balance, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"]),
    )

    def m(v):
        return None if v is None else v / 1e6

    return {
        "name": info.get("shortName") or info.get("longName") or ticker,
        "currency": info.get("financialCurrency") or info.get("currency") or "EUR",
        "market_cap": m(_first_valid(info.get("marketCap"))),
        "total_debt": m(total_debt),
        "cash": m(cash),
        "ebitda": m(ebitda),
        "ebit": m(ebit),
        "beta": _first_valid(info.get("beta")),
    }


def fetch_peer_data(tickers: List[str], use_live: bool = True, timeout_s: float = 20.0) -> pd.DataFrame:
    """
    Return one row per ticker with columns:
      Ticker, Name, Market Cap, Total Debt, Cash, EBITDA, EBIT, Levered Beta, Source
    Monetary values in EUR m. Missing live fields are back-filled from the fallback set
    where available; tickers with no usable data at all are reported with Source='Unavailable'.
    """
    live: Dict[str, Dict] = {}
    errors: Dict[str, str] = {}

    if use_live and tickers:
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(tickers)))
        futures = {pool.submit(_fetch_single_ticker, t): t for t in tickers}
        try:
            for fut in concurrent.futures.as_completed(futures, timeout=timeout_s):
                t = futures[fut]
                try:
                    live[t] = fut.result()
                except Exception as exc:  # rate limit, HTTP error, offline, parse error
                    errors[t] = str(exc)[:200]
        except concurrent.futures.TimeoutError:
            for fut, t in futures.items():
                if t not in live and t not in errors:
                    errors[t] = "Timed out"
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    rows = []
    for t in tickers:
        fb = FALLBACK_PEER_DATA.get(t)
        data = live.get(t)
        source = "Live (Yahoo Finance)"
        if data is None:
            data, source = (dict(fb), "Fallback (cached)") if fb else ({}, "Unavailable")
        else:
            missing = [f for f in PEER_FIELDS if data.get(f) is None]
            if missing and fb:
                for f in missing:
                    data[f] = fb[f]
                source = "Live + fallback (" + ", ".join(missing) + ")"
            elif missing:
                source = "Live (incomplete: " + ", ".join(missing) + ")"
        rows.append(
            {
                "Ticker": t,
                "Name": data.get("name", fb["name"] if fb else t),
                "Market Cap": data.get("market_cap"),
                "Total Debt": data.get("total_debt"),
                "Cash": data.get("cash"),
                "EBITDA": data.get("ebitda"),
                "EBIT": data.get("ebit"),
                "Levered Beta": data.get("beta"),
                "Source": source,
                "Error": errors.get(t, ""),
            }
        )
    return pd.DataFrame(rows)


def compute_peer_metrics(peers: pd.DataFrame, tax_rate: float) -> pd.DataFrame:
    """
    Adds Net Debt, EV, EV/EBITDA, EV/EBIT, D/E and Hamada unlevered beta.

    Hamada: Beta_U = Beta_L / (1 + (1 - t) * Net Debt / Market Cap)
    Net debt is floored at zero for the unlevering step (a net-cash position would
    otherwise *increase* beta, which is not economically meaningful).
    Non-positive EBITDA / EBIT give 'n.m.' (NaN) multiples excluded from medians.
    """
    df = peers.copy()
    for c in ["Market Cap", "Total Debt", "Cash", "EBITDA", "EBIT", "Levered Beta"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["Net Debt"] = df["Total Debt"] - df["Cash"]
    df["Enterprise Value"] = df["Market Cap"] + df["Net Debt"]
    df["EV/EBITDA"] = np.where(df["EBITDA"] > 0, df["Enterprise Value"] / df["EBITDA"], np.nan)
    df["EV/EBIT"] = np.where(df["EBIT"] > 0, df["Enterprise Value"] / df["EBIT"], np.nan)
    df["D/E Ratio"] = np.where(df["Market Cap"] > 0, df["Total Debt"] / df["Market Cap"], np.nan)
    df["Net Debt / Equity"] = np.where(df["Market Cap"] > 0, df["Net Debt"] / df["Market Cap"], np.nan)
    df["Unlevered Beta"] = df["Levered Beta"] / (1 + (1 - tax_rate) * df["Net Debt / Equity"].clip(lower=0))
    return df


def peer_medians(metrics: pd.DataFrame) -> Dict[str, float]:
    return {
        "unlevered_beta": float(np.nanmedian(metrics["Unlevered Beta"])) if metrics["Unlevered Beta"].notna().any() else float("nan"),
        "ev_ebitda": float(np.nanmedian(metrics["EV/EBITDA"])) if metrics["EV/EBITDA"].notna().any() else float("nan"),
        "ev_ebit": float(np.nanmedian(metrics["EV/EBIT"])) if metrics["EV/EBIT"].notna().any() else float("nan"),
    }


# --------------------------------------------------------------------------------------
# 3. Cost of capital
# --------------------------------------------------------------------------------------


@dataclass
class WaccResult:
    unlevered_beta: float
    relevered_beta: float
    cost_of_equity: float
    after_tax_cost_of_debt: float
    weight_equity: float
    weight_debt: float
    wacc: float


def relever_beta(beta_u: float, de_ratio: float, tax_rate: float) -> float:
    return beta_u * (1 + (1 - tax_rate) * de_ratio)


def compute_wacc(beta_u: float, cap: CapitalAssumptions, tax_rate: float) -> WaccResult:
    beta_l = relever_beta(beta_u, cap.target_de_ratio, tax_rate)
    ke = cap.risk_free_rate + beta_l * cap.market_risk_premium
    kd = cap.pre_tax_cost_of_debt * (1 - tax_rate)
    we = 1 / (1 + cap.target_de_ratio)
    wd = cap.target_de_ratio / (1 + cap.target_de_ratio)
    return WaccResult(beta_u, beta_l, ke, kd, we, wd, we * ke + wd * kd)


# --------------------------------------------------------------------------------------
# 4. DCF
# --------------------------------------------------------------------------------------


def project_fcff(target: TargetInputs, normalized_ebitda: float, fa: ForecastAssumptions) -> pd.DataFrame:
    """Base year (Year 0, normalized) + Years 1-5. Columns = years, rows = line items (EUR k)."""
    fa.validate()
    years = ["Base Year"] + [f"Year {i}" for i in range(1, N_YEARS + 1)]
    rev = [target.revenue]
    for g in fa.revenue_growth:
        rev.append(rev[-1] * (1 + g))
    ebitda = [normalized_ebitda] + [rev[i + 1] * fa.ebitda_margin[i] for i in range(N_YEARS)]
    da = [target.da] + [rev[i + 1] * fa.da_pct[i] for i in range(N_YEARS)]
    ebit = [e - d for e, d in zip(ebitda, da)]
    taxes = [-max(e, 0.0) * fa.tax_rate for e in ebit]
    nopat = [e + t for e, t in zip(ebit, taxes)]
    capex = [target.capex] + [rev[i + 1] * fa.capex_pct[i] for i in range(N_YEARS)]
    nwc = [target.nwc] + [rev[i + 1] * fa.nwc_pct[i] for i in range(N_YEARS)]
    d_nwc = [np.nan] + [nwc[i + 1] - nwc[i] for i in range(N_YEARS)]
    fcff = [np.nan] + [nopat[i] + da[i] - capex[i] - d_nwc[i] for i in range(1, N_YEARS + 1)]

    df = pd.DataFrame(
        {
            "Revenue": rev,
            "Revenue Growth %": [np.nan] + list(fa.revenue_growth),
            "EBITDA": ebitda,
            "EBITDA Margin %": [e / r if r else np.nan for e, r in zip(ebitda, rev)],
            "D&A": [-x for x in da],
            "EBIT": ebit,
            "Taxes on EBIT": taxes,
            "NOPAT": nopat,
            "+ D&A": da,
            "- Capex": [-x for x in capex],
            "Net Working Capital": nwc,
            "- Change in NWC": [np.nan] + [-x for x in d_nwc[1:]],
            "Free Cash Flow to Firm (FCFF)": fcff,
        },
        index=years,
    ).T
    return df


@dataclass
class DcfResult:
    projection: pd.DataFrame
    discount_periods: List[float]
    discount_factors: List[float]
    pv_fcff: List[float]
    sum_pv_fcff: float
    terminal_value: float
    pv_terminal_value: float
    enterprise_value: float
    tv_share: float


def run_dcf(projection: pd.DataFrame, wacc: float, fa: ForecastAssumptions) -> DcfResult:
    if wacc <= fa.terminal_growth:
        raise ValueError("WACC must exceed the terminal growth rate for the Gordon Growth model.")
    fcff = projection.loc["Free Cash Flow to Firm (FCFF)"].iloc[1:].astype(float).tolist()
    periods = [t - (0.5 if fa.mid_year else 0.0) for t in range(1, N_YEARS + 1)]
    dfs = [1 / (1 + wacc) ** p for p in periods]
    pv = [f * d for f, d in zip(fcff, dfs)]
    tv = fcff[-1] * (1 + fa.terminal_growth) / (wacc - fa.terminal_growth)
    pv_tv = tv / (1 + wacc) ** N_YEARS
    ev = sum(pv) + pv_tv
    return DcfResult(projection, periods, dfs, pv, sum(pv), tv, pv_tv, ev, pv_tv / ev if ev else float("nan"))


# --------------------------------------------------------------------------------------
# 5. Multiples, bridge, football field
# --------------------------------------------------------------------------------------


def equity_bridge(ev: float, target: TargetInputs) -> Dict[str, float]:
    equity = ev + target.cash - target.financial_debt - target.debt_like_items
    return {
        "Enterprise Value": ev,
        "+ Cash": target.cash,
        "- Financial Debt": -target.financial_debt,
        "- Debt-Like Items": -target.debt_like_items,
        "Implied Equity Value": equity,
    }


def equity_from_ev(ev: float, target: TargetInputs) -> float:
    return ev + target.cash - target.financial_debt - target.debt_like_items


def multiples_valuation(norm_ebitda: float, norm_ebit: float, medians: Dict[str, float],
                        sensitivity: float = 0.10) -> Dict[str, Dict[str, float]]:
    out = {}
    for key, label, metric in (("ev_ebitda", "EV/EBITDA", norm_ebitda), ("ev_ebit", "EV/EBIT", norm_ebit)):
        mult = medians[key]
        out[label] = {
            "multiple": mult,
            "metric": metric,
            "low": metric * mult * (1 - sensitivity),
            "mid": metric * mult,
            "high": metric * mult * (1 + sensitivity),
        }
    return out


def football_field(projection: pd.DataFrame, wacc: float, fa: ForecastAssumptions, target: TargetInputs,
                   multiples: Dict[str, Dict[str, float]], wacc_step: float = 0.005) -> pd.DataFrame:
    """Implied equity value ranges (EUR k) for each method."""
    ev_high = run_dcf(projection, wacc - wacc_step, fa).enterprise_value  # lower WACC -> higher value
    ev_mid = run_dcf(projection, wacc, fa).enterprise_value
    ev_low = run_dcf(projection, wacc + wacc_step, fa).enterprise_value
    rows = [{
        "Method": f"DCF (WACC {wacc - wacc_step:.1%} – {wacc + wacc_step:.1%})",
        "Low": equity_from_ev(ev_low, target), "Mid": equity_from_ev(ev_mid, target),
        "High": equity_from_ev(ev_high, target),
    }]
    for label, m in multiples.items():
        rows.append({
            "Method": f"Peer {label} ({m['multiple'] * 0.9:.1f}x – {m['multiple'] * 1.1:.1f}x)",
            "Low": equity_from_ev(m["low"], target), "Mid": equity_from_ev(m["mid"], target),
            "High": equity_from_ev(m["high"], target),
        })
    return pd.DataFrame(rows)


def wacc_tg_sensitivity(projection: pd.DataFrame, wacc: float, fa: ForecastAssumptions, target: TargetInputs,
                        wacc_steps=(-0.01, -0.005, 0.0, 0.005, 0.01),
                        g_steps=(-0.005, -0.0025, 0.0, 0.0025, 0.005)) -> pd.DataFrame:
    """Implied equity value grid: rows = WACC, columns = terminal growth."""
    data = {}
    for dg in g_steps:
        g = fa.terminal_growth + dg
        col = []
        for dw in wacc_steps:
            w = wacc + dw
            if w <= g:
                col.append(np.nan)
                continue
            fa2 = ForecastAssumptions(**{**fa.__dict__, "terminal_growth": g})
            col.append(equity_from_ev(run_dcf(projection, w, fa2).enterprise_value, target))
        data[f"g = {g:.2%}"] = col
    return pd.DataFrame(data, index=[f"WACC {wacc + dw:.2%}" for dw in wacc_steps])


# --------------------------------------------------------------------------------------
# 6. Full run
# --------------------------------------------------------------------------------------


@dataclass
class ValuationResult:
    target: TargetInputs
    forecast: ForecastAssumptions
    capital: CapitalAssumptions
    adjustments: pd.DataFrame
    normalized_ebitda: float
    normalized_ebit: float
    peers: pd.DataFrame
    medians: Dict[str, float]
    wacc: WaccResult
    dcf: DcfResult
    multiples: Dict[str, Dict[str, float]]
    bridge: Dict[str, float]
    football: pd.DataFrame


def run_valuation(target: TargetInputs, adjustments: pd.DataFrame, fa: ForecastAssumptions,
                  cap: CapitalAssumptions, peer_raw: pd.DataFrame) -> ValuationResult:
    norm_ebitda, adj = normalize_ebitda(target.reported_ebitda, adjustments)
    norm_ebit = norm_ebitda - target.da
    metrics = compute_peer_metrics(peer_raw, fa.tax_rate)
    med = peer_medians(metrics)
    if math.isnan(med["unlevered_beta"]):
        raise ValueError("No peer with a usable beta – cannot derive WACC.")
    w = compute_wacc(med["unlevered_beta"], cap, fa.tax_rate)
    proj = project_fcff(target, norm_ebitda, fa)
    dcf = run_dcf(proj, w.wacc, fa)
    mult = multiples_valuation(norm_ebitda, norm_ebit, med)
    bridge = equity_bridge(dcf.enterprise_value, target)
    ff = football_field(proj, w.wacc, fa, target, mult)
    return ValuationResult(target, fa, cap, adj, norm_ebitda, norm_ebit, metrics, med, w, dcf, mult, bridge, ff)
