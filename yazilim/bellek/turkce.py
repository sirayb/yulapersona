"""Özel adlara Türkçe ek (kesme işaretiyle, ünlü uyumuna göre). Bellek ve diyalog ortak kullanır.

Yalnız son ünlüye ve son harfin ünlü olup olmadığına bakar (kaba; ünsüz yumuşaması yok, özel ad
kesmeden sonra yumuşamaz: Umut'un, Yengeç'im).
"""

from __future__ import annotations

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
