"""Serbest sohbette uyaran sınıflandırma: basit anahtar sözcük sözlüğü.

Düşük isabetli bir ilk sürümdür (tasarım riski); senaryolarda uyaran dosyadan bilinen etiketle
gelir. Öncelik: kriz > eleştiri > övgü > görmezden gelinme > nötr. Sözcük başında önek eşleşmesi.
"""

from __future__ import annotations

import re

from durum.modeller import Uyaran
from kart.sema import tr_kucuk

SOZLUK: dict[str, tuple[str, ...]] = {
    "kriz": ("kriz", "acil", "kaza", "hastane", "öldü", "vefat", "kaybettim", "kovuldum",
             "yardım et", "çok kötüyüm", "panik", "ayrıldık", "boşan", "korkuyorum", "başım dertte",
             "ne yapacağımı bilmiyorum"),
    "elestiri": ("hata", "yanlış", "beceriksiz", "berbat", "rezalet", "saçma", "kötü yaptın",
                 "hayal kırıklığı", "işe yaramaz", "aptal", "yetersiz", "beğenmedim", "eleştir",
                 "sorumsuz", "dikkatsiz", "ayıp"),
    "ovgu": ("harika", "tebrik", "teşekkür", "sağ ol", "aferin", "bravo", "çok iyi", "mükemmel",
             "süper", "beğendim", "helal", "takdir", "eline sağlık", "çok güzel"),
    "gormezden_gelinme": ("boşver", "boş ver", "neyse", "umrumda değil", "ilgilenmiyorum",
                          "sonra konuşuruz", "dinlemiyorum", "sıkıldım", "her neyse"),
}
_ONCELIK: tuple[str, ...] = ("kriz", "elestiri", "ovgu", "gormezden_gelinme")
_DESENLER = {u: re.compile(r"(?<![a-zçğıöşüâîû])(?:" + "|".join(re.escape(k) for k in s) + ")")
             for u, s in SOZLUK.items()}


def sinifla(metin: str) -> Uyaran:
    k = tr_kucuk(metin)
    if not re.search(r"[a-zçğıöşüâîû0-9]", k):  # boş, "...", yalnız noktalama
        return "gormezden_gelinme"
    for u in _ONCELIK:
        if _DESENLER[u].search(k):
            return u  # type: ignore[return-value]
    return "notr"
