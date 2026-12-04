"""Transit (günlük gökyüzü) hesabı: transit konumları ve transit→natal açılar."""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from types import MappingProxyType
from zoneinfo import ZoneInfo

from .aspects import ASPECT_ANGLES, find_aspect
from .ephemeris import calc_planets, house_of, julian_day_ut, local_to_utc
from .models import NatalChart, TransitDay

# Transit→natal varsayılan orblar (natal'den dar); salt okunur.
TRANSIT_ORBS: Mapping[str, float] = MappingProxyType({kind: 2.0 for kind in ASPECT_ANGLES})
# Ay günde ~12–15° ilerler; günde tek anlık görüntüde temasları kaçırmamak için
# daha geniş tutulur (yaklaşık yarım günlük hareket). Yapılandırılabilir.
TRANSIT_MOON_ORBS: Mapping[str, float] = MappingProxyType({kind: 6.0 for kind in ASPECT_ANGLES})

DEFAULT_TRANSIT_TIME = dt.time(12, 0)


def transit_day(
    natal: NatalChart,
    day: dt.date,
    local_time: dt.time = DEFAULT_TRANSIT_TIME,
    tz_name: str | None = None,
    orbs: Mapping[str, float] = TRANSIT_ORBS,
    moon_orbs: Mapping[str, float] = TRANSIT_MOON_ORBS,
) -> TransitDay:
    """Verilen yerel gün/saat için transit konumları ve transit→natal açılar.

    tz_name verilmezse natal saat dilimi kullanılır. Natal noktalar sabit
    (hız 0) kabul edilerek yaklaşan/ayrılan belirlenir. Belirsiz DST saatinde
    fold=0 (ilk geçiş) seçilir; varsayılan 12:00 DST geçişine denk gelmez.
    """
    tz = tz_name or natal.birth.tz
    utc = local_to_utc(day, local_time, tz, fold=0)
    jd = julian_day_ut(utc)
    planets = calc_planets(jd)
    for p in planets:
        p.house = house_of(p.longitude, natal.houses.cusps)

    aspects = []
    for tp in planets:
        tp_orbs = moon_orbs if tp.name == "Moon" else orbs
        for np_ in natal.planets:
            asp = find_aspect(tp, np_, tp_orbs, speed2_override=0.0)
            if asp is not None:
                aspects.append(asp)
    aspects.sort(key=lambda a: a.orb)

    return TransitDay(
        date=day,
        local_datetime=utc.astimezone(ZoneInfo(tz)),
        utc_datetime=utc,
        julian_day_ut=jd,
        planets=planets,
        aspects_to_natal=aspects,
    )


def transit_calendar(
    natal: NatalChart,
    start: dt.date,
    end: dt.date,
    local_time: dt.time = DEFAULT_TRANSIT_TIME,
    tz_name: str | None = None,
    orbs: Mapping[str, float] = TRANSIT_ORBS,
    moon_orbs: Mapping[str, float] = TRANSIT_MOON_ORBS,
) -> list[TransitDay]:
    """start..end (dahil) her gün için bir TransitDay."""
    if end < start:
        raise ValueError("Bitiş tarihi başlangıçtan önce olamaz.")
    days = (end - start).days + 1
    return [
        transit_day(natal, start + dt.timedelta(days=i), local_time, tz_name, orbs, moon_orbs)
        for i in range(days)
    ]
