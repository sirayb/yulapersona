"""Majör açı (aspect) hesabı."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType

from .models import Aspect, PlanetPosition

# Tür -> tam açı
ASPECT_ANGLES: dict[str, float] = {
    "conjunction": 0.0,
    "sextile": 60.0,
    "square": 90.0,
    "trine": 120.0,
    "opposition": 180.0,
}

# Genişletilmiş açı kümesi (harita.extended / harita_karti): + 150° görmeyen (quincunx).
# Varsayılan ASPECT_ANGLES değişmez; bu sözlük yalnız açıkça verilirse kullanılır.
EXTENDED_ASPECT_ANGLES: Mapping[str, float] = MappingProxyType(
    {**ASPECT_ANGLES, "quincunx": 150.0}
)

# Natal–natal varsayılan orblar (derece); salt okunur. Çağıran farklı sözlük verebilir.
NATAL_ORBS: Mapping[str, float] = MappingProxyType(
    {
        "conjunction": 8.0,
        "opposition": 8.0,
        "trine": 7.0,
        "square": 7.0,
        "sextile": 5.0,
    }
)

# Orb bu değerin (derece) altındaysa açı "exact" sayılır.
EXACT_ORB = 0.01
# Göreli hızın orb'a etkisi (derece/gün) bu değerden küçükse hareket yok sayılır.
_RATE_EPS = 1e-9


def angular_distance(lon1: float, lon2: float) -> float:
    """İki boylam arasındaki en kısa açı, [0, 180]."""
    d = abs(lon1 - lon2) % 360.0
    return 360.0 - d if d > 180.0 else d


def _distance_rate(lon1: float, speed1: float, lon2: float, speed2: float) -> float:
    """angular_distance(lon1, lon2)'nin zamana göre analitik türevi (derece/gün).

    diff = (lon2 − lon1) mod 360. diff ≤ 180 ise uzaklık = diff ve türevi
    (speed2 − speed1); diff > 180 ise uzaklık = 360 − diff (yansıma) ve türevi
    −(speed2 − speed1). 0/360 sarması mod ile ortadan kalkar.
    """
    rel = speed2 - speed1
    diff = (lon2 - lon1) % 360.0
    return rel if diff <= 180.0 else -rel


def _phase(lon1: float, speed1: float, lon2: float, speed2: float, exact: float) -> str:
    """Açının yaklaşan / ayrılan / tam olduğunu anlık hızlardan belirler.

    Tanım: dist = açısal uzaklık, sapma s = dist − exact, orb = |s|.
    - orb < EXACT_ORB ise "exact".
    - Aksi halde d|s|/dt = sign(s) · d(dist)/dt analitik olarak hesaplanır
      (bkz. _distance_rate); |s| küçülüyorsa "applying", büyüyorsa "separating".
    - Göreli hız ~0 ise (|d|s|/dt| < _RATE_EPS) orb değişmez; geriye dönük
      uyumluluk için "exact" döner.
    Transit→natal'de natal nokta sabit kabul edilir (speed2 = 0).
    """
    s = angular_distance(lon1, lon2) - exact
    if abs(s) < EXACT_ORB:
        return "exact"
    rate = (1.0 if s > 0 else -1.0) * _distance_rate(lon1, speed1, lon2, speed2)
    if abs(rate) < _RATE_EPS:
        return "exact"
    return "applying" if rate < 0 else "separating"


def find_aspect(
    p1: PlanetPosition,
    p2: PlanetPosition,
    orbs: Mapping[str, float],
    speed2_override: float | None = None,
    angles: Mapping[str, float] = ASPECT_ANGLES,
) -> Aspect | None:
    """p1 ile p2 arasında orb içindeki en dar majör açıyı döndürür (yoksa None).

    speed2_override: natal noktalar sabit kabul edilecekse 0.0 verilir (transit→natal).
    angles: denenecek açı türleri (vars. majör beşli; 150° için EXTENDED_ASPECT_ANGLES).
    """
    dist = angular_distance(p1.longitude, p2.longitude)
    best: Aspect | None = None
    for kind, exact in angles.items():
        orb_limit = orbs.get(kind)
        if orb_limit is None:
            continue
        orb = abs(dist - exact)
        if orb <= orb_limit and (best is None or orb < best.orb):
            speed2 = p2.speed if speed2_override is None else speed2_override
            best = Aspect(
                body1=p1.name,
                body2=p2.name,
                type=kind,
                exact_angle=exact,
                actual_angle=dist,
                orb=orb,
                phase=_phase(p1.longitude, p1.speed, p2.longitude, speed2, exact),
            )
    return best


def natal_aspects(
    planets: Sequence[PlanetPosition],
    orbs: Mapping[str, float] = NATAL_ORBS,
    angles: Mapping[str, float] = ASPECT_ANGLES,
) -> list[Aspect]:
    """Natal–natal açılar (her çift bir kez)."""
    out: list[Aspect] = []
    for i, p1 in enumerate(planets):
        for p2 in planets[i + 1 :]:
            asp = find_aspect(p1, p2, orbs, angles=angles)
            if asp is not None:
                out.append(asp)
    return out
