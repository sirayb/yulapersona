"""Olay belleği: olay sınırı, kodla özet, anahtar sözcük ve önem (LLM'siz, vektörsüz)."""

from __future__ import annotations

import datetime as dt
import re

from pydantic import BaseModel, Field

from durum.modeller import Uyaran, Vektor, kirp, norm
from kart.sema import tr_kucuk

# Olay sınırı: ‖ΔPAD_anlık‖₂ ≥ OLAY_ESIGI veya uyaran ≠ nötr.
OLAY_ESIGI = 0.25
# Önem = clip(0,5·‖ΔPAD‖/ONEM_OLCEK + 0,5·g)
ONEM_OLCEK = 0.6
UYARAN_AGIRLIGI: dict[str, float] = {
    "kriz": 1.0, "elestiri": 0.7, "ovgu": 0.6, "gormezden_gelinme": 0.5, "notr": 0.0,
}
UYARAN_FIILI: dict[str, str] = {
    "notr": "seninle konuştu",
    "ovgu": "seni övdü",
    "elestiri": "seni eleştirdi",
    "kriz": "sana kendi durumunu anlattı",
    "gormezden_gelinme": "seni görmezden geldi",
}
SOZ_SINIRI = 80
KOK_UZUNLUGU = 5

# Kısa durak sözcükleri listesi (tasarım kararı; anahtar çıkarımında atılır).
DURAK = frozenset("""
acaba ama ancak artık aslında az bana bazen belki ben beni benim bile bir biraz birkaç biz bize
bizi bu buna bunu bunun burada çok çünkü da daha de değil diye en gibi hem hep hepsi her hiç
için ile ise kadar ki kim mı mi mu mü nasıl ne neden nerede niye o olan olarak ona onu onun
sadece sana sen seni senin siz size sizi şey şu şuna şunu tabii ve veya ya yani yok zaten evet
hayır tamam şimdi sonra önce bugün dün yarın var
""".split())

_SOZCUK = re.compile(r"[a-zçğıöşüâîû]+")


class Olay(BaseModel):
    id: int | None = None
    karakter_id: str
    kisi_id: str
    deney_id: str = ""
    gun: dt.date
    tur_sira: int = Field(ge=1)
    ozet: str
    anahtarlar: list[str]
    uyaran: Uyaran
    onem: float = Field(ge=0.0, le=1.0)
    dpad: Vektor


def olay_mi(dpad: Vektor, uyaran: str) -> bool:
    return norm(dpad) >= OLAY_ESIGI or uyaran != "notr"


def onem(dpad: Vektor, uyaran: str) -> float:
    return kirp(0.5 * norm(dpad) / ONEM_OLCEK + 0.5 * UYARAN_AGIRLIGI[uyaran], 0.0, 1.0)


def anahtarlar(metin: str) -> list[str]:
    """Durak sözcükleri atılmış, 5 harf önek kökleri (sıralı, tekil). 3 harften kısa sözcük atılır."""
    kokler = {s[:KOK_UZUNLUGU] for s in _SOZCUK.findall(tr_kucuk(metin))
              if len(s) >= 3 and s not in DURAK}
    return sorted(kokler)


def ozet(gun: dt.date, kisi_adi: str, uyaran: str, metin: str, etiket: str) -> str:
    """'{gün}: {kişi} {fiil} — {kişi}: "{söz ilk 80 kr}". Sen kendini {etiket} hissettin.'

    Sözün sahibi tırnaktan önce açıkça yazılır: model, kişinin kendi durumunu anlatan sözünü
    (örn. "Annem hastaneye kaldırıldı") kendi başına gelmiş sanmasın (duman testi bulgusu).
    """
    soz = " ".join(metin.split())[:SOZ_SINIRI]
    return (f'{gun.isoformat()}: {kisi_adi} {UYARAN_FIILI[uyaran]} — {kisi_adi}: "{soz}". '
            f"Sen kendini {etiket} hissettin.")
