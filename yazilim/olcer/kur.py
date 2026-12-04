"""USD/TRY kuru: TCMB `today.xml` (USD ForexSelling), SQLite'ta günlük önbellek.

Öncelik: elle geçersiz kılma (OLCER_USD_TRY > yazilim/veri/ayarlar_yerel.json > geriye uyum için
olcer/ayarlar.json `USD_TRY`) > bugün alınmış önbellek > TCMB isteği >
ağ hatasında son bilinen kur (tarihiyle). Hiçbiri yoksa kur yok.
"""

from __future__ import annotations

import math
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable

from .defter import baglan, simdi_utc

TCMB_URL = "https://www.tcmb.gov.tr/kurlar/today.xml"

_SEMA = """
CREATE TABLE IF NOT EXISTS kur (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tcmb_tarih  TEXT NOT NULL,   -- XML kök elemanının Tarih özniteliği (GG.AA.YYYY)
    usd_try     REAL NOT NULL,   -- USD ForexSelling / Unit
    alindi_gun  TEXT NOT NULL,   -- isteğin yapıldığı yerel gün (YYYY-AA-GG)
    alindi_utc  TEXT NOT NULL,
    kaynak      TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Kur:
    deger: float | None
    aciklama: str


def tcmb_ayristir(xml_metni: str | bytes) -> tuple[str, float]:
    """(Tarih özniteliği, USD ForexSelling / Unit). Ondalık ayırıcı nokta."""
    kok = ET.fromstring(xml_metni)
    tarih = kok.get("Tarih")
    if not tarih:
        raise ValueError("TCMB XML: kök elemanda Tarih özniteliği yok")
    for c in kok.iter("Currency"):
        if c.get("CurrencyCode") == "USD":
            satis = (c.findtext("ForexSelling") or "").strip()
            if not satis:
                raise ValueError("TCMB XML: USD ForexSelling boş")
            birim = float((c.findtext("Unit") or "1").strip() or 1)
            return tarih, float(satis) / birim
    raise ValueError("TCMB XML: USD bulunamadı")


def tcmb_indir(url: str = TCMB_URL, zaman_asimi: float = 15) -> bytes:
    istek = urllib.request.Request(url, headers={"User-Agent": "olcer/0.1"})
    with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
        return r.read()


def _son(con, gun: str | None = None):
    if gun:
        return con.execute(
            "SELECT * FROM kur WHERE alindi_gun = ? ORDER BY id DESC LIMIT 1", (gun,)).fetchone()
    return con.execute("SELECT * FROM kur ORDER BY id DESC LIMIT 1").fetchone()


def kur_getir(
    db: Path | str | None = None,
    *,
    elle: float | None = None,
    indir: Callable[[], bytes] | None = None,
    bugun: date | None = None,
) -> Kur:
    if elle is not None:
        if not math.isfinite(elle) or elle <= 0:
            raise ValueError("kur pozitif olmalı")
        return Kur(float(elle), "elle geçersiz kılma (yerel ayar)")
    gun = (bugun or date.today()).isoformat()
    con = baglan(db)
    try:
        con.executescript(_SEMA)
        s = _son(con, gun)
        if s is not None:
            return Kur(s["usd_try"], f"TCMB ForexSelling, tarih {s['tcmb_tarih']} (önbellek)")
        try:
            tarih, deger = tcmb_ayristir((indir or tcmb_indir)())
        except Exception as e:  # ağ / ayrıştırma hatası
            s = _son(con)
            if s is None:
                return Kur(None, f"kur yok (TCMB alınamadı: {type(e).__name__})")
            return Kur(s["usd_try"], f"SON BİLİNEN kur, TCMB tarih {s['tcmb_tarih']} "
                                     f"(bugün alınamadı: {type(e).__name__})")
        con.execute(
            "INSERT INTO kur (tcmb_tarih, usd_try, alindi_gun, alindi_utc, kaynak) VALUES (?,?,?,?,?)",
            (tarih, deger, gun, simdi_utc(), TCMB_URL),
        )
        con.commit()
        return Kur(deger, f"TCMB ForexSelling, tarih {tarih}")
    finally:
        con.close()


def tcmb_tarih_iso(tarih: str) -> str:
    return datetime.strptime(tarih, "%d.%m.%Y").date().isoformat()
