"""diyalog.saglayici: istek gövdeleri, sahte urlopen ile yanıt/kesilme/hata, ölçer amac=diyalog. Ağ yok."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import pytest

from diyalog.saglayici import (
    AnthropicDiyalog,
    OllamaDiyalog,
    SahteDiyalog,
    saglayici_olustur,
    son_cumleye_kirp,
    yanit_ayristir,
    yanit_semasi,
)
from kart.uretici import ANTHROPIC_SURUM, SaglayiciHatasi
from olcer.defter import satirlar

SISTEM = "sistem istemi"
MESAJLAR = [{"role": "user", "content": "Merhaba"}]


@pytest.fixture(autouse=True)
def _gecici_db(tmp_path, monkeypatch):
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "olcer.sqlite"))
    return tmp_path / "olcer.sqlite"


@pytest.fixture(autouse=True)
def _ag_yok(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))


class _Yanit(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _sahte_urlopen(monkeypatch, govde, yakala):
    def urlopen(istek, timeout=None):
        yakala.append(istek)
        return _Yanit(json.dumps(govde).encode("utf-8"))
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)


# ---------------------------------------------------------------- şema / ayrıştırma

def test_yanit_semasi():
    assert yanit_semasi(True)["required"] == ["ic", "yanit"]
    assert yanit_semasi(False)["required"] == ["yanit"]
    assert set(yanit_semasi(False)["properties"]) == {"yanit"}


def test_yanit_ayristir_ve_kesik_kurtarma():
    assert yanit_ayristir('{"ic": "düşünce", "yanit": "Selam."}', True) == ("Selam.", "düşünce", False)
    assert yanit_ayristir('{"ic": "x", "yanit": "Selam."}', False) == ("Selam.", None, False)
    kesik = '{"ic": "Biraz yorgunum.", "yanit": "Merhaba Deniz. Bugün eczane çok kalabalıktı ve ben de'
    yanit, ic, hata = yanit_ayristir(kesik, True, kesildi=True)
    assert yanit == "Merhaba Deniz." and ic == "Biraz yorgunum." and hata is True
    assert yanit_ayristir("düz metin yanıt", True) == ("düz metin yanıt", None, True)
    assert son_cumleye_kirp("Bir. İki! Üç ve") == "Bir. İki!"
    assert son_cumleye_kirp("cümle sonu yok") == "cümle sonu yok"


# ---------------------------------------------------------------- Ollama

def test_ollama_govde():
    g = OllamaDiyalog(num_ctx=6144).istek_govdesi(SISTEM, MESAJLAR, ic_ses=True, seed=42)
    assert g["model"] == "qwen2.5:7b" and g["stream"] is False
    assert g["options"] == {"num_ctx": 6144, "num_predict": 160, "temperature": 0.7, "seed": 42}
    assert g["format"] == yanit_semasi(True)
    assert g["messages"][0] == {"role": "system", "content": SISTEM} and g["messages"][1:] == MESAJLAR
    assert OllamaDiyalog(num_ctx=6144).istek_govdesi(SISTEM, MESAJLAR, ic_ses=False)["format"] == yanit_semasi(False)
    with pytest.raises(ValueError, match="num_ctx belirlenmedi"):  # varsayılan yok: Oturum atar
        OllamaDiyalog().istek_govdesi(SISTEM, MESAJLAR)
    assert OllamaDiyalog(num_ctx=4096).istek_govdesi(SISTEM, MESAJLAR)["options"]["num_ctx"] == 4096
    for kotu in (0, 160, "8192"):
        with pytest.raises(ValueError):
            OllamaDiyalog(num_ctx=kotu)


def test_ollama_yanitla_olcer(monkeypatch, _gecici_db):
    yakala = []
    _sahte_urlopen(monkeypatch, {
        "model": "qwen2.5:7b", "done": True, "done_reason": "stop",
        "message": {"role": "assistant", "content": '{"ic": "Sakin olmalıyım.", "yanit": "Merhaba!"}'},
        "prompt_eval_count": 1200, "eval_count": 35, "total_duration": 2_500_000_000}, yakala)
    y = OllamaDiyalog(num_ctx=4096).yanitla(SISTEM, MESAJLAR, seed=7, karakter_id="k1", deney_id="D1")
    assert (y.yanit, y.ic, y.kesildi, y.json_hatasi) == ("Merhaba!", "Sakin olmalıyım.", False, False)
    assert (y.prompt_eval_count, y.eval_count, y.sure_ms, y.seed) == (1200, 35, 2500.0, 7)
    assert yakala[0].full_url == "http://localhost:11434/api/chat"
    assert json.loads(yakala[0].data)["options"]["seed"] == 7
    [r] = satirlar(_gecici_db)
    assert (r["amac"], r["saglayici"], r["model"], r["karakter_id"], r["deney_id"]) == \
        ("diyalog", "ollama", "qwen2.5:7b", "k1", "D1")
    assert (r["input_tokens"], r["output_tokens"], r["basari"]) == (1200, 35, 1)


def test_ollama_kesildi(monkeypatch):
    _sahte_urlopen(monkeypatch, {
        "model": "q", "done": True, "done_reason": "length",
        "message": {"content": '{"ic": "Hm.", "yanit": "Tamam, anladım. Şimdi şunu söyleyeyim ki'},
        "prompt_eval_count": 10, "eval_count": 160}, [])
    y = OllamaDiyalog(num_ctx=4096).yanitla(SISTEM, MESAJLAR)
    assert y.kesildi and y.done_reason == "length" and y.yanit == "Tamam, anladım."


def test_ollama_http_hatasi_olcere_basarisiz(monkeypatch, _gecici_db):
    def urlopen(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, 500, "x", {}, io.BytesIO(b'{"error":"model yok"}'))
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(SaglayiciHatasi, match="HTTP 500: model yok"):
        OllamaDiyalog(num_ctx=4096).yanitla(SISTEM, MESAJLAR, karakter_id="k1")
    [r] = satirlar(_gecici_db)
    assert r["amac"] == "diyalog" and r["basari"] == 0


# ---------------------------------------------------------------- Anthropic

def test_anthropic_govde():
    g = AnthropicDiyalog().istek_govdesi(SISTEM, MESAJLAR, ic_ses=True)
    assert g["model"] == "claude-haiku-5-5" and g["max_tokens"] == 400
    for yasak in ("temperature", "top_p", "top_k", "seed"):
        assert yasak not in g
    assert g["thinking"] == {"type": "disabled"}
    assert g["output_config"] == {"effort": "low",
                                  "format": {"type": "json_schema", "schema": yanit_semasi(True)}}
    assert g["system"] == [{"type": "text", "text": SISTEM}] and g["messages"] == MESAJLAR
    assert g["messages"][-1]["role"] == "user"  # assistant prefill yok
    assert AnthropicDiyalog().istek_govdesi(SISTEM, MESAJLAR, ic_ses=False)["output_config"]["format"][
        "schema"] == yanit_semasi(False)


def test_anthropic_anahtar_yok(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SaglayiciHatasi, match="ANTHROPIC_API_KEY"):
        AnthropicDiyalog().yanitla(SISTEM, MESAJLAR)


def _anthropic_yanit(metin, stop="end_turn"):
    return {"id": "m", "model": "claude-haiku-5-5", "stop_reason": stop,
            "content": [{"type": "text", "text": metin}],
            "usage": {"input_tokens": 1500, "output_tokens": 40}}


def test_anthropic_yanitla(monkeypatch, _gecici_db):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anahtar")
    yakala = []
    _sahte_urlopen(monkeypatch, _anthropic_yanit('{"ic": "İyi.", "yanit": "Merhaba!"}'), yakala)
    y = AnthropicDiyalog().yanitla(SISTEM, MESAJLAR, seed=99, karakter_id="k1", deney_id="D1")
    assert (y.yanit, y.ic, y.seed, y.prompt_eval_count, y.eval_count) == ("Merhaba!", "İyi.", None, 1500, 40)
    istek = yakala[0]
    assert istek.get_header("Anthropic-version") == ANTHROPIC_SURUM
    assert istek.get_header("X-api-key") == "test-anahtar"
    assert "temperature" not in json.loads(istek.data)
    [r] = satirlar(_gecici_db)
    assert (r["amac"], r["saglayici"], r["input_tokens"], r["output_tokens"]) == ("diyalog", "anthropic", 1500, 40)


def test_anthropic_refusal_ve_max_tokens(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    _sahte_urlopen(monkeypatch, _anthropic_yanit("", stop="refusal"), [])
    y = AnthropicDiyalog().yanitla(SISTEM, MESAJLAR)
    assert y.done_reason == "refusal" and y.yanit == "" and not y.kesildi
    _sahte_urlopen(monkeypatch, _anthropic_yanit('{"ic": "a", "yanit": "Bir cümle. Yarım', stop="max_tokens"), [])
    y = AnthropicDiyalog().yanitla(SISTEM, MESAJLAR)
    assert y.kesildi and y.yanit == "Bir cümle."


# ---------------------------------------------------------------- Sahte

def test_sahte_deterministik_ve_istem_kaydi(_gecici_db):
    a, b = SahteDiyalog(), SahteDiyalog()
    ya = a.yanitla(SISTEM, MESAJLAR, seed=1)
    yb = b.yanitla(SISTEM, MESAJLAR, seed=1)
    assert ya == yb and ya.ic and ya.yanit.startswith("Sahte yanıt")
    assert a.yanitla(SISTEM, MESAJLAR, seed=2).yanit != ya.yanit
    assert a.istemler[0]["sistem"] == SISTEM and a.istemler[0]["mesajlar"] == MESAJLAR
    assert SahteDiyalog().yanitla(SISTEM, MESAJLAR, ic_ses=False).ic is None
    assert satirlar(_gecici_db) == []  # sahte ölçere yazmaz


def test_saglayici_olustur():
    assert saglayici_olustur("ollama").model == "qwen2.5:7b"
    assert saglayici_olustur("anthropic").model == "claude-haiku-5-5"
    assert saglayici_olustur("ollama", "llama3.1:8b", url="http://x:1").url == "http://x:1"
    with pytest.raises(ValueError):
        saglayici_olustur("baska")
