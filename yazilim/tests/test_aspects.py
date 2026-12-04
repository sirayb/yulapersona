"""Açı hesabı: elle seçilmiş boylam çiftleri, orb sınırı, sarma, yaklaşan/ayrılan."""

from __future__ import annotations

import datetime as dt
import itertools

import pytest

from harita import BirthData, natal_chart
from harita.aspects import NATAL_ORBS, angular_distance, find_aspect, natal_aspects
from harita.models import PlanetPosition


def pp(name, lon, speed=0.0):
    return PlanetPosition(
        name=name, name_tr=name, longitude=lon % 360, latitude=0.0, sign="x", sign_tr="x",
        degree_in_sign=(lon % 360) % 30, speed=speed, retrograde=speed < 0,
    )


@pytest.mark.parametrize(
    "a,b,d",
    [(0, 0, 0), (359, 1, 2), (1, 359, 2), (0, 180, 180), (10, 190, 180), (0, 181, 179),
     (350, 170, 180), (90, 270, 180), (45, 100, 55), (359.5, 0.5, 1)],
)
def test_angular_distance(a, b, d):
    assert angular_distance(a, b) == pytest.approx(d)


@pytest.mark.parametrize(
    "l1,l2,kind,orb",
    [
        (359.0, 1.0, "conjunction", 2.0),       # 0/360 sarması
        (1.0, 359.0, "conjunction", 2.0),
        (100.0, 160.0, "sextile", 0.0),
        (350.0, 50.0, "sextile", 0.0),           # sarma üzerinden 60
        (10.0, 100.5, "square", 0.5),
        (300.0, 60.0, "trine", 0.0),             # 120 sarma üzerinden
        (5.0, 185.0, "opposition", 0.0),
        (355.0, 170.0, "opposition", 5.0),       # sarma, 185 -> 175
    ],
)
def test_find_aspect_basic(l1, l2, kind, orb):
    a = find_aspect(pp("A", l1), pp("B", l2), NATAL_ORBS)
    assert a is not None and a.type == kind
    assert a.orb == pytest.approx(orb, abs=1e-9)
    assert a.body1 == "A" and a.body2 == "B"
    assert a.exact_angle == {"conjunction": 0, "sextile": 60, "square": 90, "trine": 120,
                             "opposition": 180}[kind]


def test_orb_limit_inclusive_and_just_outside():
    # tam eşik dahil (tam temsil edilen değerler)
    for kind, exact in [("conjunction", 0), ("opposition", 180), ("trine", 120),
                        ("square", 90), ("sextile", 60)]:
        lim = NATAL_ORBS[kind]
        inside = find_aspect(pp("A", 0.0), pp("B", exact + lim), NATAL_ORBS)
        assert inside is not None and inside.type == kind, kind
        assert inside.orb == pytest.approx(lim)
        outside = find_aspect(pp("A", 0.0), pp("B", exact + lim + 1e-4), NATAL_ORBS)
        assert outside is None or outside.type != kind, kind
        under = find_aspect(pp("A", 0.0), pp("B", exact - lim), NATAL_ORBS) if exact - lim > 0 \
            else find_aspect(pp("A", lim), pp("B", 0.0), NATAL_ORBS)
        assert under is not None and under.type == kind, kind


def test_no_aspect_in_gaps():
    assert find_aspect(pp("A", 0), pp("B", 30), NATAL_ORBS) is None     # 30
    assert find_aspect(pp("A", 0), pp("B", 45), NATAL_ORBS) is None
    assert find_aspect(pp("A", 0), pp("B", 150), NATAL_ORBS) is None    # quincunx yok
    assert find_aspect(pp("A", 0), pp("B", 9), NATAL_ORBS) is None


def test_missing_orb_key_skips_type_and_zero_orb():
    assert find_aspect(pp("A", 0), pp("B", 1), {"square": 5}) is None
    assert find_aspect(pp("A", 0), pp("B", 90.5), {"square": 5}).type == "square"
    assert find_aspect(pp("A", 0), pp("B", 0.5), {"conjunction": 0.0}) is None
    assert find_aspect(pp("A", 0), pp("B", 0.0), {"conjunction": 0.0}).orb == 0.0


def test_narrowest_orb_chosen_with_huge_orbs():
    big = {k: 40.0 for k in NATAL_ORBS}
    a = find_aspect(pp("A", 0), pp("B", 100), big)  # 90'a 10, 120'ye 20
    assert a.type == "square" and a.orb == pytest.approx(10)
    a = find_aspect(pp("A", 0), pp("B", 105), big)  # 90'a 15, 120'ye 15 -> ilk bulunan (square)
    assert a.orb == pytest.approx(15)


@pytest.mark.parametrize(
    "l1,s1,l2,s2,phase",
    [
        (10, 1.0, 95, 0.0, "separating"),   # 1. 2.ye yaklaşır: mesafe 85 -> 84.99, 90'dan uzaklaşır
        (10, -1.0, 95, 0.0, "applying"),     # mesafe 85 -> 85.01, 90'a yaklaşır
        (10, 0.0, 95, -1.0, "separating"),   # 2. 1.ye yaklaşır
        (10, 0.0, 95, 1.0, "applying"),
        (10, 0.0, 105, 0.0, "exact"),        # orb 5 değişmiyor -> hareket yok
        (10, 1.0, 105, 0.0, "applying"),     # mesafe 95 -> 94.99
        (10, -1.0, 105, 0.0, "separating"),
        (358, 1.0, 3, 0.0, "applying"),      # kavuşum, sarma: 5 -> 4.99
        (358, -1.0, 3, 0.0, "separating"),
        (3, 0.0, 358, -1.0, "separating"),
        (5, 1.0, 185, 0.0, "exact"),         # karşıtlık 180'e 0 orb (< EXACT_ORB): tam
        (10, 1.0, 188, 0.0, "separating"),   # 178 -> 177.99
        (10, 1.0, 195, 0.0, "applying"),     # fark 185 (açısal 175) -> 175.01
        (350, 2.0, 5, 0.5, "applying"),      # 15 -> 8.. conj orb 15? dışında -> bkz alt test
    ],
)
def test_phase(l1, s1, l2, s2, phase):
    a = find_aspect(pp("A", l1, s1), pp("B", l2, s2), {k: 20.0 for k in NATAL_ORBS})
    assert a is not None
    assert a.phase == phase


def test_phase_speed_override_makes_natal_fixed():
    p1 = pp("T", 10, 1.0)
    fast_away = pp("N", 95, 5.0)   # natal 5°/gün uzaklaşıyor -> göreli: mesafe artar -> 90'a yaklaşır
    assert find_aspect(p1, fast_away, NATAL_ORBS).phase == "applying"
    # natal sabit kabul: T tek başına natal'e yaklaşır -> mesafe azalır -> 90'dan uzaklaşır
    assert find_aspect(p1, fast_away, NATAL_ORBS, speed2_override=0.0).phase == "separating"
    toward = pp("N", 95, -5.0)
    assert find_aspect(p1, toward, NATAL_ORBS).phase == "separating"
    assert find_aspect(p1, toward, NATAL_ORBS, speed2_override=0.0).phase == "separating"


def test_aspect_fields_consistent():
    a = find_aspect(pp("A", 12.0), pp("B", 130.0), NATAL_ORBS)
    assert a.type == "trine" and a.actual_angle == pytest.approx(118.0)
    assert a.orb == pytest.approx(2.0) == pytest.approx(abs(a.actual_angle - a.exact_angle))


def test_natal_aspects_no_duplicates_and_brute_force():
    planets = [pp("P0", 0.0), pp("P1", 5.0), pp("P2", 90.0), pp("P3", 125.0), pp("P4", 185.0),
               pp("P5", 359.0), pp("P6", 62.0), pp("P7", 300.0)]
    out = natal_aspects(planets)
    keys = [frozenset((a.body1, a.body2)) for a in out]
    assert len(keys) == len(set(keys))
    assert all(a.body1 != a.body2 for a in out)
    # bağımsız brute force
    expected = set()
    for p, q in itertools.combinations(planets, 2):
        d = angular_distance(p.longitude, q.longitude)
        for kind, ex in (("conjunction", 0), ("sextile", 60), ("square", 90), ("trine", 120),
                         ("opposition", 180)):
            if abs(d - ex) <= NATAL_ORBS[kind]:
                expected.add((frozenset((p.name, q.name)), kind))
    got = {(frozenset((a.body1, a.body2)), a.type) for a in out}
    assert got == expected


def test_real_natal_chart_aspects_unique_and_in_orb():
    c = natal_chart(BirthData(date=dt.date(1990, 5, 17), time=dt.time(14, 30),
                              tz="Europe/Istanbul", latitude=41.02, longitude=40.52))
    keys = [frozenset((a.body1, a.body2)) for a in c.aspects]
    assert len(keys) == len(set(keys)) <= 55
    names = {p.name for p in c.planets}
    by = {p.name: p for p in c.planets}
    for a in c.aspects:
        assert a.body1 in names and a.body2 in names and a.body1 != a.body2
        assert a.orb <= NATAL_ORBS[a.type] + 1e-9
        assert a.actual_angle == pytest.approx(
            angular_distance(by[a.body1].longitude, by[a.body2].longitude))
    # çiftler pasaj sırasına uyar (i<j)
    order = {p.name: i for i, p in enumerate(c.planets)}
    assert all(order[a.body1] < order[a.body2] for a in c.aspects)


def test_custom_natal_orbs_change_result():
    birth = BirthData(date=dt.date(1990, 5, 17), time=dt.time(14, 30), tz="Europe/Istanbul",
                      latitude=41.02, longitude=40.52)
    from harita import natal_chart as nc
    wide = nc(birth, {k: 15.0 for k in NATAL_ORBS})
    none = nc(birth, {})
    default = nc(birth)
    assert none.aspects == [] and len(wide.aspects) > len(default.aspects) > 0
