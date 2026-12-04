"""Yerel saat -> UTC dönüşümü (İstanbul, Berlin DST boşluğu/belirsizlik)."""

from __future__ import annotations

import datetime as dt

import pytest

from harita import BirthData, LocalTimeError, local_to_utc, natal_chart
from harita.ephemeris import julian_day_ut

UTC = dt.UTC


def utc(y, mo, d, h, mi=0):
    return dt.datetime(y, mo, d, h, mi, tzinfo=UTC)


def conv(y, mo, d, h, mi, tz, fold=None):
    return local_to_utc(dt.date(y, mo, d), dt.time(h, mi), tz, fold)


@pytest.mark.parametrize(
    "args,expected",
    [
        ((1990, 1, 15, 12, 0), utc(1990, 1, 15, 10)),   # kış: +02
        ((1990, 5, 17, 14, 30), utc(1990, 5, 17, 11, 30)),  # yaz: +03 (EEST)
        ((2015, 7, 1, 12, 0), utc(2015, 7, 1, 9)),       # DST'li dönem
        ((2015, 12, 1, 12, 0), utc(2015, 12, 1, 10)),    # 2015 kış +02
        ((2016, 1, 15, 12, 0), utc(2016, 1, 15, 10)),    # 2016 başı hâlâ +02
        ((2016, 7, 1, 12, 0), utc(2016, 7, 1, 9)),       # +03
        ((2016, 9, 6, 12, 0), utc(2016, 9, 6, 9)),
        ((2016, 9, 8, 12, 0), utc(2016, 9, 8, 9)),       # kalıcı +03 başlangıcı
        ((2016, 12, 15, 12, 0), utc(2016, 12, 15, 9)),   # kışın +03 (eskiden +02 olurdu)
        ((2017, 1, 1, 12, 0), utc(2017, 1, 1, 9)),
        ((2024, 7, 1, 0, 0), utc(2024, 6, 30, 21)),      # gün sınırı geriye kayar
        ((2026, 12, 3, 12, 0), utc(2026, 12, 3, 9)),
    ],
)
def test_istanbul_offsets(args, expected):
    assert conv(*args, "Europe/Istanbul") == expected


def test_istanbul_after_2016_constant_plus3_all_year():
    for month in range(1, 13):
        r = conv(2020, month, 15, 12, 0, "Europe/Istanbul")
        assert r == utc(2020, month, 15, 9), month


def test_istanbul_2015_spring_gap_and_autumn_ambiguity():
    with pytest.raises(LocalTimeError):
        conv(2015, 3, 29, 3, 30, "Europe/Istanbul")   # var olmayan saat
    with pytest.raises(LocalTimeError):
        conv(2015, 11, 8, 3, 30, "Europe/Istanbul")   # belirsiz saat (fold yok)
    assert conv(2015, 11, 8, 3, 30, "Europe/Istanbul", 0) == utc(2015, 11, 8, 0, 30)
    assert conv(2015, 11, 8, 3, 30, "Europe/Istanbul", 1) == utc(2015, 11, 8, 1, 30)


def test_berlin_normal_offsets():
    assert conv(2021, 7, 1, 12, 0, "Europe/Berlin") == utc(2021, 7, 1, 10)
    assert conv(2021, 1, 1, 12, 0, "Europe/Berlin") == utc(2021, 1, 1, 11)


@pytest.mark.parametrize("h,mi", [(2, 0), (2, 30), (2, 59)])
def test_berlin_spring_gap_rejected(h, mi):
    for fold in (None, 0, 1):
        with pytest.raises(LocalTimeError):
            conv(2021, 3, 28, h, mi, "Europe/Berlin", fold)


def test_berlin_around_gap_ok():
    assert conv(2021, 3, 28, 1, 59, "Europe/Berlin") == utc(2021, 3, 28, 0, 59)
    assert conv(2021, 3, 28, 3, 0, "Europe/Berlin") == utc(2021, 3, 28, 1, 0)


def test_berlin_autumn_ambiguous():
    with pytest.raises(LocalTimeError):
        conv(2021, 10, 31, 2, 30, "Europe/Berlin")
    assert conv(2021, 10, 31, 2, 30, "Europe/Berlin", 0) == utc(2021, 10, 31, 0, 30)  # CEST
    assert conv(2021, 10, 31, 2, 30, "Europe/Berlin", 1) == utc(2021, 10, 31, 1, 30)  # CET
    assert conv(2021, 10, 31, 1, 59, "Europe/Berlin") == utc(2021, 10, 30, 23, 59)
    assert conv(2021, 10, 31, 3, 0, "Europe/Berlin") == utc(2021, 10, 31, 2, 0)
    # ambiguity boundaries
    with pytest.raises(LocalTimeError):
        conv(2021, 10, 31, 2, 0, "Europe/Berlin")
    with pytest.raises(LocalTimeError):
        conv(2021, 10, 31, 2, 59, "Europe/Berlin")


def test_fixed_offset_zone_ignores_fold():
    assert conv(2021, 10, 31, 2, 30, "UTC", 1) == utc(2021, 10, 31, 2, 30)
    assert conv(2021, 10, 31, 2, 30, "Asia/Kolkata") == utc(2021, 10, 30, 21, 0)


def test_southern_hemisphere_zone():
    assert conv(2000, 1, 1, 12, 0, "Australia/Sydney") == utc(2000, 1, 1, 1)   # +11
    assert conv(2000, 7, 1, 12, 0, "Australia/Sydney") == utc(2000, 7, 1, 2)   # +10


def test_result_is_utc_aware():
    r = conv(1990, 5, 17, 14, 30, "Europe/Istanbul")
    assert r.tzinfo is not None and r.utcoffset() == dt.timedelta(0)


def test_julian_day_values():
    assert julian_day_ut(utc(2000, 1, 1, 12)) == 2451545.0
    assert julian_day_ut(utc(1970, 1, 1, 0)) == 2440587.5
    j = julian_day_ut(dt.datetime(2000, 1, 1, 12, 0, 15, 500000, tzinfo=UTC))
    assert (j - 2451545.0) * 86400 == pytest.approx(15.5, abs=1e-3)
    # farklı offset'li aware datetime de UTC'ye normalize edilir
    plus3 = dt.datetime(2000, 1, 1, 15, 0, tzinfo=dt.timezone(dt.timedelta(hours=3)))
    assert julian_day_ut(plus3) == 2451545.0


def test_natal_chart_utc_and_jd_consistent():
    c = natal_chart(BirthData(date=dt.date(1990, 5, 17), time=dt.time(14, 30),
                              tz="Europe/Istanbul", latitude=41.02, longitude=40.52))
    assert c.utc_datetime == utc(1990, 5, 17, 11, 30)
    assert c.julian_day_ut == pytest.approx(julian_day_ut(c.utc_datetime))
    # 1990-05-17 12:00 UT = JD 2448029.0 (bilinen: 1990-01-01 0h = 2447892.5 + 136.5)
    assert julian_day_ut(utc(1990, 5, 17, 12)) == pytest.approx(2447892.5 + 136.5)


def test_birthdata_rejects_unknown_tz():
    with pytest.raises(ValueError):
        BirthData(date=dt.date(2000, 1, 1), time=dt.time(0, 0), tz="Mars/Olympus",
                  latitude=0, longitude=0)
