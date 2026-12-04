"""Claude Code oturum transkriptlerinden (`*.jsonl`) kullanım içe aktarma.

Doğrulanan biçim (2026-12-03, Claude Code 2.1.31x): her satır bir JSON nesnesi; kullanım
`type == "assistant"` satırlarında `message.usage` altında (`input_tokens`, `output_tokens`,
`cache_read_input_tokens`, `cache_creation_input_tokens`), model `message.model`, kimlik
`message.id` ve üst düzeyde `requestId`. Önbellek yazma TTL kırılımı
`message.usage.cache_creation.ephemeral_5m_input_tokens` / `ephemeral_1h_input_tokens` altında
(2026-12-03 itibarıyla tüm tekil mesajlarda var ve toplamı `cache_creation_input_tokens`'a eşit);
yoksa tümü 5 dk sayılır ve satır `cache_ttl_varsayim=1` işaretlenir. Aynı yanıt, her içerik bloğu için ayrı satır olarak aynı
`message.id` ve aynı `usage` ile tekrarlanır; bu yüzden `message.id` ile tekilleştirilir.
Defterde `kaynak_anahtar = "claude_code:<message.id>"` UNIQUE olduğundan tekrar içe aktarma çift
saymaz.

Bu kullanım Claude aboneliği kapsamındadır; raporda "API eşdeğeri" olarak gösterilir.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .defter import baglan
from .sarmalayici import cache_1h

AMAC = "gelistirme_claude_code"

# Repo kökü: yazilim/olcer/claude_code.py -> parents[2]
PROJE_KOKU = Path(__file__).resolve().parents[2]


def _klasor_adi(yol: Path) -> Path:
    """Claude Code klasör adını proje yolundan türetir: sürücü harfi küçük, harf/rakam dışındaki
    her karakter '-' olur (ör. ``C:\\Users\\ad\\proje`` -> ``c--Users-ad-proje``)."""
    s = str(yol.resolve())
    if len(s) > 1 and s[1] == ":":
        s = s[0].lower() + s[1:]
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", s)


def _ust_klasor_bu_proje_mi(proje_koku: Path) -> bool:
    """Üst klasör yalnızca bu repoya yönlendiren bir AGENTS.md taşıyorsa projeye sayılır.

    Böylece repo başka bir yere (ör. ev dizinine) klonlandığında üst klasörde açılmış başka
    projelerin oturumları karışmaz.
    """
    yonlendirme = proje_koku.parent / "AGENTS.md"
    try:
        metin = yonlendirme.read_text(encoding="utf-8")
    except OSError:
        return False
    return f"{proje_koku.name}/AGENTS.md" in metin


def claude_code_klasorleri(proje_koku: Path | None = None) -> list[Path]:
    """Bu projeye ait, var olan Claude Code transkript klasörleri.

    Oturum repo kökünde ya da repoyu içeren tez klasöründe (üst klasör) başlatılmış olabilir.
    Üst klasör yalnızca ``_ust_klasor_bu_proje_mi`` doğruysa taranır. ``OLCER_CC_KOK``
    verilirse yalnızca o kullanılır.
    """
    ortam = os.environ.get("OLCER_CC_KOK")
    if ortam:
        return [Path(ortam)]
    proje_koku = proje_koku or PROJE_KOKU
    adaylar = [_klasor_adi(proje_koku)]
    if _ust_klasor_bu_proje_mi(proje_koku):
        adaylar.append(_klasor_adi(proje_koku.parent))
    return [k for k in dict.fromkeys(adaylar) if k.exists()]


def claude_code_klasoru(proje_koku: Path | None = None) -> Path:
    """Tek klasör gereken yerler için: var olan ilk aday; yoksa repo kökünün klasör adı."""
    var = claude_code_klasorleri(proje_koku)
    return var[0] if var else _klasor_adi(proje_koku or PROJE_KOKU)


@dataclass
class IceAktarmaSonucu:
    dosya: int = 0
    kullanim_satiri: int = 0  # usage içeren assistant satırı (tekrarlar dahil)
    tekil_mesaj: int = 0  # bu çalıştırmada görülen tekil mesaj
    yeni: int = 0  # deftere yeni yazılan
    zaten_vardi: int = 0
    bozuk_satir: int = 0


def _anahtar(kayit: dict, mesaj: dict) -> str | None:
    kimlik = mesaj.get("id") or kayit.get("requestId") or kayit.get("uuid")
    return f"claude_code:{kimlik}" if kimlik else None


def ice_aktar(kok: Path | str | None = None, db: Path | str | None = None) -> IceAktarmaSonucu:
    """``kok`` verilmezse ``claude_code_klasorleri()`` döndürdüğü tüm klasörler taranır."""
    koklar = [Path(kok)] if kok else claude_code_klasorleri()
    sonuc = IceAktarmaSonucu()
    gorulen: set[str] = set()
    con = baglan(db)
    try:
        dosyalar = [(k, d) for k in koklar for d in sorted(k.rglob("*.jsonl"))]
        for tarama_koku, dosya in dosyalar:
            sonuc.dosya += 1
            with open(dosya, encoding="utf-8") as f:
                for satir in f:
                    if not satir.strip():
                        continue
                    try:
                        kayit = json.loads(satir)
                    except json.JSONDecodeError:
                        sonuc.bozuk_satir += 1
                        continue
                    if not isinstance(kayit, dict) or kayit.get("type") != "assistant":
                        continue
                    mesaj = kayit.get("message")
                    if not isinstance(mesaj, dict) or not isinstance(mesaj.get("usage"), dict):
                        continue
                    sonuc.kullanim_satiri += 1
                    anahtar = _anahtar(kayit, mesaj)
                    if anahtar is None or anahtar in gorulen:
                        continue
                    gorulen.add(anahtar)
                    u = mesaj["usage"]
                    hata = kayit.get("error")
                    ek = {
                        "oturum": kayit.get("sessionId"),
                        "ajan": kayit.get("agentId"),
                        "request_id": kayit.get("requestId"),
                        "dosya": str(dosya.relative_to(tarama_koku)),
                        "api_esdegeri": True,
                    }
                    cw = int(u.get("cache_creation_input_tokens") or 0)
                    cw1h = cache_1h(u)
                    server_usage = u.get("server_tool_use")
                    web_arama = (
                        int(server_usage.get("web_search_requests") or 0)
                        if isinstance(server_usage, dict)
                        else 0
                    )
                    varsayim = 1 if (cw1h is None and cw > 0) else 0
                    vardi = con.execute(
                        "SELECT 1 FROM cagri WHERE kaynak_anahtar = ?", (anahtar,)).fetchone()
                    # Varsa yalnızca TTL kırılımını güncelle (eski şemayla aktarılmış satırların göçü).
                    cur = con.execute(
                        """INSERT INTO cagri (zaman_utc, saglayici, model, input_tokens,
                           output_tokens, cache_read_tokens, cache_write_tokens, cache_write_1h_tokens,
                           cache_ttl_varsayim, web_arama, sure_ms, amac, basari, hata, kaynak_anahtar, ek)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                           ON CONFLICT(kaynak_anahtar) DO UPDATE SET
                             cache_write_1h_tokens = excluded.cache_write_1h_tokens,
                             cache_ttl_varsayim = excluded.cache_ttl_varsayim,
                             web_arama = excluded.web_arama""",
                        (
                            kayit.get("timestamp") or "",
                            "anthropic",
                            mesaj.get("model") or "bilinmiyor",
                            int(u.get("input_tokens") or 0),
                            int(u.get("output_tokens") or 0),
                            int(u.get("cache_read_input_tokens") or 0),
                            cw,
                            int(cw1h or 0),
                            varsayim,
                            web_arama,
                            None,
                            AMAC,
                            0 if (hata or kayit.get("isApiErrorMessage")) else 1,
                            str(hata) if hata else None,
                            anahtar,
                            json.dumps(ek, ensure_ascii=False),
                        ),
                    )
                    if not vardi:
                        sonuc.yeni += 1
                    else:
                        sonuc.zaten_vardi += 1
        con.commit()
    finally:
        con.close()
    sonuc.tekil_mesaj = len(gorulen)
    return sonuc
