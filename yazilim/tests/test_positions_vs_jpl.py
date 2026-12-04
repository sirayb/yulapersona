"""Gezegen konumları: pyswisseph(Moshier) vs skyfield + JPL DE421 (bağımsız kaynak).

Karşılaştırma: jeosentrik görünür (apparent) ekliptik boylam, tarihin gerçek ekinoksu
ve ekliptiği (skyfield `ecliptic_frame`, nutasyon dahil). Zaman: paket JD(UT) verir;
skyfield'e aynı JD UT1 olarak verilir (ΔT'yi skyfield kendi tablosundan alır).

Ölçülen en büyük farklar (7+ tarih, 1950-2049), açısaniye (UT1 modu):
  Güneş 0.17  Ay 2.53  Merkür 0.33  Venüs 0.25  Mars 0.13  Jüpiter 2.49
  Satürn 0.13  Uranüs 0.29  Neptün 0.97  Plüton 0.57
Ay ve Jüpiter'in büyük değerleri 2049'da ΔT modelleri arasındaki ~3 s farktan ve Moshier
yaklaşıklığından gelir (skyfield ΔT'sini swe.deltat ile eşleyince Ay 0.99", Jüpiter 2.5"
→ Jüpiter farkı ΔT'den değil Moshier/DE421 model farkından). Toleranslar ölçülen en
büyük değerin ~2 katı: kullanım amacı (burç/ev/açı, derece düzeyi) için çok sıkıdır.
"""

from __future__ import annotations

import datetime as dt

import pytest
from skyfield.framelib import ecliptic_frame

from harita.ephemeris import calc_planets, julian_day_ut

# gezegen adı -> (DE421 hedefi, tolerans açısaniye)
TARGETS = {
    "Sun": ("sun", 0.5),
    "Moon": ("moon", 5.0),
    "Mercury": (199, 1.0),
    "Venus": (299, 1.0),
    "Mars": (499, 0.5),
    "Jupiter": ("jupiter barycenter", 5.0),
    "Saturn": ("saturn barycenter", 0.5),
    "Uranus": ("uranus barycenter", 1.0),
    "Neptune": ("neptune barycenter", 2.0),
    "Pluto": ("pluto barycenter", 1.5),
}

DATES_UTC = [
    dt.datetime(1950, 1, 1, 0, 0),
    dt.datetime(1950, 6, 15, 3, 0),
    dt.datetime(1968, 11, 2, 21, 40),
    dt.datetime(1985, 3, 21, 18, 30),
    dt.datetime(2000, 1, 1, 12, 0),
    dt.datetime(2012, 8, 8, 5, 5),
    dt.datetime(2026, 12, 3, 0, 0),
    dt.datetime(2049, 7, 4, 9, 15),
    dt.datetime(2049, 12, 31, 23, 0),
]


def _ref_longitudes(jpl, jd_ut: float) -> dict[str, float]:
    ts, eph = jpl
    t = ts.ut1_jd(jd_ut)
    earth = eph["earth"]
    out = {}
    for name, (target, _tol) in TARGETS.items():
        _lat, lon, _d = earth.at(t).observe(eph[target]).apparent().frame_latlon(ecliptic_frame)
        out[name] = lon.degrees
    return out


def _diff_arcsec(a: float, b: float) -> float:
    return ((a - b + 180.0) % 360.0 - 180.0) * 3600.0


@pytest.mark.parametrize("when", DATES_UTC, ids=lambda d: d.isoformat())
def test_longitudes_match_jpl_de421(jpl, when):
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    ref = _ref_longitudes(jpl, jd)
    ours = {p.name: p.longitude for p in calc_planets(jd)}
    for name, (_t, tol) in TARGETS.items():
        d = _diff_arcsec(ours[name], ref[name])
        assert abs(d) <= tol, f"{name} {when}: fark {d:+.3f}\" > tolerans {tol}\""


def test_j2000_epoch_julian_day_and_sun(jpl):
    """2000-01-01 12:00 UT: JD tam 2451545.0 ve Güneş ~280.37° (bilinen değer)."""
    jd = julian_day_ut(dt.datetime(2000, 1, 1, 12, 0, tzinfo=dt.UTC))
    assert jd == 2451545.0
    sun = next(p for p in calc_planets(jd) if p.name == "Sun")
    assert sun.longitude == pytest.approx(280.37, abs=0.02)


def test_planet_list_and_speed_consistency():
    """Hız alanı, boylamın sayısal türeviyle tutarlı; retrograde işareti hızla uyumlu."""
    jd = julian_day_ut(dt.datetime(2026, 12, 3, 12, 0, tzinfo=dt.UTC))
    h = 0.001
    before = {p.name: p.longitude for p in calc_planets(jd - h)}
    after = {p.name: p.longitude for p in calc_planets(jd + h)}
    now = calc_planets(jd)
    assert [p.name for p in now][:10] == [n for n in TARGETS]
    for p in now:
        numeric = ((after[p.name] - before[p.name] + 180) % 360 - 180) / (2 * h)
        assert p.speed == pytest.approx(numeric, abs=0.02), p.name
        assert p.retrograde == (p.speed < 0)
    sun = next(p for p in now if p.name == "Sun")
    assert 0.9 < sun.speed < 1.1 and not sun.retrograde
