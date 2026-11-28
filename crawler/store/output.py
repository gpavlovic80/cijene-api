import re
from csv import DictWriter
from csv import writer as csv_writer
from decimal import Decimal
from logging import getLogger
from os import makedirs
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from common.barcodes import normalize_barcode

from .cities import normalize_city
from .models import Store

logger = getLogger(__name__)

STORE_COLUMNS = [
    "store_id",
    "type",
    "address",
    "city",
    "zipcode",
    "lat",
    "lon",
]

PRODUCT_COLUMNS = [
    "product_id",
    "barcode",
    "name",
    "brand",
    "category",
    "unit",
    "quantity",
]

PRICE_COLUMNS = [
    "store_id",
    "product_id",
    "price",
    "unit_price",
    "best_price_30",
    "anchor_price",
    "special_price",
    "available",
]


def transform_products(
    stores: list[Store],
) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Transform store data into a structured format for CSV export.

    Args:
        stores: List of Store objects containing product data.

    Returns:
        Tuple containing:
            - List of store dictionaries with STORE_COLUMNS
            - List of product dictionaries with PRODUCT_COLUMNS
            - List of price dictionaries with PRICE_COLUMNS
    """
    store_list = []
    product_map = {}
    price_list = []

    for store in stores:
        store_list.append(_store_row(store))
        for product in store.items:
            key = f"{store.chain}:{product.product_id}"
            if key not in product_map:
                product_map[key] = _product_row(key, product)
            price_list.append(_price_row(store, product))

    return store_list, list(product_map.values()), price_list


def _maybe(val: Decimal | None) -> Decimal | str:
    return val if val is not None else ""


def _store_row(store: Store) -> dict:
    return {
        "store_id": store.store_id,
        "type": store.store_type,
        "address": store.street_address,
        "city": normalize_city(store.city),
        "zipcode": store.zipcode or "",
        "lat": "" if store.lat is None else store.lat,
        "lon": "" if store.lon is None else store.lon,
    }


def _product_row(key: str, product) -> dict:
    return {
        "barcode": normalize_barcode(product.barcode) or key,
        "product_id": product.product_id,
        "name": product.product,
        "brand": product.brand,
        "category": product.category,
        "unit": product.unit,
        "quantity": product.quantity,
    }


def _price_row(store: Store, product) -> dict:
    return {
        "store_id": store.store_id,
        "product_id": product.product_id,
        "price": product.price,
        "unit_price": _maybe(product.unit_price),
        "best_price_30": _maybe(product.best_price_30),
        "anchor_price": _maybe(product.anchor_price),
        "special_price": _maybe(product.special_price),
        "available": "" if product.available is None else int(product.available),
    }


def normalize_whitespace(value: str) -> str:
    """
    Normalize whitespace in a string by replacing multiple whitespace
    characters (spaces, tabs, newlines, etc.) with a single space.

    Args:
        value: String to normalize

    Returns:
        String with normalized whitespace
    """
    return re.sub(r"\s+", " ", value)


def save_csv(path: Path, data: list[dict], columns: list[str]):
    """
    Save data to a CSV file.

    Args:
        path: Path to the CSV file.
        data: List of dictionaries containing the data to save.
        columns: List of column names for the CSV file.
    """
    if not data:
        logger.warning(f"No data to save at {path}, skipping")
        return

    if set(columns) != set(data[0].keys()):
        raise ValueError(
            f"Column mismatch: expected {columns}, got {list(data[0].keys())}"
        )
        return

    with open(path, "w", newline="") as f:
        writer = DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in data:
            writer.writerow(
                {
                    k: normalize_whitespace(str(v).strip()) if v is not None else ""
                    for k, v in row.items()
                }
            )


def save_chain(chain_path: Path, stores: list[Store]):
    """
    Save retail chain data to CSV files.

    This function creates a directory for the retail chain and saves:

    * stores.csv - containing store information with STORE_COLUMNS
    * products.csv - containing product information with PRODUCT_COLUMNS
    * prices.csv - containing price information with PRICE_COLUMNS

    Args:
        chain_path: Path to the directory where CSV files will be saved
            (will be created if it doesn't exist).
        stores: List of Store objects containing product data.
    """

    makedirs(chain_path, exist_ok=True)
    store_list, product_list = transform_stores_and_products(stores)

    store_list.sort(key=lambda x: str(x["store_id"]))
    product_list.sort(key=lambda x: str(x["product_id"]))

    save_csv(chain_path / "stores.csv", store_list, STORE_COLUMNS)
    save_csv(chain_path / "products.csv", product_list, PRODUCT_COLUMNS)
    save_prices(chain_path / "prices.csv", stores)


def transform_stores_and_products(
    stores: list[Store],
) -> tuple[list[dict], list[dict]]:
    """Like transform_products, without building one dict per price row."""
    store_list = []
    product_map = {}
    for store in stores:
        store_list.append(_store_row(store))
        for product in store.items:
            key = f"{store.chain}:{product.product_id}"
            if key not in product_map:
                product_map[key] = _product_row(key, product)
    return store_list, list(product_map.values())


def save_prices(path: Path, stores: list[Store]):
    """
    Write prices.csv row by row, in the same order as sorting all price rows
    by (store_id, product_id) would give.

    Building every price row as a dict first cost several GB for the large
    chains (Plodine: 6.2M rows).
    """
    by_store: dict[str, list[Store]] = {}
    for store in stores:
        by_store.setdefault(str(store.store_id), []).append(store)

    if not any(store.items for store in stores):
        logger.warning(f"No data to save at {path}, skipping")
        return

    def cell(v) -> str:
        return normalize_whitespace(str(v).strip()) if v is not None else ""

    formatted: dict[int, list[str]] = {}

    with open(path, "w", newline="") as f:
        writer = csv_writer(f)
        writer.writerow(PRICE_COLUMNS)
        for store_id in sorted(by_store):
            rows = [
                (store, product)
                for store in by_store[store_id]
                for product in store.items
            ]
            rows.sort(key=lambda sp: str(sp[1].product_id))
            for store, product in rows:
                cells = formatted.get(id(product))
                if cells is None:
                    row = _price_row(store, product)
                    cells = [cell(row[c]) for c in PRICE_COLUMNS[1:]]
                    formatted[id(product)] = cells
                writer.writerow([cell(store.store_id), *cells])


def copy_archive_info(path: Path):
    archive_info = open(Path(__file__).parent / "archive-info.txt", "r").read()
    with open(path / "archive-info.txt", "w") as f:
        f.write(archive_info)


def create_archive(path: Path, output: Path):
    """
    Create a ZIP archive of price files for a given date.

    Args:
        path: Path to the directory to archive.
        output: Path to the output ZIP file.
    """
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as zf:
        for file in path.rglob("*"):
            zf.write(file, arcname=file.relative_to(path))
