"""Diyalog sağlayıcı adaptörleri: Ollama, Anthropic (ham HTTP) ve Sahte.

Kart üreticisinin adaptörleri kart şemasına bağlı olduğundan (format, num_predict, num_ctx)
diyalog kendi adaptörlerini kullanır; ağ hata sarmalama ve yanıt ayrıştırma yardımcıları
`kart.uretici`'den içe aktarılır. Her gerçek çağrı ölçere amac="diyalog" ile yazılır.

Yanıt biçimi JSON: {"ic": str, "yanit": str} (iç ses kapalıysa yalnız "yanit").
Kesilme (Ollama done_reason=length, Anthropic stop_reason=max_tokens): yeniden deneme yok;
JSON'dan kurtarılabilen "yanit" son cümle sonuna kırpılır ve `kesildi` işaretlenir.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from kart.uretici import (
    _AG_ISTISNALARI,
    ANTHROPIC_SURUM,
    ANTHROPIC_URL,
    SaglayiciHatasi,
    _ag_hatasi,
    _anthropic_hata_ozeti,
    _anthropic_metin,
    _olcer_hatasi,
    _ollama_hata_ozeti,
    _ollama_metin,
    tahmini_token,
)
from olcer import olc

from .istem import NUM_PREDICT

AMAC = "diyalog"
SICAKLIK = 0.7
ANTHROPIC_MAX_TOKENS = 400
VARSAYILAN_MODELLER = {"ollama": "qwen2.5:7b", "anthropic": "claude-haiku-5-5", "sahte": "sahte-1"}


@dataclass
class DiyalogYaniti:
    yanit: str
    ic: str | None
    ham: str
    done_reason: str | None
    kesildi: bool = False
    json_hatasi: bool = False  # tam JSON ayrıştırılamadı (kesik yanıtta da olabilir)
    prompt_eval_count: int | None = None
    eval_count: int | None = None
    sure_ms: float | None = None
    seed: int | None = None
    prompt_eval_duration_ms: float | None = None  # Ollama: önek önbelleği isabetinde düşer
    eval_duration_ms: float | None = None
    cache_read_input_tokens: int | None = None    # Anthropic usage (varsa)


def _ns_ms(x: Any) -> float | None:
    return x / 1_000_000 if isinstance(x, (int, float)) else None


class DiyalogSaglayici(Protocol):
    saglayici: str
    model: str
    num_ctx: int | None

    def yanitla(self, sistem: str, mesajlar: list[dict[str, str]], *, ic_ses: bool = True,
                seed: int | None = None, karakter_id: str | None = None,
                deney_id: str | None = None, sabit: str | None = None) -> DiyalogYaniti: ...


def yanit_semasi(ic_ses: bool) -> dict[str, Any]:
    alanlar = ["ic", "yanit"] if ic_ses else ["yanit"]
    return {
        "type": "object",
        "properties": {a: {"type": "string"} for a in alanlar},
        "required": alanlar,
        "additionalProperties": False,
    }


_CUMLE_SONU = re.compile(r"[.!?…](?=[\"'”’)\]]*(?:\s|$))")


def son_cumleye_kirp(metin: str) -> str:
    """Son tam cümlenin sonuna kadar kırpar; cümle sonu yoksa metni aynen (boşluk soyulmuş) döner."""
    t = metin.strip()
    sonlar = list(_CUMLE_SONU.finditer(t))
    return t[:sonlar[-1].end()].strip() if sonlar else t


def _alan_kurtar(ham: str, ad: str) -> str | None:
    """Kesik JSON'dan bir metin alanının (kapanmamış olabilir) değeri."""
    m = re.search(rf'"{ad}"\s*:\s*"((?:[^"\\]|\\.)*)', ham, re.S)
    if not m:
        return None
    deger = m.group(1)
    for kirpma in range(3):  # sonda yarım kaçış dizisi kalmış olabilir
        try:
            return json.loads('"' + deger[:len(deger) - kirpma] + '"')
        except ValueError:
            continue
    return deger


def yanit_ayristir(ham: str, ic_ses: bool, kesildi: bool = False) -> tuple[str, str | None, bool]:
    """(yanit, ic, json_hatasi). JSON bozuksa alanlar kurtarılmaya çalışılır; o da olmazsa ham
    metin yanıt sayılır. Kesik yanıt son cümleye kırpılır."""
    json_hatasi = False
    try:
        veri = json.loads(ham)
        if not isinstance(veri, dict) or not isinstance(veri.get("yanit"), str):
            raise ValueError("yanit alanı yok")
        yanit = veri["yanit"]
        ic = veri.get("ic") if ic_ses and isinstance(veri.get("ic"), str) else None
    except ValueError:
        json_hatasi = True
        yanit = _alan_kurtar(ham, "yanit")
        ic = _alan_kurtar(ham, "ic") if ic_ses else None
        if yanit is None:
            yanit = "" if ham.lstrip().startswith("{") else ham
    if kesildi:
        yanit = son_cumleye_kirp(yanit)
    return yanit.strip(), (ic.strip() if ic is not None else None), json_hatasi


def _num_ctx_denetle(num_ctx: int | None) -> None:
    if num_ctx is None:  # Oturum kart türünün varsayılanını atar (persona 4096, harita 6144)
        return
    if not isinstance(num_ctx, int) or isinstance(num_ctx, bool) or num_ctx <= NUM_PREDICT:
        raise ValueError(f"num_ctx {num_ctx!r} geçersiz (> {NUM_PREDICT} tam sayı olmalı)")


# ---------------------------------------------------------------- Ollama

@dataclass
class OllamaDiyalog:
    """Yerel Ollama `/api/chat` (stream=false); num_predict 160.

    `num_ctx` nesne ömrü boyunca sabittir (Ollama'da değişimi modeli yeniden yükler). Verilmezse
    (None) Oturum kart türünün varsayılanını atar (persona 4096, harita 6144); CLI `--num-ctx`.
    """

    model: str = VARSAYILAN_MODELLER["ollama"]
    url: str = "http://localhost:11434"
    zaman_asimi: float = 600
    db: Path | str | None = None
    num_ctx: int | None = None
    saglayici: str = field(default="ollama", init=False)
    baglam_ayarli: bool = field(default=True, init=False)

    def __post_init__(self) -> None:
        _num_ctx_denetle(self.num_ctx)

    def istek_govdesi(self, sistem: str, mesajlar: list[dict[str, str]], *, ic_ses: bool = True,
                      seed: int | None = None) -> dict[str, Any]:
        if self.num_ctx is None:
            raise ValueError("num_ctx belirlenmedi: OllamaDiyalog(num_ctx=…) verin ya da Oturum'un "
                             "kart türüne göre atamasına bırakın")
        secenek: dict[str, Any] = {"num_ctx": self.num_ctx, "num_predict": NUM_PREDICT,
                                   "temperature": SICAKLIK}
        if seed is not None:
            secenek["seed"] = seed
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": sistem}, *mesajlar],
            "stream": False,
            "format": yanit_semasi(ic_ses),
            "options": secenek,
        }

    def yanitla(self, sistem, mesajlar, *, ic_ses=True, seed=None, karakter_id=None,
                deney_id=None, sabit=None) -> DiyalogYaniti:
        istek = urllib.request.Request(
            self.url.rstrip("/") + "/api/chat",
            data=json.dumps(self.istek_govdesi(sistem, mesajlar, ic_ses=ic_ses, seed=seed)).encode("utf-8"),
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
        except Exception as e:  # ölçerin yanıt ayrıştırması
            raise _olcer_hatasi(e, "Ollama") from e
        kesildi = bitis == "length"
        cevap, ic, json_hatasi = yanit_ayristir(metin, ic_ses, kesildi)
        sure_ns = yanit.get("total_duration")
        return DiyalogYaniti(
            yanit=cevap, ic=ic, ham=metin, done_reason=bitis, kesildi=kesildi, json_hatasi=json_hatasi,
            prompt_eval_count=yanit.get("prompt_eval_count"), eval_count=yanit.get("eval_count"),
            sure_ms=_ns_ms(sure_ns), seed=seed,
            prompt_eval_duration_ms=_ns_ms(yanit.get("prompt_eval_duration")),
            eval_duration_ms=_ns_ms(yanit.get("eval_duration")))


# ---------------------------------------------------------------- Anthropic

def sistem_bloklari(sistem: str, sabit: str | None = None) -> list[dict[str, Any]]:
    """Anthropic `system` blok listesi. `sabit` (rol + kart) sistemin öneki ise ayrı blok olur ve
    sonuna `cache_control: ephemeral` konur (istem önbelleği); kalan (gün, hafıza) ayrı blok.
    API ile doğrulanmadı."""
    if sabit and sistem.startswith(sabit) and len(sabit) < len(sistem):
        return [{"type": "text", "text": sabit, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": sistem[len(sabit):].lstrip("\n")}]
    if sabit and sistem == sabit:
        return [{"type": "text", "text": sistem, "cache_control": {"type": "ephemeral"}}]
    return [{"type": "text", "text": sistem}]


@dataclass
class AnthropicDiyalog:
    """Anthropic Messages API (ham HTTP). Anahtar yalnız `ANTHROPIC_API_KEY` ortam değişkeninden.

    temperature/top_p/top_k gönderilmez: Anthropic'in `2026-10-21` API sürümü geçiş belgesine göre
    bu sürümde Messages isteğinde bu alanlar 400 döndürür
    (https://platform.claude.com/docs/en/api/migration-2026-10-21). Düşünme kapatılır (açıkken
    düşünme tokenları max_tokens'a sayılır); biçim `output_config.format` JSON şemasıyla. Seed yok.
    Bu adaptör gerçek API çağrısıyla henüz doğrulanmadı.
    """

    model: str = VARSAYILAN_MODELLER["anthropic"]
    max_tokens: int = ANTHROPIC_MAX_TOKENS
    effort: str = "low"
    zaman_asimi: float = 120
    url: str = ANTHROPIC_URL
    db: Path | str | None = None
    saglayici: str = field(default="anthropic", init=False)
    num_ctx: int | None = field(default=None, init=False)

    def _anahtar(self) -> str:
        anahtar = os.environ.get("ANTHROPIC_API_KEY")
        if not anahtar:
            raise SaglayiciHatasi(
                "ANTHROPIC_API_KEY ortam değişkeni tanımlı değil; Anthropic sağlayıcısı kullanılamaz.")
        return anahtar

    def istek_govdesi(self, sistem: str, mesajlar: list[dict[str, str]], *,
                      ic_ses: bool = True, sabit: str | None = None) -> dict[str, Any]:
        return {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": sistem_bloklari(sistem, sabit),
            "messages": list(mesajlar),
            "thinking": {"type": "disabled"},
            "output_config": {"effort": self.effort,
                              "format": {"type": "json_schema", "schema": yanit_semasi(ic_ses)}},
        }

    def yanitla(self, sistem, mesajlar, *, ic_ses=True, seed=None, karakter_id=None,
                deney_id=None, sabit=None) -> DiyalogYaniti:
        anahtar = self._anahtar()
        istek = urllib.request.Request(
            self.url,
            data=json.dumps(self.istek_govdesi(sistem, mesajlar, ic_ses=ic_ses, sabit=sabit)).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-api-key": anahtar,
                     "anthropic-version": ANTHROPIC_SURUM},
            method="POST",
        )
        t0 = time.perf_counter()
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
        except Exception as e:
            raise _olcer_hatasi(e, "Anthropic") from e
        sure_ms = (time.perf_counter() - t0) * 1000
        usage = yanit.get("usage") or {}
        bitis = yanit.get("stop_reason")
        ortak = dict(ham=metin, done_reason=bitis, prompt_eval_count=usage.get("input_tokens"),
                     eval_count=usage.get("output_tokens"), sure_ms=sure_ms, seed=None,
                     cache_read_input_tokens=usage.get("cache_read_input_tokens"))
        if bitis == "refusal":  # oturum durmaz; boş yanıt + done_reason=refusal kaydedilir
            return DiyalogYaniti(yanit="", ic=None, **ortak)
        kesildi = bitis == "max_tokens"
        cevap, ic, json_hatasi = yanit_ayristir(metin, ic_ses, kesildi)
        return DiyalogYaniti(yanit=cevap, ic=ic, kesildi=kesildi, json_hatasi=json_hatasi, **ortak)


# ---------------------------------------------------------------- Sahte

@dataclass
class SahteDiyalog:
    """Deterministik sahte sağlayıcı (ağ yok, ölçere yazmaz). Aldığı istemleri `istemler`'e kaydeder.

    `yanitlar` verilirse sırayla ham yanıt olarak kullanılır (biterse deterministik üretime döner);
    `done_reason` "length" ise kesik sayılır.
    """

    model: str = VARSAYILAN_MODELLER["sahte"]
    yanitlar: list[str] = field(default_factory=list)
    done_reason: str = "stop"
    num_ctx: int | None = None
    saglayici: str = field(default="sahte", init=False)
    baglam_ayarli: bool = field(default=True, init=False)
    istemler: list[dict[str, Any]] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        _num_ctx_denetle(self.num_ctx)

    def yanitla(self, sistem, mesajlar, *, ic_ses=True, seed=None, karakter_id=None,
                deney_id=None, sabit=None) -> DiyalogYaniti:
        self.istemler.append({"sistem": sistem, "mesajlar": [dict(m) for m in mesajlar],
                              "ic_ses": ic_ses, "seed": seed, "karakter_id": karakter_id,
                              "deney_id": deney_id})
        if self.yanitlar:
            ham = self.yanitlar.pop(0)
        else:
            ozet = hashlib.sha256(json.dumps([sistem, mesajlar, seed], ensure_ascii=False)
                                  .encode("utf-8")).hexdigest()[:8]
            veri = {"yanit": f"Sahte yanıt {ozet}."}
            if ic_ses:
                veri = {"ic": f"Sahte düşünce {ozet}.", **veri}
            ham = json.dumps(veri, ensure_ascii=False)
        kesildi = self.done_reason == "length"
        cevap, ic, json_hatasi = yanit_ayristir(ham, ic_ses, kesildi)
        return DiyalogYaniti(yanit=cevap, ic=ic, ham=ham, done_reason=self.done_reason, kesildi=kesildi,
                             json_hatasi=json_hatasi, prompt_eval_count=tahmini_token(sistem, mesajlar),
                             eval_count=len(ham) // 3, sure_ms=0.0, seed=seed)


def saglayici_olustur(ad: str, model: str | None = None, **kw: Any) -> DiyalogSaglayici:
    model = model or VARSAYILAN_MODELLER.get(ad)
    if ad == "ollama":
        return OllamaDiyalog(model=model, **kw)
    if ad == "anthropic":
        return AnthropicDiyalog(model=model, **kw)
    if ad == "sahte":
        return SahteDiyalog(model=model, **kw)
    raise ValueError(f"bilinmeyen sağlayıcı: {ad!r} (ollama|anthropic|sahte)")
