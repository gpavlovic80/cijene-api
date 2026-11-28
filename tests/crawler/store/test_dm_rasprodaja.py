from crawler.store.dm import DmCrawler

ZAGLAVLJE = (
    "naziv;šifra;marka;neto količina;jedinica mjere;maloprodajna cijena;"
    "poseban oblik prodaje;cijena za jedinicu mjere;barkod;EAN barkod robe;bazna cijena"
)


def test_rasprodaja_se_preskace():
    tekst = "\n".join(
        [
            ZAGLAVLJE,
            "Kalodont zub.pasta Herbal 75 ml;2383982;KALODONT;0,075;l;0,25;Rasprodaja;3,33;3850105142764;X;1,75",
            "Kalodont zub.pasta Whitening 75 ml;2322406;KALODONT;0,075;l;1,70;;22,67;3850105143082;X;1,70",
        ]
    )

    artikli = DmCrawler().parse_price_list(tekst)

    assert [a.product_id for a in artikli] == ["2322406"]


def test_bez_stupca_rasprodaje_sve_ostaje():
    tekst = "\n".join(
        [
            "naziv;šifra;marka;neto količina;jedinica mjere;maloprodajna cijena;cijena za jedinicu mjere;barkod",
            "Kalodont zub.pasta Whitening 75 ml;2322406;KALODONT;0,075;l;1,70;22,67;3850105143082",
        ]
    )

    assert [a.product_id for a in DmCrawler().parse_price_list(tekst)] == ["2322406"]
