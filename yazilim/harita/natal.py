"""Natal harita birleştirici."""

from __future__ import annotations

from collections.abc import Mapping

from .aspects import NATAL_ORBS, natal_aspects
from .ephemeris import birth_to_jd, calc_houses, calc_planets
from .models import BirthData, NatalChart


def natal_chart(birth: BirthData, orbs: Mapping[str, float] = NATAL_ORBS) -> NatalChart:
    utc, jd = birth_to_jd(birth)
    houses = calc_houses(jd, birth.latitude, birth.longitude)
    planets = calc_planets(jd, houses.cusps)
    return NatalChart(
        birth=birth,
        utc_datetime=utc,
        julian_day_ut=jd,
        planets=planets,
        houses=houses,
        aspects=natal_aspects(planets, orbs),
    )
