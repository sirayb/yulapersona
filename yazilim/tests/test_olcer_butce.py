"""olcer: aylık bütçe oranı, %80 uyarısı, kur yok davranışı, rapor ve kur CLI."""

from __future__ import annotations

import json

import pytest

from olcer import kaydet
from olcer.__main__ import main
from olcer.defter import satirlar
from olcer.fiyat import fiyatlari_yukle
from olcer.rapor import butce, kur_ayarla, rapor_metni

AYAR = {"USD_TRY": 40.0, "aylik_tavan_TL": 1200, "uyari_orani": 0.8}


@pytest.fixture
def tablo():
    return fiyatlari_yukle()


def _sonnet_usd(db, usd, zaman, amac="kart_uretimi"):
    # sonnet çıktı 10 $/1M -> usd dolar için usd*100_000 token
    kaydet(saglayici="anthropic", model="claude-sonnet-5-5", amac=amac,
           output_tokens=int(round(usd * 100_000)), zaman_utc=zaman, db=db)


def test_butce_esik_alti_ve_ustu(tmp_path, tablo):
    db = tmp_path / "o.sqlite"
    _sonnet_usd(db, 23.0, "2026-11-10T00:00:00Z")  # 920 TL = %76.7
    _sonnet_usd(db, 24.0, "2026-12-01T00:00:00Z")  # 960 TL = %80 -> uyarı
    b = {x.ay: x for x in butce(satirlar(db), tablo, AYAR)}
    assert b["2026-11"].tl == pytest.approx(920) and not b["2026-11"].uyari
    assert b["2026-12"].oran == pytest.approx(0.8) and b["2026-12"].uyari


def test_kur_yok_uyari_yok(tmp_path, tablo):
    db = tmp_path / "o.sqlite"
    _sonnet_usd(db, 1000.0, "2026-12-01T00:00:00Z")
    (b,) = butce(satirlar(db), tablo, {**AYAR, "USD_TRY": None})
    assert b.tl is None and b.oran is None and not b.uyari
    metin = rapor_metni(satirlar(db), tablo, {**AYAR, "USD_TRY": None})
    assert "kur yok" in metin and "UYARI" not in metin


def test_rapor_uyari_ve_api_esdegeri_ayrimi(tmp_path, tablo):
    db = tmp_path / "o.sqlite"
    _sonnet_usd(db, 30.0, "2026-12-01T00:00:00Z")  # gerçek: 1200 TL = %100
    _sonnet_usd(db, 5.0, "2026-12-01T00:00:00Z", amac="gelistirme_claude_code")
    metin = rapor_metni(satirlar(db), tablo, AYAR, gunluk=True)
    assert "UYARI: 2026-12 gerçek harcama" in metin
    assert "gelistirme_claude_code (API eşdeğeri)" in metin
    assert "[Gün kırılımı (UTC)]" in metin


def test_rapor_eksik_isareti(tmp_path, tablo):
    db = tmp_path / "o.sqlite"
    kaydet(saglayici="anthropic", model="claude-bilinmeyen", amac="gelistirme", input_tokens=10, db=db)
    metin = rapor_metni(satirlar(db), tablo, AYAR)
    assert "EKSIK" in metin and ">=" in metin


def test_rapor_claude_code_bolumu_en_ustte(tmp_path, tablo):
    db = tmp_path / "o.sqlite"
    kaydet(saglayici="anthropic", model="claude-sonnet-5-5", amac="gelistirme_claude_code",
           input_tokens=10, cache_write_tokens=100, cache_write_1h_tokens=40, db=db)
    kaydet(saglayici="anthropic", model="claude-opus-5-5", amac="gelistirme", input_tokens=10,
           cache_write_tokens=10, db=db)  # TTL kırılımı yok -> 5dk varsayımı
    metin = rapor_metni(satirlar(db), tablo, AYAR, kur_aciklama="TCMB ForexSelling, tarih 03.12.2026")
    assert metin.index("[1] CLAUDE CODE") < metin.index("[2]")
    bolum = metin[metin.index("[1] CLAUDE CODE"):metin.index("[2]")]
    for m in ("claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2", "TOPLAM"):
        assert m in bolum
    assert "claude-opus-5-5  " in bolum  # kullanılmasa da 0 satırla gösterilir
    assert "TTL varsayımı: 1" in metin and "03.12.2026" in metin


def test_kur_ayarla_dosyaya_yazar(tmp_path):
    yol = tmp_path / "ayarlar.json"
    yol.write_text(json.dumps({"USD_TRY": None, "aylik_tavan_TL": 1200}), encoding="utf-8")
    kur_ayarla(41.5, yol)
    assert json.loads(yol.read_text(encoding="utf-8"))["USD_TRY"] == 41.5
    kur_ayarla(None, yol)
    assert json.loads(yol.read_text(encoding="utf-8"))["USD_TRY"] is None
    with pytest.raises(ValueError):
        kur_ayarla(-1, yol)


def test_cli_rapor_ve_tahmin(tmp_path, capsys, monkeypatch):
    import olcer.kur

    def ag_yok():
        raise OSError("ağ yok (test)")

    monkeypatch.setattr(olcer.kur, "tcmb_indir", ag_yok)
    db = tmp_path / "o.sqlite"
    kaydet(saglayici="ollama", model="llama3.2:3b", amac="diyalog", input_tokens=5, output_tokens=5, db=db)
    assert main(["--db", str(db), "rapor", "--ay", "--amac", "diyalog"]) == 0
    out = capsys.readouterr().out
    assert "llama3.2:3b" in out and "[Ay kırılımı (UTC)]" in out
    assert main(["--db", str(tmp_path / "tahmin.sqlite"), "tahmin", "--tur", "12800",
                 "--girdi", "2000", "--cikti", "300", "--model", "claude-haiku-5-5"]) == 0
    out = capsys.readouterr().out
    assert "12,800 tur" in out and "4.4800 USD" in out
