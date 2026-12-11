"""Diyalog SQLite deposu (ana kayıt). Ölçer defterinden ayrıdır.

Varsayılan konum `yazilim/veri/diyalog.sqlite` (git dışı); `DIYALOG_DB` ortam değişkeni veya `db`
parametresiyle değiştirilir. Kayıtta duvar saati zamanı tutulmaz: aynı girdi + seed + sahte
sağlayıcıyla iki koşu bayt düzeyinde aynı veritabanı içeriğini üretir (süre ölçümü ölçerdedir).
Olay ve ilişki `deney_id` ile kapsamlanır: farklı deneyler birbirinin belleğini görmez.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from durum.modeller import GunlukDurum, PADKatki, PAD

from .iliski import Iliski
from .olay import Olay

VARSAYILAN_DB = Path(__file__).resolve().parent.parent / "veri" / "diyalog.sqlite"

# Latin dışı yazı ölçümü ve tek yeniden deneme (diyalog.dongu); NULL = ölçülmedi.
YENIDEN_DENEME_SUTUNLARI: tuple[tuple[str, str], ...] = (
    ("yabanci_yazi", "INTEGER"), ("yeniden_deneme", "INTEGER"), ("atilan_yanit", "TEXT"),
    ("atilan_prompt_eval_count", "INTEGER"), ("atilan_eval_count", "INTEGER"), ("atilan_sure_ms", "REAL"),
)
# Diyalog tetiği (diyalog.tetik): turun tetiklenen konuları, ev/cisimleri ve isteme eklenen ham
# satırlar (JSON). NULL = tetik kapalı, atlanan tur ya da sütundan önceki satır.
TETIK_SUTUNLARI: tuple[tuple[str, str], ...] = (("tetik_json", "TEXT"),)

_SEMA = """
CREATE TABLE IF NOT EXISTS karakter (
    id TEXT PRIMARY KEY, kart_yolu TEXT NOT NULL, kart_hash TEXT NOT NULL, dogum_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kisi (
    id TEXT PRIMARY KEY, ad TEXT NOT NULL, dogum_json TEXT
);
CREATE TABLE IF NOT EXISTS gunluk_durum (
    karakter_id TEXT NOT NULL, gun TEXT NOT NULL, p REAL NOT NULL, a REAL NOT NULL, d REAL NOT NULL,
    kural_surumu TEXT NOT NULL, katkilar_json TEXT NOT NULL,
    PRIMARY KEY (karakter_id, gun)
);
CREATE TABLE IF NOT EXISTS oturum (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    karakter_id TEXT NOT NULL, kisi_id TEXT NOT NULL, gun TEXT NOT NULL,
    deney_id TEXT NOT NULL DEFAULT '', kosul_json TEXT NOT NULL,
    saglayici TEXT NOT NULL, model TEXT NOT NULL, num_ctx INTEGER,
    istem_surumu TEXT NOT NULL, kural_surumu TEXT NOT NULL,
    kart_hash TEXT,                              -- oturum açılırken kartın özeti (devamda denetlenir)
    UNIQUE (karakter_id, kisi_id, gun, deney_id)
);
CREATE TABLE IF NOT EXISTS tur (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    oturum_id INTEGER NOT NULL REFERENCES oturum(id), sira INTEGER NOT NULL,
    kullanici_metni TEXT NOT NULL, uyaran TEXT NOT NULL, ic_ses TEXT, yanit TEXT NOT NULL,
    p REAL NOT NULL, a REAL NOT NULL, d REAL NOT NULL,          -- anlık PAD
    dp REAL NOT NULL, da REAL NOT NULL, dd REAL NOT NULL,       -- kayma Δ_t (devam için)
    istem_metni TEXT NOT NULL, istem_hash TEXT NOT NULL, tahmini_token INTEGER, atilan_tur INTEGER,
    prompt_eval_count INTEGER, eval_count INTEGER, sure_ms REAL, done_reason TEXT,
    kesildi INTEGER NOT NULL DEFAULT 0, json_hatasi INTEGER NOT NULL DEFAULT 0, seed INTEGER,
    geri_cagrilan_json TEXT NOT NULL, sizinti_json TEXT NOT NULL,
    yabanci_sozcuk INTEGER NOT NULL DEFAULT 0,   -- yanıt + iç ses (ölçüm; engelleme yok)
    atlandi INTEGER NOT NULL DEFAULT 0,          -- istem taştı, tur modele gönderilmedi
    -- yalnız yanıt (iç ses hariç), diyalog.sizinti; NULL = ölçülmedi (atlanan/boş yanıt, eski satır)
    sizinti_teknik INTEGER, sizinti_gunes_burcu INTEGER, sizinti_yanlis_burc INTEGER,
    sizinti_ayrinti_json TEXT,
    prompt_eval_duration_ms REAL, eval_duration_ms REAL,   -- Ollama (önek önbelleği göstergesi)
    cache_read_input_tokens INTEGER,                        -- Anthropic usage
    -- Latin dışı yazı (CJK, Kiril, …; diyalog.yabanci) yalnız kabul edilen yanıtta. Yanıtta varsa tur
    -- bir kez yeniden üretilir: yeniden_deneme 0/1, atılan ilk yanıt ve onun token/süre sayıları
    -- atilan_* (prompt_eval_count/eval_count/sure_ms kabul edilenin; tur toplamı = ikisinin toplamı).
    -- NULL = ölçülmedi (eski satır, atlanan tur; yabanci_yazi boş yanıtta da NULL).
    yabanci_yazi INTEGER, yeniden_deneme INTEGER, atilan_yanit TEXT,
    atilan_prompt_eval_count INTEGER, atilan_eval_count INTEGER, atilan_sure_ms REAL,
    -- tetik koşulu (diyalog.tetik): konular, evler, cisimler, eklenen satırlar; NULL = tetik kapalı
    tetik_json TEXT,
    UNIQUE (oturum_id, sira)
);
CREATE TABLE IF NOT EXISTS olay (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    karakter_id TEXT NOT NULL, kisi_id TEXT NOT NULL, deney_id TEXT NOT NULL DEFAULT '',
    gun TEXT NOT NULL, tur_sira INTEGER NOT NULL, ozet TEXT NOT NULL, anahtarlar_json TEXT NOT NULL,
    uyaran TEXT NOT NULL, onem REAL NOT NULL, dp REAL NOT NULL, da REAL NOT NULL, dd REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_olay_kisi ON olay(karakter_id, kisi_id, deney_id);
CREATE TABLE IF NOT EXISTS iliski (
    karakter_id TEXT NOT NULL, kisi_id TEXT NOT NULL, deney_id TEXT NOT NULL DEFAULT '',
    guven REAL NOT NULL, yakinlik REAL NOT NULL, kaynak TEXT NOT NULL, son_gun TEXT NOT NULL,
    PRIMARY KEY (karakter_id, kisi_id, deney_id)
);
CREATE TABLE IF NOT EXISTS iliski_gecmis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    karakter_id TEXT NOT NULL, kisi_id TEXT NOT NULL, deney_id TEXT NOT NULL DEFAULT '',
    oturum_id INTEGER, tur_sira INTEGER, gun TEXT NOT NULL,
    guven REAL NOT NULL, yakinlik REAL NOT NULL, neden TEXT NOT NULL
);
"""


def db_yolu(db: Path | str | None = None) -> Path:
    if db is not None:
        return Path(db)
    env = os.environ.get("DIYALOG_DB")
    return Path(env) if env else VARSAYILAN_DB


def _json(veri: Any) -> str:
    return json.dumps(veri, ensure_ascii=False, sort_keys=True)


class Depo:
    def __init__(self, db: Path | str | None = None):
        self.yol = db_yolu(db)
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.yol)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(_SEMA)
        self._sutun_ekle("tur", "yabanci_sozcuk", "INTEGER NOT NULL DEFAULT 0")
        self._sutun_ekle("tur", "atlandi", "INTEGER NOT NULL DEFAULT 0")
        self._sutun_ekle("oturum", "kart_hash", "TEXT")
        for sutun, tanim in (("sizinti_teknik", "INTEGER"), ("sizinti_gunes_burcu", "INTEGER"),
                             ("sizinti_yanlis_burc", "INTEGER"), ("sizinti_ayrinti_json", "TEXT"),
                             ("prompt_eval_duration_ms", "REAL"), ("eval_duration_ms", "REAL"),
                             ("cache_read_input_tokens", "INTEGER")):
            self._sutun_ekle("tur", sutun, tanim)
        for sutun in ("sizinti_teknik", "sizinti_gunes_burcu"):
            self._null_kabul_et("tur", sutun)
        self._sutunlar_ekle("tur", YENIDEN_DENEME_SUTUNLARI)
        self._sutunlar_ekle("tur", TETIK_SUTUNLARI)

    def _sutunlar_ekle(self, tablo: str, sutunlar: tuple[tuple[str, str], ...]) -> None:
        """Eksik sütunları tek işlemde ekler: yarıda kalırsa hiçbiri eklenmez. Eski satırlarda NULL
        (= ölçülmedi)."""
        var = {r["name"] for r in self.con.execute(f"PRAGMA table_info({tablo})")}
        eksik = [(s, t) for s, t in sutunlar if s not in var]
        if not eksik:
            return
        self.con.commit()
        self.con.execute("BEGIN")
        try:
            for sutun, tanim in eksik:
                self.con.execute(f"ALTER TABLE {tablo} ADD COLUMN {sutun} {tanim}")
        except BaseException:
            self.con.rollback()
            raise
        self.con.commit()

    def _null_kabul_et(self, tablo: str, sutun: str) -> None:
        """Tur 4 veritabanlarında `NOT NULL DEFAULT 0` eklenmiş sayaç sütununu NULL kabul eder hâle
        getirir (değerler korunur). Ölçülmemiş satırlar (sizinti_ayrinti_json NULL: göçte eklenen,
        atlanan ya da boş yanıtlı) NULL yapılır: ölçülmemiş ≠ 0."""
        bilgi = {r["name"]: r for r in self.con.execute(f"PRAGMA table_info({tablo})")}
        if sutun not in bilgi or not bilgi[sutun]["notnull"]:
            return
        gecici = f"{sutun}__gocu"
        self.con.commit()
        self.con.execute("BEGIN")  # göç tek işlem: yarıda kalırsa hiçbir adım kalıcı olmaz
        try:
            if gecici in bilgi:  # eski sürümden yarım kalmış göç
                self.con.execute(f"ALTER TABLE {tablo} DROP COLUMN {gecici}")
            self._null_gocu_adimlari(tablo, sutun, gecici)
        except BaseException:
            self.con.rollback()
            raise
        self.con.commit()

    def _null_gocu_adimlari(self, tablo: str, sutun: str, gecici: str) -> None:
        self.con.execute(f"ALTER TABLE {tablo} ADD COLUMN {gecici} INTEGER")
        self.con.execute(f"UPDATE {tablo} SET {gecici} = CASE WHEN sizinti_ayrinti_json IS NULL "
                         f"OR atlandi = 1 OR yanit IS NULL OR yanit = '' THEN NULL ELSE {sutun} END")
        self.con.execute(f"ALTER TABLE {tablo} DROP COLUMN {sutun}")
        self.con.execute(f"ALTER TABLE {tablo} RENAME COLUMN {gecici} TO {sutun}")

    def _sutun_ekle(self, tablo: str, sutun: str, tanim: str) -> None:
        """Eski veritabanlarında sonradan eklenen sütunu (varsa atlayarak) ekler."""
        var = {r["name"] for r in self.con.execute(f"PRAGMA table_info({tablo})")}
        if sutun not in var:
            self.con.execute(f"ALTER TABLE {tablo} ADD COLUMN {sutun} {tanim}")
            self.con.commit()

    def kapat(self) -> None:
        self.con.close()

    def __enter__(self) -> "Depo":
        return self

    def __exit__(self, *_: Any) -> None:
        self.kapat()

    def commit(self) -> None:
        self.con.commit()

    # ------------------------------------------------------------ karakter / kişi

    def karakter_kaydet(self, karakter_id: str, kart_yolu: str, kart_hash: str, dogum_json: str) -> None:
        self.con.execute(
            "INSERT INTO karakter (id, kart_yolu, kart_hash, dogum_json) VALUES (?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET kart_yolu=excluded.kart_yolu, kart_hash=excluded.kart_hash, "
            "dogum_json=excluded.dogum_json",
            (karakter_id, kart_yolu, kart_hash, dogum_json))
        self.con.commit()

    def kisi_kaydet(self, kisi_id: str, ad: str | None = None) -> str:
        """Kişiyi yoksa ekler; adını döner (ad verilmemişse ve kişi yoksa ad = kimlik)."""
        satir = self.con.execute("SELECT ad FROM kisi WHERE id=?", (kisi_id,)).fetchone()
        if satir is None:
            self.con.execute("INSERT INTO kisi (id, ad) VALUES (?,?)", (kisi_id, ad or kisi_id))
            self.con.commit()
            return ad or kisi_id
        if ad and ad != satir["ad"]:
            self.con.execute("UPDATE kisi SET ad=? WHERE id=?", (ad, kisi_id))
            self.con.commit()
            return ad
        return satir["ad"]

    # ------------------------------------------------------------ günlük durum

    def gunluk_getir(self, karakter_id: str, gun: dt.date) -> GunlukDurum | None:
        r = self.con.execute("SELECT * FROM gunluk_durum WHERE karakter_id=? AND gun=?",
                             (karakter_id, gun.isoformat())).fetchone()
        if r is None:
            return None
        return GunlukDurum(karakter_id=karakter_id, gun=gun, pad=PAD(p=r["p"], a=r["a"], d=r["d"]),
                           katkilar=[PADKatki(**k) for k in json.loads(r["katkilar_json"])],
                           kural_surumu=r["kural_surumu"])

    def gunluk_kaydet(self, gd: GunlukDurum) -> None:
        self.con.execute(
            "INSERT OR REPLACE INTO gunluk_durum VALUES (?,?,?,?,?,?,?)",
            (gd.karakter_id, gd.gun.isoformat(), gd.pad.p, gd.pad.a, gd.pad.d, gd.kural_surumu,
             _json([k.model_dump(mode="json") for k in gd.katkilar])))
        self.con.commit()

    # ------------------------------------------------------------ oturum / tur

    def oturum_bul(self, karakter_id: str, kisi_id: str, gun: dt.date, deney_id: str) -> sqlite3.Row | None:
        return self.con.execute(
            "SELECT * FROM oturum WHERE karakter_id=? AND kisi_id=? AND gun=? AND deney_id=?",
            (karakter_id, kisi_id, gun.isoformat(), deney_id)).fetchone()

    def oturum_ac(self, *, karakter_id: str, kisi_id: str, gun: dt.date, deney_id: str,
                  kosul: dict, saglayici: str, model: str, num_ctx: int | None,
                  istem_surumu: str, kural_surumu: str, kart_hash: str | None = None) -> int:
        cur = self.con.execute(
            "INSERT INTO oturum (karakter_id, kisi_id, gun, deney_id, kosul_json, saglayici, model, "
            "num_ctx, istem_surumu, kural_surumu, kart_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (karakter_id, kisi_id, gun.isoformat(), deney_id, _json(kosul), saglayici, model, num_ctx,
             istem_surumu, kural_surumu, kart_hash))
        self.con.commit()
        return int(cur.lastrowid)

    def turlar(self, oturum_id: int) -> list[sqlite3.Row]:
        return self.con.execute("SELECT * FROM tur WHERE oturum_id=? ORDER BY sira",
                                (oturum_id,)).fetchall()

    def tur_ekle(self, kayit: dict[str, Any]) -> int:
        """Tur satırını ekler (commit yok: çağıran tur sonunda `commit` eder)."""
        sutunlar = list(kayit)
        cur = self.con.execute(
            f"INSERT INTO tur ({', '.join(sutunlar)}) VALUES ({', '.join('?' * len(sutunlar))})",
            [kayit[s] for s in sutunlar])
        return int(cur.lastrowid)

    # ------------------------------------------------------------ olay

    def olay_ekle(self, o: Olay) -> int:
        cur = self.con.execute(
            "INSERT INTO olay (karakter_id, kisi_id, deney_id, gun, tur_sira, ozet, anahtarlar_json, "
            "uyaran, onem, dp, da, dd) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (o.karakter_id, o.kisi_id, o.deney_id, o.gun.isoformat(), o.tur_sira, o.ozet,
             _json(o.anahtarlar), o.uyaran, o.onem, *o.dpad))
        return int(cur.lastrowid)

    def olaylar(self, karakter_id: str, kisi_id: str, deney_id: str) -> list[Olay]:
        satirlar = self.con.execute(
            "SELECT * FROM olay WHERE karakter_id=? AND kisi_id=? AND deney_id=? ORDER BY id",
            (karakter_id, kisi_id, deney_id)).fetchall()
        return [Olay(id=r["id"], karakter_id=r["karakter_id"], kisi_id=r["kisi_id"],
                     deney_id=r["deney_id"], gun=dt.date.fromisoformat(r["gun"]), tur_sira=r["tur_sira"],
                     ozet=r["ozet"], anahtarlar=json.loads(r["anahtarlar_json"]), uyaran=r["uyaran"],
                     onem=r["onem"], dpad=(r["dp"], r["da"], r["dd"])) for r in satirlar]

    # ------------------------------------------------------------ ilişki

    def iliski_getir(self, karakter_id: str, kisi_id: str, deney_id: str) -> tuple[Iliski, dt.date | None]:
        r = self.con.execute(
            "SELECT * FROM iliski WHERE karakter_id=? AND kisi_id=? AND deney_id=?",
            (karakter_id, kisi_id, deney_id)).fetchone()
        if r is None:
            return Iliski(), None
        return (Iliski(guven=r["guven"], yakinlik=r["yakinlik"], kaynak=r["kaynak"]),
                dt.date.fromisoformat(r["son_gun"]))

    def iliski_yaz(self, karakter_id: str, kisi_id: str, deney_id: str, iliski: Iliski, gun: dt.date,
                   neden: str, oturum_id: int | None = None, tur_sira: int | None = None) -> None:
        """İlişkiyi günceller ve geçmişe nedeniyle bir satır ekler (commit yok)."""
        self.con.execute(
            "INSERT OR REPLACE INTO iliski VALUES (?,?,?,?,?,?,?)",
            (karakter_id, kisi_id, deney_id, iliski.guven, iliski.yakinlik, iliski.kaynak, gun.isoformat()))
        self.con.execute(
            "INSERT INTO iliski_gecmis (karakter_id, kisi_id, deney_id, oturum_id, tur_sira, gun, guven, "
            "yakinlik, neden) VALUES (?,?,?,?,?,?,?,?,?)",
            (karakter_id, kisi_id, deney_id, oturum_id, tur_sira, gun.isoformat(), iliski.guven,
             iliski.yakinlik, neden))

    # ------------------------------------------------------------ dışa aktarım

    def disa_aktar(self, yol: Path | str, deney_id: str | None = None) -> int:
        """Turları oturum bilgisiyle JSONL olarak yazar (yalnız analiz için); satır sayısını döner."""
        sorgu = ("SELECT o.karakter_id, o.kisi_id, o.gun, o.deney_id, o.kosul_json, o.saglayici, o.model, "
                 "o.num_ctx, o.istem_surumu, o.kural_surumu, t.* FROM tur t JOIN oturum o ON o.id = t.oturum_id")
        parametre: list[Any] = []
        if deney_id is not None:
            sorgu += " WHERE o.deney_id = ?"
            parametre.append(deney_id)
        satirlar = self.con.execute(sorgu + " ORDER BY o.id, t.sira", parametre).fetchall()
        Path(yol).parent.mkdir(parents=True, exist_ok=True)
        with open(yol, "w", encoding="utf-8", newline="\n") as f:
            for r in satirlar:
                kayit = dict(r)
                for ad in ("kosul_json", "geri_cagrilan_json", "sizinti_json"):
                    kayit[ad.removesuffix("_json")] = json.loads(kayit.pop(ad))
                tetik = kayit.pop("tetik_json", None)
                kayit["tetik"] = json.loads(tetik) if tetik is not None else None
                f.write(_json(kayit) + "\n")
        return len(satirlar)
