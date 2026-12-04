"""olcer: hata kaydı, yerel kur ayarı ve web arama maliyetleri."""

from __future__ import annotations

import json
import sqlite3

import pytest

import olcer.sarmalayici as sarmalayici
from olcer.claude_code import ice_aktar
from olcer.defter import baglan, satirlar
from olcer.fiyat import fiyatlari_yukle, maliyet_hesapla
from olcer.kur import kur_getir
from olcer.__main__ import main
from olcer.rapor import ayarlari_yukle, butce, kur_ayarla, rapor_metni, tahmin
from olcer.sarmalayici import anthropic_kullanim


def test_olc_ayristirma_hatasini_basarisiz_kaydeder(tmp_path):
    db = tmp_path / "olcer.sqlite"

    with pytest.raises(ValueError, match="usage"):
        with sarmalayici.olc("anthropic", "test", db=db) as olcum:
            olcum.yanit({"model": "claude-sonnet-5-5"})

    (satir,) = satirlar(db)
    assert satir["basari"] == 0
    assert "usage" in satir["hata"]
    assert satir["input_tokens"] == 0


def test_olc_kaydet_hatasi_asli_istisnayi_golgelemez(tmp_path, monkeypatch):
    def kaydet_hata(**_):
        raise OSError("db yazma hatası")

    monkeypatch.setattr(sarmalayici, "kaydet", kaydet_hata)
    with pytest.raises(RuntimeError, match="asıl hata"):
        with sarmalayici.olc("ollama", "test", db=tmp_path / "o.sqlite"):
            raise RuntimeError("asıl hata")


def test_kur_env_yerel_ayar_ve_geriye_uyum(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OLCER_USD_TRY", raising=False)
    izlenen = tmp_path / "ayarlar.json"
    izlenen.write_text(json.dumps({"USD_TRY": 37.5, "aylik_tavan_TL": 1200}), encoding="utf-8")
    yerel = tmp_path / "yerel" / "ayarlar_yerel.json"
    monkeypatch.setattr("olcer.rapor.AYAR_DOSYASI", izlenen)
    monkeypatch.setattr("olcer.rapor.AYARLAR_YEREL_DOSYASI", yerel)

    assert ayarlari_yukle()["USD_TRY"] == 37.5
    yerel.parent.mkdir()
    yerel.write_text(json.dumps({"USD_TRY": 40.0}), encoding="utf-8")
    assert ayarlari_yukle()["USD_TRY"] == 40.0
    monkeypatch.setenv("OLCER_USD_TRY", "41,25")
    assert ayarlari_yukle()["USD_TRY"] == 41.25

    monkeypatch.delenv("OLCER_USD_TRY")
    yerel = tmp_path / "yeni-yerel" / "ayarlar_yerel.json"
    monkeypatch.setattr("olcer.rapor.AYARLAR_YEREL_DOSYASI", yerel)
    assert kur_ayarla(42.0)["USD_TRY"] == 42.0
    assert yerel.exists()
    assert main(["--db", str(tmp_path / "olcer.sqlite"), "kur", "43"]) == 0
    capsys.readouterr()
    assert json.loads(yerel.read_text(encoding="utf-8"))["USD_TRY"] == 43.0
    assert json.loads(izlenen.read_text(encoding="utf-8"))["USD_TRY"] == 37.5


def test_ozel_ayar_yolu_yerel_dosya_ve_env_kurunu_birlestirmez(tmp_path, monkeypatch):
    ozel = tmp_path / "ozel.json"
    ozel.write_text(json.dumps({"USD_TRY": 37.5, "aylik_tavan_TL": 1200}), encoding="utf-8")
    yerel = tmp_path / "yerel.json"
    yerel.write_text(json.dumps({"USD_TRY": 40.0, "ek_ayar": True}), encoding="utf-8")
    monkeypatch.setattr("olcer.rapor.AYARLAR_YEREL_DOSYASI", yerel)
    monkeypatch.setenv("OLCER_USD_TRY", "41")

    assert ayarlari_yukle(ozel) == {"USD_TRY": 37.5, "aylik_tavan_TL": 1200}


@pytest.mark.parametrize("deger", [0.0, -1.0])
def test_elle_gecersiz_kur_reddedilir(deger):
    with pytest.raises(ValueError, match="pozitif"):
        kur_getir(elle=deger)


@pytest.mark.parametrize(
    ("deger", "beklenen"),
    [("0", "pozitif"), ("-1", "pozitif"), ("abc", "sayısal")],
)
def test_kur_cli_hatalari_turkce_ve_donus_kodu_2(
    deger, beklenen, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        "olcer.rapor.ayarlari_yukle",
        lambda: {"USD_TRY": None, "aylik_tavan_TL": 1200},
    )
    monkeypatch.setattr("olcer.rapor.AYARLAR_YEREL_DOSYASI", tmp_path / "ayarlar_yerel.json")
    assert main(["--db", str(tmp_path / "olcer.sqlite"), "kur", deger]) == 2
    assert not (tmp_path / "ayarlar_yerel.json").exists()
    captured = capsys.readouterr()
    assert beklenen in captured.err
    assert "Traceback" not in captured.err


def test_butce_ve_tahmin_gecersiz_oran_girdilerini_reddeder(tmp_path, monkeypatch, capsys):
    import olcer.kur

    def ag_yok():
        raise OSError("ağ yok (test)")

    monkeypatch.setattr(olcer.kur, "tcmb_indir", ag_yok)
    db = str(tmp_path / "o.sqlite")
    with pytest.raises(ValueError, match="tavan"):
        butce([], {}, {"USD_TRY": 40, "aylik_tavan_TL": 0})

    tablo = fiyatlari_yukle()
    ortak = {"model": "claude-sonnet-5-5", "tur": 1, "girdi": 10, "cikti": 10}
    with pytest.raises(ValueError, match="tavan"):
        tahmin(tablo, {"USD_TRY": 40, "aylik_tavan_TL": -1}, **ortak)
    with pytest.raises(ValueError, match="Ay sayısı"):
        tahmin(tablo, {"USD_TRY": 40, "aylik_tavan_TL": 1200}, ay_sayisi=0, **ortak)

    monkeypatch.setattr(
        "olcer.rapor.ayarlari_yukle",
        lambda: {"USD_TRY": None, "aylik_tavan_TL": 0},
    )
    assert main(["--db", db, "rapor"]) == 2
    assert "Hata:" in capsys.readouterr().err

    monkeypatch.setattr(
        "olcer.rapor.ayarlari_yukle",
        lambda: {"USD_TRY": None, "aylik_tavan_TL": 1200},
    )
    assert main([
        "--db", db, "tahmin", "--model", "claude-sonnet-5-5", "--tur", "1",
        "--girdi", "10", "--cikti", "10", "--ay-sayisi", "0",
    ]) == 2
    assert "Hata:" in capsys.readouterr().err


def test_bos_jsonl_satirlari_bozuk_satir_sayilmaz(tmp_path):
    kok = tmp_path / "transkriptler"
    kok.mkdir()
    kayit = {
        "type": "assistant",
        "message": {
            "id": "msg-blank-lines",
            "model": "claude-sonnet-5-5",
            "usage": {"input_tokens": 1},
        },
    }
    (kok / "blank.jsonl").write_text(
        "\n   \t\nnot-json\n" + json.dumps(kayit) + "\n", encoding="utf-8"
    )

    sonuc = ice_aktar(kok, tmp_path / "olcer.sqlite")

    assert sonuc.bozuk_satir == 1
    assert sonuc.kullanim_satiri == 1


def test_web_arama_fiyati_ve_transkript_raporu(tmp_path):
    db = tmp_path / "olcer.sqlite"
    kok = tmp_path / "transkriptler"
    kok.mkdir()
    kayit = {
        "type": "assistant",
        "requestId": "req-1",
        "timestamp": "2026-12-04T10:00:00Z",
        "message": {
            "id": "msg-1",
            "model": "claude-sonnet-5-5",
            "usage": {
                "input_tokens": 0,
                "output_tokens": 0,
                "server_tool_use": {"web_search_requests": 2},
            },
        },
    }
    (kok / "synthetic.jsonl").write_text(json.dumps(kayit) + "\n", encoding="utf-8")
    ice_aktar(kok, db)

    (satir,) = satirlar(db)
    assert satir["web_arama"] == 2
    assert anthropic_kullanim({"usage": {}})["web_arama"] == 0
    assert anthropic_kullanim({"usage": {"server_tool_use": {"web_search_requests": 3}}})[
        "web_arama"
    ] == 3
    tablo = fiyatlari_yukle()
    assert tablo["web_arama"]["usd"] == pytest.approx(0.01)
    maliyet = maliyet_hesapla(tablo, "anthropic", satir["model"], web_arama=satir["web_arama"])
    assert maliyet.usd == pytest.approx(0.02)
    metin = rapor_metni(satirlar(db), tablo, {"USD_TRY": None, "aylik_tavan_TL": 1200})
    assert "web_arama" in metin and "$ web_arama" in metin and "0.0200" in metin


def test_eski_defter_web_arama_sutununu_goc_eder(tmp_path):
    db = tmp_path / "eski.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE cagri (id INTEGER PRIMARY KEY, zaman_utc TEXT)")
    con.execute("INSERT INTO cagri (zaman_utc) VALUES ('2026-01-01T00:00:00Z')")
    con.commit()
    con.close()

    con = baglan(db)
    try:
        sutunlar = {satir["name"] for satir in con.execute("PRAGMA table_info(cagri)")}
        assert "web_arama" in sutunlar
        assert con.execute("SELECT web_arama FROM cagri").fetchone()["web_arama"] == 0
    finally:
        con.close()


@pytest.mark.parametrize("deger", ["abc", "0", "-3"])
def test_gecersiz_ortam_kuru_cli_kod_2(monkeypatch, tmp_path, capsys, deger):
    from olcer.__main__ import main

    monkeypatch.setenv("OLCER_USD_TRY", deger)
    rc = main(["--db", str(tmp_path / "t.sqlite"), "kur"])
    assert rc == 2
    assert "Hata:" in capsys.readouterr().err


@pytest.mark.parametrize("deger", ["nan", "inf", "-inf"])
def test_sonlu_olmayan_kur_reddedilir(monkeypatch, deger):
    from olcer.rapor import ayarlari_yukle

    monkeypatch.setenv("OLCER_USD_TRY", deger)
    with pytest.raises(ValueError):
        ayarlari_yukle()
    with pytest.raises(ValueError):
        kur_getir(elle=float(deger))


def test_claude_code_klasorleri_repo_ve_ust_klasor(tmp_path, monkeypatch):
    from pathlib import Path

    from olcer import claude_code

    monkeypatch.delenv("OLCER_CC_KOK", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    repo = tmp_path / "tez" / "repo"
    repo.mkdir(parents=True)
    assert claude_code.claude_code_klasorleri(repo) == []

    ust = claude_code._klasor_adi(repo.parent)
    ic = claude_code._klasor_adi(repo)
    for k, mid in ((ust, "m-ust"), (ic, "m-ic")):
        k.mkdir(parents=True)
        satir = {"type": "assistant", "message": {"id": mid, "model": "claude-opus-5-5",
                 "usage": {"input_tokens": 1, "output_tokens": 2}}}
        (k / "s.jsonl").write_text(json.dumps(satir) + "\n", encoding="utf-8")
    # Üst klasörde yönlendirme dosyası yoksa yalnız repo klasörü (başka projeler karışmasın)
    assert claude_code.claude_code_klasorleri(repo) == [ic]
    (repo.parent / "AGENTS.md").write_text("Kurallar: repo/AGENTS.md", encoding="utf-8")
    assert claude_code.claude_code_klasorleri(repo) == [ic, ust]
    assert claude_code.claude_code_klasoru(repo) == ic

    monkeypatch.setattr(claude_code, "PROJE_KOKU", repo)
    sonuc = ice_aktar(db=tmp_path / "o.sqlite")
    assert (sonuc.dosya, sonuc.yeni) == (2, 2)

    monkeypatch.setenv("OLCER_CC_KOK", str(ust))
    assert claude_code.claude_code_klasorleri(repo) == [ust]
