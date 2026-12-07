import datetime
import logging
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from time import sleep
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

from crawler.store.cities import _city_map, _key, normalize_city
from crawler.store.geokod import Geokoder
from crawler.store.models import Product, Store

from .base import BaseCrawler, CrawlerBlocked

logger = logging.getLogger(__name__)


class MuellerCrawler(BaseCrawler):
    """
    Crawler for Müller (drugstores).

    Ported from upstream (senko/cijene-api 0e176c2, 2026-12-06). Differences:
    the store address and city come from the file name and the coordinates
    from Nominatim, as for Bipa, because enrichment/stores.csv has no Müller
    rows; the index page is read with crawler.store.mueller_index in this
    Python, not a mueller-index script in PATH.

    One index page links a CSV per store for each day still online. The links
    are signed Google Cloud Storage URLs, valid for 24 hours, so the crawler
    reads the index page on every run.
    """

    CHAIN = "mueller"
    BASE_URL = "https://www.mueller.hr"
    INDEX_URL = BASE_URL + "/usluge/popis-maloprodajnih-cijena/"
    DAY_PATH = "/{date:%Y/%m/%d}/"
    GEO_CACHE = Path(__file__).parents[2] / "enrichment" / "mueller-koordinate.csv"

    # 84698789700_prodavaonica_Zvonimirova 3 Rijeka_4967_cjenik roba_1733_20261126_0609.csv
    FILE_PATTERN = re.compile(
        r"_prodavaonica_(.+)_(\d{4})_cjenik roba_(\d+)_(\d{8})_(\d{4})\.csv$"
    )

    # Testers (0,01-0,03 €), gift card carriers, displays
    MIN_PRICE = Decimal("0.05")

    # TEMPORARY, remove when Müller lets non-browser clients read the index
    # page. See get_links_from_browser.
    INDEX_COMMAND = [sys.executable, "-m", "crawler.store.mueller_index"]
    INDEX_SCRIPT_TIMEOUT = 120

    PRICE_MAP = {
        "price": ("MALOPRODAJNA CIJENA", False),
        "unit_price": ("CIJENA ZA JEDINICU MJERE", False),
        "anchor_price": ("BAZNA CIJENA", False),
    }

    # EAN BARKOD is the same as BARKOD in every row
    FIELD_MAP = {
        "product": ("NAZIV ROBE", True),
        "product_id": ("ŠIFRA", True),
        "brand": ("MARKA", False),
        "quantity": ("NETO KOLIČINA", False),
        "unit": ("JEDINICA MJERE", False),
        "barcode": ("BARKOD", False),
    }

    # DA/NE. There is no separate special price and no name for the sale.
    BOOL_MAP = {
        "on_special": ("POSEBAN OBLIK PRODAJE (DA/NE)", False),
    }

    # Without the flag, sale prices would pass as regular prices.
    REQUIRED_COLUMNS = [
        "NAZIV ROBE",
        "ŠIFRA",
        "MARKA",
        "JEDINICA MJERE",
        "MALOPRODAJNA CIJENA",
        "POSEBAN OBLIK PRODAJE (DA/NE)",
        "BARKOD",
        "BAZNA CIJENA",
    ]

    OPTIONAL_COLUMNS = [
        "NETO KOLIČINA",
        "CIJENA ZA JEDINICU MJERE",
        "EAN BARKOD",
    ]

    def fetch_index(self) -> str | None:
        """Download the index page; None if the bot protection answered."""

        def send() -> str | None:
            logger.debug(f"Fetching {self.INDEX_URL}")
            response = self.client.get(self.INDEX_URL)
            if response.status_code in self.BLOCKED_STATUS:
                return None
            response.raise_for_status()
            return response.text

        return self._with_retry(self.INDEX_URL, send)

    def get_links_from_browser(self) -> list[str]:
        """
        Read the CSV links on the index page with Google Chrome.

        TEMPORARY, remove when Müller lets non-browser clients read the index
        page. Since 2026-11-26 the page answers them with HTTP 403 (Fastly).
        The CSV files are on Google Cloud Storage, without the check. A failed
        run is tried once more.

        Raises:
            CrawlerBlocked: no links in either run
        """
        logger.warning(f"Mueller: HTTP 403 on {self.INDEX_URL}, reading it with Chrome")

        links = self.run_index_script()
        if not links:
            logger.warning("Mueller: trying Chrome again in 15 s")
            sleep(15)
            links = self.run_index_script()

        if not links:
            self.blocked = True
            raise CrawlerBlocked(
                f"{self.CHAIN}: HTTP 403 on {self.INDEX_URL}, and Chrome found no links"
            )

        return links

    def run_index_script(self) -> list[str]:
        """Run mueller_index once and return its links; empty on failure."""
        try:
            result = subprocess.run(
                self.INDEX_COMMAND,
                capture_output=True,
                text=True,
                timeout=self.INDEX_SCRIPT_TIMEOUT,
                check=True,
                cwd=Path(__file__).parents[2],
            )
        except (OSError, subprocess.SubprocessError) as err:
            logger.warning(f"Mueller: mueller_index failed: {err}")
            return []

        links = result.stdout.split()
        if not links:
            logger.warning(f"Mueller: mueller_index found no links: {result.stderr[-500:]}")
        return links

    def get_index_links(self) -> list[str]:
        """Return the URLs of all links on the index page."""
        content = self.fetch_index()
        if content is None:
            return self.get_links_from_browser()

        soup = BeautifulSoup(content, "html.parser")
        return [
            urljoin(self.INDEX_URL, str(link["href"]))
            for link in soup.select("a[href]")
        ]

    def select_files(self, links: list[str], date: datetime.date) -> dict[str, tuple[str, str]]:
        """
        Pick each store's CSV for the date.

        Returns:
            (URL, address from the file name) by store code
        """
        day_path = self.DAY_PATH.format(date=date)
        expected_date = f"{date:%Y%m%d}"

        latest: dict[str, tuple[tuple[str, int], str, str]] = {}
        other_dates = 0
        for url in links:
            path = urlsplit(url).path
            if day_path not in path or not path.endswith(".csv"):
                continue

            filename = unquote(path.rsplit("/", 1)[-1])
            m = self.FILE_PATTERN.search(filename)
            if not m:
                logger.warning(f"Skipping {filename}: unexpected file name")
                continue

            address, store_id, number, file_date, time = m.groups()

            # A day's folder can hold the files of other days: 2026/11/17
            # held 12.11. to 17.11.
            if file_date != expected_date:
                other_dates += 1
                continue

            version = (time, int(number))
            if store_id in latest and version < latest[store_id][0]:
                continue
            latest[store_id] = (version, url, address)

        if other_dates:
            logger.warning(
                f"Mueller: skipped {other_dates} file(s) in {day_path} that are not for {date}"
            )

        return {sid: (url, address) for sid, (_, url, address) in latest.items()}

    @staticmethod
    def split_address(address: str) -> tuple[str, str]:
        """
        Split "Svilajska 31 A Osijek" into ("Svilajska 31 A", "Osijek").

        The city follows the last house number ("bb" for none), and a single
        letter right after the number still belongs to it. A neighbourhood
        after a known city ("Zagreb Buzin") is dropped. "Ul." is spelled out,
        since Nominatim does not find "Ul. Svetog Leopolda Bogdana Mandića 7".
        """
        words = address.split()
        last = max(
            (
                i
                for i, w in enumerate(words[:-1])
                if any(c.isdigit() for c in w) or w.lower() == "bb"
            ),
            default=None,
        )
        if last is None:
            return "", normalize_city(address)
        if last + 2 < len(words) and len(words[last + 1]) == 1 and words[last + 1].isalpha():
            last += 1
        street, city_words = words[: last + 1], words[last + 1 :]

        cities = _city_map()
        n = next(
            (k for k in range(len(city_words), 0, -1) if _key(" ".join(city_words[:k])) in cities),
            len(city_words),
        )
        street_text = re.sub(r"\b([Uu])l\.", r"\1lica", " ".join(street))
        return street_text, normalize_city(" ".join(city_words[:n]))

    def parse_store(self, store_id: str, address: str) -> Store:
        street, city = self.split_address(address)
        return Store(
            chain=self.CHAIN,
            store_id=store_id,
            name="Müller",
            store_type="drogerija",
            city=city,
            street_address=street,
        )

    def fix_product_data(self, data: dict[str, Any]) -> dict[str, Any]:
        on_special = data.pop("on_special", None)
        data["category"] = data.get("category") or ""
        data["quantity"] = data.get("quantity") or ""
        data = super().fix_product_data(data)

        # One price column plus a DA/NE flag: on sale rows the published price
        # is the sale price, and the regular price is not published.
        if on_special:
            data["special_price"] = data["price"]

        # The "BAZNA CIJENA" header states no date
        data["anchor_price_date"] = None
        return data

    def parse_price_list(self, content: str) -> list[Product]:
        # Names and brands contain NUL bytes (3,763 rows in one store on
        # 2026-11-26).
        products = self.parse_csv(content.replace("\x00", ""), delimiter=";")
        kept = [p for p in products if p.price >= self.MIN_PRICE]
        if len(kept) < len(products):
            logger.debug(
                f"Mueller: skipped {len(products) - len(kept)} rows priced below "
                f"{self.MIN_PRICE} € (testers, gift card carriers, displays)"
            )
        return kept

    def get_all_products(self, date: datetime.date) -> list[Store]:
        files = self.select_files(self.get_index_links(), date)
        if not files:
            logger.info(f"No Mueller price list for {date}")
            return []

        stores = []
        geo = Geokoder(self.GEO_CACHE)
        for store_id, (url, address) in sorted(files.items()):
            try:
                store = self.parse_store(store_id, address)
                if store.city:
                    tocka = geo.tocka(store.street_address, store.city)
                    if tocka:
                        store.lat, store.lon = tocka
                store.items = self.parse_price_list(self.fetch_text(url, encodings=["utf-8"]))
            except CrawlerBlocked:
                raise
            except Exception as e:
                logger.error(f"Error processing Mueller store {store_id}: {e}", exc_info=True)
                continue
            stores.append(store)
        geo.spremi()
        return stores


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    crawler = MuellerCrawler()
    stores = crawler.get_all_products(datetime.date.today())
    print(stores[0])
    print(stores[0].items[0])
