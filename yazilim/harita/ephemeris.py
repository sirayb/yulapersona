"""Swiss Ephemeris (Moshier) ile zaman dönüşümü, gezegen ve ev hesabı.

Notlar:
- Ek efemeris dosyası gerekmesin diye FLG_MOSEPH kullanılır (bkz. README hassasiyet notu).
- Zodyak tropikaldir; konumlar görünür (apparent), yer merkezlidir.
- Yerel saat zoneinfo ile UTC'ye çevrilir; swe.calc_ut ΔT düzeltmesini kendisi yapar.
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import swisseph as swe

from .models import BirthData, Houses, PlanetPosition

CALC_FLAGS = swe.FLG_MOSEPH | swe.FLG_SPEED

# (İngilizce ad, Türkçe ad, swisseph sabiti) — Chiron vb. ek dosya isteyen cisimler yok.
PLANETS: list[tuple[str, str, int]] = [
    ("Sun", "Güneş", swe.SUN),
    ("Moon", "Ay", swe.MOON),
    ("Mercury", "Merkür", swe.MERCURY),
    ("Venus", "Venüs", swe.VENUS),
    ("Mars", "Mars", swe.MARS),
    ("Jupiter", "Jüpiter", swe.JUPITER),
    ("Saturn", "Satürn", swe.SATURN),
    ("Uranus", "Uranüs", swe.URANUS),
    ("Neptune", "Neptün", swe.NEPTUNE),
    ("Pluto", "Plüton", swe.PLUTO),
    ("TrueNode", "Kuzey Ay Düğümü (gerçek)", swe.TRUE_NODE),
]

SIGNS: list[tuple[str, str]] = [
    ("Aries", "Koç"),
    ("Taurus", "Boğa"),
    ("Gemini", "İkizler"),
    ("Cancer", "Yengeç"),
    ("Leo", "Aslan"),
    ("Virgo", "Başak"),
    ("Libra", "Terazi"),
    ("Scorpio", "Akrep"),
    ("Sagittarius", "Yay"),
    ("Capricorn", "Oğlak"),
    ("Aquarius", "Kova"),
    ("Pisces", "Balık"),
]


class LocalTimeError(ValueError):
    """Yerel saat DST geçişinde var olmayan ya da belirsiz bir saate düşüyor."""


class EphemerisRangeError(ValueError):
    """Tarih Moshier efemerisinin geçerli aralığı dışında."""


# Moshier'in geçerli aralığı (JD, ET): swisseph hata mesajındaki sınırlar.
# calc_ut ΔT ekler; sınırlarda ΔT payı için 1 gün güvenlik marjı bırakılır.
MOSHIER_JD_MIN = 625000.5 + 1.0
MOSHIER_JD_MAX = 2818000.5 - 1.0


def normalize_longitude(longitude: float) -> float:
    """Boylamı güvenle [0, 360) aralığına getirir.

    Python'da çok küçük negatif sayılar için ``x % 360.0`` yuvarlama nedeniyle
    tam 360.0 döndürebilir (ör. ``-1e-15 % 360.0 == 360.0``); bu durumda 0.0 verilir.
    """
    lon = longitude % 360.0
    return 0.0 if lon >= 360.0 else lon


def local_to_utc(
    date: dt.date, time: dt.time, tz_name: str, fold: int | None = None
) -> dt.datetime:
    """Yerel duvar saatini UTC'ye çevirir.

    - Var olmayan saat (ileri alma boşluğu): her zaman LocalTimeError.
    - Belirsiz saat (geri alma, iki kez yaşanan saat): fold None ise LocalTimeError;
      fold=0 ilk geçişi (DST ofseti), fold=1 ikinci geçişi (standart ofset) seçer.
    """
    if time.tzinfo is not None:
        raise LocalTimeError(
            f"Saat saat dilimi bilgisi içermemeli ({time.isoformat()}); yerel duvar saatini "
            f"ofsetsiz verin, saat dilimini ayrıca belirtin."
        )
    tz = ZoneInfo(tz_name)
    naive = dt.datetime.combine(date, time.replace(tzinfo=None, fold=0))
    a = naive.replace(tzinfo=tz, fold=0)
    b = naive.replace(tzinfo=tz, fold=1)

    # Var olmayan saat: UTC'ye gidip geri dönünce aynı duvar saati çıkmaz.
    for cand in (a, b):
        back = cand.astimezone(dt.UTC).astimezone(tz).replace(tzinfo=None, fold=0)
        if back == naive:
            break
    else:
        raise LocalTimeError(
            f"{naive.isoformat()} {tz_name} saat diliminde yok (DST ileri alma boşluğu)."
        )

    if a.utcoffset() != b.utcoffset():
        if fold is None:
            raise LocalTimeError(
                f"{naive.isoformat()} {tz_name} saat diliminde belirsiz (DST geri alma, "
                f"ofsetler {a.utcoffset()} / {b.utcoffset()}). fold=0 (ilk) veya "
                f"fold=1 (ikinci) belirtin."
            )
        chosen = a if fold == 0 else b
    else:
        chosen = a
    return chosen.astimezone(dt.UTC)


def julian_day_ut(utc: dt.datetime) -> float:
    utc = utc.astimezone(dt.UTC)
    hour = utc.hour + utc.minute / 60 + utc.second / 3600 + utc.microsecond / 3.6e9
    jd = swe.julday(utc.year, utc.month, utc.day, hour, swe.GREG_CAL)
    check_moshier_range(jd)
    return jd


def check_moshier_range(jd_ut: float) -> None:
    """jd_ut Moshier aralığı dışındaysa hesaptan önce EphemerisRangeError verir."""
    if not MOSHIER_JD_MIN <= jd_ut <= MOSHIER_JD_MAX:
        y_min = swe.revjul(MOSHIER_JD_MIN, swe.GREG_CAL)[0]
        y_max = swe.revjul(MOSHIER_JD_MAX, swe.GREG_CAL)[0]
        raise EphemerisRangeError(
            f"Tarih Moshier efemerisinin geçerli aralığı dışında (JD {jd_ut:.1f}); "
            f"desteklenen aralık yaklaşık {y_min} – {y_max} yılları."
        )


def birth_to_jd(birth: BirthData) -> tuple[dt.datetime, float]:
    utc = local_to_utc(birth.date, birth.time, birth.tz, birth.fold)
    return utc, julian_day_ut(utc)


def sign_of(longitude: float) -> tuple[str, str, float]:
    lon = normalize_longitude(longitude)
    idx = int(lon // 30)
    en, tr = SIGNS[idx]
    return en, tr, lon - idx * 30


def house_of(longitude: float, cusps: list[float]) -> int:
    """Ekliptik boylamın düştüğü ev (cusp aralığı, enlem dikkate alınmaz)."""
    lon = normalize_longitude(longitude)
    for i in range(12):
        start = cusps[i]
        end = cusps[(i + 1) % 12]
        span = normalize_longitude(end - start)
        if normalize_longitude(lon - start) < span:
            return i + 1
    raise ValueError(
        f"Boylam {lon!r} hiçbir ev aralığına düşmedi (geçersiz cusp listesi?): {cusps!r}"
    )


def calc_planets(jd_ut: float, cusps: list[float] | None = None) -> list[PlanetPosition]:
    result: list[PlanetPosition] = []
    for name, name_tr, body in PLANETS:
        try:
            xx, retflag = swe.calc_ut(jd_ut, body, CALC_FLAGS)
        except swe.Error as exc:
            raise EphemerisRangeError(f"{name}: efemeris hesaplanamadı: {exc}") from exc
        if not retflag & swe.FLG_MOSEPH:
            raise RuntimeError(f"{name}: Moshier efemerisi kullanılmadı (retflag={retflag})")
        lon = normalize_longitude(xx[0])
        sign, sign_tr, deg = sign_of(lon)
        result.append(
            PlanetPosition(
                name=name,
                name_tr=name_tr,
                longitude=lon,
                latitude=xx[1],
                sign=sign,
                sign_tr=sign_tr,
                degree_in_sign=deg,
                speed=xx[3],
                retrograde=xx[3] < 0,
                house=house_of(lon, cusps) if cusps else None,
            )
        )
    return result


def calc_houses(jd_ut: float, latitude: float, longitude: float) -> Houses:
    """Placidus; hesaplanamazsa (swisseph hata verirse) Porphyry'ye düşer."""
    try:
        cusps, ascmc = swe.houses_ex(jd_ut, latitude, longitude, b"P")
        system, fallback = "Placidus", False
    except swe.Error as placidus_error:
        try:
            cusps, ascmc = swe.houses_ex(jd_ut, latitude, longitude, b"O")
        except swe.Error as porphyry_error:
            raise ValueError(
                "Evler hesaplanamadı: Placidus ve Porphyry başarısız oldu "
                f"({placidus_error}; {porphyry_error})."
            ) from porphyry_error
        system, fallback = "Porphyry", True
    return Houses(
        system=system,
        fallback_used=fallback,
        cusps=[normalize_longitude(c) for c in cusps[:12]],
        ascendant=normalize_longitude(ascmc[0]),
        midheaven=normalize_longitude(ascmc[1]),
    )
