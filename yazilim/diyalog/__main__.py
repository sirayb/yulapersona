"""CLI: python -m diyalog {karakter-ekle, sohbet, senaryo, disa-aktar}

Ana kayıt SQLite (vars. yazilim/veri/diyalog.sqlite; DIYALOG_DB ya da --db). JSONL yalnız analiz
için dışa aktarımdır. Sohbet komutları: /durum /bellek /iliski /istem /cik

İç ses üretilir ve kaydedilir ama sohbet ekranında gösterilmez (`--ic-goster` ile gösterilir).
`--num-ctx` verilmezse kart türünün varsayılanı kullanılır; oturum boyunca sabittir.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from pydantic import ValidationError

from bellek.depo import Depo
from bellek.iliski import iliski_sozel
from durum.soz import pad_sozel
from harita.__main__ import _add_birth_args, _date
from harita.ephemeris import EphemerisRangeError, LocalTimeError
from harita.models import BirthData
from kart.uretici import SaglayiciHatasi

from .dongu import Oturum
from .istem import NUM_PREDICT, IstemTasmasi, Kosul, varsayilan_num_ctx
from .karakter import karakter_ekle, karakter_yukle
from .saglayici import saglayici_olustur
from .senaryo import senaryo_calistir, senaryo_oku


def _num_ctx(deger: str) -> int:
    """--num-ctx: çıktı payından (num_predict) büyük pozitif tam sayı; 0/negatif sessizce
    varsayılana dönmez, hata verir."""
    try:
        n = int(deger)
    except ValueError:
        raise argparse.ArgumentTypeError(f"tam sayı olmalı: {deger!r}") from None
    if n <= NUM_PREDICT:
        raise argparse.ArgumentTypeError(f"{n} geçersiz; {NUM_PREDICT}'den büyük pozitif tam sayı olmalı")
    return n


def _saglayici_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--saglayici", choices=("ollama", "anthropic", "sahte"), required=True)
    p.add_argument("--model", default=None,
                   help="vars. ollama: qwen2.5:7b, anthropic: claude-haiku-5-5")
    p.add_argument("--url", default=None, help="Ollama adresi (vars. http://localhost:11434)")
    p.add_argument("--db", default=None, help="diyalog SQLite (vars. veri/diyalog.sqlite)")
    p.add_argument("--klasor", default=None, help="karakter kayıt klasörü (vars. veri/karakterler)")
    p.add_argument("--num-ctx", type=_num_ctx, default=None,
                   help="Ollama/sahte bağlam boyu (vars. kart türüne göre; oturum boyunca sabit)")
    p.add_argument("--yas", type=int, default=None,
                   help="yaş (vars. karakter kaydındaki doğum tarihinden oturum gününe göre)")
    p.add_argument("--zorla", action="store_true",
                   help="kayıtlı oturumun istem/kural sürümü ya da kart hash'i farklıysa yine de devam et")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m diyalog", description=__doc__)
    alt = ap.add_subparsers(dest="komut", required=True)

    k = alt.add_parser("karakter-ekle", help="doğum verisi + kart dosyasıyla karakter kaydı oluştur")
    k.add_argument("--karakter-id", required=True)
    k.add_argument("--kart", type=Path, required=True,
                   help="harita kartı klasörü ya da kart.json (harita_karti); ya da persona kartı "
                        "(kart uret çıktısı). Tür dosyadan bulunur")
    _add_birth_args(k)
    k.add_argument("--klasor", default=None)
    k.add_argument("--uzerine-yaz", action="store_true")

    s = alt.add_parser("sohbet", help="etkileşimli sohbet (REPL)")
    s.add_argument("--karakter-id", required=True)
    s.add_argument("--kisi-id", default="kullanici")
    s.add_argument("--kisi-adi", default=None)
    s.add_argument("--gun", type=_date, default=None, help="YYYY-AA-GG (vars. bugün)")
    s.add_argument("--deney-id", default="sohbet")
    for ad in ("durum", "bellek", "iliski", "ic-ses"):
        s.add_argument(f"--{ad}-yok", action="store_true", help=f"istemden {ad} katmanını çıkar")
    s.add_argument("--tetik", action="store_true",
                   help="mesajın/günün tetiklediği ham harita satırlarını son mesajın önüne ekle "
                        "(yalnız harita kartı; persona kartında hata)")
    s.add_argument("--ic-goster", action="store_true", help="iç sesi ekranda göster (kayıt her durumda)")
    _saglayici_args(s)

    c = alt.add_parser("senaryo", help="betikli senaryo dosyasını çalıştır (kaldığı yerden devam eder)")
    c.add_argument("dosya", type=Path)
    _saglayici_args(c)

    d = alt.add_parser("disa-aktar", help="turları JSONL olarak dışa aktar (analiz için)")
    d.add_argument("--cikti", type=Path, required=True)
    d.add_argument("--deney-id", default=None)
    d.add_argument("--db", default=None)
    return ap


def _saglayici(a: argparse.Namespace, kart_turu: str):
    kw = {"url": a.url} if a.url and a.saglayici == "ollama" else {}
    if a.saglayici in ("ollama", "sahte"):
        kw["num_ctx"] = a.num_ctx if a.num_ctx is not None else varsayilan_num_ctx(kart_turu)
    elif a.num_ctx is not None:
        raise ValueError("--num-ctx yalnız ollama/sahte sağlayıcıda geçerli")
    return saglayici_olustur(a.saglayici, a.model, **kw)


def _sohbet(a: argparse.Namespace) -> int:
    kayit, kart = karakter_yukle(a.karakter_id, a.klasor)
    kosul = Kosul(kart_turu=kayit.kart_turu, durum=not a.durum_yok, bellek=not a.bellek_yok,
                  iliski=not a.iliski_yok, ic_ses=not a.ic_ses_yok, tetik=a.tetik)
    with Depo(a.db) as depo:
        o = Oturum(depo, kayit, kart, a.kisi_id, a.gun or dt.date.today(),
                   _saglayici(a, kayit.kart_turu), kosul=kosul, deney_id=a.deney_id,
                   kisi_adi=a.kisi_adi, yas=a.yas, zorla=a.zorla)
        print(f"Oturum {o.oturum_id} | {kayit.id} ↔ {o.kisi_adi} | {o.gun} | {o.saglayici.saglayici}:"
              f"{o.saglayici.model} | kayıtlı tur: {o.sira}. Çıkış: /cik")
        while True:
            try:
                metin = input("> ")
            except EOFError:
                break
            komut = metin.strip()
            if komut == "/cik":
                break
            if komut == "/durum":
                g, x = o.gunluk.pad, o.anlik
                print(f"gün: P={g.p:+.2f} A={g.a:+.2f} D={g.d:+.2f} | anlık: P={x.p:+.2f} A={x.a:+.2f} "
                      f"D={x.d:+.2f}\n{pad_sozel(x)}")
                continue
            if komut == "/bellek":
                for ol in o.olaylar():
                    print(f"[{ol.id}] önem {ol.onem:.2f} | {ol.ozet}")
                continue
            if komut == "/iliski":
                i = o.iliski
                print(f"güven={i.guven:+.3f} yakınlık={i.yakinlik:+.3f} ({i.kaynak}) — {iliski_sozel(i)}")
                continue
            if komut == "/istem":
                print(o.son_istem.metin() if o.son_istem else "(henüz istem yok)")
                continue
            try:
                t = o.tur(metin)
            except (SaglayiciHatasi, IstemTasmasi) as e:
                print(f"Hata: {e}", file=sys.stderr)
                continue
            ek = " [kesildi]" if t.kesildi else ""
            if t.ic_ses and a.ic_goster:
                print(f"  (iç: {t.ic_ses})")
            print(f"{kayit.id}: {t.yanit}{ek}   [{t.uyaran}]")
    return 0


def main(argv: list[str] | None = None) -> int:
    for akim in (sys.stdout, sys.stderr):
        if hasattr(akim, "reconfigure"):
            akim.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    try:
        if a.komut == "karakter-ekle":
            dogum = BirthData(date=a.tarih, time=a.saat, tz=a.tz, latitude=a.enlem, longitude=a.boylam,
                              place_name=a.yer, fold=a.fold)
            k = karakter_ekle(a.karakter_id, dogum, a.kart, a.klasor, uzerine_yaz=a.uzerine_yaz)
            print(f"karakter kaydedildi: {k.id} ({k.kart_turu} kartı, hash {k.kart_hash[:12]})")
            return 0
        if a.komut == "sohbet":
            return _sohbet(a)
        if a.komut == "senaryo":
            senaryo = senaryo_oku(a.dosya)
            if a.yas is not None:
                senaryo.yas = a.yas
            with Depo(a.db) as depo:
                def yaz(gun, t):
                    ek = " [kesildi]" if t.kesildi else (" [atlandı]" if t.atlandi else "")
                    print(f"{gun} #{t.sira} [{t.uyaran}] {t.kullanici_metni!r} → {t.yanit!r}{ek}")
                turlar = senaryo_calistir(senaryo, depo, _saglayici(a, senaryo.kosul.kart_turu),
                                          karakter_klasoru=a.klasor, her_tur=yaz, zorla=a.zorla)
            print(f"tamam: {len(turlar)} yeni tur")
            return 0
        if a.komut == "disa-aktar":
            with Depo(a.db) as depo:
                n = depo.disa_aktar(a.cikti, a.deney_id)
            print(f"{n} tur yazıldı: {a.cikti}")
            return 0
    except FileExistsError as e:
        print(f"Hata: kayıt zaten var: {e.filename} (ezmek için --uzerine-yaz)", file=sys.stderr)
        return 2
    except (SaglayiciHatasi, IstemTasmasi, ValidationError, LocalTimeError, EphemerisRangeError,
            FileNotFoundError, ValueError, OSError) as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
