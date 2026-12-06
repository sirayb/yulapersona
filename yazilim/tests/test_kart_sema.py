"""kart.sema: yapısal şema, astroloji terimi listesi ve denetle() kuralları."""

from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from kart.sema import (
    CIZELGE_ADET,
    KONUSMA_ORNEGI_ADET,
    TEPKI_KURALI_ADET,
    KarakterKarti,
    astroloji_terimleri,
    _normal,
    denetle,
)
from kart_ornek import ornek_girdi, ornek_kart_verisi


@pytest.fixture(scope="module")
def girdi():
    return ornek_girdi()


@pytest.fixture
def veri(girdi):
    return ornek_kart_verisi(girdi)


def _kart(v):
    return KarakterKarti.model_validate(v)


# ---------------------------------------------------------------- yapısal

def test_gecerli_kart_gecer(girdi, veri):
    assert denetle(_kart(veri), girdi) == []


def test_sema_json_uretilebilir():
    s = KarakterKarti.model_json_schema()
    assert s["additionalProperties"] is False
    assert s["properties"]["tepki_kurallari"]["minItems"] == TEPKI_KURALI_ADET[0]
    assert "duygu" not in str(s["properties"].keys())  # PAD kartta değil


@pytest.mark.parametrize("degistir", [
    lambda v: v.update(fazladan="x"),
    lambda v: v["uslup"].update(duygu="mutlu"),
    lambda v: v.pop("uslup"),
    lambda v: v.update(tepki_kurallari=v["tepki_kurallari"][:TEPKI_KURALI_ADET[0] - 1]),
    lambda v: v.update(tepki_kurallari=v["tepki_kurallari"] * 2),  # 18 > 15
    lambda v: v.update(konusma_ornekleri=v["konusma_ornekleri"][:KONUSMA_ORNEGI_ADET[0] - 1]),
    lambda v: v.update(hayat_zaman_cizelgesi=v["hayat_zaman_cizelgesi"][:CIZELGE_ADET[0] - 1]),
    lambda v: v.update(motivasyonlar=v["motivasyonlar"][:1]),
    lambda v: v.update(duruslar=v["duruslar"][:2]),
    lambda v: v["tepki_kurallari"][0].update(dayanak=[]),
    lambda v: v["tepki_kurallari"][0].pop("dayanak"),
    lambda v: v["motivasyonlar"][0].update(dayanak=[]),
    lambda v: v["hayat_zaman_cizelgesi"][0].update(yas=-1),
    lambda v: v["konusma_ornekleri"][0].update(replik=""),
    lambda v: v["uslup"].update(sik_ifadeler=["tek"]),
], ids=lambda f: "")
def test_gecersiz_yapi_reddedilir(veri, degistir):
    v = copy.deepcopy(veri)
    degistir(v)
    with pytest.raises(ValidationError):
        _kart(v)


# ---------------------------------------------------------------- denetle()

def _hatalar(girdi, veri, degistir):
    v = copy.deepcopy(veri)
    degistir(v)
    return denetle(_kart(v), girdi)


def test_bilinmeyen_dayanak(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][2].update(dayanak=["gezegen:Chiron"]))
    assert h == ["tepki_kurallari[2]: dayanak 'gezegen:Chiron' girdide yok"]
    h = _hatalar(girdi, veri, lambda v: v["motivasyonlar"][1].update(dayanak=["ev:7"]))
    assert len(h) == 1 and "motivasyonlar[1]" in h[0]
    h = _hatalar(girdi, veri, lambda v: v["duruslar"][0].update(dayanak=["yukselen", "Ay"]))
    assert len(h) == 1 and "'Ay'" in h[0]


def test_yas_mevcut_yastan_buyuk(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["hayat_zaman_cizelgesi"].append({"yas": 35, "olay": "x"}))
    assert len(h) == 1 and "mevcut yaştan (34)" in h[0]
    # yaş tam mevcut yaş: geçerli
    assert _hatalar(girdi, veri, lambda v: v["hayat_zaman_cizelgesi"].append({"yas": 34, "olay": "x"})) == []


def test_yas_sirasi(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["hayat_zaman_cizelgesi"].reverse())
    assert h and all("sıra artan" in x for x in h)


def test_kural_on_ekleri(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][0].update(kosul="Müşteri ısrar ederse"))
    assert h == ["tepki_kurallari[0].kosul 'Eğer' ile başlamıyor"]
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][1].update(tepki="Sakin kalır"))
    assert h == ["tepki_kurallari[1].tepki 'O zaman' ile başlamıyor"]
    # Büyük harf / Türkçe İ-I ve noktalama farkı sorun değil
    assert _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][0].update(
        kosul="EĞER bir müşteri reçetesiz antibiyotik isterse", tepki="O ZAMAN, kibarca reddeder")) == []


def test_kopya_kosul(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][5].update(kosul=v["tepki_kurallari"][1]["kosul"]))
    assert h == ["tepki_kurallari[5].kosul, tepki_kurallari[1].kosul ile aynı/kopya"]
    # noktalama/büyük harf farkı da kopya
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][5].update(kosul="eğer meslektaşı bir hata yaparsa!"))
    assert len(h) == 1
    # neredeyse aynı (tek harf)
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][5].update(kosul="Eğer meslektaşı bir hata yaparsa."))
    assert len(h) == 1
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][5].update(kosul="Eğer meslektaşları bir hata yaparsa"))
    assert len(h) == 1


def test_kimlik_ozeti_cumle_sayisi(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v.update(kimlik_ozeti="Bir. İki. Üç. Dört."))
    assert len(h) == 1 and "4 cümle" in h[0]
    h = _hatalar(girdi, veri, lambda v: v.update(kimlik_ozeti="..."))
    assert len(h) == 1 and "0 cümle" in h[0]


def test_sema_surumu(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v.update(sema_surumu="kart-0.9"))
    assert len(h) == 1 and "sema_surumu" in h[0]


def test_astroloji_terimi_replik_ve_uslup(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["konusma_ornekleri"][0].update(replik="Ben Akrep burcuyum, kin tutarım."))
    assert len(h) == 1 and "konusma_ornekleri[0].replik" in h[0]
    h = _hatalar(girdi, veri, lambda v: v["konusma_ornekleri"][1].update(durum="Merkür retrosu sırasında"))
    assert len(h) == 1 and "konusma_ornekleri[1].durum" in h[0]
    h = _hatalar(girdi, veri, lambda v: v["uslup"].update(ton="Ay Kova'da olduğu için mesafeli"))
    assert len(h) == 1 and "uslup.ton" in h[0]
    h = _hatalar(girdi, veri, lambda v: v["uslup"]["sik_ifadeler"].append("Yükselenim Aslan"))
    assert len(h) == 1 and "uslup.sik_ifadeler[2]" in h[0]


def test_astroloji_terimi_tum_serbest_alanlar(girdi, veri):
    olaylar = [
        (lambda v: v.update(kimlik_ozeti="Akrep burcu gibi sert biri."), "kimlik_ozeti"),
        (lambda v: v["motivasyonlar"][0].update(metin="Satürn gibi disiplinli"), "motivasyonlar[0].metin"),
        (lambda v: v["duruslar"][1].update(metin="Merkür retrosuna inanır"), "duruslar[1].metin"),
        (lambda v: v["tepki_kurallari"][0].update(kosul="Eğer Ay Kova'da ise"), "tepki_kurallari[0].kosul"),
        (lambda v: v["tepki_kurallari"][0].update(tepki="O zaman Satürn gibi katı davranır"),
         "tepki_kurallari[0].tepki"),
        (lambda v: v["hayat_zaman_cizelgesi"][0].update(olay="Doğum haritasını çıkardı"),
         "hayat_zaman_cizelgesi[0].olay"),
    ]
    for degistir, yol in olaylar:
        h = _hatalar(girdi, veri, degistir)
        assert len(h) == 1 and yol in h[0], (yol, h)


def test_dayanak_alani_terim_denetlenmez(girdi, veri):
    v = copy.deepcopy(veri)
    v["motivasyonlar"][0]["dayanak"].append("Satürn Akrep burcu")
    h = denetle(_kart(v), girdi)
    assert len(h) == 1 and "dayanak" in h[0] and "astroloji terimi" not in h[0]


def test_hata_mesaji_alan_yolu_ve_aci(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["duruslar"][0].update(metin="Kare açı gibi sertleşir"))
    assert len(h) == 1 and "duruslar[0].metin" in h[0]
    assert _hatalar(girdi, veri, lambda v: v["duruslar"][0].update(metin="Kare bir masa, üçgen bir tabela")) == []


ASTRO_POZITIF = [
    "Akrep burcuyum", "burcun ne?", "Burçlara inanmam", "Merkür retrosunda her şey ters gider",
    "retroda", "yükselenim Aslan", "Yükselen Yay olduğu için", "Ay Kova'da", "Ay Kovada",
    "Güneşim Boğa", "Mars Koç'ta", "astrolojiye ilgim var", "Astrologa gittim", "doğum haritama baktım",
    "Venüs", "JÜPİTER", "Satürn döngüsü", "Plüton", "Neptün", "Uranüs", "zodyak", "horoskop",
    "natal", "kavuşum", "retrograd", "Retrogradesı", "Kare açı", "üçgen açılı", "karşıt açı",
    "Neptün'ün karesi", "ay düğümü", "gezegenler hizalandı", "BURCU",
    "retro", "gezegenim", "gezegeni Aslan burcunda", "Ay'i Kova'da", "Ay'i Kova'dadir",
    "Gunesi Balik", "yukselen: Basak", "gunes: aslan", "Ay-Kova",
]
ASTRO_NEGATIF = [
    "Bugün güneş çok güzel", "Ay sonunda maaş yatacak", "Bu ay yaygın bir grip var",
    "Balık yağı kapsülü alın", "Teraziyi kalibre ettim", "Yay gibi gerildim", "Aslan gibi kükredi",
    "Yükselen fiyatlar herkesi yoruyor", "yükselen yaygın şikayetler", "haritaya bakalım",
    "Güneşte balık tuttuk", "Balıklı göle gittik", "Koç gibi inatçı", "Başak tarlası",
    "Kovayı doldur", "Akrep sokmuş", "İkizler doğdu", "Oğlak dağda", "Mart ayında", "prenatal vitamin",
    "Mars'a roket gidiyor", "kare masa", "üçgen tabela", "açı ölçer", "kareli defter", "Ay ışığında yürüdük", "Ayın on beşi", "",
    "retro muzik", "retroaktif", "burc duvari", "Kale burcu", "natalite", "kavusumlu",
    "Ay Aslan gibi guclu", "Mars Balik tutar", "Gunes Yay gibi gergin", "Ay Kova su dolu",
    "Ay Terazi'ye gider",
]


@pytest.mark.parametrize("metin", ASTRO_POZITIF)
def test_astroloji_pozitif(metin):
    assert astroloji_terimleri(metin), metin


@pytest.mark.parametrize("metin", ASTRO_NEGATIF)
def test_astroloji_negatif(metin):
    assert astroloji_terimleri(metin) == [], metin


# ---------------------------------------------------------------- tur 3: çekim kaçakları

ASTRO_POZITIF_CEKIM = [
    "Akrep burcunda", "Koç burcunun", "Kova burcundan", "Ay Akrep burcunda", "akrep burcuna",
    "doğum haritam", "doğum haritamda", "doğum haritasında", "doğum haritamız", "dogum haritasinda",
    "Güneş-Ay kavuşumu", "kavuşuma", "kavuşumdan", "altmışlık açı", "altmislik aci",
    "Ay'ın Güneş'le karesi", "Güneş'in Ay'la karşıtı", "yükselen burcu", "yükselenin burcunda",
    "Kova yükseleni", "Akrep yükselenim", "Akrep Güneşi", "Koç güneşim", "ay düğümleri", "ay düğümü",
]
ASTRO_NEGATIF_CEKIM = [
    "burç duvarı", "Kale burcu", "Kale burcunda nöbet tuttu", "retro müzik", "Ay Aslan gibi güçlü",
    "Koç Holding", "balık pazarı", "Aslan güneşin altında yatar", "Balık yükselen fiyatlar",
    "Ay'ın karesi", "Ayın on beşi", "kavuşumlu",
]


@pytest.mark.parametrize("metin", ASTRO_POZITIF_CEKIM)
def test_astroloji_cekim_pozitif(metin):
    assert astroloji_terimleri(metin), metin


@pytest.mark.parametrize("metin", ASTRO_NEGATIF_CEKIM)
def test_astroloji_cekim_negatif(metin):
    assert astroloji_terimleri(metin) == [], metin


def test_ay_dugumu_deseninde_yineleme_yok():
    from kart.sema import ASTROLOJI_DESENLERI
    desen = dict(ASTROLOJI_DESENLERI)["ay düğümü"].pattern
    assert "ü|ü" not in desen


# ---------------------------------------------------------------- tur 3: denetle() küçük kurallar

@pytest.mark.parametrize("kosul", ["Eğerlendirme yapılırsa", "Eğer", "  eğer  ", "Eğer."])
def test_eger_sozcuk_siniri_ve_govde(girdi, veri, kosul):
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][0].update(kosul=kosul))
    assert "tepki_kurallari[0].kosul 'Eğer' ile başlamıyor" in h


@pytest.mark.parametrize("tepki", ["O zamanlar sakindi", "O zaman", "O zaman!"])
def test_o_zaman_sozcuk_siniri_ve_govde(girdi, veri, tepki):
    h = _hatalar(girdi, veri, lambda v: v["tepki_kurallari"][1].update(tepki=tepki))
    assert "tepki_kurallari[1].tepki 'O zaman' ile başlamıyor" in h


@pytest.mark.parametrize("degistir, yol", [
    (lambda v: v.update(kimlik_ozeti="   "), "kimlik_ozeti"),
    (lambda v: v["motivasyonlar"][0].update(metin="  \t"), "motivasyonlar[0].metin"),
    (lambda v: v["duruslar"][2].update(metin=" "), "duruslar[2].metin"),
    (lambda v: v["konusma_ornekleri"][0].update(replik="   "), "konusma_ornekleri[0].replik"),
    (lambda v: v["konusma_ornekleri"][1].update(durum="   "), "konusma_ornekleri[1].durum"),
    (lambda v: v["hayat_zaman_cizelgesi"][0].update(olay="   "), "hayat_zaman_cizelgesi[0].olay"),
    (lambda v: v["uslup"].update(ton="   "), "uslup.ton"),
    (lambda v: v["uslup"]["sik_ifadeler"].__setitem__(0, "  "), "uslup.sik_ifadeler[0]"),
    (lambda v: v["uslup"]["kacindiklari"].__setitem__(0, "  "), "uslup.kacindiklari[0]"),
])
def test_yalniz_bosluk_metin_hata(girdi, veri, degistir, yol):
    h = _hatalar(girdi, veri, degistir)
    assert any(x == f"{yol}: yalnız boşluk" for x in h), h


def test_sema_surumu_json_semasinda_zorunlu_ve_atlanamaz(veri):
    assert "sema_surumu" in KarakterKarti.model_json_schema()["required"]
    v = copy.deepcopy(veri)
    v.pop("sema_surumu")
    with pytest.raises(ValidationError):
        _kart(v)


def test_cizelge_sira_mesajinda_gercek_onceki_deger(girdi, veri):
    def m(v):
        for o, yas in zip(v["hayat_zaman_cizelgesi"], (20, 10, 15, 16, 17)):
            o["yas"] = yas
    h = _hatalar(girdi, veri, m)
    assert any("yaş 10" in x and "(20)" in x for x in h)
    assert any("yaş 15" in x and "(20)" in x and "önceki en büyük yaştan" in x for x in h)
    assert not any("bir önceki olaydan (20)" in x for x in h)


# ---------------------------------------------------------------- kontrolcü düzeltmeleri

BURC_YALIN_POZITIF = [
    "burç", "burcu", "burcuna", "burcunu", "Burç meselesi", "Ay burcu", "burçlar", "BURCUNDA",
    "burc", "Onun burcu ne?",
]
BURC_ISTISNA_NEGATIF = [
    "Kale burcu", "surun burcu", "Surların burcunda nöbet", "burç duvarı", "burç kulesi",
    "Odaya burcu burcu kahve koktu", "burçak tarlası",
]
TIPOGRAFIK_POZITIF = [
    "Ay Kova’da", "Güneş Koç’ta", "Mars Koç‘ta", "Ay Kovaʼda", "Ay Kova´da", "Ay Kova`da",
    "Ay Kova'da",
]
YENI_TERIMLER_POZITIF = [
    "gezegen", "gezegeni", "gezegenler", "gezegenimiz", "gezegenlerin", "zodiak", "Zodyak",
    "yıldız haritası", "yıldız haritasına baktı", "Yildiz haritam",
]


@pytest.mark.parametrize("metin", BURC_YALIN_POZITIF + TIPOGRAFIK_POZITIF + YENI_TERIMLER_POZITIF)
def test_astroloji_yeni_pozitif(metin):
    assert astroloji_terimleri(metin), metin


@pytest.mark.parametrize("metin", BURC_ISTISNA_NEGATIF + ["yıldız gibi parladı", "haritayı açtı"])
def test_astroloji_yeni_negatif(metin):
    assert astroloji_terimleri(metin) == [], metin


def test_istisna_yalniz_mimari_baglamda():
    # Aynı sözcük, istisna bağlamı dışında astroloji sayılır.
    assert astroloji_terimleri("Kale burcu") == []
    assert astroloji_terimleri("Kale için burcu ne?") == ["burç"]


def test_tipografik_kesme_normal_ve_alan_denetimi(girdi, veri):
    assert _normal("Eğer Ay’da") == _normal("Eğer Ay'da")
    h = _hatalar(girdi, veri, lambda v: v["duruslar"][0].update(metin="Ay Kova’da doğmuş gibi"))
    assert len(h) == 1 and "duruslar[0].metin" in h[0]


# ---------------------------------------------------------------- kart düzeltmeleri, tur 2

@pytest.mark.parametrize("metin", [
    "Kale’nin burcu", "Kale'nin burcu", "Sur’un burcu", "kalenin burcu", "Hisar'ın burcu",
    "Kule'nin burcunda nöbet", "kale burçta nöbet", "kale burcun yıkıldı", "Surların burcu",
])
def test_mimari_burc_kesmeli_ve_eski_desen_yanlis_alarm_vermez(metin):
    assert astroloji_terimleri(metin) == [], metin


def test_mimari_istisna_astrolojiyi_gizlemez():
    assert astroloji_terimleri("Kale'nin burcu ve Akrep burcunda Ay") != []
    assert astroloji_terimleri("Kale için burcun ne?") == ["burç"]


def test_astroloji_terimleri_tekil_ve_sirali():
    t = astroloji_terimleri("Burcum Akrep, burcun Koç, gezegen ve başka gezegen; burcu")
    assert len(t) == len(set(t))
    assert t[0] == "burç" and "gezegen" in t


def test_denetle_hata_mesajinda_terim_tekrari_yok(girdi, veri):
    h = _hatalar(girdi, veri, lambda v: v["duruslar"][0].update(metin="Burcum Akrep burcunda"))
    assert len(h) == 1 and "burç, burç" not in h[0] and h[0].count("burç") == 1
