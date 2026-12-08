"""CLI: python -m kart {girdi, uret, denetle}

Doğum verisi yalnız burada kodla haritaya çevrilir; LLM'e yalnız `KartGirdisi` gider.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from harita.__main__ import _add_birth_args
from harita.ephemeris import EphemerisRangeError, LocalTimeError
from harita.models import BirthData
from harita.natal import natal_chart

from .girdi import YAS_UST_SINIR, KartGirdisi, kart_girdisi
from .sema import KarakterKarti, denetle
from .uretici import (
    AnthropicSaglayici,
    OllamaSaglayici,
    SaglayiciHatasi,
    kart_kaydet,
    kart_uret,
    kart_yolu,
    kullanici_istemi,
    sistem_istemi,
)


def _yas(s: str) -> int:
    v = int(s)
    if not 0 <= v <= YAS_UST_SINIR:
        raise argparse.ArgumentTypeError(f"yaş 0..{YAS_UST_SINIR} olmalı")
    return v


def _girdi_args(p: argparse.ArgumentParser) -> None:
    _add_birth_args(p)
    p.add_argument("--meslek", required=True)
    p.add_argument("--cinsiyet", default=None, help="Opsiyonel; verilmezse cinsiyetsiz girdi")
    p.add_argument("--yas", type=_yas, required=True)


def _girdi(a: argparse.Namespace) -> KartGirdisi:
    birth = BirthData(date=a.tarih, time=a.saat, tz=a.tz, latitude=a.enlem, longitude=a.boylam,
                      place_name=a.yer, fold=a.fold)
    return kart_girdisi(natal_chart(birth), meslek=a.meslek, yas=a.yas, cinsiyet=a.cinsiyet)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m kart", description=__doc__)
    alt = ap.add_subparsers(dest="komut", required=True)

    g = alt.add_parser("girdi", help="LLM'e gidecek girdiyi göster (çağrı yok)")
    _girdi_args(g)
    g.add_argument("--istem", action="store_true", help="tam sistem + kullanıcı istemini göster")

    u = alt.add_parser("uret", help="kart üret ve kaydet")
    _girdi_args(u)
    u.add_argument("--saglayici", choices=("ollama", "anthropic"), required=True)
    u.add_argument("--model", required=True)
    u.add_argument("--karakter-id", required=True)
    u.add_argument("--deney-id", default=None)
    u.add_argument("--deneme", type=int, default=2, help="hata halinde en fazla yeniden deneme")
    u.add_argument("--klasor", default=None, help="çıktı klasörü (vars. yazilim/veri/kartlar)")
    u.add_argument("--num-ctx", type=int, default=16384,
                   help="Ollama bağlam penceresi, girdi+çıktı toplamı (yalnız ollama için anlamlı)")
    u.add_argument("--effort", default=None, help="Anthropic output_config.effort")
    u.add_argument("--uzerine-yaz", action="store_true",
                   help="aynı karakter-id'li kart dosyası varsa ez (vars. hata; kart bir kez üretilir)")

    d = alt.add_parser("denetle", help="kaydedilmiş kartı şemaya ve girdiye göre denetle")
    d.add_argument("dosya", type=Path)
    d.add_argument("--girdi", type=Path, default=None,
                   help="girdi JSON (dosya kart_kaydet çıktısıysa içindeki girdi kullanılır)")
    return ap


def _denetle(a: argparse.Namespace) -> int:
    try:
        veri = json.loads(a.dosya.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print(f"Hata: kart dosyası okunamadı: {a.dosya}", file=sys.stderr)
        return 2
    kart_verisi = veri.get("kart", veri) if isinstance(veri, dict) and "meta" in veri else veri
    if kart_verisi is None:
        print("Hata: dosyada kart yok (üretim başarısız kaydedilmiş)", file=sys.stderr)
        return 1
    try:
        kart = KarakterKarti.model_validate(kart_verisi)
    except ValidationError as e:
        print(f"ŞEMA HATASI:\n{e}")
        return 1
    if a.girdi:
        try:
            girdi_verisi = json.loads(a.girdi.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            print(f"Hata: girdi dosyası okunamadı: {a.girdi}", file=sys.stderr)
            return 2
    else:
        girdi_verisi = veri.get("girdi") if isinstance(veri, dict) else None
    if girdi_verisi is None:
        print("Uyarı: anlamsal denetim yapılmadı; girdi yok (--girdi verin)", file=sys.stderr)
        return 3
    try:
        girdi = KartGirdisi.model_validate(girdi_verisi)
    except ValidationError as e:
        print(f"Hata: girdi şemaya uymuyor ({e.error_count()} hata):", file=sys.stderr)
        for h in e.errors()[:10]:
            print(f"  - {'.'.join(str(p) for p in h['loc']) or '(kök)'}: {h['msg']}", file=sys.stderr)
        return 2
    hatalar = denetle(kart, girdi)
    if hatalar:
        print("DENETİM HATALARI:")
        for h in hatalar:
            print(f"- {h}")
        return 1
    print("geçti: şema ve anlamsal denetim")
    return 0


def main(argv: list[str] | None = None) -> int:
    for akim in (sys.stdout, sys.stderr):
        if hasattr(akim, "reconfigure"):
            akim.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    if a.komut == "denetle":
        return _denetle(a)
    try:
        girdi = _girdi(a)
    except (ValidationError, LocalTimeError, EphemerisRangeError, ValueError) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    if a.komut == "girdi":
        if a.istem:
            print("=== SİSTEM ===\n" + sistem_istemi() + "\n=== KULLANICI ===\n" + kullanici_istemi(girdi))
        else:
            print(girdi.model_dump_json(indent=2))
        return 0

    if a.deneme < 0:
        print("Hata: --deneme >= 0 olmalı", file=sys.stderr)
        return 2
    try:  # LLM çağrısından ÖNCE: geçersiz kimlik / var olan kart için para harcanmasın
        hedef = kart_yolu(a.karakter_id, a.klasor)
    except ValueError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    if hedef.exists() and not a.uzerine_yaz:
        print(f"Hata: kart zaten var: {hedef} (kart bir kez üretilir; ezmek için --uzerine-yaz)",
              file=sys.stderr)
        return 2

    if a.saglayici == "ollama":
        saglayici = OllamaSaglayici(a.model, num_ctx=a.num_ctx)
    else:
        saglayici = AnthropicSaglayici(a.model, effort=a.effort)
    try:
        sonuc = kart_uret(girdi, saglayici, a.karakter_id, deneme=a.deneme, deney_id=a.deney_id)
    except (SaglayiciHatasi, ValueError) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    try:
        yol = kart_kaydet(sonuc, a.klasor, uzerine_yaz=a.uzerine_yaz)
    except (FileExistsError, ValueError, OSError) as exc:
        print(f"Hata: kart kaydedilemedi: {exc}", file=sys.stderr)
        return 2
    m = sonuc.meta
    print(f"{'GEÇTİ' if sonuc.basarili else 'KALDI'} | deneme: {m['deneme_sayisi']} | "
          f"süre: {m['sure_s']} s | dosya: {yol}")
    for i, h in enumerate(m["deneme_hatalari"], 1):
        tur = m["deneme_turleri"][i - 1]
        print(f"  deneme {i} ({tur}): {len(h)} hata" + "".join(f"\n    - {x}" for x in h[:20]))
    return 0 if sonuc.basarili else 1


if __name__ == "__main__":
    raise SystemExit(main())
