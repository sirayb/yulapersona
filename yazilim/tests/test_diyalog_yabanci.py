"""Yabancı sözcük ölçümü (yalnız ölçüm) ve senaryoda istem taşması."""

from __future__ import annotations

import json

import pytest

from bellek.depo import Depo
from diyalog.saglayici import SahteDiyalog
from diyalog.senaryo import Senaryo, senaryo_calistir
from diyalog.yabanci import yabanci_mi, yabanci_sozcuk_say
from test_diyalog_dongu import klasor  # noqa: F401  (fixture)
from test_diyalog_dongu import _gecici  # noqa: F401  (autouse fixture)


@pytest.mark.parametrize("metin,beklenen", [
    ("Bugün hava çok güzel, işe gidiyorum.", 0),
    ("That is perfect, thanks!", 3),
    ("Bu iş worksı gibi duruyor", 1),
    ("Çok iyi, okay.", 1),
    ("", 0),
    ("Annem can sıkıntısıyla gelmiş, çaycı Hasan'a uğradık.", 0),
])
def test_yabanci_sozcuk_say(metin, beklenen):
    assert yabanci_sozcuk_say(metin) == beklenen


def test_yabanci_mi_kaliplar():
    assert yabanci_mi("perfect") and yabanci_mi("worksı") and yabanci_mi("running")
    assert not yabanci_mi("merhaba") and not yabanci_mi("şiirler")


def test_tur_kaydinda_yabanci_sozcuk(tmp_path, klasor):  # noqa: F811
    s = SahteDiyalog(yanitlar=[json.dumps({"ic": "It is fine.", "yanit": "Perfect, tamam."})])
    sen = Senaryo.model_validate({"karakter_id": "k1", "kisi_id": "u1", "deney_id": "Y",
                                  "gunler": [{"gun": "2026-12-08", "turlar": [{"metin": "selam"}]}]})
    with Depo(tmp_path / "y.sqlite") as d:
        (k,) = senaryo_calistir(sen, d, s, karakter_klasoru=klasor)
        assert k.yabanci_sozcuk == 2 and not k.atlandi          # fine, perfect
        assert d.con.execute("SELECT yabanci_sozcuk FROM tur").fetchone()[0] == 2


def test_senaryoda_istem_tasmasi_kosuyu_durdurmaz(tmp_path, klasor, capsys):  # noqa: F811
    s = SahteDiyalog()
    sen = Senaryo.model_validate({"karakter_id": "k1", "kisi_id": "u1", "kisi_adi": "Deniz",
                                  "deney_id": "T", "gunler": [{"gun": "2026-12-08", "turlar": [
                                      {"metin": "Merhaba", "uyaran": "notr"},
                                      {"metin": "x" * 20000, "uyaran": "elestiri"},
                                      {"metin": "Hâlâ orada mısın?", "uyaran": "notr"}]}]})
    uyarilar: list[str] = []
    with Depo(tmp_path / "t.sqlite") as d:
        turlar = senaryo_calistir(sen, d, s, karakter_klasoru=klasor, uyari=uyarilar.append)
        assert [t.atlandi for t in turlar] == [False, True, False]
        assert turlar[1].yanit == "" and turlar[1].sira == 2 and turlar[2].sira == 3
        assert len(s.istemler) == 2 and len(uyarilar) == 1 and "atlandı" in uyarilar[0]
        satir = d.con.execute("SELECT sira, atlandi, yanit FROM tur ORDER BY sira").fetchall()
        assert [tuple(r) for r in satir] == [(1, 0, satir[0][2]), (2, 1, ""), (3, 0, satir[2][2])]
        # atlanan tur geçmişe girmez, ilişkiyi/olayı değiştirmez
        assert all("x" * 50 not in m["content"] for m in s.istemler[-1]["mesajlar"])
        assert d.con.execute("SELECT COUNT(*) FROM olay WHERE tur_sira=2").fetchone()[0] == 0
        # devam: aynı senaryo yeniden çalıştırılınca yeni tur yok
        assert senaryo_calistir(sen, d, SahteDiyalog(), karakter_klasoru=klasor) == []

    # uyarı verilmezse stderr'e yazılır
    with Depo(tmp_path / "t2.sqlite") as d:
        senaryo_calistir(sen.model_copy(update={"deney_id": "T2"}), d, SahteDiyalog(), karakter_klasoru=klasor)
    assert "atlandı" in capsys.readouterr().err
