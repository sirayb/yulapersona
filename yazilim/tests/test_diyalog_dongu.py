"""diyalog döngüsü: bayt düzeyinde tekrar üretilebilirlik, olay/ilişki akışı, devam, senaryo, CLI,
Ollama yolunun ölçere amac=diyalog yazması. Sahte sağlayıcı / sahte urlopen; ağ yok."""

from __future__ import annotations

import datetime as dt
import io
import json
import sqlite3
import urllib.request

import pytest

from bellek.depo import Depo
from diyalog.__main__ import main as diyalog_main
from diyalog.dongu import Oturum, tur_seed
from diyalog.istem import Kosul
from diyalog.karakter import karakter_ekle, karakter_yukle
from diyalog.saglayici import OllamaDiyalog, SahteDiyalog
from diyalog.senaryo import Senaryo, senaryo_calistir
from kart.sema import astroloji_terimleri
from harita_karti import harita_karti
from harita_karti.toplu import kart_yaz
from kart_ornek import DOGUM, ornek_girdi, ornek_kart_verisi
from olcer.defter import satirlar

PERSONA = Kosul(kart_turu="persona")

GUN = dt.date(2026, 12, 8)
TURLAR = [
    ("Merhaba, bugün nasılsın?", "notr"),
    ("Dün verdiğin ilaç yanlıştı, çok dikkatsizdin.", "elestiri"),
    ("Neyse.", "gormezden_gelinme"),
    ("Çok iyi bir eczacısın, teşekkür ederim.", "ovgu"),
    ("Annem hastaneye kaldırıldı, ne yapacağımı bilmiyorum.", "kriz"),
    ("İlaç konusunu tekrar konuşalım mı?", "notr"),
]


@pytest.fixture(autouse=True)
def _gecici(tmp_path, monkeypatch):
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "olcer.sqlite"))
    monkeypatch.setenv("DIYALOG_DB", str(tmp_path / "varsayilan.sqlite"))
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))


def harita_kart_klasoru(kok, karakter_id="k1", ad="Ayşe", cinsiyet="kadin"):
    """Kurgusal doğumdan (DOGUM) harita kartı: kok/<id>/kart.{json,html,md,txt}."""
    kart_yaz(harita_karti(DOGUM, karakter_id, cinsiyet, ad=ad), kok)
    return kok / karakter_id


@pytest.fixture
def klasor(tmp_path):
    """Varsayılan koşul: harita kartı (klasör verilerek kaydedilir)."""
    k = tmp_path / "karakterler"
    karakter_ekle("k1", DOGUM, harita_kart_klasoru(tmp_path / "kartlar"), k)
    return k


@pytest.fixture
def klasor_persona(tmp_path):
    kart = tmp_path / "kart.json"
    kart.write_text(json.dumps({"basarili": True, "kart": ornek_kart_verisi(ornek_girdi()), "meta": {}},
                               ensure_ascii=False), encoding="utf-8")
    k = tmp_path / "karakterler_p"
    karakter_ekle("k1", DOGUM, kart, k)
    return k


def _senaryo(**kw) -> Senaryo:
    return Senaryo.model_validate({
        "karakter_id": "k1", "kisi_id": "u1", "kisi_adi": "Deniz", "deney_id": "D1",
        "gunler": [{"gun": "2026-12-08", "turlar": [{"metin": m, "uyaran": u} for m, u in TURLAR]},
                   {"gun": "2026-12-09", "turlar": [{"metin": "Günaydın, ilaç konusu aklımda.",
                                                     "uyaran": "notr"}]}],
        **kw})


def _dokum(yol) -> str:
    con = sqlite3.connect(yol)
    try:
        return "\n".join(con.iterdump())
    finally:
        con.close()


# ---------------------------------------------------------------- kabul 1: bayt düzeyinde aynı kayıt

def test_ayni_girdi_seed_sahte_ayni_kayit(tmp_path, klasor):
    for ad in ("a", "b"):
        with Depo(tmp_path / f"{ad}.sqlite") as d:
            senaryo_calistir(_senaryo(), d, SahteDiyalog(), karakter_klasoru=klasor)
    a, b = _dokum(tmp_path / "a.sqlite"), _dokum(tmp_path / "b.sqlite")
    assert a == b and "INSERT INTO \"tur\"" in a
    assert (tmp_path / "a.sqlite").read_bytes() == (tmp_path / "b.sqlite").read_bytes()


def test_seed_deterministik_ve_istemde():
    assert tur_seed("D1", "k1", GUN, 1) == tur_seed("D1", "k1", GUN, 1)
    assert tur_seed("D1", "k1", GUN, 1) != tur_seed("D1", "k1", GUN, 2)
    assert 0 <= tur_seed("x", "y", GUN, 3) < 2 ** 31


# ---------------------------------------------------------------- tur akışı

def test_tur_akisi_olay_iliski_kayit(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, deney_id="D1", kisi_adi="Deniz")
        p0, g0 = o.anlik.p, o.iliski.guven
        t1 = o.tur(*TURLAR[0])
        assert t1.olay_id is None and t1.pad == o.gunluk.pad  # nötr, Δ=0 → olay yok
        t2 = o.tur(*TURLAR[1])
        assert t2.pad.p < p0 and o.iliski.guven < g0 and t2.olay_id is not None
        for m, u in TURLAR[2:]:
            t = o.tur(m, u)
        # son tur (6): 2. turdaki eleştiri olayı (6 − 2 > 3) "ilaç" ilgisiyle geri çağrılır
        assert t2.olay_id in t.geri_cagrilan
        assert "(eleştiri, sana yönelik)" in s.istemler[-1]["sistem"]
        # harita koşulu: istem haritayı içerir (terim beklenen); seed istemde aynı
        for ist in s.istemler:
            assert astroloji_terimleri(ist["sistem"]) != []
        assert s.istemler[0]["seed"] == tur_seed("D1", "k1", GUN, 1)
        satir = d.turlar(o.oturum_id)
        assert [r["sira"] for r in satir] == list(range(1, 7))
        assert json.loads(satir[-1]["sizinti_json"]) == []
        gecmis = d.con.execute("SELECT neden FROM iliski_gecmis ORDER BY id").fetchall()
        assert [r[0] for r in gecmis] == [f"uyaran:{u}" for _, u in TURLAR]


def test_persona_kosulu_istemde_astroloji_terimi_yok(tmp_path, klasor_persona):
    kayit, kart = karakter_yukle("k1", klasor_persona)
    assert kayit.kart_turu == "persona"
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, kosul=PERSONA, deney_id="D1", kisi_adi="Deniz")
        for m, u in TURLAR:
            o.tur(m, u)
    for ist in s.istemler:
        metin = ist["sistem"] + " ".join(m["content"] for m in ist["mesajlar"])
        assert astroloji_terimleri(metin) == []
        assert "# Doğum haritan" not in ist["sistem"] and "# Kim olduğun" in ist["sistem"]


def test_bellek_kapali_geri_cagirma_yok(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, kosul=Kosul(bellek=False, ic_ses=False), deney_id="D1")
        for m, u in TURLAR:
            t = o.tur(m, u)
        assert t.geri_cagrilan == [] and t.ic_ses is None
        assert "Hatırladıkların" not in s.istemler[-1]["sistem"]


def test_devam_kaldigi_yerden(tmp_path, klasor):
    yol = tmp_path / "d.sqlite"
    sen = _senaryo()
    kesik = sen.model_copy(deep=True)
    kesik.gunler = [sen.gunler[0].model_copy(update={"turlar": sen.gunler[0].turlar[:3]})]
    with Depo(yol) as d:
        assert len(senaryo_calistir(kesik, d, SahteDiyalog(), karakter_klasoru=klasor)) == 3
    with Depo(yol) as d:
        assert len(senaryo_calistir(sen, d, SahteDiyalog(), karakter_klasoru=klasor)) == 4
    with Depo(tmp_path / "tam.sqlite") as d:
        senaryo_calistir(sen, d, SahteDiyalog(), karakter_klasoru=klasor)
    # yarıda kesilip devam eden koşu, kesintisiz koşuyla aynı kaydı üretir
    assert _dokum(yol) == _dokum(tmp_path / "tam.sqlite")


def test_devam_farkli_ayar_ve_metin_reddedilir(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), deney_id="D1").tur("selam", "notr")
        with pytest.raises(ValueError, match="farklı ayar"):
            Oturum(d, kayit, kart, "u1", GUN, SahteDiyalog(), kosul=Kosul(ic_ses=False), deney_id="D1")
        sen = _senaryo()
        with pytest.raises(ValueError, match="uyuşmuyor"):
            senaryo_calistir(sen, d, SahteDiyalog(), karakter_klasoru=klasor)


def test_gun_degisince_iliski_sonumu(tmp_path, klasor):
    with Depo(tmp_path / "d.sqlite") as d:
        senaryo_calistir(_senaryo(), d, SahteDiyalog(), karakter_klasoru=klasor)
        nedenler = [r[0] for r in d.con.execute("SELECT neden FROM iliski_gecmis ORDER BY id")]
    assert "gun_sonu_sonumu:1" in nedenler


def test_kart_degisirse_yukleme_hatasi(tmp_path, klasor, klasor_persona):
    kart = tmp_path / "kart.json"
    veri = json.loads(kart.read_text(encoding="utf-8"))
    veri["kart"]["kimlik_ozeti"] = "Değiştirilmiş bir özet."
    kart.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        karakter_yukle("k1", klasor_persona)
    hk = tmp_path / "kartlar" / "k1" / "kart.json"
    veri = json.loads(hk.read_text(encoding="utf-8"))
    veri["ad"] = "Başka"
    hk.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        karakter_yukle("k1", klasor)


# ---------------------------------------------------------------- kabul 7: Ollama → ölçer amac=diyalog

class _Yanit(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_her_ollama_cagrisi_olcerde_diyalog(tmp_path, klasor, monkeypatch):
    istekler = []

    def urlopen(istek, timeout=None):
        istekler.append(json.loads(istek.data))
        return _Yanit(json.dumps({"model": "qwen2.5:7b", "done": True, "done_reason": "stop",
                                  "message": {"content": '{"ic": "Hm.", "yanit": "Anladım."}'},
                                  "prompt_eval_count": 1500, "eval_count": 20}).encode("utf-8"))
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with Depo(tmp_path / "d.sqlite") as d:
        senaryo_calistir(_senaryo(), d, OllamaDiyalog(), karakter_klasoru=klasor)
        turlar = d.con.execute("SELECT prompt_eval_count, eval_count, seed FROM tur").fetchall()
    rows = satirlar(tmp_path / "olcer.sqlite")
    assert len(rows) == len(istekler) == 7
    assert all(r["amac"] == "diyalog" and r["karakter_id"] == "k1" and r["deney_id"] == "D1" for r in rows)
    assert all(i["options"]["num_ctx"] == 6144 for i in istekler)  # harita koşulu varsayılanı
    assert [t[2] for t in turlar] == [i["options"]["seed"] for i in istekler]
    assert all(t[0] == 1500 and t[1] == 20 for t in turlar)


# ---------------------------------------------------------------- CLI

def test_cli_senaryo_ve_disa_aktar(tmp_path, klasor, capsys):
    dosya = tmp_path / "s.json"
    dosya.write_text(_senaryo().model_dump_json(), encoding="utf-8")
    db = str(tmp_path / "cli.sqlite")
    assert diyalog_main(["senaryo", str(dosya), "--saglayici", "sahte", "--db", db,
                         "--klasor", str(klasor)]) == 0
    assert "tamam: 7 yeni tur" in capsys.readouterr().out
    cikti = tmp_path / "out.jsonl"
    assert diyalog_main(["disa-aktar", "--cikti", str(cikti), "--db", db]) == 0
    satir = [json.loads(x) for x in cikti.read_text(encoding="utf-8").splitlines()]
    assert len(satir) == 7 and satir[0]["deney_id"] == "D1" and satir[0]["kosul"]["ic_ses"] is True


def test_cli_sohbet_repl(tmp_path, klasor, capsys, monkeypatch):
    girdiler = iter(["Merhaba", "/durum", "/iliski", "/bellek", "/istem", "Çok yanlış yaptın.", "/cik"])
    monkeypatch.setattr("builtins.input", lambda _="": next(girdiler))
    db = str(tmp_path / "r.sqlite")
    assert diyalog_main(["sohbet", "--karakter-id", "k1", "--klasor", str(klasor), "--saglayici", "sahte",
                         "--gun", "2026-12-08", "--db", db]) == 0
    out = capsys.readouterr().out
    assert "Sahte yanıt" in out and "anlık: P=" in out and "güven=" in out and "[elestiri]" in out
    assert "(iç:" not in out  # iç ses varsayılan olarak gösterilmez
    with Depo(db) as d:
        assert d.con.execute("SELECT COUNT(*) FROM tur").fetchone()[0] == 2
        assert all(r[0] for r in d.con.execute("SELECT ic_ses FROM tur"))  # ama kaydedilir
        assert tuple(d.con.execute("SELECT num_ctx, saglayici FROM oturum").fetchone()) == (6144, "sahte")


def test_cli_karakter_ekle(tmp_path, capsys):
    kart = tmp_path / "kart.json"
    kart.write_text(json.dumps(ornek_kart_verisi(ornek_girdi()), ensure_ascii=False), encoding="utf-8")
    arg = ["karakter-ekle", "--karakter-id", "k9", "--kart", str(kart), "--tarih", "1990-05-17",
           "--saat", "14:30", "--tz", "Europe/Istanbul", "--enlem", "41.02", "--boylam", "40.52",
           "--klasor", str(tmp_path / "kk")]
    assert diyalog_main(arg) == 0
    assert diyalog_main(arg) == 2  # var olan kayıt ezilmez
    assert "zaten var" in capsys.readouterr().err
    assert diyalog_main(arg + ["--uzerine-yaz"]) == 0
