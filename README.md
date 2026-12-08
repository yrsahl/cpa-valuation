# Unternehmensbewertung Mittelstand

A learning project: building a valuation of German Mittelstand companies step by
step, from raw financial statements to company value. The UI is German by default.
You can switch to English at the top of the sidebar.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt   # app + pytest
streamlit run app.py                  # opens http://localhost:8501
pytest                                # runs the tests
```

## Current state

| Tab | Status |
|---|---|
| ① Unternehmensdaten | ✅ Pick a company in the sidebar, then loads profile, income statement, balance sheet and cash flow (4–5 fiscal years) for any listed company. Search starts at 2 characters (name or ticker, e.g. "Kr" → Krones); German companies come from a local list, others from Yahoo search. Shows a curated view with German labels, the full raw data, a chart, and an Excel download. |
| ② EBITDA-Normalisierung | ⏳ Placeholder |
| ③ Prognose | ⏳ Placeholder |
| ④ Peer Group & WACC | ⏳ Placeholder |
| ⑤ DCF-Modell | ⏳ Placeholder |
| ⑥ Bewertung | ⏳ Placeholder |

The earlier all-in-one version (full DCF, WACC, multiples and a formula-driven Excel
model) is in git history at commit `7f90774`, in case you want to compare later.

## Files

| File | Purpose |
|---|---|
| `app.py` | Streamlit UI |
| `search_component.py` | Company search in the sidebar: input with a floating suggestion window; choosing a suggestion loads the company (Streamlit v2 component, no iframe) |
| `data_import.py` | Yahoo Finance import and curation of line items (no UI code, testable) |
| `data/german_equities.csv` | 163 German listed companies (ticker, name) for the search dropdown; tickers checked against Yahoo on 2026-12-08 |
| `i18n.py` | All UI text in DE and EN, plus number formatting (`1.234,5` vs `1,234.5`) |
| `tests/` | pytest tests (no network needed) |
| `.streamlit/config.toml` | Theme (navy accent colour) |

## Notes

- **Line-item mapping:** Yahoo labels line items differently from company to
  company (Krones has `Operating Revenue` instead of `Total Revenue`). Each curated
  line has fallback labels in `data_import.py`. "–" means none of them were found.
- **Adding text:** every new piece of text goes into **both** languages in
  `i18n.py`. A test fails if the key sets differ.
- **Listed companies only:** Yahoo only covers listed companies. Real Mittelstand
  GmbHs need a different source, e.g. an Excel upload or the Bundesanzeiger.

- **Editing `search_component.py`:** restart `streamlit run` afterwards. Streamlit keeps the HTML/CSS/JS a component had when it was first registered, so changes are not picked up by a normal page refresh.
