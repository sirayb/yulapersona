"""HaritaKarti → sade Markdown (LLM'e verilecek metin hâli).

Görsel yok, token-dostu kısa tablolar. Başta cinsiyet; doğum tarihi/saati/yeri YAZILMAZ
(kartta ``dogum`` dolu olsa bile).
"""

from __future__ import annotations

import datetime as dt

from harita.aspects import find_aspect
from harita.ephemeris import calc_planets, house_of, julian_day_ut, local_to_utc
from harita.models import Aspect, PlanetPosition
from harita.transit import DEFAULT_TRANSIT_TIME, TRANSIT_MOON_ORBS, TRANSIT_ORBS

from .hesap import SIGNS_TR, bicim
from .model import CINSIYET_TR, AciSatiri, CisimSatiri, EvSatiri, HaritaKarti, Kalip
from .sabitler import BODY_TR, CORE, PHASE_TR


def _t(n: str) -> str:
    return BODY_TR.get(n, n)


def _tab(head: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return out


def _ad(lst: list[str]) -> str:
    return ", ".join(_t(n) for n in lst) or "–"


def kart_md(k: HaritaKarti) -> str:
    m = k.meta
    L: list[str] = [
        f"# Doğum haritası: {k.karakter_id}",
        "",
        f"Cinsiyet: {CINSIYET_TR[k.cinsiyet]}",
        *([f"Ad: {k.ad}"] if k.ad else []),
        f"Hesap: tropikal, {m.ev_sistemi} evler, "
        f"{'gündüz' if m.gunduz_haritasi else 'gece'} haritası.",
        "",
        "## Gezegenler ve noktalar",
    ]
    L += _tab(
        ["Cisim", "Burç", "Derece", "°′″", "Ev", "R/S", "Dekl.", "OOB", "Dekan", "Onur"],
        [[c.ad_tr, c.metin_burc_tr, c.derece_metni, c.derece_saniye.split(" ", 1)[1],
          str(c.ev or "–"), ("R" if c.retro else "") + ("S" if c.duragan else ""),
          f"{c.deklinasyon:+.1f}", "OOB" if c.sinir_disi else "", str(c.dekan),
          ", ".join(c.onur.durumlar_tr)] for c in k.cisimler],
    )
    L += ["", "## Evler"]
    L += _tab(
        ["Ev", "Burç", "Derece", "°′″", "Yönetici", "Yöneticinin evi"],
        [[str(e.ev), e.metin_burc_tr, e.derece_metni, e.derece_saniye.split(" ", 1)[1],
          e.yonetici_tr + (f"/{e.gelenek_yonetici_tr}" if e.gelenek_yonetici_tr else ""),
          str(e.yonetici_ev or "–")
          + (f"/{e.gelenek_yonetici_ev or '–'}" if e.gelenek_yonetici_tr else "")] for e in k.evler],
    )
    L += ["", "## Açılar"]
    L += _tab(
        ["Cisim", "Açı", "Cisim", "Orb", "Faz"],
        [[_t(a.cisim1), a.tur_tr, _t(a.cisim2), f"{a.orb:.2f}", PHASE_TR.get(a.faz or "", "")]
         for a in sorted(k.acilar, key=lambda a: a.orb)],
    )
    d = k.dagilim
    L += ["", "## Dağılım"]
    L += [f"- Element: " + "; ".join(f"{n} {len(v)} ({_ad(v)})" for n, v in d.element.items())]
    L += [f"- Nitelik: " + "; ".join(f"{n} {len(v)} ({_ad(v)})" for n, v in d.nitelik.items())]
    hk = {"ust": "Üst", "alt": "Alt", "dogu": "Doğu", "bati": "Batı"}
    L += ["- Yarım küre: " + "; ".join(f"{hk[n]} {len(v)}" for n, v in d.yarim_kure.items())]
    L += ["- Çeyrek: " + "; ".join(f"{n} {len(v)}" for n, v in d.ceyrek.items())]
    L += ["", "## Diğer"]
    L += [f"- Ay fazı: {k.ay_fazi.evre} ({k.ay_fazi.aci:.0f}°)"]
    L += [f"- Harita şekli: {k.harita_sekli or '–'}"]
    L += ["- Stellium: " + ("; ".join(f"{s.yer}: {_ad(s.cisimler)}" for s in k.stellium) or "yok")]
    L += ["- Açı kalıpları: " + ("; ".join(
        f"{p.tur_tr}: {_ad(p.cisimler)}" + (f" (tepe {_t(p.tepe)})" if p.tepe else "")
        for p in k.kaliplar) or "yok")]
    L += ["- Karşılıklı kabul: " + ("; ".join(
        f"{_t(r.cisim1)}–{_t(r.cisim2)}" for r in k.karsilikli_kabul) or "yok")]
    if k.transit:
        t = k.transit
        L += ["", f"## Günlük transit ({t.gun.isoformat()}, yerel {t.yerel_saat})"]
        L += _tab(["Transit", "Açı", "Natal", "Orb", "Faz"],
                  [[_t(a.transit), a.tur_tr, _t(a.natal), f"{a.orb:.2f}",
                    PHASE_TR.get(a.faz or "", "")] for a in t.acilar])
    return "\n".join(L) + "\n"


# --- Sıkı düz metin (LLM için; az token, bayt bayt deterministik) ---------------------------

_ONUR_KISA = {"domicile": "yönetici", "exaltation": "yücelme", "detriment": "zarar",
              "fall": "düşüş"}
_ACI_KISA = {"conjunction": "kavuşum", "sextile": "sekstil", "square": "kare",
             "trine": "üçgen", "quincunx": "görmeyen", "opposition": "karşıt"}


def _num(x: float, nd: int, sign: bool = False) -> str:
    x = round(x, nd) + 0.0  # -0.0 → 0.0: işaret farkı determinizmi bozmasın
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def _deg(text: str) -> str:
    return text.replace("′", "'")


# Satır biçimleyicileri: kart_metin, gunluk_metin ve diyalog tetiği (diyalog.tetik) aynı satırları
# bu işlevlerle üretir; tetikte isteme giden satır kart metnindeki satırla birebir aynıdır.

def cisim_metni(c: CisimSatiri) -> str:
    """'cisimler' bölümündeki bir cismin satırı."""
    parts = [c.ad_tr.replace(" ", ""), c.metin_burc_tr, _deg(c.derece_metni)]
    if c.ev:
        parts.append(f"ev{c.ev}")
    if c.retro:
        parts.append("R")
    if c.duragan:
        parts.append("S")
    if c.hiz:
        parts.append("hız" + _num(c.hiz, 3, sign=True))
    parts.append("dek" + _num(c.deklinasyon, 1, sign=True))
    if c.sinir_disi:
        parts.append("oob")
    if c.onur.durumlar:
        parts.append("onur:" + ",".join(_ONUR_KISA[x] for x in c.onur.durumlar))
    return " ".join(parts)


def ev_metni(e: EvSatiri) -> str:
    """'evler' satırındaki bir evin öğesi, ör. '10:Oğlak12°03''."""
    return f"{e.ev}:{e.metin_burc_tr}{_deg(e.derece_metni)}"


def yonetici_metni(e: EvSatiri) -> str:
    """'yöneticiler' satırındaki bir evin öğesi, ör. '5:Uranüs@ev4/Satürn@ev4'."""
    return (f"{e.ev}:{e.yonetici_tr}@ev{e.yonetici_ev or '-'}"
            + (f"/{e.gelenek_yonetici_tr}@ev{e.gelenek_yonetici_ev or '-'}"
               if e.gelenek_yonetici_tr else ""))


def aci_sirasi(a: AciSatiri) -> tuple[float, str, str]:
    """'açılar' bölümünün sıralama anahtarı (orb, sonra adlar)."""
    return (round(a.orb, 2), a.cisim1, a.cisim2)


def aci_metni(a: AciSatiri) -> str:
    """'açılar' bölümündeki bir natal açının satırı."""
    faz = PHASE_TR.get(a.faz or "", "")
    return (f"{_t(a.cisim1).replace(' ', '')}-{_t(a.cisim2).replace(' ', '')} "
            f"{_ACI_KISA[a.tur]} {_num(a.orb, 2)}" + (f" {faz}" if faz else ""))


def kalip_metni(p: Kalip) -> str:
    """'kalıplar' satırındaki bir kalıbın öğesi."""
    return (f"{p.tur_tr}:{','.join(_t(n) for n in p.cisimler)}"
            + (f"(tepe {_t(p.tepe)})" if p.tepe else ""))


def transit_aci_metni(a: Aspect) -> str:
    """gunluk_metin 'açılar' bölümündeki bir transit→natal açının satırı."""
    faz = PHASE_TR.get(a.phase or "", "")
    return (f"t{_t(a.body1).replace(' ', '')}-n{_t(a.body2).replace(' ', '')} "
            f"{_ACI_KISA[a.type]} {_num(a.orb, 2)}" + (f" {faz}" if faz else ""))


def kart_metin(k: HaritaKarti) -> str:
    """LLM'e verilecek sıkı metin. Transit içermez (bkz. gunluk_metin).

    Sıra sabittir; aynı kart her zaman bayt bayt aynı metni verir (istem önbelleği için).
    Doğum tarihi/saati/yeri yazılmaz.
    """
    m = k.meta
    L = [
        f"harita {k.karakter_id}",
        f"cinsiyet {CINSIYET_TR[k.cinsiyet].lower()}",
        *([f"ad {k.ad}"] if k.ad else []),
        f"sistem tropikal {m.ev_sistemi.lower()} {'gündüz' if m.gunduz_haritasi else 'gece'}",
        "cisimler",
    ]
    L += [cisim_metni(c) for c in k.cisimler]
    L.append("evler")
    L.append(" ".join(ev_metni(e) for e in k.evler))
    L.append("yöneticiler")
    L.append(" ".join(yonetici_metni(e) for e in k.evler))
    L.append("açılar")
    L += [aci_metni(a) for a in sorted(k.acilar, key=aci_sirasi)]
    d = k.dagilim
    L.append("dağılım")
    L.append("element " + " ".join(f"{n.lower()}{len(v)}" for n, v in d.element.items()))
    L.append("nitelik " + " ".join(f"{n.lower()}{len(v)}" for n, v in d.nitelik.items()))
    hk = {"ust": "üst", "alt": "alt", "dogu": "doğu", "bati": "batı"}
    L.append("yarımküre " + " ".join(f"{hk[n]}{len(v)}" for n, v in d.yarim_kure.items()))
    L.append("çeyrek " + " ".join(f"{n}:{len(v)}" for n, v in d.ceyrek.items()))
    L.append(f"ayfazı {k.ay_fazi.evre} {_num(k.ay_fazi.aci, 0)}")
    if k.harita_sekli:
        L.append(f"şekil {k.harita_sekli}")
    if k.stellium:
        L.append("stellium " + "; ".join(f"{s.yer}:{','.join(_t(n) for n in s.cisimler)}"
                                         for s in k.stellium))
    if k.kaliplar:
        L.append("kalıplar " + "; ".join(kalip_metni(p) for p in k.kaliplar))
    if k.karsilikli_kabul:
        L.append("kabul " + " ".join(f"{_t(r.cisim1)}-{_t(r.cisim2)}"
                                     for r in k.karsilikli_kabul))
    return "\n".join(L) + "\n"


def gunluk_acilar(k: HaritaKarti, gun: dt.date, tz: str,
                  saat: dt.time | None = None) -> tuple[str, list[PlanetPosition], list[Aspect]]:
    """gunluk_metin'in hesabı: (başlık satırı, transit gezegenler, açılar orb sırasıyla).

    Diyalog tetiği (diyalog.tetik) transit açılarını buradan alır; satırlar transit_aci_metni ile.
    """
    saat = saat or DEFAULT_TRANSIT_TIME
    jd = julian_day_ut(local_to_utc(gun, saat, tz, fold=0))
    natal = [
        PlanetPosition(name=c.ad, name_tr=c.ad_tr, longitude=c.boylam, latitude=c.enlem,
                       sign=c.burc, sign_tr=c.burc_tr, degree_in_sign=c.burc_derecesi,
                       speed=c.hiz, retrograde=c.retro, house=c.ev)
        for c in k.cisimler if c.ad in (*CORE, "TrueNode")
    ]
    gezegenler = calc_planets(jd)
    asps = []
    for tp in gezegenler:
        orbs = TRANSIT_MOON_ORBS if tp.name == "Moon" else TRANSIT_ORBS
        for np_ in natal:
            a = find_aspect(tp, np_, orbs, speed2_override=0.0)
            if a:
                asps.append(a)
    asps.sort(key=lambda a: (round(a.orb, 2), a.body1, a.body2))
    return f"gün {gun.isoformat()} {saat.strftime('%H:%M')} {tz}", gezegenler, asps


def gunluk_metin(k: HaritaKarti, gun: dt.date, tz: str,
                 saat: dt.time | None = None) -> str:
    """Günün değişen kısmı: transit gezegenlerin karttaki natal noktalara açıları.

    Yalnız kart verisi kullanılır (doğum verisi gerekmez). tz zorunludur (IANA adı; sessiz
    UTC varsayımı günü kaydırabilirdi); saat varsayılanı yerel 12:00.
    Natal noktalar: harita.transit ile aynı küme (on gezegen + gerçek düğüm), sabit (hız 0).
    """
    baslik, gezegenler, asps = gunluk_acilar(k, gun, tz, saat)
    cusps = [e.boylam for e in k.evler]
    L = [baslik, "transit"]
    for tp in gezegenler:
        im, dm, _, _ = bicim(tp.longitude)
        L.append(f"{_t(tp.name).replace(' ', '')} {SIGNS_TR[im]} {_deg(dm)}"
                 f" ev{house_of(tp.longitude, cusps)}" + (" R" if tp.retrograde else ""))
    L.append("açılar")
    L += [transit_aci_metni(a) for a in asps]
    return "\n".join(L) + "\n"
