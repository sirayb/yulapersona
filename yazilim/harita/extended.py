"""Genişletilmiş natal harita: ek cisimler, türetilmiş noktalar, Vertex, 150° açı.

Mevcut `natal_chart` / `calc_planets` / transit davranışı DEĞİŞMEZ; bu modül onların
üstüne ek hesap yapar ve yalnız açıkça çağrılırsa kullanılır.

Ek cisimler:
- Lilith (ortalama apoje, swe.MEAN_APOG): Moshier ile hesaplanır, ek dosya gerekmez.
- Chiron, Ceres, Pallas, Juno, Vesta: Swiss Ephemeris asteroit dosyası ``seas_18.se1``
  gerekir (1800–2399). Dosya yoksa bu cisimler atlanır ve ``warnings`` listesine not düşülür;
  hesap çökmez. Dosyanın yeri: ``YULAPERSONA_EPHE`` ortam değişkeni ya da varsayılan
  ``yazilim/veri/efemeris/`` (repoya girmez, bkz. README).
- Güney Düğüm = Kuzey Düğüm (gerçek) + 180°.
- Şans Noktası (geleneksel): gündüz ASC + Ay − Güneş, gece ASC + Güneş − Ay. Gündüz = Güneş'in
  gerçek (kırılmasız) yükseltisi > 0 (swe.azalt); kutup gecesi/gündüzü de doğru sınıflanır.
- Vertex: ``swe.houses_ex`` ascmc[3].
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

import swisseph as swe
from pydantic import BaseModel, Field

from .aspects import EXTENDED_ASPECT_ANGLES, NATAL_ORBS, natal_aspects
from .ephemeris import (
    CALC_FLAGS,
    EphemerisRangeError,
    birth_to_jd,
    calc_houses,
    calc_planets,
    house_of,
    normalize_longitude,
    sign_of,
)
from .models import Aspect, BirthData, NatalChart, PlanetPosition

EPHE_ENV = "YULAPERSONA_EPHE"
DEFAULT_EPHE_DIR = Path(__file__).resolve().parents[1] / "veri" / "efemeris"
ASTEROID_FILE = "seas_18.se1"

# (İngilizce ad, Türkçe ad, swisseph sabiti, asteroit dosyası gerekir mi)
EXTRA_BODIES: list[tuple[str, str, int, bool]] = [
    ("Chiron", "Kiron", swe.CHIRON, True),
    ("Lilith", "Lilith (ortalama apoje)", swe.MEAN_APOG, False),
    ("Juno", "Juno", swe.JUNO, True),
    ("Ceres", "Ceres", swe.CERES, True),
    ("Vesta", "Vesta", swe.VESTA, True),
    ("Pallas", "Pallas", swe.PALLAS, True),
]

# Natal orblar + 150° görmeyen (quincunx) için 3°.
EXTENDED_NATAL_ORBS: Mapping[str, float] = MappingProxyType({**NATAL_ORBS, "quincunx": 3.0})

# Açı hesabına girmeyen noktalar (Güney Düğüm, Kuzey Düğüm'ün aynası; açıları tekrar olur).
ASPECT_EXCLUDED: frozenset[str] = frozenset({"SouthNode"})


class ExtendedChart(BaseModel):
    natal: NatalChart = Field(description="Değişmemiş temel harita (natal_chart çıktısı)")
    points: list[PlanetPosition] = Field(
        description="Tüm cisim/noktalar: temel gezegenler + ek cisimler + türetilmiş noktalar"
    )
    vertex: float = Field(ge=0.0, lt=360.0)
    is_day_chart: bool = Field(description="Güneş ufkun üstünde mi (gerçek yükselti > 0)")
    sun_altitude: float = Field(description="Güneş'in gerçek yükseltisi, derece")
    aspects: list[Aspect] = Field(description="Genişletilmiş açılar (150° dahil)")
    asteroid_file: str | None = Field(
        default=None, description="Kullanılan seas_18.se1 dosyasının adı; yoksa None"
    )
    warnings: list[str] = Field(default_factory=list)


def ephe_dir() -> Path:
    env = os.environ.get(EPHE_ENV)
    return Path(env) if env else DEFAULT_EPHE_DIR


def _position(
    name: str, name_tr: str, lon: float, lat: float, speed: float, cusps: list[float]
) -> PlanetPosition:
    lon = normalize_longitude(lon)
    sign, sign_tr, deg = sign_of(lon)
    return PlanetPosition(
        name=name,
        name_tr=name_tr,
        longitude=lon,
        latitude=lat,
        sign=sign,
        sign_tr=sign_tr,
        degree_in_sign=deg,
        speed=speed,
        retrograde=speed < 0,
        house=house_of(lon, cusps),
    )


def south_node(north: float) -> float:
    return normalize_longitude(north + 180.0)


def sun_altitude(jd_ut: float, latitude: float, longitude: float, sun_lon: float,
                 sun_lat: float = 0.0) -> float:
    """Güneş'in gerçek (atmosfer kırılması uygulanmamış) yükseltisi, derece."""
    return swe.azalt(jd_ut, swe.ECL2HOR, (longitude, latitude, 0.0), 0.0, 0.0,
                     (sun_lon, sun_lat, 1.0))[1]


def is_day(altitude: float) -> bool:
    """Güneş merkezi ufkun üstündeyse (gerçek yükselti > 0) gündüz haritası."""
    return altitude > 0.0


def part_of_fortune(asc: float, sun: float, moon: float, day: bool) -> float:
    """Şans Noktası: gündüz ASC + Ay − Güneş, gece ASC + Güneş − Ay."""
    return normalize_longitude(asc + moon - sun if day else asc + sun - moon)


def calc_extra_bodies(
    jd_ut: float, cusps: list[float], ephe_path: Path | None = None
) -> tuple[list[PlanetPosition], str | None, list[str]]:
    """Ek cisimler. Asteroit dosyası yoksa ilgili cisimler atlanır, uyarı döner."""
    path = ephe_path or ephe_dir()
    warnings: list[str] = []
    has_file = (path / ASTEROID_FILE).is_file()
    if has_file:
        swe.set_ephe_path(str(path))
    else:
        warnings.append(
            f"{ASTEROID_FILE} bulunamadı ({path}); Kiron, Ceres, Pallas, Juno, Vesta atlandı."
        )
    out: list[PlanetPosition] = []
    for name, name_tr, body, needs_file in EXTRA_BODIES:
        if needs_file and not has_file:
            continue
        # Asteroitler dosyadan (FLG_SWIEPH); Dünya/Güneş için sepl dosyası yoksa swisseph
        # kendisi Moshier'e düşer. Lilith Moshier ile.
        flags = (swe.FLG_SWIEPH | swe.FLG_SPEED) if needs_file else CALC_FLAGS
        try:
            xx, _ = swe.calc_ut(jd_ut, body, flags)
        except swe.Error as exc:
            if needs_file:
                warnings.append(f"{name_tr} hesaplanamadı, atlandı: {exc}")
                continue
            raise EphemerisRangeError(f"{name}: efemeris hesaplanamadı: {exc}") from exc
        out.append(_position(name, name_tr, xx[0], xx[1], xx[3], cusps))
    return out, (ASTEROID_FILE if has_file else None), warnings


def vertex_of(jd_ut: float, latitude: float, longitude: float, system: str) -> float:
    hsys = b"P" if system == "Placidus" else b"O"
    _, ascmc = swe.houses_ex(jd_ut, latitude, longitude, hsys)
    return normalize_longitude(ascmc[3])


def extended_chart(
    birth: BirthData,
    orbs: Mapping[str, float] = EXTENDED_NATAL_ORBS,
    ephe_path: Path | None = None,
) -> ExtendedChart:
    utc, jd = birth_to_jd(birth)
    houses = calc_houses(jd, birth.latitude, birth.longitude)
    cusps = houses.cusps
    planets = calc_planets(jd, cusps)
    natal = NatalChart(
        birth=birth,
        utc_datetime=utc,
        julian_day_ut=jd,
        planets=planets,
        houses=houses,
        aspects=natal_aspects(planets),
    )
    by = {p.name: p for p in planets}
    extras, ast_file, warnings = calc_extra_bodies(jd, cusps, ephe_path)
    node = by["TrueNode"]
    sun_alt = sun_altitude(jd, birth.latitude, birth.longitude, by["Sun"].longitude,
                           by["Sun"].latitude)
    day = is_day(sun_alt)
    vx = vertex_of(jd, birth.latitude, birth.longitude, houses.system)
    derived = [
        _position("SouthNode", "Güney Ay Düğümü", south_node(node.longitude), -node.latitude,
                  node.speed, cusps),
        _position("PartOfFortune", "Şans Noktası",
                  part_of_fortune(houses.ascendant, by["Sun"].longitude, by["Moon"].longitude,
                                  day), 0.0, 0.0, cusps),
        _position("Vertex", "Vertex", vx, 0.0, 0.0, cusps),
        _position("Ascendant", "Yükselen (ASC)", houses.ascendant, 0.0, 0.0, cusps),
        _position("Midheaven", "Tepe Noktası (MC)", houses.midheaven, 0.0, 0.0, cusps),
    ]
    points = planets + extras + derived
    aspect_points = [p for p in points if p.name not in ASPECT_EXCLUDED]
    return ExtendedChart(
        natal=natal,
        points=points,
        vertex=vx,
        is_day_chart=day,
        sun_altitude=sun_alt,
        aspects=natal_aspects(aspect_points, orbs, angles=EXTENDED_ASPECT_ANGLES),
        asteroid_file=ast_file,
        warnings=warnings,
    )
