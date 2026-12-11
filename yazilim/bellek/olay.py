"""Olay belleği: olay sınırı, kodla özet, anahtar sözcük ve önem (LLM'siz, vektörsüz)."""

from __future__ import annotations

import datetime as dt
import re

from pydantic import BaseModel, Field

from durum.modeller import Uyaran, Vektor, kirp, norm
from kart.sema import tr_kucuk

from .turkce import ilgi

# Olay sınırı: ‖ΔPAD_anlık‖₂ ≥ OLAY_ESIGI veya uyaran ≠ nötr.
OLAY_ESIGI = 0.25
# Önem = clip(0,5·‖ΔPAD‖/ONEM_OLCEK + 0,5·g)
ONEM_OLCEK = 0.6
UYARAN_AGIRLIGI: dict[str, float] = {
    "kriz": 1.0, "elestiri": 0.7, "ovgu": 0.6, "gormezden_gelinme": 0.5, "notr": 0.0,
}
# Özette konuşan ve hedef açık yazılır (duman 3: model "fikrin saçma" eleştirisini kendisi yapmış
# sandı). Kriz: olay konuşanın başından geçti, karakterin değil.
UYARAN_NITELIGI: dict[str, str] = {
    "notr": "sohbet",
    "ovgu": "övgü, sana yönelik",
    "elestiri": "eleştiri, sana yönelik",
    "kriz": "{kisi_ilgi} kendi derdi; senin başına gelmedi",
    "gormezden_gelinme": "seni görmezden geldi, sana yönelik",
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


def sozcukler(metin: str) -> list[str]:
    """Türkçe küçük harfe çevrilmiş sözcükler, metindeki sırayla (anahtarlar ve diyalog.tetik)."""
    return _SOZCUK.findall(tr_kucuk(metin))


_HARFLER = re.compile(r"[A-Za-zÇĞİÖŞÜÂÎÛçğıöşüâîû]+")
_KESME = ("'", "’")
_CUMLE_SONU = ".!?…:"


def sozcukler_ozel(metin: str) -> list[tuple[str, bool]]:
    """(Türkçe küçük harfli sözcük, özel ad mı) çiftleri, metindeki sırayla (diyalog.tetik).

    Özel ad sayılır: ardından kesme işareti gelen sözcük ("Ağrı'ya", "Ayşe'nin") ya da cümle
    başında olmayan, büyük harfle başlayan (tamamı büyük olmayan) sözcük ("dün Ağrı çok soğuktu").
    Kaba sezgidir: cümle başındaki özel ad ("Ağrı çok soğuk") ayırt edilemez; kesmeli yazılmış
    cins ad ("annem'in") özel ad sayılır.
    """
    out = []
    for m in _HARFLER.finditer(metin):
        w = m.group(0)
        once = metin[:m.start()]
        kirpik = once.rstrip()
        cumle_basi = (not kirpik or kirpik[-1] in _CUMLE_SONU or "\n" in once[len(kirpik):])
        buyuk = w[0].isupper() and not w.isupper()
        ozel = metin[m.end():m.end() + 1] in _KESME or (buyuk and not cumle_basi)
        out.append((tr_kucuk(w), ozel))
    return out


def anahtarlar(metin: str) -> list[str]:
    """Durak sözcükleri atılmış, 5 harf önek kökleri (sıralı, tekil). 3 harften kısa sözcük atılır."""
    kokler = {s[:KOK_UZUNLUGU] for s in sozcukler(metin)
              if len(s) >= 3 and s not in DURAK}
    return sorted(kokler)


def alinti_temizle(metin: str) -> str:
    """Alıntıyı çerçeveden kaçamayacak hâle getirir (istem enjeksiyonu): satır sonları ve
    boşluklar tek boşluk; " → ', « » → ‹ ›."""
    tek = " ".join(metin.split())
    return tek.replace('"', "'").replace("«", "‹").replace("»", "›")


def ozet(gun: dt.date, kisi_adi: str, uyaran: str, metin: str, etiket: str) -> str:
    """'{gün}: {kişi} sana «{söz ilk 80 kr}» dedi ({nitelik}). Sen kendini {etiket} hissettin.'

    Konuşan (kişi) ve hedef (sen) açıkça yazılır: model, kişinin sözünü kendisi söylemiş ya da
    kişinin kendi durumunu (örn. "Annem hastaneye kaldırıldı") kendi başına gelmiş sanmasın
    (duman testi bulguları).
    """
    soz = alinti_temizle(metin)[:SOZ_SINIRI]
    nitelik = UYARAN_NITELIGI[uyaran].format(kisi_ilgi=ilgi(kisi_adi))
    return (f"{gun.isoformat()}: {kisi_adi} sana «{soz}» dedi ({nitelik}). "
            f"Sen kendini {etiket} hissettin.")
