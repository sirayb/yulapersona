"""kart.girdi: harita özeti ve girdi yalıtımı (LLM doğum verisi görmez)."""

from __future__ import annotations

import json
import re

import pytest
from pydantic import ValidationError

from harita import natal_chart
from kart.girdi import KartGirdisi, harita_ozeti
from kart.uretici import kullanici_istemi, sistem_istemi
from kart_ornek import DOGUM, ornek_girdi


@pytest.fixture(scope="module")
def chart():
    return natal_chart(DOGUM)


def _yasak_icerik_yok(metin: str, chart) -> None:
    # Ham doğum verisi ve türevleri
    for yasak in ("1990", "05-17", "14:30", "11:30", "41.02", "40.52", "Europe", "Istanbul",
                  "Rize", "utc", "julian", "latitude", "longitude", "speed", "enlem", "boylam",
                  "tarih", "saat", "Moshier", "tz"):
        assert yasak.lower() not in metin.lower(), yasak
    assert str(round(chart.julian_day_ut, 2)) not in metin
    # Tam ondalıklı boylamlar ve hızlar (ilk 3 ondalık)
    for p in chart.planets:
        assert f"{p.longitude:.3f}" not in metin
        assert f"{p.degree_in_sign:.3f}" not in metin
        assert f"{abs(p.speed):.3f}" not in metin
    assert f"{chart.houses.ascendant:.3f}" not in metin
    assert f"{chart.houses.midheaven:.3f}" not in metin


def test_serilestirilmis_girdide_dogum_verisi_yok(chart):
    girdi = ornek_girdi()
    metin = girdi.model_dump_json()
    _yasak_icerik_yok(metin, chart)
    # Tüm ondalıklı sayılar yalnız 1 ondalıklı orb olabilir.
    for sayi in re.findall(r"\d+\.\d+", metin):
        assert len(sayi.split(".")[1]) == 1, sayi


def test_girdi_alanlari_yalniz_izinli():
    d = json.loads(ornek_girdi().model_dump_json())
    assert set(d) == {"harita", "meslek", "cinsiyet", "yas"}
    assert set(d["harita"]) == {"ev_sistemi", "cisimler", "yukselen", "mc", "acilar"}
    assert set(d["harita"]["cisimler"][0]) == {"kimlik", "ad", "burc", "derece", "ev", "retro"}
    assert set(d["harita"]["yukselen"]) == {"kimlik", "burc", "derece"}
    assert set(d["harita"]["acilar"][0]) == {"kimlik", "cisim1", "cisim2", "tur", "orb"}


def test_istemde_dogum_verisi_yok(chart):
    girdi = ornek_girdi()
    _yasak_icerik_yok(kullanici_istemi(girdi).replace(girdi.model_dump_json(indent=1), ""), chart)
    _yasak_icerik_yok(sistem_istemi(), chart)
    # Girdi istemde aynen var; girdinin kendisi yukarıda ayrıca sınandı.
    assert girdi.model_dump_json(indent=1) in kullanici_istemi(girdi)


def test_ozet_degerleri_haritayla_tutarli(chart):
    oz = harita_ozeti(chart)
    assert oz.ev_sistemi == chart.houses.system
    assert len(oz.cisimler) == len(chart.planets)
    for c, p in zip(oz.cisimler, chart.planets):
        assert c.burc == p.sign_tr
        assert c.derece == int(p.degree_in_sign)  # aşağı yuvarlama
        assert c.ev == p.house and c.retro == p.retrograde
    assert len(oz.acilar) == len(chart.aspects)
    for a, ca in zip(oz.acilar, chart.aspects):
        assert a.orb == round(ca.orb, 1)


def test_kimlikler_kararli_ve_tekil(chart):
    oz = harita_ozeti(chart)
    kimlikler = [c.kimlik for c in oz.cisimler] + [a.kimlik for a in oz.acilar]
    assert len(kimlikler) == len(set(kimlikler))
    assert "gezegen:Ay" in oz.kimlikler() and "gezegen:Güneş" in oz.kimlikler()
    assert "gezegen:Kuzey Ay Düğümü" in oz.kimlikler()
    assert {"yukselen", "mc"} <= oz.kimlikler()
    for a in oz.acilar:
        assert a.kimlik == f"aci:{a.cisim1}-{a.cisim2}-{a.tur}"
        assert a.tur in {"kavuşum", "altmışlık", "kare", "üçgen", "karşıt"}
    assert harita_ozeti(chart) == oz  # deterministik


def test_derece_29_ustune_cikmaz():
    from kart.girdi import _tam_derece
    assert _tam_derece(29.99) == 29 and _tam_derece(0.0) == 0 and _tam_derece(15.5) == 15


def test_cinsiyet_opsiyonel_yas_sinirlari():
    g = ornek_girdi(cinsiyet=None)
    assert g.cinsiyet is None
    d = g.model_dump()
    with pytest.raises(ValidationError):
        KartGirdisi.model_validate({**d, "yas": -1})
    with pytest.raises(ValidationError):
        KartGirdisi.model_validate({**d, "yas": 121})
    with pytest.raises(ValidationError):
        KartGirdisi.model_validate({**d, "dogum_tarihi": "1990-05-17"})  # extra='forbid'
    with pytest.raises(ValidationError):
        KartGirdisi.model_validate({**d, "meslek": ""})


def test_karistirilmis_harita_kabul_edilir():
    """Deney koşulu: başka kişinin haritası aynı meslek/yaşla verilebilir."""
    import datetime as dt
    from harita import BirthData
    baska = natal_chart(BirthData(date=dt.date(1975, 11, 2), time=dt.time(6, 5), tz="UTC",
                                  latitude=-33.9, longitude=18.4))
    g = KartGirdisi(harita=harita_ozeti(baska), meslek="eczacı", cinsiyet=None, yas=34)
    assert g.harita != ornek_girdi().harita
