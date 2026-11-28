from crawler.store.geokod import Geokoder


def test_pita_samo_nepoznate_i_pamti(tmp_path):
    kes = tmp_path / "k.csv"
    pitano = []

    def trazi(upit):
        pitano.append(upit)
        return {"Kneza Trpimira 14, Osijek, Hrvatska": (45.56, 18.69),
                "Osijek, Hrvatska": (45.55, 18.69)}.get(upit)

    g = Geokoder(kes, trazi=trazi, pauza=0)
    assert g.tocka("Kneza Trpimira 14", "Osijek") == (45.56, 18.69)
    assert g.tocka("Nepostojeca 1", "Nigdje") is None
    g.spremi()

    g2 = Geokoder(kes, trazi=trazi, pauza=0)
    assert g2.tocka("Kneza Trpimira 14", "Osijek") == (45.56, 18.69)
    assert g2.tocka("Nepostojeca 1", "Nigdje") is None
    assert pitano == [
        "Kneza Trpimira 14, Osijek, Hrvatska",
        "Osijek, Hrvatska",
        "Nepostojeca 1, Nigdje, Hrvatska",
        "Nigdje, Hrvatska",
    ]


def test_grad_kad_ulica_nije_nadena(tmp_path):
    g = Geokoder(tmp_path / "k.csv", trazi=lambda u: (45.0, 18.0) if u == "Osijek, Hrvatska" else None, pauza=0)
    assert g.tocka("Nepostojeca 1", "Osijek") == (45.0, 18.0)


def test_ista_ulica_u_drugom_mjestu_daje_tocku_grada(tmp_path):
    tocke = {"Trg Ante Starcevica 6, Osijek, Hrvatska": (45.687, 18.407),
             "Kapucinska 1, Osijek, Hrvatska": (45.56, 18.68),
             "Osijek, Hrvatska": (45.55, 18.69)}
    g = Geokoder(tmp_path / "k.csv", trazi=tocke.get, pauza=0)
    assert g.tocka("Trg Ante Starcevica 6", "Osijek") == (45.55, 18.69)
    assert g.tocka("Kapucinska 1", "Osijek") == (45.56, 18.68)


def test_grad_prije_istoimenog_sela():
    from crawler.store.geokod import najbolji

    nadeno = [
        {"lat": "45.350", "lon": "13.909", "addresstype": "village"},
        {"lat": "44.990", "lon": "14.902", "addresstype": "town"},
    ]
    assert najbolji(nadeno, grad=True) == (44.990, 14.902)
    assert najbolji(nadeno[:1], grad=True) == (45.350, 13.909)
    assert najbolji([], grad=True) is None


def test_mrezna_greska_se_ne_pamti(tmp_path):
    pokusaji = []

    def trazi(upit):
        pokusaji.append(upit)
        if len(pokusaji) == 1:
            raise OSError("mreza")
        return (45.56, 18.69)

    g = Geokoder(tmp_path / "k.csv", trazi=trazi, pauza=0)
    g._pitaj("Kneza Trpimira 14, Osijek, Hrvatska")
    assert g._pitaj("Kneza Trpimira 14, Osijek, Hrvatska") == (45.56, 18.69)


def test_upit_ulice_ostaje_na_ulici_i_kad_je_grad_medu_pogocima(monkeypatch):
    import crawler.store.geokod as geokod

    pogoci = [
        {"lat": "45.5500", "lon": "18.6926", "addresstype": "road"},
        {"lat": "45.5548", "lon": "18.6953", "addresstype": "city"},
    ]

    class Odgovor:
        def raise_for_status(self):
            pass

        def json(self):
            return pogoci

    monkeypatch.setattr(geokod.httpx, "get", lambda *a, **k: Odgovor())
    assert geokod.nominatim("Kneza Trpimira 14, Osijek, Hrvatska") == (45.55, 18.6926)
    assert geokod.nominatim("Osijek, Hrvatska") == (45.5548, 18.6953)


def test_kes_se_sprema_usput(tmp_path):
    kes = tmp_path / "k.csv"
    g = Geokoder(kes, trazi=lambda u: (45.0, 18.0), pauza=0, spremi_svakih=2)
    g._pitaj("A 1, Osijek, Hrvatska")
    g._pitaj("B 2, Osijek, Hrvatska")
    g._pitaj("C 3, Osijek, Hrvatska")

    def ne_pitaj(upit):
        raise AssertionError(upit)

    g2 = Geokoder(kes, trazi=ne_pitaj, pauza=0)
    assert g2._pitaj("A 1, Osijek, Hrvatska") == (45.0, 18.0)
    assert g2._pitaj("B 2, Osijek, Hrvatska") == (45.0, 18.0)
    assert "C 3, Osijek, Hrvatska" not in g2.poznato
