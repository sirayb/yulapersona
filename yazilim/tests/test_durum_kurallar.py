"""durum: kural tablosu (her satır), ağırlıklar, günlük PAD aralığı/ayrışma, kayma ve sözel ifade. Ağ yok."""

from __future__ import annotations

import datetime as dt
import json
import math
import re

import pytest

from durum.__main__ import main as durum_main
from durum.gunluk import gunluk_durum, katki, katkilar, pad_topla
from durum.kayma import SIFIR, anlik_pad, kayma_adim
from durum.kurallar import KAZANC, KURAL_SURUMU, LAMBDA, TABLO
from durum.modeller import PAD
from durum.soz import kademe, pad_sozel, sekizli
from harita import Aspect, BirthData, natal_chart
from kart_ornek import DOGUM

# Tasarım belgesindeki tablonun BAĞIMSIZ kopyası (kurallar.py'den okunmaz).
BEKLENEN = {
    "Sun":     [(0.2, 0.1, 0.2), (-0.1, 0.2, 0.1), (0.1, 0.2, 0.2)],
    "Moon":    [(0.3, 0, 0), (-0.3, 0.2, -0.1), (0, 0.2, 0)],
    "Mercury": [(0.1, 0.2, 0.1), (-0.1, 0.3, -0.1), (0, 0.3, 0)],
    "Venus":   [(0.4, 0, 0), (-0.1, 0.1, 0), (0.3, 0, 0)],
    "Mars":    [(0.1, 0.3, 0.3), (-0.3, 0.4, 0.3), (0, 0.4, 0.3)],
    "Jupiter": [(0.4, 0.1, 0.3), (0.1, 0.2, 0.1), (0.3, 0.1, 0.2)],
    "Saturn":  [(0, -0.2, 0.2), (-0.4, -0.3, -0.2), (-0.2, -0.2, 0)],
    "Uranus":  [(0.1, 0.3, 0.1), (-0.2, 0.4, -0.2), (0, 0.4, 0)],
    "Neptune": [(0.1, -0.2, -0.1), (-0.2, -0.2, -0.3), (0, -0.2, -0.2)],
    "Pluto":   [(0.1, 0.2, 0.3), (-0.3, 0.3, 0.2), (-0.1, 0.3, 0.2)],
}
H = {"Moon": 1.0, "Sun": 0.8, "Mercury": 0.8, "Venus": 0.8, "Mars": 0.8, "Jupiter": 0.6,
     "Saturn": 0.6, "Uranus": 0.5, "Neptune": 0.5, "Pluto": 0.5}
SINIF_ACILARI = {0: ("trine", "sextile"), 1: ("square", "opposition"), 2: ("conjunction",)}
TAM = {"conjunction": 0.0, "sextile": 60.0, "square": 90.0, "trine": 120.0, "opposition": 180.0}


def aci(transit: str, natal: str, tur: str, orb: float = 0.0, faz: str | None = "exact") -> Aspect:
    return Aspect(body1=transit, body2=natal, type=tur, exact_angle=TAM[tur],
                  actual_angle=TAM[tur] + orb if TAM[tur] + orb <= 180 else TAM[tur] - orb,
                  orb=orb, phase=faz)


@pytest.mark.parametrize("transit", list(BEKLENEN))
@pytest.mark.parametrize("sinif", [0, 1, 2], ids=["uyumlu", "gergin", "kavusum"])
def test_kural_tablosu_satiri(transit, sinif):
    for tur in SINIF_ACILARI[sinif]:
        k = katki(aci(transit, "Sun", tur))
        beklenen_v = BEKLENEN[transit][sinif]
        assert k is not None
        assert k.vektor == pytest.approx(beklenen_v)
        assert k.agirlik == pytest.approx(H[transit])  # t(Güneş)=1, f(exact)=1, orb 0
        pad = pad_topla([k])
        assert pad.vektor() == pytest.approx(tuple(math.tanh(KAZANC[b] * H[transit] * x) for b, x in zip("pad", beklenen_v)))


def test_tabloda_fazla_satir_yok_ve_surum():
    assert set(TABLO) == set(BEKLENEN)
    assert KURAL_SURUMU == "pad-kural-2"
    assert dict(KAZANC) == {"p": 1.7, "a": 2.5, "d": 3.2}


def test_dugum_katki_yok():
    assert katki(aci("TrueNode", "Sun", "conjunction")) is None


def test_agirlik_carpanlari():
    # orb yarı → (1 − 0,5); ayrılan 0,7; natal Merkür 0,7; diğer (Satürn) 0,4
    assert katki(aci("Sun", "Sun", "trine", orb=1.0)).agirlik == pytest.approx(0.8 * 0.5)
    assert katki(aci("Sun", "Sun", "trine", faz="separating")).agirlik == pytest.approx(0.8 * 0.7)
    assert katki(aci("Sun", "Sun", "trine", faz="applying")).agirlik == pytest.approx(0.8)
    assert katki(aci("Sun", "Mercury", "trine")).agirlik == pytest.approx(0.8 * 0.7)
    assert katki(aci("Sun", "Saturn", "trine")).agirlik == pytest.approx(0.8 * 0.4)
    # Ay'da orb_max 6°: 3° → yarı
    assert katki(aci("Moon", "Moon", "trine", orb=3.0)).agirlik == pytest.approx(0.5)
    # orb sınırında ağırlık 0 → katkı yok
    assert katki(aci("Sun", "Sun", "trine", orb=2.0)) is None


def test_toplam_tanh_ve_aralik():
    # Çok sayıda güçlü katkı bile [-1, 1] dışına çıkamaz.
    kat = katkilar([aci("Mars", "Sun", "square")] * 20)
    pad = pad_topla(kat)
    assert all(-1 <= x <= 1 for x in pad.vektor())
    assert pad.p == pytest.approx(math.tanh(KAZANC["p"] * 20 * 0.8 * -0.3))


IKINCI = BirthData(date=dt.date(1985, 11, 3), time=dt.time(6, 10), tz="Europe/Istanbul",
                   latitude=39.93, longitude=32.85)


@pytest.fixture(scope="module")
def nataller():
    return natal_chart(DOGUM), natal_chart(IKINCI)


def test_gunluk_pad_aralik_ve_deterministik(nataller):
    n1, _ = nataller
    bas = dt.date(2026, 12, 1)
    for i in range(31):
        g = gunluk_durum("k1", n1, bas + dt.timedelta(days=i))
        assert all(-1 <= x <= 1 for x in g.pad.vektor())
        assert g.kural_surumu == KURAL_SURUMU
    a = gunluk_durum("k1", n1, bas)
    b = gunluk_durum("k1", n1, bas)
    assert a.model_dump_json() == b.model_dump_json()


def test_ayni_gun_iki_karakter_farkli(nataller):
    n1, n2 = nataller
    gun = dt.date(2026, 12, 8)
    a, b = gunluk_durum("k1", n1, gun), gunluk_durum("k2", n2, gun)
    assert a.pad != b.pad
    # katkı dökümü açılardan geliyor: her katkının transit/natal/vektörü tabloyla uyumlu
    for k in a.katkilar:
        assert k.transit in BEKLENEN


# ---------------------------------------------------------------- kayma

PAD_GUN = PAD(p=0.1, a=0.0, d=0.2)


def test_elestiri_p_dusurur_d_isareti_gunluk_d():
    d = kayma_adim(SIFIR, "elestiri", PAD_GUN)
    assert d == pytest.approx((-0.3, 0.2, 0.15))
    d_neg = kayma_adim(SIFIR, "elestiri", PAD(p=0, a=0, d=-0.1))
    assert d_neg[2] == pytest.approx(-0.15)
    assert anlik_pad(PAD_GUN, d).p < PAD_GUN.p


def test_kayma_sonum_ve_kirpma():
    d1 = kayma_adim(SIFIR, "ovgu", PAD_GUN)
    d2 = kayma_adim(d1, "notr", PAD_GUN)
    assert d2 == pytest.approx(tuple(LAMBDA * x for x in d1))
    d = SIFIR
    for _ in range(20):
        d = kayma_adim(d, "kriz", PAD_GUN)
    p = anlik_pad(PAD(p=0, a=0.9, d=0), d)
    assert p.a == 1.0 and all(-1 <= x <= 1 for x in p.vektor())
    with pytest.raises(ValueError):
        kayma_adim(SIFIR, "bilinmeyen", PAD_GUN)


# ---------------------------------------------------------------- sözel

@pytest.mark.parametrize("x,k", [(-1, 0), (-0.61, 0), (-0.6, 1), (-0.21, 1), (-0.2, 2), (0.2, 2),
                                 (0.21, 3), (0.6, 3), (0.61, 4), (1, 4)])
def test_kademe_sinirlari(x, k):
    assert kademe(x) == k


def test_sozel_sayi_icermez_ve_sekizli():
    for p in (-0.9, -0.3, 0, 0.4, 0.9):
        for a in (-0.7, 0.1, 0.8):
            for d in (-0.5, 0.0, 0.7):
                metin = pad_sozel(PAD(p=p, a=a, d=d))
                assert not re.search(r"\d", metin)
    assert sekizli(PAD(p=0.5, a=0.5, d=0.5)) == "coşkulu"
    assert sekizli(PAD(p=-0.5, a=0.5, d=-0.5)) == "kaygılı"
    assert sekizli(PAD(p=0.5, a=-0.5, d=0.5)) == "rahat"


# ---------------------------------------------------------------- CLI

def test_cli_dagilim_ornek(capsys):
    assert durum_main(["dagilim", "--ornek", "2", "--baslangic", "2026-12-01", "--bitis", "2026-12-10"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["gun_sayisi"] == 10 and len(r["karakterler"]) == 2
    assert set(r["toplam"]) == {"p", "a", "d"}


def test_cli_dagilim_bos_hata(capsys):
    assert durum_main(["dagilim", "--baslangic", "2026-12-01", "--bitis", "2026-12-02"]) == 2


def test_kazanc_boyut_basina_uygulanir():
    # Tek katkı: Mars gergin (−0,3, 0,4, 0,3), h = 0,8 → PAD = tanh(KAZANC[b]·0,8·v_b)
    pad = pad_topla(katkilar([aci("Mars", "Sun", "square")]))
    assert pad.p == pytest.approx(math.tanh(KAZANC["p"] * 0.8 * -0.3))
    assert pad.a == pytest.approx(math.tanh(KAZANC["a"] * 0.8 * 0.4))
    assert pad.d == pytest.approx(math.tanh(KAZANC["d"] * 0.8 * 0.3))
    assert set(KAZANC) == {"p", "a", "d"} and all(k > 1.0 for k in KAZANC.values())


def test_kalibrasyon_dagilimi_hedefte():
    # Küçük örnek (kurgusal doğum, 120 gün): std hedef aralığında, uç gün oranı < %5.
    from durum.__main__ import dagilim, ornek_dogumlar
    from durum.kurallar import STD_HEDEF, UC_ORAN_HEDEF

    r = dagilim(ornek_dogumlar(6), [dt.date(2026, 1, 1) + dt.timedelta(days=i) for i in range(120)])
    for b in "pad":
        assert STD_HEDEF[0] <= r["toplam"][b]["std"] <= STD_HEDEF[1], (b, r["toplam"][b])
        assert r["toplam"][b]["std_hedefte"]
        assert r["toplam"][b]["uc_oran"] < UC_ORAN_HEDEF, (b, r["toplam"][b])
