"""Doğum verisinden HaritaKarti üretimi (deterministik: aynı girdi = aynı kart)."""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable
from itertools import combinations
from pathlib import Path

import swisseph as swe

from harita.extended import EXTENDED_NATAL_ORBS, ExtendedChart, extended_chart
from harita.models import Aspect, BirthData, PlanetPosition
from harita.transit import DEFAULT_TRANSIT_TIME, transit_day

from .model import (
    AciSatiri,
    AyFazi,
    CisimSatiri,
    Cinsiyet,
    Dagilim,
    EvSatiri,
    HaritaKarti,
    HesapMeta,
    Kalip,
    KarsilikliKabul,
    Onur,
    Stellium,
    TransitAci,
    TransitPaneli,
)
from .sabitler import (
    ASPECT_TR,
    BODY_GLYPH,
    BODY_TR,
    CORE,
    DIGNITY_TR,
    ELEMENT,
    ELEMENT_TR,
    EXALTATION,
    MODALITY,
    MODALITY_TR,
    ORDER,
    RULERS,
    SIGN_GLYPH,
    SIGNS_EN,
    element_of,
    modality_of,
    opposite_sign,
)

SIGNS_TR = ["Koç", "Boğa", "İkizler", "Yengeç", "Aslan", "Başak", "Terazi", "Akrep", "Yay",
            "Oğlak", "Kova", "Balık"]

# Ortalama |boylam hızı| (°/gün): bu repoda swisseph ile 1950–2050 arası 3 günde bir örneklenip
# ölçüldü (gezegenler Moshier, asteroitler seas_18.se1). Yalnız durağanlık eşiği için kullanılır.
MEAN_ABS_SPEED: dict[str, float] = {
    "Mercury": 1.2171, "Venus": 1.0399, "Mars": 0.566, "Jupiter": 0.1334, "Saturn": 0.069,
    "Uranus": 0.0338, "Neptune": 0.0212, "Pluto": 0.0196, "Chiron": 0.0478, "Ceres": 0.273,
    "Pallas": 0.2916, "Juno": 0.2882, "Vesta": 0.3295,
}
STATION_FRACTION = 0.10

YEDEK_UYARI = (
    "Placidus ev sistemi bu enlemde hesaplanamadı (kutup bölgesi); evler Porphyry ile "
    "hesaplandı. Ev başlangıçları ve gezegenlerin evleri Placidus kullanan kaynaklardan farklı olur."
)

MOON_PHASES = ["Yeni Ay", "Hilal", "İlk Dördün", "Şişkin Ay", "Dolunay", "Yayılan Ay",
               "Son Dördün", "Balsamik Ay"]


def _yuvarla(x: float) -> int:
    """En yakın tamsayıya, yarımlar yukarı (bankacı yuvarlaması değil)."""
    return math.floor(x + 0.5)


def bicim(lon: float) -> tuple[int, str, int, str]:
    """Mutlak boylamı yuvarlayıp burç + derece metnine çevirir.

    Yuvarlama mutlak boylamda yapılır, burç ondan sonra türetilir: 29°59′40″ Koç dakikaya
    yuvarlanınca 0°00′ Boğa olur. Döner: (dakika burcu, '27°18′', saniye burcu, '27°18′05″').
    Saniye metni ayrıca yuvarlandığından burcu dakika burcundan farklı olabilir (sınırın
    30″ yakınında); bu yüzden kendi burç indeksiyle döner.
    """
    tm = _yuvarla(lon * 60.0) % (360 * 60)
    idx_m, r = divmod(tm, 30 * 60)
    ts = _yuvarla(lon * 3600.0) % (360 * 3600)
    idx_s, q = divmod(ts, 30 * 3600)
    return (idx_m, f"{r // 60}°{r % 60:02d}′",
            idx_s, f"{q // 3600}°{(q // 60) % 60:02d}′{q % 60:02d}″")


def derece_metni(lon: float) -> str:
    """Mutlak boylam → en yakın dakikaya yuvarlanmış burç içi derece metni (burç ayrı)."""
    return bicim(lon)[1]


def duragan_mi(name: str, speed: float) -> bool:
    """Durağan (S): |hız| < STATION_FRACTION × cismin ortalama |hızı|.

    Evrensel bir eşik yoktur; %10 bir uzlaşım seçimidir (Merkür için ~0.12°/gün, Satürn için
    ~0.007°/gün). Güneş/Ay hiç durmaz; düğümler, Lilith ve türetilmiş noktalar hariçtir.
    """
    mean = MEAN_ABS_SPEED.get(name)
    return mean is not None and abs(speed) < STATION_FRACTION * mean


def true_obliquity(jd_ut: float) -> float:
    return swe.calc_ut(jd_ut, swe.ECL_NUT, 0)[0][0]


def declination(lon: float, lat: float, eps: float) -> float:
    return swe.cotrans((lon, lat, 1.0), -eps)[1]


def dignities(name: str, sign: str) -> list[str]:
    """Gezegenin burçtaki tüm onur/zayıflıkları, sabit sırada (yönetici, yücelme, zarar, düşüş)."""
    if name not in CORE:
        return []
    out = []
    if name in RULERS[sign]:
        out.append("domicile")
    if EXALTATION.get(name) == sign:
        out.append("exaltation")
    if name in RULERS[opposite_sign(sign)]:
        out.append("detriment")
    if EXALTATION.get(name) == opposite_sign(sign):
        out.append("fall")
    return out


def cisim_satiri(p: PlanetPosition, eps: float) -> CisimSatiri:
    idx = SIGNS_EN.index(p.sign)
    dec = declination(p.longitude, p.latitude, eps)
    decan = min(int(p.degree_in_sign // 10), 2)
    d = dignities(p.name, p.sign)
    im, dm, isec, ds = bicim(p.longitude)
    return CisimSatiri(
        ad=p.name,
        ad_tr=BODY_TR.get(p.name, p.name_tr),
        sembol=BODY_GLYPH.get(p.name, p.name[:2]),
        boylam=p.longitude,
        burc=p.sign,
        burc_tr=p.sign_tr,
        burc_sembol=SIGN_GLYPH[p.sign],
        burc_derecesi=p.degree_in_sign,
        metin_burc_tr=SIGNS_TR[im],
        metin_burc_sembol=SIGN_GLYPH[SIGNS_EN[im]],
        derece_metni=dm,
        derece_saniye=f"{SIGN_GLYPH[SIGNS_EN[isec]]} {ds}",
        ev=p.house,
        retro=p.retrograde,
        duragan=duragan_mi(p.name, p.speed),
        hiz=p.speed,
        enlem=p.latitude,
        deklinasyon=dec,
        sinir_disi=abs(dec) > eps,
        dekan=decan + 1,
        dekan_burc_tr=SIGNS_TR[(idx + 4 * decan) % 12],
        onur=Onur(durumlar=d, durumlar_tr=[DIGNITY_TR[x] for x in d]),
    )


# Hızı saatle çok hızlı değişen (ASC/MC ~1°/4 dk) ya da hızı modellenmeyen türetilmiş noktalar.
# Bunlarda kartta hız 0 tutulur; yaklaşan/ayrılan yazılırsa yalnız öteki ucun hızına bakılmış
# olur ve yanıltır. Bu yüzden bir ucu bu kümede olan açıda faz yazılmaz (None).
FAZSIZ_NOKTALAR: frozenset[str] = frozenset({"Ascendant", "Midheaven", "Vertex", "PartOfFortune"})


def aci_satiri(a: Aspect) -> AciSatiri:
    faz = None if (a.body1 in FAZSIZ_NOKTALAR or a.body2 in FAZSIZ_NOKTALAR) else a.phase
    return AciSatiri(cisim1=a.body1, cisim2=a.body2, tur=a.type, tur_tr=ASPECT_TR[a.type],
                     tam_aci=a.exact_angle, gercek_aci=a.actual_angle, orb=a.orb, faz=faz)


def ev_tablosu(cusps: list[float], house_of_body: dict[str, int | None]) -> list[EvSatiri]:
    rows = []
    for i, c in enumerate(cusps):
        idx = int(c // 30) % 12
        sign = SIGNS_EN[idx]
        rulers = RULERS[sign]
        im, dm, isec, ds = bicim(c)
        rows.append(EvSatiri(
            ev=i + 1, boylam=c, burc=sign, burc_tr=SIGNS_TR[idx], burc_sembol=SIGN_GLYPH[sign],
            metin_burc_tr=SIGNS_TR[im], metin_burc_sembol=SIGN_GLYPH[SIGNS_EN[im]],
            derece_metni=dm, derece_saniye=f"{SIGN_GLYPH[SIGNS_EN[isec]]} {ds}",
            yonetici=rulers[0], yonetici_tr=BODY_TR[rulers[0]],
            yonetici_ev=house_of_body.get(rulers[0]),
            gelenek_yonetici=rulers[1] if len(rulers) > 1 else None,
            gelenek_yonetici_tr=BODY_TR[rulers[1]] if len(rulers) > 1 else None,
            gelenek_yonetici_ev=house_of_body.get(rulers[1]) if len(rulers) > 1 else None,
        ))
    return rows


def karsilikli_kabuller(core: list[CisimSatiri]) -> list[KarsilikliKabul]:
    by = {c.ad: c for c in core}
    out = []
    for a, b in combinations([c.ad for c in core], 2):
        if b in RULERS[by[a].burc] and a in RULERS[by[b].burc]:
            out.append(KarsilikliKabul(cisim1=a, cisim2=b))
    return out


def dagilim(core: list[CisimSatiri]) -> Dagilim:
    el = {ELEMENT_TR[e]: [] for e in ELEMENT}
    mo = {MODALITY_TR[m]: [] for m in MODALITY}
    hemi = {"ust": [], "alt": [], "dogu": [], "bati": []}
    quad = {"I": [], "II": [], "III": [], "IV": []}
    for c in core:
        idx = SIGNS_EN.index(c.burc)
        el[ELEMENT_TR[element_of(idx)]].append(c.ad)
        mo[MODALITY_TR[modality_of(idx)]].append(c.ad)
        if c.ev is None:
            continue
        hemi["ust" if c.ev >= 7 else "alt"].append(c.ad)
        hemi["dogu" if c.ev in (10, 11, 12, 1, 2, 3) else "bati"].append(c.ad)
        quad[["I", "II", "III", "IV"][(c.ev - 1) // 3]].append(c.ad)
    return Dagilim(element=el, nitelik=mo, yarim_kure=hemi, ceyrek=quad)


def stelliumlar(core: list[CisimSatiri], en_az: int = 3) -> list[Stellium]:
    out = []
    for sign in SIGNS_EN:
        names = [c.ad for c in core if c.burc == sign]
        if len(names) >= en_az:
            out.append(Stellium(tur="burc", yer=SIGNS_TR[SIGNS_EN.index(sign)], cisimler=names))
    for h in range(1, 13):
        names = [c.ad for c in core if c.ev == h]
        if len(names) >= en_az:
            out.append(Stellium(tur="ev", yer=f"{h}. ev", cisimler=names))
    return out


def kaliplar(acilar: Iterable[AciSatiri], bodies: Iterable[str] = CORE) -> list[Kalip]:
    """T-kare, büyük üçgen, yod, büyük kare (yalnız verilen cisimler arasında)."""
    allowed = set(bodies)
    rel: dict[frozenset[str], str] = {}
    for a in acilar:
        if a.cisim1 in allowed and a.cisim2 in allowed:
            rel[frozenset((a.cisim1, a.cisim2))] = a.tur
    names = [b for b in CORE if b in allowed] + sorted(allowed - set(CORE))

    def r(x: str, y: str) -> str | None:
        return rel.get(frozenset((x, y)))

    out: list[Kalip] = []
    for a, b, c in combinations(names, 3):
        trio = (a, b, c)
        if r(a, b) == r(b, c) == r(a, c) == "trine":
            out.append(Kalip(tur="buyuk_ucgen", tur_tr="Büyük Üçgen", cisimler=list(trio)))
        for apex in trio:
            x, y = [n for n in trio if n != apex]
            if r(x, y) == "opposition" and r(apex, x) == r(apex, y) == "square":
                out.append(Kalip(tur="t_kare", tur_tr="T-Kare", cisimler=list(trio), tepe=apex))
            if r(x, y) == "sextile" and r(apex, x) == r(apex, y) == "quincunx":
                out.append(Kalip(tur="yod", tur_tr="Yod", cisimler=list(trio), tepe=apex))
    for quad in combinations(names, 4):
        opp = [p for p in combinations(quad, 2) if r(*p) == "opposition"]
        sq = [p for p in combinations(quad, 2) if r(*p) == "square"]
        if len(opp) == 2 and len(sq) == 4:
            out.append(Kalip(tur="buyuk_kare", tur_tr="Büyük Kare", cisimler=list(quad)))
    # Büyük karenin içerdiği T-kareler ayrıca listelenmez (tekrar olur).
    kareler = [set(k.cisimler) for k in out if k.tur == "buyuk_kare"]
    return [k for k in out
            if not (k.tur == "t_kare" and any(set(k.cisimler) <= q for q in kareler))]


def ay_fazi(sun: float, moon: float) -> AyFazi:
    ang = (moon - sun) % 360.0
    return AyFazi(aci=ang, evre=MOON_PHASES[int(ang // 45) % 8],
                  aydinlanma=(1 - math.cos(math.radians(ang))) / 2)


def harita_sekli(longitudes: list[float]) -> str:
    """Jones harita şekli, kaba sınıflama (gezegen boşluklarına göre)."""
    lons = sorted(lon % 360 for lon in longitudes)
    n = len(lons)
    gaps = [((lons[(i + 1) % n] - lons[i]) % 360, i) for i in range(n)]
    max_gap = max(g for g, _ in gaps)
    span = 360 - max_gap
    if span <= 120:
        return "Demet (Bundle)"
    if span <= 180:
        return "Kase (Bowl)"
    # Kova: bir gezegen çıkarılınca kalanlar ≤180°'ye sığar ve o gezegen boşluğun içinde.
    for k in range(n):
        rest = lons[:k] + lons[k + 1:]
        m = len(rest)
        rest_gap = max((rest[(i + 1) % m] - rest[i]) % 360 for i in range(m))
        if 360 - rest_gap <= 180:
            before = (lons[k] - lons[k - 1]) % 360
            after = (lons[(k + 1) % n] - lons[k]) % 360
            if min(before, after) >= 60:
                return "Kova (Bucket)"
    if max_gap >= 120:
        return "Lokomotif (Locomotive)"
    big = [g for g, _ in gaps if g >= 60]
    if len(big) == 2:
        return "Tahterevalli (Seesaw)"
    return "Serpinti / Yayılım (Splash / Splay)"


def transit_paneli(ext: ExtendedChart, gun: dt.date,
                   saat: dt.time = DEFAULT_TRANSIT_TIME) -> TransitPaneli:
    td = transit_day(ext.natal, gun, saat)
    eps = true_obliquity(td.julian_day_ut)
    return TransitPaneli(
        gun=gun,
        yerel_saat=saat.strftime("%H:%M"),
        cisimler=[cisim_satiri(p, eps) for p in td.planets],
        acilar=[TransitAci(transit=a.body1, natal=a.body2, tur=a.type, tur_tr=ASPECT_TR[a.type],
                           orb=a.orb, faz=a.phase) for a in td.aspects_to_natal],
    )


def harita_karti(
    birth: BirthData,
    karakter_id: str,
    cinsiyet: Cinsiyet,
    *,
    dogum_yaz: bool = False,
    gun: dt.date | None = None,
    ephe_path: Path | None = None,
    ad: str | None = None,
) -> HaritaKarti:
    ext = extended_chart(birth, ephe_path=ephe_path)
    uyarilar = list(ext.warnings)
    jd = ext.natal.julian_day_ut
    eps = true_obliquity(jd)
    order = {n: i for i, n in enumerate(ORDER)}
    points = sorted(ext.points, key=lambda p: order.get(p.name, len(order)))
    rows = [cisim_satiri(p, eps) for p in points]
    core = [r for r in rows if r.ad in CORE]
    acilar = [aci_satiri(a) for a in ext.aspects]
    houses = ext.natal.houses
    if houses.fallback_used:
        uyarilar.insert(0, YEDEK_UYARI)
    return HaritaKarti(
        karakter_id=karakter_id,
        ad=ad,
        cinsiyet=cinsiyet,
        dogum=birth if dogum_yaz else None,
        meta=HesapMeta(
            efemeris="Swiss Ephemeris — Moshier (gezegenler)"
            + (f"; {ext.asteroid_file} (asteroitler)" if ext.asteroid_file else ""),
            asteroit_dosyasi=ext.asteroid_file,
            ev_sistemi=houses.system,
            ev_sistemi_yedek=houses.fallback_used,
            orblar=dict(EXTENDED_NATAL_ORBS),
            gunduz_haritasi=ext.is_day_chart,
            gunes_yukseltisi=ext.sun_altitude,
            uyarilar=uyarilar,
        ),
        cisimler=rows,
        evler=ev_tablosu(houses.cusps, {r.ad: r.ev for r in rows}),
        acilar=acilar,
        karsilikli_kabul=karsilikli_kabuller(core),
        dagilim=dagilim(core),
        stellium=stelliumlar(core),
        kaliplar=kaliplar(acilar),
        ay_fazi=ay_fazi(*(next(r.boylam for r in rows if r.ad == n) for n in ("Sun", "Moon"))),
        harita_sekli=harita_sekli([r.boylam for r in core]),
        transit=transit_paneli(ext, gun) if gun else None,
    )


__all__ = ["derece_metni", "harita_karti", "harita_sekli", "kaliplar",
           "ay_fazi", "dignities", "transit_paneli"]
