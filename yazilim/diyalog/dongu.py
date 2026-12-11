"""Diyalog döngüsü: bir karakter–kişi–gün oturumu ve tur akışı.

Tur: uyaran → Δ ve PAD_anlık → geri çağırma → istem → sağlayıcı (ölçer amac="diyalog") →
sızıntı taraması → olay sınırı → ilişki → tur kaydı (tek işlemde).
Kart türü (`Kosul.kart_turu`) karakter kaydındakiyle aynı olmalıdır. Harita koşulunda günün transit
metni (`harita_karti.metin.gunluk_metin`, karakterin saat dilimi) oturum başında bir kez hesaplanır;
yaş oturum gününde doğum tarihinden hesaplanır (doğum tarihi isteme girmez).
Oturum yeniden açılırken kayıtlı istem/kural sürümü ve kart hash'i mevcutla karşılaştırılır;
farklıysa hata (`zorla=True` ile geçilir).
Seed = hash(deney_id, karakter_id, gün, sıra). Kullanıcının gördüğü yanıtta Latin dışı yazı (Çince
vb., `yabanci_yazi_say`) varsa tur aynı istemle BİR kez, `yeniden_seed(seed)` ile yeniden üretilir;
ikinci yanıt bozuk da olsa kabul edilir. Atılan yanıt ve ilk denemenin token/süre sayıları ayrı
alanlarda (`atilan_*`) saklanır; `prompt_eval_count`/`eval_count`/`sure_ms` kabul edilen yanıtındır.
Aynı (karakter, kişi, gün, deney) oturumu yeniden
açılırsa kaldığı yerden devam eder (Δ ve sıra kayıttan geri yüklenir).
Tetik koşulunda (`Kosul.tetik`) günün transit açıları oturum başında bir kez hesaplanır (durum
kapalıysa transit tetiği yok); turun tetik seçimi `tur.tetik_json`'a yazılır (kapalıyken NULL).
kosul_json `Kosul.kayit()` ile yazılır ve karşılaştırılır (sonradan eklenen alan varsayılandayken
yazılmaz; eski oturumlar devam eder).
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
from harita_karti.metin import gunluk_acilar, gunluk_metin
from harita_karti.model import HaritaKarti
from kart.sema import astroloji_terimleri

from .istem import gunes_burcu
from .istem import (
    GECMIS_EN_COK,
    ISTEM_SURUMU,
    NUM_PREDICT,
    Istem,
    Kosul,
    istem_kur,
    kosul_sadelestir,
    varsayilan_num_ctx,
)
from .karakter import Kart, KarakterKaydi, yas_hesapla
from .sizinti import sizinti_olc
from .yabanci import yabanci_sozcuk_say, yabanci_yazi_say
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
    # yalnız yanıt (iç ses hariç), diyalog.sizinti; None = ölçülmedi (atlanan/boş yanıt)
    sizinti_teknik: int | None = None
    sizinti_gunes_burcu: int | None = None   # kendi (kartın) Güneş burcunu söyleme
    sizinti_yanlis_burc: int | None = None   # kartla uyuşmayan burç söyleme
    prompt_eval_duration_ms: float | None = None
    eval_duration_ms: float | None = None
    cache_read_input_tokens: int | None = None
    atlandi: bool = False
    # Latin dışı yazı (CJK, Kiril, …) yalnız kabul edilen yanıtta; None = ölçülmedi (atlanan/boş yanıt)
    yabanci_yazi: int | None = None
    yeniden_deneme: int | None = None        # 0/1; None = model çağrılmadı (atlanan tur)
    atilan_yanit: str | None = None          # yeniden denemede atılan ilk yanıt (tezde bulgu)
    # atılan ilk denemenin sayıları (kabul edilenin sayıları yukarıdaki alanlarda; toplam = ikisi)
    atilan_prompt_eval_count: int | None = None
    atilan_eval_count: int | None = None
    atilan_sure_ms: float | None = None
    tetik: dict | None = None                # Tetik.model_dump(); None = tetik kapalı / atlanan tur


ESKI_ISTEM_SURUMLERI = frozenset({"diyalog-istem-1", "diyalog-istem-2"})


def tur_seed(deney_id: str, karakter_id: str, gun: dt.date, sira: int, eslesik: bool = False) -> int:
    """Seed = hash(deney_id, karakter_id, gün, sıra); `eslesik` ise karakter_id'siz (karakterler
    arası karşılaştırmada aynı tur aynı seed'i alır)."""
    anahtar = (f"{deney_id}|{gun.isoformat()}|{sira}" if eslesik
               else f"{deney_id}|{karakter_id}|{gun.isoformat()}|{sira}")
    h = hashlib.sha256(anahtar.encode("utf-8")).hexdigest()
    return int(h[:8], 16) & 0x7FFFFFFF


YENIDEN_DENEME_EN_COK = 1


def yeniden_seed(seed: int, deneme: int = 1) -> int:
    """Yeniden denemenin tohumu: tur tohumundan deterministik türetilir (eşleşik tohumda da eşleşik
    kalır, çünkü yalnız tur tohumuna bağlıdır)."""
    h = hashlib.sha256(f"{seed}|yeniden|{deneme}".encode("utf-8")).hexdigest()
    return int(h[:8], 16) & 0x7FFFFFFF


def _json(veri) -> str:
    return json.dumps(veri, ensure_ascii=False, sort_keys=True)


class Oturum:
    def __init__(self, depo: Depo, karakter: KarakterKaydi, kart: Kart, kisi_id: str,
                 gun: dt.date, saglayici: DiyalogSaglayici, *, kosul: Kosul | None = None,
                 deney_id: str = "", kisi_adi: str | None = None, yas: int | None = None,
                 zorla: bool = False):
        self.depo, self.karakter, self.kart, self.saglayici = depo, karakter, kart, saglayici
        self.kisi_id, self.gun, self.deney_id = kisi_id, gun, deney_id or ""
        self.kosul = kosul or Kosul()
        self.son_istem: Istem | None = None
        if self.kosul.kart_turu != karakter.kart_turu:
            raise ValueError(f"koşulun kart türü {self.kosul.kart_turu!r}, karakter kaydınınki "
                             f"{karakter.kart_turu!r} (senaryo/koşulda kart_turu verin)")
        if (karakter.kart_turu == "harita") != isinstance(kart, HaritaKarti):
            raise ValueError("kart nesnesi karakter kaydının kart türüyle uyuşmuyor")
        self.yas = yas if yas is not None else yas_hesapla(karakter.dogum.date, gun)
        if getattr(saglayici, "baglam_ayarli", False) and saglayici.num_ctx is None:
            saglayici.num_ctx = varsayilan_num_ctx(self.kosul.kart_turu)  # nesne ömrü boyunca sabit
        self.num_ctx = saglayici.num_ctx or varsayilan_num_ctx(self.kosul.kart_turu)
        self.gun_metni = (gunluk_metin(kart, gun, karakter.dogum.tz)
                          if isinstance(kart, HaritaKarti) and self.kosul.durum else None)
        self.transitler = (gunluk_acilar(kart, gun, karakter.dogum.tz)[2]
                           if isinstance(kart, HaritaKarti) and self.kosul.durum
                           and self.kosul.tetik else [])

        depo.karakter_kaydet(karakter.id, karakter.kart_yolu, karakter.kart_hash,
                             karakter.dogum.model_dump_json())
        self.kisi_adi = depo.kisi_kaydet(kisi_id, kisi_adi)
        self.gunluk = self._gunluk()

        satir = depo.oturum_bul(karakter.id, kisi_id, gun, self.deney_id)
        if satir is None:
            self.oturum_id = depo.oturum_ac(
                karakter_id=karakter.id, kisi_id=kisi_id, gun=gun, deney_id=self.deney_id,
                kosul=self.kosul.kayit(), saglayici=saglayici.saglayici, model=saglayici.model,
                num_ctx=saglayici.num_ctx, istem_surumu=ISTEM_SURUMU, kural_surumu=KURAL_SURUMU,
                kart_hash=karakter.kart_hash)
        else:
            self._devam_denetle(satir, zorla)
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

    def _devam_denetle(self, satir, zorla: bool) -> None:
        """Kayıtlı oturumla ayar ve sürüm farklarını tek geçişte toplar; alan alan yazar.

        Ayar farkı (koşul alanları, sağlayıcı, model, num_ctx) her zaman hata; yalnız sürüm farkı
        (istem/kural sürümü, kart hash'i) `zorla` ile geçilir. Eski istem sürümleri (istem-1/2)
        için öneri yalnız yeni deney_id'dir.
        """
        try:
            eski_kosul = json.loads(satir["kosul_json"])
        except (TypeError, ValueError):
            eski_kosul = {}
        if isinstance(eski_kosul, dict):
            eski_kosul = kosul_sadelestir(eski_kosul)
        yeni_kosul = self.kosul.kayit()
        yok = object()
        kosul_farki = [f"{k} (kayıtlı {eski_kosul.get(k, 'yok')!r}, mevcut {yeni_kosul.get(k, 'yok')!r})"
                       for k in sorted(set(eski_kosul) | set(yeni_kosul))
                       if eski_kosul.get(k, yok) != yeni_kosul.get(k, yok)]
        ayar = ([f"kosul_json: {', '.join(kosul_farki)}"] if kosul_farki else [])
        for k, v in (("saglayici", self.saglayici.saglayici), ("model", self.saglayici.model),
                     ("num_ctx", self.saglayici.num_ctx)):
            if satir[k] != v:
                ayar.append(f"{k} (kayıtlı {satir[k]!r}, mevcut {v!r})")
        surum = [f"{k} (kayıtlı {satir[k]!r}, mevcut {v!r})"
                 for k, v in (("istem_surumu", ISTEM_SURUMU), ("kural_surumu", KURAL_SURUMU),
                              ("kart_hash", self.karakter.kart_hash)) if satir[k] != v]
        if not ayar and (not surum or zorla):
            return
        fark = "; ".join(ayar + surum)
        if ayar:
            oneri = "oturum farklı ayarla açılmış; yeni deney_id kullanın"
        elif satir["istem_surumu"] in ESKI_ISTEM_SURUMLERI:
            oneri = (f"oturum eski istem sürümüyle ({satir['istem_surumu']}) açılmış; "
                     "yeni deney_id kullanın")
        else:
            oneri = "oturum başka bir sürümle açılmış; yeni deney_id kullanın ya da --zorla ile devam edin"
        raise ValueError(f"aynı karakter/kişi/gün/deney için kayıtlı oturum farklı — {fark}. {oneri}")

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
        """Bugünkü (kullanıcı, yanıt) çiftleri; atlanan ve boş yanıtlı (ret/kesilme) turlar girmez."""
        return [(r["kullanici_metni"], r["yanit"]) for r in self.depo.turlar(self.oturum_id)
                if not r["atlandi"] and r["yanit"]][-GECMIS_EN_COK:]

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
                          kisi_adi=self.kisi_adi, butce=self.num_ctx - NUM_PREDICT, yas=self.yas,
                          gunluk=self.gun_metni, transitler=self.transitler)
        self.son_istem = istem
        seed = tur_seed(self.deney_id, self.karakter.id, self.gun, sira, self.kosul.eslesik_tohum)
        atilan = None
        for deneme in range(YENIDEN_DENEME_EN_COK + 1):
            y = self.saglayici.yanitla(istem.sistem, istem.mesajlar, ic_ses=self.kosul.ic_ses,
                                       seed=seed if deneme == 0 else yeniden_seed(seed, deneme),
                                       karakter_id=self.karakter.id, deney_id=self.deney_id or None,
                                       sabit=istem.sabit())
            if deneme == YENIDEN_DENEME_EN_COK or not yabanci_yazi_say(y.yanit):
                break
            atilan = y   # yalnız kullanıcının gördüğü yanıt tetikler (iç ses hariç)
        yy = {"yabanci_yazi": yabanci_yazi_say(y.yanit) if y.yanit else None,
              "yeniden_deneme": int(atilan is not None),
              **({"atilan_yanit": atilan.yanit, "atilan_prompt_eval_count": atilan.prompt_eval_count,
                  "atilan_eval_count": atilan.eval_count, "atilan_sure_ms": atilan.sure_ms}
                 if atilan is not None else {})}
        metin_cikti = "\n".join(x for x in (y.yanit, y.ic) if x)
        sizinti = astroloji_terimleri(metin_cikti)
        yabanci = yabanci_sozcuk_say(metin_cikti)
        # yalnız kullanıcının gördüğü yanıt (iç ses hariç); boş yanıt ölçülmez (NULL)
        sz = (sizinti_olc(y.yanit, gunes_burcu(self.kart) if isinstance(self.kart, HaritaKarti) else None,
                          getattr(self.kart, "ad", None)) if y.yanit else None)

        try:
            olay_id, yeni_iliski = self._kaydet(sira, metin, u, y, anlik, delta, dpad, mesaj_anahtar, geri, istem, sizinti, yabanci, sz, yy)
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
                        yabanci_sozcuk=yabanci, sizinti_teknik=sz and sz.teknik_sayi,
                        sizinti_gunes_burcu=sz and sz.gunes_burcu_sayi,
                        sizinti_yanlis_burc=sz and sz.yanlis_burc_sayi,
                        prompt_eval_duration_ms=y.prompt_eval_duration_ms,
                        eval_duration_ms=y.eval_duration_ms,
                        cache_read_input_tokens=y.cache_read_input_tokens,
                        tetik=istem.tetik.model_dump() if istem.tetik else None, **yy)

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

    def _kaydet(self, sira, metin, u, y, anlik, delta, dpad, mesaj_anahtar, geri, istem, sizinti, yabanci, sz, yy) -> tuple[int | None, Iliski]:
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
            "sizinti_teknik": sz and sz.teknik_sayi, "sizinti_gunes_burcu": sz and sz.gunes_burcu_sayi,
            "sizinti_yanlis_burc": sz and sz.yanlis_burc_sayi,
            "sizinti_ayrinti_json": sz and _json({"teknik": sz.teknik, "gunes_burcu": sz.gunes_burcu,
                                                  "yanlis_burc": sz.yanlis_burc}),
            "prompt_eval_duration_ms": y.prompt_eval_duration_ms, "eval_duration_ms": y.eval_duration_ms,
            "cache_read_input_tokens": y.cache_read_input_tokens, **yy,
            "tetik_json": _json(istem.tetik.model_dump()) if istem.tetik else None,
        })
        self.depo.commit()
        return olay_id, yeni_iliski
