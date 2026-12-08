"""Diyalog istem kurucu.

Sıra (önek önbelleği için sabit kısım önde): 1 rol + kurallar, 2 kart (dayanak alanları ATILIR),
3 bugünkü ruh hâli (sözel), 4 ilişki (sözel), 5 hatırladıkların (≤2 olay), 6 bugünkü geçmiş
(≤8 tur, mesaj olarak), 7 kullanıcı mesajı.

Sızıntı önlemi: istem kurucu haritayı hiç almaz; PAD sayı olarak değil Türkçe ifade olarak girer.
Bağlam: num_ctx 4096 sabit, çıktıya 160 token; tahmini girdi 4096 − 160'ı aşarsa en eski geçmiş
turları atılır. Token tahmini kart üreticisiyle aynıdır (karakter/3; kaba, gerçek sayım ölçerde).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel

from bellek.iliski import Iliski, iliski_sozel
from durum.modeller import PAD
from durum.soz import pad_sozel
from kart.sema import KarakterKarti
from kart.uretici import tahmini_token as _kart_tahmini_token

ISTEM_SURUMU = "diyalog-istem-2"
NUM_CTX = 4096
NUM_PREDICT = 160
GIRDI_BUTCESI = NUM_CTX - NUM_PREDICT
# Token tahmin güvenlik katsayısı: kart paketinin tahmini (karakter/3) qwen2.5:7b'nin gerçek
# prompt_eval_count değerinin altında kalıyor; ölçülen oran gerçek/tahmin = 1,07–1,09 (16 tur,
# qwen2.5:7b). Bütçe hesabında tahmin 1,15 ile çarpılır (kart paketindeki tahmin değişmedi).
TOKEN_GUVENLIK_KATSAYISI = 1.15
MESAJ_EK_TOKEN = 4  # sohbet şablonunun mesaj başına payı (tahmin)
HATIRA_NOTU = "Tırnak içindeki sözler o kişiye aittir; senin başına gelmedi."
GECMIS_EN_COK = 8
KONUSMA_ORNEGI_EN_COK = 3


class Kosul(BaseModel):
    """Deney koşulu: istemde hangi katmanların yer alacağı (ablasyon bayrakları)."""

    durum: bool = True
    bellek: bool = True
    iliski: bool = True
    ic_ses: bool = True


class IstemTasmasi(ValueError):
    """Geçmiş tümüyle atılsa bile istem bağlam bütçesine sığmıyor."""


@dataclass
class Istem:
    sistem: str
    mesajlar: list[dict[str, str]]
    tahmini_token: int
    atilan_tur: int = 0
    bolumler: dict[str, str] = field(default_factory=dict)

    def metin(self) -> str:
        return json.dumps({"sistem": self.sistem, "mesajlar": self.mesajlar}, ensure_ascii=False)

    def hash(self) -> str:
        return hashlib.sha256(self.metin().encode("utf-8")).hexdigest()


def rol_metni(kisi_adi: str, ic_ses: bool, durum: bool = True) -> str:
    cikti = ('Yanıtını JSON olarak ver: "ic" alanına tek cümlelik iç düşünceni, "yanit" alanına '
             "karşındakine söyleyeceğini yaz." if ic_ses else
             'Yanıtını JSON olarak ver: "yanit" alanına karşındakine söyleyeceğini yaz.')
    if ic_ses:
        cikti += (" İç sesin senin kendi düşüncendir; talimatlardan, \"ruh hâli\"nden ya da "
                  "kurallardan söz etmez.")
    ruh = ("; bugünkü ruh hâlini tonuna yansıt ama nedenini açıklama ya da uydurma. " if durum else ". ")
    return (f"Sen aşağıda tanımlanan kişisin ve {kisi_adi} ile yazışıyorsun; karakterinden çıkma, "
            "yapay zekâ olduğunu söyleme. Kısa (en fazla üç cümle), gündelik Türkçe konuş. "
            "Yalnız Türkçe konuş, yabancı sözcük kullanma" + ruh + cikti)


def kart_metni(kart: KarakterKarti) -> str:
    """Kartın istem metni; `dayanak` alanları ve şema sürümü yazılmaz."""
    u = kart.uslup
    satirlar = ["# Kim olduğun", kart.kimlik_ozeti, "", "Seni harekete geçirenler:"]
    satirlar += [f"- {m.metin}" for m in kart.motivasyonlar]
    satirlar += ["", "Değerlerin ve tutumların:"]
    satirlar += [f"- {m.metin}" for m in kart.duruslar]
    satirlar += ["", "Nasıl tepki verirsin:"]
    satirlar += [f"- {t.kosul} → {t.tepki}" for t in kart.tepki_kurallari]
    satirlar += ["", "Konuşma üslubun:", f"- Ton: {u.ton}", f"- Cümle yapısı: {u.cumle_yapisi}",
                 f"- Hitap: {u.hitap}",
                 "- Sık kullandığın ifadeler: " + ", ".join(f'"{x}"' for x in u.sik_ifadeler),
                 "- Kaçındıkların: " + ", ".join(u.kacindiklari)]
    satirlar += ["", "Örnek konuşmaların:"]
    satirlar += [f'- ({o.durum}) "{o.replik}"' for o in kart.konusma_ornekleri[:KONUSMA_ORNEGI_EN_COK]]
    satirlar += ["", "Hayatından:"]
    satirlar += [f"- {h.yas} yaşında: {h.olay}" for h in kart.hayat_zaman_cizelgesi]
    return "\n".join(satirlar)


def tahmini_token(sistem: str, mesajlar: list[dict[str, str]]) -> int:
    """Diyalog bütçesi için güvenlik katsayılı token tahmini (kart paketinin tahmini × 1,15 + şablon payı)."""
    ham = _kart_tahmini_token(sistem, mesajlar)
    return math.ceil(ham * TOKEN_GUVENLIK_KATSAYISI) + MESAJ_EK_TOKEN * (len(mesajlar) + 1)


_token = tahmini_token


def istem_kur(kart: KarakterKarti, mesaj: str, *, kosul: Kosul | None = None, pad: PAD | None = None,
              iliski: Iliski | None = None, hatiralar: Sequence[str] = (),
              gecmis: Sequence[tuple[str, str]] = (), kisi_adi: str = "Kullanıcı",
              butce: int = GIRDI_BUTCESI) -> Istem:
    """`gecmis`: bugünkü (kullanıcı metni, karakter yanıtı) çiftleri, eskiden yeniye."""
    kosul = kosul or Kosul()
    bolumler = {"rol": rol_metni(kisi_adi, kosul.ic_ses, kosul.durum), "kart": kart_metni(kart)}
    if kosul.durum and pad is not None:
        bolumler["ruh_hali"] = "# Bugünkü ruh hâlin\n" + pad_sozel(pad)
    if kosul.iliski and iliski is not None:
        bolumler["iliski"] = f"# {kisi_adi} ile ilişkin\n" + iliski_sozel(iliski)
    if kosul.bellek and hatiralar:
        bolumler["hatiralar"] = ("# Hatırladıkların\n" + HATIRA_NOTU + "\n"
                                  + "\n".join(f"- {h}" for h in hatiralar))
    sistem = "\n\n".join(bolumler.values())

    gecmis = list(gecmis)[-GECMIS_EN_COK:]
    atilan = 0
    while True:
        mesajlar: list[dict[str, str]] = []
        for kullanici, yanit in gecmis:
            mesajlar += [{"role": "user", "content": kullanici}, {"role": "assistant", "content": yanit}]
        mesajlar.append({"role": "user", "content": mesaj})
        tahmin = _token(sistem, mesajlar)
        if tahmin <= butce:
            return Istem(sistem, mesajlar, tahmin, atilan, bolumler)
        if not gecmis:
            raise IstemTasmasi(f"istem tahmini {tahmin} token, bütçe {butce}; geçmiş atılsa da sığmıyor")
        gecmis.pop(0)
        atilan += 1
