"""olcer: Claude Code transkript içe aktarma ve tekilleştirme (sahte jsonl)."""

from __future__ import annotations

import json

from olcer.claude_code import AMAC, ice_aktar
from olcer.defter import satirlar


def _asistan(mid, req, model="claude-sonnet-5-5", inp=2, out=10, cr=100, cw=50, ts="2026-11-08T14:12:32.809Z",
             h1=None, **ek):
    return {
        "type": "assistant",
        "requestId": req,
        "timestamp": ts,
        "sessionId": "s1",
        "uuid": f"u-{mid}-{req}",
        "message": {
            "model": model,
            "id": mid,
            "role": "assistant",
            "content": [],
            "usage": {"input_tokens": inp, "cache_creation_input_tokens": cw,
                      "cache_read_input_tokens": cr, "output_tokens": out,
                      **({"cache_creation": {"ephemeral_5m_input_tokens": cw - h1,
                                             "ephemeral_1h_input_tokens": h1}} if h1 is not None else {})},
        },
        **ek,
    }


def _yaz(yol, kayitlar, bozuk=False):
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        for k in kayitlar:
            f.write(json.dumps(k) + "\n")
        if bozuk:
            f.write("{yarım satır\n")


def _kok(tmp_path):
    kok = tmp_path / "proje"
    # aynı mesaj iki içerik bloğu olarak tekrarlanıyor
    _yaz(kok / "oturum1.jsonl", [
        {"type": "user", "message": {"role": "user", "content": "x"}},
        _asistan("msg_A", "req_A", h1=30),
        _asistan("msg_A", "req_A", h1=30),
        _asistan("msg_B", "req_B", model="claude-opus-5-5", inp=5, out=7, cr=0, cw=0),
        {"type": "cost-state", "totalCostUSD": 1.0},
    ], bozuk=True)
    # alt ajan transkripti (alt klasör)
    _yaz(kok / "oturum1" / "subagents" / "agent-x.jsonl", [
        _asistan("msg_C", "req_C", model="claude-haiku-5-5", agentId="ax"),
        _asistan("msg_C", "req_C", model="claude-haiku-5-5", agentId="ax"),
    ])
    return kok


def test_tekillestirme_ve_alt_klasor(tmp_path):
    kok, db = _kok(tmp_path), tmp_path / "o.sqlite"
    s = ice_aktar(kok, db)
    assert s.dosya == 2
    assert s.kullanim_satiri == 5
    assert s.tekil_mesaj == 3 and s.yeni == 3
    assert s.bozuk_satir == 1
    rows = {r["kaynak_anahtar"]: r for r in satirlar(db)}
    assert set(rows) == {"claude_code:msg_A", "claude_code:msg_B", "claude_code:msg_C"}
    a = rows["claude_code:msg_A"]
    assert (a["input_tokens"], a["output_tokens"], a["cache_read_tokens"], a["cache_write_tokens"]) == (2, 10, 100, 50)
    assert a["amac"] == AMAC and a["saglayici"] == "anthropic"
    assert (a["cache_write_1h_tokens"], a["cache_ttl_varsayim"]) == (30, 0)
    c = rows["claude_code:msg_C"]  # kırılım yok -> tümü 5dk varsayımı
    assert (c["cache_write_1h_tokens"], c["cache_ttl_varsayim"]) == (0, 1)
    assert a["zaman_utc"] == "2026-11-08T14:12:32.809Z"
    assert json.loads(rows["claude_code:msg_C"]["ek"])["ajan"] == "ax"


def test_tekrar_ice_aktarma_cift_saymaz(tmp_path):
    kok, db = _kok(tmp_path), tmp_path / "o.sqlite"
    ice_aktar(kok, db)
    s2 = ice_aktar(kok, db)
    assert s2.yeni == 0 and s2.zaten_vardi == 3
    assert len(satirlar(db)) == 3


def test_yeni_mesaj_eklenince_yalniz_o_yazilir(tmp_path):
    kok, db = _kok(tmp_path), tmp_path / "o.sqlite"
    ice_aktar(kok, db)
    with open(kok / "oturum1.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(_asistan("msg_D", "req_D")) + "\n")
    s = ice_aktar(kok, db)
    assert s.yeni == 1 and len(satirlar(db)) == 4


def test_api_hata_mesaji_basarisiz_isaretlenir(tmp_path):
    kok, db = tmp_path / "p", tmp_path / "o.sqlite"
    hata = _asistan("msg_E", None, model="<synthetic>", inp=0, out=0, cr=0, cw=0,
                    error="authentication_failed", isApiErrorMessage=True)
    _yaz(kok / "a.jsonl", [hata])
    ice_aktar(kok, db)
    (r,) = satirlar(db)
    assert r["basari"] == 0 and r["hata"] == "authentication_failed"
