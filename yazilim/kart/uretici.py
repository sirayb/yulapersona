"""Karakter kartı üreticisi: istem kurucu, sağlayıcı adaptörleri, doğrula–denetle–yeniden dene.

Kart güçlü bir LLM ile karakter başına BİR KEZ üretilir, sonra sabittir. LLM yalnızca
`KartGirdisi`'ni (harita özeti, meslek, cinsiyet, yaş) görür; doğum verisi istemde yoktur.

Ağ: yalnız `urllib` (anthropic SDK bağımlılığı yok). Her çağrı `olcer` defterine
amac="kart_uretimi" ile yazılır.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from olcer import olc

from .girdi import KartGirdisi
from .sema import SEMA_SURUMU, KarakterKarti, denetle

ISTEM_SURUMU = "kart-istem-3"
AMAC = "kart_uretimi"
VARSAYILAN_KART_KLASORU = Path(__file__).resolve().parent.parent / "veri" / "kartlar"

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_SURUM = "2026-10-21"


# ---------------------------------------------------------------- istem

_SISTEM = """Sen bir karakter tasarımcısısın. Görevin, verilen girdiden bir LLM karakteri için SABİT bir karakter kartı üretmek.

Girdi:
- "harita": kodla hesaplanmış sembolik bir şema (doğum haritası özeti). Astrolojinin doğruluğu iddia edilmez; harita yalnızca yapılandırılmış bir kişilik dili olarak kullanılır. Her öğenin bir "kimlik" alanı vardır (ör. "gezegen:Ay", "aci:Güneş-Ay-kare", "yukselen", "mc").
- "meslek", "cinsiyet" (boş olabilir; boşsa cinsiyet varsayma), "yas".

Kurallar:
1. Çıktın YALNIZCA verilen JSON şemasına uyan tek bir JSON nesnesi olsun. Açıklama, markdown, kod bloğu yazma. Şemada olmayan alan ekleme.
2. Tüm metinler Türkçe olsun.
3. Kişilik kararlarda görünsün: "tepki_kurallari" maddeleri somut "Eğer … " koşulu ve "O zaman … " tepkisi biçiminde olsun; "kosul" "Eğer" ile, "tepki" "O zaman" ile başlasın. Koşullar birbirinin tekrarı olmasın.
4. Her tepki kuralının, motivasyonun ve duruşun "dayanak" listesi, girdideki harita öğelerinin "kimlik" değerlerinden en az birini AYNEN içersin. Girdide olmayan kimlik uydurma.
5. Karakter kartı bir diyalog istemine girer; astroloji dili içermemelidir. Burç, gezegen, zodyak, yıldız haritası, yükselen, doğum haritası, retro, açı (kare/üçgen/karşıt açı), astroloji gibi terimler "dayanak" listeleri dışındaki HİÇBİR alanda (kimlik_ozeti, motivasyonlar, duruslar, tepki_kurallari, uslup, konusma_ornekleri, hayat_zaman_cizelgesi) GEÇMESİN. Astroloji yalnız "dayanak" kimliklerinde yaşar; kişiliği gündelik dille anlat.
6. "konusma_ornekleri" karakterin kendi ağzından, mesleğine ve yaşına uygun replikler olsun.
7. "hayat_zaman_cizelgesi" yaşları 0 ile karakterin mevcut yaşı arasında, artan sırada olsun.
8. Duygu durumu (anlık ruh hali) karta yazılmaz; kart kalıcı kişilik, motivasyon, duruş ve üsluptur.
9. "sema_surumu" alanına "{sema_surumu}" yaz.
"""

_KULLANICI = """GİRDİ (JSON):
{girdi}

ÇIKTI ŞEMASI (JSON Schema):
{sema}

Bu girdiye göre karakter kartını yalnızca şemaya uyan JSON olarak üret."""


def sistem_istemi() -> str:
    return _SISTEM.format(sema_surumu=SEMA_SURUMU)


def sema_json() -> str:
    return json.dumps(KarakterKarti.model_json_schema(), ensure_ascii=False, sort_keys=True)


def girdi_json(girdi: KartGirdisi) -> str:
    return girdi.model_dump_json(indent=1)


def kullanici_istemi(girdi: KartGirdisi) -> str:
    return _KULLANICI.format(girdi=girdi_json(girdi), sema=sema_json())


def _sha(metin: str) -> str:
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def istem_hash() -> str:
    """Girdiden bağımsız istem şablonu + şema özeti (istem sürümü değişmeden metin değişirse yakalar)."""
    return _sha("\n".join([ISTEM_SURUMU, sistem_istemi(), _KULLANICI, sema_json()]))


def girdi_hash(girdi: KartGirdisi) -> str:
    return _sha(json.dumps(girdi.model_dump(mode="json"), ensure_ascii=False, sort_keys=True))


def duzeltme_istemi(hatalar: list[str]) -> str:
    maddeler = "\n".join(f"- {h}" for h in hatalar)
    return ("Önceki yanıtın geçersiz. Hatalar:\n" + maddeler +
            "\n\nBu hataları düzelterek kartın TAMAMINI yeniden, yalnızca şemaya uyan JSON olarak ver.")


# ---------------------------------------------------------------- sağlayıcılar

class SaglayiciHatasi(RuntimeError):
    """Sağlayıcı çağrısı yapılamadı ya da kullanılabilir yanıt dönmedi (yeniden denenmez)."""


class KesildiHatasi(SaglayiciHatasi):
    """Yanıt çıktı sınırında kesildi (Ollama `done_reason=length`, Anthropic `max_tokens`).

    `kart_uret` bunu ölümcül saymaz: deneme hatası olarak kaydeder ve yeniden dener; kesik metin
    `yanit` alanında kalır, JSON ayrıştırılmaz.
    """

    def __init__(self, mesaj: str, yanit: str = ""):
        super().__init__(mesaj)
        self.yanit = yanit


# Bağlam kontrolü: karakter/3 ≈ token (Türkçe için kaba ve ihtiyatlı). Ollama'da num_ctx girdi+çıktı
# toplamıdır; gerçek kart çıktısı ~3.300 token olduğundan çıktıya 4096 token pay ayrılır:
# tahmini girdi + CIKTI_PAYI > num_ctx ise çağrı yapılmaz. Aynı değer Ollama'ya num_predict olarak gider.
CIKTI_PAYI = 4096
KARAKTER_BASINA_TOKEN = 3


def tahmini_token(sistem: str, mesajlar: list[dict[str, str]]) -> int:
    karakter = len(sistem) + sum(len(m.get("content", "")) for m in mesajlar)
    return karakter // KARAKTER_BASINA_TOKEN


def _ag_hatasi(e: Exception, ne: str) -> SaglayiciHatasi:
    """Ağ/okuma hatasını başlık ve anahtar içermeyen Türkçe `SaglayiciHatasi`'na çevirir."""
    if isinstance(e, urllib.error.HTTPError):
        return SaglayiciHatasi(f"{ne} HTTP {e.code}")
    if isinstance(e, urllib.error.URLError):
        return SaglayiciHatasi(f"{ne} bağlantı hatası: {e.reason}")
    if isinstance(e, TimeoutError):
        return SaglayiciHatasi(f"{ne} zaman aşımı")
    if isinstance(e, ValueError):  # json.JSONDecodeError, UnicodeDecodeError
        return SaglayiciHatasi(f"{ne} yanıtı çözülemedi (JSON değil)")
    return SaglayiciHatasi(f"{ne} ağ hatası: {type(e).__name__}")


def _ollama_hata_ozeti(e: urllib.error.HTTPError) -> str:
    """Ollama hata gövdesinden yalnız `error` alanı (başka alan ve başlık yazılmaz)."""
    try:
        hata = json.loads(e.read().decode("utf-8", errors="replace")).get("error")
    except (OSError, ValueError, AttributeError):
        return ""
    return f": {hata[:300]}" if isinstance(hata, str) and hata else ""  # str değilse yalnız "HTTP kod"


def _olcer_hatasi(e: Exception, ne: str) -> SaglayiciHatasi:
    """Ölçerin yanıt ayrıştırması patlarsa (beklenmeyen yanıt biçimi) ham traceback yerine bu."""
    if isinstance(e, (sqlite3.Error, OSError)):
        return SaglayiciHatasi(f"{ne} çağrısı yapıldı ama ölçer kaydı yazılamadı ({type(e).__name__}: {e})")
    return SaglayiciHatasi(f"{ne} yanıtı beklenen biçimde değil ({type(e).__name__}: {e})")


def _ollama_metin(yanit: Any) -> tuple[str, Any]:
    """Ollama yanıtından (metin, done_reason); beklenmeyen tipte SaglayiciHatasi."""
    if not isinstance(yanit, dict):
        raise SaglayiciHatasi("Ollama yanıtı beklenen biçimde değil (JSON nesnesi değil)")
    mesaj = yanit.get("message")
    if mesaj is not None and not isinstance(mesaj, dict):
        raise SaglayiciHatasi("Ollama yanıtı beklenen biçimde değil (message nesne değil)")
    metin = (mesaj or {}).get("content")
    if metin is not None and not isinstance(metin, str):
        raise SaglayiciHatasi("Ollama yanıtı beklenen biçimde değil (message.content metin değil)")
    return metin or "", yanit.get("done_reason")


def _anthropic_metin(yanit: Any) -> str:
    """Anthropic yanıtının `text` blokları birleşik; beklenmeyen tipte SaglayiciHatasi."""
    if not isinstance(yanit, dict):
        raise SaglayiciHatasi("Anthropic yanıtı beklenen biçimde değil (JSON nesnesi değil)")
    icerik = yanit.get("content")
    if icerik is None:
        return ""
    if not isinstance(icerik, list) or not all(isinstance(b, dict) for b in icerik):
        raise SaglayiciHatasi("Anthropic yanıtı beklenen biçimde değil (content nesne listesi değil)")
    parcalar = []
    for b in icerik:
        if b.get("type") == "text":
            t = b.get("text", "")
            if not isinstance(t, str):
                raise SaglayiciHatasi("Anthropic yanıtı beklenen biçimde değil (text metin değil)")
            parcalar.append(t)
    return "".join(parcalar)


_AG_ISTISNALARI = (urllib.error.URLError, TimeoutError, OSError, ValueError)


class Saglayici(Protocol):
    saglayici: str
    model: str

    def uret(self, sistem: str, mesajlar: list[dict[str, str]], *, karakter_id: str | None = None,
             deney_id: str | None = None) -> str:
        """Sistem istemi + mesaj geçmişi → modelin metin yanıtı. Çağrıyı ölçere kaydeder."""
        ...


@dataclass
class OllamaSaglayici:
    """Yerel Ollama `/api/chat` (stream=false). `format` olarak kart JSON şeması verilir."""

    model: str
    url: str = "http://localhost:11434"
    num_ctx: int = 16384  # girdi + çıktı toplamı (qwen2.5:7b 32K destekler)
    zaman_asimi: float = 1800
    sema_ile: bool = True  # False: format="json"
    db: Path | str | None = None
    saglayici: str = field(default="ollama", init=False)

    def uret(self, sistem, mesajlar, *, karakter_id=None, deney_id=None) -> str:
        govde = {
            "model": self.model,
            "messages": [{"role": "system", "content": sistem}, *mesajlar],
            "stream": False,
            "format": KarakterKarti.model_json_schema() if self.sema_ile else "json",
            "options": {"num_ctx": self.num_ctx, "num_predict": CIKTI_PAYI},
        }
        tahmin = tahmini_token(sistem, mesajlar)
        if tahmin + CIKTI_PAYI > self.num_ctx:
            raise SaglayiciHatasi(
                f"Tahmini girdi {tahmin} token (karakter/{KARAKTER_BASINA_TOKEN}) + çıktı payı "
                f"{CIKTI_PAYI} token = {tahmin + CIKTI_PAYI}, num_ctx={self.num_ctx} penceresini aşıyor; "
                "yanıt kesilebilir. --num-ctx değerini artırın.")
        istek = urllib.request.Request(
            self.url.rstrip("/") + "/api/chat",
            data=json.dumps(govde).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with olc("ollama", AMAC, model=self.model, deney_id=deney_id, karakter_id=karakter_id,
                     db=self.db) as o:
                try:
                    with urllib.request.urlopen(istek, timeout=self.zaman_asimi) as r:
                        yanit = json.loads(r.read().decode("utf-8"))
                    metin, bitis = _ollama_metin(yanit)
                    o.yanit(yanit)
                except urllib.error.HTTPError as e:
                    raise SaglayiciHatasi(f"Ollama HTTP {e.code}{_ollama_hata_ozeti(e)}") from e
                except _AG_ISTISNALARI as e:
                    raise _ag_hatasi(e, "Ollama") from e
        except SaglayiciHatasi:
            raise
        except Exception as e:  # ölçerin yanıt ayrıştırması (KeyError vb.)
            raise _olcer_hatasi(e, "Ollama") from e
        if bitis == "length":
            raise KesildiHatasi(
                "Ollama yanıtı kesildi (done_reason=length; num_ctx veya çıktı sınırı doldu)", metin)
        return metin


def _anthropic_hata_ozeti(e: urllib.error.HTTPError, anahtar: str) -> str:
    """Hata gövdesinden yalnız `error.type` / `error.message` (ham gövde ve başlık yazılmaz)."""
    try:
        hata = json.loads(e.read().decode("utf-8", errors="replace")).get("error") or {}
        tur, mesaj = str(hata.get("type") or ""), str(hata.get("message") or "")[:300]
    except (OSError, ValueError, AttributeError):
        return ""
    ozet = " ".join(x for x in (tur, mesaj) if x)
    return f": {ozet.replace(anahtar, '***')}" if ozet else ""


@dataclass
class AnthropicSaglayici:
    """Anthropic Messages API (ham HTTP, urllib). Anahtar `ANTHROPIC_API_KEY` ortam değişkeninden."""

    model: str
    max_tokens: int = 16000
    effort: str | None = None  # output_config.effort; None = modelin varsayılanı
    zaman_asimi: float = 600
    url: str = ANTHROPIC_URL
    db: Path | str | None = None
    saglayici: str = field(default="anthropic", init=False)

    def _anahtar(self) -> str:
        anahtar = os.environ.get("ANTHROPIC_API_KEY")
        if not anahtar:
            raise SaglayiciHatasi(
                "ANTHROPIC_API_KEY ortam değişkeni tanımlı değil; Anthropic sağlayıcısı kullanılamaz.")
        return anahtar

    def istek_govdesi(self, sistem: str, mesajlar: list[dict[str, str]]) -> dict[str, Any]:
        govde: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": sistem,
            "messages": mesajlar,
        }
        if self.effort:
            govde["output_config"] = {"effort": self.effort}
        return govde

    def uret(self, sistem, mesajlar, *, karakter_id=None, deney_id=None) -> str:
        anahtar = self._anahtar()
        istek = urllib.request.Request(
            self.url,
            data=json.dumps(self.istek_govdesi(sistem, mesajlar)).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": anahtar,
                "anthropic-version": ANTHROPIC_SURUM,
            },
            method="POST",
        )
        try:
            with olc("anthropic", AMAC, model=self.model, deney_id=deney_id, karakter_id=karakter_id,
                     db=self.db) as o:
                try:
                    with urllib.request.urlopen(istek, timeout=self.zaman_asimi) as r:
                        yanit = json.loads(r.read().decode("utf-8"))
                    metin = _anthropic_metin(yanit)
                    o.yanit(yanit)
                except urllib.error.HTTPError as e:
                    raise SaglayiciHatasi(
                        f"Anthropic HTTP {e.code}{_anthropic_hata_ozeti(e, anahtar)}") from e
                except _AG_ISTISNALARI as e:
                    raise _ag_hatasi(e, "Anthropic") from e
        except SaglayiciHatasi:
            raise
        except Exception as e:  # ölçerin yanıt ayrıştırması (KeyError vb.)
            raise _olcer_hatasi(e, "Anthropic") from e
        if yanit.get("stop_reason") == "refusal":
            raise SaglayiciHatasi(f"Anthropic yanıtı reddetti: {yanit.get('stop_details')}")
        if yanit.get("stop_reason") == "max_tokens":
            raise KesildiHatasi(f"Anthropic yanıtı kesildi (stop_reason=max_tokens; "
                                f"max_tokens={self.max_tokens})", metin)
        return metin


# ---------------------------------------------------------------- üretim döngüsü

def json_ayikla(metin: str) -> Any:
    """Model yanıtından JSON nesnesi: kod çiti varsa soyulur, ilk '{' ile son '}' arası ayrıştırılır."""
    t = metin.strip()
    cit = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if cit:
        t = cit.group(1).strip()
    bas, son = t.find("{"), t.rfind("}")
    if bas == -1 or son <= bas:
        raise ValueError("yanıtta JSON nesnesi yok")
    return json.loads(t[bas:son + 1])


def _dogrulama_hatalari(exc: ValidationError) -> list[str]:
    return [f"{'.'.join(str(p) for p in e['loc']) or '(kök)'}: {e['msg']}" for e in exc.errors()]


@dataclass
class KartSonucu:
    kart: KarakterKarti | None
    girdi: KartGirdisi
    hatalar: list[str]  # son denemenin hataları; başarılıysa boş
    meta: dict[str, Any]
    son_yanit: str | None = None  # başarısızlıkta incelemek için son ham yanıt

    @property
    def basarili(self) -> bool:
        return self.kart is not None and not self.hatalar


def kart_uret(girdi: KartGirdisi, saglayici: Saglayici, karakter_id: str, deneme: int = 2, *,
              deney_id: str | None = None) -> KartSonucu:
    """Kartı üretir: JSON ayrıştır → şema doğrula → `denetle`. Hata varsa hataları geri besleyerek
    en fazla `deneme` kez yeniden ister (toplam çağrı ≤ 1 + deneme)."""
    if deneme < 0:
        raise ValueError("deneme >= 0 olmalı")
    sistem = sistem_istemi()
    ilk = {"role": "user", "content": kullanici_istemi(girdi)}
    mesajlar: list[dict[str, str]] = [ilk]
    t0 = time.perf_counter()
    hatalar: list[str] = []
    gecmis: list[list[str]] = []
    kart: KarakterKarti | None = None
    yanit = ""
    cagri = 0
    for cagri in range(1, deneme + 2):
        kart = None
        try:
            yanit = saglayici.uret(sistem, mesajlar, karakter_id=karakter_id, deney_id=deney_id)
            kart = KarakterKarti.model_validate(json_ayikla(yanit))
            hatalar = denetle(kart, girdi)
        except KesildiHatasi as e:  # kesik yanıt ayrıştırılmaz; deneme hatası sayılır
            yanit = e.yanit
            hatalar = [f"yanıt kesildi: {e}; kartı daha kısa (kısa metinler, alt sınırdaki adetler) üret"]
        except ValidationError as e:
            hatalar = _dogrulama_hatalari(e)
        except ValueError as e:  # json.JSONDecodeError da ValueError
            hatalar = [f"JSON ayrıştırılamadı: {e}"]
        gecmis.append(hatalar)
        if not hatalar:
            break
        # Bağlam büyümesin: her denemede yalnız [ilk istem, SON yanıt, düzeltme] (sistem ayrı).
        mesajlar = [ilk, {"role": "assistant", "content": yanit or "(boş yanıt)"},
                    {"role": "user", "content": duzeltme_istemi(hatalar)}]
    meta = {
        "karakter_id": karakter_id,
        "deney_id": deney_id,
        "saglayici": saglayici.saglayici,
        "model": saglayici.model,
        "sema_surumu": SEMA_SURUMU,
        "istem_surumu": ISTEM_SURUMU,
        "istem_hash": istem_hash(),
        "girdi_hash": girdi_hash(girdi),
        "deneme_sayisi": cagri,
        "deneme_hatalari": gecmis,
        "sure_s": round(time.perf_counter() - t0, 2),
        "zaman_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    basarisiz = bool(hatalar)
    return KartSonucu(kart=None if basarisiz else kart, girdi=girdi, hatalar=hatalar, meta=meta,
                      son_yanit=yanit if basarisiz else None)


def kart_yolu(karakter_id: str, klasor: Path | str | None = None, *, basarisiz: bool = False) -> Path:
    """`<klasor>/<karakter_id>.json` (`basarisiz=True`: `<karakter_id>.basarisiz.json`);
    geçersiz kimlikte ValueError. Klasör oluşturulmaz."""
    if not re.fullmatch(r"[\w.-]+", karakter_id) or karakter_id in (".", ".."):
        raise ValueError(f"karakter_id dosya adı olarak geçersiz: {karakter_id!r}")
    if karakter_id.casefold().endswith(".basarisiz"):  # NTFS harfe duyarsız; '<id>.basarisiz.json' başka bir kartın deneme kaydıyla çakışır
        raise ValueError(f"karakter_id '.basarisiz' ile bitemez (deneme kaydı dosya adıyla çakışır): "
                         f"{karakter_id!r}")
    ek = ".basarisiz" if basarisiz else ""
    return (Path(klasor) if klasor else VARSAYILAN_KART_KLASORU) / f"{karakter_id}{ek}.json"


def kart_kaydet(sonuc: KartSonucu, klasor: Path | str | None = None, *,
                uzerine_yaz: bool = False) -> Path:
    """Başarılı kart `<klasor>/<karakter_id>.json`, başarısız üretim `<karakter_id>.basarisiz.json`
    (varsayılan yazilim/veri/kartlar, git dışı); başarısız kayıt kartı olan dosyayı asla ezmez.

    Kart bir kez üretilir ve sabittir: kart dosyası varsa `FileExistsError`; `uzerine_yaz=True` ile
    ezilir. `.basarisiz.json` bir kart değil deneme kaydıdır; yeniden denemede her zaman yenilenir.
    """
    yol = kart_yolu(sonuc.meta["karakter_id"], klasor, basarisiz=not sonuc.basarili)
    yol.parent.mkdir(parents=True, exist_ok=True)
    veri = {
        "basarili": sonuc.basarili,
        "kart": sonuc.kart.model_dump(mode="json") if sonuc.kart else None,
        "girdi": sonuc.girdi.model_dump(mode="json"),
        "meta": sonuc.meta,
        "hatalar": sonuc.hatalar,
        "son_yanit": sonuc.son_yanit,
    }
    with open(yol, "w" if uzerine_yaz or not sonuc.basarili else "x", encoding="utf-8") as f:
        f.write(json.dumps(veri, ensure_ascii=False, indent=2))
    return yol
