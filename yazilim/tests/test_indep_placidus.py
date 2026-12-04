"""Bağımsız Placidus ara cusp'ları (11, 12, 2, 3 ve karşıtları 5, 6, 8, 9).

Referans: kendi yarı-yay (semi-arc) iterasyonu. Girdiler bağımsız hesaplanır:
- RAMC: skyfield görünür yıldız zamanı (GAST) + doğu boylamı,
- eğiklik: skyfield ortalama eğiklik + nutasyon (gerçek eğiklik).
Yöntem (Placidus): bir ekliptik noktanın gündüz yarı-yayı DSA = acos(-tan(enlem) tan(dik açıklık)),
gece yarı-yayı NSA = 180 - DSA. Cusp RA'sı:
  11: RAMC + DSA/3   12: RAMC + 2 DSA/3   2: RAMC + DSA + NSA/3   3: RAMC + DSA + 2 NSA/3
RA -> ekliptik boylam (enlem 0): tan(lon) = tan(RA)/cos(eps); dik açıklık sin(d) = sin(eps) sin(lon).
DSA/NSA noktanın kendi dik açıklığına bağlı olduğundan sabit nokta iterasyonu yapılır.
Karşıt cusp'lar: 5 = 11+180, 6 = 12+180, 8 = 2+180, 9 = 3+180.

Ölçülen en büyük fark (aşağıdaki konum/zamanlar): bkz. TOLERANCE_ARCSEC açıklaması.
"""

from __future__ import annotations

import datetime as dt
import math

import pytest

from harita.ephemeris import calc_houses, julian_day_ut

# (ad, enlem, doğu boylamı, UTC zamanı)
CASES = [
    ("Rize", 41.0201, 40.5234, dt.datetime(1990, 5, 15, 9, 30)),
    ("Rize-gece", 41.0201, 40.5234, dt.datetime(2003, 11, 2, 22, 10)),
    ("Istanbul", 41.0082, 28.9784, dt.datetime(1985, 3, 21, 6, 0)),
    ("Istanbul-2026", 41.0082, 28.9784, dt.datetime(2026, 12, 3, 12, 0)),
    ("Sydney", -33.8688, 151.2093, dt.datetime(1978, 7, 4, 1, 15)),
    ("Sydney-2", -33.8688, 151.2093, dt.datetime(2015, 1, 20, 17, 45)),
    ("Helsinki-60.17N", 60.1699, 24.9384, dt.datetime(1999, 6, 21, 3, 0)),
    ("Bergen-60.39N", 60.3913, 5.3221, dt.datetime(1999, 12, 21, 11, 0)),
    ("Quito-0.2S", -0.1807, -78.4678, dt.datetime(2010, 9, 23, 15, 0)),
]


def _ramc_and_eps(jpl, jd_ut: float, lon_east: float) -> tuple[float, float]:
    from skyfield.nutationlib import iau2000b_radians, mean_obliquity

    ts, _eph = jpl
    t = ts.ut1_jd(jd_ut)
    ramc = (t.gast * 15.0 + lon_east) % 360.0
    dpsi, deps = iau2000b_radians(t)
    eps_mean_arcsec = mean_obliquity(t.tdb)
    eps = eps_mean_arcsec / 3600.0 + math.degrees(deps)
    return ramc, eps


def _ra_to_lon(ra: float, eps: float) -> float:
    r, e = math.radians(ra), math.radians(eps)
    return math.degrees(math.atan2(math.sin(r), math.cos(r) * math.cos(e))) % 360.0


def _decl(lon: float, eps: float) -> float:
    return math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(lon)))


def _semi_arc_cusp(ramc: float, eps: float, phi: float, which: int) -> float:
    """which in {11, 12, 2, 3}."""
    t_phi = math.tan(math.radians(phi))
    dsa = 90.0
    lon = 0.0
    for _ in range(200):
        nsa = 180.0 - dsa
        if which == 11:
            ra = ramc + dsa / 3.0
        elif which == 12:
            ra = ramc + 2.0 * dsa / 3.0
        elif which == 2:
            ra = ramc + dsa + nsa / 3.0
        else:
            ra = ramc + dsa + 2.0 * nsa / 3.0
        lon = _ra_to_lon(ra % 360.0, eps)
        x = -t_phi * math.tan(_decl(lon, eps))
        new_dsa = math.degrees(math.acos(max(-1.0, min(1.0, x))))
        if abs(new_dsa - dsa) < 1e-13:
            dsa = new_dsa
            break
        dsa = new_dsa
    return lon


def reference_cusps(ramc: float, eps: float, phi: float) -> dict[int, float]:
    c = {h: _semi_arc_cusp(ramc, eps, phi, h) for h in (11, 12, 2, 3)}
    c[5], c[6], c[8], c[9] = (c[11] + 180) % 360, (c[12] + 180) % 360, (c[2] + 180) % 360, (
        c[3] + 180
    ) % 360
    return c


def _diff_arcsec(a: float, b: float) -> float:
    return ((a - b + 180.0) % 360.0 - 180.0) * 3600.0


# Ölçülen en büyük fark (9 durum x 8 ara cusp): 0.0018 yay-saniyesi (Bergen, ev 12).
# Tolerans = ölçülenin ~10 katı (0.02"); fark kaynağı: paket Moshier-bazlı swisseph evlerini, referans ise
# skyfield GAST + IAU2000B nutasyonunu kullanır (nutasyon modeli ve sidereal time farkları).
TOLERANCE_ARCSEC = 0.02


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[0])
def test_intermediate_cusps_match_semi_arc_iteration(jpl, case):
    name, lat, lon_e, when = case
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    houses = calc_houses(jd, lat, lon_e)
    assert houses.system == "Placidus" and not houses.fallback_used
    ramc, eps = _ramc_and_eps(jpl, jd, lon_e)
    ref = reference_cusps(ramc, eps, lat)
    for h, ref_lon in ref.items():
        d = _diff_arcsec(houses.cusps[h - 1], ref_lon)
        assert abs(d) <= TOLERANCE_ARCSEC, (
            f"{name} ev {h}: paket {houses.cusps[h - 1]:.5f} ref {ref_lon:.5f} fark {d:+.3f}\""
        )


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[0])
def test_angles_consistent_with_reference(jpl, case):
    """Ek: ASC ve MC de aynı RAMC/eğiklikten bağımsız türetilir (kendi formülümüzle)."""
    name, lat, lon_e, when = case
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    houses = calc_houses(jd, lat, lon_e)
    ramc, eps = _ramc_and_eps(jpl, jd, lon_e)
    mc = _ra_to_lon(ramc, eps)
    r, e, p = math.radians(ramc), math.radians(eps), math.radians(lat)
    asc = math.degrees(
        math.atan2(math.cos(r), -(math.sin(r) * math.cos(e) + math.tan(p) * math.sin(e)))
    ) % 360.0
    assert abs(_diff_arcsec(houses.midheaven, mc)) <= TOLERANCE_ARCSEC, name
    assert abs(_diff_arcsec(houses.ascendant, asc)) <= TOLERANCE_ARCSEC, name
    # 4 ana cusp paketin içinde de tutarlı: ev1=ASC, ev4=IC, ev7=DSC, ev10=MC
    assert abs(_diff_arcsec(houses.cusps[0], houses.ascendant)) < 1e-6
    assert abs(_diff_arcsec(houses.cusps[9], houses.midheaven)) < 1e-6
    assert abs(_diff_arcsec(houses.cusps[3], houses.midheaven + 180.0)) < 1e-6
    assert abs(_diff_arcsec(houses.cusps[6], houses.ascendant + 180.0)) < 1e-6


def test_report_max_difference(jpl, capsys):
    worst = 0.0
    worst_at = None
    for name, lat, lon_e, when in CASES:
        jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
        houses = calc_houses(jd, lat, lon_e)
        ramc, eps = _ramc_and_eps(jpl, jd, lon_e)
        for h, ref_lon in reference_cusps(ramc, eps, lat).items():
            d = abs(_diff_arcsec(houses.cusps[h - 1], ref_lon))
            if d > worst:
                worst, worst_at = d, (name, h)
    with capsys.disabled():
        print(f"\n[placidus] en büyük fark {worst:.4f}\" @ {worst_at}")
    assert worst <= TOLERANCE_ARCSEC
