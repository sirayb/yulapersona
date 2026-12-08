"""HaritaKarti veri modeli (Pydantic v2).

Gizlilik: doğum tarihi/saati/yeri karta varsayılan olarak YAZILMAZ (``dogum`` = None).
UTC zamanı ve Jülyen günü de (doğumu geri verir) kartta tutulmaz. ANCAK kartın konumları doğum
anını dolaylı olarak açığa çıkarır: gezegenler → tarih, Ay → saat (±2 dk), ASC/MC/evler → yer.
Gerçek bir kişinin kartı kişisel veri sayılır ve paylaşılmaz.
"""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from harita.models import BirthData

KART_SURUMU = "1"
Cinsiyet = Literal["kadin", "erkek", "diger"]
CINSIYET_TR = {"kadin": "Kadın", "erkek": "Erkek", "diger": "Diğer"}


OnurTuru = Literal["domicile", "exaltation", "detriment", "fall"]


class Onur(BaseModel):
    """Bir gezegen aynı burçta birden çok onur/zayıflık taşıyabilir
    (ör. Merkür Balık: zarar + düşüş; Merkür Başak: yönetici + yücelme)."""

    durumlar: list[OnurTuru] = Field(default_factory=list)
    durumlar_tr: list[str] = Field(default_factory=list)


def _tek_satir(v: str | None) -> str | None:
    """Ad/kimlik alanlarında satır sonu ve kontrol karakteri yasak (HTML/MD/txt bütünlüğü)."""
    if v is not None and any(ord(ch) < 32 or 0x7F <= ord(ch) <= 0x9F for ch in v):
        raise ValueError("satır sonu ya da kontrol karakteri içeremez")
    return v


class CisimSatiri(BaseModel):
    ad: str = Field(description="İngilizce kimlik, ör. 'Sun'")
    ad_tr: str
    sembol: str
    boylam: float = Field(ge=0.0, lt=360.0, description="Mutlak tropikal boylam")
    burc: str
    burc_tr: str
    burc_sembol: str
    burc_derecesi: float = Field(ge=0.0, lt=30.0)
    metin_burc_tr: str = Field(
        description="Gösterim burcu: dakikaya yuvarlanmış boylamın burcu (sınırda burc'tan farklı)"
    )
    metin_burc_sembol: str
    derece_metni: str = Field(description="En yakın dakikaya yuvarlanmış, ör. 27°18′")
    derece_saniye: str = Field(description="Saniyeye yuvarlanmış, burç sembollü, ör. ♌ 27°18′05″")
    ev: int | None = Field(default=None, ge=1, le=12)
    retro: bool
    duragan: bool = Field(description="Durağan (S): |hız| < %10 × ortalama |hız|")
    hiz: float = Field(description="°/gün; türetilmiş noktalarda 0")
    enlem: float = Field(description="Ekliptik enlem")
    deklinasyon: float
    sinir_disi: bool = Field(description="|deklinasyon| > ekliptik eğikliği (OOB)")
    dekan: int = Field(ge=1, le=3)
    dekan_burc_tr: str = Field(description="Üçlü (element) yöntemiyle dekan burcu")
    onur: Onur = Field(default_factory=Onur)


class EvSatiri(BaseModel):
    ev: int = Field(ge=1, le=12)
    boylam: float
    burc: str
    burc_tr: str
    burc_sembol: str
    metin_burc_tr: str
    metin_burc_sembol: str
    derece_metni: str
    derece_saniye: str
    yonetici: str = Field(description="Modern yönetici (İngilizce kimlik)")
    yonetici_tr: str
    yonetici_ev: int | None = Field(description="Yöneticinin bulunduğu ev")
    gelenek_yonetici: str | None = Field(default=None, description="Geleneksel eş yönetici")
    gelenek_yonetici_tr: str | None = None
    gelenek_yonetici_ev: int | None = None


class AciSatiri(BaseModel):
    cisim1: str
    cisim2: str
    tur: str
    tur_tr: str
    tam_aci: float
    gercek_aci: float
    orb: float
    faz: str | None = None


class KarsilikliKabul(BaseModel):
    cisim1: str
    cisim2: str


class Kalip(BaseModel):
    tur: Literal["t_kare", "buyuk_ucgen", "yod", "buyuk_kare"]
    tur_tr: str
    cisimler: list[str]
    tepe: str | None = Field(default=None, description="T-kare / yod tepe gezegeni")


class Stellium(BaseModel):
    tur: Literal["burc", "ev"]
    yer: str
    cisimler: list[str]


class AyFazi(BaseModel):
    aci: float = Field(description="(Ay − Güneş) mod 360")
    evre: str
    aydinlanma: float = Field(ge=0.0, le=1.0)


class Dagilim(BaseModel):
    element: dict[str, list[str]]
    nitelik: dict[str, list[str]]
    yarim_kure: dict[str, list[str]] = Field(description="ust/alt/dogu/bati")
    ceyrek: dict[str, list[str]] = Field(description="I–IV")


class TransitAci(BaseModel):
    transit: str
    natal: str
    tur: str
    tur_tr: str
    orb: float
    faz: str | None = None


class TransitPaneli(BaseModel):
    gun: dt.date
    yerel_saat: str
    cisimler: list[CisimSatiri]
    acilar: list[TransitAci]


class HesapMeta(BaseModel):
    efemeris: str
    asteroit_dosyasi: str | None
    zodyak: str = "tropikal"
    ev_sistemi: str
    ev_sistemi_yedek: bool
    orblar: dict[str, float]
    gunduz_haritasi: bool
    gunes_yukseltisi: float = Field(description="Güneş'in gerçek yükseltisi (°); > 0 gündüz")
    kart_surumu: str = KART_SURUMU
    uyarilar: list[str] = Field(default_factory=list)


class HaritaKarti(BaseModel):
    karakter_id: str = Field(min_length=1)
    ad: str | None = Field(default=None, description="Görünen ad (ör. Şiray); isteğe bağlı")

    @field_validator("karakter_id", "ad")
    @classmethod
    def _tek_satir_alan(cls, v: str | None) -> str | None:
        return _tek_satir(v)

    cinsiyet: Cinsiyet
    dogum: BirthData | None = Field(
        default=None, description="İsteğe bağlı; varsayılan olarak yazılmaz (gizlilik)"
    )
    meta: HesapMeta
    cisimler: list[CisimSatiri]
    evler: list[EvSatiri] = Field(min_length=12, max_length=12)
    acilar: list[AciSatiri]
    karsilikli_kabul: list[KarsilikliKabul]
    dagilim: Dagilim
    stellium: list[Stellium]
    kaliplar: list[Kalip]
    ay_fazi: AyFazi
    harita_sekli: str | None = None
    transit: TransitPaneli | None = None
