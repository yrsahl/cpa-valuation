import pandas as pd

import data_import as di

COMPANIES = pd.DataFrame({
    "ticker": ["KRN.DE", "KGX.DE", "DUE.DE", "KBX.DE", "SAP.DE"],
    "name": ["Krones AG", "KION Group AG", "Dürr AG", "Knorr-Bremse AG", "SAP SE"],
})


def tickers(results):
    return [r["ticker"] for r in results]


def test_prefix_matches_name_or_ticker_case_insensitive():
    assert tickers(di.search_local("kr", COMPANIES)) == ["KRN.DE"]
    assert tickers(di.search_local("K", COMPANIES)) == []                 # below 2 characters
    assert tickers(di.search_local("KG", COMPANIES)) == ["KGX.DE"]        # ticker prefix
    assert tickers(di.search_local("Kn", COMPANIES)) == ["KBX.DE"]        # name prefix


def test_umlauts_are_ignored():
    assert tickers(di.search_local("dur", COMPANIES)) == ["DUE.DE"]
    assert tickers(di.search_local("Dür", COMPANIES)) == ["DUE.DE"]


def test_only_prefix_not_substring():
    assert tickers(di.search_local("on", COMPANIES)) == []                # "Krones" contains "on"


def test_results_sorted_by_name():
    extra = pd.concat([COMPANIES, pd.DataFrame({"ticker": ["KRA.DE"], "name": ["Kraft AG"]})])
    assert tickers(di.search_local("kr", extra)) == ["KRA.DE", "KRN.DE"]   # Kraft before Krones


def test_combined_search_local_first_and_deduplicated():
    fake_yahoo = lambda q: [
        {"ticker": "KRN.DE", "name": "KRONES AG", "exchange": "XETRA", "source": "yahoo"},
        {"ticker": "KR", "name": "Kroger", "exchange": "NYSE", "source": "yahoo"},
    ]
    res = di.search_companies("Kr", COMPANIES, yahoo_search=fake_yahoo)
    assert tickers(res) == ["KRN.DE", "KR"]
    assert res[0]["source"] == "local"


def test_combined_search_respects_min_chars():
    assert di.search_companies("K", COMPANIES, yahoo_search=lambda q: 1 / 0) == []


def test_shipped_company_list_is_valid():
    df = di.load_company_list()
    assert len(df) > 100
    assert df["ticker"].is_unique
    assert df["ticker"].str.endswith(".DE").all()
    assert "KRN.DE" in set(df["ticker"])
