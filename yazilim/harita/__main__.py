"""CLI: python -m harita natal|transit ... (JSON çıktı)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError

from .ephemeris import EphemerisRangeError, LocalTimeError
from .models import BirthData
from .natal import natal_chart
from .transit import transit_calendar


def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def parse_time(s: str) -> dt.time:
    """ISO saat; '24:00' reddedilir.

    Python 3.14 `time.fromisoformat('24:00')` sessizce 00:00 döndürür; doğum saati için bu,
    tarihi bir gün kaydırmadan gece yarısına düşürür ve yanlış harita verir.
    """
    s = s.strip()
    # 'T24:00' (ISO zaman öneki) ve baştaki boşluklar da yakalansın.
    if s.lstrip("Tt ").startswith("24"):
        raise ValueError(
            f"saat {s!r} geçersiz: 24:00 kabul edilmez; gece yarısı için ertesi günün 00:00'ını verin"
        )
    try:
        return dt.time.fromisoformat(s)
    except ValueError as exc:
        raise ValueError(f"saat {s!r} geçersiz (SS:DD bekleniyor)") from exc


def _time(s: str) -> dt.time:
    try:
        return parse_time(s)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _tz_name(s: str) -> str:
    """argparse tipi: geçerli IANA saat dilimi adı."""
    try:
        ZoneInfo(s)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"bilinmeyen IANA saat dilimi: {s!r}") from exc
    return s


def _naive_time(s: str) -> dt.time:
    """argparse tipi: saat dilimi bilgisi içermeyen saat."""
    t = _time(s)
    if t.tzinfo is not None:
        raise argparse.ArgumentTypeError(
            f"saat, saat dilimi/ofset içermemeli ({s!r}); saat dilimini --tz ile verin"
        )
    return t


def _add_birth_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--tarih", type=_date, required=True, help="Doğum tarihi YYYY-AA-GG (yerel)")
    p.add_argument("--saat", type=_naive_time, required=True, help="Doğum saati SS:DD (yerel)")
    p.add_argument("--tz", required=True, help="IANA saat dilimi, ör. Europe/Istanbul")
    p.add_argument("--enlem", type=float, required=True, help="Enlem (kuzey +)")
    p.add_argument("--boylam", type=float, required=True, help="Boylam (doğu +)")
    p.add_argument("--yer", default=None, help="Yer adı (isteğe bağlı)")
    p.add_argument(
        "--fold",
        type=int,
        choices=(0, 1),
        default=None,
        help="DST geri almada iki kez yaşanan saat için: 0=ilk, 1=ikinci",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m harita", description=__doc__)
    sub = parser.add_subparsers(dest="komut", required=True)

    p_natal = sub.add_parser("natal", help="Doğum haritası")
    _add_birth_args(p_natal)

    p_tr = sub.add_parser("transit", help="Transit (günlük gökyüzü) ve transit→natal açılar")
    _add_birth_args(p_tr)
    p_tr.add_argument("--gun", type=_date, default=None, help="Transit günü (varsayılan: bugün)")
    p_tr.add_argument("--bitis", type=_date, default=None, help="Aralık için bitiş günü (dahil)")
    p_tr.add_argument(
        "--transit-saat", type=_naive_time, default=dt.time(12, 0), help="Yerel saat (vars. 12:00)"
    )
    p_tr.add_argument(
        "--transit-tz", type=_tz_name, default=None, help="Transit saat dilimi (vars. doğum saat dilimi)"
    )
    p_tr.add_argument("--natal-dahil", action="store_true", help="Natal haritayı da çıktıya ekle")
    return parser


def main(argv: list[str] | None = None) -> int:
    # argparse hata mesajları (Türkçe) da UTF-8 çıksın diye ayrıştırmadan önce.
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except AttributeError:
        pass
    args = build_parser().parse_args(argv)

    try:
        birth = BirthData(
            date=args.tarih,
            time=args.saat,
            tz=args.tz,
            latitude=args.enlem,
            longitude=args.boylam,
            place_name=args.yer,
            fold=args.fold,
        )
        chart = natal_chart(birth)
        if args.komut == "natal":
            out = chart.model_dump(mode="json")
        else:
            start = args.gun or dt.datetime.now(dt.UTC).astimezone(
                ZoneInfo(args.transit_tz or args.tz)
            ).date()
            end = args.bitis or start
            days = transit_calendar(chart, start, end, args.transit_saat, args.transit_tz)
            out = {
                "birth": birth.model_dump(mode="json"),
                "natal": chart.model_dump(mode="json") if args.natal_dahil else None,
                "days": [d.model_dump(mode="json") for d in days],
            }
    except (ValidationError, LocalTimeError, EphemerisRangeError, ValueError) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2

    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
