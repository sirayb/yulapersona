"""Fiyat tablosu ve maliyet hesabı.

Fiyatlar `fiyatlar.json` dosyasından okunur (kod içine gömülmez). Model kaydında açık fiyat varsa o,
yoksa önbellek türleri için tablodaki `cache_carpanlari` x input kullanılır. Model tabloda yoksa
(ve sağlayıcı varsayılanı da yoksa) kullanılan token türleri "eksik" işaretlenir; bilinen kısım döner.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

FIYAT_DOSYASI = Path(__file__).with_name("fiyatlar.json")
TOKEN_TURLERI = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")
_CARPAN_ADI = {
    "cache_read": "cache_read_carpan",
    "cache_write_5m": "cache_write_5m_carpan",
    "cache_write_1h": "cache_write_1h_carpan",
}


@dataclass(frozen=True)
class Maliyet:
    usd: float  # fiyatı bilinen token türlerinin toplamı
    eksik: bool  # en az bir kullanılan token türünün fiyatı bilinmiyor
    eksik_turler: tuple[str, ...] = ()
    kalemler: dict = field(default_factory=dict, compare=False)  # tür -> usd

    def __add__(self, other: "Maliyet") -> "Maliyet":
        turler = tuple(sorted(set(self.eksik_turler) | set(other.eksik_turler)))
        kalem = dict(self.kalemler)
        for k, v in other.kalemler.items():
            kalem[k] = kalem.get(k, 0.0) + v
        return Maliyet(self.usd + other.usd, self.eksik or other.eksik, turler, kalem)


SIFIR = Maliyet(0.0, False)


def fiyatlari_yukle(yol: Path | str | None = None) -> dict:
    with open(yol or FIYAT_DOSYASI, encoding="utf-8") as f:
        return json.load(f)


def model_fiyati(tablo: dict, saglayici: str, model: str) -> dict | None:
    """Modelin fiyat kaydı; yoksa sağlayıcı varsayılanı (ör. ollama = 0); o da yoksa None."""
    kayit = tablo.get("modeller", {}).get(model)
    if kayit is not None:
        return kayit
    return tablo.get("saglayici_varsayilan", {}).get(saglayici)


def birim_fiyat(tablo: dict, fiyat: dict, tur: str) -> float | None:
    """$/1M token. Açık değer yoksa önbellek türleri için çarpan x input."""
    deger = fiyat.get(tur)
    if deger is not None:
        return float(deger)
    carpan = tablo.get("cache_carpanlari", {}).get(_CARPAN_ADI.get(tur, ""))
    if carpan is not None and fiyat.get("input") is not None:
        return float(carpan) * float(fiyat["input"])
    return None


def maliyet_hesapla(
    tablo: dict,
    saglayici: str,
    model: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    cache_write_1h_tokens: int = 0,
    web_arama: int = 0,
) -> Maliyet:
    """`cache_write_tokens` toplam önbellek yazmadır; `cache_write_1h_tokens` bunun 1 saatlik kısmıdır,
    kalanı 5 dakikalık sayılır."""
    cw = cache_write_tokens or 0
    cw1h = min(cache_write_1h_tokens or 0, cw)
    sayilar = {
        "input": input_tokens or 0,
        "output": output_tokens or 0,
        "cache_read": cache_read_tokens or 0,
        "cache_write_5m": cw - cw1h,
        "cache_write_1h": cw1h,
    }
    kayit = model_fiyati(tablo, saglayici, model)
    usd = 0.0
    eksik: list[str] = []
    kalem: dict[str, float] = {}
    if kayit is None:
        eksik.extend(t for t in TOKEN_TURLERI if sayilar[t] > 0)
    else:
        fiyat = kayit
        uzun = kayit.get("uzun_istem")
        if uzun is not None:
            istem = sayilar["input"] + sayilar["cache_read"] + cw
            if istem > uzun["esik_token"]:
                fiyat = uzun
        for tur in TOKEN_TURLERI:
            n = sayilar[tur]
            if n <= 0:
                continue
            birim = birim_fiyat(tablo, fiyat, tur)
            if birim is None:
                eksik.append(tur)
                continue
            kalem[tur] = n * birim / 1_000_000
            usd += kalem[tur]
    web_arama = int(web_arama or 0)
    if web_arama > 0:
        web_fiyati = tablo.get("web_arama", {}).get("usd")
        if web_fiyati is None:
            eksik.append("web_arama")
        else:
            kalem["web_arama"] = web_arama * float(web_fiyati)
            usd += kalem["web_arama"]
    return Maliyet(usd, bool(eksik), tuple(eksik), kalem)
