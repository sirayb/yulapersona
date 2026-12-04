"""Bağımsız Tester doğrulaması: olcer (ölçer kodunun ayrıştırma mantığını yeniden kullanmadan).

- Claude Code transkriptleri: testin kendi tarayıcısı (`_tara`) ile model başına token toplamı,
  ölçerin içe aktarma sonucuyla karşılaştırılır.
- Maliyet: fiyatlar.json değerleriyle ELLE hesaplanmış vakalar.
- Claude Code'un kendi `cost-state` kaydı (modelUsage.costUSD) ile fiyat tablosu çapraz kontrolü.
- Kur: sahte XML, Unit != 1, ağ hatasında son bilinen kur.
- `tahmin`: elle hesap.
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest

from olcer import __main__ as cli
from olcer import claude_code, fiyat, rapor
from olcer.kur import Kur, kur_getir, tcmb_ayristir

GERCEK_KOK = claude_code.claude_code_klasoru()
ALANLAR = ("in", "out", "cr", "cw", "cw5", "cw1")


# ----------------------------------------------------------------------------- bağımsız tarayıcı
def _tara(kok: Path) -> dict[str, dict[str, int]]:
    """type=='assistant' + usage, message.id ile tekilleştir (ilk görülen), model başına topla."""
    gorulen: dict[str, tuple[str, dict]] = {}
    for dosya in sorted(Path(kok).rglob("*.jsonl")):
        for satir in dosya.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(satir)
            except json.JSONDecodeError:
                continue
            if not isinstance(d, dict) or d.get("type") != "assistant":
                continue
            m = d.get("message") or {}
            u = m.get("usage")
            if not isinstance(u, dict):
                continue
            k = m.get("id") or d.get("requestId") or d.get("uuid")
            if k and k not in gorulen:
                gorulen[k] = (m.get("model") or "bilinmiyor", u)
    toplam: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(("n",) + ALANLAR, 0))
    for model, u in gorulen.values():
        cc = u.get("cache_creation") or {}
        t = toplam[model]
        t["n"] += 1
        t["in"] += u.get("input_tokens") or 0
        t["out"] += u.get("output_tokens") or 0
        t["cr"] += u.get("cache_read_input_tokens") or 0
        t["cw"] += u.get("cache_creation_input_tokens") or 0
        t["cw5"] += cc.get("ephemeral_5m_input_tokens") or 0
        t["cw1"] += cc.get("ephemeral_1h_input_tokens") or 0
    return dict(toplam)


def _defter_toplami(db: Path) -> dict[str, dict[str, int]]:
    con = sqlite3.connect(db)
    try:
        sonuc = {}
        for r in con.execute(
            "SELECT model, COUNT(*), SUM(input_tokens), SUM(output_tokens), SUM(cache_read_tokens),"
            " SUM(cache_write_tokens), SUM(cache_write_1h_tokens) FROM cagri"
            " WHERE amac='gelistirme_claude_code' GROUP BY model"
        ):
            sonuc[r[0]] = {"n": r[1], "in": r[2], "out": r[3], "cr": r[4], "cw": r[5], "cw1": r[6]}
        return sonuc
    finally:
        con.close()


def _asistan(kimlik, model, usage, sid="s1", rid=None):
    return json.dumps({
        "type": "assistant", "sessionId": sid, "requestId": rid or f"req_{kimlik}",
        "timestamp": "2026-12-01T10:00:00.000Z",
        "message": {"id": kimlik, "model": model, "usage": usage},
    })


def _usage(i, o, cr, cw5, cw1):
    return {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": cr,
            "cache_creation_input_tokens": cw5 + cw1,
            "cache_creation": {"ephemeral_5m_input_tokens": cw5, "ephemeral_1h_input_tokens": cw1}}


# ----------------------------------------------------------------------------- 1/4 sentetik
def test_sentetik_transkript_toplam_ve_tekillestirme(tmp_path):
    kok = tmp_path / "proje"
    (kok / "alt" / "subagents").mkdir(parents=True)
    u1 = _usage(10, 20, 300, 40, 50)
    u2 = _usage(1, 2, 3, 4, 0)
    u3 = _usage(7, 8, 9, 0, 6)
    # m1: üç içerik bloğu satırı (aynı id, aynı usage); m2 başka dosyada tekrarlanır
    (kok / "a.jsonl").write_text("\n".join([
        _asistan("m1", "claude-sonnet-5-5", u1), _asistan("m1", "claude-sonnet-5-5", u1),
        _asistan("m1", "claude-sonnet-5-5", u1), _asistan("m2", "claude-opus-5-5", u2),
        '{"type":"user","message":{"usage":{"input_tokens":999}}}', "bozuk{", "",
    ]), encoding="utf-8")
    (kok / "alt" / "subagents" / "b.jsonl").write_text("\n".join([
        _asistan("m2", "claude-opus-5-5", u2), _asistan("m3", "claude-haiku-5-5", u3, sid="s2"),
    ]), encoding="utf-8")
    beklenen = _tara(kok)
    assert beklenen["claude-sonnet-5-5"] == dict(n=1, **{"in": 10, "out": 20, "cr": 300, "cw": 90, "cw5": 40, "cw1": 50})
    assert beklenen["claude-opus-5-5"]["n"] == 1 and beklenen["claude-haiku-5-5"]["cw1"] == 6

    db = tmp_path / "o.sqlite"
    s1 = claude_code.ice_aktar(kok, db)
    assert (s1.tekil_mesaj, s1.yeni, s1.zaten_vardi, s1.bozuk_satir) == (3, 3, 0, 1)
    ilk = _defter_toplami(db)
    for model, t in beklenen.items():
        for alan in ("n", "in", "out", "cr", "cw", "cw1"):
            assert ilk[model][alan] == t[alan], (model, alan)

    # 4: ikinci çalıştırma toplamı değiştirmez
    s2 = claude_code.ice_aktar(kok, db)
    assert (s2.yeni, s2.zaten_vardi) == (0, 3)
    assert _defter_toplami(db) == ilk

    # yeni bir mesaj eklenince yalnızca o eklenir
    with open(kok / "a.jsonl", "a", encoding="utf-8") as f:
        f.write("\n" + _asistan("m4", "claude-sonnet-5-5", _usage(1, 1, 1, 1, 1)))
    s3 = claude_code.ice_aktar(kok, db)
    assert (s3.yeni, s3.zaten_vardi) == (1, 3)
    son = _defter_toplami(db)
    assert son["claude-sonnet-5-5"]["n"] == 2 and son["claude-sonnet-5-5"]["out"] == 21
    assert son["claude-opus-5-5"] == ilk["claude-opus-5-5"]


def test_ttl_kirilimi_yoksa_5dk_varsayimi(tmp_path):
    kok = tmp_path / "p"
    kok.mkdir()
    u = {"input_tokens": 1, "output_tokens": 1, "cache_read_input_tokens": 0,
         "cache_creation_input_tokens": 100}
    (kok / "a.jsonl").write_text(_asistan("x1", "claude-sonnet-5-5", u), encoding="utf-8")
    db = tmp_path / "o.sqlite"
    claude_code.ice_aktar(kok, db)
    con = sqlite3.connect(db)
    r = con.execute("SELECT cache_write_tokens, cache_write_1h_tokens, cache_ttl_varsayim FROM cagri").fetchone()
    assert r == (100, 0, 1)


# ----------------------------------------------------------------------------- 1/4 gerçek veri
@pytest.mark.skipif(not GERCEK_KOK.exists(), reason="gerçek Claude Code transkript klasörü bu makinede yok")
def test_gercek_transkript_bagimsiz_toplam_olcer_ile_ayni(tmp_path):
    """Aktif oturum dosyaları büyüdüğü için tarama-aktarma-tarama aynı çıkana dek en çok 5 deneme."""
    db = tmp_path / "gercek.sqlite"
    for _ in range(5):
        once = _tara(GERCEK_KOK)
        sonuc = claude_code.ice_aktar(GERCEK_KOK, db)
        sonra = _tara(GERCEK_KOK)
        if once == sonra:
            break
    else:
        pytest.fail("transkriptler sürekli değişti; kararlı karşılaştırma yapılamadı")
    defter = _defter_toplami(db)
    assert set(defter) == set(sonra)
    for model, t in sonra.items():
        for alan in ("n", "in", "out", "cr", "cw", "cw1"):
            assert defter[model][alan] == t[alan], (model, alan)
        # TTL kırılımı toplamı cache_creation'a eşit olmalı (varsayım işareti gerekmez)
        assert t["cw5"] + t["cw1"] == t["cw"], model
    # 4: ikinci içe aktarma yeni satır eklemez
    ikinci = claude_code.ice_aktar(GERCEK_KOK, db)
    assert ikinci.zaten_vardi == ikinci.tekil_mesaj - ikinci.yeni
    assert _defter_toplami(db).keys() == defter.keys()


# ----------------------------------------------------------------------------- 2 cost-state çapraz kontrol
def _son_cost_state():
    son = {}
    for dosya in sorted(GERCEK_KOK.rglob("*.jsonl")):
        for satir in dosya.read_text(encoding="utf-8").splitlines():
            if '"cost-state"' not in satir:
                continue
            try:
                d = json.loads(satir)
            except json.JSONDecodeError:
                continue
            if d.get("type") == "cost-state":
                son[d["sessionId"]] = d
    return son


@pytest.mark.skipif(not GERCEK_KOK.exists(), reason="gerçek transkript klasörü yok")
def test_fiyat_tablosu_claude_code_kendi_maliyetiyle_ayni():
    """Claude Code'un kendi modelUsage token sayıları + fiyatlar.json -> costUSD.

    Sonnet/Opus: tam eşleşme beklenir (TTL kırılımı sınıflandırılmış kayıtlarda). Haiku: fark =
    webSearchRequests x 0.01 USD (web arama ücreti ölçerde yok)."""
    tablo = fiyat.fiyatlari_yukle()
    # modelUsage toplamdır; Haiku kademesi istek başına uygulanır, toplamda uygulanamaz.
    # Haiku istekleri ≤100K olduğundan kısa kademe (uzun_istem kaldırılmış kopya) kullanılır.
    tablo["modeller"]["claude-haiku-5-5"].pop("uzun_istem")
    kontrol = 0
    for sid, c in _son_cost_state().items():
        for model, u in c["modelUsage"].items():
            cw = u["cacheCreationInputTokens"]
            c5 = u.get("cacheCreationEphemeral5mInputTokens", 0)
            c1 = u.get("cacheCreationEphemeral1hInputTokens", 0)
            if c5 + c1 != cw:  # eski kayıt: TTL kırılımı eksik; fiyatlanış belirsiz, atla
                continue
            m = fiyat.maliyet_hesapla(tablo, "anthropic", model, u["inputTokens"], u["outputTokens"],
                                      u["cacheReadInputTokens"], cw, c1)
            beklenen = u["costUSD"] - 0.01 * u.get("webSearchRequests", 0)
            assert m.usd == pytest.approx(beklenen, rel=1e-6, abs=1e-9), (sid, model)
            kontrol += 1
    assert kontrol >= 3


# ----------------------------------------------------------------------------- 3 elle maliyet
@pytest.fixture(scope="module")
def tablo():
    return fiyat.fiyatlari_yukle()


def test_fiyat_degerleri_beklenen(tablo):
    m = tablo["modeller"]
    assert (m["claude-opus-5-5"]["input"], m["claude-opus-5-5"]["output"], m["claude-opus-5-5"]["cache_read"]) == (4, 20, 0.20)
    assert (m["claude-sonnet-5-5"]["input"], m["claude-sonnet-5-5"]["output"], m["claude-sonnet-5-5"]["cache_read"]) == (2, 10, 0.10)
    assert (m["claude-haiku-5-5"]["input"], m["claude-haiku-5-5"]["output"]) == (0.10, 0.50)
    assert m["claude-haiku-5-5"]["uzun_istem"]["esik_token"] == 100000


def test_opus_5dk_ve_1sa_yazma(tablo):
    # in 1000*4 + out 2000*20 + cr 10000*0.2 + 5dk 3000*5 + 1sa 2000*8 (USD/1M)
    # = 4000 + 40000 + 2000 + 15000 + 16000 = 77000 / 1e6
    m = fiyat.maliyet_hesapla(tablo, "anthropic", "claude-opus-5-5", 1000, 2000, 10000, 5000, 2000)
    assert m.usd == pytest.approx(0.077) and not m.eksik


def test_sonnet(tablo):
    # in 1e6*2=2 ; out 1e5*10=1 ; cr 5e6*0.1=0.5 ; 5dk 6e5*2.5=1.5 ; 1sa 4e5*4=1.6  -> 6.6
    m = fiyat.maliyet_hesapla(tablo, "anthropic", "claude-sonnet-5-5", 1_000_000, 100_000, 5_000_000,
                              1_000_000, 400_000)
    assert m.usd == pytest.approx(6.6)


def test_haiku_kisa_istem(tablo):
    # istem = 50000+20000+20000 = 90000 <= 100K -> kısa kademe:
    # in .05M*0.1=.005 ; out .01M*.5=.005 ; cr .02M*.01=.0002 ; 5dk .02M*.125=.0025 -> .0127
    m = fiyat.maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 50_000, 10_000, 20_000, 20_000, 0)
    assert m.usd == pytest.approx(0.0127)


def test_haiku_uzun_istem(tablo):
    # istem = 80000+20000+20000 = 120000 > 100K -> uzun kademe (in .5 out 2.5; cr .05; 5dk .625; 1sa 1.0):
    # .04 + .025 + .001 + .00625 + .01 = .08225
    m = fiyat.maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 80_000, 10_000, 20_000, 20_000, 10_000)
    assert m.usd == pytest.approx(0.08225)


def test_haiku_esik_tam_100k_kisa_kademe(tablo):
    kisa = fiyat.maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 100_000, 0)
    uzun = fiyat.maliyet_hesapla(tablo, "anthropic", "claude-haiku-5-5", 100_001, 0)
    assert kisa.usd == pytest.approx(0.01)       # 100000 * 0.10 / 1e6
    assert uzun.usd == pytest.approx(0.0500005)  # 100001 * 0.50 / 1e6


def test_bilinmeyen_model_eksik_ve_ollama_sifir(tablo):
    m = fiyat.maliyet_hesapla(tablo, "anthropic", "claude-yok-9", 10, 10)
    assert m.eksik and m.usd == 0
    o = fiyat.maliyet_hesapla(tablo, "ollama", "llama3.2:3b", 1000, 1000)
    assert o.usd == 0 and not o.eksik


# ----------------------------------------------------------------------------- 5 kur
def _xml(unit="1", satis="50.8851", tarih="03.12.2026"):
    return (f'<?xml version="1.0"?><Tarih_Date Tarih="{tarih}"><Currency CurrencyCode="USD">'
            f"<Unit>{unit}</Unit><ForexBuying>1</ForexBuying><ForexSelling>{satis}</ForexSelling>"
            f"</Currency></Tarih_Date>").encode()


def test_kur_ayristirma_unit_1_ve_100():
    assert tcmb_ayristir(_xml()) == ("03.12.2026", pytest.approx(50.8851))
    assert tcmb_ayristir(_xml(unit="100", satis="5088.51")) == ("03.12.2026", pytest.approx(50.8851))
    assert tcmb_ayristir(_xml(unit=" 10 ", satis=" 508.851 "))[1] == pytest.approx(50.8851)


def test_kur_bos_satis_hata():
    with pytest.raises(ValueError):
        tcmb_ayristir(_xml(satis=""))


def test_kur_onbellek_ve_ag_hatasinda_son_bilinen(tmp_path):
    db = tmp_path / "k.sqlite"
    gun1, gun2 = date(2026, 12, 3), date(2026, 12, 4)
    cagri = []

    def iyi():
        cagri.append(1)
        return _xml(unit="100", satis="5088.51")

    k1 = kur_getir(db, indir=iyi, bugun=gun1)
    assert k1.deger == pytest.approx(50.8851) and len(cagri) == 1
    kur_getir(db, indir=iyi, bugun=gun1)   # aynı gün: önbellek, yeni istek yok
    assert len(cagri) == 1

    def kotu():
        raise OSError("ağ yok")

    k2 = kur_getir(db, indir=kotu, bugun=gun2)  # ertesi gün, ağ hatası -> son bilinen
    assert k2.deger == pytest.approx(50.8851)
    assert "SON BİLİNEN" in k2.aciklama and "03.12.2026" in k2.aciklama

    k3 = kur_getir(tmp_path / "bos.sqlite", indir=kotu, bugun=gun2)  # hiç kayıt yok
    assert k3.deger is None

    # bozuk XML de ağ hatası gibi son bilinene düşer
    k4 = kur_getir(db, indir=lambda: b"<html>hata</html>", bugun=gun2)
    assert k4.deger == pytest.approx(50.8851)

    assert kur_getir(db, elle=47.5, indir=kotu, bugun=gun2).deger == 47.5


# ----------------------------------------------------------------------------- 6 tahmin
AYAR = {"USD_TRY": 50.0, "aylik_tavan_TL": 1200, "uyari_orani": 0.8}


def test_tahmin_sonnet_elle(tablo):
    # tur başı: in 20000*2=.04 ; out 1000*10=.01 ; cr 50000*.1=.005 ; 5dk 2000*2.5=.005 ; 1sa 3000*4=.012
    #   = .072 USD ; x100 tur = 7.2 USD ; x50 = 360 TL ; tavan 1200*10 = 12000 -> %3
    t = rapor.tahmin(tablo, AYAR, model="claude-sonnet-5-5", tur=100, girdi=20000, cikti=1000,
                     cache_okuma=50000, cache_yazma=2000, cache_yazma_1sa=3000)
    assert t["tur_basi_usd"] == pytest.approx(0.072)
    assert t["toplam_usd"] == pytest.approx(7.2)
    assert t["toplam_tl"] == pytest.approx(360)
    assert t["toplam_tavan_tl"] == 12000
    assert t["tavana_oran"] == pytest.approx(0.03)


def test_tahmin_haiku_kademe_tur_basina(tablo):
    # girdi 150000 > 100K -> uzun kademe: .15M*.5=.075 + .001M*2.5=.0025 = .0775 ; x10 = .775
    t = rapor.tahmin(tablo, AYAR, model="claude-haiku-5-5", tur=10, girdi=150000, cikti=1000)
    assert t["toplam_usd"] == pytest.approx(0.775)
    # 60000 girdi + 50000 cache okuma = 110000 > 100K -> uzun: .03 + .0025(50000*.05/1e6) + .0025 = .035
    t2 = rapor.tahmin(tablo, AYAR, model="claude-haiku-5-5", tur=1, girdi=60000, cikti=1000, cache_okuma=50000)
    assert t2["toplam_usd"] == pytest.approx(0.035)


def test_tahmin_komutu_cikti(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(cli.rapor, "ayarlari_yukle", lambda *a, **k: dict(AYAR))
    monkeypatch.setattr(cli, "kur_getir", lambda *a, **k: Kur(50.0, "sahte"))
    rc = cli.main(["--db", str(tmp_path / "t.sqlite"), "tahmin", "--model", "claude-sonnet-5-5",
                   "--tur", "100", "--girdi", "20000", "--cikti", "1000", "--cache-okuma", "50000",
                   "--cache-yazma", "2000", "--cache-yazma-1sa", "3000"])
    assert rc == 0
    cikti = capsys.readouterr().out
    assert "0.072000 USD" in cikti and "7.2000 USD" in cikti and "360.00 TL" in cikti and "%3.00" in cikti


def test_tahmin_bilinmeyen_model_eksik(tablo):
    t = rapor.tahmin(tablo, AYAR, model="yok-model", tur=5, girdi=10, cikti=10)
    assert t["eksik"] and t["toplam_usd"] == 0
