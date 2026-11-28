import datetime

import pytest

from crawler.store.bipa import BipaCrawler

HTML = """
<a href="https://bipa.hr/wp-content/uploads/price-list/csv/2026-11-28/%5B66498917936%5D_ProdavaonicaOsijekKnezaTrpimira14_P-7211_ROBA_21_20261128_0401.csv">
 [66498917936]_PRODAVAONICA OSIJEK KNEZA TRPIMIRA 14 P-7211_ROBA_21_20261128_0401</a>
<a href="https://bipa.hr/wp-content/uploads/price-list/csv/2026-11-28/%5B66498917936%5D_ProdavaonicaSlavonskiBrodTrg1_P-7300_ROBA_21_20261128_0401.csv">
 [66498917936]_PRODAVAONICA SLAVONSKI BROD TRG 1 P-7300_ROBA_21_20261128_0401</a>
<a href="https://bipa.hr/wp-content/uploads/price-list/csv/2026-11-27/%5B66498917936%5D_ProdavaonicaOsijekKnezaTrpimira14_P-7211_ROBA_21_20261127_0401.csv">
 [66498917936]_PRODAVAONICA OSIJEK KNEZA TRPIMIRA 14 P-7211_ROBA_21_20261127_0401</a>
"""

CSV = (
    "Filijala;Šifra;Naziv;Marka;Jedinica mjere, ako je primjenjiva;Cijena za jedinicu mjere, ako je primjenjiva;"
    "Maloprodajne cijena;Posebi oblik prodaje u tijeku;Naziv posebnog oblika prodaje;Sidrena cijena;"
    "Datum sidrena cijena;Barkod artikla;Dostupno/Nedostupno\n"
    "filiale;code;article_name;brand;unit_of_measure;price_per_uom;retail_price;promo_active;promo_name;"
    "anchor_price;anchor_date;barcode;availability\n"
    "7211;100628;DUREX EXTRA SAFE 3 KOM;DUREX;ST;1,09;3,28;DA;Akcija;4,10;02.05.2025;5010232968028;Dostupno\n"
    "7211;200001;NIVEA GEL 250 ML;NIVEA;ST;13,16;3,29;NE;;3,29;02.05.2025;4005900000001;Nedostupno\n"
)


def test_samo_datoteke_trazenog_dana():
    linkovi = BipaCrawler().list_store_files(HTML, datetime.date(2026, 11, 28))
    assert [l[1] for l in linkovi] == [
        "PRODAVAONICA OSIJEK KNEZA TRPIMIRA 14 P-7211",
        "PRODAVAONICA SLAVONSKI BROD TRG 1 P-7300",
    ]
    assert linkovi[0][0].endswith("_P-7211_ROBA_21_20261128_0401.csv")


@pytest.mark.parametrize("oznaka,ocekivano", [
    ("PRODAVAONICA OSIJEK KNEZA TRPIMIRA 14 P-7211", ("7211", "Osijek", "Kneza Trpimira 14")),
    ("PRODAVAONICA SLAVONSKI BROD TRG 1 P-7300", ("7300", "Slavonski Brod", "Trg 1")),
    ("PRODAVAONICA VELIKA GORICA ZAGREBACKA 5 P-7100", ("7100", "Velika Gorica", "Zagrebacka 5")),
    ("PRODAVAONICA BIOGRAD NA MORU TRG BRACE RADIC 1 P-7400", ("7400", "Biograd na Moru", "Trg Brace Radic 1")),
])
def test_ducan_iz_oznake(oznaka, ocekivano):
    d = BipaCrawler().parse_store_label(oznaka)
    assert (d.store_id, d.city, d.street_address) == ocekivano


def test_kvacice_iz_iso_8859_2():
    sirovo = CSV.replace("DUREX EXTRA SAFE 3 KOM", "ELSEVE ŠAMPON ĐURĐICA ČIŠĆENJE").encode("iso-8859-2")
    a = BipaCrawler().parse_price_bytes(sirovo)[0]
    assert a.product == "ELSEVE ŠAMPON ĐURĐICA ČIŠĆENJE"


def test_cjenik_s_dva_retka_zaglavlja():
    artikli = BipaCrawler().parse_price_list(CSV)
    a, b = artikli
    assert (a.product_id, a.barcode, str(a.price), str(a.unit_price), str(a.anchor_price)) == (
        "100628", "5010232968028", "3.28", "1.09", "4.10")
    assert (a.available, a.special_sale_type, a.special_price) == (True, "Akcija", None)
    assert (b.available, b.special_sale_type) == (False, None)


def test_gratis_i_kuponi_bez_cijene_se_preskacu_tiho(caplog):
    s_nulom = CSV + (
        "7211;105095;GRATIS AQUAFRESH 75ML;AQUAFRESH;ML;0,00;0,00;NE;;0,00;10.09.2026;5054563198457;Nedostupno\n"
        "7211;133320;KUPON BVLGARI FEMME;;ST;;0,00;NE;;0,00;10.09.2026;;Nedostupno\n"
    )
    artikli = BipaCrawler().parse_price_list(s_nulom)
    assert [a.product_id for a in artikli] == ["100628", "200001"]
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]


def test_cjenik_s_jednim_retkom_zaglavlja():
    samo_englesko = CSV.split("\n", 1)[1]
    artikli = BipaCrawler().parse_price_list(samo_englesko)
    assert [a.product_id for a in artikli] == ["100628", "200001"]
