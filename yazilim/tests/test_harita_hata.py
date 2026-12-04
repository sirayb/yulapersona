"""Ev hesabı fallback hatalarının anlamlı şekilde yüzeye çıkması."""

import pytest

import harita.__main__ as cli
import harita.ephemeris as ephemeris


def test_placidus_ve_porphyry_hatalari_anlamli_value_error_olur(monkeypatch):
    denenen_sistemler = []

    def hata(_jd, _lat, _lon, sistem):
        denenen_sistemler.append(sistem)
        raise ephemeris.swe.Error(f"{sistem.decode()} başarısız")

    monkeypatch.setattr(ephemeris.swe, "houses_ex", hata)

    with pytest.raises(ValueError, match="Placidus ve Porphyry başarısız") as exc:
        ephemeris.calc_houses(2451545.0, 0.0, 0.0)

    assert denenen_sistemler == [b"P", b"O"]
    assert "P başarısız" in str(exc.value)
    assert "O başarısız" in str(exc.value)


def test_harita_cli_ev_hesaplama_hatasinda_2_doner(monkeypatch, capsys):
    def ev_hatasi(_birth):
        return ephemeris.calc_houses(2451545.0, 0.0, 0.0)

    def swe_hatasi(*_args):
        raise ephemeris.swe.Error("ev sistemi kullanılamıyor")

    monkeypatch.setattr(ephemeris.swe, "houses_ex", swe_hatasi)
    monkeypatch.setattr(cli, "natal_chart", ev_hatasi)

    sonuc = cli.main([
        "natal", "--tarih", "2000-01-01", "--saat", "12:00", "--tz", "UTC",
        "--enlem", "0", "--boylam", "0",
    ])

    assert sonuc == 2
    captured = capsys.readouterr()
    assert "Hata:" in captured.err
    assert "Placidus ve Porphyry başarısız" in captured.err
    assert "Traceback" not in captured.err
