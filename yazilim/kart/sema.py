"""Sabit karakter kartı şeması ve anlamsal denetim.

Kart serbest metin değildir; her madde bu şemaya göre denetlenebilir. Ara rapora göre kartta
motivasyon ve duruş, "eğer… o zaman…" tepki kuralları, üslup, konuşma örnekleri ve hayat zaman
çizelgesi bulunur. Duygu (PAD) kartta DEĞİL günlük durumdadır; deneyim olay belleğindedir —
bu yüzden şemada duygu alanı yoktur.

Yapısal kurallar (alan tipleri, adet sınırları, fazladan alan yasağı) pydantic ile; girdiye bağlı
anlamsal kurallar (dayanak kimlikleri, yaş, astroloji terimi, kopya koşul…) `denetle()` ile.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from .girdi import KartGirdisi

SEMA_SURUMU = "kart-1.0"

# Adet sınırları (min, max)
TEPKI_KURALI_ADET = (8, 15)
KONUSMA_ORNEGI_ADET = (4, 8)
CIZELGE_ADET = (3, 10)
MOTIVASYON_ADET = (2, 5)
DURUS_ADET = (3, 6)
SIK_IFADE_ADET = (2, 8)
KACINILAN_ADET = (1, 6)
KIMLIK_OZETI_CUMLE = (1, 3)

# İki koşul normalize edildikten sonra bu oranın üstünde benzerse kopya sayılır.
KOPYA_BENZERLIK_ESIGI = 0.9

_METIN = dict(min_length=1, max_length=600)


class _Kati(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DayanakliMadde(_Kati):
    metin: str = Field(**_METIN)
    dayanak: list[str] = Field(min_length=1, description="Harita öğe kimlikleri (girdideki 'kimlik')")


class TepkiKurali(_Kati):
    kosul: str = Field(**_METIN, description="'Eğer …' ile başlar")
    tepki: str = Field(**_METIN, description="'O zaman …' ile başlar")
    dayanak: list[str] = Field(min_length=1, description="Harita öğe kimlikleri (girdideki 'kimlik')")


class Uslup(_Kati):
    ton: str = Field(**_METIN)
    cumle_yapisi: str = Field(**_METIN, description="Cümle uzunluğu ve ritim")
    hitap: str = Field(**_METIN, description="Karşısındakine hitap biçimi")
    sik_ifadeler: list[str] = Field(min_length=SIK_IFADE_ADET[0], max_length=SIK_IFADE_ADET[1])
    kacindiklari: list[str] = Field(min_length=KACINILAN_ADET[0], max_length=KACINILAN_ADET[1])


class KonusmaOrnegi(_Kati):
    durum: str = Field(**_METIN)
    replik: str = Field(**_METIN, description="Karakterin ağzından, Türkçe")


class HayatOlayi(_Kati):
    yas: int = Field(ge=0)
    olay: str = Field(**_METIN)


class KarakterKarti(_Kati):
    # Varsayılan yok: JSON şemasında zorunlu; LLM atlarsa doğrulama hatası olur.
    sema_surumu: str = Field(description=f"Sabit değer: {SEMA_SURUMU!r}")
    kimlik_ozeti: str = Field(min_length=1, max_length=800, description="1–3 cümle")
    motivasyonlar: list[DayanakliMadde] = Field(
        min_length=MOTIVASYON_ADET[0], max_length=MOTIVASYON_ADET[1])
    duruslar: list[DayanakliMadde] = Field(
        min_length=DURUS_ADET[0], max_length=DURUS_ADET[1], description="Değerler / tutumlar")
    tepki_kurallari: list[TepkiKurali] = Field(
        min_length=TEPKI_KURALI_ADET[0], max_length=TEPKI_KURALI_ADET[1])
    uslup: Uslup
    konusma_ornekleri: list[KonusmaOrnegi] = Field(
        min_length=KONUSMA_ORNEGI_ADET[0], max_length=KONUSMA_ORNEGI_ADET[1])
    hayat_zaman_cizelgesi: list[HayatOlayi] = Field(
        min_length=CIZELGE_ADET[0], max_length=CIZELGE_ADET[1])


# ---------------------------------------------------------------- astroloji terimi denetimi

def tr_kucuk(metin: str) -> str:
    """Türkçe kurallı küçük harf (I→ı, İ→i)."""
    return metin.replace("I", "ı").replace("İ", "i").lower()


def _ascii_turkce(metin: str) -> str:
    return metin.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))


def _kesme_normal(metin: str) -> str:
    """Tipografik kesme işaretlerini (’ ‘ ʼ ´ `) düz ' karakterine çevirir."""
    return metin.translate(str.maketrans({c: "'" for c in "’‘ʼ´`"}))


BURC_ADLARI = ("koç", "boğa", "ikizler", "yengeç", "aslan", "başak", "terazi", "akrep", "yay",
               "oğlak", "kova", "balık")
# Gündelik dilde neredeyse hiç geçmeyen gezegen adları: her bağlamda yakalanır.
NADIR_GEZEGENLER = ("merkür", "venüs", "jüpiter", "satürn", "uranüs", "neptün", "plüton")
# Gündelik kelime olabilen cisimler: açık ek/ayraç veya burçta bulunma ekiyle yakalanır.
GUNDELIK_CISIMLER = ("ay", "güneş", "mars")

_H = r"[a-zçğıöşüâîû]"  # kelime içi harf
_BURC = "(?:" + "|".join(BURC_ADLARI) + ")"

# Burç adı + isteğe bağlı kesme/bulunma eki ("Kova'da", "Koçta", "Kova'dadır").
_BURC_EKLI = rf"{_BURC}(?:'?(?:da|de|ta|te)(?:d[ıiuü]r|t[ıiuü]r|r)?)?(?!{_H})"
_CISIM = "(?:" + "|".join(GUNDELIK_CISIMLER) + ")"
_CISIM_IYELIK = r"'?(?:ımız|imiz|umuz|ümüz|ınız|iniz|unuz|ünüz|ım|im|um|üm|ın|in|un|ün|ı|i|u|ü)"
_YER_EKI = r"(?:'?(?:da|de|ta|te)(?:d[ıiuü]r|t[ıiuü]r|r)?)"


def _kok(kok: str, ekler: str = r"[a-zçğıöşüâîû]*") -> re.Pattern[str]:
    return re.compile(rf"(?<!{_H}){kok}{ekler}(?!{_H})")


_BURC_SOZCUGU = re.compile(
    rf"(?<!{_H})(?:burç(?:um|un|lara|larda|lardan|ların|lar|ta|te|tan|ten)|"
    rf"burc(?:um|un|lara|larda|lardan|ların|lar|ta|te|tan|ten)|"
    # Burç adı + "burcu" + her türlü ek ("Akrep burcunda", "Koç burcunun", "Ay Akrep burcunda").
    # Burç adı şarttır: "Kale burcu" (sur kulesi) yakalanmaz.
    rf"{_BURC}\s+bur[cç]u{_H}*)(?!{_H})"
)
_RETRO = re.compile(
    rf"(?<!{_H})retro(?:grad[a-zçğıöşüâîû]*|grades[ıi]?|"
    rf"(?:'?(?:da|de|dan|den|su|sü|sunda|sünde|suna|süne)))?"
    rf"(?!{_H})(?!\s+(?:müzik|muzik)(?!{_H}))"
)
# Yalın "gezegen" ve her çekimi (gezegeni, gezegenler, gezegenimiz…): istemde de yasak.
_GEZEGEN = re.compile(rf"(?<!{_H})gezegen{_H}*(?!{_H})")
# Yalın "burç" ve her çekimi (burcu, burcuna, burçlar, "Ay burcu"…), ek ne olursa olsun.
_BURC_YALIN = re.compile(rf"(?<!{_H})bur[cç]{_H}*(?!{_H})")
# Dar istisnalar (yalnız yalın "burç" desenine uygulanır; eşleşme öncesi metinden silinir):
# "burcu burcu koktu" (kokmak deyimi), "burçak" (bitki), mimari anlam: "kale burcu", "surun burcu",
# "burç duvarı", "burç kulesi". Başka bağlamdaki "burç" astroloji sayılır.
_BURC_ISTISNA = re.compile(
    rf"(?<!{_H})(?:burcu\s+burcu(?!{_H})|bur[cç]ak{_H}*|"
    # kale/sur/hisar/kule + isteğe bağlı çoğul, kesme ve iyelik ("Kale'nin burcu", "Sur'un burcu").
    rf"(?:kale|sur|hisar|kule)(?:ler|lar)?(?:'?(?:nin|nın|nun|nün|in|ın|un|ün))?\s+bur[cç]{_H}*|"
    rf"bur[cç]\s+(?:duvar|kule|sur){_H}*)"
)

ASTROLOJI_DESENLERI: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("burç", _BURC_SOZCUGU),
    ("burç", _BURC_YALIN),
    *((k, _kok(re.escape(k))) for k in ("astroloji", "astrolog", "zodyak", "zodiak", "horoskop")),
    ("yıldız haritası", _kok(r"yıldız\s+harita", _H + "*")),
    ("retro", _RETRO),
    ("natal", _kok("natal", "")),
    # "kavuşumu", "kavuşuma", "kavuşumdan"…; "kavuşumlu" gibi türemiş sözcük yakalanmaz.
    ("kavuşum", _kok("kavuşum", r"(?:(?:u|ü|ı|i)(?:n|nda|nde|ndan|nden|na|ne|nu|nü)?|"
                              r"da|de|dan|den|a|e|n|lar|ler|ları|leri|la|le|yla|yle)?")),
    ("doğum haritası", _kok(r"doğum\s+harita", _H + "*")),  # haritam, haritamda, haritasında…
    ("ay düğümü", _kok(r"ay\s+düğüm", _H + "*")),  # düğümü, düğümleri, düğümlerim…
    *((g, re.compile(rf"(?<!{_H}){g}")) for g in NADIR_GEZEGENLER),
    ("gezegen", _GEZEGEN),
    ("cisim + burç", re.compile(
        rf"(?<!{_H}){_CISIM}{_CISIM_IYELIK}\s+{_BURC_EKLI}|"
        rf"(?<!{_H}){_CISIM}\s+{_BURC}{_YER_EKI}(?!{_H})|"
        rf"(?<!{_H}){_CISIM}(?:{_CISIM_IYELIK})?\s*[-:]\s*{_BURC_EKLI}")),
    ("yükselen + burç", re.compile(
        rf"(?<!{_H})yükselen(?:im|in|i|imiz|iniz)?\s*:?[\s]+{_BURC_EKLI}")),
    ("yükselen burcu", re.compile(rf"(?<!{_H})yükselen(?:im|in|i|imiz|iniz)?\s+bur[cç]u{_H}*")),
    # "Kova yükseleni", "Akrep yükselenim"; iyelik şart: "Balık yükselen fiyatlar" yakalanmaz.
    ("burç + yükselen", re.compile(rf"(?<!{_H}){_BURC}\s+yükselen(?:im|in|i|imiz|iniz)(?!{_H})")),
    # "Akrep Güneşi", "Koç güneşim"; "güneşin" (aslan güneşin altında) bilerek hariç.
    ("burç + güneş", re.compile(rf"(?<!{_H}){_BURC}\s+güneş(?:im|i|imiz|iniz)(?!{_H})")),
    ("yükselenim", re.compile(rf"(?<!{_H})yükselen(?:im|imiz|iniz)(?!{_H})")),
    # Astrolojik açı ifadeleri; gündelik "kare", "üçgen" tek başına yakalanmaz.
    ("açı ifadesi", re.compile(rf"(?<!{_H})(?:kare|üçgen|karşıt|altmışlık)\s+açı")),
    # "Ay'ın Güneş'le karesi", "Güneş'in Ay'la karşıtı"
    ("açı ifadesi", re.compile(
        rf"(?<!{_H}){_CISIM}'?(?:ın|in|un|ün)\s+{_CISIM}'?(?:yla|yle|la|le)\s+"
        rf"(?:kare|üçgen|karşıt|altmışlık|kavuşum){_H}*")),
)
_ASTROLOJI_DESENLERI_ASCII = tuple(
    (ad, re.compile(_ascii_turkce(d.pattern), d.flags)) for ad, d in ASTROLOJI_DESENLERI
)


def astroloji_terimleri(metin: str) -> list[str]:
    """Metinde geçen astroloji terimleri (desen adları). Boş liste = temiz.

    Burç adlarının çoğu gündelik kelimedir (terazi, balık, yay, aslan…); bu yüzden tek başına
    yakalanmaz, yalnız astrolojik bağlamda (ör. "Akrep burcu", "Ay Kova'da", "yükselen: Aslan")
    yakalanır. İyelik ve açık ayraçlar da astrolojik bağlam sayılır; belirsiz "Ay Aslan gibi"
    biçimleri günlük dilde geçebildiğinden yakalanmaz. "retro" tek başına yakalanır; "retro müzik"
    sıfat tamlaması istisnadır. "Ay", "Güneş" tek başına serbesttir.
    """
    k = tr_kucuk(_kesme_normal(metin))
    k_ascii = _ascii_turkce(k)
    k_istisnasiz = _BURC_ISTISNA.sub(" ", k)
    k_ascii_istisnasiz = _BURC_ISTISNA.sub(" ", k_ascii)
    bulunan = []
    for (ad, d), (_, d_ascii) in zip(ASTROLOJI_DESENLERI, _ASTROLOJI_DESENLERI_ASCII):
        if d is _BURC_YALIN or d is _BURC_SOZCUGU:  # "burç": mimari/deyim istisnaları silinmiş metinde aranır
            bulundu = d.search(k_istisnasiz) or d_ascii.search(k_ascii_istisnasiz)
        else:
            bulundu = d.search(k) or d_ascii.search(k_ascii)
        if bulundu and ad not in bulunan:  # aynı terim bir kez, sıra korunur
            bulunan.append(ad)
    return bulunan


# ---------------------------------------------------------------- anlamsal denetim

def _normal(metin: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", tr_kucuk(_kesme_normal(metin))).split())


def _cumle_sayisi(metin: str) -> int:
    return len([p for p in re.split(r"[.!?…]+", metin) if p.strip()])


class DenetimHatasi(NamedTuple):
    """Tek denetim hatası. `yol` serbest metin alanının yoludur (`_metin_alanlari` ile aynı);
    None ise hata metin alanı düzeltmesiyle giderilemez (dayanak, yaş, şema sürümü)."""

    yol: str | None
    mesaj: str


def denetle_ayrintili(kart: KarakterKarti, girdi: KartGirdisi) -> list[DenetimHatasi]:
    """`denetle` ile aynı denetim; her hata, düzeltilebileceği metin alanı yoluyla birlikte."""
    hatalar: list[DenetimHatasi] = []
    kimlikler = girdi.harita.kimlikler()

    if kart.sema_surumu != SEMA_SURUMU:
        hatalar.append(DenetimHatasi(None, f"sema_surumu {kart.sema_surumu!r}, beklenen {SEMA_SURUMU!r}"))

    n = _cumle_sayisi(kart.kimlik_ozeti)
    if not KIMLIK_OZETI_CUMLE[0] <= n <= KIMLIK_OZETI_CUMLE[1]:
        hatalar.append(DenetimHatasi(
            "kimlik_ozeti",
            f"kimlik_ozeti {n} cümle; {KIMLIK_OZETI_CUMLE[0]}–{KIMLIK_OZETI_CUMLE[1]} olmalı"))

    def dayanak_denetle(yer: str, dayanak: list[str]) -> None:
        for d in dayanak:
            if d not in kimlikler:
                hatalar.append(DenetimHatasi(None, f"{yer}: dayanak {d!r} girdide yok"))

    for i, m in enumerate(kart.motivasyonlar):
        dayanak_denetle(f"motivasyonlar[{i}]", m.dayanak)
    for i, m in enumerate(kart.duruslar):
        dayanak_denetle(f"duruslar[{i}]", m.dayanak)

    gorulen: list[tuple[int, str]] = []
    for i, t in enumerate(kart.tepki_kurallari):
        yer = f"tepki_kurallari[{i}]"
        dayanak_denetle(yer, t.dayanak)
        if not re.match(r"eğer\s+\S", _normal(t.kosul)):
            hatalar.append(DenetimHatasi(f"{yer}.kosul", f"{yer}.kosul 'Eğer' ile başlamıyor"))
        if not re.match(r"o zaman\s+\S", _normal(t.tepki)):
            hatalar.append(DenetimHatasi(f"{yer}.tepki", f"{yer}.tepki 'O zaman' ile başlamıyor"))
        nk = _normal(t.kosul)
        for j, onceki in gorulen:
            if nk == onceki or SequenceMatcher(None, nk, onceki).ratio() >= KOPYA_BENZERLIK_ESIGI:
                hatalar.append(DenetimHatasi(
                    f"{yer}.kosul", f"{yer}.kosul, tepki_kurallari[{j}].kosul ile aynı/kopya"))
                break
        gorulen.append((i, nk))

    onceki_yas = -1
    for i, h in enumerate(kart.hayat_zaman_cizelgesi):
        yer = f"hayat_zaman_cizelgesi[{i}]"
        if h.yas > girdi.yas:
            hatalar.append(DenetimHatasi(None, f"{yer}: yaş {h.yas} mevcut yaştan ({girdi.yas}) büyük"))
        if h.yas < onceki_yas:
            hatalar.append(DenetimHatasi(
                None, f"{yer}: yaş {h.yas}, önceki en büyük yaştan ({onceki_yas}) küçük; "
                      "sıra artan olmalı"))
        onceki_yas = max(onceki_yas, h.yas)

    for yer, metin in _metin_alanlari(kart):
        if not metin.strip():
            hatalar.append(DenetimHatasi(yer, f"{yer}: yalnız boşluk"))
            continue
        bulunan = astroloji_terimleri(metin)
        if bulunan:
            hatalar.append(DenetimHatasi(yer, f"{yer}: astroloji terimi ({', '.join(bulunan)})"))
    return hatalar


def denetle(kart: KarakterKarti, girdi: KartGirdisi) -> list[str]:
    """Kartı girdiye göre anlamsal olarak denetler; hata mesajları listesi (boş = geçti)."""
    return [h.mesaj for h in denetle_ayrintili(kart, girdi)]


def _metin_alanlari(kart: KarakterKarti) -> list[tuple[str, str]]:
    """`dayanak` dışındaki tüm serbest metin alanları: (alan yolu, metin)."""
    alanlar: list[tuple[str, str]] = [("kimlik_ozeti", kart.kimlik_ozeti)]
    for i, m in enumerate(kart.motivasyonlar):
        alanlar.append((f"motivasyonlar[{i}].metin", m.metin))
    for i, m in enumerate(kart.duruslar):
        alanlar.append((f"duruslar[{i}].metin", m.metin))
    for i, t in enumerate(kart.tepki_kurallari):
        alanlar += [(f"tepki_kurallari[{i}].kosul", t.kosul), (f"tepki_kurallari[{i}].tepki", t.tepki)]
    for i, h in enumerate(kart.hayat_zaman_cizelgesi):
        alanlar.append((f"hayat_zaman_cizelgesi[{i}].olay", h.olay))
    for i, o in enumerate(kart.konusma_ornekleri):
        alanlar += [(f"konusma_ornekleri[{i}].durum", o.durum), (f"konusma_ornekleri[{i}].replik", o.replik)]
    u = kart.uslup
    for ad in ("ton", "cumle_yapisi", "hitap"):
        alanlar.append((f"uslup.{ad}", getattr(u, ad)))
    for i, x in enumerate(u.sik_ifadeler):
        alanlar.append((f"uslup.sik_ifadeler[{i}]", x))
    for i, x in enumerate(u.kacindiklari):
        alanlar.append((f"uslup.kacindiklari[{i}]", x))
    return alanlar
