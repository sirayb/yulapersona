"""Karakter kaydı: doğum verisi + kart yolu + kart özeti (hash).

Kart dosyasında doğum verisi yoktur (girdi yalıtımı); günlük durum için gereken doğum verisi
`yazilim/veri/karakterler/<id>.json` dosyasında tutulur (git dışı). Kart sabittir: yüklenirken
hash denetlenir, kart değişmişse hata verilir.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel

from harita import BirthData
from kart.sema import KarakterKarti

VARSAYILAN_KLASOR = Path(__file__).resolve().parent.parent / "veri" / "karakterler"


class KarakterKaydi(BaseModel):
    id: str
    dogum: BirthData
    kart_yolu: str
    kart_hash: str


def _kimlik_denetle(karakter_id: str) -> None:
    if not re.fullmatch(r"[\w.-]+", karakter_id) or karakter_id in (".", ".."):
        raise ValueError(f"karakter_id dosya adı olarak geçersiz: {karakter_id!r}")


def kayit_yolu(karakter_id: str, klasor: Path | str | None = None) -> Path:
    _kimlik_denetle(karakter_id)
    return (Path(klasor) if klasor else VARSAYILAN_KLASOR) / f"{karakter_id}.json"


def kart_oku(yol: Path | str) -> KarakterKarti:
    """`kart_kaydet` çıktısı ({"kart": …, "meta": …}) ya da düz kart JSON'u."""
    veri = json.loads(Path(yol).read_text(encoding="utf-8"))
    if isinstance(veri, dict) and "meta" in veri:
        if not veri.get("basarili", True) or veri.get("kart") is None:
            raise ValueError(f"kart dosyası başarısız bir üretim kaydı: {yol}")
        veri = veri["kart"]
    return KarakterKarti.model_validate(veri)


def kart_hash(kart: KarakterKarti) -> str:
    metin = json.dumps(kart.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def karakter_ekle(karakter_id: str, dogum: BirthData, kart_dosyasi: Path | str,
                  klasor: Path | str | None = None, *, uzerine_yaz: bool = False) -> KarakterKaydi:
    yol = kayit_yolu(karakter_id, klasor)
    kart = kart_oku(kart_dosyasi)
    kayit = KarakterKaydi(id=karakter_id, dogum=dogum, kart_yolu=str(Path(kart_dosyasi).resolve()),
                          kart_hash=kart_hash(kart))
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w" if uzerine_yaz else "x", encoding="utf-8") as f:
        f.write(kayit.model_dump_json(indent=2))
    return kayit


def karakter_yukle(karakter_id: str, klasor: Path | str | None = None) -> tuple[KarakterKaydi, KarakterKarti]:
    yol = kayit_yolu(karakter_id, klasor)
    if not yol.exists():
        raise FileNotFoundError(f"karakter kaydı yok: {yol} (önce 'karakter-ekle')")
    kayit = KarakterKaydi.model_validate_json(yol.read_text(encoding="utf-8"))
    kart = kart_oku(kayit.kart_yolu)
    if kart_hash(kart) != kayit.kart_hash:
        raise ValueError(f"kart dosyası kayıttan sonra değişmiş (hash uyuşmuyor): {kayit.kart_yolu}")
    return kayit, kart
