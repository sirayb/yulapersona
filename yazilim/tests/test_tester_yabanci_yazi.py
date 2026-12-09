"""Tester: Latin dışı yazı ölçümü ve tek yeniden deneme, kara kutu kenar durumları. Sentetik veri."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from dataclasses import dataclass

import pytest

from bellek.depo import YENIDEN_DENEME_SUTUNLARI, Depo
from diyalog.dongu import Oturum, tur_seed, yeniden_seed
from diyalog.istem import Kosul
from diyalog.karakter import karakter_yukle
from diyalog.saglayici import SahteDiyalog
from diyalog.yabanci import yabanci_yazi_say
from test_diyalog_dongu import _gecici  # noqa: F401
from test_diyalog_dongu import klasor  # noqa: F401

GUN = dt.date(2026, 12, 8)
CINCE = "Denizin ne kadar güzel bir晨曦啊，让人精神为之一振。"


def _y(yanit, ic="Düşünüyorum."):
    return json.dumps({"ic": ic, "yanit": yanit}, ensure_ascii=False)


# ---------------------------------------------------------------- ölçüm kenar durumları

@pytest.mark.parametrize("metin", [
    "İstanbul'da ILIK ılık İİıI",              # Türkçe büyük İ / ı
    "âîûÂÎÛ Hâlâ kâr",                          # şapkalılar
    "Azərbaycan dili: ə Ə",                    # Azerice schwa Latin Extended-B: SAYILMAZ (karar: Latin)
    "¿Qué? ¡Hola!",                            # İspanyolca işaretler
    "∑ ∞ ≠ ≤ ∫ √ x² × ÷ ½ ℃ №",                # matematik/sembol (π ayrı testte: sayılır)
    "👨‍👩‍👧‍👦 🏳️‍🌈 🇹🇷 🇯🇵 1️⃣ ❤️ 🧑🏽‍💻",       # ZWJ, bayrak, keycap, ten tonu
    "‍​️ ",                 # ZWJ, ZWSP, VS16, NBSP
    "ß ø æ œ ł đ ő ű ñ",                        # diğer Latin
    "é ñ",                          # birleşik aksan
    "�",                                   # bozuk-karakter yerine geçen işaret
])
def test_sifir(metin):
    assert yabanci_yazi_say(metin) == 0


def test_pi_yunanca_blokta_sayilir():
    """π (U+03C0) matematik sembolü olarak kullanılsa da Yunanca blokta: sayılır (bilinen yan etki)."""
    assert yabanci_yazi_say("∑ ∞ π² ½") == 1


@pytest.mark.parametrize("metin, n", [
    ("a晨b", 1),                       # tek Han karakteri
    ("𠀀", 1),                          # BMP dışı Han (U+20000)
    ("，", 1), ("。", 1), ("！", 1),     # tam genişlik / CJK noktalama
    ("１２３", 3),                      # tam genişlik rakam (bilinen yan etki: sayılır)
    ("　", 1),                      # ideografik boşluk sayılır
    ("Merhaba, привет and 你好 ok", 6 + 2),
    ("ﷲ", 1),                           # Arapça sunum
    ("αβγ π", 4),
    ("ㅋㅋㅋ", 3),
])
def test_sayilir(metin, n):
    assert yabanci_yazi_say(metin) == n


def test_none_ve_bos():
    assert yabanci_yazi_say(None) == 0 and yabanci_yazi_say("") == 0


def test_kapsam_disi_yazilar_sayilmaz():
    """Belgelenmiş boşluk (README): blok tablosunda olmayan nadir yazılar sayılmaz — Moğol, N'Ko,
    Çerokee, Tifinağ, matematiksel alfanümerik. Tay bahtı Tay blokta: sayılır."""
    gozlem = {ad: yabanci_yazi_say(c) for ad, c in
              {"mogol": "ᠠ", "nko": "߀", "cerokee": "Ꭰ", "tifinag": "ⴰ",
               "matematik_a": "\U0001d400", "tay_bahtı": "฿"}.items()}
    assert gozlem == {"mogol": 0, "nko": 0, "cerokee": 0, "tifinag": 0, "matematik_a": 0,
                      "tay_bahtı": 1}


# ---------------------------------------------------------------- sağlayıcılar

@dataclass
class _Patlayan(SahteDiyalog):
    patla_n: int = 1          # n. çağrıda istisna

    def yanitla(self, *a, **k):
        if len(self.istemler) + 1 == self.patla_n:
            self.istemler.append({"sistem": a[0], "mesajlar": a[1], "seed": k.get("seed")})
            raise RuntimeError("ağ koptu")
        return super().yanitla(*a, **k)


def _oturum(d, klasor, s, kosul=None, deney="T"):
    kayit, kart = karakter_yukle("k1", klasor)
    return Oturum(d, kayit, kart, "u1", GUN, s, deney_id=deney, kisi_adi="Deniz", kosul=kosul)


def _say(d, tablo):
    return d.con.execute(f"SELECT COUNT(*) FROM {tablo}").fetchone()[0]


@pytest.mark.parametrize("patla_n", [1, 2])
def test_saglayici_istisnasi_db_tutarli(tmp_path, klasor, patla_n):  # noqa: F811
    s = _Patlayan(yanitlar=[_y(CINCE), _y("Tamam, iyiyim.")], patla_n=patla_n)
    with Depo(tmp_path / "d.sqlite") as d:
        o = _oturum(d, klasor, s)
        durum = (o.sira, o.delta, o.anlik, o.iliski)
        tur0, olay0 = _say(d, "tur"), _say(d, "olay")
        with pytest.raises(RuntimeError):
            o.tur("Çok kötü bir gün geçirdim, üzgünüm", "elestiri")
        # hiçbir satır yazılmadı, bellek içi durum ilerlemedi, açık işlem yok
        assert (_say(d, "tur"), _say(d, "olay")) == (tur0, olay0)
        assert (o.sira, o.delta, o.anlik, o.iliski) == durum
        assert not d.con.in_transaction
        # oturum sağlıklı: sonraki tur 1. sıraya yazılır
        s.patla_n = 0
        s.yanitlar[:] = [_y("Merhaba!")]
        t = o.tur("Selam", "notr")
        assert t.sira == 1 and t.yeniden_deneme == 0
        assert _say(d, "tur") == tur0 + 1


def test_kaydet_hatasinda_rollback(tmp_path, klasor, monkeypatch):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_y(CINCE), _y("Tamam.")])
    with Depo(tmp_path / "d.sqlite") as d:
        o = _oturum(d, klasor, s)

        def boz(*a, **k):
            raise sqlite3.IntegrityError("zorla")
        monkeypatch.setattr(d, "tur_ekle", boz)
        with pytest.raises(sqlite3.IntegrityError):
            o.tur("Bugün çok mutluyum, harika!", "ovgu")
        assert _say(d, "tur") == 0 and o.sira == 0 and not d.con.in_transaction


def test_ikinci_deneme_bos(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_y(CINCE), _y("")])
    with Depo(tmp_path / "d.sqlite") as d:
        t = _oturum(d, klasor, s).tur("Selam", "notr")
        r = d.con.execute("SELECT yabanci_yazi, yeniden_deneme, atilan_yanit FROM tur").fetchone()
    assert (t.yanit, t.yabanci_yazi, t.yeniden_deneme) == ("", None, 1)
    assert tuple(r) == (None, 1, CINCE)


def test_ilk_bos_yeniden_deneme_yok(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_y(""), _y("kullanılmaz")])
    with Depo(tmp_path / "d.sqlite") as d:
        t = _oturum(d, klasor, s).tur("Selam", "notr")
    assert len(s.istemler) == 1 and t.yeniden_deneme == 0


def test_json_bozuk_cince_ham_metin_da_tetikler(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=["这是一个测试", _y("Türkçe cevap.")])
    with Depo(tmp_path / "d.sqlite") as d:
        t = _oturum(d, klasor, s).tur("Selam", "notr")
    assert len(s.istemler) == 2 and t.yanit == "Türkçe cevap." and t.atilan_yanit == "这是一个测试"


def test_atilan_yanit_gecmise_girmez(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_y(CINCE), _y("Birinci."), _y("İkinci.")])
    with Depo(tmp_path / "d.sqlite") as d:
        o = _oturum(d, klasor, s)
        o.tur("bir", "notr")
        o.tur("iki", "notr")
    son = s.istemler[-1]
    tum = json.dumps(son, ensure_ascii=False)
    assert "晨曦" not in tum and "Birinci." in tum


def test_eslesik_tohum(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_y(CINCE), _y("Tamam.")])
    with Depo(tmp_path / "d.sqlite") as d:
        _oturum(d, klasor, s, kosul=Kosul(eslesik_tohum=True)).tur("Selam", "notr")
        kayitli = d.con.execute("SELECT seed FROM tur").fetchone()[0]
    ilk = tur_seed("T", "k1", GUN, 1, True)
    assert ilk != tur_seed("T", "k1", GUN, 1, False)
    assert s.istemler[0]["seed"] == ilk
    assert s.istemler[1]["seed"] == yeniden_seed(ilk) == kayitli


def test_yeniden_seed_deterministik_ve_ayri():
    assert yeniden_seed(5) == yeniden_seed(5) != 5
    assert yeniden_seed(5) != yeniden_seed(6)
    assert 0 <= yeniden_seed(2**31 - 1) <= 0x7FFFFFFF


def test_sabit_blok_turlar_arasi_ve_yeniden_denemede_ayni(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_y("Bir."), _y(CINCE), _y("İki."), _y("Üç.")])
    sabitler, sistemler = [], []
    with Depo(tmp_path / "d.sqlite") as d:
        o = _oturum(d, klasor, s)
        for m in ("a", "b", "c"):
            o.tur(m, "notr")
            sabitler.append(o.son_istem.sabit().encode("utf-8"))
            sistemler.append(o.son_istem.sistem)
    assert len(set(sabitler)) == 1 and sabitler[0]
    assert all(x.startswith(sabitler[0].decode()) for x in sistemler)
    # yeniden deneme (2. tur) istemleri: aynı sistem metni
    assert s.istemler[1]["sistem"] == s.istemler[2]["sistem"]
    assert "Çince" in sabitler[0].decode()


def test_atlanan_tur_alanlari_ve_disa_aktar(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[_y(CINCE), _y("Tamam.")])
    with Depo(tmp_path / "d.sqlite") as d:
        o = _oturum(d, klasor, s)
        o.tur("bir", "notr")
        o.atla("iki", "notr")
        assert d.disa_aktar(tmp_path / "c.jsonl") == 2
    k = [json.loads(x) for x in (tmp_path / "c.jsonl").read_text(encoding="utf-8").splitlines()]
    for ad, _ in YENIDEN_DENEME_SUTUNLARI:
        assert ad in k[0] and ad in k[1]
    assert k[1]["yeniden_deneme"] is None and k[1]["atilan_yanit"] is None
    assert k[0]["atilan_yanit"] == CINCE


# ---------------------------------------------------------------- göç

def _sutun_sil(yol, adlar):
    con = sqlite3.connect(yol)
    for a in adlar:
        con.execute(f"ALTER TABLE tur DROP COLUMN {a}")
    con.commit()
    con.close()


def test_kismi_goc_kalan_sutunlar_eklenir(tmp_path):
    """Eski sürüm üç sütunu eklemiş ve durmuş: açılışta yalnız eksikler eklenir."""
    yol = tmp_path / "k.sqlite"
    with Depo(yol):
        pass
    _sutun_sil(yol, [s for s, _ in YENIDEN_DENEME_SUTUNLARI[3:]])
    with Depo(yol) as d:
        adlar = {r["name"] for r in d.con.execute("PRAGMA table_info(tur)")}
    assert {s for s, _ in YENIDEN_DENEME_SUTUNLARI} <= adlar


def test_basarisiz_goc_sonra_basarili(tmp_path, monkeypatch):
    yol = tmp_path / "g.sqlite"
    with Depo(yol):
        pass
    _sutun_sil(yol, [s for s, _ in YENIDEN_DENEME_SUTUNLARI])
    import bellek.depo as dm
    monkeypatch.setattr(dm, "YENIDEN_DENEME_SUTUNLARI",
                        YENIDEN_DENEME_SUTUNLARI + (("atilan_yanit", "TEXT"),))
    with pytest.raises(sqlite3.OperationalError):
        Depo(yol)
    monkeypatch.undo()
    with Depo(yol) as d:      # kilitli/yarım kalmış işlem bırakılmamış olmalı
        adlar = {r["name"] for r in d.con.execute("PRAGMA table_info(tur)")}
    assert {s for s, _ in YENIDEN_DENEME_SUTUNLARI} <= adlar


def test_eski_db_ile_yeni_tur_ve_eski_satir_null(tmp_path, klasor):  # noqa: F811
    yol = tmp_path / "e.sqlite"
    s = SahteDiyalog(yanitlar=[_y("Eski tur.")])
    with Depo(yol) as d:
        _oturum(d, klasor, s, deney="E").tur("bir", "notr")
    _sutun_sil(yol, [x for x, _ in YENIDEN_DENEME_SUTUNLARI])
    s2 = SahteDiyalog(yanitlar=[_y(CINCE), _y("Yeni tur.")])
    with Depo(yol) as d:
        # aynı oturum eski sürümle açılmış (istem sürümü aynı): devam eder
        t = _oturum(d, klasor, s2, deney="E").tur("iki", "notr")
        satirlar = [tuple(r) for r in d.con.execute(
            "SELECT sira, yabanci_yazi, yeniden_deneme FROM tur ORDER BY sira")]
    assert t.sira == 2 and t.yeniden_deneme == 1
    assert satirlar == [(1, None, None), (2, 0, 1)]
