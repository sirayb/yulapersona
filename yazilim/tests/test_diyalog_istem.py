"""diyalog.istem ve uyaran: sızıntı yok (astroloji terimi, harita alanı, ham PAD), bağlam bütçesi, koşullar. Ağ yok."""

from __future__ import annotations

import datetime as dt
import re

import pytest

from bellek.iliski import Iliski
from bellek.olay import ozet
from diyalog.istem import (
    GECMIS_EN_COK,
    GIRDI_BUTCESI,
    IstemTasmasi,
    Kosul,
    kart_metni,
)
from diyalog.istem import istem_kur as _istem_kur
from diyalog.uyaran import sinifla
from durum.modeller import PAD
from kart.sema import KarakterKarti, astroloji_terimleri
from kart_ornek import ornek_girdi, ornek_kart_verisi

PAD_ORNEK = PAD(p=0.4321, a=-0.2468, d=0.1357)
P = Kosul(kart_turu="persona")


def istem_kur(kart, *a, **kw):
    """Bu dosyadaki testler persona koşulunu sınar (harita koşulu: test_diyalog_harita.py)."""
    kw.setdefault("kosul", P)
    return _istem_kur(kart, *a, **kw)


@pytest.fixture(scope="module")
def girdi():
    return ornek_girdi()


@pytest.fixture(scope="module")
def kart(girdi):
    return KarakterKarti.model_validate(ornek_kart_verisi(girdi))


def _tum_metin(istem) -> str:
    return istem.sistem + "\n" + "\n".join(m["content"] for m in istem.mesajlar)


def _tam_istem(kart):
    hatiralar = [ozet(dt.date(2026, 12, 7), "Deniz", "elestiri", "Dün verdiğin ilaç yanlıştı.", "öfkeli")]
    gecmis = [("Merhaba", "Merhaba, hoş geldiniz."), ("Nasılsın?", "İyiyim, siz nasılsınız?")]
    return istem_kur(kart, "Bugün biraz yorgun görünüyorsun.", pad=PAD_ORNEK,
                     iliski=Iliski(guven=0.123, yakinlik=-0.456), hatiralar=hatiralar, gecmis=gecmis,
                     kisi_adi="Deniz")


def test_istemde_astroloji_terimi_yok(kart):
    assert astroloji_terimleri(_tum_metin(_tam_istem(kart))) == []


def test_istemde_harita_alani_yok(kart, girdi):
    metin = _tum_metin(_tam_istem(kart))
    for kimlik in girdi.harita.kimlikler():
        assert not re.search(rf"(?<!\w){re.escape(kimlik)}(?!\w)", metin), kimlik
    for alan in ("dayanak", "sema_surumu", "kart-1.0", "harita", "gezegen", "yukselen", "longitude",
                 "sign", "house"):
        assert alan not in metin.lower(), alan
    # haritanın cisim adları da (Türkçe/İngilizce) geçmez
    for ad in ("Merkür", "Venüs", "Jüpiter", "Satürn", "Uranüs", "Neptün", "Plüton", "Saturn", "Jupiter"):
        assert ad not in metin


def test_istemde_ham_pad_sayisi_yok(kart):
    metin = _tum_metin(_tam_istem(kart))
    assert not re.search(r"\d[.,]\d", metin)  # hiçbir ondalık sayı
    for x in (*PAD_ORNEK.vektor(), 0.123, -0.456):
        assert f"{x}" not in metin and f"{x:.2f}" not in metin and f"{x:.1f}" not in metin
    assert "PAD" not in metin


def test_bolum_sirasi_ve_icerik(kart):
    i = _tam_istem(kart)
    s = i.sistem
    sira = [s.index(x) for x in ("Sen aşağıda", "# Kim olduğun", "# Bugünkü ruh hâlin", "# Deniz ile ilişkin",
                                 "# Hatırladıkların")]
    assert sira == sorted(sira)
    assert [m["role"] for m in i.mesajlar] == ["user", "assistant", "user", "assistant", "user"]
    assert i.mesajlar[-1]["content"] == "Deniz yazdı: Bugün biraz yorgun görünüyorsun."
    assert len(i.hash()) == 64


def test_kart_metni_dayanaksiz_tum_kurallar_ilk_uc_ornek(kart):
    m = kart_metni(kart)
    for t in kart.tepki_kurallari:
        assert t.kosul in m and t.tepki in m
    assert kart.konusma_ornekleri[2].replik in m
    assert kart.konusma_ornekleri[3].replik not in m
    for h in kart.hayat_zaman_cizelgesi:
        assert h.olay in m


def test_kosul_bayraklari(kart):
    i = istem_kur(kart, "selam", kosul=Kosul(kart_turu="persona", durum=False, bellek=False, iliski=False,
                                                    ic_ses=False),
                  pad=PAD_ORNEK, iliski=Iliski(), hatiralar=["x"], kisi_adi="Deniz")
    assert "ruh hâl" not in i.sistem and "ilişkin" not in i.sistem and "Hatırladıkların" not in i.sistem
    assert '"ic"' not in i.sistem and '"yanit"' in i.sistem
    assert '"ic"' in istem_kur(kart, "selam").sistem


def test_butce_gecmis_kirpilir(kart):
    uzun = "Bu çok uzun bir geçmiş mesajı. " * 40  # ~1200 karakter ≈ 400 token
    gecmis = [(f"{i}. {uzun}", f"{i}. yanıt {uzun}") for i in range(GECMIS_EN_COK)]
    i = istem_kur(kart, "son mesaj", gecmis=gecmis, pad=PAD_ORNEK, iliski=Iliski())
    assert i.tahmini_token <= GIRDI_BUTCESI == 4096 - 160
    assert i.atilan_tur > 0
    # en yeni tur korunur, en eski atılır
    assert i.mesajlar[-2]["content"].startswith(f"{GECMIS_EN_COK - 1}. yanıt")
    assert not any(m["content"].startswith(("0. ", "Kullanıcı yazdı: 0. ")) for m in i.mesajlar)
    kisa = istem_kur(kart, "son mesaj", gecmis=[("a", "b")] * 3)
    assert kisa.atilan_tur == 0 and len(kisa.mesajlar) == 7


def test_gecmis_en_cok_sekiz_tur(kart):
    i = istem_kur(kart, "m", gecmis=[(f"u{i}", f"a{i}") for i in range(12)])
    assert len(i.mesajlar) == 2 * GECMIS_EN_COK + 1 and i.mesajlar[0]["content"] == "Kullanıcı yazdı: u4"


def test_tasma_hatasi(kart):
    with pytest.raises(IstemTasmasi):
        istem_kur(kart, "x" * 20000)


# ---------------------------------------------------------------- uyaran

@pytest.mark.parametrize("metin,beklenen", [
    ("Harika iş çıkardın, teşekkürler!", "ovgu"),
    ("Bu yaptığın çok yanlış.", "elestiri"),
    ("Acil durum, hastanedeyim!", "kriz"),
    ("Neyse, boşver.", "gormezden_gelinme"),
    ("...", "gormezden_gelinme"),
    ("Yarın eczane açık mı?", "notr"),
    ("Hata yaptın ama yine de teşekkür ederim", "elestiri"),  # öncelik: eleştiri > övgü
    ("HASTANEDEYİM, ÇOK KÖTÜYÜM", "kriz"),
])
def test_uyaran_sinifla(metin, beklenen):
    assert sinifla(metin) == beklenen


# ---------------------------------------------------------------- tur 2 bulguları

def test_hatira_notu_ve_rol_cumleleri(kart):
    from diyalog.istem import HATIRA_NOTU, rol_metni
    i = istem_kur(kart, "selam", hatiralar=["h1"])
    assert HATIRA_NOTU == "Tırnak içindeki sözler o kişiye aittir; senin başına gelmedi."
    assert i.bolumler["hatiralar"].startswith("# Hatırladıkların\n" + HATIRA_NOTU)
    assert "Yalnız Türkçe konuş, yabancı sözcük kullanma" in i.bolumler["rol"]
    assert "İç sesin senin kendi düşüncendir" in i.bolumler["rol"]
    assert "iç sesin" not in rol_metni("Deniz", False).lower()   # iç ses kapalıysa cümle yok
    assert "Yalnız Türkçe" in rol_metni("Deniz", False)


def test_token_guvenlik_katsayisi(kart):
    import math
    from diyalog.istem import MESAJ_EK_TOKEN, TOKEN_GUVENLIK_KATSAYISI, tahmini_token
    from kart.uretici import tahmini_token as ham_tahmin
    assert TOKEN_GUVENLIK_KATSAYISI == 1.15
    msj = [{"role": "user", "content": "x" * 300}]
    assert tahmini_token("s" * 600, msj) == math.ceil(ham_tahmin("s" * 600, msj) * 1.15) + 2 * MESAJ_EK_TOKEN
    i = istem_kur(kart, "selam")
    assert i.tahmini_token == tahmini_token(i.sistem, i.mesajlar)
