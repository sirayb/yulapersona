"""Bağımsız faz (applying/separating/exact) doğrulaması.

Yöntem: paketin formülü kopyalanmaz. Gerçek zaman ilerletmesi yapılır:
calc_planets(jd +/- h) ile geçen transit gezegen ile (sabit) natal nokta arasındaki
"tam açıya uzaklık" (orb) ölçülür; orb zamanla gerçekten azalıyorsa "applying",
artıyorsa "separating" beklenir. |orb| < 0.01 derece ise "exact" beklenir
(geliştiricinin yeni tanımı; bu aralıkta zaman ilerletmesiyle işaret ayırt edilmez).

Kurulum: natal nokta, transit gezegenin o anki konumuna göre tam açıdan s derece
önce/sonra olacak şekilde yerleştirilir.
"""

from __future__ import annotations

import datetime as dt

import pytest

from harita.aspects import ASPECT_ANGLES, angular_distance, find_aspect, natal_aspects
from harita.ephemeris import calc_planets, julian_day_ut

ORBS_WIDE = {k: 8.0 for k in ASPECT_ANGLES}


def _planet(jd: float, name: str):
    return next(p for p in calc_planets(jd) if p.name == name)


def _orb(lon1: float, lon2: float, exact: float) -> float:
    return abs(angular_distance(lon1, lon2) - exact)


def _truth_phase(jd: float, name: str, natal_lon: float, exact: float, h: float) -> str:
    """Gerçek zaman ilerletmesi: transit gezegen jd+/-h, natal sabit."""
    before = _orb(_planet(jd - h, name).longitude, natal_lon, exact)
    after = _orb(_planet(jd + h, name).longitude, natal_lon, exact)
    assert before != after
    return "applying" if after < before else "separating"


def _natal_point(base_planet, lon: float):
    return base_planet.model_copy(update={"name": "NatalPt", "longitude": lon % 360.0})


def _check(jd, name, exact_kind, offset, h):
    """Natal noktayı tam açıdan `offset` derece (işaretli) ötede kur, fazı karşılaştır."""
    t = _planet(jd, name)
    exact = ASPECT_ANGLES[exact_kind]
    # natal öyle seçilir ki dist = |exact + offset| ve orb = |offset| (0/180 için de geçerli)
    natal_lon = (t.longitude + exact + offset) % 360.0
    natal = _natal_point(t, natal_lon)
    asp = find_aspect(t, natal, ORBS_WIDE, speed2_override=0.0)
    assert asp is not None and asp.type == exact_kind
    assert asp.orb == pytest.approx(abs(offset), abs=1e-9)
    expected = (
        "exact"
        if asp.orb < 0.01
        else _truth_phase(jd, name, natal_lon, exact, h)
    )
    assert asp.phase == expected, (
        f"{name} {exact_kind} offset={offset:+.3f}: paket={asp.phase}, gerçek={expected}"
    )


JD0 = julian_day_ut(dt.datetime(2026, 12, 3, 6, 0, tzinfo=dt.UTC))
MOON_H = 0.0005  # ~0.0065 derece: 0.03 derecelik orb'u aşmaz
SLOW_H = 0.05


@pytest.mark.parametrize("kind", list(ASPECT_ANGLES))
@pytest.mark.parametrize("offset", [-0.5, -0.03, 0.03, 0.5])
def test_moon_phase_matches_time_stepping(kind, offset):
    """Ay, tam açıya 0.03 ve 0.5 derece kala (önce/sonra), her majör açı için."""
    _check(JD0, "Moon", kind, offset, MOON_H)


@pytest.mark.parametrize("jd", [JD0 + 0.37, JD0 + 5.9, JD0 + 11.3])
@pytest.mark.parametrize("offset", [-0.5, -0.03, 0.03, 0.5])
def test_moon_phase_other_dates(jd, offset):
    _check(jd, "Moon", "trine", offset, MOON_H)


def test_moon_phase_is_exact_when_orb_below_0_01():
    """Orb 0.005 derece (< 0.01) ise "exact" (geliştirici tanımı)."""
    for kind in ASPECT_ANGLES:
        for off in (-0.005, 0.005):
            t = _planet(JD0, "Moon")
            natal = _natal_point(t, t.longitude + ASPECT_ANGLES[kind] + off)
            asp = find_aspect(t, natal, ORBS_WIDE, speed2_override=0.0)
            assert asp.phase == "exact", (kind, off, asp.phase)


def test_moon_exact_at_zero_orb():
    t = _planet(JD0, "Moon")
    asp = find_aspect(t, _natal_point(t, t.longitude + 90.0), ORBS_WIDE, speed2_override=0.0)
    assert asp.phase == "exact"


@pytest.mark.parametrize("offset", [-0.5, -0.03, 0.03, 0.5])
@pytest.mark.parametrize("kind", ["conjunction", "square", "opposition"])
def test_saturn_phase_matches_time_stepping(kind, offset):
    """Yavaş gezegen (Satürn): ~0.003-0.1 derece/gün, direkt ve retro dönem."""
    for jd in (
        julian_day_ut(dt.datetime(2026, 12, 3, 12, 0, tzinfo=dt.UTC)),
        julian_day_ut(dt.datetime(2026, 5, 1, 12, 0, tzinfo=dt.UTC)),
    ):
        speed = _planet(jd, "Saturn").speed
        assert abs(speed) > 0.01, "istasyon yakını seçilmemeli"
        _check(jd, "Saturn", kind, offset, SLOW_H)


def test_saturn_both_directions_covered():
    """Test kapsamı: iki Satürn tarihinden biri retro, biri direkt olmalı."""
    s1 = _planet(julian_day_ut(dt.datetime(2026, 12, 3, 12, 0, tzinfo=dt.UTC)), "Saturn")
    s2 = _planet(julian_day_ut(dt.datetime(2026, 5, 1, 12, 0, tzinfo=dt.UTC)), "Saturn")
    assert s1.retrograde != s2.retrograde


def _find_jd_for_moon_lon(target: float, start: float) -> float:
    """start'tan ileri tarayıp Ay boylamı target'a eşit olan JD'yi ikiye bölmeyle bulur."""

    def f(jd):
        return (_planet(jd, "Moon").longitude - target + 180.0) % 360.0 - 180.0

    a = start
    while True:
        b = a + 0.05
        if f(a) < 0 <= f(b):
            break
        a = b
    for _ in range(60):
        m = (a + b) / 2
        if f(m) < 0:
            a = m
        else:
            b = m
    return (a + b) / 2


@pytest.mark.parametrize("offset", [-0.5, -0.03, 0.03, 0.5])
def test_wraparound_0_360_conjunction(offset):
    """Ay 0/360 sınırında: natal 0.0 derece, Ay 359.5 / 359.97 / 0.03 / 0.5."""
    jd = _find_jd_for_moon_lon(offset % 360.0, JD0)
    moon = _planet(jd, "Moon")
    natal = _natal_point(moon, 0.0)
    asp = find_aspect(moon, natal, ORBS_WIDE, speed2_override=0.0)
    assert asp.type == "conjunction" and asp.orb == pytest.approx(abs(offset), abs=1e-6)
    expected = _truth_phase(jd, "Moon", 0.0, 0.0, MOON_H)
    assert asp.phase == expected, f"offset={offset}: paket={asp.phase} gerçek={expected}"
    # Yönün sarma ile doğru çıktığını ayrıca sağla: önce (-) => applying, sonra (+) => separating
    assert expected == ("applying" if offset < 0 else "separating")


@pytest.mark.parametrize("offset", [-0.5, -0.03, 0.03, 0.5])
def test_wraparound_opposition_at_180(offset):
    """Karşıt (180): natal 0.0, Ay 180 civarında; mesafe 180'de katlanır."""
    jd = _find_jd_for_moon_lon(180.0 + offset, JD0)
    moon = _planet(jd, "Moon")
    natal = _natal_point(moon, 0.0)
    asp = find_aspect(moon, natal, ORBS_WIDE, speed2_override=0.0)
    assert asp.type == "opposition" and asp.orb == pytest.approx(abs(offset), abs=1e-6)
    expected = _truth_phase(jd, "Moon", 0.0, 180.0, MOON_H)
    assert asp.phase == expected, f"offset={offset}: paket={asp.phase} gerçek={expected}"
    assert expected == ("applying" if offset < 0 else "separating")


@pytest.mark.parametrize("name", ["Mercury", "Jupiter"])
def test_retrograde_planet_phase(name):
    """Retro dönem: gezegen geriye giderken faz gerçek zaman ilerletmesiyle uyuşmalı."""
    # Merkür retrosu 2025-11-09..11-29 civarı (hız işareti ile doğrulanır)
    jd = julian_day_ut(dt.datetime(2025, 11, 19, 12, 0, tzinfo=dt.UTC))
    t = _planet(jd, name)
    if not t.retrograde:
        pytest.skip(f"{name} bu tarihte retro değil")
    for off in (-0.3, 0.3):
        _check(jd, name, "square", off, 0.01)


def test_natal_natal_both_moving_matches_time_stepping():
    """Natal-natal (iki hareketli cisim): tüm çiftler, çok tarih, gerçek ilerletmeyle."""
    checked = 0
    for day in range(0, 4000, 37):
        jd = JD0 - 20000 + day * 5.0
        planets = calc_planets(jd)[:10]
        for asp in natal_aspects(planets, ORBS_WIDE):
            if asp.orb < 0.01:
                assert asp.phase == "exact"
                continue
            p1 = next(p for p in planets if p.name == asp.body1)
            p2 = next(p for p in planets if p.name == asp.body2)
            h = 0.005
            b1, b2 = (
                next(p for p in calc_planets(jd - h) if p.name == n).longitude
                for n in (p1.name, p2.name)
            )
            a1, a2 = (
                next(p for p in calc_planets(jd + h) if p.name == n).longitude
                for n in (p1.name, p2.name)
            )
            ob, oa = _orb(b1, b2, asp.exact_angle), _orb(a1, a2, asp.exact_angle)
            if abs(oa - ob) < 1e-6:
                continue  # göreli hız ~0 (istasyon): ölçüm ayırt edemez
            truth = "applying" if oa < ob else "separating"
            assert asp.phase == truth, (
                f"JD {jd:.2f} {asp.body1}-{asp.body2} {asp.type} orb={asp.orb:.4f}: "
                f"paket={asp.phase} gerçek={truth}"
            )
            checked += 1
    assert checked > 50
