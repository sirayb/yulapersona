"""Karakter kaydı: doğum verisi + kart yolu + kart türü + kart özeti (hash).

İki kart türü: "harita" (`harita_karti` çıktısı `<klasör>/<id>/kart.json`; ad ve cinsiyet karttan
okunur) ve "persona" (eski LLM persona kartı, `kart uret` çıktısı; karşılaştırma koşulu).
Kart dosyasında doğum verisi yoktur (girdi yalıtımı); günlük durum ve yaş için gereken doğum
verisi `yazilim/veri/karakterler/<id>.json` dosyasında tutulur (git dışı). Kart sabittir:
yüklenirken hash denetlenir, kart değişmişse hata verilir.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from harita import BirthData
from harita_karti.model import HaritaKarti
from kart.sema import KarakterKarti

VARSAYILAN_KLASOR = Path(__file__).resolve().parent.parent / "veri" / "karakterler"
HARITA_KART_DOSYASI = "kart.json"

Kart = KarakterKarti | HaritaKarti


class KarakterKaydi(BaseModel):
    id: str
    dogum: BirthData
    kart_yolu: str
    kart_hash: str
    kart_turu: Literal["harita", "persona"] = "persona"  # alanı olmayan eski kayıtlar persona


def _kimlik_denetle(karakter_id: str) -> None:
    if not re.fullmatch(r"[\w.-]+", karakter_id) or karakter_id in (".", ".."):
        raise ValueError(f"karakter_id dosya adı olarak geçersiz: {karakter_id!r}")


def kayit_yolu(karakter_id: str, klasor: Path | str | None = None) -> Path:
    _kimlik_denetle(karakter_id)
    return (Path(klasor) if klasor else VARSAYILAN_KLASOR) / f"{karakter_id}.json"


def _kart_dosyasi(yol: Path | str) -> Path:
    """Harita kartı klasörü verilirse içindeki kart.json."""
    p = Path(yol)
    return p / HARITA_KART_DOSYASI if p.is_dir() else p


def kart_turu_bul(yol: Path | str) -> str:
    """Kart dosyasının türü: harita kartı (cisimler + evler alanları) ya da persona kartı."""
    veri = json.loads(_kart_dosyasi(yol).read_text(encoding="utf-8"))
    return "harita" if isinstance(veri, dict) and "cisimler" in veri and "evler" in veri else "persona"


def kart_oku(yol: Path | str, kart_turu: str = "persona") -> Kart:
    """Persona: `kart_kaydet` çıktısı ({"kart": …, "meta": …}) ya da düz kart JSON'u.
    Harita: `harita_karti` kart.json'u (ya da onu içeren klasör)."""
    dosya = _kart_dosyasi(yol)
    if kart_turu == "harita":
        return HaritaKarti.model_validate_json(dosya.read_text(encoding="utf-8"))
    if kart_turu != "persona":
        raise ValueError(f"bilinmeyen kart türü: {kart_turu!r}")
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    if isinstance(veri, dict) and "meta" in veri:
        if not veri.get("basarili", True) or veri.get("kart") is None:
            raise ValueError(f"kart dosyası başarısız bir üretim kaydı: {yol}")
        veri = veri["kart"]
    return KarakterKarti.model_validate(veri)


def kart_hash(kart: Kart) -> str:
    metin = json.dumps(kart.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def yas_hesapla(dogum: dt.date, gun: dt.date) -> int:
    """`gun` günündeki tam yaş (yerel takvim; doğum günü o gün dahil)."""
    yas = gun.year - dogum.year - ((gun.month, gun.day) < (dogum.month, dogum.day))
    if yas < 0:
        raise ValueError(f"gün ({gun}) doğumdan ({dogum}) önce")
    return yas


def karakter_ekle(karakter_id: str, dogum: BirthData, kart_dosyasi: Path | str,
                  klasor: Path | str | None = None, *, uzerine_yaz: bool = False,
                  kart_turu: str | None = None) -> KarakterKaydi:
    """`kart_turu` verilmezse kart dosyasından bulunur. Harita kartında ad zorunludur."""
    yol = kayit_yolu(karakter_id, klasor)
    dosya = _kart_dosyasi(kart_dosyasi)
    tur = kart_turu or kart_turu_bul(dosya)
    kart = kart_oku(dosya, tur)
    if isinstance(kart, HaritaKarti) and not kart.ad:
        raise ValueError(f"harita kartında ad yok ({dosya}); kartı ad ile yeniden üretin")
    kayit = KarakterKaydi(id=karakter_id, dogum=dogum, kart_yolu=str(dosya.resolve()),
                          kart_hash=kart_hash(kart), kart_turu=tur)
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w" if uzerine_yaz else "x", encoding="utf-8") as f:
        f.write(kayit.model_dump_json(indent=2))
    return kayit


def karakter_yukle(karakter_id: str, klasor: Path | str | None = None) -> tuple[KarakterKaydi, Kart]:
    yol = kayit_yolu(karakter_id, klasor)
    if not yol.exists():
        raise FileNotFoundError(f"karakter kaydı yok: {yol} (önce 'karakter-ekle')")
    kayit = KarakterKaydi.model_validate_json(yol.read_text(encoding="utf-8"))
    kart = kart_oku(kayit.kart_yolu, kayit.kart_turu)
    if kart_hash(kart) != kayit.kart_hash:
        raise ValueError(f"kart dosyası kayıttan sonra değişmiş (hash uyuşmuyor): {kayit.kart_yolu}")
    return kayit, kart
