"""Karakter–kişi ilişkisi: güven (T) ve yakınlık (Y), [-1, 1].

s>0: ΔX = η⁺(1−X)s;  s<0: ΔX = η⁻(1+X)s;  η⁺ = 0,10, η⁻ = 0,30 (olumsuz 3 kat etkili).
Gün sonu Y 0'a doğru 0,02 söner. İlk dilimde başlangıç nötr (0, 0); sinastri sonra.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from durum.modeller import kirp
from durum.soz import kademe

# Duman testinde (16 tur) η⁺=0,05/η⁻=0,15 ile ilişki ±0,15 oynadı, sözel kademe hiç değişmedi;
# oranı (3:1) koruyarak iki katına çıkarıldı.
ETA_ARTI = 0.10
ETA_EKSI = 0.30
GUN_SONU_SONUM = 0.02

# uyaran → (s_T, s_Y)
ILISKI_ETKISI: dict[str, tuple[float, float]] = {
    "ovgu": (0.3, 0.5),
    "elestiri": (-0.3, -0.3),
    "gormezden_gelinme": (-0.2, -0.5),
    "kriz": (0.2, 0.4),
    "notr": (0.0, 0.05),
}

# İlişki sözel kademe sınırları (PAD'inkinden ayrı): x < -0,35 → 0; < -0,1 → 1; ≤ 0,1 → 2; ≤ 0,35 → 3;
# aksi 4. Tek güçlü eleştiri dizisi (≈2 eleştiri) güveni bir kademe düşürebilsin diye dar tutuldu.
ILISKI_SINIRLAR = (-0.35, -0.1, 0.1, 0.35)

GUVEN_SOZ = ("ona hiç güvenmiyorsun", "ona pek güvenmiyorsun", "ona güvenip güvenmemekte kararsızsın",
             "ona güveniyorsun", "ona çok güveniyorsun")
YAKINLIK_SOZ = ("ondan uzak duruyorsun", "aranızda mesafe var", "ne yakın ne uzaksınız",
                "ona yakın hissediyorsun", "ona çok yakınsın")


class Iliski(BaseModel):
    guven: float = Field(default=0.0, ge=-1.0, le=1.0)
    yakinlik: float = Field(default=0.0, ge=-1.0, le=1.0)
    kaynak: Literal["sinastri", "notr"] = "notr"


def _adim(x: float, s: float) -> float:
    if s > 0:
        return kirp(x + ETA_ARTI * (1.0 - x) * s)
    if s < 0:
        return kirp(x + ETA_EKSI * (1.0 + x) * s)
    return x


def guncelle(iliski: Iliski, uyaran: str) -> tuple[Iliski, str]:
    """Bir uyarandan sonraki ilişki ve kayıt için neden metni."""
    s_t, s_y = ILISKI_ETKISI[uyaran]
    yeni = Iliski(guven=_adim(iliski.guven, s_t), yakinlik=_adim(iliski.yakinlik, s_y),
                  kaynak=iliski.kaynak)
    return yeni, f"uyaran:{uyaran}"


def gun_sonu_sonumu(iliski: Iliski, gun_sayisi: int = 1) -> Iliski:
    """Y her gün 0'a doğru GUN_SONU_SONUM kadar yaklaşır (0'ı geçmez)."""
    y = iliski.yakinlik
    adim = GUN_SONU_SONUM * max(0, gun_sayisi)
    y = max(0.0, y - adim) if y > 0 else min(0.0, y + adim)
    return Iliski(guven=iliski.guven, yakinlik=y, kaynak=iliski.kaynak)


def iliski_sozel(iliski: Iliski) -> str:
    guven = GUVEN_SOZ[kademe(iliski.guven, ILISKI_SINIRLAR)].capitalize()
    return f"{guven}; {YAKINLIK_SOZ[kademe(iliski.yakinlik, ILISKI_SINIRLAR)]}."
