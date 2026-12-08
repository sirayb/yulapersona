"""Doğum haritası ve transit veri modelleri (Pydantic v2)."""

from __future__ import annotations

import datetime as dt
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator

# "quincunx" (150°) yalnız harita.extended / harita_karti tarafından üretilir; varsayılan
# ASPECT_ANGLES onu içermez, natal_chart / transit / kart davranışı değişmez.
AspectType = Literal["conjunction", "sextile", "square", "trine", "quincunx", "opposition"]
AspectPhase = Literal["applying", "separating", "exact"]


class BirthData(BaseModel):
    """Yerel doğum zamanı ve yeri."""

    date: dt.date = Field(description="Yerel takvim tarihi")
    time: dt.time = Field(description="Yerel saat (duvar saati)")
    tz: str = Field(description="IANA saat dilimi adı, ör. 'Europe/Istanbul'")
    latitude: float = Field(ge=-90.0, le=90.0, description="Enlem, kuzey +")
    longitude: float = Field(ge=-180.0, le=180.0, description="Boylam, doğu +")
    place_name: str | None = None
    fold: Literal[0, 1] | None = Field(
        default=None,
        description=(
            "DST geri alınırken iki kez yaşanan saatlerde hangisi: 0 = ilk (yaz saati), "
            "1 = ikinci (kış saati). None iken belirsiz saat hata verir."
        ),
    )

    @field_validator("time")
    @classmethod
    def _naive_time(cls, v: dt.time) -> dt.time:
        if v.tzinfo is not None:
            raise ValueError(
                f"Saat saat dilimi bilgisi içermemeli ({v.isoformat()}); yerel duvar saatini "
                f"ofsetsiz verin ve saat dilimini 'tz' alanında belirtin."
            )
        return v

    @field_validator("tz")
    @classmethod
    def _valid_tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Bilinmeyen IANA saat dilimi: {v!r}") from exc
        return v


class PlanetPosition(BaseModel):
    name: str = Field(description="İngilizce ad, ör. 'Sun'")
    name_tr: str = Field(description="Türkçe ad, ör. 'Güneş'")
    longitude: float = Field(ge=0.0, lt=360.0, description="Tropikal ekliptik boylam")
    latitude: float = Field(description="Ekliptik enlem")
    sign: str = Field(description="Burç (İngilizce)")
    sign_tr: str = Field(description="Burç (Türkçe)")
    degree_in_sign: float = Field(ge=0.0, lt=30.0)
    speed: float = Field(description="Boylamda günlük hız (derece/gün)")
    retrograde: bool
    house: int | None = Field(default=None, ge=1, le=12)


class Houses(BaseModel):
    system: Literal["Placidus", "Porphyry"]
    requested_system: Literal["Placidus"] = "Placidus"
    fallback_used: bool = Field(
        description="Placidus hesaplanamadığı (kutup enlemi) için Porphyry kullanıldı mı"
    )
    cusps: list[float] = Field(min_length=12, max_length=12, description="Ev 1..12 başlangıcı")
    ascendant: float
    midheaven: float


class Aspect(BaseModel):
    body1: str
    body2: str
    type: AspectType
    exact_angle: float = Field(description="Tam açı: 0/60/90/120/180 (genişletilmiş: 150)")
    actual_angle: float = Field(ge=0.0, le=180.0, description="Gerçek açısal mesafe")
    orb: float = Field(ge=0.0, description="|gerçek − tam|")
    phase: AspectPhase | None = Field(
        default=None, description="Hızlardan tahmin: yaklaşan / ayrılan"
    )


class NatalChart(BaseModel):
    birth: BirthData
    utc_datetime: dt.datetime
    julian_day_ut: float
    ephemeris: str = "Moshier (FLG_MOSEPH)"
    zodiac: str = "tropical"
    planets: list[PlanetPosition]
    houses: Houses
    aspects: list[Aspect]


class TransitDay(BaseModel):
    date: dt.date
    local_datetime: dt.datetime
    utc_datetime: dt.datetime
    julian_day_ut: float
    planets: list[PlanetPosition] = Field(description="Transit konumları; ev = natal ev")
    aspects_to_natal: list[Aspect] = Field(description="body1 = transit, body2 = natal")
