import datetime
from decimal import Decimal

import pytest

from crawler.store.mueller import MuellerCrawler
from crawler.store.mueller_index import csv_links, user_agent

BUCKET = "https://storage.googleapis.com/mueller-cjenici/2026/12/07/"
SIG = "?X-Goog-Algorithm=GOOG4-RSA-SHA256&X-Goog-Signature=abc"


def link(name: str, day: str = "2026/12/07") -> str:
    return BUCKET.replace("2026/12/07", day) + name.replace(" ", "%20") + SIG


LINKS = [
    link("84698789700_prodavaonica_Svilajska 31 A Osijek_4978_cjenik roba_2791_20261207_0815.csv"),
    link("84698789700_prodavaonica_Svilajska 31 A Osijek_4978_cjenik roba_2790_20261207_0609.csv"),
    link("84698789700_prodavaonica_Zvonimirova 3 Rijeka_4967_cjenik roba_2779_20261207_0608.csv"),
    link("84698789700_prodavaonica_Zvonimirova 3 Rijeka_4967_cjenik roba_2900_20261206_0900.csv"),
    link("84698789700_prodavaonica_Zvonimirova 3 Rijeka_4967_cjenik roba_2600_20261206_0608.csv", "2026/12/06"),
    link("84698789700_prodavaonica_Zvonimirova 3 Rijeka_4967_cjenik usluga_2779_20261207_0608.csv"),
    "https://www.mueller.hr/usluge/",
]

CSV = (
    "NAZIV ROBE;ŠIFRA;MARKA;NETO KOLIČINA;JEDINICA MJERE;MALOPRODAJNA CIJENA;"
    "POSEBAN OBLIK PRODAJE (DA/NE);CIJENA ZA JEDINICU MJERE;BARKOD;EAN BARKOD;BAZNA CIJENA\n"
    "WELEDA DJEČJI ZUBNI GEL 50ML;237;WELEDA;50 ml;l;4,99;NE;99,8;4001638081863;4001638081863;4,99\n"
    "EM-EUKAL BOMBONI 150 g;754;EM\x00-EUKAL;150 g;kg;2,99;DA;19,94;4009077024007;4009077024007;2,51\n"
    "TESTER RUŽ;9001;TESTER;;kom;0,01;NE;;2200000000001;2200000000001;0,01\n"
)


def test_po_ducanu_najnoviji_cjenik_trazenog_dana():
    files = MuellerCrawler().select_files(LINKS, datetime.date(2026, 12, 7))
    assert sorted(files) == ["4967", "4978"]
    assert "_2791_20261207_0815.csv" in files["4978"][0]
    assert "_2779_20261207_0608.csv" in files["4967"][0]
    assert files["4978"][1] == "Svilajska 31 A Osijek"


@pytest.mark.parametrize("adresa,ocekivano", [
    ("Svilajska 31 A Osijek", ("Svilajska 31 A", "Osijek")),
    ("Zvonimirova 3 Rijeka", ("Zvonimirova 3", "Rijeka")),
    ("Luke bb Murter", ("Luke bb", "Murter")),
    ("Ulica 31 2 Blato", ("Ulica 31 2", "Blato")),
    ("Zagrebačka ulica 62 - 64 Sveti Ivan Zelina", ("Zagrebačka ulica 62 - 64", "Sveti Ivan Zelina")),
    ("Dr. Franje Tuđmana 82 Biograd na moru", ("Dr. Franje Tuđmana 82", "Biograd na Moru")),
    ("Avenija Većeslava Holjevca 62 Zagreb Buzin", ("Avenija Većeslava Holjevca 62", "Zagreb")),
    ("Ulica 144. brigade Hrvatske vojske 5 Sesvete", ("Ulica 144. brigade Hrvatske vojske 5", "Sesvete")),
    ("Ul. Svetog Leopolda Bogdana Mandića 7 Osijek", ("Ulica Svetog Leopolda Bogdana Mandića 7", "Osijek")),
    ("Vrsanska ul. 18 A Krk", ("Vrsanska ulica 18 A", "Krk")),
])
def test_ulica_i_grad_iz_imena_datoteke(adresa, ocekivano):
    assert MuellerCrawler.split_address(adresa) == ocekivano


def test_ducan_je_drogerija_muller():
    d = MuellerCrawler().parse_store("4978", "Svilajska 31 A Osijek")
    assert (d.chain, d.store_id, d.name, d.store_type, d.city) == (
        "mueller", "4978", "Müller", "drogerija", "Osijek")


def test_cjenik_akcija_i_testeri():
    artikli = MuellerCrawler().parse_price_list(CSV)
    assert [a.product_id for a in artikli] == ["237", "754"]
    gel, bomboni = artikli
    assert (gel.price, gel.special_price, gel.unit_price, gel.quantity) == (
        Decimal("4.99"), None, Decimal("99.80"), "50 ml")
    assert (bomboni.price, bomboni.special_price, bomboni.brand) == (
        Decimal("2.99"), Decimal("2.99"), "EM-EUKAL")
    assert (bomboni.anchor_price, bomboni.anchor_price_date) == (Decimal("2.51"), None)


def test_chrome_vraca_samo_csv_poveznice():
    assert csv_links([LINKS[0], "https://www.mueller.hr/a.pdf", "https://x/y.csv?sig=1"]) == [
        LINKS[0], "https://x/y.csv?sig=1"]


def test_blokirana_stranica_ide_preko_chromea(monkeypatch):
    c = MuellerCrawler()
    monkeypatch.setattr(c, "fetch_index", lambda: None)
    monkeypatch.setattr(c, "run_index_script", lambda: LINKS)
    assert c.get_index_links() == LINKS


def test_chrome_se_ne_predstavlja_kao_headless():
    ua = user_agent("143.0.7499.170")
    assert "Chrome/143.0.0.0" in ua and "Headless" not in ua
