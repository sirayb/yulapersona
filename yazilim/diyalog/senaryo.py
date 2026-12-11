"""Betikli senaryo: bilinen uyaran etiketli kullanıcı mesajları, gün gün.

Dosya biçimi (JSON):
    {"karakter_id": "k1", "kisi_id": "u1", "kisi_adi": "Deniz", "deney_id": "D1",
     "kosul": {"kart_turu": "harita", "ic_ses": true}, "yas": null,
     "gunler": [{"gun": "2026-12-08", "turlar": [{"metin": "…", "uyaran": "elestiri"}]}]}

Günler kesin artan sırada olmalıdır (aksi doğrulama hatası). `kosul.kart_turu` karakter kaydının
kart türüyle aynı olmalıdır (varsayılan "harita"). `yas` verilmezse kayıttaki doğumdan hesaplanır.
`kosul.tetik: true` tetik koşulunu açar (yalnız harita; persona ile doğrulama hatası).

İstemi bağlama sığmayan tur (IstemTasmasi) koşuyu durdurmaz: tur `atlandi` olarak kaydedilir,
uyarı yazılır, koşu sonraki tura geçer.

Kesilen koşu yeniden çalıştırılırsa kayıtlı turlar atlanır (metinleri senaryoyla aynı olmalı).
"""

from __future__ import annotations

import datetime as dt
import sys
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from bellek.depo import Depo
from durum.modeller import Uyaran

from .dongu import Oturum, TurKaydi
from .istem import IstemTasmasi, Kosul
from .karakter import karakter_yukle
from .saglayici import DiyalogSaglayici


class SenaryoTuru(BaseModel):
    metin: str
    uyaran: Uyaran | None = None  # verilmezse anahtar sözcükle sınıflanır


class SenaryoGunu(BaseModel):
    gun: dt.date
    turlar: list[SenaryoTuru] = Field(min_length=1)


class Senaryo(BaseModel):
    karakter_id: str
    kisi_id: str = "kullanici"
    kisi_adi: str | None = None
    deney_id: str = ""
    kosul: Kosul = Field(default_factory=Kosul)
    yas: int | None = Field(default=None, ge=0)
    gunler: list[SenaryoGunu] = Field(min_length=1)

    @model_validator(mode="after")
    def _gun_sirasi(self) -> "Senaryo":
        for once, sonra in zip(self.gunler, self.gunler[1:]):
            if sonra.gun <= once.gun:
                raise ValueError(f"senaryo günleri artan sırada değil: {once.gun} → {sonra.gun}")
        return self


def _stderr(mesaj: str) -> None:
    print(mesaj, file=sys.stderr)


def senaryo_oku(yol: Path | str) -> Senaryo:
    return Senaryo.model_validate_json(Path(yol).read_text(encoding="utf-8"))


def senaryo_calistir(senaryo: Senaryo, depo: Depo, saglayici: DiyalogSaglayici, *,
                     karakter_klasoru: Path | str | None = None,
                     her_tur: Callable[[dt.date, TurKaydi], None] | None = None,
                     uyari: Callable[[str], None] | None = None,
                     zorla: bool = False) -> list[TurKaydi]:
    """Senaryoyu çalıştırır; yalnız bu çağrıda yapılan turları döner."""
    kayit, kart = karakter_yukle(senaryo.karakter_id, karakter_klasoru)
    yapilan: list[TurKaydi] = []
    for g in senaryo.gunler:
        oturum = Oturum(depo, kayit, kart, senaryo.kisi_id, g.gun, saglayici, kosul=senaryo.kosul,
                        deney_id=senaryo.deney_id, kisi_adi=senaryo.kisi_adi, yas=senaryo.yas,
                        zorla=zorla)
        kayitli = [r["kullanici_metni"] for r in depo.turlar(oturum.oturum_id)]
        if len(kayitli) > len(g.turlar):
            raise ValueError(f"{g.gun}: kayıtta senaryodan fazla tur var ({len(kayitli)} > {len(g.turlar)})")
        for i, metin in enumerate(kayitli):
            if metin != g.turlar[i].metin:
                raise ValueError(f"{g.gun}: kayıtlı {i + 1}. tur metni senaryoyla uyuşmuyor; "
                                 "başka deney_id kullanın")
        for t in g.turlar[len(kayitli):]:
            try:
                k = oturum.tur(t.metin, t.uyaran)
            except IstemTasmasi as e:
                k = oturum.atla(t.metin, t.uyaran)
                (uyari or _stderr)(f"Uyarı: {g.gun} {k.sira}. tur atlandı (istem taştı): {e}")
            yapilan.append(k)
            if her_tur:
                her_tur(g.gun, k)
    return yapilan
