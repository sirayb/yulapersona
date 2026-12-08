"""Olay geri çağırma: zayıflama, ilgi ve puan.

R = exp(−Δt/S), S = 1 + 6·önem (gün), Δt = gün farkı + tur farkı/8 (≥ 0)
ilgi = min(1, Jaccard(anahtarlar) + 0,5·[aynı uyaran])
puan = 0,4·R + 0,3·önem + 0,3·ilgi;  en iyi 2, puan ≥ 0,35, son 3 turun olayları hariç.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Sequence

from .olay import Olay

EN_COK = 2
ESIK = 0.35
SON_TUR_HARIC = 3
TUR_PER_GUN = 8
AYNI_UYARAN_PAYI = 0.5


def gecen_sure(olay_gun: dt.date, olay_tur: int, gun: dt.date, tur: int) -> float:
    return max(0.0, (gun - olay_gun).days + (tur - olay_tur) / TUR_PER_GUN)


def zayiflama(onem: float, sure: float) -> float:
    return math.exp(-sure / (1.0 + 6.0 * onem))


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    a, b = set(a), set(b)
    birlesim = a | b
    return len(a & b) / len(birlesim) if birlesim else 0.0


def ilgi(olay_anahtar: Sequence[str], mesaj_anahtar: Sequence[str], olay_uyaran: str,
         uyaran: str) -> float:
    return min(1.0, jaccard(olay_anahtar, mesaj_anahtar)
               + (AYNI_UYARAN_PAYI if olay_uyaran == uyaran else 0.0))


def puan(olay: Olay, gun: dt.date, tur: int, mesaj_anahtar: Sequence[str], uyaran: str) -> float:
    r = zayiflama(olay.onem, gecen_sure(olay.gun, olay.tur_sira, gun, tur))
    return 0.4 * r + 0.3 * olay.onem + 0.3 * ilgi(olay.anahtarlar, mesaj_anahtar, olay.uyaran, uyaran)


def geri_cagir(olaylar: Iterable[Olay], gun: dt.date, tur: int, mesaj_anahtar: Sequence[str],
               uyaran: str, *, en_cok: int = EN_COK, esik: float = ESIK,
               son_tur_haric: int = SON_TUR_HARIC) -> list[tuple[Olay, float]]:
    """(olay, puan) listesi, puana göre azalan (eşitlikte eski olay önce). Aynı gündeki son
    `son_tur_haric` turun olayları (zaten bugünkü geçmişte) hariç."""
    adaylar = []
    for o in olaylar:
        if o.gun == gun and tur - o.tur_sira <= son_tur_haric:
            continue
        p = puan(o, gun, tur, mesaj_anahtar, uyaran)
        if p >= esik:
            adaylar.append((o, p))
    adaylar.sort(key=lambda x: (-x[1], x[0].gun, x[0].tur_sira, x[0].id or 0))
    return adaylar[:en_cok]
