"""Diyalog tetiği (diyalog.tetik): konu eşleşmesi, ham satır seçimi, transit, üst sınır/öncelik,
istemde yer, sabit blok, istem-6 ile aynılık, kosul_json geriye uyum, DB göçü, persona.

Yalnız kurgusal doğum verisi (kart_ornek.DOGUM, README örneği); ağ yok.
"""

from __future__ import annotations

import datetime as dt
import json
import random
import sqlite3

import pytest
from pydantic import ValidationError

from bellek.depo import TETIK_SUTUNLARI, Depo
from bellek.iliski import Iliski
from bellek.turkce import ekli_mi
from diyalog.__main__ import main as diyalog_main
from diyalog.dongu import Oturum
from diyalog.istem import TETIK_NOTU, Kosul, istem_kur, kosul_sadelestir
from diyalog.karakter import karakter_yukle
from diyalog.saglayici import SahteDiyalog
from diyalog.senaryo import Senaryo, senaryo_calistir
from diyalog.tetik import (
    ACI_ORB_SINIRI,
    EN_COK_SATIR,
    KATMANLAR,
    KONULAR,
    TETIK_BASLIGI,
    TETIK_SURUMU,
    TRANSIT_EN_COK,
    TRANSIT_ORB_SINIRI,
    konu_bul,
    tahmini_token,
    tetik_blogu,
    tetik_sec,
)
from durum.modeller import PAD
from harita.models import Aspect
from harita_karti import harita_karti
from harita_karti.metin import cisim_metni, gunluk_acilar, gunluk_metin, kart_metin
from kart.sema import KarakterKarti
from kart_ornek import DOGUM, ornek_girdi, ornek_kart_verisi
from test_diyalog_dongu import _gecici  # noqa: F401  (autouse fixture)
from test_diyalog_dongu import harita_kart_klasoru, klasor, klasor_persona  # noqa: F401  (fixture)

GUN = dt.date(2026, 12, 8)
COK = dict(en_cok=10_000, token_butcesi=10_000_000)   # sınırsız: tüm adaylar


@pytest.fixture(scope="module")
def hk():
    return harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")


@pytest.fixture(scope="module")
def transitler(hk):
    return gunluk_acilar(hk, GUN, DOGUM.tz)[2]


def _konu(mesaj: str) -> list[str]:
    return [k.id for k in konu_bul(mesaj)]


# ---------------------------------------------------------------- konu eşleşmesi

@pytest.mark.parametrize("mesaj, beklenen", [
    ("Hocamla tartıştık", ["kariyer", "ofke"]),
    ("Kariyerimi düşünüyorum", ["kariyer"]),
    ("Annemle konuştum", ["aile"]),
    ("Sevgilimden ayrıldım", ["ask"]),
    ("Bu akşam evde kalacağım", ["aile"]),
    ("İŞİM çok yoğun", ["is_yuku"]),              # büyük harf İ/I dönüşümü
    ("Kardeşime mesaj attım", ["iletisim"]),
    ("Maaşım yetmiyor, borçlandım", ["para"]),
    ("Eşimle evliliğimiz zor", ["iliski"]),
    ("Arkadaşlarımla buluştum", ["arkadas"]),
    ("Gece uykum kaçtı, kaygılıyım", ["yalnizlik"]),
    ("Dedem vefat etti", ["aile", "kriz"]),
    ("Saçımı kestirdim", ["kimlik"]),
    ("Tatile gidiyorum", ["yolculuk"]),
    ("Çok üzgünüm", ["duygu"]),
    # kısa kökler + çekim eki zinciri
    ("İşinden çıkarıldım", ["is_yuku"]), ("İşi çok zor", ["is_yuku"]),
    ("Eşi beni aradı", ["iliski"]), ("Eşinle konuş", ["iliski"]), ("Kocamı aradım", ["iliski"]),
    ("Saçını kesti", ["kimlik"]), ("Kilosu arttı", ["kimlik"]), ("Kilomun derdi", ["kimlik"]),
    ("Evlerimizde", ["aile"]), ("Sırrını söyledi", ["yalnizlik"]), ("Gücüm yok", ["kriz"]),
    ("Yastayım", ["kriz"]),
])
def test_konu_ekli_sozcuklerle_eslesir(mesaj, beklenen):
    assert _konu(mesaj) == beklenen


@pytest.mark.parametrize("mesaj", [
    "Evet, tamam.",              # ev ≠ evet
    "Bu çok saçma.",             # saç ≠ saçma
    "Ne dersin?",                # ders ≠ dersin
    "Piyangoyu kazandım!",       # kaza ≠ kazandım
    "Hırsız girmiş.",            # hırs ≠ hırsız
    "Paralel park yaptım.",      # para ≠ paralel
    "Bir şeftali aldım.",        # şef ≠ şeftali
    "Merhaba, nasılsın?",
    "Yarın bize gelecek",        # fiil/isim belirsiz: tabloda yok
    "Hayalet gördüm",            # hayal ≠ hayalet
    "Yuvarlak masa",             # yuva ≠ yuvarlak
    "Güçsüzüm",                  # güç: yapım eki zincirde yok
    "Sporadik",                  # spor ≠ sporadik
    "Kocaman bir kutu",          # koca+m yalnız ünlüden sonra; kocaman değil
    "Sırada bekledim",           # sır ≠ sıra
    "Kazan kaynıyor",            # kaza ≠ kazan
    "İşte böyle",                # iş ≠ işte
    "Dinle beni",                # din ≠ dinle
    "Yasak",                     # yas ≠ yasak
    "Abiye giydim",              # abi ≠ abiye
    "Bu paragrafı oku",          # para ≠ paragraf
    "Vize haftası geldi",        # vize tabloda yok (ara sınav haftası)
    "Hocam naber",               # yalın "hocam" hitaptır (HITAP)
    "Ne işe yarar bu",           # iki sözcüklük dışlama: "işe yara*"
    "Parti verdik",              # parti tabloda yok (siyasi parti belirsizliği)
    "Ağrı'ya gittim",            # kesmeli özel ad
    "Dün Ağrı çok soğuktu",      # cümle ortasında büyük harf: özel ad
])
def test_yanlis_onek_eslesmez(mesaj):
    assert _konu(mesaj) == []



@pytest.mark.parametrize("mesaj, beklenen", [
    ("Hocama söyledim", ["kariyer"]), ("Hocam bana bağırdı", ["ofke"]),
    ("İşe gidiyorum", ["is_yuku"]), ("Başım ağrıyor", ["is_yuku"]),
    ("Merhaba. Annem aradı", ["aile"]),          # cümle başı büyük harf özel ad değil
    ("Ağrı çok soğuk", ["is_yuku"]),             # bilinen sınır: cümle başındaki özel ad ayırt edilemez
])
def test_hitap_ozel_ad_ve_sinir(mesaj, beklenen):
    assert _konu(mesaj) == beklenen


def test_konu_tablosu_tutarli():
    ids = [k.id for k in KONULAR]
    assert len(ids) == len(set(ids))
    for k in KONULAR:
        assert k.evler or k.cisimler, k.id
        assert all(1 <= h <= 12 for h in k.evler)
        # kökler ve tam sözcükler küçük harf (eşleşme tr_kucuk sonrası yapılır)
        assert all(s == s.lower() and " " not in s for s in (*k.kokler, *k.kisa)), k.id
    # tabloda anlam cümlesi yok: yalnız ev/cisim eşlemesi (Konu alanları sabit)
    assert set(KONULAR[0].__dataclass_fields__) == {"id", "evler", "cisimler", "kokler", "kisa",
                                                     "haric"}
    for k in KONULAR:
        assert all(s == s.lower() and " " not in s for s in k.kisa), k.id
        assert all(h == h.lower() and h.count(" ") <= 1 for h in k.haric), k.id   # en çok iki sözcük


@pytest.mark.parametrize("sozcuk, kok, beklenen", [
    ("işinden", "iş", True), ("evleri", "ev", True), ("eşinle", "eş", True), ("kilom", "kilo", True),
    ("sırrını", "sırr", True), ("yastayım", "yas", True), ("ev", "ev", True),
    ("evet", "ev", False), ("saçma", "saç", False), ("güçlü", "güç", False), ("kocaman", "koca", False),
    ("hırsız", "hırs", False), ("kazandım", "kaza", False), ("evlilik", "ev", False),
])
def test_ekli_mi(sozcuk, kok, beklenen):
    assert ekli_mi(sozcuk, kok) is beklenen


# ---------------------------------------------------------------- satırlar kart metniyle aynı

def _kart_satirlari(hk) -> tuple[set[str], dict[str, set[str]]]:
    satirlar = kart_metin(hk).splitlines()
    bolum = {}
    for ad, ayirici in (("evler", " "), ("yöneticiler", " ")):
        bolum[ad] = set(satirlar[satirlar.index(ad) + 1].split(ayirici))
    kal = next(s for s in satirlar if s.startswith("kalıplar "))
    bolum["kalıplar"] = set(kal.removeprefix("kalıplar ").split("; "))
    return set(satirlar), bolum


@pytest.mark.parametrize("mesaj", [
    "Hocama bana bağırdı", "Sevgilim aradı", "Annem hasta, işim de yoğun", "Eşimle tartıştık",
    "Arkadaşlarım gelecek", "Saçımı kestirdim, üzgünüm", "Merhaba"])
def test_satirlar_kart_metnindeki_satirlarla_birebir(hk, transitler, mesaj):
    tam, bolum = _kart_satirlari(hk)
    gun_satirlari = set(gunluk_metin(hk, GUN, DOGUM.tz).splitlines())
    t = tetik_sec(hk, mesaj, transitler, **COK)
    assert len(t.satirlar) == len(t.katmanlar)
    for s in t.satirlar:
        bas, _, oge = s.partition(" ")
        if bas in bolum and s not in tam:
            assert oge in bolum[bas], s       # tek satırlık bölümün öğesi, bölüm adıyla
        elif s.startswith("t"):
            assert s in gun_satirlari, s       # transit açı satırı (gunluk_metin)
        else:
            assert s in tam, s                 # cisim / açı satırı


# ---------------------------------------------------------------- ev, yönetici, açı, kalıp

def test_ev_ici_yonetici_aci_secimi(hk):
    t = tetik_sec(hk, "Kariyerim", **COK)
    assert t.konular == ["kariyer"] and t.evler == [10]
    cisim = {c.ad: c for c in hk.cisimler}
    ev10 = next(e for e in hk.evler if e.ev == 10)
    satir = dict(zip(t.satirlar, t.katmanlar))
    for ad in ("Midheaven", "Saturn", "Sun"):                      # doğal cisimler
        assert satir[cisim_metni(cisim[ad])] == "konu"
    for c in hk.cisimler:                                          # evdeki tüm cisimler
        if c.ev == 10:
            assert cisim_metni(c) in satir
    assert any(s.startswith("evler 10:") for s in t.satirlar)
    assert satir[f"yöneticiler 10:{ev10.yonetici_tr}@ev{ev10.yonetici_ev}"] == "yonetici"
    assert cisim_metni(cisim[ev10.yonetici]) in satir
    kume = set(t.secilen_cisimler)
    acilar = [s for s, k in zip(t.satirlar, t.katmanlar) if k == "aci"]
    beklenen = [a for a in hk.acilar if a.orb <= ACI_ORB_SINIRI
                and (a.cisim1 in kume or a.cisim2 in kume)]
    assert len(acilar) == len(beklenen) > 0
    orblar = [float(s.split()[2]) for s in acilar]
    assert orblar == sorted(orblar) and max(orblar) <= ACI_ORB_SINIRI   # en sıkı önce


def test_geleneksel_esyonetici_de_gelir(hk):
    """Eş yöneticili ev (Kova/Akrep/Balık): iki yönetici de cisim satırıyla gelir."""
    ev = next(e for e in hk.evler if e.gelenek_yonetici and e.ev in {k.evler[0] for k in KONULAR if k.evler})
    konu = next(k for k in KONULAR if k.evler == (ev.ev,))
    t = tetik_sec(hk, konu.kokler[0], **COK)
    cisim = {c.ad: c for c in hk.cisimler}
    assert cisim_metni(cisim[ev.yonetici]) in t.satirlar
    assert cisim_metni(cisim[ev.gelenek_yonetici]) in t.satirlar
    assert f"yöneticiler {ev.ev}:{ev.yonetici_tr}@ev{ev.yonetici_ev}/" \
           f"{ev.gelenek_yonetici_tr}@ev{ev.gelenek_yonetici_ev}" in t.satirlar


def test_kalip_satiri(hk):
    assert hk.kaliplar, "örnek kartta kalıp bekleniyor (T-kare)"
    p = hk.kaliplar[0]
    t = tetik_sec(hk, "Sevgilim", **COK)           # Venüs: örnek kartın T-kare tepesi
    kaliplar = [s for s, k in zip(t.satirlar, t.katmanlar) if k == "kalip"]
    assert any(s.startswith(f"kalıplar {p.tur_tr}:") for s in kaliplar)
    # kalıba girmeyen konu → kalıp satırı yok
    ilgisiz = tetik_sec(hk, "Duygularım", **COK)    # Ay
    if not set(ilgisiz.secilen_cisimler) & {n for k in hk.kaliplar for n in k.cisimler}:
        assert "kalip" not in ilgisiz.katmanlar


# ---------------------------------------------------------------- üst sınır, öncelik, bütçe

def test_ust_sinir_ve_oncelik(hk, transitler):
    mesaj = "Hocama bağırdı, annem ve sevgilim üzgün, işim yoğun, para yok"
    tum = tetik_sec(hk, mesaj, transitler, **COK)
    t = tetik_sec(hk, mesaj, transitler)
    assert len(tum.satirlar) > EN_COK_SATIR
    assert len(t.satirlar) == EN_COK_SATIR
    assert t.satirlar == tum.satirlar[:EN_COK_SATIR]              # öncelik sırası korunur
    assert t.atilan_satir == len(tum.satirlar) - EN_COK_SATIR
    sira = [KATMANLAR.index(k) for k in tum.katmanlar]
    assert sira == sorted(sira)                                    # transit > konu > yönetici > açı > kalıp
    assert len(set(tum.satirlar)) == len(tum.satirlar)             # tekrar yok


def test_cisimler_isteme_giden_satirlardan(hk, transitler):
    cisim = {c.ad: c for c in hk.cisimler}
    for mesaj, kw in (("Hocama bağırdı, annem üzgün, para yok", {}), ("Hocama", COK),
                      ("Hocama", {"en_cok": 3})):
        t = tetik_sec(hk, mesaj, transitler, **kw)
        giden = [ad for ad, c in cisim.items() if cisim_metni(c) in t.satirlar]
        assert sorted(t.cisimler) == sorted(giden)
        assert set(t.cisimler) <= set(t.secilen_cisimler)
    kisa = tetik_sec(hk, "Hocama", transitler, en_cok=3)
    assert len(kisa.cisimler) < len(kisa.secilen_cisimler)       # sınır: aday ≠ isteme giden


def test_surum_kayitta(hk):
    t = tetik_sec(hk, "Hocama")
    assert t.surum == TETIK_SURUMU and t.model_dump()["surum"] == TETIK_SURUMU


def test_token_butcesi(hk, transitler):
    t = tetik_sec(hk, "Hocama bağırdı", transitler, en_cok=100, token_butcesi=120)
    assert t.satirlar and tahmini_token(tetik_blogu(t.satirlar)) <= 120
    assert t.atilan_satir > 0


# ---------------------------------------------------------------- transit

def test_transit_tetigi(hk, transitler):
    sikilar = [a for a in transitler if a.orb <= TRANSIT_ORB_SINIRI][:TRANSIT_EN_COK]
    assert sikilar, "örnek günde ≤2° transit bekleniyor"
    gun_satirlari = gunluk_metin(hk, GUN, DOGUM.tz).splitlines()
    t = tetik_sec(hk, "Merhaba", transitler)
    tr_satir = [s for s, k in zip(t.satirlar, t.katmanlar) if k == "transit" and s.startswith("t")]
    assert tr_satir == t.transit and len(tr_satir) == len(sikilar)
    assert all(s in gun_satirlari for s in tr_satir)
    cisim = {c.ad: c for c in hk.cisimler}
    for a in sikilar:                                              # dokunulan natal cisim satırı
        assert cisim_metni(cisim[a.body2]) in t.satirlar


def test_transit_orb_esigi():
    hk = harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")
    gevsek = Aspect(body1="Mars", body2="Sun", type="square", exact_angle=90, actual_angle=92.5,
                    orb=2.5, phase="applying")
    siki = gevsek.model_copy(update={"orb": 1.5, "actual_angle": 91.5})
    t = tetik_sec(hk, "Merhaba", [gevsek, siki])
    assert t.transit == ["tMars-nGüneş kare 1.50 yaklaşan"]


def test_eslesme_yokken_yalniz_transit(hk, transitler):
    t = tetik_sec(hk, "Merhaba, nasılsın?", transitler)
    assert t.konular == [] and t.evler == []
    assert set(t.katmanlar) == {"transit"}                        # başka yedek yok
    bos = tetik_sec(hk, "Merhaba, nasılsın?")
    assert bos.satirlar == [] and tetik_blogu(bos.satirlar) == ""


def test_determinizm(hk, transitler):
    a = tetik_sec(hk, "Hocama ve annem", transitler)
    karisik = list(transitler)
    random.Random(1).shuffle(karisik)
    b = tetik_sec(hk, "Hocama ve annem", karisik)
    assert a == b and a.model_dump_json() == b.model_dump_json()


# ---------------------------------------------------------------- istem

ORT = dict(pad=PAD(p=0.3, a=-0.1, d=0.2), iliski=Iliski(guven=0.2), hatiralar=["Annem dedi"],
           gecmis=[("Merhaba", "Merhaba, hoş geldin.")], kisi_adi="Deniz", yas=36)

# istem-6 (tetik yokken) çıktısının sha256'sı; bu değişiklikten ÖNCE aynı girdilerle ölçüldü.
ISTEM6_HASH = {
    "harita": "02cd36ba6e3ab85302d72a06c16299d4dea148fd19f0adbc0984d1cc3ac94bc2",
    "harita_durumsuz": "68218ba7b5732d9e35e549be2b230bd6e2f7c6476da56907f0fc0848f36ff2f1",
    "persona": "b5be34eaa9604d04b2b3556f5ac5f643dfc08452fa9870ff7d862578b91116ad",
}


def test_tetik_kapaliyken_istem_onceki_surumle_ayni(hk):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    ort = {**ORT, "gunluk": gm}
    assert istem_kur(hk, "Hocam sınavda bana bağırdı, annem de kızdı.", **ort).hash() == ISTEM6_HASH["harita"]
    assert istem_kur(hk, "Kariyerim ne olacak?", kosul=Kosul(durum=False),
                     **ort).hash() == ISTEM6_HASH["harita_durumsuz"]
    pk = KarakterKarti.model_validate(ornek_kart_verisi(ornek_girdi()))
    assert istem_kur(pk, "Hocam sınavda bana bağırdı.", kosul=Kosul(kart_turu="persona"),
                     **ort).hash() == ISTEM6_HASH["persona"]
    assert istem_kur(hk, "Hocama", **ort).tetik is None


def test_istemde_blok_son_mesajin_onunde(hk, transitler):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    i = istem_kur(hk, "Hocama bana bağırdı", kosul=Kosul(tetik=True), gunluk=gm,
                  transitler=transitler, **ORT)
    son = i.mesajlar[-1]["content"]
    assert son.startswith(TETIK_BASLIGI + "\n")
    blok, _, govde = son.partition("\n\n")
    assert blok.splitlines()[1:] == i.tetik.satirlar
    assert govde == "Deniz yazdı: Hocama bana bağırdı"
    assert all(TETIK_BASLIGI not in m["content"] for m in i.mesajlar[:-1])   # geçmişe girmez
    assert TETIK_BASLIGI not in i.sistem.replace(TETIK_NOTU, "")            # sistemde yalnız notta
    # eşleşme de transit de yoksa mesaj değişmez
    j = istem_kur(hk, "Merhaba", kosul=Kosul(tetik=True), **ORT)
    assert j.mesajlar[-1]["content"] == "Deniz yazdı: Merhaba" and j.tetik.satirlar == []


def test_sabit_blok_bayt_ayni(hk, transitler):
    gm = gunluk_metin(hk, GUN, DOGUM.tz)
    gm2 = gunluk_metin(hk, GUN + dt.timedelta(days=1), DOGUM.tz)
    for kosul in (Kosul(), Kosul(tetik=True)):
        sabitler = {istem_kur(hk, m, kosul=kosul, gunluk=g, transitler=transitler, **ORT).sabit()
                    for m, g in (("Hocama", gm), ("Annem", gm2), ("Merhaba", gm))}
        assert len(sabitler) == 1
    acik = istem_kur(hk, "Hocama", kosul=Kosul(tetik=True), **ORT)
    kapali = istem_kur(hk, "Hocama", **ORT)
    assert acik.sabit() == kapali.sabit() + "\n\n" + TETIK_NOTU
    assert acik.sistem.startswith(acik.sabit())
    assert "söyleme" not in TETIK_NOTU and TETIK_BASLIGI in TETIK_NOTU   # yalnız nötr okuma talimatı


# ---------------------------------------------------------------- koşul ve kosul_json

def test_persona_ile_tetik_hata():
    with pytest.raises(ValidationError, match="tetik yalnız harita"):
        Kosul(kart_turu="persona", tetik=True)
    with pytest.raises(ValidationError):
        Senaryo.model_validate({"karakter_id": "k1", "kosul": {"kart_turu": "persona", "tetik": True},
                                "gunler": [{"gun": "2026-12-08", "turlar": [{"metin": "a"}]}]})


def test_cli_persona_tetik_hata(tmp_path, klasor_persona, capsys):
    rc = diyalog_main(["sohbet", "--karakter-id", "k1", "--klasor", str(klasor_persona),
                       "--saglayici", "sahte", "--gun", "2026-12-08", "--db",
                       str(tmp_path / "r.sqlite"), "--tetik"])
    assert rc == 2 and "tetik yalnız harita" in capsys.readouterr().err


def test_kosul_kayit_geriye_uyum():
    assert "tetik" not in Kosul().kayit()                          # varsayılanda yazılmaz
    assert Kosul(tetik=True).kayit()["tetik"] is True
    eski = {k: v for k, v in Kosul().model_dump().items() if k != "tetik"}
    assert Kosul().kayit() == eski                                 # istem-6 kosul_json'u ile aynı
    assert kosul_sadelestir({**eski, "tetik": False}) == eski


def test_kayitli_oturum_devami(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E").tur("selam", "notr")
        kj = json.loads(d.con.execute("SELECT kosul_json FROM oturum").fetchone()[0])
        assert "tetik" not in kj
        # alanın olmadığı eski kayıt ve açıkça false yazılmış kayıt: devam eder
        for eski in (kj, {**kj, "tetik": False}):
            d.con.execute("UPDATE oturum SET kosul_json=?", (json.dumps(eski),))
            d.commit()
            assert Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E").sira == 1
        # aynı oturum tetik açıkken: koşul farkı
        with pytest.raises(ValueError, match="tetik"):
            Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(tetik=True), deney_id="E")


# ---------------------------------------------------------------- döngü, DB, dışa aktarım

def test_oturum_tetik_kaydi_ve_disa_aktar(tmp_path, klasor, transitler):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, kosul=Kosul(tetik=True), deney_id="T")
        t1 = o.tur("Hocama bana bağırdı", "elestiri")
        t2 = o.tur("Merhaba", "notr")
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="K").tur("Hocama", "notr")
        satirlar = d.con.execute("SELECT tetik_json FROM tur ORDER BY id").fetchall()
        assert d.disa_aktar(tmp_path / "c.jsonl") == 3
    assert t1.tetik["konular"] == ["kariyer", "ofke"] and t1.tetik["satirlar"]
    assert t2.tetik["konular"] == [] and set(t2.tetik["katmanlar"]) <= {"transit"}
    assert t1.tetik == tetik_sec(kart, "Hocama bana bağırdı", transitler).model_dump()
    assert json.loads(satirlar[0][0]) == t1.tetik and satirlar[2][0] is None    # kapalı: NULL
    assert s.istemler[0]["mesajlar"][-1]["content"].startswith(TETIK_BASLIGI)
    kayitlar = [json.loads(x) for x in (tmp_path / "c.jsonl").read_text(encoding="utf-8").splitlines()]
    assert kayitlar[0]["tetik"] == t1.tetik and kayitlar[2]["tetik"] is None
    assert "tetik_json" not in kayitlar[0]


def test_durum_kapaliyken_transit_tetigi_yok(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(tetik=True, durum=False),
                   deney_id="T")
        t = o.tur("Merhaba", "notr")
    assert t.tetik["transit"] == [] and t.tetik["satirlar"] == []


def test_atlanan_tur_tetik_null(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(tetik=True), deney_id="T")
        assert o.atla("Hocama").tetik is None
        assert d.con.execute("SELECT tetik_json FROM tur").fetchone()[0] is None


def test_db_gocu_tetik_sutunu(tmp_path, klasor):
    yol = tmp_path / "eski.sqlite"
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(yol) as d:
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="E").tur("selam", "notr")
    con = sqlite3.connect(yol)
    for s, _ in TETIK_SUTUNLARI:
        con.execute(f"ALTER TABLE tur DROP COLUMN {s}")
    con.commit()
    con.close()
    with Depo(yol) as d:
        adlar = {r["name"] for r in d.con.execute("PRAGMA table_info(tur)")}
        assert {s for s, _ in TETIK_SUTUNLARI} <= adlar
        assert d.con.execute("SELECT tetik_json FROM tur").fetchone()[0] is None   # eski satır NULL
        assert d.disa_aktar(tmp_path / "c.jsonl") == 1
    assert json.loads((tmp_path / "c.jsonl").read_text(encoding="utf-8"))["tetik"] is None


def test_senaryo_ve_cli_tetik(tmp_path, klasor, capsys, monkeypatch):
    sen = Senaryo.model_validate({
        "karakter_id": "k1", "kisi_id": "u1", "kisi_adi": "Deniz", "deney_id": "S",
        "kosul": {"kart_turu": "harita", "tetik": True},
        "gunler": [{"gun": "2026-12-08", "turlar": [{"metin": "Annem aradı", "uyaran": "notr"}]}]})
    with Depo(tmp_path / "s.sqlite") as d:
        (t,) = senaryo_calistir(sen, d, SahteDiyalog(), karakter_klasoru=klasor)
    assert t.tetik["konular"] == ["aile"]
    girdiler = iter(["Sevgilim", "/cik"])
    monkeypatch.setattr("builtins.input", lambda _="": next(girdiler))
    db = tmp_path / "r.sqlite"
    assert diyalog_main(["sohbet", "--karakter-id", "k1", "--klasor", str(klasor), "--saglayici",
                         "sahte", "--gun", "2026-12-08", "--db", str(db), "--tetik"]) == 0
    with Depo(db) as d:
        assert json.loads(d.con.execute("SELECT kosul_json FROM oturum").fetchone()[0])["tetik"] is True
        assert json.loads(d.con.execute("SELECT tetik_json FROM tur").fetchone()[0])["konular"] == ["ask"]
