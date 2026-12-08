"""Yanıtta yabancı (Latin harfli İngilizce) sözcük ölçümü. Yalnız ölçer; engelleme yok.

Duman testinde qwen2.5:7b yanıtlarında "perfect", "worksı" gibi karışmalar görüldü. Kaba bir
sezgisel: sözcük, küçük bir sık İngilizce sözcük listesindeyse ya da Türkçe alfabede olmayan harf
(w, x, q) içeriyorsa yabancı sayılır; -ing/-tion/-ough gibi İngilizce kalıpları da sayılır.
Özel ad ve kısaltma hatası olabilir (düşük kesinlik, tasarım gereği ölçüm amaçlı).
"""

from __future__ import annotations

import re

from kart.sema import tr_kucuk

INGILIZCE_SIK = frozenset("""
the and you your are was were this that with what how okay yes thanks thank please sorry hello hey
nice good great well really just but not have has had will would could should very love work works
working time friend bye wow cool sure maybe anyway actually awesome amazing perfect problem fine
awesome right think know want need like feel feeling about because
""".split())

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
