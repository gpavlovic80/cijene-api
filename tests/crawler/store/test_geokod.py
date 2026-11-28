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
