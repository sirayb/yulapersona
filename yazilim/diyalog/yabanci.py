"""Yanıtta yabancı dil ölçümü: Latin harfli İngilizce sözcük ve Latin dışı yazı. Yalnız ölçer; engelleme
yok (Latin dışı yazıda tur bir kez yeniden denenir: `diyalog.dongu`).

Duman testinde qwen2.5:7b yanıtlarında "perfect", "worksı" gibi karışmalar görüldü. Kaba bir
sezgisel: sözcük, küçük bir sık İngilizce sözcük listesindeyse ya da Türkçe alfabede olmayan harf
(w, x, q) içeriyorsa yabancı sayılır; -ing/-tion/-ough gibi İngilizce kalıpları da sayılır.
Özel ad ve kısaltma hatası olabilir (düşük kesinlik, tasarım gereği ölçüm amaçlı).
"""

from __future__ import annotations

import re

from kart.sema import tr_kucuk

# Türkçede de kullanılan "problem", "not", "hey" listede YOK (yanlış pozitif). Her sözcük bir kez.
INGILIZCE_SIK_LISTE = tuple("""
the and you your are was were this that with what how okay yes thanks thank please sorry hello
nice good great well really just but have has had will would could should very love work works
working time friend bye wow cool sure maybe anyway actually awesome amazing perfect fine
right think know want need like feel feeling about because
""".split())
INGILIZCE_SIK = frozenset(INGILIZCE_SIK_LISTE)

_TURKCE_DISI_HARF = re.compile(r"[wxq]")
_INGILIZCE_KALIP = re.compile(r"(?:ing|tion|ough|ight|ck|th)(?:s|ed)?$|^th|ough")
_SOZCUK = re.compile(r"[a-zçğıöşüâîûwxq]+")


def yabanci_mi(sozcuk: str) -> bool:
    s = tr_kucuk(sozcuk)
    if s in INGILIZCE_SIK or _TURKCE_DISI_HARF.search(s):
        return True
    return len(s) >= 5 and bool(_INGILIZCE_KALIP.search(s))


def yabanci_sozcuk_say(metin: str) -> int:
    return sum(yabanci_mi(s) for s in _SOZCUK.findall(tr_kucuk(metin or "")))


# ---------------------------------------------------------------- Latin dışı yazı (CJK, Kiril, ...)
#
# Canlı sohbette qwen2.5:7b yanıt ortasında Çinceye kaydı ("… güzel bir晨曦啊，让人精神为之一振。").
# Yukarıdaki sözcük ölçeri yalnız Latin harflerine bakar; bu ölçer Türkçe metinde bulunmaması
# gereken yazı sistemlerinin karakterlerini Unicode blok aralıklarıyla sayar. Latin (aksanlılar dahil:
# â î û ç ğ ı ö ş ü), genel noktalama (“ ” « » – — …), emoji ve semboller sayılmaz. Tam genişlik
# biçimler (，。！？ ve ＡＢＣ) ile CJK noktalaması sayılır. Kapsam dışı (sayılmayan) nadir yazılar
# için blok eklenir; listedeki her aralık kapalı [baş, son].

YABANCI_YAZI_BLOKLARI: tuple[tuple[int, int, str], ...] = (
    (0x0370, 0x03FF, "Yunanca ve Kıpti"),
    (0x0400, 0x052F, "Kiril (+ek)"),
    (0x0530, 0x058F, "Ermenice"),
    (0x0590, 0x05FF, "İbranice"),
    (0x0600, 0x06FF, "Arapça"),
    (0x0700, 0x074F, "Süryanice"),
    (0x0750, 0x077F, "Arapça ek"),
    (0x0780, 0x07BF, "Thaana"),
    (0x08A0, 0x08FF, "Arapça genişletilmiş-A"),
    (0x0900, 0x0DFF, "Hint yazıları (Devanagari … Sinhala)"),
    (0x0E00, 0x0E7F, "Tay"),
    (0x0E80, 0x0EFF, "Lao"),
    (0x0F00, 0x0FFF, "Tibet"),
    (0x1000, 0x109F, "Myanmar"),
    (0x10A0, 0x10FF, "Gürcüce"),
    (0x1100, 0x11FF, "Hangul Jamo"),
    (0x1200, 0x139F, "Etiyopya"),
    (0x1780, 0x17FF, "Khmer"),
    (0x1C80, 0x1C8F, "Kiril genişletilmiş-C"),
    (0x1F00, 0x1FFF, "Yunanca genişletilmiş"),
    (0x2DE0, 0x2DFF, "Kiril genişletilmiş-A"),
    (0x2E80, 0x2FFF, "CJK kökleri, Kangxi, ideografik tanım"),
    (0x3000, 0x303F, "CJK sembol ve noktalama (、。「」 ve ideografik boşluk)"),
    (0x3040, 0x309F, "Hiragana"),
    (0x30A0, 0x30FF, "Katakana"),
    (0x3100, 0x312F, "Bopomofo"),
    (0x3130, 0x318F, "Hangul uyumluluk Jamo"),
    (0x3190, 0x31FF, "Kanbun, Bopomofo ek, CJK vuruşları, Katakana fonetik ek"),
    (0x3200, 0x32FF, "Çevrili CJK harf ve aylar"),
    (0x3300, 0x4DBF, "CJK uyumluluk, CJK genişletilmiş-A"),
    (0x4E00, 0x9FFF, "CJK birleşik ideogramlar (Han)"),
    (0xA000, 0xA4CF, "Yi"),
    (0xA640, 0xA69F, "Kiril genişletilmiş-B"),
    (0xA960, 0xA97F, "Hangul Jamo genişletilmiş-A"),
    (0xAC00, 0xD7FF, "Hangul heceleri, Jamo genişletilmiş-B"),
    (0xF900, 0xFAFF, "CJK uyumluluk ideogramları"),
    (0xFB50, 0xFDFF, "Arapça sunum biçimleri-A"),
    (0xFE30, 0xFE6F, "CJK uyumluluk biçimleri, küçük biçimler"),
    (0xFE70, 0xFEFF, "Arapça sunum biçimleri-B"),
    (0xFF00, 0xFFEF, "Yarım ve tam genişlik biçimler (，。！？ ＡＢＣ)"),
    (0x1B000, 0x1B16F, "Kana ek"),
    (0x20000, 0x323AF, "CJK genişletilmiş-B…H, uyumluluk eki"),
)
# Bu bloklarda olup emoji olan karakterler sayılmaz (〰 〽 ㊗ ㊙).
EMOJI_ISTISNA = frozenset({0x3030, 0x303D, 0x3297, 0x3299})


def yabanci_yazi_mi(karakter: str) -> bool:
    k = ord(karakter)
    if k < 0x0370 or k in EMOJI_ISTISNA:
        return False
    return any(bas <= k <= son for bas, son, _ in YABANCI_YAZI_BLOKLARI)


def yabanci_yazi_say(metin: str | None) -> int:
    """Türkçe metinde olmaması gereken yazı sistemlerinden (CJK, Kiril, Arapça, Yunanca, Tay,
    Devanagari …) karakter sayısı. Boşluk ve Latin/Türkçe harfler, emoji sayılmaz."""
    return sum(yabanci_yazi_mi(c) for c in metin or "")
