"""
i18n.py
-------
All user-visible text in German (default) and English, plus number formatting.

Add every new text to BOTH languages; tests/test_i18n.py checks that the key sets match.
"""

from __future__ import annotations

import math
from typing import Optional

LANGUAGES = {"de": "Deutsch", "en": "English"}
DEFAULT_LANG = "de"

TEXTS = {
    "de": {
        # --- general
        "app_title": "Unternehmensbewertung Mittelstand",
        "app_subtitle": "Lernprojekt · Schritt für Schritt von den Rohdaten zum Unternehmenswert",
        "language": "Sprache",
        "coming_soon": "Kommt als Nächstes",
        "no_company": "Kein Unternehmen ausgewählt.",
        "company": "Unternehmen",
        # --- tabs
        "tab_import": "① Unternehmensdaten",
        "tab_norm": "② EBITDA-Normalisierung",
        "tab_forecast": "③ Prognose",
        "tab_wacc": "④ Peer Group & WACC",
        "tab_dcf": "⑤ DCF-Modell",
        "tab_summary": "⑥ Bewertung",
        # --- import tab
        "search_placeholder": "Name oder Kürzel …",
        "search_direct": "Kürzel „{ticker}“ direkt laden",
        "unload": "Entfernen",
        "unload_help": "Geladenes Unternehmen entfernen",
        "loading": "Lade Daten von Yahoo Finance …",
        "loaded_ok": "Daten für **{name}** geladen.",
        "err_empty_ticker": "Bitte ein Kürzel eingeben.",
        "err_not_found": "Zu diesem Kürzel wurde nichts gefunden. Stimmt das Suffix (z. B. .DE)?",
        "err_no_statements": "Unternehmen gefunden, aber Yahoo liefert keine Jahresabschlüsse.",
        "err_network": "Yahoo Finance ist nicht erreichbar oder blockiert gerade Anfragen. "
                       "Bitte später erneut versuchen.",
        "profile": "Unternehmensprofil",
        "sector": "Sektor",
        "industry": "Branche",
        "country": "Sitz",
        "employees": "Mitarbeiter",
        "currency": "Berichtswährung",
        "market_cap": "Börsenwert",
        "mcap_value": "{value} Mio. {cur}",
        "share_price": "Aktienkurs",
        "summary_note": "Beschreibung (Yahoo)",
        "currency_warning": "Achtung: Die Aktie notiert in {trading}, berichtet aber in {financial}.",
        "statements": "Jahresabschlüsse",
        "unit_note": "Alle Beträge in Mio. {cur}.",
        "stmt_income": "Gewinn- und Verlustrechnung",
        "stmt_balance": "Bilanz",
        "stmt_cashflow": "Kapitalflussrechnung",
        "raw_data": "Alle Rohdaten von Yahoo anzeigen ({n} Positionen, englische Originalbezeichnungen)",
        "chart_title": "Entwicklung Umsatz, EBITDA und Jahresüberschuss (Mio. {cur})",
        "download_excel": "Daten als Excel herunterladen",
        "line_item": "Position",
        # --- curated line items: income statement
        "revenue": "Umsatzerlöse",
        "cost_of_revenue": "Herstellungskosten",
        "gross_profit": "Bruttoergebnis vom Umsatz",
        "ebitda": "EBITDA",
        "depreciation": "Abschreibungen",
        "ebit": "EBIT (Betriebsergebnis)",
        "interest_expense": "Zinsaufwand",
        "pretax_income": "Ergebnis vor Steuern",
        "tax": "Ertragsteuern",
        "net_income": "Jahresüberschuss",
        # --- balance sheet
        "intangibles": "Immaterielle Vermögenswerte inkl. Goodwill",
        "ppe": "Sachanlagen",
        "inventory": "Vorräte",
        "receivables": "Forderungen aus Lieferungen und Leistungen",
        "cash": "Liquide Mittel",
        "total_assets": "Bilanzsumme",
        "equity": "Eigenkapital",
        "pensions": "Pensionsrückstellungen",
        "total_debt": "Finanzverbindlichkeiten",
        "payables": "Verbindlichkeiten aus Lieferungen und Leistungen",
        "working_capital": "Working Capital (Umlaufvermögen – kurzfr. Verbindl.)",
        # --- cash flow
        "operating_cf": "Operativer Cashflow",
        "cf_depreciation": "Abschreibungen",
        "change_wc": "Veränderung Working Capital",
        "capex": "Investitionen in Sachanlagen (Capex)",
        "investing_cf": "Cashflow aus Investitionstätigkeit",
        "dividends": "Gezahlte Dividenden",
        "financing_cf": "Cashflow aus Finanzierungstätigkeit",
        "free_cf": "Free Cashflow",
        # --- roadmap placeholders
        "plan_norm": "Bereinigung des EBITDA um Sondereffekte und Inhaber-Effekte "
                     "(z. B. überhöhtes Geschäftsführergehalt, einmalige Rechtskosten).",
        "plan_forecast": "Fünfjahresprognose: Umsatzwachstum, EBITDA-Marge, Abschreibungen, Capex "
                         "und Working Capital in % vom Umsatz.",
        "plan_wacc": "Vergleichsunternehmen laden, Beta entschulden (Hamada) und wieder verschulden, "
                     "Eigenkapitalkosten (CAPM) und WACC herleiten.",
        "plan_dcf": "Free Cashflow to Firm je Jahr, Abzinsung mit dem WACC, Terminal Value "
                    "(Gordon-Growth-Modell) und Enterprise Value.",
        "plan_summary": "Brücke vom Enterprise Value zum Equity Value, Multiplikatorbewertung, "
                        "Football-Field-Chart und Excel-Export.",
    },
    "en": {
        # --- general
        "app_title": "Mittelstand Corporate Valuation",
        "app_subtitle": "Learning project · step by step from raw data to company value",
        "language": "Language",
        "coming_soon": "Coming next",
        "no_company": "No company selected.",
        "company": "Company",
        # --- tabs
        "tab_import": "① Company Data",
        "tab_norm": "② EBITDA Normalization",
        "tab_forecast": "③ Forecast",
        "tab_wacc": "④ Peer Group & WACC",
        "tab_dcf": "⑤ DCF Model",
        "tab_summary": "⑥ Valuation",
        # --- import tab
        "search_placeholder": "Name or ticker …",
        "search_direct": "Load ticker \"{ticker}\" directly",
        "unload": "Remove",
        "unload_help": "Remove the loaded company",
        "loading": "Loading data from Yahoo Finance …",
        "loaded_ok": "Data for **{name}** loaded.",
        "err_empty_ticker": "Please enter a ticker.",
        "err_not_found": "Nothing found for this ticker. Is the suffix right (e.g. .DE)?",
        "err_no_statements": "Company found, but Yahoo returns no financial statements.",
        "err_network": "Yahoo Finance can't be reached or is blocking requests right now. "
                       "Please try again later.",
        "profile": "Company profile",
        "sector": "Sector",
        "industry": "Industry",
        "country": "Headquarters",
        "employees": "Employees",
        "currency": "Reporting currency",
        "market_cap": "Market capitalisation",
        "mcap_value": "{cur} {value}m",
        "share_price": "Share price",
        "summary_note": "Description (Yahoo)",
        "currency_warning": "Note: the share trades in {trading} but reports in {financial}.",
        "statements": "Financial statements",
        "unit_note": "All amounts in {cur} m.",
        "stmt_income": "Income statement",
        "stmt_balance": "Balance sheet",
        "stmt_cashflow": "Cash flow statement",
        "raw_data": "Show all raw data from Yahoo ({n} line items, original labels)",
        "chart_title": "Revenue, EBITDA and net income ({cur} m)",
        "download_excel": "Download data as Excel",
        "line_item": "Line item",
        # --- curated line items: income statement
        "revenue": "Revenue",
        "cost_of_revenue": "Cost of revenue",
        "gross_profit": "Gross profit",
        "ebitda": "EBITDA",
        "depreciation": "Depreciation & amortisation",
        "ebit": "EBIT (operating income)",
        "interest_expense": "Interest expense",
        "pretax_income": "Pre-tax income",
        "tax": "Income taxes",
        "net_income": "Net income",
        # --- balance sheet
        "intangibles": "Intangible assets incl. goodwill",
        "ppe": "Property, plant & equipment",
        "inventory": "Inventory",
        "receivables": "Trade receivables",
        "cash": "Cash & equivalents",
        "total_assets": "Total assets",
        "equity": "Shareholders' equity",
        "pensions": "Pension provisions",
        "total_debt": "Financial debt",
        "payables": "Trade payables",
        "working_capital": "Working capital (current assets – current liabilities)",
        # --- cash flow
        "operating_cf": "Operating cash flow",
        "cf_depreciation": "Depreciation & amortisation",
        "change_wc": "Change in working capital",
        "capex": "Capital expenditure (capex)",
        "investing_cf": "Cash flow from investing",
        "dividends": "Dividends paid",
        "financing_cf": "Cash flow from financing",
        "free_cf": "Free cash flow",
        # --- roadmap placeholders
        "plan_norm": "Adjust EBITDA for one-offs and owner effects "
                     "(e.g. excess managing-director salary, one-off legal costs).",
        "plan_forecast": "Five-year forecast: revenue growth, EBITDA margin, and D&A, capex and "
                         "working capital as % of revenue.",
        "plan_wacc": "Load comparable companies, unlever and relever beta (Hamada), and derive the "
                     "cost of equity (CAPM) and WACC.",
        "plan_dcf": "Free cash flow to firm per year, discounting at WACC, terminal value "
                    "(Gordon growth model) and enterprise value.",
        "plan_summary": "Bridge from enterprise value to equity value, multiples valuation, "
                        "football-field chart and Excel export.",
    },
}


def t(key: str, lang: str = DEFAULT_LANG, **kwargs) -> str:
    """Translated text; falls back to German, then to the key itself."""
    text = TEXTS.get(lang, {}).get(key) or TEXTS[DEFAULT_LANG].get(key) or key
    return text.format(**kwargs) if kwargs else text


def fmt_num(x: Optional[float], lang: str = DEFAULT_LANG, decimals: int = 1) -> str:
    """1234567.8 -> '1.234.567,8' (de) or '1,234,567.8' (en). Negatives in parentheses. None/NaN -> '–'."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    s = f"{abs(x):,.{decimals}f}"
    if lang == "de":
        s = s.replace(",", "§").replace(".", ",").replace("§", ".")
    return f"({s})" if x < 0 else s
