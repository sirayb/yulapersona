"""PAD → gündelik Türkçe ifade (istemde ham sayı yerine).

Her boyut 5 kademeye ayrılır; ayrıca Mehrabian PAD sekizlisinin Türkçe etiketi verilir.
Etiket sözcükleri tasarım kararıdır.
"""

from __future__ import annotations

from .modeller import PAD

# Kademe sınırları: x < -0,6 → 0; < -0,2 → 1; ≤ 0,2 → 2; ≤ 0,6 → 3; aksi 4.
SINIRLAR = (-0.6, -0.2, 0.2, 0.6)

HAZ = ("çok keyifsizsin", "biraz keyifsizsin", "keyfin ne iyi ne kötü", "keyfin yerinde",
       "çok neşelisin")
UYARILMA = ("çok durgun ve yorgunsun", "biraz durgunsun", "enerjin olağan",
            "canlı ve hareketlisin", "yerinde duramayacak kadar hareketlisin")
BASKINLIK = ("kendini çok güçsüz hissediyorsun", "biraz çekingensin", "ne çekingen ne baskınsın",
             "kendinden eminsin", "her şeyi kontrol etmek istiyorsun")

# (P≥0, A≥0, D≥0) → etiket
SEKIZLI = {
    (True, True, True): "coşkulu",
    (False, False, False): "bıkkın",
    (True, True, False): "desteğe muhtaç",
    (False, False, True): "soğuk ve mesafeli",
    (True, False, True): "rahat",
    (False, True, False): "kaygılı",
    (True, False, False): "uysal",
    (False, True, True): "öfkeli",
}


def kademe(x: float, sinirlar: tuple[float, float, float, float] = SINIRLAR) -> int:
    alt1, alt2, ust1, ust2 = sinirlar
    if x < alt1:
        return 0
    if x < alt2:
        return 1
    if x <= ust1:
        return 2
    if x <= ust2:
        return 3
    return 4


def sekizli(pad: PAD) -> str:
    return SEKIZLI[(pad.p >= 0, pad.a >= 0, pad.d >= 0)]


def pad_sozel(pad: PAD) -> str:
    """Örn. "Bugün keyfin yerinde, biraz durgunsun ve kendinden eminsin. Genel hâlin: rahat." """
    return (f"Bugün {HAZ[kademe(pad.p)]}, {UYARILMA[kademe(pad.a)]} ve "
            f"{BASKINLIK[kademe(pad.d)]}. Genel hâlin: {sekizli(pad)}.")
