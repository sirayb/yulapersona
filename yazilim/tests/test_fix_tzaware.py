"""CEO kararı: saat dilimi bilgisi taşıyan saat girdisi reddedilir (sessizce yok sayılmaz)."""

import datetime as dt
import pathlib
import subprocess
import sys

import pytest
from pydantic import ValidationError

from harita.ephemeris import LocalTimeError, local_to_utc
from harita.models import BirthData

ROOT = pathlib.Path(__file__).resolve().parents[1]
AWARE = dt.time(12, 0, tzinfo=dt.timezone(dt.timedelta(hours=3)))


def _cli(*argv):
    return subprocess.run([sys.executable, "-m", "harita", *argv], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8")


def test_birthdata_rejects_tzaware_time():
    with pytest.raises(ValidationError):
        BirthData(date=dt.date(1990, 5, 17), time=AWARE, tz="Europe/Istanbul",
                  latitude=41.0, longitude=40.0)


def test_local_to_utc_rejects_tzaware_time():
    with pytest.raises(LocalTimeError):
        local_to_utc(dt.date(1990, 5, 17), AWARE, "Europe/Istanbul")


BASE = ["--tarih", "1990-05-17", "--tz", "Europe/Istanbul", "--enlem", "41", "--boylam", "40"]


@pytest.mark.parametrize("extra", [
    ["natal", "--saat", "12:00:00+03:00"],
    ["transit", "--saat", "14:30", "--gun", "2020-01-01", "--transit-saat", "12:00+03:00"],
], ids=["saat", "transit-saat"])
def test_cli_rejects_tzaware_time_exit_2(extra):
    p = _cli(extra[0], *BASE, *extra[1:])
    assert p.returncode == 2 and "Traceback" not in p.stderr
    assert "saat dilimi" in p.stderr
