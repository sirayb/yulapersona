"""CLI: python -m harita_karti {uret, toplu}

uret : tek kart -> --cikti-klasoru X ile X/<karakter-id>/kart.{json,html,md,txt}
       (her kart kendi klasöründe), ya da --json / --html (--cikti) / --md / --metin ile tek dosya.
toplu: JSON/CSV listeden her satır için X/<karakter-id>/kart.* ve X/index.html.
Var olan kart klasörü yalnız --uzerine-yaz ile ezilir.
Biçimler: JSON = asıl kayıt; HTML = görsel; MD = tablolu metin; .txt = LLM için sıkı metin.
Doğum verisi kart dosyasına yalnız --dogum-yaz verilirse yazılır (MD/.txt'ye hiç yazılmaz).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from harita.__main__ import _add_birth_args, _date
from harita.ephemeris import EphemerisRangeError, LocalTimeError
from harita.models import BirthData

from .gorsel import kart_html
from .hesap import harita_karti
from .metin import kart_md, kart_metin
from .model import CINSIYET_TR
from .toplu import TopluHata, kart_json, kart_yaz, toplu_uret


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m harita_karti", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    alt = ap.add_subparsers(dest="komut", required=True)

    u = alt.add_parser("uret", help="tek kart üret")
    _add_birth_args(u)
    u.add_argument("--karakter-id", default="karakter")
    u.add_argument("--ad", default=None, help="görünen ad (ör. Şiray); isteğe bağlı")
    u.add_argument("--cinsiyet", choices=list(CINSIYET_TR), required=True)
    u.add_argument("--cikti", "--html", dest="html", type=Path, default=None, help="HTML dosyası")
    u.add_argument("--json", type=Path, default=None, help="kart JSON dosyası (asıl kayıt)")
    u.add_argument("--md", type=Path, default=None, help="Markdown (tablolu) dosyası")
    u.add_argument("--metin", type=Path, default=None, help="LLM için sıkı düz metin dosyası")
    u.add_argument("--cikti-klasoru", type=Path, default=None,
                   help="dört biçimi <klasör>/<karakter-id>/kart.* olarak yaz")
    u.add_argument("--uzerine-yaz", action="store_true", help="var olan kart klasörünü ez")
    u.add_argument("--gun", type=_date, default=None, help="günlük transit paneli YYYY-AA-GG")
    u.add_argument("--dogum-yaz", action="store_true",
                   help="doğum verisini kart JSON'una yaz (vars. yazılmaz, gizlilik)")

    t = alt.add_parser("toplu", help="liste dosyasından çok kart üret")
    t.add_argument("--girdi", type=Path, required=True, help=".json ya da .csv")
    t.add_argument("--cikti", type=Path, required=True, help="çıktı klasörü")
    t.add_argument("--gun", type=_date, default=None)
    t.add_argument("--dogum-yaz", action="store_true")
    t.add_argument("--uzerine-yaz", action="store_true", help="var olan kart klasörlerini ez")
    return ap


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except AttributeError:
        pass
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.komut == "uret" and not any((a.json, a.html, a.md, a.metin, a.cikti_klasoru)):
        ap.error("en az bir çıktı verin: --json, --html/--cikti, --md, --metin, --cikti-klasoru")
    try:
        if a.komut == "uret":
            birth = BirthData(date=a.tarih, time=a.saat, tz=a.tz, latitude=a.enlem,
                              longitude=a.boylam, place_name=a.yer, fold=a.fold)
            k = harita_karti(birth, a.karakter_id, a.cinsiyet, dogum_yaz=a.dogum_yaz, gun=a.gun,
                             ad=a.ad)
            yazilan: list[Path] = []
            if a.cikti_klasoru:
                yazilan += kart_yaz(k, a.cikti_klasoru, uzerine_yaz=a.uzerine_yaz)
            for yol, fn in ((a.json, kart_json), (a.html, kart_html), (a.md, kart_md),
                            (a.metin, kart_metin)):
                if yol:
                    yol.parent.mkdir(parents=True, exist_ok=True)
                    yol.write_text(fn(k), encoding="utf-8", newline="\n")
                    yazilan.append(yol)
            for w in k.meta.uyarilar:
                print(f"Uyarı: {w}", file=sys.stderr)
            for yol in yazilan:
                print(yol)
        else:
            for p in toplu_uret(a.girdi, a.cikti, a.gun, a.dogum_yaz, a.uzerine_yaz):
                print(p)
    except (ValidationError, LocalTimeError, EphemerisRangeError, TopluHata, ValueError,
            OSError) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
