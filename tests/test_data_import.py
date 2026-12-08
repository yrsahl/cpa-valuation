import pandas as pd

import data_import as di


def _raw():
    # Yahoo style: newest year first, timestamp columns, one empty year
    cols = pd.to_datetime(["2025-12-31", "2024-12-31", "2023-12-31"])
    return pd.DataFrame(
        {cols[0]: [100.0, 15.0, None], cols[1]: [90.0, 12.0, None], cols[2]: [None, None, None]},
        index=["Operating Revenue", "Normalized EBITDA", "EBITDA"],
    )


def test_clean_statement_drops_empty_years_and_sorts_oldest_first():
    df = di.clean_statement(_raw())
    assert list(df.columns) == [2024, 2025]


def test_clean_statement_handles_none():
    assert di.clean_statement(None).empty


def test_curate_uses_fallback_labels_and_skips_empty_rows():
    cur = di.curate_statement(di.clean_statement(_raw()), di.INCOME_ITEMS)
    assert cur.loc["revenue", 2025] == 100.0          # "Total Revenue" missing -> "Operating Revenue"
    assert cur.loc["ebitda", 2024] == 12.0            # "EBITDA" row empty -> "Normalized EBITDA"
    assert cur.loc["net_income"].isna().all()         # not present at all -> NaN row
    assert list(cur.index) == [k for k, _ in di.INCOME_ITEMS]


def test_curate_empty_statement_gives_all_items():
    cur = di.curate_statement(pd.DataFrame(), di.BALANCE_ITEMS)
    assert list(cur.index) == [k for k, _ in di.BALANCE_ITEMS]


def test_normalize_ticker():
    assert di.normalize_ticker("  krn.de ") == "KRN.DE"


def test_excel_export_has_three_sheets():
    import io
    from openpyxl import load_workbook
    c = di.CompanyData("X", {"financial_currency": "EUR"},
                       {"income": di.clean_statement(_raw()), "balance": pd.DataFrame(), "cashflow": pd.DataFrame()})
    data = di.to_excel_bytes(c, {"revenue": "Umsatzerlöse"}, {"income": "GuV", "balance": "Bilanz", "cashflow": "CF"})
    wb = load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["GuV", "Bilanz", "CF"]
    assert wb["GuV"]["A2"].value == "Umsatzerlöse"
