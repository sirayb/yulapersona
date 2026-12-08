"""Kart dosyalarının yazımı ve toplu üretim.

Kural: HER KART KENDİ KLASÖRÜNDE. ``<çıktı>/<karakter_id>/`` içine sabit adlı dört dosya yazılır:
``kart.json`` (asıl kayıt), ``kart.html`` (görsel), ``kart.md`` (tablolu metin), ``kart.txt``
(LLM için sıkı metin). Klasörde kart zaten varsa yalnız ``uzerine_yaz=True`` ile ezilir.
Toplu üretimde ``<çıktı>/index.html`` klasörlerdeki kartlara bağlanır.

Toplu girdi satırı: karakter_id, tarih (YYYY-AA-GG), saat (SS:DD), tz, enlem, boylam, cinsiyet;
isteğe bağlı ad (görünen ad), yer, fold (0/1). Aynı girdi her zaman aynı dosyaları üretir.
"""

from __future__ import annotations

import csv
import io
import datetime as dt
import json
import re
from pathlib import Path

from harita.__main__ import parse_time
from harita.models import BirthData

from .gorsel import index_html, kart_html
from .hesap import harita_karti
from .metin import kart_md, kart_metin
from .model import HaritaKarti

ALANLAR = ("karakter_id", "tarih", "saat", "tz", "enlem", "boylam", "cinsiyet")
KART_DOSYALARI = ("kart.json", "kart.html", "kart.md", "kart.txt")
_GUVENLI = re.compile(r"[^A-Za-z0-9_.-]+")


class TopluHata(ValueError):
    pass


def dosya_adi(karakter_id: str) -> str:
    ad = _GUVENLI.sub("_", karakter_id).strip("._")
    if not ad:
        raise TopluHata(f"karakter_id klasör adına çevrilemiyor: {karakter_id!r}")
    return ad


def kart_klasoru(kok: Path, karakter_id: str) -> Path:
    return kok / dosya_adi(karakter_id)


def _var_mi(klasor: Path) -> bool:
    return any((klasor / f).exists() for f in KART_DOSYALARI)


def girdi_oku(path: Path) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        if not isinstance(data, list):
            raise TopluHata("JSON girdi bir liste olmalı.")
        rows = [{k: str(v) for k, v in r.items() if v is not None} for r in data]
    elif path.suffix.lower() == ".csv":
        rows = [dict(r) for r in csv.DictReader(io.StringIO(text, newline=""))]
    else:
        raise TopluHata("Girdi .json ya da .csv olmalı.")
    for i, r in enumerate(rows, 1):
        eksik = [a for a in ALANLAR if not str(r.get(a, "")).strip()]
        if eksik:
            raise TopluHata(f"{i}. satırda eksik alan: {', '.join(eksik)}")
    adlar = [dosya_adi(r["karakter_id"]) for r in rows]
    if len(set(adlar)) != len(adlar):
        raise TopluHata("karakter_id değerleri (klasör adı olarak) benzersiz olmalı.")
    return rows


def satirdan_kart(r: dict[str, str], gun: dt.date | None = None,
                  dogum_yaz: bool = False) -> HaritaKarti:
    fold = (r.get("fold") or "").strip()
    try:
        saat = parse_time(r["saat"])
    except ValueError as exc:
        raise TopluHata(f"{r['karakter_id']}: {exc}") from exc
    birth = BirthData(
        date=dt.date.fromisoformat(r["tarih"].strip()),
        time=saat,
        tz=r["tz"].strip(),
        latitude=float(r["enlem"]),
        longitude=float(r["boylam"]),
        place_name=(r.get("yer") or "").strip() or None,
        fold=int(fold) if fold else None,
    )
    return harita_karti(birth, r["karakter_id"].strip(), r["cinsiyet"].strip(),
                        dogum_yaz=dogum_yaz, gun=gun, ad=(r.get("ad") or "").strip() or None)


def kart_json(k: HaritaKarti) -> str:
    return json.dumps(k.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"


def kart_yaz(k: HaritaKarti, kok: Path, uzerine_yaz: bool = False) -> list[Path]:
    """Kartı ``kok/<karakter_id>/kart.{json,html,md,txt}`` olarak yazar."""
    klasor = kart_klasoru(kok, k.karakter_id)
    if _var_mi(klasor) and not uzerine_yaz:
        raise TopluHata(
            f"{klasor} içinde '{k.karakter_id}' kartı zaten var; ezmek için --uzerine-yaz verin."
        )
    klasor.mkdir(parents=True, exist_ok=True)
    out = []
    for ad, icerik in zip(KART_DOSYALARI,
                          (kart_json(k), kart_html(k), kart_md(k), kart_metin(k))):
        p = klasor / ad
        p.write_text(icerik, encoding="utf-8", newline="\n")
        out.append(p)
    return out


def toplu_uret(girdi: Path, cikti: Path, gun: dt.date | None = None,
               dogum_yaz: bool = False, uzerine_yaz: bool = False) -> list[Path]:
    rows = girdi_oku(girdi)
    if not uzerine_yaz:  # hiçbir şey yazmadan önce çakışmaları bildir
        var = [r["karakter_id"] for r in rows if _var_mi(kart_klasoru(cikti, r["karakter_id"]))]
        if var:
            raise TopluHata(f"Bu kartlar {cikti} içinde zaten var: {', '.join(var)}; "
                            "ezmek için --uzerine-yaz verin.")
    kartlar = [satirdan_kart(r, gun, dogum_yaz) for r in rows]
    cikti.mkdir(parents=True, exist_ok=True)
    yazilan: list[Path] = []
    liste: list[tuple[str, HaritaKarti]] = []
    for k in kartlar:
        yazilan += kart_yaz(k, cikti, uzerine_yaz=True)
        liste.append((f"{dosya_adi(k.karakter_id)}/kart.html", k))
    ip = cikti / "index.html"
    ip.write_text(index_html(liste), encoding="utf-8", newline="\n")
    yazilan.append(ip)
    return yazilan
