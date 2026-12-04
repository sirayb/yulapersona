"""SQLite kayıt defteri: her LLM çağrısı bir satır.

Varsayılan konum `yazilim/veri/olcer.sqlite`; `OLCER_DB` ortam değişkeni veya `db` parametresi
ile değiştirilebilir. Maliyet satırda saklanmaz; rapor anında `fiyatlar.json` ile hesaplanır.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

VARSAYILAN_DB = Path(__file__).resolve().parent.parent / "veri" / "olcer.sqlite"
SAGLAYICILAR = ("anthropic", "ollama", "diger")

_SEMA = """
CREATE TABLE IF NOT EXISTS cagri (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    zaman_utc          TEXT    NOT NULL,
    saglayici          TEXT    NOT NULL,
    model              TEXT    NOT NULL,
    input_tokens       INTEGER NOT NULL DEFAULT 0,
    output_tokens      INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens  INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,  -- toplam önbellek yazma
    cache_write_1h_tokens INTEGER NOT NULL DEFAULT 0,  -- toplamın 1 saatlik kısmı; kalan 5 dk
    cache_ttl_varsayim INTEGER NOT NULL DEFAULT 0,  -- 1: TTL kırılımı yoktu, tümü 5 dk sayıldı
    web_arama         INTEGER NOT NULL DEFAULT 0,
    sure_ms            REAL,
    amac               TEXT    NOT NULL,
    deney_id           TEXT,
    karakter_id        TEXT,
    basari             INTEGER NOT NULL DEFAULT 1,
    hata               TEXT,
    kaynak_anahtar     TEXT UNIQUE,
    ek                 TEXT
);
CREATE INDEX IF NOT EXISTS ix_cagri_zaman ON cagri(zaman_utc);
"""


def db_yolu(db: Path | str | None = None) -> Path:
    if db is not None:
        return Path(db)
    env = os.environ.get("OLCER_DB")
    return Path(env) if env else VARSAYILAN_DB


def baglan(db: Path | str | None = None) -> sqlite3.Connection:
    yol = db_yolu(db)
    yol.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(yol)
    con.row_factory = sqlite3.Row
    con.executescript(_SEMA)
    sutunlar = {r["name"] for r in con.execute("PRAGMA table_info(cagri)")}
    for ad in ("cache_write_1h_tokens", "cache_ttl_varsayim", "web_arama"):  # eski defter göçü
        if ad not in sutunlar:
            con.execute(f"ALTER TABLE cagri ADD COLUMN {ad} INTEGER NOT NULL DEFAULT 0")
    return con


def simdi_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def kaydet(
    *,
    saglayici: str,
    model: str,
    amac: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    cache_write_1h_tokens: int | None = None,
    web_arama: int = 0,
    sure_ms: float | None = None,
    deney_id: str | None = None,
    karakter_id: str | None = None,
    basari: bool = True,
    hata: str | None = None,
    zaman_utc: str | None = None,
    kaynak_anahtar: str | None = None,
    ek: dict | None = None,
    db: Path | str | None = None,
    con: sqlite3.Connection | None = None,
) -> bool:
    """Bir LLM çağrısını kaydeder. `kaynak_anahtar` daha önce kaydedilmişse yazmaz, False döner.

    `cache_write_1h_tokens` None ise (TTL kırılımı bilinmiyor) önbellek yazmanın tümü 5 dk sayılır
    ve satır `cache_ttl_varsayim=1` ile işaretlenir."""
    if saglayici not in SAGLAYICILAR:
        raise ValueError(f"saglayici {SAGLAYICILAR} içinden olmalı: {saglayici!r}")
    if not amac:
        raise ValueError("amac etiketi boş olamaz")
    kapat = con is None
    con = con or baglan(db)
    try:
        cur = con.execute(
            """INSERT OR IGNORE INTO cagri (zaman_utc, saglayici, model, input_tokens, output_tokens,
               cache_read_tokens, cache_write_tokens, cache_write_1h_tokens, cache_ttl_varsayim,
               web_arama, sure_ms, amac, deney_id, karakter_id, basari, hata, kaynak_anahtar, ek)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                zaman_utc or simdi_utc(),
                saglayici,
                model,
                int(input_tokens or 0),
                int(output_tokens or 0),
                int(cache_read_tokens or 0),
                int(cache_write_tokens or 0),
                int(cache_write_1h_tokens or 0),
                1 if (cache_write_1h_tokens is None and (cache_write_tokens or 0) > 0) else 0,
                int(web_arama or 0),
                sure_ms,
                amac,
                deney_id,
                karakter_id,
                1 if basari else 0,
                hata,
                kaynak_anahtar,
                json.dumps(ek, ensure_ascii=False) if ek else None,
            ),
        )
        if kapat:
            con.commit()
        return cur.rowcount == 1
    finally:
        if kapat:
            con.close()


def satirlar(
    db: Path | str | None = None, *, amac: str | None = None, model: str | None = None
) -> list[sqlite3.Row]:
    con = baglan(db)
    try:
        sorgu = "SELECT * FROM cagri WHERE 1=1"
        parametre: list = []
        if amac:
            sorgu += " AND amac = ?"
            parametre.append(amac)
        if model:
            sorgu += " AND model = ?"
            parametre.append(model)
        return con.execute(sorgu + " ORDER BY zaman_utc", parametre).fetchall()
    finally:
        con.close()
