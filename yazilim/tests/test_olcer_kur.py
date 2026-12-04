"""olcer: TCMB kur ayrıştırma ve günlük önbellek (sahte XML, ağ yok)."""

from __future__ import annotations

from datetime import date

import pytest

from olcer.kur import kur_getir, tcmb_ayristir

ORNEK_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Tarih_Date Tarih="03.12.2026" Date="12/03/2026" Bulten_No="2026/230">
  <Currency CrossOrder="0" Kod="USD" CurrencyCode="USD">
    <Unit>1</Unit><Isim>ABD DOLARI</Isim><CurrencyName>US DOLLAR</CurrencyName>
    <ForexBuying>50.7935</ForexBuying><ForexSelling>50.8851</ForexSelling>
    <BanknoteBuying>50.7579</BanknoteBuying><BanknoteSelling>50.9614</BanknoteSelling>
  </Currency>
  <Currency CrossOrder="9" Kod="JPY" CurrencyCode="JPY">
    <Unit>100</Unit><ForexSelling>33.1000</ForexSelling>
  </Currency>
</Tarih_Date>
""".encode("utf-8")


def test_ayristir():
    assert tcmb_ayristir(ORNEK_XML) == ("03.12.2026", pytest.approx(50.8851))


def test_ayristir_usd_yok():
    with pytest.raises(ValueError):
        tcmb_ayristir(b'<Tarih_Date Tarih="03.12.2026"><Currency CurrencyCode="EUR">'
                      b"<Unit>1</Unit><ForexSelling>1</ForexSelling></Currency></Tarih_Date>")


def test_ayristir_tarih_yok():
    with pytest.raises(ValueError):
        tcmb_ayristir(b'<Tarih_Date><Currency CurrencyCode="USD"><ForexSelling>1</ForexSelling>'
                      b"</Currency></Tarih_Date>")


def test_ayni_gun_tekrar_istek_yok(tmp_path):
    db = tmp_path / "o.sqlite"
    cagri = []

    def indir():
        cagri.append(1)
        return ORNEK_XML

    k1 = kur_getir(db, indir=indir, bugun=date(2026, 12, 3))
    k2 = kur_getir(db, indir=indir, bugun=date(2026, 12, 3))
    assert k1.deger == pytest.approx(50.8851) and "03.12.2026" in k1.aciklama
    assert k2.deger == pytest.approx(50.8851) and "önbellek" in k2.aciklama
    assert len(cagri) == 1
    kur_getir(db, indir=indir, bugun=date(2026, 12, 4))  # yeni gün -> yeni istek
    assert len(cagri) == 2


def test_ag_hatasinda_son_bilinen(tmp_path):
    db = tmp_path / "o.sqlite"
    kur_getir(db, indir=lambda: ORNEK_XML, bugun=date(2026, 12, 3))

    def hata():
        raise OSError("ağ yok")

    k = kur_getir(db, indir=hata, bugun=date(2026, 12, 5))
    assert k.deger == pytest.approx(50.8851)
    assert "SON BİLİNEN" in k.aciklama and "03.12.2026" in k.aciklama


def test_ag_hatasi_ve_onbellek_yok(tmp_path):
    def hata():
        raise OSError("ağ yok")

    k = kur_getir(tmp_path / "o.sqlite", indir=hata, bugun=date(2026, 12, 5))
    assert k.deger is None and "kur yok" in k.aciklama


def test_elle_gecersiz_kilma_ag_kullanmaz(tmp_path):
    def hata():
        raise AssertionError("indirilmemeli")

    k = kur_getir(tmp_path / "o.sqlite", elle=41.5, indir=hata)
    assert k.deger == 41.5 and "elle" in k.aciklama
