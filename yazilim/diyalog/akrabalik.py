"""Rol karışıklığını önleme: kullanıcı mesajındaki 1. tekil iyelikli akrabalık/ilişki sözcüklerini
istemde etiketler ("annem" → "annem [= Deniz'in annesi]").

Duman 3 (qwen2.5:7b): rol talimatındaki not yetmedi; karakter 12 yanıtın 7'sinde kullanıcının
annesini "annemin durumu" diye kendine mal etti. Dönüşüm YALNIZ istemdedir; veritabanında
kullanıcının ham mesajı ve hatıra özeti değişmez. Çekimler (annemi, annemin, annemle, anneme,
annemden…), büyük harf ve Türkçe İ/ı desteklenir. Kaba sözlük; "kızım" gibi hitaplar da etiketlenir.
"""

from __future__ import annotations

import re

from bellek.turkce import ilgi, yonelme
from kart.sema import tr_kucuk

# (1. tekil iyelikli biçim, 3. tekil iyelikli karşılık)
AKRABALIK: tuple[tuple[str, str], ...] = (
    ("annem", "annesi"), ("annemler", "annesiler"), ("babam", "babası"), ("babamlar", "babasılar"),
    ("anneannem", "anneannesi"), ("babaannem", "babaannesi"), ("dedem", "dedesi"), ("ninem", "ninesi"),
    ("kardeşim", "kardeşi"), ("kardeşlerim", "kardeşleri"), ("ablam", "ablası"), ("abim", "abisi"),
    ("ağabeyim", "ağabeyi"), ("eşim", "eşi"), ("kocam", "kocası"), ("karım", "karısı"),
    ("sevgilim", "sevgilisi"), ("nişanlım", "nişanlısı"), ("oğlum", "oğlu"), ("kızım", "kızı"),
    ("çocuğum", "çocuğu"), ("çocuklarım", "çocukları"), ("torunum", "torunu"),
    ("teyzem", "teyzesi"), ("dayım", "dayısı"), ("amcam", "amcası"), ("halam", "halası"),
    ("eniştem", "eniştesi"), ("yengem", "yengesi"), ("yeğenim", "yeğeni"), ("kuzenim", "kuzeni"),
    ("ailem", "ailesi"), ("arkadaşım", "arkadaşı"), ("arkadaşlarım", "arkadaşları"),
    ("komşum", "komşusu"), ("patronum", "patronu"),
)
_KARSILIK = dict(AKRABALIK)
_DAR = {"a": "ı", "ı": "ı", "o": "u", "u": "u", "e": "i", "i": "i", "ö": "ü", "ü": "ü"}


def _biz(bicim: str) -> str:
    """1. tekil iyelikli biçimden 1. çoğul: annem → annemiz, babam → babamız, oğlum → oğlumuz."""
    unlu = next(h for h in reversed(bicim) if h in _DAR)
    return bicim + _DAR[unlu] + "z"


# 1. çoğul iyelik (annemiz, babamız…): "biz"in akrabası → "[= Deniz'in ailesinden]"
BIZ: dict[str, str] = {_biz(b): b for b, _ in AKRABALIK if not b.endswith(("ler", "lar"))}
_AILE = "ailesinden"
# İyelikten sonra gelebilen ekler, en çok 3 tane art arda ("Kardeşim-de-ki", "annemler-i-ni",
# "dayım-lar", "babam-gil"); ilki kesmeyle ayrılabilir ("annem'in").
_EK_PARCA = (r"(?:ler|lar|giller|gil|nin|nın|nun|nün|ni|nı|nu|nü|ne|na|nde|nda|nden|ndan|in|ın|un|ün|"
             r"i|ı|u|ü|ye|ya|e|a|de|da|te|ta|den|dan|ten|tan|yle|yla|le|la|ki|dir|dır|dur|dür|"
             r"di|dı|du|dü|ce|ca|ken)")
_EK = r"(?:['’]?" + _EK_PARCA + r"(?:" + _EK_PARCA + r"){0,2})?"
_KOKLER = sorted([b for b, _ in AKRABALIK] + list(BIZ), key=len, reverse=True)
_DESEN = re.compile(r"(?<![\w])(" + "|".join(re.escape(b) for b in _KOKLER) + r")" + _EK + r"(?![\w])")


def akrabalik_bul(metin: str) -> list[str]:
    """Metindeki akrabalık sözcüklerinin kök biçimleri (sırayla, tekrarlı)."""
    return [m.group(1) for m in _DESEN.finditer(tr_kucuk(metin))]


def _etiket(kok: str, kisi_adi: str) -> str:
    if kok in BIZ:
        return f" [= {ilgi(kisi_adi)} {_AILE}]"
    return f" [= {ilgi(kisi_adi)} {_KARSILIK[kok]}]"


def akraba_isaretle(metin: str, kisi_adi: str) -> tuple[str, bool]:
    """(etiketli metin, en az bir eşleşme var mı). Özgün yazım (büyük harf) korunur."""
    kucuk = tr_kucuk(metin)
    if len(kucuk) != len(metin):  # küçültme uzunluğu değiştirdiyse konumlar kayar; güvenli yol
        return metin, False
    parcalar, son, bulundu = [], 0, False
    for m in _DESEN.finditer(kucuk):
        parcalar += [metin[son:m.end()], _etiket(m.group(1), kisi_adi)]
        son, bulundu = m.end(), True
    parcalar.append(metin[son:])
    return "".join(parcalar), bulundu


def hatirlatma(kisi_adi: str) -> str:
    return f"(Bu mesajdaki akrabalar {yonelme(kisi_adi)} aittir.)"
