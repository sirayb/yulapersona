"""olcer: fiyat tablosu ve maliyet hesabı (null fiyat davranışı dahil)."""

from __future__ import annotations

import pytest

from olcer.fiyat import fiyatlari_yukle, maliyet_hesapla
from olcer.rapor import tahmin


@pytest.fixture(scope="module")
def tablo():
    return fiyatlari_yukle()


def test_tablo_dosyadan_ve_kaynakli(tablo):
    carp = tablo["cache_carpanlari"]
    assert (carp["cache_read_carpan"], carp["cache_write_5m_carpan"], carp["cache_write_1h_carpan"]) == (
        0.1, 1.25, 2.0)
    assert carp["kaynak"] and carp["tarih"]
    for ad in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"):
        k = tablo["modeller"][ad]
        assert k["kaynak"] and k["tarih"]
        assert k["cache_write_5m"] is None and k["cache_write_1h"] is None  # çarpandan türetilir
    assert tablo["modeller"]["claude-haiku-5-5"]["cache_read"] == pytest.approx(0.01)


def test_sonnet_elle_hesap(tablo):
    # 1M girdi * 2 + 0.5M çıktı * 10 + 2M cache okuma * 0.10 = 2 + 5 + 0.2
    m = maliyet_hesapla(tablo, "anthropic", "claude-sonnet-5-5", 1_000_000, 500_000, 2_000_000, 0)
    assert m.usd == pytest.approx(7.2)
    assert not m.eksik


def test_opus_ve_fable(tablo):
    assert maliyet_hesapla(tablo, "anthropic", "claude-opus-5-5", 1000, 1000).usd == pytest.approx(0.024)
    assert maliyet_hesapla(tablo, "anthropic", "claude-fable-5-2", 1000, 1000).usd == pytest.approx(0.048)


def test_cache_write_carpanlari(tablo):
    # sonnet input 2 $/1M: 5dk yazma 2.5, 1sa yazma 4.0 $/1M
    m = maliyet_hesapla(tablo, "anthropic", "claude-sonnet-5-5", 0, 0, 0, 1_000_000, 0)
    assert m.usd == pytest.approx(2.5) and not m.eksik
    m = maliyet_hesapla(tablo, "anthropic", "claude-sonnet-5-5", 0, 0, 0, 1_000_000, 1_000_000)
    assert m.usd == pytest.approx(4.0)
    m = maliyet_hesapla(tablo, "anthropic", "claude-sonnet-5-5", 0, 0, 0, 1_000_000, 250_000)
    assert m.usd == pytest.approx(0.75 * 2.5 + 0.25 * 4.0)
    assert m.kalemler["cache_write_5m"] == pytest.approx(1.875)
    assert m.kalemler["cache_write_1h"] == pytest.approx(1.0)


def test_fable_cache_write(tablo):
    m = maliyet_hesapla(tablo, "anthropic", "claude-fable-5-2", 0, 0, 0, 1_000_000, 1_000_000)
    assert m.usd == pytest.approx(16.0)  # 2 x 8


def test_null_fiyat_ve_carpan_yoksa_eksik(tablo):
    # çarpan tablosu olmayan bir tabloda cache_write fiyatı bilinmez -> eksik, uydurma çarpan yok
    t = {"modeller": {"m": {"saglayici": "anthropic", "input": 1, "output": 1, "cache_read": None,
                             "cache_write_5m": None, "cache_write_1h": None}}}
    m = maliyet_hesapla(t, "anthropic", "m", 1_000_000, 0, 0, 5000)
    assert m.eksik and m.eksik_turler == ("cache_write_5m",)
    assert m.usd == pytest.approx(1.0)


def test_null_fiyat_ama_token_sifir_ise_eksik_degil(tablo):
    m = maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 1000, 100, 0, 0)
    assert not m.eksik
    assert m.usd == pytest.approx(1000 * 0.10 / 1e6 + 100 * 0.50 / 1e6)


def test_haiku_cache_read(tablo):
    # 100K altı (kısa kademe): 0.01 $/1M
    m = maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 0, 0, 50_000, 0)
    assert m.usd == pytest.approx(50_000 * 0.01 / 1e6) and not m.eksik


def test_haiku_uzun_istem_cache_carpanla(tablo):
    # uzun kademe: input 0.50 -> cache_read 0.05, 5dk yazma 0.625 $/1M
    m = maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 0, 0, 200_000, 0)
    assert m.usd == pytest.approx(200_000 * 0.05 / 1e6)
    m = maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 0, 0, 0, 200_000)
    assert m.usd == pytest.approx(200_000 * 0.625 / 1e6)


def test_haiku_uzun_istem_kademesi(tablo):
    kisa = maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 100_000, 1000)
    uzun = maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 100_001, 1000)
    assert kisa.usd == pytest.approx(100_000 * 0.10 / 1e6 + 1000 * 0.50 / 1e6)
    assert uzun.usd == pytest.approx(100_001 * 0.50 / 1e6 + 1000 * 2.50 / 1e6)


def test_ollama_sifir(tablo):
    m = maliyet_hesapla(tablo, "ollama", "llama3.2:3b", 10_000, 10_000)
    assert m.usd == 0 and not m.eksik


def test_bilinmeyen_model_eksik(tablo):
    m = maliyet_hesapla(tablo, "anthropic", "claude-yok-1", 10, 10)
    assert m.eksik and m.usd == 0
    assert not maliyet_hesapla(tablo, "anthropic", "claude-yok-1", 0, 0).eksik


def test_maliyet_toplama(tablo):
    a = maliyet_hesapla(tablo, "anthropic", "claude-sonnet-5-5", 1000, 0)
    b = maliyet_hesapla(tablo, "anthropic", "claude-yok-1", 0, 0, 0, 10)  # bilinmeyen model: eksik
    t = a + b
    assert t.eksik and t.usd == pytest.approx(a.usd)
    assert t.eksik_turler == ("cache_write_5m",)
    assert t.kalemler == {"input": pytest.approx(0.002)}


def test_tahmin_haiku_plan(tablo):
    ayar = {"USD_TRY": 40.0, "aylik_tavan_TL": 1200}
    t = tahmin(tablo, ayar, model="claude-haiku-5-5", tur=12800, girdi=2000, cikti=300)
    tur_basi = 2000 * 0.10 / 1e6 + 300 * 0.50 / 1e6
    assert t["tur_basi_usd"] == pytest.approx(tur_basi)
    assert t["toplam_usd"] == pytest.approx(12800 * tur_basi)
    assert t["toplam_tl"] == pytest.approx(12800 * tur_basi * 40)
    assert t["toplam_tavan_tl"] == 12000
    assert not t["eksik"]


def test_tahmin_kur_yok(tablo):
    t = tahmin(tablo, {"USD_TRY": None, "aylik_tavan_TL": 1200}, model="claude-sonnet-5-5",
               tur=10, girdi=10, cikti=10)
    assert t["toplam_tl"] is None and t["tavana_oran"] is None
