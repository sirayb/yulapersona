"""Bağımsız doğrulama: Gerçek Ay Düğümü (oskülasyon) ve gezegen boylam hızı / retro bayrağı.

Referans: skyfield + JPL DE421 (bağımsız kaynak).

True Node: Swiss Ephemeris'in TRUE_NODE'u Ay'ın oskülasyon yükselen düğümüdür.
Burada Ay'ın jeosentrik konum r ve hız v vektörü tarihin ekliptiğinde (skyfield
`ecliptic_frame`, tarihli ekliptik) alınır; h = r x v; yükselen düğüm yönü n = z x h
= (-h_y, h_x, 0); boylam = atan2(h_x, -h_y). Geometrik (ışık süresi/sapma düzeltmesiz)
vektör kullanılır; swisseph da düğümü geometrik Ay durumundan türetir.

Hız: skyfield görünür boylamının merkezi sonlu farkı (+/-0.01 gün) ile paketin `speed`'i.
"""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pytest
from skyfield.framelib import ecliptic_frame

from harita.ephemeris import calc_planets, julian_day_ut

NODE_DATES = [
    dt.datetime(1950, 1, 15, 12),
    dt.datetime(1968, 7, 15, 12),
    dt.datetime(1985, 1, 15, 12),
    dt.datetime(2000, 7, 15, 12),
    dt.datetime(2012, 1, 15, 12),
    dt.datetime(2012, 7, 15, 12),
    dt.datetime(2026, 1, 15, 12),
    dt.datetime(2026, 12, 3, 12),
    dt.datetime(2040, 7, 15, 12),
]

# Ölçülen en büyük fark (9 tarih, 1950-2040; ayrı 14 tarihlik taramada da 15.9"): 15.9 yay-saniyesi (~0.0044 derece).
# Kaynak: Moshier Ay modeli (~1-3") ile DE421 farkı oskülasyon elemanlarına (v'nin
# türevine duyarlı) büyütülerek yansır. Tolerans ölçülenin ~3 katı.
NODE_TOL_ARCSEC = 50.0


def _osculating_node_lon(jpl, jd_ut: float) -> float:
    ts, eph = jpl
    t = ts.ut1_jd(jd_ut)
    geo = (eph["moon"] - eph["earth"]).at(t)
    r, v = geo.frame_xyz_and_velocity(ecliptic_frame)
    h = np.cross(r.au, v.au_per_d)
    return math.degrees(math.atan2(h[0], -h[1])) % 360.0


def _diff_arcsec(a: float, b: float) -> float:
    return ((a - b + 180.0) % 360.0 - 180.0) * 3600.0


def _node_diffs(jpl) -> list[tuple[dt.datetime, float]]:
    out = []
    for when in NODE_DATES:
        jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
        ours = next(p.longitude for p in calc_planets(jd) if p.name == "TrueNode")
        out.append((when, _diff_arcsec(ours, _osculating_node_lon(jpl, jd))))
    return out


@pytest.mark.parametrize("when", NODE_DATES, ids=lambda d: d.isoformat())
def test_true_node_matches_osculating_node(jpl, when):
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    ours = next(p.longitude for p in calc_planets(jd) if p.name == "TrueNode")
    ref = _osculating_node_lon(jpl, jd)
    d = _diff_arcsec(ours, ref)
    assert abs(d) <= NODE_TOL_ARCSEC, f"{when}: paket {ours:.5f} ref {ref:.5f} fark {d:+.2f}\""


def test_true_node_report_and_discriminates_from_mean_node(jpl, capsys):
    """Fark raporu; ayrıca ölçüm gücü: oskülasyon düğüm ile ortalama düğüm farkı >> tolerans."""
    import swisseph as swe

    diffs = _node_diffs(jpl)
    worst = max(abs(d) for _w, d in diffs)
    with capsys.disabled():
        print(f"\n[true node] en büyük fark {worst:.2f}\" ({len(diffs)} tarih)")
    assert worst <= NODE_TOL_ARCSEC
    mean_gaps = []
    for when in NODE_DATES:
        jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
        mean = swe.calc_ut(jd, swe.MEAN_NODE, swe.FLG_MOSEPH)[0][0]
        mean_gaps.append(abs(_diff_arcsec(mean, _osculating_node_lon(jpl, jd))))
    # ortalama düğümle karşılaştırma bu referansla çok daha kötü olmalı (yöntem ayırt edici)
    assert max(mean_gaps) > 20 * NODE_TOL_ARCSEC


# ---------------------------------------------------------------- hız

SPEED_NAMES = {
    "Sun": "sun",
    "Moon": "moon",
    "Mercury": 199,
    "Venus": 299,
    "Mars": 499,
    "Jupiter": "jupiter barycenter",
    "Saturn": "saturn barycenter",
    "Uranus": "uranus barycenter",
    "Neptune": "neptune barycenter",
    "Pluto": "pluto barycenter",
}
H = 0.01  # gün

SPEED_DATES = [
    dt.datetime(1950, 1, 1, 0, 0),
    dt.datetime(1968, 11, 2, 21, 40),
    dt.datetime(1985, 3, 21, 18, 30),
    dt.datetime(2000, 1, 1, 12, 0),
    dt.datetime(2012, 8, 8, 5, 5),
    dt.datetime(2025, 11, 19, 12, 0),
    dt.datetime(2026, 12, 3, 0, 0),
    dt.datetime(2040, 5, 5, 5, 5),
]

# Ölçülen en büyük |fark| (8 tarih): Ay 2.31e-4, Merkür 8e-6, diğerleri <= 3e-6 derece/gün.
SPEED_TOL = {"Moon": 0.001}  # ölçülen 0.000231 -> ~4 kat
SPEED_TOL_DEFAULT = 0.00005  # ölçülen en büyük 8e-6 (Merkür) -> ~6 kat; derece/gün


def _sky_lon(jpl, jd_ut: float, name: str) -> float:
    ts, eph = jpl
    t = ts.ut1_jd(jd_ut)
    _lat, lon, _d = eph["earth"].at(t).observe(eph[SPEED_NAMES[name]]).apparent().frame_latlon(
        ecliptic_frame
    )
    return lon.degrees


def _sky_speed(jpl, jd_ut: float, name: str) -> float:
    d = ((_sky_lon(jpl, jd_ut + H, name) - _sky_lon(jpl, jd_ut - H, name) + 180) % 360) - 180
    return d / (2 * H)


@pytest.mark.parametrize("when", SPEED_DATES, ids=lambda d: d.isoformat())
def test_speed_matches_skyfield_central_difference(jpl, when):
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    for p in calc_planets(jd)[:10]:
        ref = _sky_speed(jpl, jd, p.name)
        tol = SPEED_TOL.get(p.name, SPEED_TOL_DEFAULT)
        assert abs(p.speed - ref) <= tol, (
            f"{p.name} {when}: paket {p.speed:+.6f} ref {ref:+.6f} fark {p.speed - ref:+.6f} "
            f"> {tol} derece/gün"
        )


def test_speed_report(jpl, capsys):
    worst: dict[str, float] = {}
    for when in SPEED_DATES:
        jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
        for p in calc_planets(jd)[:10]:
            d = abs(p.speed - _sky_speed(jpl, jd, p.name))
            worst[p.name] = max(worst.get(p.name, 0.0), d)
    with capsys.disabled():
        print("\n[speed] en büyük |fark| derece/gün:", {k: round(v, 6) for k, v in worst.items()})
    for k, v in worst.items():
        assert v <= SPEED_TOL.get(k, SPEED_TOL_DEFAULT), k


# ------------------------------------------------------------ retro bayrağı

# Merkür retro pencereleri (iç kısım; bilinen takvim): 2025-03-15..04-07, 2025-07-18..08-11,
# 2025-11-09..11-29. Pencerenin ortası ve dışı skyfield hız işaretiyle de doğrulanır.
MERCURY_RETRO_MID = [dt.datetime(2025, 3, 26, 12), dt.datetime(2025, 7, 30, 12), dt.datetime(2025, 11, 19, 12)]
MERCURY_DIRECT = [dt.datetime(2025, 2, 10, 12), dt.datetime(2025, 5, 20, 12), dt.datetime(2025, 9, 25, 12)]


@pytest.mark.parametrize("when", MERCURY_RETRO_MID, ids=lambda d: d.isoformat())
def test_mercury_retrograde_during_known_retrograde(jpl, when):
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    merc = next(p for p in calc_planets(jd) if p.name == "Mercury")
    assert _sky_speed(jpl, jd, "Mercury") < -0.1  # skyfield de geriye gidiyor
    assert merc.retrograde and merc.speed < 0


@pytest.mark.parametrize("when", MERCURY_DIRECT, ids=lambda d: d.isoformat())
def test_mercury_direct_outside_retrograde(jpl, when):
    jd = julian_day_ut(when.replace(tzinfo=dt.UTC))
    merc = next(p for p in calc_planets(jd) if p.name == "Mercury")
    assert _sky_speed(jpl, jd, "Mercury") > 0.1
    assert not merc.retrograde and merc.speed > 0


def test_retrograde_flag_matches_skyfield_speed_sign_everywhere(jpl):
    """Tüm gezegenler, 40 tarih: |skyfield hızı| > 0.003 ise bayrak işaretle uyuşmalı."""
    checked = retro_seen = 0
    for i in range(40):
        jd = julian_day_ut(dt.datetime(2020, 1, 1, tzinfo=dt.UTC)) + i * 41.3
        for p in calc_planets(jd)[:10]:
            ref = _sky_speed(jpl, jd, p.name)
            if abs(ref) < 0.003:
                continue  # istasyon yakını: işaret ölçüm gürültüsüne duyarlı
            assert p.retrograde == (ref < 0), f"JD {jd:.1f} {p.name}: ref hız {ref:+.5f}"
            checked += 1
            retro_seen += ref < 0
    assert checked > 300 and retro_seen > 40
