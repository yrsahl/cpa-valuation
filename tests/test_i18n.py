import i18n


def test_both_languages_have_the_same_keys():
    assert set(i18n.TEXTS["de"]) == set(i18n.TEXTS["en"])


def test_every_curated_line_item_has_a_label():
    from data_import import STATEMENTS
    keys = {k for items in STATEMENTS.values() for k, _ in items}
    assert keys <= set(i18n.TEXTS["de"])


def test_fmt_num_german_and_english():
    assert i18n.fmt_num(1234567.85, "de") == "1.234.567,9"
    assert i18n.fmt_num(1234567.85, "en") == "1,234,567.9"
    assert i18n.fmt_num(-1500, "de", 0) == "(1.500)"
    assert i18n.fmt_num(float("nan")) == "–"
    assert i18n.fmt_num(None) == "–"


def test_t_formats_and_falls_back():
    assert i18n.t("loaded_ok", "en", name="Krones AG") == "Data for **Krones AG** loaded."
    assert i18n.t("unknown_key", "en") == "unknown_key"
