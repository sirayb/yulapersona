"""ASC/MC bağımsız doğrulama (GAST + gerçek eğiklik + standart formül), ev ataması, Porphyry."""

from __future__ import annotations

import bisect
import datetime as dt
import math

import pytest
from skyfield import nutationlib

from harita import BirthData, natal_chart
from harita.ephemeris import calc_houses, calc_planets, house_of, julian_day_ut, sign_of


def ref_asc_mc(ts, jd_ut: float, lat: float, lon: float) -> tuple[float, float]:
    """Standart formül: θ = GAST + λ; MC = atan2(sinθ, cosθ·cosε);
    ASC = atan2(cosθ, −(sinθ·cosε + tanφ·sinε)); ε gerçek eğiklik (nutasyonlu)."""
    t = ts.ut1_jd(jd_ut)
    eps_mean = math.radians(nutationlib.mean_obliquity(t.tdb) / 3600.0)
    _dpsi, deps = nutationlib.iau2000b_radians(t)
    eps = eps_mean + deps
    theta = math.radians((t.gast * 15.0 + lon) % 360.0)
    phi = math.radians(lat)
    mc = math.atan2(math.sin(theta), math.cos(theta) * math.cos(eps))
    asc = math.atan2(
        math.cos(theta), -(math.sin(theta) * math.cos(eps) + math.tan(phi) * math.sin(eps))
    )
    return math.degrees(asc) % 360.0, math.degrees(mc) % 360.0


def _d(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


# (UTC zamanı, enlem, boylam, etiket)
CASES = [
    (dt.datetime(1990, 5, 17, 11, 30), 41.02, 40.52, "Rize"),
    (dt.datetime(2026, 6, 21, 18, 0), 41.0, 29.0, "Istanbul"),
    (dt.datetime(2000, 1, 1, 12, 0), -33.87, 151.21, "Sydney (güney)"),
    (dt.datetime(1975, 12, 25, 3, 15), -34.6, -58.4, "Buenos Aires (güney)"),
    (dt.datetime(1960, 2, 29, 23, 59), 52.52, 13.4, "Berlin"),
]


@pytest.mark.parametrize("when,lat,lon,label", CASES, ids=[c[3] for c in CASES])
def test_asc_mc_vs_independent_formula(jpl, when, lat, lon, label):
    # Ölçülen fark < 0.002"; tolerans 0.05" (yalnızca sayısal gürültü payı).
    ts, _ = jpl
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    h = calc_houses(jd, lat, lon)
    asc, mc = ref_asc_mc(ts, jd, lat, lon)
    assert _d(h.ascendant, asc) * 3600 < 0.05
    assert _d(h.midheaven, mc) * 3600 < 0.05
    # cusp1 = ASC, cusp10 = MC, cusp7 = DSC, cusp4 = IC
    assert _d(h.cusps[0], h.ascendant) < 1e-9
    assert _d(h.cusps[9], h.midheaven) < 1e-6
    assert _d(h.cusps[6], h.ascendant + 180) < 1e-6
    assert _d(h.cusps[3], h.midheaven + 180) < 1e-6


# ---------------------------------------------------------------- ev ataması

WRAP_CUSPS = [350.0, 20.0, 50.0, 80.0, 110.0, 140.0, 170.0, 200.0, 230.0, 260.0, 290.0, 320.0]


@pytest.mark.parametrize(
    "lon,house",
    [
        (355.0, 1), (5.0, 1), (0.0, 1), (359.999, 1), (350.0, 1), (349.999, 12),
        (19.999, 1), (20.0, 2), (319.999, 11), (320.0, 12), (-5.0, 1), (360.0, 1),
        (725.0, 1),
    ],
)
def test_house_of_cusp_wrap(lon, house):
    assert house_of(lon, WRAP_CUSPS) == house


def _indep_house(lon: float, cusps: list[float]) -> int:
    """Bağımsız: ASC'ye göre döndür, artan cusp'larla bisect."""
    rel = [(c - cusps[0]) % 360.0 for c in cusps]
    assert rel == sorted(rel)
    return bisect.bisect_right(rel, (lon - cusps[0]) % 360.0)


def test_planet_houses_sweep_vs_independent():
    """Gün boyu 30 dk adımla: her gezegenin evi bağımsız yöntemle aynı; cusp'lar monoton."""
    base = dt.datetime(2000, 3, 20, 0, 0, tzinfo=dt.UTC)
    for k in range(0, 48, 1):
        when = base + dt.timedelta(minutes=30 * k)
        jd = julian_day_ut(when)
        h = calc_houses(jd, 41.0, 29.0)
        assert not h.fallback_used
        rel = [(c - h.cusps[0]) % 360.0 for c in h.cusps]
        assert rel == sorted(rel) and len(set(rel)) == 12
        for p in calc_planets(jd, h.cusps):
            assert p.house == _indep_house(p.longitude, h.cusps), (when, p.name)


def test_house_wrap_occurs_in_real_chart():
    """ASC 330–360 arasında bir doğum bul: 12→1 sarmasında gezegen gerçekten doğru evde."""
    base = dt.datetime(2000, 3, 20, 0, 0, tzinfo=dt.UTC)
    seen_wrap = False
    for k in range(0, 96):
        jd = julian_day_ut(base + dt.timedelta(minutes=15 * k))
        h = calc_houses(jd, 41.0, 29.0)
        if h.cusps[11] > h.cusps[0]:  # cusp12 > cusp1 sayısal: sarma var
            seen_wrap = True
            for p in calc_planets(jd, h.cusps):
                assert p.house == _indep_house(p.longitude, h.cusps)
    assert seen_wrap, "sarma durumu örneklenemedi"


# ---------------------------------------------------------------- kutup / Porphyry

@pytest.mark.parametrize("lat", [67.0, 70.0, 78.2, 89.0, -70.0, -80.0])
def test_polar_fallback_is_porphyry(lat):
    jd = 2451545.0
    h = calc_houses(jd, lat, 10.0)
    assert h.system == "Porphyry" and h.fallback_used and h.requested_system == "Placidus"
    asc, ic = h.ascendant, (h.midheaven + 180) % 360
    dsc, mc = (asc + 180) % 360, h.midheaven
    arcs = [(asc, ic, 1), (ic, dsc, 4), (dsc, mc, 7), (mc, asc, 10)]
    for start, end, first in arcs:
        third = ((end - start) % 360.0) / 3.0
        assert _d(h.cusps[first - 1], start) < 1e-6
        assert _d(h.cusps[first], start + third) < 1e-6
        assert _d(h.cusps[first + 1], start + 2 * third) < 1e-6


@pytest.mark.parametrize("lat", [0.0, 45.0, 66.0, -45.0, -66.0])
def test_non_polar_uses_placidus(lat):
    h = calc_houses(2451545.0, lat, 10.0)
    assert h.system == "Placidus" and not h.fallback_used


def test_natal_chart_polar_flag_and_houses_valid():
    chart = natal_chart(
        BirthData(date=dt.date(1990, 5, 17), time=dt.time(14, 30), tz="Europe/Oslo",
                  latitude=78.2, longitude=15.6)
    )
    assert chart.houses.fallback_used and chart.houses.system == "Porphyry"
    assert all(1 <= p.house <= 12 for p in chart.planets)


# ---------------------------------------------------------------- burç

def test_sign_of_boundaries():
    assert sign_of(0.0)[0] == "Aries"
    assert sign_of(29.999999)[0] == "Aries"
    assert sign_of(30.0)[0] == "Taurus"
    assert sign_of(359.999)[0] == "Pisces"
    assert sign_of(360.0)[0] == "Aries"
    en, tr, deg = sign_of(215.5)
    assert (en, tr) == ("Scorpio", "Akrep") and deg == pytest.approx(5.5)


def test_sign_of_tiny_negative_longitude():
    assert sign_of(-1e-15)[0] == "Aries"
