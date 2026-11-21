from decimal import Decimal

from crawler.store.base import BaseCrawler


def test_kaufland_zvjezdica_i_crtica():
    assert BaseCrawler.parse_price("*9.00") == Decimal("9.00")
    assert BaseCrawler.parse_price("7.-") == Decimal("7.00")
    assert BaseCrawler.parse_price("104.-") == Decimal("104.00")


def test_stari_oblici_ostaju():
    assert BaseCrawler.parse_price("1,99") == Decimal("1.99")
    assert BaseCrawler.parse_price("1.234,56") == Decimal("1234.56")
    assert BaseCrawler.parse_price("", required=False) is None
