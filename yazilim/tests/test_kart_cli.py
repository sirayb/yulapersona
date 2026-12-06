"""kart CLI hata ve eksik girdi davranışları."""

from __future__ import annotations

import json

from kart.__main__ import main as kart_main
from kart_ornek import ornek_girdi, ornek_kart_verisi


def test_denetle_girdisiz_kart_uyari_ve_cikis_kodu(tmp_path, capsys):
    kart = tmp_path / "ciplak.json"
    kart.write_text(
        json.dumps(ornek_kart_verisi(ornek_girdi()), ensure_ascii=False),
        encoding="utf-8",
    )

    assert kart_main(["denetle", str(kart)]) == 3
    captured = capsys.readouterr()
    assert "anlamsal denetim yapılmadı" in captured.err


def test_denetle_olmayan_dosya_traceback_yerine_hata(tmp_path, capsys):
    olmayan = tmp_path / "yok.json"

    assert kart_main(["denetle", str(olmayan)]) == 2
    captured = capsys.readouterr()
    assert "Hata:" in captured.err
    assert str(olmayan) in captured.err
    assert "Traceback" not in captured.err


def test_denetle_gecersiz_girdi_semasi_turkce_hata_kodu_2(tmp_path, capsys):
    kart = tmp_path / "kart.json"
    kart.write_text(json.dumps(ornek_kart_verisi(ornek_girdi()), ensure_ascii=False), encoding="utf-8")
    girdi = tmp_path / "girdi.json"
    girdi.write_text(json.dumps({"meslek": "x"}), encoding="utf-8")

    assert kart_main(["denetle", str(kart), "--girdi", str(girdi)]) == 2
    err = capsys.readouterr().err
    assert "Hata: girdi şemaya uymuyor" in err
    assert "Traceback" not in err


def test_denetle_kayitli_dosyada_bozuk_girdi_kod_2(tmp_path, capsys):
    kart = tmp_path / "kayit.json"
    kart.write_text(json.dumps({"kart": ornek_kart_verisi(ornek_girdi()), "girdi": {"yas": "x"},
                                "meta": {}}, ensure_ascii=False), encoding="utf-8")
    assert kart_main(["denetle", str(kart)]) == 2
    assert "girdi şemaya uymuyor" in capsys.readouterr().err
