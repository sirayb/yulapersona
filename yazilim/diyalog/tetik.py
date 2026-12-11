"""Tetik: kullanıcı mesajının ve günün dokunduğu HAM harita satırlarını TUR bölümüne yönlendirir.

Neden: kör testte (gemma3:4b) ~111 satırlık sıkı harita metni istemin sabit bloğunda düz liste olarak
gidince model üç farklı kartı ayırt edemedi (9'da 3, şans düzeyi); model listeyi yukarıdan okuyor,
alt bölümlere inmiyor. Tetik, o tura ilgili satırları mesajın hemen yanında yeniden verir.

KURAL: anlam yazılmaz. Bu modülde burç/ev anlamı, sıfat, özet YOKTUR. Konu tablosu yalnız geleneksel
astrolojinin iskeletidir (hangi yaşam alanı hangi eve / doğal yönetici cisme bakar); seçilen satırlar
kart metnindeki satırlarla (`harita_karti.metin` biçimleyicileri) birebir aynıdır. Yorumu model yapar.

Seçim (deterministik):
  0 transit   günün transitlerinden natal noktaya orb ≤ TRANSIT_ORB_SINIRI olanların en sıkı
              TRANSIT_EN_COK tanesi (gunluk_metin satırı) + dokunulan natal cismin satırı. Durum
              katmanı kapalıysa (Kosul.durum=False) çağıran transit vermez.
  1 konu      konunun doğal cisimleri, tetiklenen evin 'evler' öğesi, o evdeki cisimler
  2 yönetici  evin 'yöneticiler' öğesi + yönetici(ler)in cisim satırı
  3 açılar    konu ve yönetici katmanındaki cisimlerden en az birine dokunan natal açılar,
              orb ≤ ACI_ORB_SINIRI, kart sırasıyla (en sıkı önce). Transitin dokunduğu cisim
              açı/kalıp çekmez: eşleşmesiz turda blok yalnız transit satırlarıdır.
  4 kalıp     konu/yönetici cisimlerinden birini içeren kalıp (T-kare, yod, …) öğesi
Tekrarlanan satır bir kez girer (ilk katmanında). En çok EN_COK_SATIR satır ve TOKEN_BUTCESI tahmini
token; sınır aşılınca kalan (daha düşük öncelikli) satırlar atılır. Ev öğeleri tek satırlık bölümden
alındığı için kartın bölüm adıyla verilir: "evler 10:İkizler28°06'", "yöneticiler 10:Merkür@ev8",
"kalıplar T-Kare:…" (öğe metni kart satırındakiyle aynı).

Konu eşleşmesi olmayan turda yalnız transit tetiği çalışır; başka yedek (ör. Güneş/Ay satırı) YOK.
Transit de yoksa mesaja blok eklenmez.

Eşleşme: mesaj `bellek.olay.sozcukler_ozel` ile Türkçe küçük harfli sözcüklere ayrılır (özel adlar ve
HITAP ("hocam") atlanır); uzun `kokler`
önek olarak eşleşir ("hocama", "kariyerimi", "annemle"); kısa/riskli `kisa` kökler yalnız kök + çekim
eki zinciri olarak (`bellek.turkce.ekli_mi`: "işinden", "evleri", "eşinle", "sırrını"; ama "evet",
"saçma", "güçlü", "hırsız" değil). Kalan rastlantılar konu başına `haric` ile (tam ya da "*" önek:
"eşya*", "sıra*", "kazan*", "hayalet*", "yuvarla*") ayıklanır.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field

from bellek.olay import sozcukler_ozel
from bellek.turkce import ekli_mi
from harita.models import Aspect
from harita_karti.metin import (
    aci_metni,
    aci_sirasi,
    cisim_metni,
    ev_metni,
    kalip_metni,
    transit_aci_metni,
    yonetici_metni,
)
from harita_karti.model import HaritaKarti
from harita_karti.sabitler import ORDER

TETIK_BASLIGI = "Haritanda bu ana dokunanlar:"
# Seçim kuralının sürümü (tur.tetik_json'a yazılır). KONULAR/HARIC/HITAP tablosu, eşleşme kuralı,
# EN_COK_SATIR, ACI_ORB_SINIRI, TRANSIT_ORB_SINIRI, TRANSIT_EN_COK, TOKEN_BUTCESI ya da katman
# sırası değişince artırılır (aynı sürüm = aynı mesaj ve günde aynı seçim).
TETIK_SURUMU = "tetik-1"
EN_COK_SATIR = 14
ACI_ORB_SINIRI = 3.0
TRANSIT_ORB_SINIRI = 2.0
# En sıkı en çok 3 transit açısı: örnek günde ≤2° altı açı + dokunulan altı cisim 12 satırı
# doldurup konu satırlarını tümüyle dışarıda bıraktı.
TRANSIT_EN_COK = 3
# Tetik bloğunun tahmini token sınırı (karakter/3 × harita katsayısı 1,55; istem.py ile aynı tahmin).
TOKEN_BUTCESI = 350
_TOKEN_KATSAYISI = 1.55
KATMANLAR = ("transit", "konu", "yonetici", "aci", "kalip")


@dataclass(frozen=True)
class Konu:
    """Yaşam alanı → evler ve doğal yönetici cisimler (anlam cümlesi yok, yalnız eşleme)."""

    id: str
    evler: tuple[int, ...]
    cisimler: tuple[str, ...]
    kokler: tuple[str, ...]          # uzun, güvenli kökler: önek eşleşmesi
    kisa: tuple[str, ...] = ()       # kısa/riskli kökler: kök + çekim eki zinciri (turkce.ekli_mi)
    # bu konuda dışlanan sözcükler; "*" ile biterse önek; boşluklu öğe iki sözcüklük kalıp
    # ("işe yara*": "ne işe yarar")
    haric: tuple[str, ...] = ()


# Tek tablo. Sıra = çıktı sırası. Cisim kimlikleri kartın İngilizce kimlikleri.
# İş yükü/sağlık (6. ev) için doğal yönetici Başak'ın yöneticisi Merkür alındı (Satürn kariyerde).
# Arkadaşlık (11. ev) için doğal cisim verilmedi: yalnız ev ve yöneticisi.
# Belirsiz sözcükler tabloya alınmaz: "gelecek" (fiil: yarın bize gelecek), "parti" (siyasi
# parti), "vize" (vize haftası = ara sınav).
KONULAR: tuple[Konu, ...] = (
    Konu("kariyer", (10,), ("Midheaven", "Saturn", "Sun"),
         ("kariyer", "meslek", "okul", "hoca", "öğretmen", "ders", "sınav", "patron", "müdür",
          "amir", "terfi", "statü", "otorite", "başar", "mezun", "staj"),
         ("şef",), ("amiral*",)),
    Konu("is_yuku", (6,), ("Mercury",),
         ("yorgun", "yorul", "sağlık", "sağlığ", "hasta", "doktor", "rutin", "sorumlu", "ödev",
          "mesai", "görev", "çalış", "ağrı", "diyet", "spor"),
         ("iş", "yük"), ("işte", "işlem*", "işlet*", "işlen*", "sporadik*", "işe yara*")),
    Konu("aile", (4,), ("Moon",),
         ("aile", "anne", "baba", "yuva", "dede"),
         ("ev",), ("evlen*", "yuvarla*", "dedektif*")),
    Konu("ask", (5,), ("Venus", "Sun"),
         ("aşk", "aşık", "flört", "sevgili", "hoşlan", "randevu", "romanti", "eğlen", "yaratıc",
          "oyun", "hobi", "resim", "dans")),
    Konu("iliski", (7,), ("Venus",),
         ("ilişki", "ortak", "evli", "evlen", "nişan", "partner", "düğün", "boşan", "nikah",
          "nikâh"),
         ("eş", "koca", "karı"), ("eşya*", "eşleş*", "karın*")),
    Konu("para", (2,), ("Venus",),
         ("para", "maaş", "borç", "harca", "birikim", "eşya", "özgüven", "değersiz", "fatura",
          "zengin", "fakir", "satın", "alışveriş", "cüzdan", "banka"),
         ("kira",), ("paralel*", "paraşüt*", "paramparça*", "paragraf*")),
    Konu("iletisim", (3,), ("Mercury",),
         ("kardeş", "abla", "ağabey", "iletişim", "mesaj", "yazış", "telefon", "komşu", "mahalle",
          "kuzen", "haber"),
         ("abi",), ("abid*", "abiye*")),
    Konu("yolculuk", (9,), ("Jupiter",),
         ("yolculuk", "seyahat", "tatil", "gezi", "gezme", "keşif", "keşf", "inanç", "felsefe",
          "üniversite", "fakülte", "lisans", "uçak", "macera"),
         ("din",), ("dinle*",)),
    Konu("arkadas", (11,), (),
         ("arkadaş", "dost", "grup", "ekip", "topluluk", "kulüp", "takım", "dernek", "hayal"),
         (), ("hayalet*",)),
    Konu("yalnizlik", (12,), ("Neptune",),
         ("yalnız", "gizli", "gizle", "uyku", "uyuy", "kaygı", "endişe", "kabus", "rüya", "kork",
          "sakla", "inziva", "kimsesiz"),
         ("sır", "sırr"), ("sıra*",)),
    Konu("kriz", (8,), ("Pluto", "Mars"),
         ("kriz", "kayıp", "kaybet", "ölüm", "öldü", "ölmek", "vefat", "cenaze", "miras", "travma",
          "yakınlık", "cinsel"),
         ("yas", "öl", "kaza", "güç", "güc"), ("yasa*", "kazan*", "gücen*")),
    Konu("kimlik", (1,), ("Ascendant",),
         ("kimlik", "görünüş", "görünüm", "beden", "vücut", "ayna", "makyaj", "kıyafet", "imaj"),
         ("saç", "kilo")),
    Konu("ofke", (), ("Mars",),
         ("öfke", "kızgın", "kızdım", "kızdı", "kızıyor", "sinir", "kavga", "tartış", "rekabet",
          "yarış", "rakip", "bağır", "çatış", "hırslı"),
         ("hırs",)),
    Konu("duygu", (), ("Moon",),
         ("duygu", "üzgün", "üzül", "üzüntü", "ağla", "mutsuz", "mutlu", "keyif", "moral", "hüzün",
          "hisset", "hissed", "depresi", "kırgın"),
         ("ruh",)),
)
# Tüm konularda dışlanan sözcükler (tam sözcük): "ders" kökünü taşıyan "ne dersin?" kalıbı.
HARIC: frozenset[str] = frozenset({"dersen", "dersin", "derseniz", "dersiniz"})
# Hitap olarak çok yaygın, tek başına konu saymayan biçimler (karar: "hocam" öğretmen dışında da
# herkese hitaptır; "hocam naber"). Konuyu başka biçimler taşır: hoca, hocama, hocamla, hocası.
HITAP: frozenset[str] = frozenset({"hocam"})


def _kalip_uyar(sozcuk: str, kalip: str) -> bool:
    return sozcuk.startswith(kalip[:-1]) if kalip.endswith("*") else sozcuk == kalip


def _haric_mi(sozler: list[str], i: int, haric: tuple[str, ...]) -> bool:
    for h in haric:
        parcalar = h.split(" ")
        if all(i + j < len(sozler) and _kalip_uyar(sozler[i + j], p)
               for j, p in enumerate(parcalar)):
            return True
    return False


def konu_eslesir(konu: Konu, sozcuk: str, sonraki: tuple[str, ...] = ()) -> bool:
    """Tek (küçük harfli) sözcük konuya uyuyor mu: dışlama → önek kök → kısa kök + ek zinciri.
    `sonraki`: iki sözcüklük dışlama kalıpları için ardından gelen sözcük(ler)."""
    sozler = [sozcuk, *sonraki]
    if sozcuk in HARIC or sozcuk in HITAP or _haric_mi(sozler, 0, konu.haric):
        return False
    return sozcuk.startswith(konu.kokler) or any(ekli_mi(sozcuk, k) for k in konu.kisa)


def konu_bul(mesaj: str) -> list[Konu]:
    """Mesajın eşleştiği konular, tablo sırasıyla. Özel adlar (`sozcukler_ozel`: kesmeli ya da
    cümle ortasında büyük harfli) eşleşmeye girmez ("Ağrı'ya gittim", "dün Ağrı soğuktu")."""
    cift = sozcukler_ozel(mesaj)
    sozler = [s for s, _ in cift]
    return [k for k in KONULAR
            if any(not ozel and konu_eslesir(k, s, tuple(sozler[i + 1:i + 2]))
                   for i, (s, ozel) in enumerate(cift))]


class Tetik(BaseModel):
    """Bir turun tetik kaydı (DB: tur.tetik_json)."""

    surum: str = TETIK_SURUMU
    konular: list[str] = Field(default_factory=list)
    evler: list[int] = Field(default_factory=list)
    cisimler: list[str] = Field(default_factory=list,
                                description="Cisim satırı isteme GERÇEKTEN giden cisimler (kart sırası)")
    secilen_cisimler: list[str] = Field(
        default_factory=list,
        description="Aday cisimler: konu/yönetici (açı ve kalıp bunlardan seçilir) + transitin dokunduğu "
                    "natal cisim; sınır yüzünden satırı isteme girmemiş olabilir")
    transit: list[str] = Field(default_factory=list,
                               description="Seçilen transit açı satırları (eşik + TRANSIT_EN_COK)")
    satirlar: list[str] = Field(default_factory=list, description="İsteme giden satırlar, öncelik sırası")
    katmanlar: list[str] = Field(default_factory=list, description="satirlar ile aynı uzunlukta")
    atilan_satir: int = 0


def tahmini_token(metin: str) -> int:
    return math.ceil(len(metin) / 3 * _TOKEN_KATSAYISI)


def _sirali(adlar: Iterable[str]) -> list[str]:
    sira = {n: i for i, n in enumerate(ORDER)}
    return sorted(set(adlar), key=lambda n: (sira.get(n, len(sira)), n))


def tetik_sec(kart: HaritaKarti, mesaj: str, transitler: Sequence[Aspect] = (), *,
              en_cok: int = EN_COK_SATIR, token_butcesi: int = TOKEN_BUTCESI) -> Tetik:
    """Mesaj ve günün transitlerinden ham satırları seçer (bkz. modül açıklaması)."""
    cisim = {c.ad: c for c in kart.cisimler}
    ev = {e.ev: e for e in kart.evler}
    konular = konu_bul(mesaj)
    evler = sorted({h for k in konular for h in k.evler})
    dogal = [n for k in konular for n in k.cisimler]
    aday: list[tuple[str, str, str | None]] = []   # (katman, satır, cisim satırıysa cisim)
    secilen: list[str] = []   # açı/kalıp için konu/yönetici cisimleri (sırası önemsiz)

    def cisim_ekle(katman: str, ad: str | None) -> None:
        if ad in cisim:
            aday.append((katman, cisim_metni(cisim[ad]), ad))
            if katman != "transit":
                secilen.append(ad)

    # 0 transit
    tr = sorted((a for a in transitler if a.orb <= TRANSIT_ORB_SINIRI),
                key=lambda a: (round(a.orb, 2), a.body1, a.body2))[:TRANSIT_EN_COK]
    aday += [("transit", transit_aci_metni(a), None) for a in tr]
    for a in tr:
        cisim_ekle("transit", a.body2)
    # 1 konu
    for ad in dogal:
        cisim_ekle("konu", ad)
    for h in evler:
        aday.append(("konu", f"evler {ev_metni(ev[h])}", None))
    for h in evler:
        for c in kart.cisimler:
            if c.ev == h:
                cisim_ekle("konu", c.ad)
    # 2 yönetici
    for h in evler:
        e = ev[h]
        aday.append(("yonetici", f"yöneticiler {yonetici_metni(e)}", None))
        cisim_ekle("yonetici", e.yonetici)
        cisim_ekle("yonetici", e.gelenek_yonetici)
    # 3 açılar
    kume = set(secilen)
    aday += [("aci", aci_metni(a), None) for a in sorted(kart.acilar, key=aci_sirasi)
             if a.orb <= ACI_ORB_SINIRI and (a.cisim1 in kume or a.cisim2 in kume)]
    # 4 kalıp
    aday += [("kalip", f"kalıplar {kalip_metni(p)}", None) for p in kart.kaliplar
             if kume & set(p.cisimler)]

    goruldu: set[str] = set()
    tekil = [(k, s, ad) for k, s, ad in aday if not (s in goruldu or goruldu.add(s))]
    satirlar: list[str] = []
    katmanlar: list[str] = []
    giden: list[str] = []
    for katman, s, ad in tekil:
        if len(satirlar) >= en_cok or tahmini_token(tetik_blogu([*satirlar, s])) > token_butcesi:
            break
        satirlar.append(s)
        katmanlar.append(katman)
        if ad:
            giden.append(ad)
    return Tetik(konular=[k.id for k in konular], evler=evler, cisimler=_sirali(giden),
                 secilen_cisimler=_sirali(kume | {a.body2 for a in tr if a.body2 in cisim}),
                 transit=[transit_aci_metni(a) for a in tr], satirlar=satirlar,
                 katmanlar=katmanlar, atilan_satir=len(tekil) - len(satirlar))


def tetik_blogu(satirlar: Sequence[str]) -> str:
    """Kullanıcı mesajının önüne giden blok: nötr başlık + ham satırlar (satır yoksa boş)."""
    return (TETIK_BASLIGI + "\n" + "\n".join(satirlar)) if satirlar else ""


__all__ = ["ACI_ORB_SINIRI", "EN_COK_SATIR", "KONULAR", "Konu", "konu_eslesir", "TETIK_BASLIGI",
           "TETIK_SURUMU", "TOKEN_BUTCESI",
           "TRANSIT_EN_COK", "TRANSIT_ORB_SINIRI", "Tetik", "konu_bul", "tetik_blogu", "tetik_sec"]
