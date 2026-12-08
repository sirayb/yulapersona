"""Harita kartı sabitleri: semboller, Türkçe adlar, element/nitelik, onur tabloları.

Onurlar geleneksel tablodur (yönetici: modern + geleneksel eş yönetici; yücelme yalnız
yedi klasik gezegen). Bunlar astrolojik geleneğin tanımlarıdır, doğruluk iddiası değildir.
"""

from __future__ import annotations

# Varyasyon seçici U+FE0E: sembolün emoji yerine metin olarak çizilmesi için.
_T = "︎"

SIGNS_EN = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
SIGN_GLYPH = {s: chr(0x2648 + i) + _T for i, s in enumerate(SIGNS_EN)}

BODY_GLYPH = {
    "Sun": "☉", "Moon": "☽", "Mercury": "☿", "Venus": "♀", "Mars": "♂",
    "Jupiter": "♃", "Saturn": "♄", "Uranus": "♅", "Neptune": "♆", "Pluto": "♇",
    "TrueNode": "☊", "SouthNode": "☋", "Chiron": "⚷", "Lilith": "⚸",
    "Ceres": "⚳", "Pallas": "⚴", "Juno": "⚵", "Vesta": "⚶",
    "PartOfFortune": "⊗", "Vertex": "Vx", "Ascendant": "AC", "Midheaven": "MC",
}
BODY_GLYPH = {k: (v + _T if len(v) == 1 else v) for k, v in BODY_GLYPH.items()}

# Tablo/kart için kısa Türkçe adlar (harita paketindeki name_tr daha uzun olabilir).
BODY_TR = {
    "Sun": "Güneş", "Moon": "Ay", "Mercury": "Merkür", "Venus": "Venüs", "Mars": "Mars",
    "Jupiter": "Jüpiter", "Saturn": "Satürn", "Uranus": "Uranüs", "Neptune": "Neptün",
    "Pluto": "Plüton", "Chiron": "Kiron", "Lilith": "Lilith", "Juno": "Juno", "Ceres": "Ceres",
    "Vesta": "Vesta", "Pallas": "Pallas", "TrueNode": "Kuzey Düğüm", "SouthNode": "Güney Düğüm",
    "PartOfFortune": "Şans Noktası", "Vertex": "Vertex", "Ascendant": "Yükselen",
    "Midheaven": "MC",
}

# Element/nitelik/onur/desen hesabına giren on klasik + modern gezegen.
CORE = ["Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune",
        "Pluto"]
# Kart sırası (site tablosuna yakın).
ORDER = CORE + ["Chiron", "Lilith", "Juno", "Ceres", "Vesta", "Pallas", "TrueNode",
                "SouthNode", "PartOfFortune", "Vertex", "Ascendant", "Midheaven"]

ELEMENT = ["fire", "earth", "air", "water"]
ELEMENT_TR = {"fire": "Ateş", "earth": "Toprak", "air": "Hava", "water": "Su"}
MODALITY = ["cardinal", "fixed", "mutable"]
MODALITY_TR = {"cardinal": "Öncü", "fixed": "Sabit", "mutable": "Değişken"}


def element_of(sign_idx: int) -> str:
    return ELEMENT[sign_idx % 4]


def modality_of(sign_idx: int) -> str:
    return MODALITY[sign_idx % 3]


# Yönetici: ilk eleman modern, varsa ikincisi geleneksel.
RULERS: dict[str, list[str]] = {
    "Aries": ["Mars"], "Taurus": ["Venus"], "Gemini": ["Mercury"], "Cancer": ["Moon"],
    "Leo": ["Sun"], "Virgo": ["Mercury"], "Libra": ["Venus"], "Scorpio": ["Pluto", "Mars"],
    "Sagittarius": ["Jupiter"], "Capricorn": ["Saturn"], "Aquarius": ["Uranus", "Saturn"],
    "Pisces": ["Neptune", "Jupiter"],
}
EXALTATION: dict[str, str] = {
    "Sun": "Aries", "Moon": "Taurus", "Mercury": "Virgo", "Venus": "Pisces",
    "Mars": "Capricorn", "Jupiter": "Cancer", "Saturn": "Libra",
}


def opposite_sign(sign: str) -> str:
    return SIGNS_EN[(SIGNS_EN.index(sign) + 6) % 12]


DIGNITY_TR = {
    "domicile": "Yönetici (ev sahibi)", "exaltation": "Yücelme",
    "detriment": "Zarar", "fall": "Düşüş",
}

ASPECT_TR = {
    "conjunction": "Kavuşum", "sextile": "Sekstil", "square": "Kare", "trine": "Üçgen",
    "quincunx": "Görmeyen (150°)", "opposition": "Karşıt",
}
ASPECT_GLYPH = {
    "conjunction": "☌", "sextile": "⚹", "square": "□", "trine": "△",
    "quincunx": "⚻", "opposition": "☍",
}
ASPECT_GLYPH = {k: v + _T for k, v in ASPECT_GLYPH.items()}
PHASE_TR = {"applying": "yaklaşan", "separating": "ayrılan", "exact": "tam"}
