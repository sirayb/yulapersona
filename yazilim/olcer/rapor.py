"""Rapor, bütçe ve tahmin hesapları (metin çıktı)."""

from __future__ import annotations

import json
import math
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .claude_code import AMAC as CC_AMAC
from .fiyat import SIFIR, TOKEN_TURLERI, Maliyet, maliyet_hesapla

AYAR_DOSYASI = Path(__file__).with_name("ayarlar.json")
AYARLAR_YEREL_DOSYASI = Path(__file__).resolve().parents[1] / "veri" / "ayarlar_yerel.json"
# Claude Code bölümünde kullanılmasa da her zaman gösterilen modeller
CC_ANA_MODELLER = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2")


# --- ayarlar -----------------------------------------------------------------

def ayarlari_yukle(yol: Path | str | None = None) -> dict:
    with open(AYAR_DOSYASI if yol is None else yol, encoding="utf-8") as f:
        ayar = json.load(f)
    if yol is None:
        if AYARLAR_YEREL_DOSYASI.exists():
            with open(AYARLAR_YEREL_DOSYASI, encoding="utf-8") as f:
                ayar.update(json.load(f))
        ortam_kuru = os.environ.get("OLCER_USD_TRY")
        if ortam_kuru is not None:
            ayar["USD_TRY"] = float(ortam_kuru.replace(",", "."))
    if ayar.get("USD_TRY") is not None:
        ayar["USD_TRY"] = float(ayar["USD_TRY"])
        if not math.isfinite(ayar["USD_TRY"]) or ayar["USD_TRY"] <= 0:
            raise ValueError("kur pozitif ve sonlu olmalı")
    return ayar


def kur_ayarla(deger: float | None, yol: Path | str | None = None) -> dict:
    """Elle kur geçersiz kılma (None = kaldır, TCMB kullanılır)."""
    yol = Path(yol or AYARLAR_YEREL_DOSYASI)
    ayar = {}
    if yol.exists():
        with open(yol, encoding="utf-8") as f:
            ayar = json.load(f)
    if deger is not None and (not math.isfinite(deger) or deger <= 0):
        raise ValueError("kur pozitif olmalı")
    ayar["USD_TRY"] = deger
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(ayar, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ayarlari_yukle() if yol == AYARLAR_YEREL_DOSYASI else ayar


# --- toplama -----------------------------------------------------------------

def _get(s, ad, varsayilan=0):
    try:
        return s[ad]
    except (KeyError, IndexError):
        return varsayilan


@dataclass
class Toplam:
    cagri: int = 0
    hata: int = 0
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    ttl_varsayim: int = 0
    web_arama: int = 0
    maliyet: Maliyet = field(default_factory=lambda: SIFIR)
    eksik_cagri: int = 0

    def ekle(self, s, m: Maliyet) -> None:
        cw = s["cache_write_tokens"]
        cw1h = min(_get(s, "cache_write_1h_tokens"), cw)
        self.cagri += 1
        self.hata += 0 if s["basari"] else 1
        self.input += s["input_tokens"]
        self.output += s["output_tokens"]
        self.cache_read += s["cache_read_tokens"]
        self.cache_write_5m += cw - cw1h
        self.cache_write_1h += cw1h
        self.ttl_varsayim += _get(s, "cache_ttl_varsayim")
        self.web_arama += _get(s, "web_arama")
        self.maliyet = self.maliyet + m
        self.eksik_cagri += 1 if m.eksik else 0


def satir_maliyeti(tablo: dict, s) -> Maliyet:
    return maliyet_hesapla(
        tablo,
        s["saglayici"],
        s["model"],
        s["input_tokens"],
        s["output_tokens"],
        s["cache_read_tokens"],
        s["cache_write_tokens"],
        _get(s, "cache_write_1h_tokens"),
        _get(s, "web_arama"),
    )


def grupla(satirlar: Iterable, tablo: dict, anahtar: Callable) -> dict[str, Toplam]:
    gruplar: dict[str, Toplam] = defaultdict(Toplam)
    for s in satirlar:
        gruplar[anahtar(s)].ekle(s, satir_maliyeti(tablo, s))
    return dict(sorted(gruplar.items()))


def gun(s) -> str:
    return (s["zaman_utc"] or "")[:10]


def ay(s) -> str:
    return (s["zaman_utc"] or "")[:7]


def api_esdegeri_mi(s) -> bool:
    return s["amac"] == CC_AMAC


def alt_ajan_mi(s) -> bool:
    try:
        ek = json.loads(_get(s, "ek", None) or "{}")
    except json.JSONDecodeError:
        return False
    return "subagents" in (ek.get("dosya") or "").replace("\\", "/").split("/")


# --- bütçe -------------------------------------------------------------------

@dataclass
class ButceSatiri:
    ay: str
    usd: float
    eksik: bool
    tl: float | None
    oran: float | None  # tavana oran (0..)
    uyari: bool


def _aylik_tavan(ayar: dict) -> float:
    tavan = float(ayar["aylik_tavan_TL"])
    if tavan <= 0:
        raise ValueError("Aylık tavan TL değeri pozitif olmalı.")
    return tavan


def butce(
    satirlar: Iterable, tablo: dict, ayar: dict, *, dahil: Callable = lambda s: True
) -> list[ButceSatiri]:
    """Ay bazında harcama ve aylık tavana oran. Kur yoksa TL/oran None, uyarı verilemez."""
    kur = ayar.get("USD_TRY")
    tavan = _aylik_tavan(ayar)
    esik = float(ayar.get("uyari_orani", 0.8))
    sonuc = []
    for a, t in grupla([s for s in satirlar if dahil(s)], tablo, ay).items():
        tl = t.maliyet.usd * kur if kur else None
        oran = tl / tavan if tl is not None else None
        sonuc.append(ButceSatiri(a, t.maliyet.usd, t.maliyet.eksik, tl, oran, oran is not None and oran >= esik))
    return sonuc


# --- biçimleme ---------------------------------------------------------------

def _usd(m: Maliyet) -> str:
    return (">=" if m.eksik else "") + f"{m.usd:,.4f}"


def _tl(usd: float, eksik: bool, kur: float | None) -> str:
    if not kur:
        return "kur yok"
    return (">=" if eksik else "") + f"{usd * kur:,.2f}"


def _durum(t: Toplam) -> str:
    parca = []
    if t.maliyet.eksik:
        parca.append(f"EKSIK ({t.eksik_cagri} çağrı; fiyatı yok: {','.join(t.maliyet.eksik_turler)})")
    if t.ttl_varsayim:
        parca.append(f"TTL varsayımı: {t.ttl_varsayim} çağrıda tümü 5dk")
    return "; ".join(parca) or "tam"


def metin_tablo(basliklar: list[str], satirlar: list[list[str]]) -> str:
    genislik = [len(b) for b in basliklar]
    for r in satirlar:
        for i, h in enumerate(r):
            genislik[i] = max(genislik[i], len(h))

    def bicim(r):
        return "  ".join(h.rjust(genislik[i]) if i else h.ljust(genislik[i]) for i, h in enumerate(r))

    return "\n".join([bicim(basliklar), bicim(["-" * g for g in genislik])] + [bicim(r) for r in satirlar])


_TOKEN_BASLIK = ["girdi", "çıktı", "cache_okuma", "cache_yazma_5dk", "cache_yazma_1sa"]


def _tokenler(t: Toplam) -> list[str]:
    return [f"{t.input:,}", f"{t.output:,}", f"{t.cache_read:,}", f"{t.cache_write_5m:,}", f"{t.cache_write_1h:,}"]


def _kirilim(baslik: str, gruplar: dict[str, Toplam], kur) -> str:
    basliklar = [baslik, "çağrı", "hata", *_TOKEN_BASLIK, "web_arama", "USD", "TL", "durum"]
    satir = [[k, str(t.cagri), str(t.hata), *_tokenler(t), str(t.web_arama), _usd(t.maliyet),
              _tl(t.maliyet.usd, t.maliyet.eksik, kur), _durum(t)] for k, t in gruplar.items()]
    return metin_tablo(basliklar, satir)


def _kalem_tablosu(gruplar: dict[str, Toplam]) -> str:
    """Token türü başına USD."""
    basliklar = ["model", *(f"$ {t}" for t in TOKEN_TURLERI), "$ web_arama", "$ toplam"]
    satir = []
    for k, t in gruplar.items():
        kal = t.maliyet.kalemler
        satir.append([k, *(f"{kal.get(tur, 0.0):,.4f}" for tur in TOKEN_TURLERI),
                      f"{kal.get('web_arama', 0.0):,.4f}", _usd(t.maliyet)])
    return metin_tablo(basliklar, satir)


def claude_code_bolumu(satirlar: list, tablo: dict, kur) -> str:
    cc = [s for s in satirlar if api_esdegeri_mi(s)]
    gruplar = grupla(cc, tablo, lambda s: s["model"])
    for m in CC_ANA_MODELLER:
        gruplar.setdefault(m, Toplam())
    sirali = {m: gruplar[m] for m in CC_ANA_MODELLER}
    sirali.update({k: v for k, v in sorted(gruplar.items()) if k not in sirali})
    toplam = Toplam()
    for s in cc:
        toplam.ekle(s, satir_maliyeti(tablo, s))
    sirali_t = {**sirali, "TOPLAM": toplam}
    p = [
        "[1] CLAUDE CODE KULLANIMI — model bazında (ana oturum + alt ajanlar; API EŞDEĞERİ, abonelik kapsamında)",
        _kirilim("model", sirali_t, kur),
        "\nToken türü başına USD:",
        _kalem_tablosu(sirali_t),
        "\nAna oturum / alt ajan:",
        _kirilim("kaynak", grupla(cc, tablo, lambda s: "alt ajan" if alt_ajan_mi(s) else "ana oturum"), kur),
    ]
    return "\n".join(p)


def rapor_metni(
    satirlar: list,
    tablo: dict,
    ayar: dict,
    *,
    gunluk: bool = False,
    aylik: bool = False,
    kur_aciklama: str | None = None,
) -> str:
    kur = ayar.get("USD_TRY")
    tavan = _aylik_tavan(ayar)
    esik = float(ayar.get("uyari_orani", 0.8))
    carp = tablo.get("cache_carpanlari", {})
    p = [
        f"ÖLÇER RAPORU — {len(satirlar)} çağrı kaydı",
        f"Kur USD_TRY: {f'{kur:.4f}' if kur else 'kur yok'}"
        + (f" ({kur_aciklama})" if kur_aciklama else "")
        + f" | aylık tavan: {tavan:,.0f} TL | uyarı eşiği: %{esik * 100:.0f}",
        f"Fiyat: fiyatlar.json; önbellek yazma 5dk = {carp.get('cache_write_5m_carpan')} x input, "
        f"1sa = {carp.get('cache_write_1h_carpan')} x input (kaynak: {carp.get('kaynak', '?')}).",
        f"Web arama: ${tablo.get('web_arama', {}).get('usd', 0):.2f} / arama.",
        "Not: '>=' / EKSIK = fiyatı bilinmeyen token/arama türü var; tutar yalnızca bilinen kısımdır (alt sınır).",
    ]
    if not satirlar:
        p.append("\n(kayıt yok)")
        return "\n".join(p)

    p.append("")
    p.append(claude_code_bolumu(satirlar, tablo, kur))

    p.append("\n[2] Tüm kayıtlar — model kırılımı")
    p.append(_kirilim("model", grupla(satirlar, tablo, lambda s: s["model"]), kur))
    p.append("\n[3] Amaç kırılımı")
    p.append(_kirilim("amaç", grupla(
        satirlar, tablo,
        lambda s: s["amac"] + (" (API eşdeğeri)" if api_esdegeri_mi(s) else "")), kur))
    if gunluk:
        p.append("\n[Gün kırılımı (UTC)]")
        p.append(_kirilim("gün", grupla(satirlar, tablo, gun), kur))
    if aylik:
        p.append("\n[Ay kırılımı (UTC)]")
        p.append(_kirilim("ay", grupla(satirlar, tablo, ay), kur))

    p.append(f"\n[4] Aylık bütçe — tavan {tavan:,.0f} TL")
    uyarilar = []
    for etiket, dahil in (("gerçek harcama (API faturalı / yerel)", lambda s: not api_esdegeri_mi(s)),
                          ("Claude Code API eşdeğeri (bilgi; abonelik kapsamında)", api_esdegeri_mi)):
        satir = []
        for b in butce(satirlar, tablo, ayar, dahil=dahil):
            oran = f"%{b.oran * 100:.1f}" if b.oran is not None else "kur yok"
            if b.eksik and b.oran is not None:
                oran = ">=" + oran
            satir.append([b.ay, _usd(Maliyet(b.usd, b.eksik)), _tl(b.usd, b.eksik, kur), oran])
            if b.uyari:
                uyarilar.append(f"UYARI: {b.ay} {etiket}: tavanın {oran} kadarı kullanıldı (eşik %{esik * 100:.0f}).")
        p.append(f"{etiket}:")
        p.append(metin_tablo(["ay", "USD", "TL", "tavana oran"], satir) if satir else "(kayıt yok)")
    if not kur:
        p.append("Bütçe oranı hesaplanamadı: kur yok.")
    p.extend(uyarilar)
    return "\n".join(p)


# --- tahmin ------------------------------------------------------------------

def tahmin(
    tablo: dict,
    ayar: dict,
    *,
    model: str,
    tur: int,
    girdi: int,
    cikti: int,
    cache_okuma: int = 0,
    cache_yazma: int = 0,
    cache_yazma_1sa: int = 0,
    saglayici: str | None = None,
    ay_sayisi: int = 10,
) -> dict:
    """Tur başına aynı token profiliyle toplam maliyet tahmini (fiyat kademesi tur başına uygulanır).
    `cache_yazma` 5 dk, `cache_yazma_1sa` 1 saat önbellek yazmasıdır."""
    if ay_sayisi <= 0:
        raise ValueError("Ay sayısı pozitif olmalı.")
    if saglayici is None:
        saglayici = tablo.get("modeller", {}).get(model, {}).get("saglayici", "anthropic")
    tek = maliyet_hesapla(tablo, saglayici, model, girdi, cikti, cache_okuma,
                          cache_yazma + cache_yazma_1sa, cache_yazma_1sa)
    kur = ayar.get("USD_TRY")
    toplam_usd = tek.usd * tur
    toplam_tavan = _aylik_tavan(ayar) * ay_sayisi
    return {
        "model": model,
        "saglayici": saglayici,
        "tur": tur,
        "tur_basi_usd": tek.usd,
        "toplam_usd": toplam_usd,
        "eksik": tek.eksik,
        "eksik_turler": list(tek.eksik_turler),
        "toplam_tl": toplam_usd * kur if kur else None,
        "toplam_tavan_tl": toplam_tavan,
        "tavana_oran": (toplam_usd * kur / toplam_tavan) if kur else None,
    }


def tahmin_metni(t: dict, kur, kur_aciklama: str | None = None) -> str:
    on = ">=" if t["eksik"] else ""
    tl = f"{on}{t['toplam_tl']:,.2f} TL" if t["toplam_tl"] is not None else "kur yok"
    satirlar = [
        f"Tahmin: {t['model']} ({t['saglayici']}), {t['tur']:,} tur",
        f"  tur başı: {on}{t['tur_basi_usd']:.6f} USD",
        f"  toplam:   {on}{t['toplam_usd']:,.4f} USD",
        f"  toplam:   {tl}" + (f"  [kur {kur:.4f}: {kur_aciklama}]" if kur and kur_aciklama else ""),
        f"  toplam tavana oran ({t['toplam_tavan_tl']:,.0f} TL): "
        + (f"{on}%{t['tavana_oran'] * 100:.2f}" if t["tavana_oran"] is not None else "kur yok"),
    ]
    if t["eksik"]:
        satirlar.append(f"  EKSIK: fiyatı bilinmeyen token türü: {', '.join(t['eksik_turler'])}")
    return "\n".join(satirlar)
