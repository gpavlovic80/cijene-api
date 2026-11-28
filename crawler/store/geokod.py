import csv
import logging
import time
from pathlib import Path
from typing import Callable, Optional

import httpx

logger = logging.getLogger(__name__)

URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "cijene-api-crawler/1.0"

Tocka = Optional[tuple[float, float]]


def nominatim(upit: str) -> Tocka:
    r = httpx.get(
        URL,
        params={"q": upit, "format": "json", "limit": 1, "countrycodes": "hr"},
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    r.raise_for_status()
    nadeno = r.json()
    return (float(nadeno[0]["lat"]), float(nadeno[0]["lon"])) if nadeno else None


class Geokoder:
    def __init__(self, kes: Path, trazi: Callable[[str], Tocka] = nominatim, pauza: float = 1.1):
        self.kes, self.trazi, self.pauza = Path(kes), trazi, pauza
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
        return self.poznato[upit]

    def tocka(self, ulica: str, grad: str) -> Tocka:
        return self._pitaj(f"{ulica}, {grad}, Hrvatska") or self._pitaj(f"{grad}, Hrvatska")

    def spremi(self) -> None:
        self.kes.parent.mkdir(parents=True, exist_ok=True)
        with self.kes.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["upit", "lat", "lon"])
            for upit in sorted(self.poznato):
                t = self.poznato[upit]
                w.writerow([upit, t[0] if t else "", t[1] if t else ""])
