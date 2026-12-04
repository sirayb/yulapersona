"""olcer: Ollama / Anthropic yanıt ayrıştırma ve kaydetme (sahte yanıtlar, ağ yok)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from olcer import (
    anthropic_kullanim,
    kaydet,
    kaydet_anthropic,
    kaydet_ollama,
    olc,
    ollama_kullanim,
)
from olcer.defter import satirlar

OLLAMA_GENERATE = {
    "model": "llama3.2:3b",
    "created_at": "2026-12-03T10:00:00Z",
    "response": "Merhaba",
    "done": True,
    "total_duration": 1_234_567_890,
    "load_duration": 1000,
    "prompt_eval_count": 26,
    "prompt_eval_duration": 1000,
    "eval_count": 12,
    "eval_duration": 1000,
}

OLLAMA_CHAT = {
    "model": "qwen2.5:7b",
    "message": {"role": "assistant", "content": "Selam"},
    "done": True,
    "total_duration": 500_000_000,
    "prompt_eval_count": 40,
    "eval_count": 7,
}

ANTHROPIC_DICT = {
    "id": "msg_1",
    "model": "claude-sonnet-5-5",
    "usage": {
        "input_tokens": 100,
        "output_tokens": 50,
        "cache_read_input_tokens": 1000,
        "cache_creation_input_tokens": 200,
    },
}


@pytest.fixture
def db(tmp_path):
    return tmp_path / "olcer.sqlite"


def test_ollama_generate():
    k = ollama_kullanim(OLLAMA_GENERATE)
    assert k["model"] == "llama3.2:3b"
    assert (k["input_tokens"], k["output_tokens"]) == (26, 12)
    assert k["sure_ms"] == pytest.approx(1234.56789)


def test_ollama_chat():
    k = ollama_kullanim(OLLAMA_CHAT)
    assert (k["input_tokens"], k["output_tokens"], k["sure_ms"]) == (40, 7, 500.0)


def test_ollama_eksik_alanlar():
    # önbellekten gelen istemde prompt_eval_count bulunmayabilir
    k = ollama_kullanim({"model": "m", "eval_count": 3})
    assert k["input_tokens"] == 0 and k["output_tokens"] == 3 and k["sure_ms"] is None


def test_anthropic_dict():
    k = anthropic_kullanim(ANTHROPIC_DICT)
    assert (k["input_tokens"], k["output_tokens"], k["cache_read_tokens"], k["cache_write_tokens"]) == (
        100, 50, 1000, 200)
    assert k["model"] == "claude-sonnet-5-5"


def test_anthropic_nesne_ve_none_cache():
    # SDK nesnesine benzer: öznitelik erişimi, cache alanları None olabilir
    yanit = SimpleNamespace(
        model="claude-haiku-5-5",
        usage=SimpleNamespace(input_tokens=5, output_tokens=6, cache_read_input_tokens=None,
                              cache_creation_input_tokens=None),
    )
    k = anthropic_kullanim(yanit)
    assert (k["input_tokens"], k["output_tokens"], k["cache_read_tokens"], k["cache_write_tokens"]) == (5, 6, 0, 0)


def test_anthropic_usage_yok():
    with pytest.raises(ValueError):
        anthropic_kullanim({"model": "x"})


def test_kaydet_yardimcilari(db):
    kaydet_ollama(OLLAMA_GENERATE, "diyalog", karakter_id="k1", db=db)
    kaydet_anthropic(ANTHROPIC_DICT, "kart_uretimi", sure_ms=321.0, deney_id="D1", db=db)
    s = satirlar(db)
    assert len(s) == 2
    o, a = s
    assert (o["saglayici"], o["model"], o["input_tokens"], o["output_tokens"], o["karakter_id"]) == (
        "ollama", "llama3.2:3b", 26, 12, "k1")
    assert (a["saglayici"], a["cache_read_tokens"], a["cache_write_tokens"], a["sure_ms"], a["deney_id"]) == (
        "anthropic", 1000, 200, 321.0, "D1")
    assert a["zaman_utc"].endswith("Z")


def test_olc_basarili(db):
    with olc("anthropic", "puanlama", db=db) as o:
        o.yanit(ANTHROPIC_DICT)
    (s,) = satirlar(db)
    assert s["basari"] == 1 and s["hata"] is None and s["sure_ms"] >= 0
    assert s["input_tokens"] == 100


def test_olc_hata_kaydeder_ve_firlatir(db):
    with pytest.raises(RuntimeError):
        with olc("ollama", "diyalog", model="llama3.2:3b", db=db):
            raise RuntimeError("bağlantı yok")
    (s,) = satirlar(db)
    assert s["basari"] == 0 and "bağlantı yok" in s["hata"]
    assert s["model"] == "llama3.2:3b" and s["input_tokens"] == 0


def test_kaydet_dogrulama(db):
    with pytest.raises(ValueError):
        kaydet(saglayici="openai", model="x", amac="a", db=db)
    with pytest.raises(ValueError):
        kaydet(saglayici="diger", model="x", amac="", db=db)


def test_kaynak_anahtar_tekil(db):
    assert kaydet(saglayici="diger", model="x", amac="a", kaynak_anahtar="k", db=db)
    assert not kaydet(saglayici="diger", model="x", amac="a", kaynak_anahtar="k", db=db)
    assert len(satirlar(db)) == 1
