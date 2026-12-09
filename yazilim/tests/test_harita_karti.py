"""harita.extended + harita_karti testleri. Yalnız sentetik / kamuya açık tarihler (J2000 vb.)."""

from __future__ import annotations

import datetime as dt
import json
import re

import pytest

from harita import ASPECT_ANGLES, NATAL_ORBS, natal_chart
from harita.aspects import EXTENDED_ASPECT_ANGLES, angular_distance, find_aspect
from harita.extended import (
    ASTEROID_FILE,
    EXTENDED_NATAL_ORBS,
    extended_chart,
    ephe_dir,
    is_day,
    sun_altitude,
    part_of_fortune,
    south_node,
)
from harita.models import BirthData, PlanetPosition
from harita_karti import harita_karti, index_html, kart_html
from harita_karti.__main__ import main as cli
from harita_karti.hesap import (
    ay_fazi,
    declination,
    bicim,
    derece_metni,
    duragan_mi,
    dignities,
    harita_sekli,
    kaliplar,
    karsilikli_kabuller,
)
from harita_karti.metin import gunluk_metin, kart_md, kart_metin
from harita_karti.model import AciSatiri
from harita_karti.toplu import TopluHata, girdi_oku, toplu_uret

# Kamuya açık/sentetik: J2000 anı Greenwich; ikincisi README örneği (kurgusal).
J2000 = BirthData(date=dt.date(2000, 1, 1), time=dt.time(12, 0), tz="UTC",
                  latitude=51.48, longitude=0.0)
SENTETIK = BirthData(date=dt.date(1990, 5, 17), time=dt.time(14, 30), tz="Europe/Istanbul",
                     latitude=41.02, longitude=40.52)
HAS_ASTEROIDS = (ephe_dir() / ASTEROID_FILE).is_file()
BASE = ["Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune",
        "Pluto", "TrueNode"]
DERIVED = ["Lilith", "SouthNode", "PartOfFortune", "Vertex", "Ascendant", "Midheaven"]
ASTEROIDS = ["Chiron", "Ceres", "Pallas", "Juno", "Vesta"]


@pytest.fixture(scope="module")
def kart():
    return harita_karti(SENTETIK, "test-1", "kadin")


# --- harita.extended -------------------------------------------------------------------------

def test_varsayilan_aci_kumesi_degismedi():
    assert "quincunx" not in ASPECT_ANGLES
    assert "quincunx" not in NATAL_ORBS
    assert all(a.type != "quincunx" for a in natal_chart(SENTETIK).aspects)


def test_extended_temel_harita_ile_ayni():
    ext = extended_chart(SENTETIK)
    base = natal_chart(SENTETIK)
    assert ext.natal.model_dump() == base.model_dump()
    assert [p.name for p in ext.points[:11]] == BASE


def test_yeni_cisimler_var():
    names = {p.name for p in extended_chart(J2000).points}
    assert set(BASE + DERIVED) <= names
    if HAS_ASTEROIDS:
        assert set(ASTEROIDS) <= names
    else:
        assert not set(ASTEROIDS) & names


@pytest.mark.skipif(not HAS_ASTEROIDS, reason=f"{ASTEROID_FILE} yok (isteğe bağlı dosya)")
def test_asteroitler_j2000_kaba_konum():
    # J2000'de Kiron yaklaşık Yay 11–12°; yalnız kaba makullük kontrolü.
    chiron = next(p for p in extended_chart(J2000).points if p.name == "Chiron")
    assert chiron.sign == "Sagittarius" and 10.0 < chiron.degree_in_sign < 13.0


def test_asteroit_dosyasi_yoksa_atlanir_uyari_verir(tmp_path):
    ext = extended_chart(J2000, ephe_path=tmp_path)
    names = {p.name for p in ext.points}
    assert not set(ASTEROIDS) & names
    assert "Lilith" in names
    assert ext.asteroid_file is None
    assert any(ASTEROID_FILE in w for w in ext.warnings)


def test_guney_dugum_kuzey_arti_180():
    ext = extended_chart(SENTETIK)
    by = {p.name: p for p in ext.points}
    assert by["SouthNode"].longitude == pytest.approx((by["TrueNode"].longitude + 180) % 360)
    assert south_node(350.0) == pytest.approx(170.0)


def test_sans_noktasi_gunduz_gece_formulu():
    assert part_of_fortune(10.0, 100.0, 130.0, day=True) == pytest.approx(40.0)   # ASC+Ay−Gün
    assert part_of_fortune(10.0, 100.0, 130.0, day=False) == pytest.approx(340.0)  # ASC+Gün−Ay
    assert is_day(0.1) and not is_day(-0.1)
    for b in (J2000, SENTETIK):
        ext = extended_chart(b)
        by = {p.name: p.longitude for p in ext.points}
        exp = part_of_fortune(by["Ascendant"], by["Sun"], by["Moon"], ext.is_day_chart)
        assert by["PartOfFortune"] == pytest.approx(exp)
    # J2000 öğle Greenwich: Güneş ufkun üstünde -> gündüz; yükselti ≈ 90 − 51.48 − 23.0.
    e = extended_chart(J2000)
    assert e.is_day_chart and e.sun_altitude == pytest.approx(15.5, abs=0.3)


# Kamuya açık coğrafya: Tromsø (69.65K, 18.96D) — kutup gecesi / gece yarısı güneşi.
TROMSO_KIS_OGLE = BirthData(date=dt.date(2001, 12, 21), time=dt.time(12, 0), tz="Europe/Oslo",
                            latitude=69.65, longitude=18.96)
TROMSO_YAZ_GECE = BirthData(date=dt.date(2001, 6, 21), time=dt.time(0, 30), tz="Europe/Oslo",
                            latitude=69.65, longitude=18.96)


def test_gunduz_gece_gunes_yukseltisi_kutup():
    kis = extended_chart(TROMSO_KIS_OGLE)   # öğle ama kutup gecesi -> gece
    yaz = extended_chart(TROMSO_YAZ_GECE)   # gece yarısı ama gece yarısı güneşi -> gündüz
    assert not kis.is_day_chart and kis.sun_altitude < 0
    assert yaz.is_day_chart and yaz.sun_altitude > 0
    for ext in (kis, yaz):
        by = {p.name: p.longitude for p in ext.points}
        exp = part_of_fortune(by["Ascendant"], by["Sun"], by["Moon"], ext.is_day_chart)
        assert by["PartOfFortune"] == pytest.approx(exp)
    # Doğrudan fonksiyon: J2000 Greenwich gece yarısı -> ufkun altında.
    assert sun_altitude(2451544.5, 51.48, 0.0, 280.0) < 0


def test_placidus_yedek_uyarisi():
    k = harita_karti(TROMSO_KIS_OGLE, "kutup", "diger")
    assert k.meta.ev_sistemi == "Porphyry" and k.meta.ev_sistemi_yedek
    assert any("Placidus" in u and "Porphyry" in u for u in k.meta.uyarilar)
    h = kart_html(k)
    assert 'class="warn"' in h and "Porphyry ile" in h
    assert "Porphyry ile" not in kart_html(harita_karti(SENTETIK, "x", "kadin"))


def test_quincunx_tespiti():
    def pp(lon):
        return PlanetPosition(name="X", name_tr="X", longitude=lon, latitude=0, sign="Aries",
                              sign_tr="Koç", degree_in_sign=lon % 30, speed=1, retrograde=False)
    a = find_aspect(pp(0.0), pp(151.0), EXTENDED_NATAL_ORBS, angles=EXTENDED_ASPECT_ANGLES)
    assert a is not None and a.type == "quincunx" and a.orb == pytest.approx(1.0)
    assert find_aspect(pp(0.0), pp(151.0), NATAL_ORBS) is None


def test_genisletilmis_acilar_orb_sinirinda():
    for b in (J2000, SENTETIK):
        ext = extended_chart(b)
        lon = {p.name: p.longitude for p in ext.points}
        for a in ext.aspects:
            assert a.orb <= EXTENDED_NATAL_ORBS[a.type] + 1e-9
            d = angular_distance(lon[a.body1], lon[a.body2])
            assert abs(d - EXTENDED_ASPECT_ANGLES[a.type]) == pytest.approx(a.orb)
            assert "SouthNode" not in (a.body1, a.body2)


# --- harita_karti: hesap ----------------------------------------------------------------------

def test_ev_tablosu_12_satir(kart):
    assert [e.ev for e in kart.evler] == list(range(1, 13))
    asc = next(c for c in kart.cisimler if c.ad == "Ascendant")
    assert kart.evler[0].boylam == pytest.approx(asc.boylam)
    for e in kart.evler:
        assert e.yonetici_ev is None or 1 <= e.yonetici_ev <= 12


def test_kart_acilari_orb_sinirinda(kart):
    for a in kart.acilar:
        assert a.orb <= kart.meta.orblar[a.tur] + 1e-9


def test_derece_yuvarlanir_ve_burc_tasmasi():
    assert derece_metni(27.3) == "27°18′"
    assert derece_metni(27.0 + 18.5 / 60) == "27°19′"            # yarım yukarı
    assert derece_metni(27.0 + 18.49 / 60) == "27°18′"
    # 29°59′40″ Koç -> dakikada 0°00′ Boğa; saniyede hâlâ Koç 29°59′40″
    lon = 29 + 59 / 60 + 40 / 3600
    im, dm, isec, ds = bicim(lon)
    assert (im, dm) == (1, "0°00′") and (isec, ds) == (0, "29°59′40″")
    # 359°59′50″ -> 0°00′ Koç (360 sarması)
    assert bicim(359 + 59 / 60 + 50 / 3600)[:2] == (0, "0°00′")
    # Saniye taşması: 10°59′59.6″ -> 11°00′00″
    assert bicim(10 + 59 / 60 + 59.6 / 3600)[3] == "11°00′00″"


def test_kartta_gosterim_burcu_yuvarlanmis_boylamdan():
    from harita_karti.hesap import cisim_satiri
    lon = 29 + 59 / 60 + 40 / 3600
    pp = PlanetPosition(name="Mars", name_tr="Mars", longitude=lon, latitude=0.0, sign="Aries",
                        sign_tr="Koç", degree_in_sign=lon, speed=0.5, retrograde=False, house=1)
    c = cisim_satiri(pp, 23.44)
    assert c.burc_tr == "Koç" and c.metin_burc_tr == "Boğa" and c.derece_metni == "0°00′"
    assert c.derece_saniye.endswith("29°59′40″")
    k = harita_karti(SENTETIK, "x", "kadin").model_copy(update={"cisimler": [c]})
    assert "Mars Boğa 0°00'" in kart_metin(k)


def test_duragan_esigi():
    assert duragan_mi("Mercury", 0.05) and not duragan_mi("Mercury", 0.5)
    assert duragan_mi("Saturn", -0.005) and not duragan_mi("Saturn", -0.01)
    for n in ("Sun", "Moon", "TrueNode", "Lilith", "Ascendant", "PartOfFortune"):
        assert not duragan_mi(n, 0.0)


def test_html_r_ve_s_yalniz_dogru_cisimde(kart):
    import re as _re
    h = kart_html(kart)
    for c in kart.cisimler:
        if c.ad in ("Ascendant", "Midheaven"):   # eksen okuyla çizilir
            continue
        m = _re.search(rf'<g class="body" data-ad="{c.ad}">(.*?)</g>', h)
        assert m, c.ad
        rs = ("R" if c.retro else "") + ("S" if c.duragan else "")
        has = _re.search(r'class="pr">([RS]+)<', m.group(1))
        assert (has.group(1) if has else "") == rs, c.ad
    lilith = next(c for c in kart.cisimler if c.ad == "Lilith")
    assert not lilith.retro and lilith.hiz > 0     # ortalama apoje hep ileri


def test_onur_tablosu():
    assert dignities("Sun", "Leo") == ["domicile"]
    assert dignities("Sun", "Aquarius") == ["detriment"]
    assert dignities("Sun", "Aries") == ["exaltation"]
    assert dignities("Sun", "Libra") == ["fall"]
    assert dignities("Mars", "Scorpio") == ["domicile"]     # geleneksel eş yönetici
    assert dignities("Mercury", "Pisces") == ["detriment", "fall"]
    assert dignities("Mercury", "Virgo") == ["domicile", "exaltation"]
    assert dignities("Chiron", "Leo") == []
    assert dignities("Sun", "Gemini") == []


def test_onur_listesi_ciktilarda(kart):
    from harita_karti.hesap import cisim_satiri
    lon = 345.0  # Balık 15°
    pp = PlanetPosition(name="Mercury", name_tr="Merkür", longitude=lon, latitude=0.0,
                        sign="Pisces", sign_tr="Balık", degree_in_sign=15.0, speed=1.0,
                        retrograde=False, house=1)
    c = cisim_satiri(pp, 23.44)
    assert c.onur.durumlar == ["detriment", "fall"]
    k = kart.model_copy(update={"cisimler": [c]})
    assert "onur:zarar,düşüş" in kart_metin(k)
    assert "Zarar, Düşüş" in kart_md(k)
    assert "Zarar, Düşüş" in kart_html(kart.model_copy(update={"cisimler": kart.cisimler + [c]}))


def test_deklinasyon_ve_oob():
    assert declination(90.0, 0.0, 23.44) == pytest.approx(23.44)
    assert declination(0.0, 0.0, 23.44) == pytest.approx(0.0, abs=1e-9)


def test_karsilikli_kabul(kart):
    from harita_karti.model import CisimSatiri
    base = kart.cisimler[0].model_dump()
    a = CisimSatiri(**{**base, "ad": "Venus", "burc": "Aries"})
    b = CisimSatiri(**{**base, "ad": "Mars", "burc": "Taurus"})
    assert [(r.cisim1, r.cisim2) for r in karsilikli_kabuller([a, b])] == [("Venus", "Mars")]


def _asp(x, y, tur):
    return AciSatiri(cisim1=x, cisim2=y, tur=tur, tur_tr=tur, tam_aci=0, gercek_aci=0, orb=0)


def test_kaliplar():
    tk = kaliplar([_asp("Sun", "Moon", "opposition"), _asp("Sun", "Mars", "square"),
                   _asp("Moon", "Mars", "square")])
    assert [(k.tur, k.tepe) for k in tk] == [("t_kare", "Mars")]
    bu = kaliplar([_asp("Sun", "Moon", "trine"), _asp("Sun", "Mars", "trine"),
                   _asp("Moon", "Mars", "trine")])
    assert [k.tur for k in bu] == ["buyuk_ucgen"]
    yod = kaliplar([_asp("Sun", "Moon", "sextile"), _asp("Sun", "Mars", "quincunx"),
                    _asp("Moon", "Mars", "quincunx")])
    assert [(k.tur, k.tepe) for k in yod] == [("yod", "Mars")]
    gc = kaliplar([_asp("Sun", "Moon", "opposition"), _asp("Mars", "Venus", "opposition"),
                   _asp("Sun", "Mars", "square"), _asp("Sun", "Venus", "square"),
                   _asp("Moon", "Mars", "square"), _asp("Moon", "Venus", "square")])
    assert sum(k.tur == "buyuk_kare" for k in gc) == 1
    assert sum(k.tur == "t_kare" for k in gc) == 0       # büyük karenin T-kareleri tekrarlanmaz


def test_ay_fazi():
    f = ay_fazi(10.0, 190.0)
    assert f.evre == "Dolunay" and f.aydinlanma == pytest.approx(1.0)
    assert ay_fazi(350.0, 5.0).evre == "Yeni Ay"


def test_harita_sekli():
    assert harita_sekli([0, 10, 20, 30, 40, 50, 60, 70, 80, 90]).startswith("Demet")
    assert harita_sekli([i * 36.0 for i in range(10)]).startswith("Serpinti")


# --- harita_karti: çıktılar -------------------------------------------------------------------

def _dogum_izleri(b: BirthData) -> list[str]:
    return [b.date.isoformat(), b.date.strftime("%d.%m.%Y"), b.tz, "latitude", "place_name"]


def test_kart_jsonda_dogum_yok_varsayilan(kart):
    s = json.dumps(kart.model_dump(mode="json"), ensure_ascii=False)
    assert kart.dogum is None
    for iz in _dogum_izleri(SENTETIK):
        assert iz not in s
    assert "utc" not in s.lower() and "julian" not in s.lower()
    acik = harita_karti(SENTETIK, "test-1", "kadin", dogum_yaz=True)
    assert acik.dogum is not None and acik.dogum.date == SENTETIK.date


def test_html_svg_ve_tablolar(kart):
    h = kart_html(kart)
    assert h.startswith("<!doctype html>") and "<svg" in h and "</svg>" in h
    for cls in ("planets", "houses", "grid", "aspects"):
        assert f'class="stack {cls}"' in h or f'class="{cls}"' in h
    for c in kart.cisimler:
        assert c.ad_tr in h
    assert 'value="kadin" checked' in h
    assert 'data-zoom="in"' in h and 'data-zoom="out"' in h and 'data-zoom="reset"' in h
    assert 'class="info"' in h and "Doğum tarihi" not in h      # doğum verisi yok
    assert "prefers-color-scheme:dark" in h
    for iz in _dogum_izleri(SENTETIK):
        assert iz not in h


def test_md_tum_tablolar_dogum_yok(kart):
    acik = harita_karti(SENTETIK, "test-1", "kadin", dogum_yaz=True)
    md = kart_md(acik)
    assert md.splitlines()[2] == "Cinsiyet: Kadın"
    for c in acik.cisimler:
        assert f"| {c.ad_tr} | {c.metin_burc_tr} | {c.derece_metni} |" in md
    for e in acik.evler:
        assert f"| {e.ev} | {e.metin_burc_tr} | {e.derece_metni} |" in md
    assert md.count(" | ") >= len(acik.acilar)
    assert "## Açılar" in md
    for iz in _dogum_izleri(SENTETIK):
        assert iz not in md


def test_metin_deterministik_ve_sikidir(kart):
    m1 = kart_metin(kart)
    m2 = kart_metin(harita_karti(SENTETIK, "test-1", "kadin"))
    assert m1.encode() == m2.encode()
    lines = m1.splitlines()
    assert lines[1] == "cinsiyet kadın"
    i = lines.index("cisimler")
    assert len(lines[i + 1:i + 1 + len(kart.cisimler)]) == len(kart.cisimler)
    assert lines[lines.index("evler") + 1].count(":") == 12
    j = lines.index("açılar")
    assert lines[j + 1:j + 1 + len(kart.acilar)] and lines[j + 1 + len(kart.acilar)] == "dağılım"
    assert "|" not in m1 and "#" not in m1 and "transit" not in m1
    for iz in _dogum_izleri(SENTETIK):
        assert iz not in m1
    # Transit paneli olan kartta bile sıkı metin aynı kalır.
    t = harita_karti(SENTETIK, "test-1", "kadin", gun=dt.date(2026, 1, 1))
    assert kart_metin(t) == m1


def test_gunluk_metin_transit_ile_tutarli():
    gun = dt.date(2026, 1, 1)
    k = harita_karti(SENTETIK, "t", "erkek", gun=gun, dogum_yaz=True)
    g = gunluk_metin(k, gun, "Europe/Istanbul")
    assert g == gunluk_metin(k, gun, "Europe/Istanbul")
    with pytest.raises(TypeError):
        gunluk_metin(k, gun)   # tz zorunlu
    lines = g.splitlines()
    assert lines[0].startswith("gün 2026-01-01 12:00 Europe/Istanbul")
    asp_lines = lines[lines.index("açılar") + 1:]
    assert len(asp_lines) == len(k.transit.acilar)
    # Doğum verisi olmayan kartta da çalışır (tz açıkça verilir).
    k2 = harita_karti(SENTETIK, "t", "erkek")
    assert gunluk_metin(k2, gun, tz="Europe/Istanbul") == g


def test_transit_paneli_html(kart):
    k = harita_karti(SENTETIK, "t", "diger", gun=dt.date(2026, 1, 1))
    assert k.transit is not None and k.transit.gun == dt.date(2026, 1, 1)
    assert 'id="transit"' in kart_html(k)
    assert 'id="transit"' not in kart_html(kart)


# --- toplu + CLI ------------------------------------------------------------------------------

ROWS = [
    {"karakter_id": "k1", "tarih": "2000-01-01", "saat": "12:00", "tz": "UTC",
     "enlem": "51.48", "boylam": "0", "cinsiyet": "kadin"},
    {"karakter_id": "k2", "tarih": "1990-05-17", "saat": "14:30", "tz": "Europe/Istanbul",
     "enlem": "41.02", "boylam": "40.52", "cinsiyet": "erkek"},
]


def _csv(path, rows):
    keys = list(rows[0])
    path.write_text("\n".join([",".join(keys)] + [",".join(r[k] for k in keys) for r in rows]),
                    encoding="utf-8")


def test_toplu_json_csv_deterministik(tmp_path):
    jin = tmp_path / "liste.json"
    jin.write_text(json.dumps(ROWS), encoding="utf-8")
    cin = tmp_path / "liste.csv"
    _csv(cin, ROWS)
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    toplu_uret(jin, a)
    toplu_uret(jin, b)
    toplu_uret(cin, c)
    names = sorted(p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file())
    assert names == sorted([f"k{i}/kart.{u}" for i in (1, 2) for u in ("json", "html", "md", "txt")]
                           + ["index.html"])
    for n in names:
        assert (a / n).read_bytes() == (b / n).read_bytes() == (c / n).read_bytes()
    idx = (a / "index.html").read_text(encoding="utf-8")
    assert 'href="k1/kart.html"' in idx and 'href="k2/kart.html"' in idx
    assert json.loads((a / "k1/kart.json").read_text(encoding="utf-8"))["dogum"] is None


def test_toplu_ezme_yalniz_uzerine_yaz_ile(tmp_path):
    jin = tmp_path / "liste.json"
    jin.write_text(json.dumps(ROWS), encoding="utf-8")
    out = tmp_path / "o"
    toplu_uret(jin, out)
    with pytest.raises(TopluHata, match="uzerine-yaz"):
        toplu_uret(jin, out)
    assert toplu_uret(jin, out, uzerine_yaz=True)


def test_toplu_ad_ve_yer_sutunu(tmp_path):
    rows = [{**ROWS[0], "ad": "Deniz", "yer": "Greenwich"}]
    jin = tmp_path / "l.json"
    jin.write_text(json.dumps(rows), encoding="utf-8")
    toplu_uret(jin, tmp_path / "o", dogum_yaz=True)
    data = json.loads((tmp_path / "o/k1/kart.json").read_text(encoding="utf-8"))
    assert data["ad"] == "Deniz" and data["dogum"]["place_name"] == "Greenwich"
    h = (tmp_path / "o/k1/kart.html").read_text(encoding="utf-8")
    assert "Doğum haritası — Deniz" in h and "Greenwich" in h and "01.01.2000" in h
    assert "ad Deniz" in (tmp_path / "o/k1/kart.txt").read_text(encoding="utf-8")
    assert "Doğum haritası — Deniz" in (tmp_path / "o/index.html").read_text(encoding="utf-8") \
        or ">Deniz<" in (tmp_path / "o/index.html").read_text(encoding="utf-8")


def test_saat_24_reddedilir(tmp_path):
    from harita.__main__ import main as harita_cli
    from harita.__main__ import parse_time
    with pytest.raises(ValueError, match="24:00"):
        parse_time("24:00")
    assert parse_time("23:59") == dt.time(23, 59)
    with pytest.raises(SystemExit):
        harita_cli(["natal", "--tarih", "2000-01-01", "--saat", "24:00", "--tz", "UTC",
                    "--enlem", "0", "--boylam", "0"])
    with pytest.raises(SystemExit):
        cli(["uret", "--tarih", "2000-01-01", "--saat", "24:00", "--tz", "UTC", "--enlem", "0",
             "--boylam", "0", "--cinsiyet", "kadin", "--cikti-klasoru", str(tmp_path)])
    jin = tmp_path / "l.json"
    jin.write_text(json.dumps([{**ROWS[0], "saat": "24:00"}]), encoding="utf-8")
    with pytest.raises(TopluHata, match="24:00"):
        toplu_uret(jin, tmp_path / "o")


def test_toplu_hatalar(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps([ROWS[0], ROWS[0]]), encoding="utf-8")
    with pytest.raises(TopluHata):
        girdi_oku(p)
    p.write_text(json.dumps([{k: v for k, v in ROWS[0].items() if k != "tz"}]), encoding="utf-8")
    with pytest.raises(TopluHata, match="tz"):
        girdi_oku(p)


def test_farkli_dakika_farkli_kart():
    a = harita_karti(SENTETIK, "x", "kadin")
    b = harita_karti(SENTETIK.model_copy(update={"time": dt.time(14, 31)}), "x", "kadin")
    assert kart_metin(a) != kart_metin(b)


def test_cli_uret_klasor(tmp_path, capsys):
    rc = cli(["uret", "--tarih", "2000-01-01", "--saat", "12:00", "--tz", "UTC",
              "--enlem", "51.48", "--boylam", "0", "--cinsiyet", "diger", "--karakter-id", "c1",
              "--cikti-klasoru", str(tmp_path), "--gun", "2026-01-01"])
    assert rc == 0
    d = tmp_path / "c1"
    assert sorted(p.name for p in d.iterdir()) == ["kart.html", "kart.json", "kart.md", "kart.txt"]
    data = json.loads((d / "kart.json").read_text(encoding="utf-8"))
    assert data["dogum"] is None and data["transit"]["gun"] == "2026-01-01"
    assert not re.search(r"2000-01-01", (d / "kart.txt").read_text(encoding="utf-8"))
    args = ["uret", "--tarih", "2000-01-01", "--saat", "12:00", "--tz", "UTC", "--enlem", "51.48",
            "--boylam", "0", "--cinsiyet", "diger", "--karakter-id", "c1",
            "--cikti-klasoru", str(tmp_path)]
    assert cli(args) == 2                                  # var olan kart: hata
    assert "uzerine-yaz" in capsys.readouterr().err
    assert cli(args + ["--uzerine-yaz", "--ad", "Umut"]) == 0
    assert json.loads((d / "kart.json").read_text(encoding="utf-8"))["ad"] == "Umut"


def test_cli_cikti_yoksa_hata():
    with pytest.raises(SystemExit):
        cli(["uret", "--tarih", "2000-01-01", "--saat", "12:00", "--tz", "UTC", "--enlem", "0",
             "--boylam", "0", "--cinsiyet", "kadin"])


def test_index_html_bos():
    assert "Harita kartları (0)" in index_html([])


# --- son düzeltme turu ------------------------------------------------------------------------

def test_turetilmis_noktali_acilarda_faz_yok(kart):
    fazsiz = {"Ascendant", "Midheaven", "Vertex", "PartOfFortune"}
    ilgili = [a for a in kart.acilar if {a.cisim1, a.cisim2} & fazsiz]
    assert ilgili
    assert all(a.faz is None for a in ilgili)
    assert any(a.faz for a in kart.acilar if not {a.cisim1, a.cisim2} & fazsiz)


def test_saat_T24_ve_bosluk():
    from harita.__main__ import parse_time
    for v in ("T24:00", " 24:00", "t24:00:00"):
        with pytest.raises(ValueError, match="24:00"):
            parse_time(v)
    assert parse_time("T12:30") == dt.time(12, 30)


@pytest.mark.parametrize("alan", ["ad", "karakter_id"])
@pytest.mark.parametrize("deger", ["a\nb", "a\rb", "a\x00b", "a\tb", "a\x85b"])
def test_ad_kimlik_kontrol_karakteri_reddedilir(alan, deger, kart):
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        type(kart).model_validate({**kart.model_dump(), alan: deger})


def test_csv_cok_satirli_ad_reddedilir(tmp_path):
    from pydantic import ValidationError
    keys = list(ROWS[0]) + ["ad"]
    cin = tmp_path / "l.csv"
    vals = [ROWS[0][k] for k in ROWS[0]] + ['"Şi\nray"']
    cin.write_text(",".join(keys) + "\n" + ",".join(vals) + "\n", encoding="utf-8")
    assert girdi_oku(cin)[0]["ad"] == "Şi\nray"
    with pytest.raises(ValidationError):
        toplu_uret(cin, tmp_path / "o")
    assert not (tmp_path / "o").exists()


XSS = ['<script>alert(1)</script>', '<img src=x onerror=alert(1)>', '"><svg onload=alert(1)>']


@pytest.mark.parametrize("yuk", XSS)
def test_xss_kacislari(yuk, tmp_path):
    b = SENTETIK.model_copy(update={"place_name": yuk})
    k = harita_karti(b, "id" + yuk, "kadin", ad=yuk, dogum_yaz=True)
    for h in (kart_html(k), index_html([("x/kart.html", k)])):
        assert yuk not in h
        assert "<script>alert" not in h and "<img src=x" not in h and "<svg onload" not in h
    # toplu: klasör adı güvenli
    jin = tmp_path / "l.json"
    jin.write_text(json.dumps([{**ROWS[0], "karakter_id": "k" + yuk, "ad": yuk, "yer": yuk}]),
                   encoding="utf-8")
    toplu_uret(jin, tmp_path / "o", dogum_yaz=True)
    for f in (tmp_path / "o").rglob("*.html"):
        t = f.read_text(encoding="utf-8")
        assert yuk not in t and "<script>alert" not in t


def test_cift_yoneticili_ev_iki_ev_bilgisi(kart):
    cift = [e for e in kart.evler if e.gelenek_yonetici]
    assert cift
    by = {c.ad: c.ev for c in kart.cisimler}
    for e in cift:
        assert e.gelenek_yonetici_ev == by[e.gelenek_yonetici]
    md, txt, h = kart_md(kart), kart_metin(kart), kart_html(kart)
    e = cift[0]
    assert f"{e.yonetici_tr}/{e.gelenek_yonetici_tr}" in md
    assert f"/{e.gelenek_yonetici_tr}@ev{e.gelenek_yonetici_ev}" in txt
    assert f"{e.yonetici_ev}. ev / {e.gelenek_yonetici_ev}. ev" in h


def test_html_tekrarsiz_ad_turkce_orb_ve_lejant(kart):
    h = kart_html(kart)
    for tekrar in ("MC MC", "AC Yükselen", "Vx Vertex"):
        assert tekrar not in h
    assert "kavuşum 8°" in h and "görmeyen 3°" in h and "conjunction" not in h.split("<svg")[0]
    for t in ("0° Kavuşum", "60° Sekstil", "90° Kare", "120° Üçgen", "150° Görmeyen",
              "180° Karşıt"):
        assert t in h
    assert 'data-label="Orb"' in h and 'class="stack' in h
    assert "@media (max-width:640px)" in h


def test_bilgi_kutusu_utc_farki():
    k = harita_karti(SENTETIK, "x", "kadin", dogum_yaz=True)
    assert "Europe/Istanbul (UTC+03:00)" in kart_html(k)   # 1990 Mayıs: yaz saati
    j = harita_karti(J2000, "x", "kadin", dogum_yaz=True)
    assert "UTC (UTC+00:00)" in kart_html(j)
    assert "UTC+" not in kart_html(harita_karti(SENTETIK, "x", "kadin"))


def test_mobil_tablolar_satir_gizlemez():
    import re as _re

    from harita_karti.gorsel import CSS
    k = harita_karti(SENTETIK, "x", "kadin", gun=dt.date(2026, 1, 1))
    h = kart_html(k)

    def govde(cls):
        m = _re.search(rf'<table class="stack {cls}">.*?<tbody>(.*?)</tbody>', h, _re.S)
        assert m, cls
        return m.group(1).count("<tr>")

    assert govde("planets") == len(k.cisimler)
    assert govde("houses") == 12
    assert govde("aspects") == len(k.acilar)            # açılar da etiketli kart düzeninde
    assert govde("transit-aspects") == len(k.transit.acilar)
    # Transit konumları tablosu (sınıfsız stack tablo): 11 satır
    tr = _re.search(r'Transit konumları</h3><div class="tw"><table class="stack ">.*?<tbody>(.*?)'
                    r'</tbody>', h, _re.S)
    assert tr and tr.group(1).count("<tr>") == len(k.transit.cisimler) == 11
    # Mobil CSS satır gizleyen kural içermez.
    mobil = CSS[CSS.index("@media (max-width:640px)"):]
    mobil = mobil[:mobil.index("\n}") + 2]
    for yasak in ("nth-child", "max-height", "overflow:hidden", "display:none}"):
        if yasak == "display:none}":
            assert mobil.count("display:none") == 1 and "thead{display:none}" in mobil
        else:
            assert yasak not in mobil
    # Kaydırma ipucu varsayılan gizli; yalnız JS taşma ölçünce açılır.
    assert '<p class="hint">' in h and ".hint.on{display:block}" in CSS
