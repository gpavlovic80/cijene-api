import csv
import logging
import math
import time
from pathlib import Path
from typing import Callable, Optional

import httpx

logger = logging.getLogger(__name__)

URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "cijene-api-crawler/1.0"
MAX_KM_FROM_CITY = 15

Tocka = Optional[tuple[float, float]]


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    dlat = math.radians(a[0] - b[0])
    dlon = math.radians(a[1] - b[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371 * math.hypot(dlat, dlon)


def nominatim(upit: str) -> Tocka:
    r = httpx.get(
        URL,
        params={"q": upit, "format": "json", "limit": 5, "countrycodes": "hr"},
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    r.raise_for_status()
    return najbolji(r.json(), grad=upit.count(",") == 1)


def najbolji(nadeno: list[dict], grad: bool) -> Tocka:
    if not nadeno:
        return None
    if not grad:
        return (float(nadeno[0]["lat"]), float(nadeno[0]["lon"]))
    n = next((n for n in nadeno if n.get("addresstype") in ("city", "town")), nadeno[0])
    return (float(n["lat"]), float(n["lon"]))


class Geokoder:
    def __init__(
        self,
        kes: Path,
        trazi: Callable[[str], Tocka] = nominatim,
        pauza: float = 1.1,
        spremi_svakih: int = 50,
    ):
        self.kes, self.trazi, self.pauza = Path(kes), trazi, pauza
        self.spremi_svakih, self.novih = spremi_svakih, 0
        self.poznato: dict[str, Tocka] = {}
        if self.kes.exists():
            with self.kes.open(encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    self.poznato[r["upit"]] = (float(r["lat"]), float(r["lon"])) if r["lat"] else None

    def _pitaj(self, upit: str) -> Tocka:
        if upit not in self.poznato:
            try:
                self.poznato[upit] = self.trazi(upit)
            except Exception as err:
                logger.warning(f"geokod: '{upit}' failed: {err}")
                return None
            finally:
                time.sleep(self.pauza)
            self.novih += 1
            if self.novih % self.spremi_svakih == 0:
                self.spremi()
        return self.poznato[upit]

    def tocka(self, ulica: str, grad: str) -> Tocka:
        adresa = self._pitaj(f"{ulica}, {grad}, Hrvatska")
        centar = self._pitaj(f"{grad}, Hrvatska")
        if adresa and centar and km(adresa, centar) > MAX_KM_FROM_CITY:
            logger.warning(f"geokod: '{ulica}, {grad}' is {km(adresa, centar):.0f} km from the city, using the city")
            return centar
        return adresa or centar

    def spremi(self) -> None:
        self.kes.parent.mkdir(parents=True, exist_ok=True)
        with self.kes.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["upit", "lat", "lon"])
            for upit in sorted(self.poznato):
                t = self.poznato[upit]
                w.writerow([upit, t[0] if t else "", t[1] if t else ""])
