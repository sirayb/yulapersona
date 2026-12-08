"""CLI: python -m durum {gun, takvim, dagilim}

gun/takvim: kayıtlı karakterin (veri/karakterler/<id>.json) günlük PAD'i ve katkı dökümü (JSON).
dagilim: kural tablosu kalibrasyonu — boyut başına ortalama/std, |x| > 0,9 gün oranı ve
karakterler arası günlük korelasyon. Hedef (tasarım): std 0,2–0,45; |x| > 0,9 gün < %5;
korelasyon düşük. Karakter yerine `--ornek N` ile deterministik kurgusal doğum verisi kullanılabilir.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import statistics
import sys
from itertools import combinations

from harita import BirthData, natal_chart
from harita.__main__ import _date

from .gunluk import gunluk_durum
from .kurallar import KURAL_SURUMU
from .soz import pad_sozel

STD_HEDEF = (0.2, 0.45)
UC_ESIK = 0.9
UC_ORAN_HEDEF = 0.05


def _dogum(karakter_id: str, klasor: str | None) -> BirthData:
    from diyalog.karakter import KarakterKaydi, kayit_yolu  # durum → diyalog bağımlılığı yalnız CLI'de

    yol = kayit_yolu(karakter_id, klasor)
    return KarakterKaydi.model_validate_json(yol.read_text(encoding="utf-8")).dogum


def ornek_dogumlar(n: int, tohum: int = 1046) -> list[tuple[str, BirthData]]:
    """Deterministik kurgusal doğum verileri (1960–2005, İstanbul)."""
    r = random.Random(tohum)
    bas = dt.date(1960, 1, 1)
    out = []
    for i in range(n):
        gun = bas + dt.timedelta(days=r.randrange(0, 365 * 45))
        saat = dt.time(r.randrange(0, 24), r.randrange(0, 60))
        out.append((f"ornek{i + 1}", BirthData(date=gun, time=saat, tz="Europe/Istanbul",
                                               latitude=41.01, longitude=28.98, fold=0)))
    return out


def _gunler(bas: dt.date, bit: dt.date) -> list[dt.date]:
    if bit < bas:
        raise ValueError("bitiş başlangıçtan önce olamaz")
    return [bas + dt.timedelta(days=i) for i in range((bit - bas).days + 1)]


def _pearson(x: list[float], y: list[float]) -> float | None:
    try:
        return statistics.correlation(x, y)
    except statistics.StatisticsError:
        return None


def dagilim(karakterler: list[tuple[str, BirthData]], gunler: list[dt.date]) -> dict:
    seriler: dict[str, dict[str, list[float]]] = {}
    for kid, dogum in karakterler:
        natal = natal_chart(dogum)
        s = {"p": [], "a": [], "d": []}
        for g in gunler:
            pad = gunluk_durum(kid, natal, g).pad
            for b in "pad":
                s[b].append(getattr(pad, b))
        seriler[kid] = s
    rapor: dict = {"kural_surumu": KURAL_SURUMU, "gun_sayisi": len(gunler), "karakterler": {}}
    for kid, s in seriler.items():
        rapor["karakterler"][kid] = {
            b: {"ort": statistics.fmean(v), "std": statistics.pstdev(v),
                "uc_oran": sum(abs(x) > UC_ESIK for x in v) / len(v)} for b, v in s.items()}
    korelasyon = {}
    for b in "pad":
        degerler = [c for k1, k2 in combinations(seriler, 2)
                    if (c := _pearson(seriler[k1][b], seriler[k2][b])) is not None]
        korelasyon[b] = {"ort_mutlak": statistics.fmean(abs(c) for c in degerler) if degerler else None,
                         "en_buyuk": max(degerler, default=None)}
    rapor["karakterler_arasi_korelasyon"] = korelasyon
    tum = {b: [x for s in seriler.values() for x in s[b]] for b in "pad"}
    rapor["toplam"] = {b: {"std": statistics.pstdev(v), "uc_oran": sum(abs(x) > UC_ESIK for x in v) / len(v),
                           "std_hedefte": STD_HEDEF[0] <= statistics.pstdev(v) <= STD_HEDEF[1]}
                       for b, v in tum.items()}
    return rapor


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m durum", description=__doc__)
    alt = ap.add_subparsers(dest="komut", required=True)
    g = alt.add_parser("gun", help="tek gün günlük durum")
    g.add_argument("--karakter-id", required=True)
    g.add_argument("--gun", type=_date, default=None, help="YYYY-AA-GG (vars. bugün)")
    t = alt.add_parser("takvim", help="tarih aralığı günlük PAD (katkısız özet)")
    t.add_argument("--karakter-id", required=True)
    t.add_argument("--baslangic", type=_date, required=True)
    t.add_argument("--bitis", type=_date, required=True)
    d = alt.add_parser("dagilim", help="kural tablosu kalibrasyon istatistikleri")
    d.add_argument("--karakter-id", action="append", default=[])
    d.add_argument("--ornek", type=int, default=0, help="N kurgusal doğum verisi ekle")
    d.add_argument("--baslangic", type=_date, required=True)
    d.add_argument("--bitis", type=_date, required=True)
    for p in (g, t, d):
        p.add_argument("--klasor", default=None, help="karakter kayıt klasörü")
    return ap


def main(argv: list[str] | None = None) -> int:
    for akim in (sys.stdout, sys.stderr):
        if hasattr(akim, "reconfigure"):
            akim.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    try:
        if a.komut == "gun":
            gd = gunluk_durum(a.karakter_id, natal_chart(_dogum(a.karakter_id, a.klasor)),
                              a.gun or dt.date.today())
            veri = gd.model_dump(mode="json")
            veri["sozel"] = pad_sozel(gd.pad)
            print(json.dumps(veri, ensure_ascii=False, indent=2))
        elif a.komut == "takvim":
            natal = natal_chart(_dogum(a.karakter_id, a.klasor))
            for g in _gunler(a.baslangic, a.bitis):
                p = gunluk_durum(a.karakter_id, natal, g).pad
                print(f"{g}  P={p.p:+.3f} A={p.a:+.3f} D={p.d:+.3f}  {pad_sozel(p)}")
        else:
            karakterler = [(k, _dogum(k, a.klasor)) for k in a.karakter_id] + ornek_dogumlar(a.ornek)
            if not karakterler:
                print("Hata: --karakter-id ya da --ornek N verin", file=sys.stderr)
                return 2
            print(json.dumps(dagilim(karakterler, _gunler(a.baslangic, a.bitis)), ensure_ascii=False,
                             indent=2))
    except (OSError, ValueError) as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
