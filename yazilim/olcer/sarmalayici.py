"""Sağlayıcı yanıtlarından kullanım (token, süre) okuma ve kaydetme yardımcıları.

`anthropic` paketi import edilmez: yanıt nesnesinin özniteliği ya da dict anahtarı okunur.
"""

from __future__ import annotations

import json
import time
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from .defter import kaydet


def _al(nesne: Any, ad: str, varsayilan: Any = None) -> Any:
    """dict anahtarı veya nesne özniteliği."""
    if nesne is None:
        return varsayilan
    if isinstance(nesne, dict):
        return nesne.get(ad, varsayilan)
    return getattr(nesne, ad, varsayilan)


def ollama_kullanim(yanit: dict) -> dict:
    """Ollama `/api/generate` veya `/api/chat` yanıtı (akışta son parça, `done: true`).

    prompt_eval_count -> input_tokens, eval_count -> output_tokens,
    total_duration (nanosaniye) -> sure_ms.
    """
    sure_ns = _al(yanit, "total_duration")
    return {
        "model": _al(yanit, "model") or "bilinmiyor",
        "input_tokens": int(_al(yanit, "prompt_eval_count") or 0),
        "output_tokens": int(_al(yanit, "eval_count") or 0),
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
        "sure_ms": (sure_ns / 1_000_000) if sure_ns is not None else None,
    }


def anthropic_kullanim(yanit: Any) -> dict:
    """Anthropic Messages yanıtı (SDK nesnesi veya dict): `usage.*` alanları."""
    usage = _al(yanit, "usage")
    if usage is None:
        raise ValueError("yanıtta usage alanı yok")
    return {
        "model": _al(yanit, "model") or "bilinmiyor",
        "input_tokens": int(_al(usage, "input_tokens") or 0),
        "output_tokens": int(_al(usage, "output_tokens") or 0),
        "cache_read_tokens": int(_al(usage, "cache_read_input_tokens") or 0),
        "cache_write_tokens": int(_al(usage, "cache_creation_input_tokens") or 0),
        "cache_write_1h_tokens": cache_1h(usage),
        "web_arama": int(_al(_al(usage, "server_tool_use"), "web_search_requests") or 0),
        "sure_ms": None,
    }


def cache_1h(usage: Any) -> int | None:
    """`usage.cache_creation.ephemeral_1h_input_tokens`; kırılım yoksa None (tümü 5 dk varsayılır)."""
    kirilim = _al(usage, "cache_creation")
    if kirilim is None:
        return None
    deger = _al(kirilim, "ephemeral_1h_input_tokens")
    return int(deger) if deger is not None else None


_AYRISTIRICI = {"ollama": ollama_kullanim, "anthropic": anthropic_kullanim}


def kaydet_yanit(
    saglayici: str,
    yanit: Any,
    amac: str,
    *,
    sure_ms: float | None = None,
    deney_id: str | None = None,
    karakter_id: str | None = None,
    db: Path | str | None = None,
) -> dict:
    """Yanıtı ayrıştırıp kaydeder; ayrıştırılan kullanımı döner.
    Yanıtta süre varsa (Ollama total_duration) o, yoksa verilen `sure_ms` kullanılır."""
    k = _AYRISTIRICI[saglayici](yanit)
    if k["sure_ms"] is None:
        k["sure_ms"] = sure_ms
    kaydet(saglayici=saglayici, amac=amac, deney_id=deney_id, karakter_id=karakter_id, db=db, **k)
    return k


def kaydet_ollama(yanit: dict, amac: str, **kw) -> dict:
    return kaydet_yanit("ollama", yanit, amac, **kw)


def kaydet_anthropic(yanit: Any, amac: str, **kw) -> dict:
    return kaydet_yanit("anthropic", yanit, amac, **kw)


@dataclass
class Olcum:
    saglayici: str
    amac: str
    model: str | None = None
    deney_id: str | None = None
    karakter_id: str | None = None
    _yanit: Any = field(default=None, repr=False)

    def yanit(self, yanit: Any) -> Any:
        """Blok içinde alınan yanıtı bildirir; yanıtı aynen geri döner."""
        self._yanit = yanit
        return yanit


@contextmanager
def olc(
    saglayici: str,
    amac: str,
    *,
    model: str | None = None,
    deney_id: str | None = None,
    karakter_id: str | None = None,
    db: Path | str | None = None,
) -> Iterator[Olcum]:
    """Çağrıyı saran bağlam yöneticisi. Duvar saati süresini ölçer; blokta `o.yanit(r)` ile verilen
    yanıttan token sayılarını okur. İstisna olursa satır `basari=0` ve hata metniyle yazılır,
    istisna yeniden fırlatılır.

        with olc("ollama", "diyalog", karakter_id="k1") as o:
            r = o.yanit(istemci_cagrisi(...))
    """
    o = Olcum(saglayici, amac, model, deney_id, karakter_id)
    t0 = time.perf_counter()
    hata: str | None = None
    ayrisma_hatasi: Exception | None = None
    cagridan_hata = False
    try:
        yield o
    except BaseException as e:
        cagridan_hata = True
        hata = f"{type(e).__name__}: {e}"
        raise
    finally:
        duvar_ms = (time.perf_counter() - t0) * 1000
        if o._yanit is not None and hata is None:
            try:
                k = _AYRISTIRICI[saglayici](o._yanit)
                if k["sure_ms"] is None:
                    k["sure_ms"] = duvar_ms
                if model and k["model"] == "bilinmiyor":
                    k["model"] = model
            except Exception as e:
                ayrisma_hatasi = e
                hata = f"{type(e).__name__}: {e}"
                k = {"model": model or "bilinmiyor", "sure_ms": duvar_ms}
        else:
            k = {"model": model or "bilinmiyor", "sure_ms": duvar_ms}
            if hata is None:
                hata = "yanıt bildirilmedi (o.yanit çağrılmadı)"
        try:
            kaydet(
                saglayici=saglayici,
                amac=amac,
                deney_id=deney_id,
                karakter_id=karakter_id,
                basari=hata is None,
                hata=hata,
                db=db,
                **k,
            )
        except Exception:
            if not cagridan_hata and ayrisma_hatasi is None:
                raise
        if ayrisma_hatasi is not None:
            raise ayrisma_hatasi


def ollama_uret(
    model: str,
    prompt: str,
    amac: str,
    *,
    url: str = "http://localhost:11434",
    zaman_asimi: float = 120,
    deney_id: str | None = None,
    karakter_id: str | None = None,
    db: Path | str | None = None,
    **secenekler: Any,
) -> dict:
    """Yerel Ollama `/api/generate` (stream=false) çağrısı yapar ve kaydeder; yanıt dict'ini döner."""
    govde = {"model": model, "prompt": prompt, "stream": False, **secenekler}
    istek = urllib.request.Request(
        url.rstrip("/") + "/api/generate",
        data=json.dumps(govde).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with olc("ollama", amac, model=model, deney_id=deney_id, karakter_id=karakter_id, db=db) as o:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
            return o.yanit(json.loads(r.read().decode("utf-8")))
