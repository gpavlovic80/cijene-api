import datetime
import logging
import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from crawler.store.cities import _city_map, _key, normalize_city
from crawler.store.geokod import Geokoder
from crawler.store.models import Product, Store

from .base import BaseCrawler

logger = logging.getLogger(__name__)

LABEL = re.compile(r"\]_(PRODAVAONICA .+? P-(\d+))_ROBA_")
RETAIL_PRICE = 5


def _zero_price(row: str) -> bool:
    fields = row.split(";")
    if len(fields) <= RETAIL_PRICE:
        return False
    try:
        return float(fields[RETAIL_PRICE].replace(".", "").replace(",", ".") or 0) == 0
    except ValueError:
        return False


class BipaCrawler(BaseCrawler):
    CHAIN = "bipa"
    BASE_URL = "https://bipa.hr"
    INDEX_URL = f"{BASE_URL}/cjenici/"
    GEO_CACHE = Path(__file__).parents[2] / "enrichment" / "bipa-koordinate.csv"

    PRICE_MAP = {
        "price": ("retail_price", True),
        "unit_price": ("price_per_uom", False),
        "anchor_price": ("anchor_price", False),
    }
    FIELD_MAP = {
        "product": ("article_name", True),
        "product_id": ("code", True),
        "brand": ("brand", False),
        "unit": ("unit_of_measure", False),
        "barcode": ("barcode", False),
        "special_sale_type": ("promo_name", False),
        "anchor_price_date": ("anchor_date", False),
    }
    BOOL_MAP = {
        "available": ("availability", False),
    }
    ENCODING = "iso-8859-2"
    REQUIRED_COLUMNS = ["code", "article_name", "retail_price", "barcode", "availability"]
    OPTIONAL_COLUMNS = ["brand", "unit_of_measure", "price_per_uom", "anchor_price", "promo_name"]

    def list_store_files(self, html: str, date: datetime.date) -> list[tuple[str, str]]:
        day = f"/csv/{date.isoformat()}/"
        out = []
        for a in BeautifulSoup(html, "html.parser").select("a[href$='.csv']"):
            href = a.get("href")
            if not isinstance(href, str) or day not in href:
                continue
            m = LABEL.search(" ".join(a.get_text().split()))
            if m:
                out.append((href, m.group(1)))
        return out

    def parse_store_label(self, label: str) -> Store:
        m = re.match(r"PRODAVAONICA (.+) P-(\d+)$", label)
        if not m:
            raise ValueError(f"Unknown Bipa store label: {label}")
        words, store_id = m.group(1).split(), m.group(2)
        cities = _city_map()
        n = next(
            (k for k in range(min(4, len(words) - 1), 0, -1) if _key(" ".join(words[:k])) in cities),
            None,
        )
        if n is None:
            logger.warning(f"Bipa: city not recognised in '{label}', using the first word")
            n = 1
        return Store(
            chain=self.CHAIN,
            store_id=store_id,
            name="Bipa",
            store_type="drogerija",
            city=normalize_city(" ".join(words[:n])),
            street_address=" ".join(w.capitalize() if w.isalpha() else w for w in words[n:]),
        )

    def parse_price_list(self, text: str) -> list[Product]:
        lines = text.splitlines()
        if len(lines) > 1 and lines[1].lower().startswith("filiale;"):
            lines = lines[1:]
        rows = [l.split(";", 1)[1] if ";" in l else l for l in lines]
        priced = rows[:1] + [r for r in rows[1:] if not _zero_price(r)]
        if len(priced) < len(rows):
            logger.debug(f"Bipa: skipped {len(rows) - len(priced)} rows without a price")
        return self.parse_csv("\n".join(priced), delimiter=";")

    def parse_price_bytes(self, raw: bytes) -> list[Product]:
        return self.parse_price_list(raw.decode(self.ENCODING))

    def fix_product_data(self, data: dict[str, Any]) -> dict[str, Any]:
        data["quantity"] = data.get("quantity") or ""
        data["category"] = data.get("category") or ""
        data["special_sale_type"] = data.get("special_sale_type") or None
        return super().fix_product_data(data)

    def get_all_products(self, date: datetime.date) -> list[Store]:
        files = self.list_store_files(self.fetch_text(self.INDEX_URL), date)
        if not files:
            logger.info(f"Bipa: no price lists for {date}")
            return []
        stores = []
        geo = Geokoder(self.GEO_CACHE)
        for url, label in files:
            try:
                store = self.parse_store_label(label)
                tocka = geo.tocka(store.street_address, store.city)
                if tocka:
                    store.lat, store.lon = tocka
                store.items = self.parse_price_list(self.fetch_text(url, encodings=[self.ENCODING]))
            except Exception as err:
                logger.warning(f"Bipa: skipping {label}: {err}")
                continue
            stores.append(store)
        geo.spremi()
        return stores
