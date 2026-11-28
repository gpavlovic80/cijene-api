from decimal import Decimal

from crawler.store.models import Product, Store
from crawler.store.output import PRICE_COLUMNS, save_csv, transform_products


def _product(product_id: str, available: bool | None) -> Product:
    return Product(
        product="Mlijeko",
        product_id=product_id,
        brand="Dukat",
        quantity="1",
        unit="l",
        price=Decimal("1.29"),
        unit_price=Decimal("1.29"),
        barcode="3850102030405",
        category="Mlijeko",
        available=available,
    )


def _store() -> Store:
    return Store(
        chain="plodine",
        store_id="030",
        name="Plodine Osijek",
        store_type="supermarket",
        city="Osijek",
        street_address="Ulica 1",
        items=[_product("1", True), _product("2", False), _product("3", None)],
    )


def test_known_price_columns_keep_their_order():
    # prices.csv is a public format: new columns go at the end, existing
    # ones are never removed or reordered.
    assert PRICE_COLUMNS[:8] == [
        "store_id",
        "product_id",
        "price",
        "unit_price",
        "best_price_30",
        "anchor_price",
        "special_price",
        "available",
    ]


def test_price_rows_carry_availability():
    _, _, prices = transform_products([_store()])

    assert [str(p["available"]) for p in prices] == ["1", "0", ""]


def test_csv_writes_one_zero_and_empty(tmp_path):
    _, _, prices = transform_products([_store()])

    save_csv(tmp_path / "prices.csv", prices, PRICE_COLUMNS)

    lines = (tmp_path / "prices.csv").read_text().splitlines()
    assert lines[0].endswith(",available")
    assert [line.rsplit(",", 1)[1] for line in lines[1:]] == ["1", "0", ""]


def test_stores_csv_nosi_koordinate_kad_postoje(tmp_path):
    from crawler.store.models import Store
    from crawler.store.output import save_chain

    s1 = Store(chain="dm", store_id="156", name="dm", store_type="store",
               city="Osijek", street_address="Trg 1", lat=45.5531, lon=18.6955)
    s2 = Store(chain="dm", store_id="157", name="dm", store_type="store",
               city="Osijek", street_address="Trg 2")
    save_chain(tmp_path, [s1, s2])

    retci = (tmp_path / "stores.csv").read_text(encoding="utf-8").splitlines()
    assert retci[0] == "store_id,type,address,city,zipcode,lat,lon"
    assert retci[1].endswith(",45.5531,18.6955")
    assert retci[2].endswith(",,")
