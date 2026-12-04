"""Transit (gün sayısı, orblar, ev) ve CLI (çıkış kodları, JSON)."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import pytest

from harita import BirthData, natal_chart, transit_calendar, transit_day
from harita.__main__ import main
from harita.aspects import ASPECT_ANGLES, EXACT_ORB, angular_distance
from harita.ephemeris import house_of
from harita.transit import TRANSIT_MOON_ORBS, TRANSIT_ORBS

ROOT = Path(__file__).resolve().parent.parent  # yazilim/
BIRTH_ARGS = ["--tarih", "1990-05-17", "--saat", "14:30", "--tz", "Europe/Istanbul",
              "--enlem", "41.02", "--boylam", "40.52"]


@pytest.fixture(scope="module")
def natal():
    return natal_chart(BirthData(date=dt.date(1990, 5, 17), time=dt.time(14, 30),
                                 tz="Europe/Istanbul", latitude=41.02, longitude=40.52))


# ------------------------------------------------------------------ transit

def test_transit_day_basic(natal):
    d = transit_day(natal, dt.date(2026, 12, 3))
    assert d.date == dt.date(2026, 12, 3)
    assert d.local_datetime.hour == 12 and d.local_datetime.utcoffset() == dt.timedelta(hours=3)
    assert d.utc_datetime == dt.datetime(2026, 12, 3, 9, 0, tzinfo=dt.UTC)
    assert len(d.planets) == 11
    for p in d.planets:
        assert p.house == house_of(p.longitude, natal.houses.cusps)
    # natal harita değişmedi / doğum evleri korunuyor
    assert all(1 <= p.house <= 12 for p in natal.planets)


def test_transit_other_tz_and_time(natal):
    d = transit_day(natal, dt.date(2026, 7, 1), dt.time(6, 30), "Europe/Berlin")
    assert d.utc_datetime == dt.datetime(2026, 7, 1, 4, 30, tzinfo=dt.UTC)
    assert d.local_datetime.tzname() == "CEST"


def test_transit_aspects_match_brute_force_and_orbs(natal):
    d = transit_day(natal, dt.date(2026, 12, 3))
    expected = set()
    for tp in d.planets:
        lim = 6.0 if tp.name == "Moon" else 2.0
        for npl in natal.planets:
            dist = angular_distance(tp.longitude, npl.longitude)
            for kind, ex in ASPECT_ANGLES.items():
                if abs(dist - ex) <= lim:
                    expected.add((tp.name, npl.name, kind))
    got = {(a.body1, a.body2, a.type) for a in d.aspects_to_natal}
    assert got == expected
    assert [a.orb for a in d.aspects_to_natal] == sorted(a.orb for a in d.aspects_to_natal)
    for a in d.aspects_to_natal:
        assert a.orb <= (6.0 if a.body1 == "Moon" else 2.0) + 1e-9
    assert TRANSIT_ORBS == {k: 2.0 for k in ASPECT_ANGLES}
    assert TRANSIT_MOON_ORBS == {k: 6.0 for k in ASPECT_ANGLES}


def test_transit_orb_settings(natal):
    day = dt.date(2026, 12, 3)
    none = transit_day(natal, day, orbs={}, moon_orbs={})
    assert none.aspects_to_natal == []
    wide = transit_day(natal, day, orbs={k: 8.0 for k in ASPECT_ANGLES})
    base = transit_day(natal, day)
    assert len(wide.aspects_to_natal) > len(base.aspects_to_natal)
    moon_only = transit_day(natal, day, orbs={}, moon_orbs={k: 6.0 for k in ASPECT_ANGLES})
    assert all(a.body1 == "Moon" for a in moon_only.aspects_to_natal)
    tight = transit_day(natal, day, moon_orbs={k: 0.1 for k in ASPECT_ANGLES})
    assert all(a.orb <= 0.1 + 1e-9 for a in tight.aspects_to_natal if a.body1 == "Moon")


def test_transit_phase_uses_fixed_natal(natal):
    d = transit_day(natal, dt.date(2026, 12, 3))
    speeds = {p.name: p.speed for p in d.planets}
    for a in d.aspects_to_natal:
        assert a.phase in {"applying", "separating", "exact"}
        # natal hızı 0 kabul: yalnız transit cisim hareket eder. "exact" yalnız orb < EXACT_ORB;
        # aksi halde EXACT_ORB'dan çok küçük bir adımda (Ay ~13°/gün * 1e-4 gün ≈ 0.0013°)
        # orb yönü analitik fazla aynı olmalı.
        assert (a.phase == "exact") == (a.orb < EXACT_ORB)
        if a.phase == "exact":
            continue
        tp = next(p for p in d.planets if p.name == a.body1)
        npl = next(p for p in natal.planets if p.name == a.body2)
        assert npl.speed != 0.0  # natal hızı gerçekte sıfır değil; yok sayıldığı sınanıyor
        h = 1e-4
        now = abs(angular_distance(tp.longitude, npl.longitude) - a.exact_angle)
        nxt = abs(angular_distance(tp.longitude + speeds[a.body1] * h, npl.longitude)
                  - a.exact_angle)
        assert (a.phase == "applying") == (nxt < now)


@pytest.mark.parametrize(
    "start,end,n",
    [("2026-12-01", "2026-12-01", 1), ("2026-12-01", "2026-12-31", 31),
     ("2024-02-28", "2024-03-01", 3), ("2023-02-28", "2023-03-01", 2),
     ("2026-12-31", "2027-01-02", 3), ("2026-03-28", "2026-03-30", 3)],
)
def test_transit_calendar_day_count(natal, start, end, n):
    days = transit_calendar(natal, dt.date.fromisoformat(start), dt.date.fromisoformat(end))
    assert len(days) == n
    assert days[0].date == dt.date.fromisoformat(start)
    assert days[-1].date == dt.date.fromisoformat(end)
    assert [b.date - a.date for a, b in zip(days, days[1:])] == [dt.timedelta(days=1)] * (n - 1)


def test_transit_calendar_end_before_start(natal):
    with pytest.raises(ValueError):
        transit_calendar(natal, dt.date(2026, 12, 2), dt.date(2026, 12, 1))


def test_calendar_motion_plausible(natal):
    days = transit_calendar(natal, dt.date(2026, 12, 1), dt.date(2026, 12, 5))
    for a, b in zip(days, days[1:]):
        sun = (b.planets[0].longitude - a.planets[0].longitude) % 360
        moon = (b.planets[1].longitude - a.planets[1].longitude) % 360
        assert 0.9 < sun < 1.1
        assert 11.0 < moon < 15.5


def test_calendar_across_dst_change_istanbul_vs_berlin(natal):
    # Berlin saatinde 12:00 her gün: DST geçişinde UTC saati 10 -> 11 kayar, hata yok
    days = transit_calendar(natal, dt.date(2026, 3, 27), dt.date(2026, 3, 30), tz_name="Europe/Berlin")
    assert [d.utc_datetime.hour for d in days] == [11, 11, 10, 10]


def test_calendar_gap_time_raises(natal):
    with pytest.raises(ValueError):
        transit_day(natal, dt.date(2026, 3, 29), dt.time(2, 30), "Europe/Berlin")


def test_calendar_ambiguous_time_uses_fold0(natal):
    d = transit_day(natal, dt.date(2026, 10, 25), dt.time(2, 30), "Europe/Berlin")
    assert d.utc_datetime == dt.datetime(2026, 10, 25, 0, 30, tzinfo=dt.UTC)


# ------------------------------------------------------------------ CLI

def run_cli(*argv):
    p = subprocess.run([sys.executable, "-m", "harita", *argv], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    return p


def test_cli_natal_valid_json_exit0():
    p = run_cli("natal", *BIRTH_ARGS)
    assert p.returncode == 0, p.stderr
    data = json.loads(p.stdout, parse_constant=lambda c: pytest.fail(f"JSON dışı sabit {c}"))
    assert len(data["planets"]) == 11 and len(data["houses"]["cusps"]) == 12
    assert data["utc_datetime"].startswith("1990-05-17T11:30:00")
    assert data["houses"]["system"] == "Placidus"
    assert any(p_["name_tr"] == "Güneş" for p_ in data["planets"])  # UTF-8 bozulmadan


def test_cli_transit_range_and_natal_flag():
    p = run_cli("transit", *BIRTH_ARGS, "--gun", "2026-12-01", "--bitis", "2026-12-31",
                "--natal-dahil")
    assert p.returncode == 0, p.stderr
    data = json.loads(p.stdout)
    assert len(data["days"]) == 31 and data["natal"] is not None
    assert data["days"][0]["date"] == "2026-12-01" and data["days"][-1]["date"] == "2026-12-31"
    q = run_cli("transit", *BIRTH_ARGS, "--gun", "2026-12-03")
    d2 = json.loads(q.stdout)
    assert q.returncode == 0 and len(d2["days"]) == 1 and d2["natal"] is None


def test_cli_transit_default_today():
    p = run_cli("transit", *BIRTH_ARGS)
    assert p.returncode == 0 and len(json.loads(p.stdout)["days"]) == 1


def test_cli_transit_options():
    p = run_cli("transit", *BIRTH_ARGS, "--gun", "2026-07-01", "--transit-saat", "06:30",
                "--transit-tz", "Europe/Berlin")
    assert p.returncode == 0
    assert json.loads(p.stdout)["days"][0]["utc_datetime"].startswith("2026-07-01T04:30")


GEÇERSİZ = {
    "bilinmeyen_tz": ["natal", "--tarih", "1990-05-17", "--saat", "14:30", "--tz", "Mars/X",
                      "--enlem", "41", "--boylam", "40"],
    "enlem_91": ["natal", "--tarih", "1990-05-17", "--saat", "14:30", "--tz", "UTC",
                 "--enlem", "91", "--boylam", "40"],
    "boylam_181": ["natal", "--tarih", "1990-05-17", "--saat", "14:30", "--tz", "UTC",
                   "--enlem", "41", "--boylam", "181"],
    "enlem_nan": ["natal", "--tarih", "1990-05-17", "--saat", "14:30", "--tz", "UTC",
                  "--enlem", "nan", "--boylam", "40"],
    "tarih_bozuk": ["natal", "--tarih", "1990-13-40", "--saat", "14:30", "--tz", "UTC",
                    "--enlem", "41", "--boylam", "40"],
    "saat_bozuk": ["natal", "--tarih", "1990-05-17", "--saat", "25:99", "--tz", "UTC",
                   "--enlem", "41", "--boylam", "40"],
    "eksik_arguman": ["natal", "--tarih", "1990-05-17"],
    "komut_yok": [],
    "dst_boslugu": ["natal", "--tarih", "2021-03-28", "--saat", "02:30", "--tz", "Europe/Berlin",
                    "--enlem", "52.5", "--boylam", "13.4"],
    "dst_belirsiz_fold_yok": ["natal", "--tarih", "2021-10-31", "--saat", "02:30", "--tz",
                              "Europe/Berlin", "--enlem", "52.5", "--boylam", "13.4"],
    "fold_2": [*BIRTH_ARGS[:0], "natal", *BIRTH_ARGS, "--fold", "2"],
    "bitis_baslangictan_once": ["transit", *BIRTH_ARGS, "--gun", "2026-12-05", "--bitis",
                                "2026-12-01"],
    "transit_saati_bosluk": ["transit", "--tarih", "1990-05-17", "--saat", "14:30", "--tz",
                             "Europe/Berlin", "--enlem", "52.5", "--boylam", "13.4",
                             "--gun", "2026-03-29", "--transit-saat", "02:30"],
}


@pytest.mark.parametrize("name", list(GEÇERSİZ))
def test_cli_invalid_input_exit_2_no_traceback(name):
    p = run_cli(*GEÇERSİZ[name])
    assert p.returncode == 2, (p.returncode, p.stderr[-300:])
    assert "Traceback" not in p.stderr
    assert p.stdout == ""


def test_cli_ambiguous_with_fold_ok():
    base = ["natal", "--tarih", "2021-10-31", "--saat", "02:30", "--tz", "Europe/Berlin",
            "--enlem", "52.5", "--boylam", "13.4"]
    a = json.loads(run_cli(*base, "--fold", "0").stdout)
    b = json.loads(run_cli(*base, "--fold", "1").stdout)
    assert a["utc_datetime"].startswith("2021-10-31T00:30")
    assert b["utc_datetime"].startswith("2021-10-31T01:30")


def test_cli_main_inprocess_codes(capsys):
    assert main(["natal", *BIRTH_ARGS]) == 0
    json.loads(capsys.readouterr().out)
    assert main(["natal", *BIRTH_ARGS[:6], "--enlem", "95", "--boylam", "0"]) == 2


def test_cli_bad_transit_tz_exit_2():
    p = run_cli("transit", *BIRTH_ARGS, "--gun", "2020-01-01", "--transit-tz", "Foo/Bar")
    assert p.returncode == 2 and "Traceback" not in p.stderr


def test_cli_date_outside_moshier_range_exit_2():
    p = run_cli("natal", "--tarih", "9999-12-31", "--saat", "12:00", "--tz", "UTC",
                "--enlem", "41", "--boylam", "40")
    assert p.returncode == 2 and "Traceback" not in p.stderr
