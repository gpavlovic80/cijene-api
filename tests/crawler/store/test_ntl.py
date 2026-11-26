import datetime

import pytest

from crawler.store.ntl import NtlCrawler

BASE = "https://ntl.hr/uploads/csv/"

NEW = [
    (
        "78344221376_Minimarket_Anina%2083,%20Osijek_OSIJEK_20364_cjenik_robe_31705_20261126_0356.csv",
        ("minimarket", "20364", "Anina 83, Osijek", "Osijek"),
    ),
    (
        "78344221376_Minimarket_Ruzina%20ulica%2063_71,%2031000%20Osijek_OSIJEK_20384_cjenik_robe_31714_20261126_0404.csv",
        ("minimarket", "20384", "Ruzina ulica 63_71, 31000 Osijek", "Osijek"),
    ),
    (
        "78344221376_Supermarket_Calinec%20179_b_CALINEC_33001_cjenik_robe_31900_20261126_0630.csv",
        ("supermarket", "33001", "Calinec 179_b", "Calinec"),
    ),
    (
        "78344221376_Minimarket_BIZOVACKA%20%20%2022_JOSIPOVAC_20554_cjenik_robe_31743_20261126_0429.csv",
        ("minimarket", "20554", "BIZOVACKA   22", "Josipovac"),
    ),
]

OLD = (
    "Supermarket_Ljudevita Gaja 1_DUGA RESA_10103_263_25052025_07_22_36.csv",
    ("supermarket", "10103", "Ljudevita Gaja 1", "Duga Resa"),
)


@pytest.mark.parametrize("filename,expected", [*NEW, OLD])
def test_store_info_from_filename(filename, expected):
    store = NtlCrawler().parse_store_info(BASE + filename)

    assert (
        store.store_type,
        store.store_id,
        store.street_address,
        store.city,
    ) == expected


@pytest.mark.parametrize(
    "filename,expected",
    [
        (NEW[0][0], datetime.date(2026, 11, 26)),
        (OLD[0], datetime.date(2025, 5, 25)),
    ],
)
def test_filename_date(filename, expected):
    assert NtlCrawler().filename_date(BASE + filename) == expected


def test_index_drops_file_of_another_day(monkeypatch):
    crawler = NtlCrawler()
    html = f'<a href="{BASE}{NEW[0][0]}">x</a>'
    monkeypatch.setattr(crawler, "fetch_text", lambda url: html)

    assert crawler.get_index(datetime.date(2026, 11, 25)) == []
    assert crawler.get_index(datetime.date(2026, 11, 26)) == [BASE + NEW[0][0]]
