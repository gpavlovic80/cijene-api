import csv
from decimal import Decimal

from lxml import etree

from crawler.store.models import Product, Store
from crawler.store.output import PRICE_COLUMNS, save_chain, transform_products
from crawler.store.plodine import PlodineCrawler
from crawler.store.studenac import StudenacCrawler


def _product(product_id: str, price: str) -> Product:
    return Product(
        product=f"Artikl {product_id}",
        product_id=product_id,
        brand="Marka",
        quantity="1",
        unit="kom",
        price=Decimal(price),
        unit_price=Decimal(price),
        barcode=f"385000000{product_id}",
        category="",
    )


def _store(store_id: str, items: list[Product]) -> Store:
    return Store(
        chain="plodine",
        store_id=store_id,
        name=f"Dućan {store_id}",
        store_type="supermarket",
        city="Osijek",
        street_address="Ulica 1",
        items=items,
    )


def _plodine_csv(rows: list[tuple[str, str]]) -> str:
    crawler = PlodineCrawler()
    header = [
        names[0] if isinstance(names, list) else names
        for names in crawler.REQUIRED_COLUMNS
    ]
    lines = [";".join(header)]
    for product_id, price in rows:
        values = {h: "" for h in header}
        for h in header:
            low = h.lower()
            if "cijena" in low or low == "mpc":
                values[h] = price
            elif "šifra" in low or "sifra" in low:
                values[h] = product_id
            elif "naziv" in low:
                values[h] = f"Artikl {product_id}"
            elif "barkod" in low:
                values[h] = f"385000000{product_id}"
            else:
                values[h] = "x"
        lines.append(";".join(values[h] for h in header))
    return "\n".join(lines)


def test_identical_csv_rows_share_one_product():
    crawler = PlodineCrawler()
    text = _plodine_csv([("1", "1,99"), ("2", "2,49")])

    first = crawler.parse_csv(text, delimiter=";")
    second = crawler.parse_csv(text, delimiter=";")

    assert first[0] is second[0]
    assert first[1] is second[1]
    assert first[0] is not first[1]


def test_a_different_price_is_a_different_product():
    crawler = PlodineCrawler()
    a = crawler.parse_csv(_plodine_csv([("1", "1,99")]), delimiter=";")
    b = crawler.parse_csv(_plodine_csv([("1", "2,99")]), delimiter=";")

    assert a[0] is not b[0]
    assert (a[0].price, b[0].price) == (Decimal("1.99"), Decimal("2.99"))


def test_prices_file_matches_sorting_all_price_rows(tmp_path):
    shared = _product("2", "1.00")
    stores = [
        _store("b", [_product("3", "3.00"), shared]),
        _store("a", [shared, _product("10", "1.50")]),
        _store("b", [_product("1", "0.50")]),
    ]

    save_chain(tmp_path, stores)

    _, _, price_list = transform_products(stores)
    price_list.sort(key=lambda x: (str(x["store_id"]), str(x["product_id"])))
    expected = [[str(row[c]) for c in PRICE_COLUMNS] for row in price_list]
    with open(tmp_path / "prices.csv", newline="") as f:
        written = list(csv.reader(f))
    assert written[0] == PRICE_COLUMNS
    assert written[1:] == expected


def test_xml_texts_do_not_keep_the_document_alive():
    crawler = StudenacCrawler()
    names = [
        names[0] if isinstance(names, list) else names
        for names in crawler.REQUIRED_COLUMNS
    ]
    body = "".join(f"<{n}>1</{n}>" for n in names)
    root = etree.fromstring(f"<Proizvodi><Proizvod>{body}</Proizvod></Proizvodi>")

    product = crawler.parse_xml_product(root[0])

    assert type(product.product_id) is str


def test_identical_xml_products_are_shared():
    crawler = StudenacCrawler()
    names = [
        names[0] if isinstance(names, list) else names
        for names in crawler.REQUIRED_COLUMNS
    ]
    body = "".join(f"<{n}>1</{n}>" for n in names)
    root = etree.fromstring(
        f"<Proizvodi><Proizvod>{body}</Proizvod><Proizvod>{body}</Proizvod></Proizvodi>"
    )

    assert crawler.parse_xml_product(root[0]) is crawler.parse_xml_product(root[1])

