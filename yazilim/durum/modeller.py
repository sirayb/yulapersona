"""Günlük durum veri modelleri (Pydantic v2).

PAD: Mehrabian'ın haz (P), uyarılma (A), baskınlık (D) boyutları, her biri [-1, 1].
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

Uyaran = Literal["notr", "ovgu", "elestiri", "kriz", "gormezden_gelinme"]
UYARANLAR: tuple[str, ...] = get_args(Uyaran)

Vektor = tuple[float, float, float]


def kirp(x: float, alt: float = -1.0, ust: float = 1.0) -> float:
    return max(alt, min(ust, x))


class PAD(BaseModel):
    model_config = ConfigDict(frozen=True)

    p: float = Field(ge=-1.0, le=1.0, description="Haz (pleasure)")
    a: float = Field(ge=-1.0, le=1.0, description="Uyarılma (arousal)")
    d: float = Field(ge=-1.0, le=1.0, description="Baskınlık (dominance)")

    @classmethod
    def vektorden(cls, v: Vektor) -> "PAD":
        """Vektörü [-1, 1]'e kırparak PAD yapar."""
        return cls(p=kirp(v[0]), a=kirp(v[1]), d=kirp(v[2]))

    def vektor(self) -> Vektor:
        return (self.p, self.a, self.d)


def fark(a: Vektor, b: Vektor) -> Vektor:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def norm(v: Vektor) -> float:
    return math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)


class PADKatki(BaseModel):
    """Tek transit→natal açının günlük PAD'e katkısı (döküm, açıklanabilirlik için)."""

    transit: str
    natal: str
    aci: str = Field(description="Açı türü (conjunction, trine, …)")
    orb: float
    faz: str | None
    agirlik: float = Field(description="w = h·t·f·(1 − orb/orb_max)")
    vektor: Vektor = Field(description="Kural tablosundaki (P, A, D) satırı")


class GunlukDurum(BaseModel):
    karakter_id: str
    gun: dt.date
    pad: PAD
    katkilar: list[PADKatki]
    kural_surumu: str
