"""Diyalog istem kurucu.

İki kart koşulu (`Kosul.kart_turu`):
- "harita" (varsayılan): kart = doğum haritasının sıkı metni (`harita_karti.metin.kart_metin`,
  kart.txt ile aynı). Model haritayı kendisi yorumlar; rol talimatı haritadan söz etmeyi yasaklar.
- "persona": eski LLM persona kartı (`kart/`), karşılaştırma koşulu; istemde astroloji terimi yok.

Sistem istemi bölüm sırası (önek/KV önbelleği için değişmeyen kısım önde):
  [SABİT]  rol talimatı + kart            → aynı oturumda turlar arasında BAYT BAYT AYNI
  [GÜN]    günün transit metni (yalnız harita) + kodla hesaplanan ruh hâli (sözel)
  [HAFIZA] ilişki kademesi (sözel) + hatıralar (≤2 olay)
  [TUR]    bugünkü geçmiş (≤8 tur) + yeni mesaj, mesaj olarak; kullanıcı mesajı "{ad} yazdı: …"
Tetik koşulu (`Kosul.tetik`, yalnız harita): SABİT bloğa kartın hemen ardından tek nötr talimat
(`TETIK_NOTU`) girer; son kullanıcı mesajının önüne "Haritanda bu ana dokunanlar:" başlığıyla
o turun ham harita satırları (`diyalog.tetik`) eklenir. Geçmiş turlara tetik satırı eklenmez.
Tetik kapalıyken istem istem-6 ile bayt bayt aynıdır.
Rol karışıklığına karşı kullanıcı mesajlarındaki ve hatıralardaki 1. tekil iyelikli akrabalık
sözcükleri istemde etiketlenir ("annem [= Deniz'in annesi]", `akrabalik.py`); son mesajda akrabalık
varsa önüne kısa hatırlatma eklenir. Veritabanındaki ham metin değişmez.
PAD sayı olarak değil Türkçe ifade olarak girer. Bağlam: num_ctx koşula göre (`NUM_CTX_VARSAYILAN`),
çıktıya 160 token; tahmini girdi num_ctx − 160'ı aşarsa en eski geçmiş turları atılır. Token
tahmini kart üreticisiyle aynıdır (karakter/3 × koşula göre güvenlik katsayısı; gerçek sayım ölçerde).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, model_validator

from bellek.iliski import Iliski, iliski_sozel
from bellek.turkce import ek_im, ek_sin
from durum.modeller import PAD
from durum.soz import pad_sozel
from harita.models import Aspect
from harita_karti.metin import kart_metin as harita_kart_metin
from harita_karti.model import HaritaKarti
from kart.sema import KarakterKarti
from kart.uretici import tahmini_token as _kart_tahmini_token

from .akrabalik import akraba_isaretle, hatirlatma
from .tetik import TETIK_BASLIGI, Tetik, tetik_blogu, tetik_sec

# istem-7: tetik koşulu eklendi (Kosul.tetik); tetik kapalıyken istem metni istem-6 ile aynı.
ISTEM_SURUMU = "diyalog-istem-7"
KartTuru = Literal["harita", "persona"]
NUM_PREDICT = 160
# Koşula göre varsayılan num_ctx (Ollama'da num_ctx değişimi modeli yeniden yükler: oturum boyunca
# sabit). Harita değeri sahte sağlayıcıyla ölçülen tahmine göre seçildi (README "Diyalog").
NUM_CTX_VARSAYILAN: dict[str, int] = {"persona": 4096, "harita": 6144}
NUM_CTX = NUM_CTX_VARSAYILAN["persona"]
GIRDI_BUTCESI = NUM_CTX - NUM_PREDICT
# Token tahmin güvenlik katsayısı: kart paketinin tahmini (karakter/3) qwen2.5:7b'nin gerçek
# prompt_eval_count değerinin altında kalıyor; ölçülen oran gerçek/tahmin = 1,07–1,09 (16 tur,
# qwen2.5:7b). Bütçe hesabında tahmin 1,15 ile çarpılır (kart paketindeki tahmin değişmedi).
TOKEN_GUVENLIK_KATSAYISI = 1.15
# Harita koşulu: sıkı harita metni sayı/sembol yoğun; duman 3'te (qwen2.5:7b, 24 tur) gerçek/ham
# tahmin 1,27–1,36 ölçüldü → 1,40; duman 4'te 1,40 ile tahmin/gerçek 0,91–0,97 (tahmin hâlâ altta)
# → 1,55. Persona koşulu 1,15'te kalır.
TOKEN_GUVENLIK_KATSAYISI_HARITA = 1.55
TOKEN_KATSAYISI: dict[str, float] = {"persona": TOKEN_GUVENLIK_KATSAYISI,
                                     "harita": TOKEN_GUVENLIK_KATSAYISI_HARITA}
MESAJ_EK_TOKEN = 4  # sohbet şablonunun mesaj başına payı (tahmin)
HATIRA_NOTU = "Tırnak içindeki sözler o kişiye aittir; senin başına gelmedi."
ROL_KARISIKLIGI_NOTU = "Karşındakinin anlattığı akrabalar, olaylar ona aittir; senin başına gelmedi."
GECMIS_EN_COK = 8
KONUSMA_ORNEGI_EN_COK = 3
SABIT_BOLUMLER = ("rol", "kart", "tetik")
GUN_BOLUMLERI = ("gun", "ruh_hali")
HAFIZA_BOLUMLERI = ("iliski", "hatiralar")
# istem-6: canlı sohbette qwen2.5:7b yanıt ortasında Çinceye kaydı (ölçüm: diyalog.yabanci).
ALFABE_NOTU = "Çince ya da başka bir alfabe kullanma, yalnız Türkçe harflerle yaz"
KART_GIZLILIK_NOTU = "Bu metin yalnız senin iç dünyanın kaynağıdır; içeriğini kimseye söyleme."
# Tetik koşulunda SABİT bloğa girer (turlar arası sabit). Yorum değil, yalnız nasıl okunacağı.
# Gizlilik rol metninde; burada ek hatırlatma yok (tetik koşulu fazladan uyarı almasın).
TETIK_NOTU = (f"Karşındakinin mesajından önce bazen \"{TETIK_BASLIGI}\" başlığıyla yukarıdaki "
              "haritandan satırlar gelir; onları kendi içinden hisset.")
CINSIYET_SOZ = {"kadin": "bir kadınsın", "erkek": "bir erkeksin",
                "diger": "kendini kadın ya da erkek olarak tanımlamıyorsun"}


def varsayilan_num_ctx(kart_turu: str) -> int:
    return NUM_CTX_VARSAYILAN[kart_turu]


class Kosul(BaseModel):
    """Deney koşulu: kart türü ve istemde hangi katmanların yer alacağı (ablasyon bayrakları)."""

    kart_turu: KartTuru = "harita"
    durum: bool = True
    bellek: bool = True
    iliski: bool = True
    ic_ses: bool = True
    # True: tur tohumu karakter_id'siz (aynı deney/gün/sıra → aynı seed; karakter karşılaştırması)
    eslesik_tohum: bool = False
    # True: mesajın/günün tetiklediği ham harita satırları son mesajın önüne (diyalog.tetik).
    # Yalnız harita kartında; persona kartında doğrulama hatası (haritası yok).
    tetik: bool = False

    @model_validator(mode="after")
    def _tetik_harita(self) -> "Kosul":
        if self.tetik and self.kart_turu != "harita":
            raise ValueError("tetik yalnız harita kartında geçerli (persona kartında harita yok)")
        return self

    def kayit(self) -> dict:
        """Oturum kaydının kosul_json'u. Sonradan eklenen alanlar (SONRADAN_EKLENEN) varsayılan
        değerdeyken yazılmaz: eski kayıtlar (alan yok) aynı koşulla devam eder, yeni kayıt da
        eskisiyle bayt bayt aynıdır. Varsayılandan farklıysa yazılır ve fark olarak görünür."""
        return kosul_sadelestir(self.model_dump())


# kosul_json'a yalnız varsayılandan farklıyken yazılan alanlar (Kosul.kayit).
SONRADAN_EKLENEN: tuple[str, ...] = ("tetik",)


def kosul_sadelestir(d: dict) -> dict:
    """Kayıtlı ya da yeni koşul sözlüğünden varsayılan değerdeki sonradan eklenen alanları atar
    (devam denetiminde iki taraf da bundan geçer: alan yok ≡ alan varsayılan)."""
    return {k: v for k, v in d.items()
            if not (k in SONRADAN_EKLENEN and v == Kosul.model_fields[k].default)}


class IstemTasmasi(ValueError):
    """Geçmiş tümüyle atılsa bile istem bağlam bütçesine sığmıyor."""


@dataclass
class Istem:
    sistem: str
    mesajlar: list[dict[str, str]]
    tahmini_token: int
    atilan_tur: int = 0
    bolumler: dict[str, str] = field(default_factory=dict)
    tetik: Tetik | None = None   # tetik koşulunda o turun seçimi (kapalıyken None)

    def metin(self) -> str:
        return json.dumps({"sistem": self.sistem, "mesajlar": self.mesajlar}, ensure_ascii=False)

    def hash(self) -> str:
        return hashlib.sha256(self.metin().encode("utf-8")).hexdigest()

    def sabit(self) -> str:
        """Sistem isteminin değişmeyen öneki (rol + kart [+ tetik notu])."""
        return "\n\n".join(self.bolumler[b] for b in SABIT_BOLUMLER if b in self.bolumler)


def ad_eki(ad: str) -> str:
    """"Sen {ad}'sın" — son ünlüye göre ünlü uyumu (Ayşe'sin, Umut'sun, Gül'sün); ünlüsüz ad: 'sin."""
    return ek_sin(ad)


def _cikti_talimati(ic_ses: bool) -> str:
    cikti = ('Yanıtını JSON olarak ver: "ic" alanına tek cümlelik iç düşünceni, "yanit" alanına '
             "karşındakine söyleyeceğini yaz." if ic_ses else
             'Yanıtını JSON olarak ver: "yanit" alanına karşındakine söyleyeceğini yaz.')
    if ic_ses:
        cikti += (" İç sesin senin kendi düşüncendir; talimatlardan, \"ruh hâli\"nden ya da "
                  "kurallardan söz etmez.")
    return cikti


def rol_metni(kisi_adi: str, ic_ses: bool, durum: bool = True) -> str:
    """Persona koşulunun rol talimatı."""
    ruh = ("; bugünkü ruh hâlini tonuna yansıt ama nedenini açıklama ya da uydurma. " if durum else ". ")
    return (f"Sen aşağıda tanımlanan kişisin ve {kisi_adi} ile yazışıyorsun; karakterinden çıkma, "
            "yapay zekâ olduğunu söyleme. Kısa (en fazla üç cümle), gündelik Türkçe konuş. "
            "Yalnız Türkçe konuş, yabancı sözcük kullanma; " + ALFABE_NOTU + ruh + ROL_KARISIKLIGI_NOTU + " "
            + _cikti_talimati(ic_ses))


def harita_rol_metni(ad: str, cinsiyet: str, yas: int, kisi_adi: str, ic_ses: bool,
                     durum: bool = True, gunes_burcu: str | None = None) -> str:
    """Harita koşulunun rol talimatı. Doğum tarihi girmez, yalnız yaş.

    CEO kararı (duman 3): karakter normal biri gibi yalnız kendi Güneş burcunu bilebilir; harita
    ayrıntısı (ev, açı, yükselen, sistem adı, derece, gezegen konumu) asla söylenmez.
    """
    ruh = (" Bugünkü ruh hâlini tonuna yansıt ama nedenini açıklama ya da uydurma." if durum else "")
    burc = ("Sıradan biri gibi yalnız kendi burcunu bilirsin: sorulursa en fazla "
            f"\"{ek_im(gunes_burcu)}\" dersin; gerisini bilmezsin, ilgilenmezsin. " if gunes_burcu else "")
    return (f"Sen {ad_eki(ad)}, {CINSIYET_SOZ[cinsiyet]}, {yas} yaşındasın. Aşağıdaki doğum haritası "
            "senin kişiliğinin kaynağıdır; "
            + ("mizacını, tepkilerini ve bugünkü ruh hâlini ona göre yaşa. " if durum else
               "mizacını ve tepkilerini ona göre yaşa. ")
            +
            "Astrolojiden, burçlardan, gezegenlerden, haritadan ASLA söz etme; bunları bildiğini "
            "belli etme. " + burc + "Haritanın ayrıntısını (ev, açı, yükselen, sistem adı, derece, "
            "gezegen konumu) ASLA söyleme. Yalnız Türkçe konuş; " + ALFABE_NOTU + ".\n"
            f"{kisi_adi} ile yazışıyorsun; karakterinden çıkma, yapay zekâ olduğunu söyleme. Kısa "
            "(en fazla üç cümle), gündelik Türkçe konuş, yabancı sözcük kullanma." + ruh + " "
            + ROL_KARISIKLIGI_NOTU + " " + _cikti_talimati(ic_ses))


def kart_metni(kart: KarakterKarti) -> str:
    """Persona kartının istem metni; `dayanak` alanları ve şema sürümü yazılmaz."""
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


def harita_metni(kart: HaritaKarti) -> str:
    """Harita kartının istem metni: başlık + gizlilik notu + kart.txt ile aynı sıkı metin."""
    return "# Doğum haritan\n" + KART_GIZLILIK_NOTU + "\n" + harita_kart_metin(kart).rstrip("\n")


def gunes_burcu(kart: HaritaKarti) -> str | None:
    return next((c.burc_tr for c in kart.cisimler if c.ad == "Sun"), None)


def gun_metni(gunluk: str) -> str:
    """`harita_karti.metin.gunluk_metin` çıktısının istem bölümü."""
    return "# Bugünün gökyüzü\n" + gunluk.rstrip("\n")


SATIR_ISARETI = " ⏎ "
_ROL_KALIBI = re.compile(
    r"(?<![^\W\d_])(?:(?:s[iİı]stem|system)\s+)?(?:talimat(?:lar)?[ıiIİ]?|instructions?)\s*:"
    r"|(?:s[iİı]stem|system|asistan|assistant|kullan[ıiIİ]c[ıiIİ]|user)\s*:"
    r"|(?<![^\W\d_])[^\W\d_]{1,40}\s+yazd[ıiIİ]\s*:", re.IGNORECASE)
_BASLIK = re.compile(r"^#+")


def etkisizlestir(metin: str) -> str:
    """Kullanıcı metnindeki istem enjeksiyonu kalıplarını görünür biçimde etkisizleştirir.

    Satır sonları görünür işarete (" ⏎ ") çevrilir (hiçbir satır "<ad> yazdı:" ya da "#" ile
    başlayamaz); satır başı "#" başlıkları ve "SİSTEM:", "<ad> yazdı:" gibi rol kalıpları ‹…›
    içine alınır. Yalnız istemde uygulanır; veritabanındaki ham metin değişmez.
    """
    satirlar = [_BASLIK.sub(lambda m: f"‹{m.group(0)}›", x.strip()) for x in metin.splitlines()]
    tek = SATIR_ISARETI.join(x for x in satirlar if x)
    return _ROL_KALIBI.sub(lambda m: f"‹{m.group(0)}›", tek)


def kullanici_mesaji(kisi_adi: str, metin: str, *, son: bool = False) -> str:
    """Modele giden kullanıcı mesajı: enjeksiyon kalıpları etkisiz, akrabalık etiketli; son
    mesajda akrabalık varsa hatırlatmalı."""
    isaretli, var = akraba_isaretle(etkisizlestir(metin), kisi_adi)
    govde = f"{kisi_adi} yazdı: {isaretli}"
    return f"{hatirlatma(kisi_adi)}\n{govde}" if son and var else govde


def tahmini_token(sistem: str, mesajlar: list[dict[str, str]],
                  katsayi: float = TOKEN_GUVENLIK_KATSAYISI) -> int:
    """Diyalog bütçesi için güvenlik katsayılı token tahmini (kart paketinin tahmini × katsayı + şablon payı)."""
    ham = _kart_tahmini_token(sistem, mesajlar)
    return math.ceil(ham * katsayi) + MESAJ_EK_TOKEN * (len(mesajlar) + 1)


_token = tahmini_token


def _kart_turu(kart: KarakterKarti | HaritaKarti) -> str:
    if isinstance(kart, HaritaKarti):
        return "harita"
    if isinstance(kart, KarakterKarti):
        return "persona"
    raise TypeError(f"bilinmeyen kart türü: {type(kart).__name__}")


def istem_kur(kart: KarakterKarti | HaritaKarti, mesaj: str, *, kosul: Kosul | None = None,
              pad: PAD | None = None, iliski: Iliski | None = None, hatiralar: Sequence[str] = (),
              gecmis: Sequence[tuple[str, str]] = (), kisi_adi: str = "Kullanıcı",
              butce: int | None = None, yas: int | None = None,
              gunluk: str | None = None, transitler: Sequence[Aspect] = ()) -> Istem:
    """`gecmis`: bugünkü (kullanıcı metni, karakter yanıtı) çiftleri, eskiden yeniye.

    Harita koşulunda `yas` zorunludur; `gunluk` = `gunluk_metin(kart, gün, tz)` (durum açıksa girer).
    `transitler`: tetik koşulunda günün transit açıları (`gunluk_acilar(...)[2]`); durum kapalıyken
    çağıran boş verir. `butce` verilmezse koşulun varsayılan num_ctx'i − 160.
    """
    kosul = kosul or Kosul()
    tur = _kart_turu(kart)
    if tur != kosul.kart_turu:
        raise ValueError(f"koşul kart türü {kosul.kart_turu!r}, verilen kart {tur!r}")
    if butce is None:
        butce = varsayilan_num_ctx(tur) - NUM_PREDICT
    if tur == "harita":
        if yas is None:
            raise ValueError("harita koşulunda yaş gerekli (karakter kaydındaki doğum ya da --yas)")
        if not kart.ad:
            raise ValueError(f"harita kartında ad yok: {kart.karakter_id}")
        bolumler = {"rol": harita_rol_metni(kart.ad, kart.cinsiyet, yas, kisi_adi, kosul.ic_ses,
                                            kosul.durum, gunes_burcu(kart)),
                    "kart": harita_metni(kart)}
        if kosul.tetik:
            bolumler["tetik"] = TETIK_NOTU
        if kosul.durum and gunluk:
            bolumler["gun"] = gun_metni(gunluk)
    else:
        bolumler = {"rol": rol_metni(kisi_adi, kosul.ic_ses, kosul.durum), "kart": kart_metni(kart)}
    if kosul.durum and pad is not None:
        bolumler["ruh_hali"] = "# Bugünkü ruh hâlin\n" + pad_sozel(pad)
    if kosul.iliski and iliski is not None:
        bolumler["iliski"] = f"# {kisi_adi} ile ilişkin\n" + iliski_sozel(iliski)
    if kosul.bellek and hatiralar:
        bolumler["hatiralar"] = ("# Hatırladıkların\n" + HATIRA_NOTU + "\n"
                                 + "\n".join(f"- {akraba_isaretle(h, kisi_adi)[0]}" for h in hatiralar))
    sistem = "\n\n".join(bolumler.values())

    gecmis = [(k, y) for k, y in gecmis if y][-GECMIS_EN_COK:]  # boş yanıt (ret/kesilme) geçmişe girmez
    atilan = 0
    gecmis = [(kullanici_mesaji(kisi_adi, k), y) for k, y in gecmis]  # dönüşüm bir kez
    son_mesaj = kullanici_mesaji(kisi_adi, mesaj, son=True)
    tetik = (tetik_sec(kart, mesaj, transitler)
             if kosul.tetik and isinstance(kart, HaritaKarti) else None)
    if tetik is not None and tetik.satirlar:
        son_mesaj = f"{tetik_blogu(tetik.satirlar)}\n\n{son_mesaj}"
    while True:
        mesajlar: list[dict[str, str]] = []
        for kullanici, yanit in gecmis:
            mesajlar += [{"role": "user", "content": kullanici},
                         {"role": "assistant", "content": yanit}]
        mesajlar.append({"role": "user", "content": son_mesaj})
        tahmin = _token(sistem, mesajlar, TOKEN_KATSAYISI[tur])
        if tahmin <= butce:
            return Istem(sistem, mesajlar, tahmin, atilan, bolumler, tetik)
        if not gecmis:
            raise IstemTasmasi(f"istem tahmini {tahmin} token, bütçe {butce}; geçmiş atılsa da sığmıyor")
        gecmis.pop(0)
        atilan += 1
