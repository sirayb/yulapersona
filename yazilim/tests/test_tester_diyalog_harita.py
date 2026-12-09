"""Tester: diyalog tur 3 ek denetimleri (eski veritabanı ile devam, persona koşulu, sabit önek)."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from bellek.depo import Depo
from diyalog.dongu import Oturum
from diyalog.istem import Kosul
from diyalog.karakter import karakter_yukle
from diyalog.saglayici import SahteDiyalog
from test_diyalog_dongu import _gecici  # noqa: F401  (autouse fixture)
from test_diyalog_dongu import harita_kart_klasoru, klasor, klasor_persona  # noqa: F401  (fixture)

GUN = dt.date(2026, 12, 8)


def test_eski_db_kart_turu_yok_anlasilir_hata(tmp_path, klasor):
    """Eski kayıt: kosul_json'da kart_turu yok, kart_hash NULL -> anlaşılır hata, çökme yok."""
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E").tur("selam", "notr")
        eski = {k: v for k, v in Kosul().model_dump().items() if k != "kart_turu"}
        d.con.execute("UPDATE oturum SET kosul_json=?, kart_hash=NULL",
                      (json.dumps(eski, sort_keys=True),))
        d.commit()
        with pytest.raises(ValueError) as e:
            Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E")
        assert "kosul_json" in str(e.value) and "deney_id" in str(e.value)
        # yalnız kart_hash NULL (kosul aynı): --zorla gerektirir, mesaj yönlendirir
        d.con.execute("UPDATE oturum SET kosul_json=?", (json.dumps(Kosul().model_dump(), sort_keys=True,
                                                                     ensure_ascii=False),))
        d.commit()
        with pytest.raises(ValueError, match="zorla"):
            Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E")
        assert Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E", zorla=True).sira == 1


def test_persona_kosulu_sahte_saglayici(tmp_path, klasor_persona):
    kayit, kart = karakter_yukle("k1", klasor_persona)
    s = SahteDiyalog(num_ctx=4096)
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, kosul=Kosul(kart_turu="persona"), deney_id="P",
                   kisi_adi="Deniz")
        t = o.tur("Merhaba", "notr")
        assert t.yanit and not t.sizinti
    assert s.istemler


def test_sabit_onek_gun_ve_tur_boyunca(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        for gun in (GUN, GUN + dt.timedelta(days=1)):
            o = Oturum(d, kayit, kart, "u1", gun, s, deney_id="S", kisi_adi="Deniz")
            o.tur("selam", "notr")
            o.tur("annem hasta", "kriz")
    sistemler = [i["sistem"] for i in s.istemler]
    ortak = 0
    for i in range(min(len(x) for x in sistemler)):
        if len({x[i] for x in sistemler}) > 1:
            break
        ortak = i + 1
    assert ortak > 1500, ortak  # rol + kart.txt bayt bayt ortak


# ---- tur 4 ek denetimler
from diyalog.akrabalik import akraba_isaretle  # noqa: E402
from diyalog.istem import TOKEN_KATSAYISI  # noqa: E402


@pytest.mark.parametrize("ad,beklenen", [("Deniz", "Deniz'in"), ("Ayşe", "Ayşe'nin"), ("Işıl", "Işıl'ın")])
def test_akraba_etiketi_ad_ekleri(ad, beklenen):
    assert f"[= {beklenen} annesi]" in akraba_isaretle("annem hasta", ad)[0]


def test_akraba_cok_cekim_ve_noktalama():
    m, b = akraba_isaretle("Annemin, babamla (ablamdan) haberi yok. Annemizi sevmem.", "Deniz")
    assert b and m.count("[=") == 4 and "Annemizi [= Deniz'in ailesinden]" in m


def test_eslesik_tohum_iki_karakterde_ayni_gun_ayni_tohum():
    from diyalog.dongu import tur_seed
    g = dt.date(2026, 12, 8)
    assert tur_seed("d", "a", g, 1, True) == tur_seed("d", "b", g, 1, True)
    assert tur_seed("d", "a", g, 1, False) != tur_seed("d", "b", g, 1, False)


def test_token_katsayisi_harita_ustte():
    assert TOKEN_KATSAYISI["harita"] >= 1.40 and TOKEN_KATSAYISI["persona"] < TOKEN_KATSAYISI["harita"]


def test_sizinti_kesmesiz_burc_eki():
    from diyalog.sizinti import sizinti_olc
    r = sizinti_olc("Aslanım, hikayemi burcuma göre anlatabilirim.", "Aslan", "Umut")
    assert r.gunes_burcu_sayi == 1
