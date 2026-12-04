"""Duman testleri: paket uçtan uca çalışıyor mu? (Doğruluk testleri Tester'ın işi.)"""

import datetime as dt

import pytest

from harita import BirthData, LocalTimeError, natal_chart, transit_calendar


def _birth(**kw):
    base = dict(
        date=dt.date(1990, 5, 17),
        time=dt.time(14, 30),
        tz="Europe/Istanbul",
        latitude=41.02,
        longitude=40.52,
    )
    base.update(kw)
    return BirthData(**base)


def test_natal_and_transit_run():
    chart = natal_chart(_birth())
    assert len(chart.planets) == 11
    assert chart.houses.system == "Placidus" and not chart.houses.fallback_used
    assert len(chart.houses.cusps) == 12
    assert all(1 <= p.house <= 12 for p in chart.planets)
    assert chart.utc_datetime == dt.datetime(1990, 5, 17, 11, 30, tzinfo=dt.UTC)

    days = transit_calendar(chart, dt.date(2026, 12, 1), dt.date(2026, 12, 3))
    assert [d.date for d in days] == [dt.date(2026, 12, d) for d in (1, 2, 3)]
    assert all(len(d.planets) == 11 for d in days)


def test_dst_gap_and_polar_fallback():
    with pytest.raises(LocalTimeError):
        natal_chart(_birth(date=dt.date(2021, 3, 28), time=dt.time(2, 30), tz="Europe/Berlin"))
    polar = natal_chart(_birth(tz="Europe/Oslo", latitude=78.2, longitude=15.6))
    assert polar.houses.system == "Porphyry" and polar.houses.fallback_used
