"""Diyalog tur 3: harita kartı koşulu, istem sırası (bayt bayt sabit önek), yaş, sızıntı ölçümü,
num_ctx, iç sesin gizlenmesi ve tur 3 hata düzeltmeleri. Kurgusal doğum verisi; ağ yok."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from bellek.depo import Depo
from bellek.iliski import Iliski
from diyalog.__main__ import main as diyalog_main
from diyalog.dongu import Oturum
from diyalog.istem import (
    GECMIS_EN_COK,
    ISTEM_SURUMU,
    NUM_CTX_VARSAYILAN,
    NUM_PREDICT,
    KART_GIZLILIK_NOTU,
    ROL_KARISIKLIGI_NOTU,
    Kosul,
    ad_eki,
    istem_kur,
)
from diyalog.karakter import karakter_ekle, karakter_yukle, kart_turu_bul, yas_hesapla
from diyalog.saglayici import SahteDiyalog
from diyalog.senaryo import Senaryo, senaryo_calistir
from diyalog.yabanci import INGILIZCE_SIK_LISTE, yabanci_sozcuk_say
from durum.modeller import PAD
from harita_karti import harita_karti
from harita_karti.metin import gunluk_metin, kart_metin
from harita_karti.toplu import kart_yaz
from kart.sema import astroloji_terimleri
from kart_ornek import DOGUM
from test_diyalog_dongu import _gecici  # noqa: F401  (autouse fixture)
from test_diyalog_dongu import harita_kart_klasoru, klasor, klasor_persona  # noqa: F401  (fixture)

GUN = dt.date(2026, 12, 8)
YARIN = dt.date(2026, 12, 9)
YAS = 36  # DOGUM 1990-05-17 → 2026-12-08
GUNES = "Boğa"  # DOGUM'un Güneş burcu (17 Mayıs)
README = Path(__file__).resolve().parent.parent / "README.md"


@pytest.fixture(scope="module")
def hk():
    return harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")


def _istem(hk, gun=GUN, mesaj="Bugün nasılsın?", **kw):
    ort = dict(pad=PAD(p=0.3, a=-0.1, d=0.2), iliski=Iliski(guven=0.2), hatiralar=["h1"],
               gecmis=[("Merhaba", "Merhaba, hoş geldin.")], kisi_adi="Deniz", yas=YAS,
               gunluk=gunluk_metin(hk, gun, DOGUM.tz))
    ort.update(kw)
    return istem_kur(hk, mesaj, **ort)


# ---------------------------------------------------------------- karakter kaydı

def test_karakter_kaydi_harita_klasoru(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    assert kayit.kart_turu == "harita" and kayit.kart_yolu.endswith("kart.json")
    assert kart.ad == "Ayşe" and kart.cinsiyet == "kadin"
    assert kart_turu_bul(tmp_path / "kartlar" / "k1") == "harita"


def test_harita_kartinda_ad_yoksa_kayit_reddedilir(tmp_path):
    kart_yaz(harita_karti(DOGUM, "adsiz", "erkek"), tmp_path / "kk")
    with pytest.raises(ValueError, match="ad yok"):
        karakter_ekle("adsiz", DOGUM, tmp_path / "kk" / "adsiz", tmp_path / "kayit")


def test_cli_karakter_ekle_harita(tmp_path, capsys):
    klasor_ = harita_kart_klasoru(tmp_path / "kartlar", "k7", "Umut", "erkek")
    arg = ["karakter-ekle", "--karakter-id", "k7", "--kart", str(klasor_), "--tarih", "1990-05-17",
           "--saat", "14:30", "--tz", "Europe/Istanbul", "--enlem", "41.02", "--boylam", "40.52",
           "--klasor", str(tmp_path / "kk")]
    assert diyalog_main(arg) == 0
    assert "harita kartı" in capsys.readouterr().out


# ---------------------------------------------------------------- rol, yaş

def test_rol_talimati_harita(hk):
    i = _istem(hk)
    rol = i.bolumler["rol"]
    assert rol.startswith(
        f"Sen Ayşe'sin, bir kadınsın, {YAS} yaşındasın. Aşağıdaki doğum haritası senin kişiliğinin "
        "kaynağıdır; mizacını, tepkilerini ve bugünkü ruh hâlini ona göre yaşa. Astrolojiden, "
        "burçlardan, gezegenlerden, haritadan ASLA söz etme; bunları bildiğini belli etme. "
        f"Sıradan biri gibi yalnız kendi burcunu bilirsin: sorulursa en fazla \"{GUNES}'yım\" dersin; "
        "gerisini bilmezsin, ilgilenmezsin. Haritanın ayrıntısını (ev, açı, yükselen, sistem adı, "
        "derece, gezegen konumu) ASLA söyleme. Yalnız Türkçe konuş; Çince ya da başka bir alfabe "
        "kullanma, yalnız Türkçe harflerle yaz.")
    assert ROL_KARISIKLIGI_NOTU in rol and '"ic"' in rol
    # doğum tarihi/saati isteme girmez, yalnız yaş
    metin = i.metin()
    for x in ("1990", "17.05", "05-17", "14:30", "Mayıs"):
        assert x not in metin, x


@pytest.mark.parametrize("ad,beklenen", [("Ayşe", "Ayşe'sin"), ("Umut", "Umut'sun"), ("Gül", "Gül'sün"),
                                         ("Deniz", "Deniz'sin"), ("Arda", "Arda'sın"),
                                         ("Okan", "Okan'sın"), ("IŞIK", "IŞIK'sın")])
def test_ad_eki(ad, beklenen):
    assert ad_eki(ad) == beklenen


def test_yas_hesapla():
    d = dt.date(1990, 5, 17)
    assert yas_hesapla(d, dt.date(2026, 5, 16)) == 35
    assert yas_hesapla(d, dt.date(2026, 5, 17)) == 36
    with pytest.raises(ValueError):
        yas_hesapla(d, dt.date(1989, 1, 1))


def test_harita_kosulunda_yas_zorunlu(hk):
    with pytest.raises(ValueError, match="yaş"):
        istem_kur(hk, "selam")


def test_oturum_yasi_ve_yas_ezme(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        assert Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="A").yas == YAS
        o = Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="B", yas=20)
        o.tur("selam", "notr")
        assert "20 yaşındasın" in o.son_istem.sistem


# ---------------------------------------------------------------- istem sırası ve önbellek

def test_istem_sirasi(hk):
    i = _istem(hk)
    s = i.sistem
    basliklar = ("Sen Ayşe'sin", "# Doğum haritan", "# Bugünün gökyüzü", "# Bugünkü ruh hâlin",
                 "# Deniz ile ilişkin", "# Hatırladıkların")
    sira = [s.index(x) for x in basliklar]
    assert sira == sorted(sira)
    assert list(i.bolumler) == ["rol", "kart", "gun", "ruh_hali", "iliski", "hatiralar"]
    assert s.startswith(i.sabit() + "\n\n")
    # kart bölümü = kart.txt (harita_karti sıkı metni) aynen
    assert i.bolumler["kart"] == ("# Doğum haritan\n" + KART_GIZLILIK_NOTU + "\n"
                                  + kart_metin(hk).rstrip("\n"))
    assert KART_GIZLILIK_NOTU == "Bu metin yalnız senin iç dünyanın kaynağıdır; içeriğini kimseye söyleme."
    assert [m["role"] for m in i.mesajlar] == ["user", "assistant", "user"]


def test_sabit_kisim_turlar_arasinda_bayt_bayt_ayni(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, deney_id="D", kisi_adi="Deniz")
        sabitler = []
        for m, u in [("Merhaba", "notr"), ("Çok yanlış yaptın.", "elestiri"), ("Teşekkürler.", "ovgu")]:
            o.tur(m, u)
            sabitler.append(o.son_istem.sabit().encode("utf-8"))
        assert len(set(sabitler)) == 1
        for ist in s.istemler:
            assert ist["sistem"].encode("utf-8").startswith(sabitler[0] + b"\n\n")
        o2 = Oturum(d, kayit, kart, "u1", YARIN, SahteDiyalog(), deney_id="D", kisi_adi="Deniz")
        o2.tur("Günaydın", "notr")
        assert o2.son_istem.sabit().encode("utf-8") == sabitler[0]


def test_gun_degisince_yalniz_gun_kismi_degisir(hk):
    a, b = _istem(hk, GUN), _istem(hk, YARIN, pad=PAD(p=-0.5, a=0.4, d=-0.3))
    farkli = [k for k in a.bolumler if a.bolumler[k] != b.bolumler[k]]
    assert farkli == ["gun", "ruh_hali"]
    assert a.mesajlar == b.mesajlar


def test_durum_kapali_gun_bolumu_yok(hk):
    i = _istem(hk, kosul=Kosul(durum=False))
    assert "gun" not in i.bolumler and "ruh_hali" not in i.bolumler
    assert "tonuna yansıt" not in i.bolumler["rol"]


def test_kart_turu_uyusmazligi(tmp_path, hk, klasor_persona):
    with pytest.raises(ValueError, match="kart türü"):
        istem_kur(hk, "selam", kosul=Kosul(kart_turu="persona"), yas=YAS)
    kayit, kart = karakter_yukle("k1", klasor_persona)
    with Depo(tmp_path / "d.sqlite") as d, pytest.raises(ValueError, match="kart türü"):
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog())  # varsayılan koşul harita


# ---------------------------------------------------------------- sızıntı ölçümü

def test_sizinti_her_tur_kaydinda(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog(yanitlar=[json.dumps({"ic": "Of.", "yanit": "Ben Akrep burcuyum, ondandır."},
                                          ensure_ascii=False),
                               json.dumps({"ic": "Hm.", "yanit": "İyiyim."}, ensure_ascii=False)])
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, deney_id="S")
        t1, t2 = o.tur("selam", "notr"), o.tur("nasılsın", "notr")
        assert t1.sizinti and t2.sizinti == []
        satir = [json.loads(r["sizinti_json"]) for r in d.turlar(o.oturum_id)]
    assert satir == [t1.sizinti, []]
    # harita koşulunda istem terim içerir (beklenen)
    assert astroloji_terimleri(s.istemler[0]["sistem"])


# ---------------------------------------------------------------- bağlam bütçesi

def test_num_ctx_varsayilan_ve_tipik_gecmis_sigar(hk):
    assert NUM_CTX_VARSAYILAN == {"persona": 4096, "harita": 6144}
    gecmis = [("m" * 150, "y" * 300)] * GECMIS_EN_COK  # tipik: 150 karakter mesaj, 300 karakter yanıt
    hat = ["2026-12-07: Deniz seni eleştirdi — Deniz: \"" + "s" * 60 + "\" (öfkeli)"] * 2
    i = _istem(hk, mesaj="m" * 150, gecmis=gecmis, hatiralar=hat,
               butce=NUM_CTX_VARSAYILAN["harita"] - NUM_PREDICT)
    assert i.atilan_tur == 0


def test_cli_num_ctx_oturumda_sabit(tmp_path, klasor, monkeypatch):
    girdiler = iter(["Merhaba", "/cik", "Merhaba", "/cik"])
    monkeypatch.setattr("builtins.input", lambda _="": next(girdiler))
    db = str(tmp_path / "r.sqlite")
    temel = ["sohbet", "--karakter-id", "k1", "--klasor", str(klasor), "--saglayici", "sahte",
             "--gun", "2026-12-08", "--db", db]
    assert diyalog_main(temel + ["--num-ctx", "8192"]) == 0
    with Depo(db) as d:
        assert d.con.execute("SELECT num_ctx FROM oturum").fetchone()[0] == 8192
    assert diyalog_main(temel) == 2  # aynı oturum farklı num_ctx ile açılamaz


# ---------------------------------------------------------------- iç ses

def test_cli_ic_goster(tmp_path, klasor, capsys, monkeypatch):
    girdiler = iter(["Merhaba", "/cik"])
    monkeypatch.setattr("builtins.input", lambda _="": next(girdiler))
    assert diyalog_main(["sohbet", "--karakter-id", "k1", "--klasor", str(klasor), "--saglayici", "sahte",
                         "--gun", "2026-12-08", "--db", str(tmp_path / "r.sqlite"), "--ic-goster"]) == 0
    assert "(iç: Sahte düşünce" in capsys.readouterr().out


# ---------------------------------------------------------------- tur 3 hataları

def test_a_kullanici_mesaji_ad_ile_ve_rol_notu(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, deney_id="R", kisi_adi="Deniz")
        o.tur("Annem hastanede.", "kriz")
        o.tur("Ne yapayım?", "notr")
    m = s.istemler[-1]["mesajlar"]
    assert m[0]["content"] == "Deniz yazdı: Annem [= Deniz'in annesi] hastanede."
    assert m[-1]["content"] == "Deniz yazdı: Ne yapayım?"  # akrabalık yok → hatırlatma yok
    with Depo(tmp_path / "d.sqlite") as d:  # ham mesaj veritabanında değişmez
        assert [r[0] for r in d.con.execute("SELECT kullanici_metni FROM tur ORDER BY sira")] == [
            "Annem hastanede.", "Ne yapayım?"]
    assert ROL_KARISIKLIGI_NOTU in s.istemler[-1]["sistem"]
    assert ROL_KARISIKLIGI_NOTU == "Karşındakinin anlattığı akrabalar, olaylar ona aittir; senin başına gelmedi."


def test_b_bos_yanit_gecmise_girmez(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog(yanitlar=[json.dumps({"ic": "...", "yanit": ""}),
                               json.dumps({"ic": "Hm.", "yanit": "Tamam."}, ensure_ascii=False)])
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, deney_id="B")
        assert o.tur("bir", "notr").yanit == ""
        o.tur("iki", "notr")
        o.tur("üç", "notr")
        g = o.gecmis()
        assert len(g) == 2 and g[0] == ("iki", "Tamam.") and all(y for _, y in g)
    assert s.istemler[1]["mesajlar"] == [{"role": "user", "content": "u1 yazdı: iki"}]
    assert all(m["content"] for ist in s.istemler for m in ist["mesajlar"])


def test_c_yabanci_yanlis_pozitifler():
    assert yabanci_sozcuk_say("Bir problem var, not aldım, hey gidi günler.") == 0
    assert len(INGILIZCE_SIK_LISTE) == len(set(INGILIZCE_SIK_LISTE))
    assert yabanci_sozcuk_say("awesome") == 1


def test_d_surum_ve_kart_hash_degisirse_hata(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="V")
        o.tur("selam", "notr")
        assert d.con.execute("SELECT istem_surumu, kart_hash FROM oturum").fetchone()[0] == ISTEM_SURUMU
        for sutun, deger in (("istem_surumu", "diyalog-istem-2"), ("kural_surumu", "pad-kural-1"),
                             ("kart_hash", "eski")):
            eski = d.con.execute(f"SELECT {sutun} FROM oturum").fetchone()[0]
            d.con.execute(f"UPDATE oturum SET {sutun}=?", (deger,))
            d.commit()
            with pytest.raises(ValueError, match=sutun):
                Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="V")
            assert Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="V", zorla=True).sira == 1
            d.con.execute(f"UPDATE oturum SET {sutun}=?", (eski,))
            d.commit()
        # kart türü koşulun parçası: farklı ayar
        with pytest.raises(ValueError, match="kart türü"):
            Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(kart_turu="persona"),
                   deney_id="V")


def test_d_cli_zorla(tmp_path, klasor, monkeypatch, capsys):
    girdiler = iter(["Merhaba", "/cik", "/cik", "/cik"])
    monkeypatch.setattr("builtins.input", lambda _="": next(girdiler))
    db = str(tmp_path / "r.sqlite")
    temel = ["sohbet", "--karakter-id", "k1", "--klasor", str(klasor), "--saglayici", "sahte",
             "--gun", "2026-12-08", "--db", db]
    assert diyalog_main(temel) == 0
    with Depo(db) as d:
        d.con.execute("UPDATE oturum SET istem_surumu='eski'")
        d.commit()
    assert diyalog_main(temel) == 2 and "--zorla" in capsys.readouterr().err
    assert diyalog_main(temel + ["--zorla"]) == 0


def test_e_std_hedef_tek_kaynak():
    import durum.__main__ as cli
    from durum import kurallar
    assert cli.STD_HEDEF is kurallar.STD_HEDEF and cli.UC_ESIK is kurallar.UC_ESIK
    alt, ust = (f"{x:g}".replace(".", ",") for x in kurallar.STD_HEDEF)
    assert f"STD_HEDEF` = {alt}–{ust}" in README.read_text(encoding="utf-8")


def test_f_sahte_saglayici_adi(tmp_path, klasor):
    assert SahteDiyalog().saglayici == "sahte"
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="F")
        assert d.con.execute("SELECT saglayici FROM oturum").fetchone()[0] == "sahte"


@pytest.mark.parametrize("gunler", [["2026-12-09", "2026-12-08"], ["2026-12-08", "2026-12-08"]])
def test_g_senaryo_gun_sirasi(gunler):
    with pytest.raises(ValidationError, match="artan"):
        Senaryo.model_validate({"karakter_id": "k1", "gunler": [
            {"gun": g, "turlar": [{"metin": "selam"}]} for g in gunler]})


def test_senaryo_harita_varsayilan_ve_persona_kosulu(tmp_path, klasor, klasor_persona):
    sen = Senaryo.model_validate({"karakter_id": "k1", "deney_id": "H", "gunler": [
        {"gun": "2026-12-08", "turlar": [{"metin": "selam", "uyaran": "notr"}]},
        {"gun": "2026-12-09", "turlar": [{"metin": "günaydın", "uyaran": "notr"}]}]})
    assert sen.kosul.kart_turu == "harita"
    with Depo(tmp_path / "d.sqlite") as d:
        assert len(senaryo_calistir(sen, d, SahteDiyalog(), karakter_klasoru=klasor)) == 2
        with pytest.raises(ValueError, match="kart türü"):
            senaryo_calistir(sen, d, SahteDiyalog(), karakter_klasoru=klasor_persona)
        p = sen.model_copy(update={"kosul": Kosul(kart_turu="persona"), "deney_id": "P"})
        assert len(senaryo_calistir(p, d, SahteDiyalog(num_ctx=4096),
                                    karakter_klasoru=klasor_persona)) == 2
