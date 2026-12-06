"""Kart üreticisine (LLM) giden girdi: kodla türetilmiş harita özeti + meslek, cinsiyet, yaş.

Girdi izolasyonu (ara rapor): LLM yalnızca harita, meslek, cinsiyet ve yaşı görür. Harita ham
metin değil, `harita.NatalChart`'tan kodla türetilmiş yapılandırılmış özettir. Özette doğum
tarihi/saati, saat dilimi, enlem/boylam, yer adı, UTC zamanı, Julian günü, ondalıklı boylamlar ve
hızlar BULUNMAZ; burç içi derece tam sayıya indirilir, orb 1 ondalık.

Her öğenin kısa, kararlı bir kimliği vardır (``gezegen:Ay``, ``aci:Güneş-Ay-kare``, ``yukselen``,
``mc``); karttaki tepki kurallarının ``dayanak`` alanı bunlara atıf yapar.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict, Field

from harita.ephemeris import PLANETS, sign_of
from harita.models import NatalChart

YAS_UST_SINIR = 120

# İngilizce cisim adı -> kimlikte ve özette kullanılan kısa Türkçe ad.
CISIM_ADLARI: dict[str, str] = {en: tr for en, tr, _ in PLANETS}
CISIM_ADLARI["TrueNode"] = "Kuzey Ay Düğümü"  # "(gerçek)" eki kimlikte gereksiz uzunluk

ACI_TURLERI: dict[str, str] = {
    "conjunction": "kavuşum",
    "sextile": "altmışlık",
    "square": "kare",
    "trine": "üçgen",
    "opposition": "karşıt",
}


def _tam_derece(derece: float) -> int:
    """Burç içi derece → tam sayı. Aşağı yuvarlanır (29.7° → 29): yukarı yuvarlama 30 üretip
    burç sınırını aşabilirdi; astrolojide de derece tam kısmıyla anılır."""
    return min(29, max(0, math.floor(derece)))


class CisimOzeti(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kimlik: str = Field(description="ör. 'gezegen:Ay'")
    ad: str = Field(description="Türkçe cisim adı")
    burc: str = Field(description="Türkçe burç adı")
    derece: int = Field(ge=0, le=29, description="Burç içi tam derece")
    ev: int | None = Field(default=None, ge=1, le=12)
    retro: bool


class NoktaOzeti(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kimlik: str = Field(description="'yukselen' veya 'mc'")
    burc: str
    derece: int = Field(ge=0, le=29)


class AciOzeti(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kimlik: str = Field(description="ör. 'aci:Güneş-Ay-kare'")
    cisim1: str
    cisim2: str
    tur: str = Field(description="kavuşum / altmışlık / kare / üçgen / karşıt")
    orb: float = Field(ge=0.0, description="Derece, 1 ondalık")


class HaritaOzeti(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ev_sistemi: str
    cisimler: list[CisimOzeti]
    yukselen: NoktaOzeti
    mc: NoktaOzeti = Field(description="Tepe noktası (MC)")
    acilar: list[AciOzeti]

    def kimlikler(self) -> set[str]:
        """Tepki kurallarının dayanak olarak gösterebileceği tüm öğe kimlikleri."""
        k = {c.kimlik for c in self.cisimler} | {a.kimlik for a in self.acilar}
        return k | {self.yukselen.kimlik, self.mc.kimlik}


class KartGirdisi(BaseModel):
    """LLM'in kart üretirken gördüğü tek şey."""

    model_config = ConfigDict(extra="forbid")
    harita: HaritaOzeti
    meslek: str = Field(min_length=1, max_length=100)
    cinsiyet: str | None = Field(default=None, max_length=40,
                                 description="Opsiyonel; cinsiyetsiz kontrol koşulunda None")
    yas: int = Field(ge=0, le=YAS_UST_SINIR)


def _nokta(kimlik: str, boylam: float) -> NoktaOzeti:
    _, burc, derece = sign_of(boylam)
    return NoktaOzeti(kimlik=kimlik, burc=burc, derece=_tam_derece(derece))


def harita_ozeti(chart: NatalChart) -> HaritaOzeti:
    """NatalChart → HaritaOzeti (yalnız burç, tam derece, ev, retro, açı türü, 1 ondalık orb)."""
    cisimler = [
        CisimOzeti(
            kimlik=f"gezegen:{CISIM_ADLARI[p.name]}",
            ad=CISIM_ADLARI[p.name],
            burc=p.sign_tr,
            derece=_tam_derece(p.degree_in_sign),
            ev=p.house,
            retro=p.retrograde,
        )
        for p in chart.planets
    ]
    acilar = []
    for a in chart.aspects:
        c1, c2, tur = CISIM_ADLARI[a.body1], CISIM_ADLARI[a.body2], ACI_TURLERI[a.type]
        acilar.append(AciOzeti(kimlik=f"aci:{c1}-{c2}-{tur}", cisim1=c1, cisim2=c2, tur=tur,
                               orb=round(a.orb, 1)))
    return HaritaOzeti(
        ev_sistemi=chart.houses.system,
        cisimler=cisimler,
        yukselen=_nokta("yukselen", chart.houses.ascendant),
        mc=_nokta("mc", chart.houses.midheaven),
        acilar=acilar,
    )


def kart_girdisi(chart: NatalChart, meslek: str, yas: int, cinsiyet: str | None = None) -> KartGirdisi:
    return KartGirdisi(harita=harita_ozeti(chart), meslek=meslek, cinsiyet=cinsiyet, yas=yas)
