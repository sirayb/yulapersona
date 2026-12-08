"""Diyalog döngüsü: bir karakter–kişi–gün oturumu ve tur akışı.

Tur: uyaran → Δ ve PAD_anlık → geri çağırma → istem → sağlayıcı (ölçer amac="diyalog") →
sızıntı taraması → olay sınırı → ilişki → tur kaydı (tek işlemde).
Seed = hash(deney_id, karakter_id, gün, sıra). Aynı (karakter, kişi, gün, deney) oturumu yeniden
açılırsa kaldığı yerden devam eder (Δ ve sıra kayıttan geri yüklenir).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json

from pydantic import BaseModel

from bellek.depo import Depo
from bellek.geri_cagirma import geri_cagir
from bellek.iliski import Iliski, gun_sonu_sonumu, guncelle
from bellek.olay import Olay, anahtarlar, olay_mi, onem, ozet
from durum.gunluk import gunluk_durum
from durum.kayma import SIFIR, anlik_pad, kayma_adim
from durum.kurallar import KURAL_SURUMU
from durum.modeller import PAD, GunlukDurum, Uyaran, Vektor, fark
from durum.soz import sekizli
from harita import natal_chart
from kart.sema import KarakterKarti, astroloji_terimleri

from .istem import GECMIS_EN_COK, ISTEM_SURUMU, Istem, Kosul, istem_kur
from .karakter import KarakterKaydi
from .yabanci import yabanci_sozcuk_say
from .saglayici import DiyalogSaglayici
from .uyaran import sinifla


class TurKaydi(BaseModel):
    oturum_id: int
    sira: int
    kullanici_metni: str
    uyaran: Uyaran
    yanit: str
    ic_ses: str | None
    pad: PAD
    olay_id: int | None
    geri_cagrilan: list[int]
    sizinti: list[str]
    kesildi: bool
    json_hatasi: bool
    done_reason: str | None
    prompt_eval_count: int | None
    eval_count: int | None
    atilan_tur: int
    yabanci_sozcuk: int = 0
    atlandi: bool = False


def tur_seed(deney_id: str, karakter_id: str, gun: dt.date, sira: int) -> int:
    h = hashlib.sha256(f"{deney_id}|{karakter_id}|{gun.isoformat()}|{sira}".encode("utf-8")).hexdigest()
    return int(h[:8], 16) & 0x7FFFFFFF


def _json(veri) -> str:
    return json.dumps(veri, ensure_ascii=False, sort_keys=True)


class Oturum:
    def __init__(self, depo: Depo, karakter: KarakterKaydi, kart: KarakterKarti, kisi_id: str,
                 gun: dt.date, saglayici: DiyalogSaglayici, *, kosul: Kosul | None = None,
                 deney_id: str = "", kisi_adi: str | None = None):
        self.depo, self.karakter, self.kart, self.saglayici = depo, karakter, kart, saglayici
        self.kisi_id, self.gun, self.deney_id = kisi_id, gun, deney_id or ""
        self.kosul = kosul or Kosul()
        self.son_istem: Istem | None = None

        depo.karakter_kaydet(karakter.id, karakter.kart_yolu, karakter.kart_hash,
                             karakter.dogum.model_dump_json())
        self.kisi_adi = depo.kisi_kaydet(kisi_id, kisi_adi)
        self.gunluk = self._gunluk()

        satir = depo.oturum_bul(karakter.id, kisi_id, gun, self.deney_id)
        beklenen = {"kosul_json": _json(self.kosul.model_dump()), "saglayici": saglayici.saglayici,
                    "model": saglayici.model}
        if satir is None:
            self.oturum_id = depo.oturum_ac(
                karakter_id=karakter.id, kisi_id=kisi_id, gun=gun, deney_id=self.deney_id,
                kosul=self.kosul.model_dump(), saglayici=saglayici.saglayici, model=saglayici.model,
                num_ctx=saglayici.num_ctx, istem_surumu=ISTEM_SURUMU, kural_surumu=KURAL_SURUMU)
        else:
            farkli = [k for k, v in beklenen.items() if satir[k] != v]
            if farkli:
                raise ValueError(f"aynı karakter/kişi/gün/deney için oturum farklı ayarla açılmış "
                                 f"({', '.join(farkli)}); başka deney_id kullanın")
            self.oturum_id = int(satir["id"])

        turlar = depo.turlar(self.oturum_id)
        self.sira = len(turlar)
        if turlar:
            son = turlar[-1]
            self.delta: Vektor = (son["dp"], son["da"], son["dd"])
            self.anlik = PAD(p=son["p"], a=son["a"], d=son["d"])
        else:
            self.delta = SIFIR
            self.anlik = self.gunluk.pad
        self.iliski = self._iliski_gun_basi()

    # ------------------------------------------------------------ hazırlık

    def _gunluk(self) -> GunlukDurum:
        gd = self.depo.gunluk_getir(self.karakter.id, self.gun)
        if gd is None or gd.kural_surumu != KURAL_SURUMU:
            gd = gunluk_durum(self.karakter.id, natal_chart(self.karakter.dogum), self.gun)
            self.depo.gunluk_kaydet(gd)
        return gd

    def _iliski_gun_basi(self) -> Iliski:
        iliski, son_gun = self.depo.iliski_getir(self.karakter.id, self.kisi_id, self.deney_id)
        if son_gun is not None and son_gun < self.gun:
            iliski = gun_sonu_sonumu(iliski, (self.gun - son_gun).days)
            self.depo.iliski_yaz(self.karakter.id, self.kisi_id, self.deney_id, iliski, self.gun,
                                 f"gun_sonu_sonumu:{(self.gun - son_gun).days}", self.oturum_id, None)
            self.depo.commit()
        return iliski

    def gecmis(self) -> list[tuple[str, str]]:
        return [(r["kullanici_metni"], r["yanit"]) for r in self.depo.turlar(self.oturum_id)
                if not r["atlandi"]][-GECMIS_EN_COK:]

    def olaylar(self) -> list[Olay]:
        return self.depo.olaylar(self.karakter.id, self.kisi_id, self.deney_id)

    # ------------------------------------------------------------ tur

    def tur(self, metin: str, uyaran: str | None = None) -> TurKaydi:
        sira = self.sira + 1
        u = uyaran or sinifla(metin)
        delta = kayma_adim(self.delta, u, self.gunluk.pad)
        anlik = anlik_pad(self.gunluk.pad, delta)
        dpad = fark(anlik.vektor(), self.anlik.vektor())

        mesaj_anahtar = anahtarlar(metin)
        geri = (geri_cagir(self.olaylar(), self.gun, sira, mesaj_anahtar, u)
                if self.kosul.bellek else [])
        istem = istem_kur(self.kart, metin, kosul=self.kosul, pad=anlik, iliski=self.iliski,
                          hatiralar=[o.ozet for o, _ in geri], gecmis=self.gecmis(),
                          kisi_adi=self.kisi_adi)
        self.son_istem = istem
        seed = tur_seed(self.deney_id, self.karakter.id, self.gun, sira)
        y = self.saglayici.yanitla(istem.sistem, istem.mesajlar, ic_ses=self.kosul.ic_ses, seed=seed,
                                   karakter_id=self.karakter.id, deney_id=self.deney_id or None)
        metin_cikti = "\n".join(x for x in (y.yanit, y.ic) if x)
        sizinti = astroloji_terimleri(metin_cikti)
        yabanci = yabanci_sozcuk_say(metin_cikti)

        try:
            olay_id, yeni_iliski = self._kaydet(sira, metin, u, y, anlik, delta, dpad, mesaj_anahtar, geri, istem, sizinti, yabanci)
        except BaseException:
            self.depo.con.rollback()
            raise
        geri_ids = [o.id for o, _ in geri]

        self.sira, self.delta, self.anlik, self.iliski = sira, delta, anlik, yeni_iliski
        return TurKaydi(oturum_id=self.oturum_id, sira=sira, kullanici_metni=metin, uyaran=u,
                        yanit=y.yanit, ic_ses=y.ic, pad=anlik, olay_id=olay_id, geri_cagrilan=geri_ids,
                        sizinti=sizinti, kesildi=y.kesildi, json_hatasi=y.json_hatasi,
                        done_reason=y.done_reason, prompt_eval_count=y.prompt_eval_count,
                        eval_count=y.eval_count, atilan_tur=istem.atilan_tur,
                        yabanci_sozcuk=yabanci)

    def atla(self, metin: str, uyaran: str | None = None) -> TurKaydi:
        """İstemi bağlama sığmayan turu modele göndermeden `atlandi` olarak kaydeder.

        Durum (Δ, PAD, ilişki, olay) değişmez; sıra ilerler, böylece kesilen koşu devam ederken
        tur yeniden denenmez. Geçmişe girmez.
        """
        sira = self.sira + 1
        u = uyaran or sinifla(metin)
        try:
            self.depo.tur_ekle({
                "oturum_id": self.oturum_id, "sira": sira, "kullanici_metni": metin, "uyaran": u,
                "ic_ses": None, "yanit": "", "p": self.anlik.p, "a": self.anlik.a, "d": self.anlik.d,
                "dp": self.delta[0], "da": self.delta[1], "dd": self.delta[2],
                "istem_metni": "", "istem_hash": "", "tahmini_token": None, "atilan_tur": None,
                "kesildi": 0, "json_hatasi": 0, "geri_cagrilan_json": "[]", "sizinti_json": "[]",
                "atlandi": 1,
            })
            self.depo.commit()
        except BaseException:
            self.depo.con.rollback()
            raise
        self.sira = sira
        return TurKaydi(oturum_id=self.oturum_id, sira=sira, kullanici_metni=metin, uyaran=u, yanit="",
                        ic_ses=None, pad=self.anlik, olay_id=None, geri_cagrilan=[], sizinti=[],
                        kesildi=False, json_hatasi=False, done_reason=None, prompt_eval_count=None,
                        eval_count=None, atilan_tur=0, atlandi=True)

    def _kaydet(self, sira, metin, u, y, anlik, delta, dpad, mesaj_anahtar, geri, istem, sizinti, yabanci) -> tuple[int | None, Iliski]:
        """Olay, ilişki ve tur satırları; tek commit."""
        olay_id = None
        if olay_mi(dpad, u):
            olay = Olay(karakter_id=self.karakter.id, kisi_id=self.kisi_id, deney_id=self.deney_id,
                        gun=self.gun, tur_sira=sira,
                        ozet=ozet(self.gun, self.kisi_adi, u, metin, sekizli(anlik)),
                        anahtarlar=mesaj_anahtar, uyaran=u, onem=onem(dpad, u), dpad=dpad)
            olay_id = self.depo.olay_ekle(olay)
        yeni_iliski, neden = guncelle(self.iliski, u)
        self.depo.iliski_yaz(self.karakter.id, self.kisi_id, self.deney_id, yeni_iliski, self.gun,
                             neden, self.oturum_id, sira)
        self.depo.tur_ekle({
            "oturum_id": self.oturum_id, "sira": sira, "kullanici_metni": metin, "uyaran": u,
            "ic_ses": y.ic, "yanit": y.yanit, "p": anlik.p, "a": anlik.a, "d": anlik.d,
            "dp": delta[0], "da": delta[1], "dd": delta[2],
            "istem_metni": istem.metin(), "istem_hash": istem.hash(), "tahmini_token": istem.tahmini_token,
            "atilan_tur": istem.atilan_tur, "prompt_eval_count": y.prompt_eval_count,
            "eval_count": y.eval_count, "sure_ms": y.sure_ms, "done_reason": y.done_reason,
            "kesildi": int(y.kesildi), "json_hatasi": int(y.json_hatasi), "seed": y.seed,
            "geri_cagrilan_json": _json([{"olay_id": o.id, "puan": p} for o, p in geri]),
            "sizinti_json": _json(sizinti), "yabanci_sozcuk": yabanci,
        })
        self.depo.commit()
        return olay_id, yeni_iliski
