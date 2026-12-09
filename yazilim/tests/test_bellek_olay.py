"""bellek: olay sınırı, önem, anahtar, özet, geri çağırma (elle hesaplanan örnek), ilişki, depo. Ağ yok."""

from __future__ import annotations

import datetime as dt
import math

import pytest

from bellek.depo import Depo
from bellek.geri_cagirma import geri_cagir, puan
from bellek.iliski import Iliski, gun_sonu_sonumu, guncelle, iliski_sozel
from bellek.olay import Olay, anahtarlar, olay_mi, onem, ozet

GUN = dt.date(2026, 12, 8)


# ---------------------------------------------------------------- olay sınırı ve önem

def test_olay_siniri_esik_alti_ustu():
    assert not olay_mi((0.24, 0.0, 0.0), "notr")
    assert not olay_mi((0.1, 0.1, 0.1), "notr")       # ‖·‖ ≈ 0,173
    assert olay_mi((0.25, 0.0, 0.0), "notr")
    assert olay_mi((0.15, 0.15, 0.15), "notr")        # ‖·‖ ≈ 0,26
    for u in ("ovgu", "elestiri", "kriz", "gormezden_gelinme"):
        assert olay_mi((0.0, 0.0, 0.0), u)


def test_onem():
    assert onem((0.3, 0.0, 0.0), "elestiri") == pytest.approx(0.5 * 0.3 / 0.6 + 0.5 * 0.7)
    assert onem((0.0, 0.0, 0.0), "kriz") == pytest.approx(0.5)
    assert onem((2.0, 0.0, 0.0), "kriz") == 1.0  # kırpılır


def test_anahtarlar_durak_ve_onek():
    assert anahtarlar("Bu ilacı neden yanlış verdin? Ve bu ilaç...") == ["ilacı", "ilaç", "verdi", "yanlı"]
    assert anahtarlar("ve ama bu") == []


def test_ozet_bicimi():
    uzun = "a" * 100
    o = ozet(GUN, "Deniz", "elestiri", uzun, "öfkeli")
    assert o == (f'2026-12-08: Deniz sana «{"a" * 80}» dedi (eleştiri, sana yönelik). '
                 "Sen kendini öfkeli hissettin.")


# ---------------------------------------------------------------- geri çağırma

def _olay(id_, gun, tur, onem_, anahtar, uyaran):
    return Olay(id=id_, karakter_id="k1", kisi_id="u1", gun=gun, tur_sira=tur, ozet=f"olay{id_}",
                anahtarlar=anahtar, uyaran=uyaran, onem=onem_, dpad=(0, 0, 0))


def test_geri_cagirma_elle_hesaplanan_ornek():
    a = _olay(1, dt.date(2026, 12, 6), 2, 0.5, ["eczan", "ilaç"], "elestiri")
    b = _olay(2, dt.date(2026, 12, 1), 5, 0.2, ["hava"], "ovgu")
    mesaj = ["ilaç", "yanlı"]
    # A: Δt = 2 + (1−2)/8 = 1,875; S = 4; R = e^(−0,46875) = 0,625784…; ilgi = 1/3 + 0,5
    assert puan(a, GUN, 1, mesaj, "elestiri") == pytest.approx(0.6503136038418365, abs=1e-12)
    # B: Δt = 7 + (1−5)/8 = 6,5; S = 2,2; R = 0,052102…; ilgi 0 → eşik altı
    assert puan(b, GUN, 1, mesaj, "elestiri") == pytest.approx(0.08084093523010061, abs=1e-12)
    sonuc = geri_cagir([b, a], GUN, 1, mesaj, "elestiri")
    assert [(o.id, round(p, 12)) for o, p in sonuc] == [(1, round(0.6503136038418365, 12))]
    assert 0.4 * math.exp(-1.875 / 4) + 0.15 + 0.3 * (1 / 3 + 0.5) == pytest.approx(sonuc[0][1])


def test_geri_cagirma_son_uc_tur_haric_ve_en_cok_iki():
    olaylar = [_olay(i, GUN, i, 0.9, ["x"], "kriz") for i in range(1, 5)]
    sonuc = geri_cagir(olaylar, GUN, 5, ["x"], "kriz")
    # tur 5'te: 2, 3, 4 son üç tur → hariç; yalnız 1
    assert [o.id for o, _ in sonuc] == [1]
    onceki_gun = [_olay(i, GUN - dt.timedelta(days=1), i, 0.9, ["x"], "kriz") for i in range(1, 5)]
    sonuc = geri_cagir(onceki_gun, GUN, 1, ["x"], "kriz")
    assert len(sonuc) == 2
    assert sonuc[0][1] >= sonuc[1][1]


# ---------------------------------------------------------------- ilişki

def test_elestiri_guveni_ovguden_cok_degistirir():
    sifir = Iliski()
    e, neden = guncelle(sifir, "elestiri")
    o, _ = guncelle(sifir, "ovgu")
    assert e.guven == pytest.approx(-0.09)    # η⁻(1+0)(−0,3), η⁻ = 0,30
    assert o.guven == pytest.approx(0.03)     # η⁺(1−0)(0,3), η⁺ = 0,10
    assert abs(e.guven) > abs(o.guven)
    assert neden == "uyaran:elestiri"


def test_iliski_sinirli_ve_sonum():
    x = Iliski()
    for _ in range(500):
        x, _ = guncelle(x, "ovgu")
    assert x.guven <= 1 and x.yakinlik <= 1
    y = gun_sonu_sonumu(Iliski(guven=0.3, yakinlik=0.05), 1)
    assert y.yakinlik == pytest.approx(0.03) and y.guven == 0.3
    assert gun_sonu_sonumu(Iliski(yakinlik=0.01), 1).yakinlik == 0.0      # 0'ı geçmez
    assert gun_sonu_sonumu(Iliski(yakinlik=-0.05), 2).yakinlik == pytest.approx(-0.01)
    assert "güven" in iliski_sozel(Iliski()).lower()


# ---------------------------------------------------------------- depo

def test_depo_olay_ve_iliski_kapsam(tmp_path):
    with Depo(tmp_path / "d.sqlite") as d:
        o = _olay(None, GUN, 3, 0.4, ["kelim"], "ovgu")
        oid = d.olay_ekle(o)
        d.olay_ekle(o.model_copy(update={"deney_id": "D2"}))
        d.commit()
        geri = d.olaylar("k1", "u1", "")
        assert [x.id for x in geri] == [oid] and geri[0].anahtarlar == ["kelim"]
        assert len(d.olaylar("k1", "u1", "D2")) == 1
        d.iliski_yaz("k1", "u1", "D1", Iliski(guven=0.2, yakinlik=-0.1), GUN, "test")
        d.commit()
        assert d.iliski_getir("k1", "u1", "D1") == (Iliski(guven=0.2, yakinlik=-0.1), GUN)
        assert d.iliski_getir("k1", "u1", "D2") == (Iliski(), None)


def test_kriz_ozeti_konusanin_adi_tirnaktan_once():
    o = ozet(GUN, "Deniz", "kriz", "Annem bu sabah hastaneye kaldırıldı", "kaygılı")
    assert o == ('2026-12-08: Deniz sana «Annem bu sabah hastaneye kaldırıldı» dedi '
                 "(Deniz'in kendi derdi; senin başına gelmedi). Sen kendini kaygılı hissettin.")
    assert o.index("Deniz sana") < o.index("«")
    for u in ("notr", "ovgu", "elestiri", "gormezden_gelinme"):
        s = ozet(GUN, "Deniz", u, "söz", "rahat")
        assert s.startswith('2026-12-08: Deniz sana «söz» dedi (')


def test_hatira_yonu_konusan_ve_hedef_acik():
    """Duman 3: "Bu fikrin saçma" eleştirisini Deniz yaptı, karakter değil; hedef karakter."""
    o = ozet(GUN, "Deniz", "elestiri", "Bu fikrin saçma, hiç mantıklı değil.", "öfkeli")
    assert 'Deniz sana «Bu fikrin saçma, hiç mantıklı değil.» dedi (eleştiri, sana yönelik)' in o
    assert "Ayşe'nin kendi derdi" in ozet(GUN, "Ayşe", "kriz", "Babam hasta", "kaygılı")


def test_iliski_eta_ve_asimetri():
    from bellek.iliski import ETA_ARTI, ETA_EKSI
    assert (ETA_ARTI, ETA_EKSI) == (0.10, 0.30) and ETA_EKSI == pytest.approx(3 * ETA_ARTI)


def test_iki_elestiri_guven_kademesini_dusurur_ovgu_daha_az_yukseltir():
    from bellek.iliski import GUVEN_SOZ, ILISKI_SINIRLAR
    from durum.soz import kademe
    x = Iliski()
    assert kademe(x.guven, ILISKI_SINIRLAR) == 2
    for _ in range(2):
        x, _ = guncelle(x, "elestiri")
    assert kademe(x.guven, ILISKI_SINIRLAR) == 1                 # nötr → "pek güvenmiyorsun"
    assert GUVEN_SOZ[1] in iliski_sozel(x).lower()
    y = Iliski()
    for _ in range(2):
        y, _ = guncelle(y, "ovgu")
    assert 0 < y.guven < abs(x.guven)                            # eşit sayıda övgü daha az yükseltir
    # sınırlar simetrik ve beş kademe
    assert ILISKI_SINIRLAR == (-0.35, -0.1, 0.1, 0.35)
    assert [kademe(v, ILISKI_SINIRLAR) for v in (-0.5, -0.2, 0.0, 0.2, 0.5)] == [0, 1, 2, 3, 4]
