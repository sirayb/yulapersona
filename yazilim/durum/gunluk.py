"""Günlük durum: transit→natal açılardan deterministik günlük PAD ve katkı dökümü.

w_k = h(transit)·t(natal)·f(faz)·(1 − orb/orb_max);  v_k = TABLO[transit][sınıf]
PAD_gün = tanh(KAZANC[b]·(baz + Σ w_k·v_k))  (boyut başına)
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Mapping

from harita import TRANSIT_MOON_ORBS, TRANSIT_ORBS, Aspect, NatalChart, transit_day

from .kurallar import (
    ACI_SINIFI,
    BAZ,
    FAZ_AGIRLIK,
    KAZANC,
    KURAL_SURUMU,
    NATAL_AGIRLIK,
    NATAL_DIGER,
    TABLO,
    TRANSIT_AGIRLIK,
)
from .modeller import PAD, GunlukDurum, PADKatki, Vektor


def katki(asp: Aspect, orbs: Mapping[str, float] = TRANSIT_ORBS,
          moon_orbs: Mapping[str, float] = TRANSIT_MOON_ORBS) -> PADKatki | None:
    """Tek açının katkısı; tabloda karşılığı yoksa ya da ağırlık 0 ise None.

    Açı nesnesinde body1 = transit, body2 = natal (harita.transit_day sözleşmesi).
    """
    satir = TABLO.get(asp.body1)
    sinif = ACI_SINIFI.get(asp.type)
    if satir is None or sinif is None:
        return None
    orb_max = (moon_orbs if asp.body1 == "Moon" else orbs).get(asp.type)
    if not orb_max:
        return None
    h = TRANSIT_AGIRLIK.get(asp.body1, 0.0)
    t = NATAL_AGIRLIK.get(asp.body2, NATAL_DIGER)
    f = FAZ_AGIRLIK.get(asp.phase, 1.0) if asp.phase else 1.0
    w = h * t * f * max(0.0, 1.0 - asp.orb / orb_max)
    if w <= 0.0:
        return None
    return PADKatki(transit=asp.body1, natal=asp.body2, aci=asp.type, orb=asp.orb, faz=asp.phase,
                    agirlik=w, vektor=satir[sinif])


def katkilar(acilar: Iterable[Aspect], orbs: Mapping[str, float] = TRANSIT_ORBS,
             moon_orbs: Mapping[str, float] = TRANSIT_MOON_ORBS) -> list[PADKatki]:
    return [k for a in acilar if (k := katki(a, orbs, moon_orbs)) is not None]


def pad_topla(kat: Iterable[PADKatki], baz: Vektor = BAZ) -> PAD:
    toplam = list(baz)
    for k in kat:
        for i in range(3):
            toplam[i] += k.agirlik * k.vektor[i]
    return PAD(p=math.tanh(KAZANC["p"] * toplam[0]), a=math.tanh(KAZANC["a"] * toplam[1]),
               d=math.tanh(KAZANC["d"] * toplam[2]))


def gunluk_durum(karakter_id: str, natal: NatalChart, gun: dt.date) -> GunlukDurum:
    """Karakterin `gun` günündeki durumu (transit yerel 12:00, doğum saat dilimi)."""
    td = transit_day(natal, gun)
    kat = katkilar(td.aspects_to_natal)
    return GunlukDurum(karakter_id=karakter_id, gun=gun, pad=pad_topla(kat), katkilar=kat,
                       kural_surumu=KURAL_SURUMU)
