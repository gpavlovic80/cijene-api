import json

from crawler.store.dm import DmCrawler
from crawler.store.output import save_chain
from crawler.store.models import Product, Store

JSON = json.dumps({"stores": [
    {"countryCode": "HR", "storeNumber": "156",
     "address": {"street": "Prilaz V. Holjevca 12", "zip": "47000", "city": "KARLOVAC"},
     "location": {"lat": 45.50531, "lon": 15.54453}},
    {"countryCode": "SI", "storeNumber": "900",
     "address": {"street": "Ljubljanska 69", "zip": "1330", "city": "KOCEVJE"},
     "location": {"lat": 45.6, "lon": 14.8}},
    {"countryCode": "HR", "storeNumber": "157",
     "address": {"street": "Trg 1", "zip": "31000", "city": "OSIJEK"}},
]})


def test_samo_hrvatski_ducani_s_tockom_kad_je_ima():
    ducani = DmCrawler().parse_stores(JSON)
    assert [(d.store_id, d.city, d.street_address, d.zipcode, d.lat, d.lon) for d in ducani] == [
        ("156", "KARLOVAC", "Prilaz V. Holjevca 12", "47000", 45.50531, 15.54453),
        ("157", "OSIJEK", "Trg 1", "31000", None, None),
    ]
    assert all(d.items == [] for d in ducani)


def test_cijene_ostaju_jedna_kopija_pod_all(tmp_path):
    artikl = Product(product="Pasta", product_id="1", brand="", quantity="", unit="kom",
                     price="1.00", unit_price="1.00", barcode="3800000000001", category="")
    svi = Store(chain="dm", store_id="all", name="DM", store_type="store",
                city="", street_address="", items=[artikl])
    save_chain(tmp_path, [svi, *DmCrawler().parse_stores(JSON)])

    cijene = (tmp_path / "prices.csv").read_text(encoding="utf-8").splitlines()[1:]
    assert len(cijene) == 1 and cijene[0].startswith("all,")
    ducani = (tmp_path / "stores.csv").read_text(encoding="utf-8").splitlines()[1:]
    assert sorted(r.split(",")[0] for r in ducani) == ["156", "157", "all"]


def test_pad_popisa_ducana_ne_rusi_cjenik(monkeypatch):
    import datetime

    c = DmCrawler()
    indeks = json.dumps({"mainData": [{"type": "CMDownload", "data": {
        "headline": "Cjenik 28.11.2026", "linkTarget": "https://dm.test/cjenik.csv"}}]})
    cjenik = ("naziv;šifra;marka;neto količina;jedinica mjere;maloprodajna cijena;"
              "cijena za jedinicu mjere;barkod;kategorija proizvoda\n"
              "Pasta;1;X;75 ml;kom;1,00;13,33;3800000000001;\n").encode("utf-8")

    def fetch_text(url, *a, **k):
        if url == c.STORES_URL:
            raise OSError("lokator ne radi")
        return indeks

    monkeypatch.setattr(c, "fetch_text", fetch_text)
    monkeypatch.setattr(c, "fetch_binary", lambda url, fp, *a, **k: fp.write(cjenik))
    ducani = c.get_all_products(datetime.date(2026, 11, 28))
    assert [(d.store_id, len(d.items)) for d in ducani] == [("all", 1)]
