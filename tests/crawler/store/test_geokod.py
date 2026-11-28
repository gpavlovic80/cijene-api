from crawler.store.geokod import Geokoder


def test_pita_samo_nepoznate_i_pamti(tmp_path):
    kes = tmp_path / "k.csv"
    pitano = []

    def trazi(upit):
        pitano.append(upit)
        return {"Kneza Trpimira 14, Osijek, Hrvatska": (45.56, 18.69)}.get(upit)

    g = Geokoder(kes, trazi=trazi, pauza=0)
    assert g.tocka("Kneza Trpimira 14", "Osijek") == (45.56, 18.69)
    assert g.tocka("Nepostojeca 1", "Osijek") is None
    g.spremi()

    g2 = Geokoder(kes, trazi=trazi, pauza=0)
    assert g2.tocka("Kneza Trpimira 14", "Osijek") == (45.56, 18.69)
    assert pitano == [
        "Kneza Trpimira 14, Osijek, Hrvatska",
        "Nepostojeca 1, Osijek, Hrvatska",
        "Osijek, Hrvatska",
    ]


def test_grad_kad_ulica_nije_nadena(tmp_path):
    g = Geokoder(tmp_path / "k.csv", trazi=lambda u: (45.0, 18.0) if u == "Osijek, Hrvatska" else None, pauza=0)
    assert g.tocka("Nepostojeca 1", "Osijek") == (45.0, 18.0)
