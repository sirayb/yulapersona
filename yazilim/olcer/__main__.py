"""CLI: python -m olcer {rapor, ice-aktar-claude-code, tahmin, kur}"""

from __future__ import annotations

import argparse
import sys

from . import claude_code, defter, rapor
from .kur import kur_getir
from .fiyat import fiyatlari_yukle


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(prog="python -m olcer", description="LLM kullanım/harcama ölçer")
    ap.add_argument("--db", help="SQLite yolu (varsayılan yazilim/veri/olcer.sqlite veya OLCER_DB)")
    alt = ap.add_subparsers(dest="komut", required=True)

    r = alt.add_parser("rapor", help="token ve maliyet raporu")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--gun", action="store_true", help="gün kırılımı ekle")
    g.add_argument("--ay", action="store_true", help="ay kırılımı ekle")
    r.add_argument("--amac")
    r.add_argument("--model")

    i = alt.add_parser("ice-aktar-claude-code", help="Claude Code transkriptlerini içe aktar")
    i.add_argument("--kok", help="transkript klasörü (varsayılan: repo ve yönlendirmeli üst klasör için var olan "
                                  "Claude Code klasörleri; OLCER_CC_KOK ile tek klasör)")

    t = alt.add_parser("tahmin", help="tur sayısı ve token profilinden maliyet tahmini")
    t.add_argument("--tur", type=int, required=True)
    t.add_argument("--girdi", type=int, required=True, help="tur başı girdi token")
    t.add_argument("--cikti", type=int, required=True, help="tur başı çıktı token")
    t.add_argument("--cache-okuma", type=int, default=0)
    t.add_argument("--cache-yazma", type=int, default=0, help="tur başı 5 dk önbellek yazma")
    t.add_argument("--cache-yazma-1sa", type=int, default=0, help="tur başı 1 saat önbellek yazma")
    t.add_argument("--model", required=True)
    t.add_argument("--saglayici", choices=defter.SAGLAYICILAR)
    t.add_argument("--ay-sayisi", type=int, default=10)

    k = alt.add_parser("kur", help="geçerli USD_TRY kurunu göster; değer verilirse elle geçersiz kılma "
                                   "('yok' = kaldır, TCMB kullanılır)")
    k.add_argument("deger", nargs="?")

    a = ap.parse_args(argv)
    try:
        ayar = rapor.ayarlari_yukle()
    except ValueError as exc:  # ör. OLCER_USD_TRY=abc veya <= 0
        print(f"Hata: ayarlar okunamadı: {exc}", file=sys.stderr)
        return 2

    def kurlu_ayar():
        k = kur_getir(a.db, elle=ayar.get("USD_TRY"))
        return {**ayar, "USD_TRY": k.deger}, k.aciklama

    if a.komut == "rapor":
        try:
            satirlar = defter.satirlar(a.db, amac=a.amac, model=a.model)
            ayar_k, aciklama = kurlu_ayar()
            print(rapor.rapor_metni(satirlar, fiyatlari_yukle(), ayar_k, gunluk=a.gun, aylik=a.ay,
                                    kur_aciklama=aciklama))
        except ValueError as exc:
            print(f"Hata: {exc}", file=sys.stderr)
            return 2
    elif a.komut == "ice-aktar-claude-code":
        s = claude_code.ice_aktar(a.kok, a.db)
        print(f"dosya: {s.dosya} | usage satırı: {s.kullanim_satiri} | tekil mesaj: {s.tekil_mesaj} | "
              f"yeni: {s.yeni} | zaten vardı: {s.zaten_vardi} | bozuk satır: {s.bozuk_satir}")
    elif a.komut == "tahmin":
        try:
            ayar_k, aciklama = kurlu_ayar()
            sonuc = rapor.tahmin(
                fiyatlari_yukle(), ayar_k, model=a.model, tur=a.tur, girdi=a.girdi, cikti=a.cikti,
                cache_okuma=a.cache_okuma, cache_yazma=a.cache_yazma, cache_yazma_1sa=a.cache_yazma_1sa,
                saglayici=a.saglayici, ay_sayisi=a.ay_sayisi,
            )
            print(rapor.tahmin_metni(sonuc, ayar_k["USD_TRY"], aciklama))
        except ValueError as exc:
            print(f"Hata: {exc}", file=sys.stderr)
            return 2
    elif a.komut == "kur":
        try:
            if a.deger is not None:
                if a.deger.lower() in ("yok", "null"):
                    yeni = None
                else:
                    try:
                        yeni = float(a.deger.replace(",", "."))
                    except ValueError as exc:
                        raise ValueError("Kur sayısal olmalı; 'yok' veya pozitif bir değer girin.") from exc
                rapor.kur_ayarla(yeni)
                ayar = rapor.ayarlari_yukle()
                print(f"elle geçersiz kılma: {ayar['USD_TRY'] or 'yok (TCMB kullanılır)'}")
            ayar_k, aciklama = kurlu_ayar()
            print(f"USD_TRY = {ayar_k['USD_TRY'] or 'kur yok'} ({aciklama})")
        except ValueError as exc:
            print(f"Hata: {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
