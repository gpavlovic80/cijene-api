import datetime
import logging
import re
from typing import Optional
from urllib.parse import quote, unquote, urljoin

from bs4 import BeautifulSoup

from crawler.store.models import Product, Store

from .base import BaseCrawler, CrawlerBlocked

logger = logging.getLogger(__name__)


class LidlCrawler(BaseCrawler):
    """
    Crawler for Lidl store prices.

    Lidl publishes one CSV per store per day on the price list page on
    www.lidl.hr, keeping roughly the last 30 days. The date and the store
    information are both encoded in the CSV filename, e.g.
    "Supermarket 104_Ulica Dr. Franje Tuđmana_30_10450_Jastrebarsko_1_24.09.2026_7.15h.csv".
    Since 2026-12-02 the filename starts with the company OIB and ends with
    the date and time as digits, e.g.
    "66089976432_Supermarket_274_Ulica benkovačke bojne_1A_23420_Benkovac_cjenik robe_1_20261203_0715.csv".

    Until August 2026 the lists were published as daily ZIPs on
    tvrtka.lidl.hr/cijene; that page is no longer updated.
    """

    CHAIN = "lidl"
    BASE_URL = "https://www.lidl.hr"
    INDEX_URL = f"{BASE_URL}/c/cijene/s10073252"

    # The date embedded in CSV filenames: "..._16.07.2026_7.15h.csv" until
    # 2026-12-01, "..._20261203_0715.csv" since 2026-12-02.
    CSV_DATE_PATTERNS = (
        re.compile(r"_(?P<day>\d{1,2})\.(?P<month>\d{1,2})\.(?P<year>\d{4})_"),
        re.compile(r"_(?P<year>\d{4})(?P<month>\d{2})(?P<day>\d{2})_\d{4}\.csv$"),
    )

    ANCHOR_PRICE_COLUMN = "Sidrena_cijena_na_02.05.2025"

    BASE_UNIT_PATTERN = re.compile(r"\(\s*[\d.,]*\s*([A-Za-z]+)\.?\s*\)\s*$")
    PRICE_MAP = {
        "price": (["MALOPRODAJNA_CIJENA", "MALOPRODAJNA_CIJENA_ROBE"], False),
        "unit_price": (
            [
                "CIJENA_ZA_JEDINICU_MJERE",
                "CIJENA_ZA_JEDINICIN_MJERE",
                "CIJENA_ZA_JEDINICIN_MJERE_ROBE",
            ],
            False,
        ),
        "special_price": ("MPC_ZA_VRIJEME_POSEBNOG_OBLIKA_PRODAJE", False),
        "anchor_price": (ANCHOR_PRICE_COLUMN, False),
        "best_price_30": (
            ["NAJNIZA_CIJENA_U_POSLJ._30_DANA", "NAJNIZA_CIJENA_U_POSLJ_30_DANA"], False
        ),
    }

    FIELD_MAP = {
        "product": (["NAZIV", "NAZIV_ROBE"], False),
        "product_id": (["ŠIFRA", "SIFRA_ROBE"], True),
        "brand": (["MARKA", "MARKA_ROBE"], False),
        "quantity": (["NETO_KOLIČINA", "NETO_KOLICINA"], False),
        "unit": ("JEDINICA_MJERE", False),
        "barcode": (["BARKOD", "BARKOD_ROBE", "EAN_BARKOD_ROBE"], False),
        "category": ("KATEGORIJA_PROIZVODA", False),
    }

    REQUIRED_COLUMNS = [
        ["MALOPRODAJNA_CIJENA", "MALOPRODAJNA_CIJENA_ROBE"],
        [
            "CIJENA_ZA_JEDINICU_MJERE",
            "CIJENA_ZA_JEDINICIN_MJERE",
            "CIJENA_ZA_JEDINICIN_MJERE_ROBE",
        ],
        ["NAZIV", "NAZIV_ROBE"],
        ["ŠIFRA", "SIFRA_ROBE"],
        ["MARKA", "MARKA_ROBE"],
        "JEDINICA_MJERE",
        ["BARKOD", "BARKOD_ROBE"],
    ]

    # Not required by NN 101/2026, so the chain may drop them when it switches.
    OPTIONAL_COLUMNS = [
        ["NETO_KOLIČINA", "NETO_KOLICINA"],
        "KATEGORIJA_PROIZVODA",
        "MPC_ZA_VRIJEME_POSEBNOG_OBLIKA_PRODAJE",
        ["NAJNIZA_CIJENA_U_POSLJ._30_DANA", "NAJNIZA_CIJENA_U_POSLJ_30_DANA"],
        "Sidrena_cijena_na_02.05.2025",
    ]

    ADDRESS_PATTERN = re.compile(
        r"^(?:\d{11}_)?"  # company OIB, since 2026-12-02
        r"(Supermarket)[\s_]+"  # 'Supermarket'
        r"(\d+)_+"  # store number (digits)
        r"([\w._\s-]+?)_+"  # address (lazy match, allows spaces, underscores, dots)
        r"(\d{5})_+"  # ZIP code (5 digits)
        r"([A-ZŠĐČĆŽ_\s-]+?)_"  # city (letters, underscores or spaces, lazy match)
        r".*\.csv",  # the rest
        re.UNICODE | re.IGNORECASE,
    )

    def parse_store_from_filename(self, filename: str) -> Optional[Store]:
        """
        Extract store information from CSV filename using filename parts.

        Args:
            filename: Name of the CSV file with store information

        Returns:
            Store object with parsed store information, or None if parsing fails
        """
        filename = filename.rsplit("/", 1)[-1]
        logger.debug(f"Parsing store information from filename: {filename}")

        try:
            m = self.ADDRESS_PATTERN.match(filename)
            if not m:
                logger.warning(f"Filename doesn't match expected pattern: {filename}")
                return None

            store_type, store_id, address, zipcode, city = m.groups()
            city = city.replace("_", " ")
            address = address.replace("_", " ")

            store = Store(
                chain=self.CHAIN,
                store_id=store_id,
                name=f"Lidl {city}",
                store_type=store_type.lower(),
                city=city.title(),
                street_address=address.strip().title(),
                zipcode=zipcode,
                items=[],
            )

            logger.info(
                f"Parsed store: {store.name}, {store.store_type}, {store.city}, {store.street_address}, {store.zipcode}"
            )
            return store

        except Exception as e:
            logger.error(f"Failed to parse store from filename {filename}: {str(e)}")
            return None

    def parse_csv_row(self, row: dict) -> Product:
        anchor_price = row.get(self.ANCHOR_PRICE_COLUMN, "").strip()
        if "Nije_bilo_u_prodaji" in anchor_price:
            row[self.ANCHOR_PRICE_COLUMN] = None

        unit = (row.get("JEDINICA_MJERE") or "").strip()
        quantity = (row.get("NETO_KOLICINA") or "").strip()
        base = self.BASE_UNIT_PATTERN.search(unit)
        if base and quantity and base.group(1).lower() in ("kg", "l"):
            row["JEDINICA_MJERE"] = f"{quantity}{base.group(1)}"

        return super().parse_csv_row(row)

    def date_from_csv_filename(self, filename: str) -> Optional[datetime.date]:
        """Extract the date embedded in a CSV filename, if present."""
        for pattern in self.CSV_DATE_PATTERNS:
            m = pattern.search(filename)
            if not m:
                continue
            try:
                return datetime.date(int(m["year"]), int(m["month"]), int(m["day"]))
            except ValueError:
                continue
        return None

    def get_index(self, date: datetime.date) -> list[str]:
        """
        Return the URLs of all per-store CSV files for the given date.

        The price list page links each store's CSV individually, for
        roughly the last 30 days. The date is taken from the CSV filename.
        """
        content = self.fetch_text(self.INDEX_URL)
        soup = BeautifulSoup(content, "html.parser")

        urls: list[str] = []
        available: set[datetime.date] = set()
        seen: set[str] = set()
        undated: list[str] = []

        for link in soup.select('a[href$=".csv"]'):
            # Hrefs contain raw spaces and diacritics; normalize the encoding
            href = quote(unquote(str(link["href"])))
            url = urljoin(self.INDEX_URL, href)
            if url in seen:
                continue
            seen.add(url)

            csv_date = self.date_from_csv_filename(unquote(href))
            if csv_date is None:
                logger.debug(f"No date found in CSV link, skipping: {url}")
                undated.append(unquote(href).rsplit("/", 1)[-1])
                continue

            available.add(csv_date)
            if csv_date == date:
                urls.append(url)

        if not urls:
            # Many undated links mean the filename format changed again
            undated_info = (
                f", {len(undated)} link(s) without a date, e.g. {undated[0]!r}"
                if undated
                else ""
            )
            raise ValueError(
                f"No price list found for {date} "
                f"(available: {[d.isoformat() for d in sorted(available)]}"
                f"{undated_info})"
            )

        logger.info(f"Found {len(urls)} store price lists for {date}")
        return urls

    def get_store_prices(self, url: str) -> Optional[Store]:
        """
        Download and parse a single store's CSV price list.

        Returns the store with its products, or None if the store info can't be
        parsed from the filename, the download fails, or the CSV can't be parsed.

        Raises:
            CrawlerBlocked: Upstream is refusing our requests.
        """
        filename = unquote(url).rsplit("/", 1)[-1]
        store = self.parse_store_from_filename(filename)
        if not store:
            logger.warning(f"Skipping CSV {filename} due to store parsing failure")
            return None

        try:
            text = self.fetch_text(url, encodings=["utf-8-sig", "windows-1250"])
        except CrawlerBlocked:
            raise
        except Exception as e:
            logger.error(f"Failed to download {url}: {e}", exc_info=True)
            return None

        headers = text.splitlines()[0] if text else ""
        if "\t" in headers:
            delimiter = "\t"
        elif ";" in headers:
            delimiter = ";"
        elif "," in headers:
            delimiter = ","
        else:
            logger.warning(f"Unknown delimiter in CSV: {filename}; ignoring")
            return None

        try:
            store.items = self.parse_csv(text, delimiter=delimiter)
        except Exception as e:
            logger.error(f"Failed to parse {url}: {e}", exc_info=True)
            return None

        return store

    def get_all_products(self, date: datetime.date) -> list[Store]:
        """
        Main method to fetch and parse all products from Lidl's price lists.

        Args:
            date: The date for which to fetch the price list

        Returns:
            List of Store objects, each containing its products.

        Raises:
            ValueError: If no price lists are found or none can be parsed
        """
        stores = []
        for url in self.get_index(date):
            try:
                store = self.get_store_prices(url)
            except CrawlerBlocked as e:
                logger.error(f"Stopping the Lidl crawl: {e}")
                break
            if store:
                stores.append(store)

        if not stores:
            raise ValueError(f"No valid price list found for {date}")

        return stores


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    crawler = LidlCrawler()
    stores = crawler.get_all_products(datetime.date.today())
    print(stores[0])
    print(stores[0].items[0])
