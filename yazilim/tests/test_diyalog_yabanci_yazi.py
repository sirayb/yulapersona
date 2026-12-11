"""Latin dışı yazı ölçümü (CJK, Kiril, …) ve tek yeniden deneme. Yalnız sentetik ad ve veri."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3

import pytest

from bellek.depo import YENIDEN_DENEME_SUTUNLARI, Depo
from diyalog.dongu import Oturum, tur_seed, yeniden_seed
from diyalog.istem import ALFABE_NOTU, ISTEM_SURUMU, harita_rol_metni, rol_metni
from diyalog.karakter import karakter_yukle
from diyalog.saglayici import SahteDiyalog
from diyalog.yabanci import yabanci_yazi_mi, yabanci_yazi_say
from test_diyalog_dongu import _gecici  # noqa: F401  (autouse fixture)
from test_diyalog_dongu import klasor  # noqa: F401  (fixture)

GUN = dt.date(2026, 12, 8)
# Canlı sohbetteki kayma örneği; ad sentetik olanla değiştirildi.
CINCE = "Denizin ne kadar güzel bir晨曦啊，让人精神为之一振。"


def _yanit(yanit: str, ic: str = "Düşünüyorum.") -> str:
    return json.dumps({"ic": ic, "yanit": yanit}, ensure_ascii=False)


# ---------------------------------------------------------------- ölçüm

def test_ornek_cumle_cince_sayilir():
    # 晨曦啊 (3) + ， (1) + 让人精神为之一振 (8) + 。 (1)
    assert yabanci_yazi_say(CINCE) == 13


@pytest.mark.parametrize("metin", [
    "Şu ağaçların gölgesinde oturup çay içmek ne güzel, değil mi?",
    "Hâlâ İzmir'e gidip gelmiyor musun? Kâğıt, rüzgâr, hükûmet, millî.",
    "ÇĞİÖŞÜ çğıöşü âîû",
    "“Tırnak” ve «açı tırnak», ‘tek’ — uzun tire – kısa tire … üç nokta • madde",
    "Bugün 25°C, %40 nem; fiyat 12,50 ₺ / 3 € (± 2).",
    "Çok sevindim 😊🎉❤️👍🏽 🇹🇷 ✨",
    "",
])
def test_turkce_aksanli_emoji_noktalama_sifir(metin):
    assert yabanci_yazi_say(metin) == 0


@pytest.mark.parametrize("metin, beklenen", [
    ("Привет, как дела?", 13),                 # Kiril
    ("안녕하세요", 5),                           # Hangul
    ("こんにちは、カタカナ", 10),                 # Hiragana + CJK virgül + Katakana
    ("Merhaba مرحبا", 5),                      # Arapça
    ("αβγ", 3),                                # Yunanca
    ("สวัสดี", 6),                              # Tay
    ("नमस्ते", 6),                              # Devanagari
    ("Ne？Evet！", 2),                          # tam genişlik noktalama
    ("ＡＢＣ", 3),                              # tam genişlik Latin
])
def test_latin_disi_yazi_sayilir(metin, beklenen):
    assert yabanci_yazi_say(metin) == beklenen


def test_bloklardaki_emoji_istisna():
    assert not yabanci_yazi_mi("〽") and not yabanci_yazi_mi("㊙") and yabanci_yazi_mi("。")


# ---------------------------------------------------------------- istem

def test_istem_alfabe_notu_ve_surum():
    assert ISTEM_SURUMU == "diyalog-istem-7"  # istem-7: tetik koşulu
    assert "Yalnız Türkçe konuş, yabancı sözcük kullanma; " + ALFABE_NOTU in rol_metni("Deniz", True)
    assert ("Yalnız Türkçe konuş; " + ALFABE_NOTU + ".") in harita_rol_metni(
        "Ayşe", "kadin", 30, "Deniz", True, True, "Boğa")
    assert yabanci_yazi_say(ALFABE_NOTU) == 0


# ---------------------------------------------------------------- yeniden deneme

def _oturum(d, klasor, s, deney="Y"):
    kayit, kart = karakter_yukle("k1", klasor)
    return Oturum(d, kayit, kart, "u1", GUN, s, deney_id=deney, kisi_adi="Deniz")


def test_ilk_cince_ikinci_turkce(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_yanit(CINCE), _yanit("Sabah ne kadar güzel, değil mi?")])
    with Depo(tmp_path / "d.sqlite") as d:
        t = _oturum(d, klasor, s).tur("Günaydın", "notr")
        satir = d.con.execute("SELECT yanit, yabanci_yazi, yeniden_deneme, atilan_yanit, seed, "
                              "atilan_prompt_eval_count, atilan_eval_count, atilan_sure_ms, "
                              "prompt_eval_count FROM tur").fetchone()
    assert t.yanit == "Sabah ne kadar güzel, değil mi?"
    assert (t.yabanci_yazi, t.yeniden_deneme, t.atilan_yanit) == (0, 1, CINCE)
    assert len(s.istemler) == 2
    # aynı istem, farklı ama deterministik tohum
    assert s.istemler[0]["sistem"] == s.istemler[1]["sistem"]
    assert s.istemler[0]["mesajlar"] == s.istemler[1]["mesajlar"]
    ilk = tur_seed("Y", "k1", GUN, 1)
    assert s.istemler[0]["seed"] == ilk and s.istemler[1]["seed"] == yeniden_seed(ilk) != ilk
    assert satir["yanit"] == t.yanit and satir["atilan_yanit"] == CINCE
    assert (satir["yabanci_yazi"], satir["yeniden_deneme"], satir["seed"]) == (0, 1, yeniden_seed(ilk))
    # ilk denemenin token/süre sayıları ayrı alanda korunur
    assert satir["atilan_prompt_eval_count"] == satir["prompt_eval_count"] > 0
    assert satir["atilan_eval_count"] == len(_yanit(CINCE)) // 3 and satir["atilan_sure_ms"] == 0.0
    assert t.atilan_eval_count == satir["atilan_eval_count"]


def test_iki_yanit_da_bozuk_ikinci_kabul(tmp_path, klasor):  # noqa: F811
    ikinci = "Привет, nasılsın?"
    s = SahteDiyalog(yanitlar=[_yanit(CINCE), _yanit(ikinci), _yanit("Üçüncü kullanılmamalı.")])
    with Depo(tmp_path / "d.sqlite") as d:
        t = _oturum(d, klasor, s).tur("Selam", "notr")
        satir = d.con.execute("SELECT yabanci_yazi, yeniden_deneme, atilan_yanit FROM tur").fetchone()
    assert len(s.istemler) == 2 and len(s.yanitlar) == 1          # tek yeniden deneme
    assert t.yanit == ikinci and t.yabanci_yazi == 6 and t.yeniden_deneme == 1
    assert tuple(satir) == (6, 1, CINCE)


def test_temiz_yanitta_yeniden_deneme_yok(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_yanit("İyiyim, sen nasılsın?", ic="晨曦")])   # iç ses tetiklemez
    with Depo(tmp_path / "d.sqlite") as d:
        t = _oturum(d, klasor, s).tur("Nasılsın?", "notr")
        satir = d.con.execute("SELECT yabanci_yazi, yeniden_deneme, atilan_yanit, "
                              "atilan_prompt_eval_count FROM tur").fetchone()
    assert len(s.istemler) == 1
    assert (t.yabanci_yazi, t.yeniden_deneme, t.atilan_yanit) == (0, 0, None)
    assert tuple(satir) == (0, 0, None, None)


def test_bos_ve_atlanan_tur_null(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_yanit("")])
    with Depo(tmp_path / "d.sqlite") as d:
        o = _oturum(d, klasor, s)
        t1 = o.tur("bir", "notr")
        t2 = o.atla("iki", "notr")
        satir = [tuple(r) for r in d.con.execute(
            "SELECT yabanci_yazi, yeniden_deneme FROM tur ORDER BY sira")]
    assert (t1.yabanci_yazi, t1.yeniden_deneme) == (None, 0)
    assert (t2.yabanci_yazi, t2.yeniden_deneme) == (None, None)
    assert satir == [(None, 0), (None, None)]


def test_disa_aktar_jsonl_alanlari(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_yanit(CINCE), _yanit("Tamam.")])
    with Depo(tmp_path / "d.sqlite") as d:
        _oturum(d, klasor, s).tur("Selam", "notr")
        assert d.disa_aktar(tmp_path / "c.jsonl") == 1
    kayit = json.loads((tmp_path / "c.jsonl").read_text(encoding="utf-8"))
    assert kayit["yeniden_deneme"] == 1 and kayit["yabanci_yazi"] == 0
    assert kayit["atilan_yanit"] == CINCE and kayit["atilan_eval_count"] is not None


# ---------------------------------------------------------------- göç

def test_eski_sema_gocu(tmp_path):
    """Yeni sütunlardan önceki şema: açılışta tek işlemde eklenir, eski satırlarda NULL."""
    yol = tmp_path / "eski.sqlite"
    with Depo(yol):
        pass
    con = sqlite3.connect(yol)
    for sutun, _ in YENIDEN_DENEME_SUTUNLARI:
        con.execute(f"ALTER TABLE tur DROP COLUMN {sutun}")
    con.execute("INSERT INTO tur (oturum_id, sira, kullanici_metni, uyaran, yanit, p, a, d, dp, da, dd, "
                "istem_metni, istem_hash, geri_cagrilan_json, sizinti_json) VALUES "
                "(1, 1, 'm', 'notr', 'eski yanıt', 0,0,0,0,0,0, '', '', '[]', '[]')")
    con.commit()
    con.close()
    with Depo(yol) as d:
        adlar = {r["name"] for r in d.con.execute("PRAGMA table_info(tur)")}
        satir = d.con.execute("SELECT yanit, yabanci_yazi, yeniden_deneme, atilan_yanit, "
                              "atilan_prompt_eval_count, atilan_eval_count, atilan_sure_ms FROM tur"
                              ).fetchone()
    assert {s for s, _ in YENIDEN_DENEME_SUTUNLARI} <= adlar
    assert tuple(satir) == ("eski yanıt", None, None, None, None, None, None)
    with Depo(yol):   # ikinci açılış: göç yinelenmez, hata yok
        pass


def test_goc_yarida_kalirsa_hicbir_sutun_eklenmez(tmp_path, monkeypatch):
    yol = tmp_path / "yarim.sqlite"
    with Depo(yol):
        pass
    con = sqlite3.connect(yol)
    for sutun, _ in YENIDEN_DENEME_SUTUNLARI:
        con.execute(f"ALTER TABLE tur DROP COLUMN {sutun}")
    con.commit()
    con.close()
    import bellek.depo as depo_mod
    bozuk = YENIDEN_DENEME_SUTUNLARI[:2] + YENIDEN_DENEME_SUTUNLARI[:1]   # yinelenen sütun: hata
    monkeypatch.setattr(depo_mod, "YENIDEN_DENEME_SUTUNLARI", bozuk)
    with pytest.raises(sqlite3.OperationalError):
        Depo(yol)
    con = sqlite3.connect(yol)
    adlar = {r[1] for r in con.execute("PRAGMA table_info(tur)")}
    con.close()
    assert not adlar & {s for s, _ in YENIDEN_DENEME_SUTUNLARI}
