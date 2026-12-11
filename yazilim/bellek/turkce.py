"""Özel adlara Türkçe ek (kesme işaretiyle, ünlü uyumuna göre). Bellek ve diyalog ortak kullanır.

Yalnız son ünlüye ve son harfin ünlü olup olmadığına bakar (kaba; ünsüz yumuşaması yok, özel ad
kesmeden sonra yumuşamaz: Umut'un, Yengeç'im).
"""

from __future__ import annotations

import re

_UNLU = "aıeioöuüâîû"
# son ünlü → (dar ünlü: ı/i/u/ü, geniş ünlü: a/e)
_DAR = {"a": "ı", "ı": "ı", "o": "u", "u": "u", "e": "i", "i": "i", "ö": "ü", "ü": "ü",
        "â": "ı", "î": "i", "û": "u"}
_GENIS = {"a": "a", "ı": "a", "o": "a", "u": "a", "e": "e", "i": "e", "ö": "e", "ü": "e",
          "â": "a", "î": "e", "û": "a"}


def _kucuk(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def _son_unlu(ad: str) -> str:
    for h in reversed(_kucuk(ad)):
        if h in _UNLU:
            return h
    return "e"


def _unluyle_biter(ad: str) -> bool:
    return bool(ad) and _kucuk(ad)[-1] in _UNLU


def ilgi(ad: str) -> str:
    """Tamlayan (ilgi) eki: Deniz'in, Ayşe'nin, Umut'un, Arda'nın."""
    d = _DAR[_son_unlu(ad)]
    return f"{ad}'{'n' if _unluyle_biter(ad) else ''}{d}n"


def yonelme(ad: str) -> str:
    """Yönelme eki: Deniz'e, Ayşe'ye, Arda'ya, Umut'a."""
    g = _GENIS[_son_unlu(ad)]
    return f"{ad}'{'y' if _unluyle_biter(ad) else ''}{g}"


def ek_sin(ad: str) -> str:
    """2. tekil ek eylem: Ayşe'sin, Umut'sun, Gül'sün, Arda'sın."""
    return f"{ad}'s{_DAR[_son_unlu(ad)]}n"


def ek_im(ad: str) -> str:
    """1. tekil ek eylem: Aslan'ım, Kova'yım, Terazi'yim, Koç'um."""
    return f"{ad}'{'y' if _unluyle_biter(ad) else ''}{_DAR[_son_unlu(ad)]}m"


# --- Ad kökü + çekim eki zinciri tanıma (diyalog.tetik) -------------------------------------
# Kaba, ünlü uyumu denetlenmez: çoğul, iyelik, hâl, "ki", ek eylem (şimdiki zaman/geçmiş yok).
# Yapım eki (-lı, -lık, -sız, -cı …) ve fiil ekleri (-dı, -ma, -mak …) bilerek YOK: "güçlü",
# "saçma", "kazandım" kökün çekimi sayılmaz.
_EKLER = sorted("""
lar ler ları leri
ımız imiz umuz ümüz mız miz muz müz ınız iniz unuz ünüz nız niz nuz nüz
sı si su sü ım im um üm ın in un ün ı i u ü yı yi yu yü
a e ya ye da de ta te dan den tan ten nda nde ndan nden na ne nı ni nu nü
nın nin nun nün la le yla yle ki
yım yim yum yüm sın sin sun sün dır dir dur dür tır tir tur tür
""".split(), key=len, reverse=True)
EK_EN_COK = 4
_EK_ZINCIRI = re.compile(f"(?:{'|'.join(_EKLER)}){{0,{EK_EN_COK}}}")


def ekli_mi(sozcuk: str, kok: str) -> bool:
    """`sozcuk` = `kok` + (en çok EK_EN_COK) çekim eki mi? Küçük harf girdi beklenir.

    "işinden" (iş+in+den), "evleri" (ev+ler+i), "eşinle" (eş+in+le) → True; "evet", "saçma",
    "güçlü", "kocaman" → False. Ünsüz ikizleşmesi/yumuşaması kökte ayrıca verilmelidir ("sırr", "güc").
    Kaba bir tanıyıcıdır: "eşya" (eş+ya), "sıra" (sır+a) gibi rastlantılar çağıranın dışlama
    listesiyle ayıklanır.
    """
    if not sozcuk.startswith(kok):
        return False
    kalan = sozcuk[len(kok):]
    if _EK_ZINCIRI.fullmatch(kalan):
        return True
    # Yalın iyelik "-m/-n" yalnız ünlüyle biten kökün hemen ardından: kilo+m, koca+m+ı
    # ("saç+m+a" = saçma, "koca+m+a+n" = kocaman sayılmaz).
    return (_unluyle_biter(kok) and kalan[:1] in ("m", "n")
            and _EK_ZINCIRI.fullmatch(kalan[1:]) is not None)
