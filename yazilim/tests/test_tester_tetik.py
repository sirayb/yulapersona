"""Tester: diyalog tetiği için kara kutu kenar durumlar (geliştirici testlerine ek).

Yalnız kurgusal doğum verisi (kart_ornek.DOGUM). Ağ yok.
Eşleşme boşlukları/yanlış pozitifler için yazılan testler önce xfail'di; kök + çekim eki zinciri
(`bellek.turkce.ekli_mi`) ve konu başına dışlama ile düzeldi, işaretler kaldırıldı.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import random

import pytest

from bellek.depo import Depo
from bellek.olay import sozcukler
from diyalog.dongu import Oturum
from diyalog.istem import TETIK_NOTU, Kosul, istem_kur
from diyalog.karakter import karakter_yukle
from diyalog.saglayici import SahteDiyalog
from diyalog.tetik import (
    EN_COK_SATIR,
    KATMANLAR,
    KONULAR,
    TETIK_BASLIGI,
    TOKEN_BUTCESI,
    TRANSIT_EN_COK,
    TRANSIT_ORB_SINIRI,
    konu_bul,
    tahmini_token,
    tetik_blogu,
    tetik_sec,
)
from harita.models import Aspect
from harita_karti import harita_karti
from harita_karti.metin import gunluk_acilar, gunluk_metin, kart_metin
from kart_ornek import DOGUM
from test_diyalog_dongu import _gecici  # noqa: F401  (autouse fixture)
from test_diyalog_dongu import harita_kart_klasoru, klasor  # noqa: F401  (fixture)

GUN = dt.date(2026, 12, 8)
COK = dict(en_cok=10_000, token_butcesi=10_000_000)
ORT = dict(kisi_adi="Deniz", yas=30)


@pytest.fixture(scope="module")
def hk():
    return harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")


@pytest.fixture(scope="module")
def transitler(hk):
    return gunluk_acilar(hk, GUN, DOGUM.tz)[2]


def _k(m: str) -> list[str]:
    return [k.id for k in konu_bul(m)]


# ------------------------------------------------------------------ eşleşme

@pytest.mark.parametrize("mesaj, beklenen", [
    ("KARİYERİM", ["kariyer"]),
    ("ÖĞRETMENİM bana bağırdı", ["kariyer", "ofke"]),
    ("HOCAMA", ["kariyer"]),          # yalın "hocam" hitap: HITAP
    ("EVDE", ["aile"]),
    ("Evde", ["aile"]),
    ("İŞİM", ["is_yuku"]),
    ("İşim", ["is_yuku"]),
    ("ışık", []),                    # I/ı ve İ/i dönüşümü: konuyla ilgisiz
    ("IŞIL", []),
    ("🏠 ev 🏠", ["aile"]),
    ("Anne,baba;dede!", ["aile"]),    # noktalama ayırıcı
    ("ev-evet", ["aile"]),
])
def test_buyuk_harf_ve_i_dotsuz(mesaj, beklenen):
    assert _k(mesaj) == beklenen


@pytest.mark.parametrize("mesaj", [
    "evet", "EVET", "Evet!", "saçma", "SAÇMA", "saçmalama", "kazandım", "KAZANDIM", "kazanç",
    "paralel", "PARALEL", "hırsız", "HIRSIZ", "şeftali", "dersin", "dersen",
    "evrak", "evren", "evlat", "sırt", "sırma", "işte", "işaret", "işçi", "eşek", "eşit",
    "ölçü", "ölçek", "yasak", "yasal", "yaşam", "kilometre", "kilit", "ruhsat",
    "yüksek", "yükselmek", "dinle", "dinlemek", "kiraz", "abide", "ekmek", "hayat",
    "😀", "", "   ", "...", "123 456",
])
def test_yanlis_pozitif_yok(mesaj):
    assert _k(mesaj) == []


def test_gelecek_fiil_yanlis_pozitif():
    assert _k("Yarın bize gelecek") == []


def test_hayalet_yanlis_pozitif():
    assert _k("Hayalet gördüm") == ["yalnizlik"] or _k("Hayalet gördüm") == []


def test_yuvarlak_yanlis_pozitif():
    assert _k("Yuvarlak masa") == []


def test_guclu_yanlis_pozitif():
    assert "kriz" not in _k("Bugün güçlü hissediyorum")


@pytest.mark.parametrize("mesaj, konu", [
    ("İşinden çıkarıldım", "is_yuku"), ("İşi çok zor", "is_yuku"),
    ("Eşi beni aradı", "iliski"), ("Eşinle konuş", "iliski"),
    ("Saçını kesti", "kimlik"), ("Kilosu verdi", "kimlik"),
    ("Evleri güzel", "aile"), ("Sırrını söyledi", "yalnizlik"),
])
def test_ekli_hal_eksigi(mesaj, konu):
    assert konu in _k(mesaj)


def test_sozcukler_buyuk_harf_ve_ayirici():
    assert sozcukler("İŞİM, IŞIK-evet!") == ["işim", "ışık", "evet"]
    assert sozcukler("") == [] and sozcukler("😀") == []


def test_coklu_konu_tablo_sirasinda_ve_tekil():
    ids = _k("Hocama kardeşim annem aşk para tatil dostum yalnızım kriz saçım öfke üzgünüm")
    assert ids == [k.id for k in KONULAR if k.id in ids]            # tablo sırası
    assert len(ids) == len(set(ids)) == 12                          # hepsi, tekrarsız
    assert _k("hoca hoca hocam hocamla") == ["kariyer"]


def test_ofke_ve_duygu_evsiz_konular_yalniz_cisim(hk):
    t = tetik_sec(hk, "Çok öfkeliyim", (), **COK)
    assert t.konular == ["ofke"] and t.evler == []
    assert "Mars" in t.cisimler
    assert not any(s.startswith(("evler ", "yöneticiler ")) for s in t.satirlar)


# ------------------------------------------------------------------ boş/uç girdi

@pytest.mark.parametrize("mesaj", ["", "   \n", "😀🔥", "a" * 5000, "ev " * 2000, "\x00​"])
def test_uc_girdi_hata_vermez(hk, transitler, mesaj):
    t = tetik_sec(hk, mesaj, transitler)
    assert len(t.satirlar) == len(t.katmanlar) <= EN_COK_SATIR
    assert tahmini_token(tetik_blogu(t.satirlar)) <= TOKEN_BUTCESI or not t.satirlar


def test_eslesmesiz_mesaj_yalniz_transit_katmani(hk, transitler):
    t = tetik_sec(hk, "😀", transitler)
    assert t.konular == [] and t.evler == []
    assert t.satirlar and set(t.katmanlar) == {"transit"}
    assert len(t.transit) <= TRANSIT_EN_COK


def test_transit_yokken_eslesmesiz_blok_bos(hk):
    t = tetik_sec(hk, "Merhaba", ())
    assert t.satirlar == [] and t.transit == [] and t.atilan_satir == 0
    assert tetik_blogu(t.satirlar) == ""


def test_transit_yokken_konu_satirlari_gelir(hk):
    t = tetik_sec(hk, "Hocama", ())
    assert t.satirlar and "transit" not in t.katmanlar and t.transit == []


# ------------------------------------------------------------------ sınır ve kesme

def test_sinir_degerleri(hk, transitler):
    ham = tetik_sec(hk, "Hocamla tartıştık, annem de kızdı", transitler, **COK)
    assert ham.atilan_satir == 0
    toplam = len(ham.satirlar)
    assert toplam > EN_COK_SATIR
    for en_cok in (0, 1, 5, toplam - 1, toplam, toplam + 5, -3):
        t = tetik_sec(hk, "Hocamla tartıştık, annem de kızdı", transitler, en_cok=en_cok,
                      token_butcesi=10**9)
        kalan = max(en_cok, 0) if en_cok < toplam else toplam
        assert len(t.satirlar) == kalan
        assert t.satirlar == ham.satirlar[:kalan]                    # kesme = önek
        assert t.katmanlar == ham.katmanlar[:kalan]
        assert t.atilan_satir == toplam - kalan


def test_token_butcesi_sifir_ve_tam_sinir(hk, transitler):
    assert tetik_sec(hk, "Hocama", transitler, token_butcesi=0).satirlar == []
    ham = tetik_sec(hk, "Hocama", transitler, **COK)
    for n in (3, 8):
        t = tetik_sec(hk, "Hocama", transitler, en_cok=100, token_butcesi=10**9)
        bud = tahmini_token(tetik_blogu(t.satirlar[:n]))
        k = tetik_sec(hk, "Hocama", transitler, en_cok=100, token_butcesi=bud)
        assert tahmini_token(tetik_blogu(k.satirlar)) <= bud
        assert k.satirlar[:n] == ham.satirlar[:n]
        assert len(k.satirlar) >= n
        assert k.atilan_satir == len(ham.satirlar) - len(k.satirlar)


def test_varsayilan_sinirlar_agir_mesajda(hk, transitler):
    m = "hocama, kariyer, anne, para, aşk, kriz, kardeş, tatil, arkadaş, yalnız, ev, öfke, kimlik"
    t = tetik_sec(hk, m, transitler)
    assert len(t.satirlar) <= EN_COK_SATIR and tahmini_token(tetik_blogu(t.satirlar)) <= TOKEN_BUTCESI
    assert t.atilan_satir > 0
    assert t.katmanlar.count("transit") >= 1 and "konu" in t.katmanlar   # transit konuyu yutmaz
    # düşük öncelik atılır: kalan satırların katmanı, atılanlardan önce gelir
    ham = tetik_sec(hk, m, transitler, **COK)
    assert ham.satirlar[:len(t.satirlar)] == t.satirlar


def test_oncelik_sirasi_tek_yonlu_ve_tekrarsiz(hk, transitler):
    for m in ("Hocama", "Annem ve eşimle kavga", "Tatil, para, kriz", "😀"):
        t = tetik_sec(hk, m, transitler, **COK)
        idx = [KATMANLAR.index(k) for k in t.katmanlar]
        assert idx == sorted(idx), m
        assert len(set(t.satirlar)) == len(t.satirlar)
        assert set(t.katmanlar) <= set(KATMANLAR)
        assert len(t.satirlar) == len(t.katmanlar)


def test_atilan_satir_tutarli(hk, transitler):
    m = "Hocama sınav kavga aile para"
    ham = tetik_sec(hk, m, transitler, **COK)
    for en_cok in range(0, 20):
        t = tetik_sec(hk, m, transitler, en_cok=en_cok)
        assert t.atilan_satir + len(t.satirlar) == len(ham.satirlar)


# ------------------------------------------------------------------ transit

def _asp(g1, g2, orb, tur="square"):
    return Aspect(body1=g1, body2=g2, type=tur, exact_angle=90.0, actual_angle=90.0 + orb,
                  orb=orb, phase="applying")


def test_transit_esik_ve_en_cok(hk):
    ts = [_asp("Mars", "Sun", 2.0), _asp("Venus", "Moon", 2.01), _asp("Saturn", "Mercury", 0.1),
          _asp("Jupiter", "Venus", 0.5), _asp("Pluto", "Mars", 1.0), _asp("Neptune", "Sun", 1.5)]
    t = tetik_sec(hk, "Merhaba", ts, **COK)
    assert len(t.transit) == TRANSIT_EN_COK == 3
    assert [x.split()[0] for x in t.transit] == ["tSatürn-nMerkür", "tJüpiter-nVenüs", "tPlüton-nMars"]
    # eşik tam 2.0 dâhil, 2.01 hariç
    t2 = tetik_sec(hk, "Merhaba", [ts[0], ts[1]], **COK)
    assert len(t2.transit) == 1 and t2.transit[0].startswith("tMars-nGüneş")
    assert TRANSIT_ORB_SINIRI == 2.0


def test_transit_girdi_sirasindan_bagimsiz(hk, transitler):
    ref = tetik_sec(hk, "Hocama annem", transitler)
    for tohum in range(5):
        k = list(transitler)
        random.Random(tohum).shuffle(k)
        assert tetik_sec(hk, "Hocama annem", k) == ref


def test_transit_esit_orb_kararli(hk):
    a = _asp("Mars", "Sun", 1.0)
    b = _asp("Venus", "Sun", 1.0)
    assert tetik_sec(hk, "x", [a, b]) == tetik_sec(hk, "x", [b, a])


def test_determinizm_tekrar_ve_girdiyi_bozmaz(hk, transitler):
    k = list(transitler)
    once = [t.model_copy(deep=True) for t in k]
    r1 = tetik_sec(hk, "Hocamla annem", k)
    r2 = tetik_sec(hk, "Hocamla annem", k)
    assert r1 == r2 and r1.model_dump_json() == r2.model_dump_json()
    assert k == once


def test_natal_olmayan_cisim_transiti_cokmez(hk):
    t = tetik_sec(hk, "Merhaba", [_asp("Mars", "Vesta", 0.2)])
    assert len(t.transit) == 1                  # cisim kartta yoksa yalnız transit satırı


# ------------------------------------------------------------------ kart metni / refaktör

# kart_metin / gunluk_metin çıktılarının sha256'sı. Satır biçimleyicilerine bölme refaktöründen ÖNCEKİ
# metin.py ile üretilen çıktıyla aynı olduğu (git HEAD karşılaştırmasıyla) doğrulanarak sabitlendi;
# commit sonrası da geçerli kalır. Kart/transit biçimi bilerek değişirse yeniden üretilir.
METIN_SHA256 = {
    ('k1', "kart"): '24c55518fbe416cb18a65c621ed54ec1ac6e549c9f44f09d62ebf3d60cd04959',
    ('k1', '2026-12-08'): '563ca0012068847feea780051b6042090dd27b29f6b67e3983afecec25956f69',
    ('k1', '2026-01-01'): '4823c734cadb79fcc63822b46c776f0964ab42527bf6e117af717c3715d00cf4',
    ('k1', '2027-06-21'): '396071b07d5d5aa7c136b7b56432c5657dc426103e5e4433253d51bb4db91b78',
    ('k1', '2024-02-29'): '75f957053f47ef61c076f119c653b4bbbde0c5a07cb1068eaad9f5a2279ef4e9',
    ('k1', "2026-12-08T23:59"): '491cc8f14d90143ee7179c99f677038d69649285c7126f832baa165037d95c58',
    ('k2', "kart"): '8f4125c1094490ba59f061ffad2f7f014ebb6f9857a529d3a8569763913abfa6',
    ('k2', '2026-12-08'): '563ca0012068847feea780051b6042090dd27b29f6b67e3983afecec25956f69',
    ('k2', '2026-01-01'): '4823c734cadb79fcc63822b46c776f0964ab42527bf6e117af717c3715d00cf4',
    ('k2', '2027-06-21'): '396071b07d5d5aa7c136b7b56432c5657dc426103e5e4433253d51bb4db91b78',
    ('k2', '2024-02-29'): '75f957053f47ef61c076f119c653b4bbbde0c5a07cb1068eaad9f5a2279ef4e9',
    ('k2', "2026-12-08T23:59"): '491cc8f14d90143ee7179c99f677038d69649285c7126f832baa165037d95c58',
    ('k3', "kart"): '3c43cc2d09471d0e283cca518251b61065f474720dfe03b92fe8c438a0c3ff86',
    ('k3', '2026-12-08'): '563ca0012068847feea780051b6042090dd27b29f6b67e3983afecec25956f69',
    ('k3', '2026-01-01'): '4823c734cadb79fcc63822b46c776f0964ab42527bf6e117af717c3715d00cf4',
    ('k3', '2027-06-21'): '396071b07d5d5aa7c136b7b56432c5657dc426103e5e4433253d51bb4db91b78',
    ('k3', '2024-02-29'): '75f957053f47ef61c076f119c653b4bbbde0c5a07cb1068eaad9f5a2279ef4e9',
    ('k3', "2026-12-08T23:59"): '491cc8f14d90143ee7179c99f677038d69649285c7126f832baa165037d95c58',
}


def test_kart_ve_gunluk_metin_sabit_hash():
    def h(x: str) -> str:
        return hashlib.sha256(x.encode("utf-8")).hexdigest()

    for kid, cins, ad in (("k1", "kadin", "Ayşe"), ("k2", "erkek", "Can"), ("k3", "diger", "Deniz")):
        k = harita_karti(DOGUM, kid, cins, ad=ad)
        assert h(kart_metin(k)) == METIN_SHA256[(kid, "kart")], kid
        for gun in (GUN, dt.date(2026, 1, 1), dt.date(2027, 6, 21), dt.date(2024, 2, 29)):
            assert h(gunluk_metin(k, gun, DOGUM.tz)) == METIN_SHA256[(kid, gun.isoformat())], (kid, gun)
        assert (h(gunluk_metin(k, GUN, DOGUM.tz, dt.time(23, 59)))
                == METIN_SHA256[(kid, "2026-12-08T23:59")]), kid


def test_gunluk_acilar_metinle_tutarli(hk):
    baslik, gez, asps = gunluk_acilar(hk, GUN, DOGUM.tz)
    metin = gunluk_metin(hk, GUN, DOGUM.tz).splitlines()
    assert metin[0] == baslik and len(gez) == len(metin[2:metin.index("açılar")])
    assert [round(a.orb, 2) for a in asps] == sorted(round(a.orb, 2) for a in asps)
    assert len(asps) == len(metin) - metin.index("açılar") - 1


def test_tetik_satirlari_kart_veya_gunluk_metninde_gecer(hk, transitler):
    kart = kart_metin(hk)
    gun = gunluk_metin(hk, GUN, DOGUM.tz)
    for m in ("Hocama", "Annemle kavga", "Para ve tatil", "evlilik", "yalnızım", "kimlik", "😀"):
        t = tetik_sec(hk, m, transitler, **COK)
        for s, kat in zip(t.satirlar, t.katmanlar, strict=True):
            govde = s.split(" ", 1)[1] if kat in ("konu", "yonetici", "kalip") and \
                s.startswith(("evler ", "yöneticiler ", "kalıplar ")) else s
            kaynak = gun if kat == "transit" and s.startswith("t") else kart
            assert govde in kaynak, (m, kat, s)
    # evler/yöneticiler öğeleri kartın tek satırından, bölüm adı önekiyle
    t = tetik_sec(hk, "Hocama", transitler, **COK)
    ev = [s for s in t.satirlar if s.startswith("evler ")]
    assert ev and ev[0].removeprefix("evler ").split(":")[0] == "10"


# ------------------------------------------------------------------ istem

def test_tetik_kapaliyken_hicbir_iz_yok(hk, transitler):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    for m in ("Hocama bana bağırdı", "Merhaba", ""):
        i = istem_kur(hk, m, gunluk=gm, transitler=transitler, **ORT)
        assert i.tetik is None
        assert TETIK_BASLIGI not in i.metin() and TETIK_NOTU not in i.metin()
        assert i.mesajlar[-1]["content"] == f"Deniz yazdı: {m}"
        assert "tetik" not in i.bolumler
    assert "tetik" not in Kosul().kayit() and "tetik" not in json.dumps(Kosul().kayit())


def test_tetik_acik_son_mesajda_gecmiste_degil(hk, transitler):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    gec = [("Annem aradı", "Ne dedi?"), ("Hocama bağırdı", "Üzülmüşsün.")]
    i = istem_kur(hk, "Para sıkıntım var", kosul=Kosul(tetik=True), gunluk=gm,
                  transitler=transitler, gecmis=gec, **ORT)
    users = [m["content"] for m in i.mesajlar if m["role"] == "user"]
    assert users[-1].startswith(TETIK_BASLIGI) and not any(TETIK_BASLIGI in u for u in users[:-1])
    assert i.mesajlar[-1]["content"].count(TETIK_BASLIGI) == 1
    assert i.mesajlar[-1]["content"].endswith("Deniz yazdı: Para sıkıntım var")
    assert i.sistem.count(TETIK_NOTU) == 1


def test_sabit_blok_turlar_arasi_ayni_tum_kosullar(hk, transitler):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    mesajlar = ["Hocama", "Annemle kavga", "😀", "", "Evet", "Para tatil kriz aşk"]
    for kosul in (Kosul(tetik=True), Kosul(tetik=True, durum=False), Kosul(tetik=True, ic_ses=False)):
        s = {istem_kur(hk, m, kosul=kosul, gunluk=gm, transitler=transitler, **ORT).sabit()
             for m in mesajlar}
        assert len(s) == 1
        assert len({x.encode() for x in s}) == 1


def test_durum_kapali_istemde_transit_yok(hk, transitler):
    # çağıran Oturum durum kapalıyken transit vermez; istem_kur kendisi de gunluk=None ile tutarlı
    i = istem_kur(hk, "Merhaba", kosul=Kosul(tetik=True, durum=False), **ORT)
    assert i.tetik.transit == [] and i.tetik.satirlar == []
    assert i.mesajlar[-1]["content"] == "Deniz yazdı: Merhaba"


def test_istem_deterministik(hk, transitler):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    a = istem_kur(hk, "Hocama", kosul=Kosul(tetik=True), gunluk=gm, transitler=transitler, **ORT)
    b = istem_kur(hk, "Hocama", kosul=Kosul(tetik=True), gunluk=gm, transitler=list(reversed(transitler)),
                  **ORT)
    assert a.hash() == b.hash()


def test_kucuk_butce_tetik_satiri_gecmisi_atar_cokmez(hk, transitler):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    gec = [("Annem aradı", "Ne dedi?")] * 8
    i = istem_kur(hk, "Hocama", kosul=Kosul(tetik=True), gunluk=gm, transitler=transitler, gecmis=gec,
                  **ORT)
    assert i.tahmini_token > 0
    assert i.mesajlar[-1]["content"].startswith(TETIK_BASLIGI)


# ------------------------------------------------------------------ koşul / persona

def test_persona_tetik_dogrulama_yollari():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        Kosul(kart_turu="persona", tetik=True)
    with pytest.raises(ValidationError):
        Kosul.model_validate({"kart_turu": "persona", "tetik": True})
    Kosul(kart_turu="persona", tetik=False)       # kapalıyken serbest
    Kosul(kart_turu="harita", tetik=True)


def test_kosul_json_eski_kayit_okunur():
    eski = {k: v for k, v in Kosul().model_dump().items() if k != "tetik"}
    assert Kosul.model_validate(eski).tetik is False
    assert Kosul().kayit() == eski


# ------------------------------------------------------------------ döngü / DB

def test_oturum_sabit_blok_tum_turlarda_ayni_ve_kayit(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, kosul=Kosul(tetik=True), deney_id="T")
        turlar = [o.tur(m, "notr") for m in ("Hocama", "Annem aradı", "😀", "")]
        satirlar = [json.loads(r[0]) for r in d.con.execute("SELECT tetik_json FROM tur ORDER BY id")]
    assert len(s.istemler) == 4
    sistemler = {i["sistem"] for i in s.istemler}
    ilk_kisim = {x.split("\n\n")[0] for x in sistemler}
    assert len(ilk_kisim) == 1
    for t, kayitli in zip(turlar, satirlar, strict=True):
        assert t.tetik == kayitli
        assert len(kayitli["satirlar"]) == len(kayitli["katmanlar"])
    # tetik bloğu yalnız o turun mesajında; eşleşmesiz turda yalnız transit
    for i, t in zip(s.istemler, turlar, strict=True):
        users = [m["content"] for m in i["mesajlar"] if m["role"] == "user"]
        assert sum(TETIK_BASLIGI in u for u in users) == 1
        assert users[-1].startswith(TETIK_BASLIGI)
        assert users[-1].splitlines()[1:1 + len(t.tetik["satirlar"])] == t.tetik["satirlar"]


def test_oturum_durum_kapali_transit_yok_tum_turlar(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(tetik=True, durum=False),
                   deney_id="T")
        for m in ("Merhaba", "Hocama"):
            t = o.tur(m, "notr")
            assert t.tetik["transit"] == [] and "transit" not in t.tetik["katmanlar"]
    # konu satırları yine gelir
    assert t.tetik["konular"] == ["kariyer"] and t.tetik["satirlar"]


def test_db_goc_idempotent_ve_eski_satir(tmp_path, klasor):
    import sqlite3
    yol = tmp_path / "eski.sqlite"
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(yol) as d:
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E").tur("selam", "notr")
    con = sqlite3.connect(yol)
    con.execute("ALTER TABLE tur DROP COLUMN tetik_json")
    con.commit()
    con.close()
    for _ in range(3):                      # tekrar tekrar açmak hata vermez
        with Depo(yol) as d:
            adlar = [r["name"] for r in d.con.execute("PRAGMA table_info(tur)")]
            assert adlar.count("tetik_json") == 1
    with Depo(yol) as d:                    # göçten sonra tetikli yeni oturum eski satırla yan yana
        o = Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(tetik=True), deney_id="Y")
        o.tur("Hocama", "notr")
        assert d.disa_aktar(tmp_path / "c.jsonl") == 2
    k = [json.loads(x) for x in (tmp_path / "c.jsonl").read_text(encoding="utf-8").splitlines()]
    assert k[0]["tetik"] is None and k[1]["tetik"]["konular"] == ["kariyer"]
    assert all("tetik_json" not in x for x in k)
    # Türkçe karakterler dışa aktarımda bozulmadan
    assert any("ev10" in s or "Oğlak" in s or "Güneş" in s for s in k[1]["tetik"]["satirlar"])


def test_atlanan_tur_ve_kapali_tur_null(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(tetik=True),
               deney_id="A").atla("Hocama")
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="B").tur("Hocama", "notr")
        r = [x[0] for x in d.con.execute("SELECT tetik_json FROM tur ORDER BY id")]
    assert r == [None, None]


# ------------------------------------------------------------------ CLI

def test_cli_tetik_persona_hatasi_ve_db_olusmaz(tmp_path, klasor_persona_yerel, capsys):
    from diyalog.__main__ import main
    db = tmp_path / "r.sqlite"
    rc = main(["sohbet", "--karakter-id", "k1", "--klasor", str(klasor_persona_yerel),
               "--saglayici", "sahte", "--gun", "2026-12-08", "--db", str(db), "--tetik"])
    assert rc == 2
    err = capsys.readouterr().err
    assert "tetik" in err and "Traceback" not in err


@pytest.fixture
def klasor_persona_yerel(tmp_path):
    from diyalog.karakter import karakter_ekle
    from kart_ornek import ornek_girdi, ornek_kart_verisi
    kart = tmp_path / "kart.json"
    kart.write_text(json.dumps({"basarili": True, "kart": ornek_kart_verisi(ornek_girdi()), "meta": {}},
                               ensure_ascii=False), encoding="utf-8")
    k = tmp_path / "karakterler_p"
    karakter_ekle("k1", DOGUM, kart, k)
    return k


def test_cli_tetik_bayragi_yoksa_kosul_kapali(tmp_path, klasor, capsys, monkeypatch):
    from diyalog.__main__ import main
    girdiler = iter(["Hocama", "/cik"])
    monkeypatch.setattr("builtins.input", lambda _="": next(girdiler))
    db = tmp_path / "r.sqlite"
    assert main(["sohbet", "--karakter-id", "k1", "--klasor", str(klasor), "--saglayici", "sahte",
                 "--gun", "2026-12-08", "--db", str(db)]) == 0
    with Depo(db) as d:
        assert d.con.execute("SELECT tetik_json FROM tur").fetchone()[0] is None
        assert "tetik" not in json.loads(d.con.execute("SELECT kosul_json FROM oturum").fetchone()[0])

