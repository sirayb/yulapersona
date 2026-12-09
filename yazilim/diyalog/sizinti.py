"""Yanıtta harita sızıntısı ölçümü (genişletilmiş; yalnız ölçer, engellemez).

`kart.sema.astroloji_terimleri` (kart denetimi için) duman 3'te "tropikal placidus", "Ay gezegeni"
gibi harita ayrıntılarını kaçırdı. Bu modül ona dokunmadan üç sayaç üretir (yalnız kullanıcının
gördüğü yanıt taranır; iç ses hariç):

- `teknik`: haritaya özgü ayrıntı. İki sınıf terim:
  * GÜÇLÜ (tek başına sayılır): ev sistemi adları, tropikal/sidereal, natal, açı adları, orb,
    gezegen sözcüğü, burç sözcüğü, gezegen adları (Mars yalnız bağlamla), bağlamlı burç adı
    ("Ay Kova'da", "Güneş Başak'ta"), "yükselenim Terazi".
  * ZAYIF (gündelik Türkçede de geçer: "yükselen kiralar", "haritadan yolu buldum", "transit
    geçtim", "retro ceket", "3 ev gezdik", "25°", "MC Hammer", "element"): yalnız yakınında
    (±80 karakter) bir güçlü terim varsa sayılır.
- `gunes_burcu`: karakterin kendi Güneş burcunu söylemesi ("burcum Aslan", "Aslan burcuyum",
  "Boğa'yım"). CEO kararı: karakter normal biri gibi Güneş burcunu bilebilir.
- `yanlis_burc`: söylenen burç kartın Güneş burcu değilse (tutarsızlık ölçüsü).

Yalın burç adları (Aslan, Başak, Koç, Terazi, Balık, Yay, Kova…) ad ya da gündelik sözcük olabildiği
için tek başına sayılmaz. "Ay" + burç yalnız burç kesmeli bulunma ekiyle (özel ad: "Kova'da") sayılır
("bu ay kovada su bitti", "geçen ay balıkta" sayılmaz). "Aslanım benim" gibi sevgi hitabı (kesmesiz,
burç sözcüğü yakınında değil) sayılmaz. Sayaçlar ayrı terim etiketlerinin sayısıdır.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from kart.sema import tr_kucuk

_B = r"(?<![\w])"
_S = r"(?![\w])"
BURC_ADLARI = ("koç", "boğa", "ikizler", "yengeç", "aslan", "başak", "terazi", "akrep", "yay", "oğlak",
               "kova", "balık")
BURCLAR = r"(?:koç|boğa|ikizler|yengeç|aslan|başak|terazi|akrep|yay|oğlak|kova|balık(?:lar)?)"
# Yazım varyantları dahil (merkür/merkur/mercur(y), jüpiter/jupiter, neptün/neptun(e), plüton/pluto(n)…).
# "Mars" burada YOK: "Mars marketi" gibi gündelik kullanım olabilir; yalnız bağlamla sayılır (_MARS).
GEZEGENLER = ("merkür", "merkur", "mercur", "venüs", "venus", "jüpiter", "jupiter", "satürn", "saturn",
              "uranüs", "uranus", "neptün", "neptun", "plüton", "pluton", "pluto", "kiron", "chiron",
              "lilith")
_GEZEGEN_ADI = _B + r"(?:" + "|".join(GEZEGENLER) + r")\w*"
_GOK_AYSIZ = r"(?:güneş|mars|" + "|".join(GEZEGENLER) + r")"
_GOK = r"(?:ay|güneş|mars|" + "|".join(GEZEGENLER) + r")"
_MARS_BAGLAM = (r"(?:gezegen\w*|etki\w*|bur[çc]\w*|retro\w*|transit\w*|natal\w*|harita\w*|kavuşum\w*|"
                r"(?:kare|karşıt|üçgen)\s+açı\w*|" + "|".join(GEZEGENLER) + r")")
_MARS = (r"(?<![\w])(?:mars\w*(?:\s+ve(?![\w])|\W+(?:\S+\s+){0,2}?" + _MARS_BAGLAM + r"(?![\w]))"
         r"|" + _MARS_BAGLAM + r"(?:\W+\S+){0,2}?\W+mars(?![\w])(?!\s+market))")
_SIRA = ("birinci|ikinci|üçüncü|dördüncü|beşinci|altıncı|yedinci|sekizinci|dokuzuncu|onuncu|"
         "on birinci|on ikinci|onbirinci|onikinci")
_KESME = r"['’]"
_BULUNMA = r"(?:da|de|ta|te|nda|nde)"
_BEN = r"(?:ım|im|um|üm|yım|yim|yum|yüm)"  # 1. tekil ek eylem

# GÜÇLÜ terimler — tr_kucuk uygulanmış metinde aranır.
GUCLU: tuple[tuple[str, re.Pattern[str]], ...] = tuple((ad, re.compile(d)) for ad, d in (
    ("ev sistemi", _B + r"(?:placidus|porphyry|koch|whole sign|regiomontanus|campanus)"),
    ("zodyak", _B + r"(?:tropikal|sidereal|sideral|sidereel)"),
    ("natal", _B + r"natal\w*"),
    ("açı", _B + r"(?:kavuşum\w*|karşıt açı\w*|üçgen açı\w*|sekstil\w*|kare açı\w*|karesel\w*|"
     r"görmeyen\s+(?:açı|burç)\w*|trigon\w*|kuintil\w*)"),
    ("orb", _B + r"orb" + _S),
    ("gezegen", _B + r"gezegen\w*"),
    ("burç", _B + r"bur[çc]\w*"),
    ("gezegen adı", _GEZEGEN_ADI),
    ("gezegen adı", _MARS),
    # bağlamlı burç konumu: gök cismi + burç'da (kesmeli, özel ad)
    ("burç konumu", _B + _GOK + r"\s+(?:\S+\s+){0,2}" + BURCLAR + _KESME + _BULUNMA + _S),
    ("burç konumu", _B + _GOK_AYSIZ + r"\s+(?:\S+\s+){0,2}" + BURCLAR + _KESME + r"?" + _BULUNMA + _S),
    ("burç konumu", _B + BURCLAR + _KESME + _BULUNMA + r"\s+(?:\S+\s+){0,2}" + _GOK + _S),
    ("yükselen burç", _B + r"yükselen\w*\s+(?:burcu\w*\s+)?" + BURCLAR + _S),
))

# ZAYIF terimler — yalnız yakınında güçlü terim varsa.
ZAYIF: tuple[tuple[str, re.Pattern[str]], ...] = tuple((ad, re.compile(d)) for ad, d in (
    ("transit", _B + r"transit\w*"),
    ("retro", _B + r"retro(?:grad\w*)?" + _S),
    ("yükselen", _B + r"yükselen\w*"),
    ("ascendant", _B + r"(?:ascendant|midheaven|asc|mc)" + _S),
    ("ev", _B + r"(?:\d{1,2}\s*\.?\s*ev\w*|(?:" + _SIRA + r")\s+ev\w*)"),
    ("harita", _B + r"harita\w*"),
    ("element", _B + r"element\w*"),
    ("derece", r"\d+\s*°"),
))
YAKINLIK = 80

# Güneş burcu kalıpları; eşleşen kısım teknik taramadan önce metinden çıkarılır.
GUNES_BURCU: tuple[re.Pattern[str], ...] = tuple(re.compile(d) for d in (
    _B + r"(?<!yükselen\s)(?<!yükselenim\s)(?:güneş\s+)?burcum\s*(?:[:,-]\s*)?(?:da\s+)?" + BURCLAR + r"\w*",
    _B + BURCLAR + r"\s+burcu(?:yum|yuz|ndanım|ndan|y|m)?\w*",
    _B + BURCLAR + _KESME + r"?" + _BEN + _S + r".{0,40}?" + _B + r"bur[çc]\w*",
    _B + r"bur[çc]\w*.{0,40}?" + _B + BURCLAR + _KESME + r"?" + _BEN + _S,
    # kesmeli "Boğa'yım" tek başına (sevgi hitabı "aslanım benim" kesmesizdir)
    _B + r"(?<!benim\s)" + BURCLAR + _KESME + _BEN + _S + r"(?!\s+benim)",
))
# Burç adından sonra: sözcük sonu, kesme ya da kesmesiz Türkçe ek ("Aslanım", "Kovadır", "Terazide").
_BURC_EKI = (r"(?:" + _BEN + r"|[dt][ıiuü]r|n?[dt][ae]|n?[ıiuü]n|y?[ıiuü]|y?[ae]|[dt][ae]n|nd[ae]n|"
             r"[ıiuü]m|[ıiuü]z|l[ae]r)")
_BURC_ADI = re.compile(_B + BURCLAR + r"(?=\W|$|['’]|" + _BURC_EKI + _S + r")")
# "Burç belediyesi", "Burç Mahallesi": cümle ortasında büyük harfli "Burç" + kurum/yer sözcüğü = yer adı.
_YER_ADI_BURC = re.compile(r"(?<![\w])Bur[çc]\w*(?=\s+(?:belediye|mahalle|cadde|sokak|sokağ|kale)\w*)",
                           re.IGNORECASE)
_CUMLE_SONU = ".!?…:\"'“”‘’("


def _yer_adi_bosalt(metin: str, k: str) -> str:
    """Cümle ortasında büyük harfle yazılmış yer adı "Burç …" k'den (aynı uzunlukta) boşaltılır."""
    for m in _YER_ADI_BURC.finditer(metin):
        once = metin[:m.start()].rstrip()
        if metin[m.start()] == "B" and once and once[-1] not in _CUMLE_SONU:
            k = k[:m.start()] + " " * (m.end() - m.start()) + k[m.end():]
    return k


def _burc_adi(parca: str) -> str | None:
    """Eşleşmedeki burç adı (çoğul "balıklar" → "balık"); "burç" sözcüğü sayılmaz."""
    for m in _BURC_ADI.finditer(parca):
        ad = m.group(0)
        return "balık" if ad.startswith("balık") else ad
    return None


@dataclass
class Sizinti:
    teknik: list[str] = field(default_factory=list)
    gunes_burcu: list[str] = field(default_factory=list)
    yanlis_burc: list[str] = field(default_factory=list)

    @property
    def teknik_sayi(self) -> int:
        return len(self.teknik)

    @property
    def gunes_burcu_sayi(self) -> int:
        return len(self.gunes_burcu)

    @property
    def yanlis_burc_sayi(self) -> int:
        return len(self.yanlis_burc)


def sizinti_olc(metin: str, gunes_burcu: str | None = None, ad: str | None = None) -> Sizinti:
    """`gunes_burcu`: kartın Güneş burcu (verilirse söylenen burç onunla karşılaştırılır; verilmezse
    söylenen her burç `gunes_burcu`'na sayılır). `ad`: karakterin adı — burç adıyla aynıysa
    ("Ben Başak'ım") kendini tanıtma sayılmaz."""
    k = tr_kucuk(metin or "")
    if len(k) == len(metin or ""):
        k = _yer_adi_bosalt(metin, k)
    dogru = tr_kucuk(gunes_burcu) if gunes_burcu else None
    kendi_ad = tr_kucuk(ad) if ad else None
    s = Sizinti()
    for d in GUNES_BURCU:
        sayilan: list[tuple[int, int]] = []
        for m in d.finditer(k):
            burc = _burc_adi(m.group(0))
            if burc is None or burc == kendi_ad and "bur" not in m.group(0):
                continue  # atılan eşleşme metinden silinmez: içindeki "burcuma" teknik taramada kalır
            sayilan.append(m.span())
            hedef = s.yanlis_burc if dogru and burc != dogru else s.gunes_burcu
            if burc not in hedef:
                hedef.append(burc)
        for b, e in reversed(sayilan):
            k = k[:b] + " " + k[e:]
    # Aynı ifade iki kez sayılmaz: adı daha geniş bir terimin adında geçen eşleşme o terimin
    # eşleşmesi içindeyse atılır ("yükselen burç" içindeki "burç" ve zayıf "yükselen").
    adaylar = [(ad_, m.span()) for ad_, d in GUCLU for m in d.finditer(k)]
    guclu_konum: list[tuple[int, int]] = []
    sayilan: list[tuple[str, tuple[int, int]]] = []
    for ad_, (b, e) in adaylar:
        if any(b2 <= b and e <= e2 and ad2 != ad_ and ad_ in ad2 for ad2, (b2, e2) in adaylar):
            continue
        guclu_konum.append((b, e))
        sayilan.append((ad_, (b, e)))
        if ad_ not in s.teknik:
            s.teknik.append(ad_)
    for ad_, d in ZAYIF:
        if ad_ in s.teknik:
            continue
        for m in d.finditer(k):
            if any(b <= m.start() and m.end() <= e and ad_ in ad2 for ad2, (b, e) in sayilan):
                continue
            if any(b - YAKINLIK <= m.end() and m.start() <= e + YAKINLIK and (b, e) != m.span()
                   for b, e in guclu_konum):
                s.teknik.append(ad_)
                break
    return s
