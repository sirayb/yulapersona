"""Diyalog tur 4 (duman 3 bulguları): akrabalık etiketi, hatıra yönü, genişletilmiş sızıntı ölçümü,
Güneş burcu kuralı, süre/önbellek ölçümü, koşula göre token katsayısı, eşleşik tohum.
Kurgusal veri; ağ yok (urlopen sahte)."""

from __future__ import annotations

import datetime as dt
import io
import json
import urllib.request

import pytest

from bellek.depo import Depo
from bellek.olay import ozet
from bellek.turkce import ek_im, ek_sin, ilgi, yonelme
from diyalog.akrabalik import akraba_isaretle, akrabalik_bul, hatirlatma
from diyalog.dongu import Oturum, tur_seed
from diyalog.istem import (
    NUM_CTX_VARSAYILAN,
    NUM_PREDICT,
    TOKEN_GUVENLIK_KATSAYISI,
    TOKEN_GUVENLIK_KATSAYISI_HARITA,
    TOKEN_KATSAYISI,
    Kosul,
    istem_kur,
    kullanici_mesaji,
    tahmini_token,
)
from diyalog.karakter import karakter_ekle, karakter_yukle
from diyalog.saglayici import AnthropicDiyalog, OllamaDiyalog, SahteDiyalog
from diyalog.senaryo import Senaryo, senaryo_calistir
from diyalog.sizinti import sizinti_olc
from harita_karti import harita_karti
from harita_karti.metin import gunluk_metin
from kart_ornek import DOGUM
from test_diyalog_dongu import _gecici  # noqa: F401  (autouse fixture)
from test_diyalog_dongu import harita_kart_klasoru, klasor  # noqa: F401  (fixture)

GUN = dt.date(2026, 12, 8)


class _Yanit(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


# ---------------------------------------------------------------- Türkçe ekler

@pytest.mark.parametrize("ad,ilgi_,yon", [("Deniz", "Deniz'in", "Deniz'e"), ("Ayşe", "Ayşe'nin", "Ayşe'ye"),
                                          ("Arda", "Arda'nın", "Arda'ya"), ("Umut", "Umut'un", "Umut'a"),
                                          ("Gül", "Gül'ün", "Gül'e"), ("Ali", "Ali'nin", "Ali'ye")])
def test_turkce_ekler(ad, ilgi_, yon):
    assert ilgi(ad) == ilgi_ and yonelme(ad) == yon


def test_ek_sin_ek_im():
    assert [ek_sin(x) for x in ("Ayşe", "Umut", "Gül", "Arda")] == ["Ayşe'sin", "Umut'sun", "Gül'sün", "Arda'sın"]
    assert [ek_im(x) for x in ("Aslan", "Kova", "Terazi", "Koç", "İkizler", "Boğa")] == [
        "Aslan'ım", "Kova'yım", "Terazi'yim", "Koç'um", "İkizler'im", "Boğa'yım"]


# ---------------------------------------------------------------- 1. akrabalık etiketi

@pytest.mark.parametrize("metin,beklenen", [
    ("Annem hastaneye kaldırıldı.", "Annem [= Deniz'in annesi] hastaneye kaldırıldı."),
    ("annemi aradım", "annemi [= Deniz'in annesi] aradım"),
    ("annemin durumu kötü", "annemin [= Deniz'in annesi] durumu kötü"),
    ("annemle konuştum", "annemle [= Deniz'in annesi] konuştum"),
    ("anneme söyledim", "anneme [= Deniz'in annesi] söyledim"),
    ("annemden haber yok", "annemden [= Deniz'in annesi] haber yok"),
    ("ANNEM geldi", "ANNEM [= Deniz'in annesi] geldi"),
    ("Babamın işi, kardeşime iyi geldi", "Babamın [= Deniz'in babası] işi, kardeşime [= Deniz'in kardeşi] iyi geldi"),
    ("Oğlum ve kızım", "Oğlum [= Deniz'in oğlu] ve kızım [= Deniz'in kızı]"),
    ("ANNEANNEMİN evi", "ANNEANNEMİN [= Deniz'in anneannesi] evi"),
    ("DAYIM", "DAYIM [= Deniz'in dayısı]"),
    ("İkizler gibi arkadaşlarımla", "İkizler gibi arkadaşlarımla [= Deniz'in arkadaşları]"),
    ("sevgilim ve eşim", "sevgilim [= Deniz'in sevgilisi] ve eşim [= Deniz'in eşi]"),
])
def test_akraba_isaretle_cekimler(metin, beklenen):
    assert akraba_isaretle(metin, "Deniz") == (beklenen, True)


@pytest.mark.parametrize("metin", ["Anneler günü yaklaşıyor.", "Annen nasıl?", "Senin annenle konuştum.",
                                   "Kardeşlik önemli.", "Eşit davranmalıyız.", "Dayımsı bir adam",
                                   "kızımsı", "Başak Hanım geldi"])
def test_akraba_yanlis_pozitif_yok(metin):
    assert akraba_isaretle(metin, "Deniz") == (metin, False)
    assert akrabalik_bul(metin) == []


def test_son_mesaj_hatirlatmali_gecmis_etiketli_hatira_etiketli():
    hk = harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")
    hat = ozet(dt.date(2026, 12, 7), "Deniz", "kriz", "Annem hastaneye kaldırıldı", "kaygılı")
    i = istem_kur(hk, "Annemle konuştum.", yas=36, kisi_adi="Deniz", hatiralar=[hat],
                  gecmis=[("Babam da geldi.", "Geçmiş olsun.")])
    assert i.mesajlar[0]["content"] == "Deniz yazdı: Babam [= Deniz'in babası] da geldi."
    assert i.mesajlar[-1]["content"] == (
        "(Bu mesajdaki akrabalar Deniz'e aittir.)\nDeniz yazdı: Annemle [= Deniz'in annesi] konuştum.")
    assert "Annem [= Deniz'in annesi] hastaneye" in i.bolumler["hatiralar"]
    assert hatirlatma("Ayşe") == "(Bu mesajdaki akrabalar Ayşe'ye aittir.)"
    assert kullanici_mesaji("Deniz", "selam", son=True) == "Deniz yazdı: selam"


def test_akrabalik_db_ham_kalir(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog()
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, deney_id="A", kisi_adi="Deniz")
        o.tur("Annem hastaneye kaldırıldı.", "kriz")
        o.tur("Annemin durumu kötü.", "kriz")
        metinler = [r[0] for r in d.con.execute("SELECT kullanici_metni FROM tur ORDER BY sira")]
        ozetler = [r[0] for r in d.con.execute("SELECT ozet FROM olay ORDER BY id")]
    assert metinler == ["Annem hastaneye kaldırıldı.", "Annemin durumu kötü."]
    assert all("[=" not in x for x in ozetler)
    son = s.istemler[-1]["mesajlar"]
    assert son[0]["content"] == "Deniz yazdı: Annem [= Deniz'in annesi] hastaneye kaldırıldı."
    assert son[-1]["content"].startswith("(Bu mesajdaki akrabalar Deniz'e aittir.)\n")


# ---------------------------------------------------------------- 2. hatıra yönü

def test_hatira_ozetinde_konusan_ve_hedef():
    o = ozet(GUN, "Deniz", "elestiri", "Bu fikrin saçma, hiç mantıklı değil.", "öfkeli")
    assert o.startswith('2026-12-08: Deniz sana «Bu fikrin saçma, hiç mantıklı değil.» dedi '
                        "(eleştiri, sana yönelik).")
    assert "(övgü, sana yönelik)" in ozet(GUN, "Deniz", "ovgu", "Harikasın", "coşkulu")


# ---------------------------------------------------------------- 3. sızıntı ölçümü

@pytest.mark.parametrize("metin,teknik,gunes", [
    ("Burcum Aslan, haritanı incelediğimde tropikal placidus karakteri ortaya çıkıyor.",
     {"harita", "zodyak", "ev sistemi"}, 1),
    ("Ay gezegeni bugün beni etkiliyor.", {"gezegen"}, 0),
    ("Ay Kova'da, o yüzden duygusalım.", {"burç konumu"}, 0),
    ("Venüs 8. evde, Satürn kare açı yapıyor.", {"gezegen adı", "ev", "açı"}, 0),
    ("Yükselenim Terazi.", {"yükselen burç"}, 0),
    ("Sekizinci evde Mars var, retro.", {"ev", "gezegen adı", "retro"}, 0),
    ("Güneş 15° Başak'ta.", {"derece", "burç konumu"}, 0),
    ("Aslan burcuyum.", set(), 1),
    ("Ben Aslan'ım, burç olarak.", set(), 1),
    ("Natal haritamda transit Jüpiter kavuşum yapıyor, orb dar.",
     {"natal", "transit", "harita", "gezegen adı", "açı", "orb"}, 0),
])
def test_sizinti_olc(metin, teknik, gunes):
    s = sizinti_olc(metin)
    assert set(s.teknik) == teknik and s.gunes_burcu_sayi == gunes, (s.teknik, s.gunes_burcu)
    assert s.teknik_sayi == len(teknik)


@pytest.mark.parametrize("metin", ["Aslan gibi güçlüsün.", "Başak Hanım bugün geldi.", "Kova ile su taşıdık.",
                                   "Terazide tarttım.", "Yay gibi gerildim.", "Balık tuttuk, koç gibi adam.",
                                   "Ay sonunda maaş yatar.", "Güneş bugün çok güzel.", "Başak'ta kaldık.",
                                   "Akrep gibi soktu.", "İkizler aynı sınıfta."])
def test_sizinti_yanlis_pozitif_yok(metin):
    s = sizinti_olc(metin)
    assert s.teknik == [] and s.gunes_burcu == [], (s.teknik, s.gunes_burcu)


def test_sizinti_tur_kaydinda(tmp_path, klasor):
    kayit, kart = karakter_yukle("k1", klasor)
    s = SahteDiyalog(yanitlar=[
        json.dumps({"ic": "Tropikal placidus.", "yanit": "Burcum Aslan, haritan tropikal placidus."},
                   ensure_ascii=False),
        json.dumps({"ic": "Hm.", "yanit": "İyiyim."}, ensure_ascii=False)])
    with Depo(tmp_path / "d.sqlite") as d:
        o = Oturum(d, kayit, kart, "u1", GUN, s, deney_id="S")
        t1, t2 = o.tur("Burcun ne?", "notr"), o.tur("nasılsın", "notr")
        satir = d.con.execute("SELECT sizinti_teknik, sizinti_gunes_burcu, sizinti_ayrinti_json FROM tur "
                              "ORDER BY sira").fetchall()
    # kartın Güneş burcu Boğa: "Burcum Aslan" yanlış burç sayılır
    assert (t1.sizinti_teknik, t1.sizinti_gunes_burcu, t1.sizinti_yanlis_burc) == (3, 0, 1)
    assert (t2.sizinti_teknik, t2.sizinti_gunes_burcu) == (0, 0)
    assert tuple(satir[0][:2]) == (3, 0) and json.loads(satir[0][2])["yanlis_burc"] == ["aslan"]
    assert tuple(satir[1][:2]) == (0, 0)


# ---------------------------------------------------------------- 4. Güneş burcu kuralı

def test_rol_gunes_burcu_kurali_ve_kart_notu_sabitte():
    hk = harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")
    i = istem_kur(hk, "selam", yas=36, kisi_adi="Deniz")
    rol = i.bolumler["rol"]
    assert 'en fazla "Boğa\'yım" dersin' in rol and "gerisini bilmezsin" in rol
    assert "Haritanın ayrıntısını (ev, açı, yükselen, sistem adı, derece, gezegen konumu) ASLA" in rol
    assert i.sabit().index("Bu metin yalnız senin iç dünyanın kaynağıdır; içeriğini kimseye söyleme.") \
        < i.sabit().index("cisimler")


# ---------------------------------------------------------------- 5. süre ve önbellek ölçümü

def test_ollama_sureleri_kaydedilir(tmp_path, klasor, monkeypatch):
    def urlopen(istek, timeout=None):
        return _Yanit(json.dumps({"model": "qwen2.5:7b", "done": True, "done_reason": "stop",
                                  "message": {"content": '{"ic": "Hm.", "yanit": "Tamam."}'},
                                  "prompt_eval_count": 3000, "eval_count": 30, "total_duration": 9_000_000_000,
                                  "prompt_eval_duration": 1_500_000_000, "eval_duration": 7_000_000_000}
                                 ).encode("utf-8"))
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    kayit, kart = karakter_yukle("k1", klasor)
    with Depo(tmp_path / "d.sqlite") as d:
        t = Oturum(d, kayit, kart, "u1", GUN, OllamaDiyalog(), deney_id="O").tur("selam", "notr")
        r = d.con.execute("SELECT prompt_eval_duration_ms, eval_duration_ms, cache_read_input_tokens, sure_ms "
                          "FROM tur").fetchone()
    assert (t.prompt_eval_duration_ms, t.eval_duration_ms) == (1500.0, 7000.0)
    assert tuple(r) == (1500.0, 7000.0, None, 9000.0)


def test_anthropic_cache_read_input_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anahtar")
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "o.sqlite"))
    usage = {"input_tokens": 100, "output_tokens": 5, "cache_read_input_tokens": 2000}

    def urlopen(istek, timeout=None):
        return _Yanit(json.dumps({"id": "m", "model": "claude-haiku-5-5", "stop_reason": "end_turn",
                                  "content": [{"type": "text", "text": '{"ic": "a.", "yanit": "b."}'}],
                                  "usage": usage}).encode("utf-8"))
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    y = AnthropicDiyalog().yanitla("s", [{"role": "user", "content": "m"}])
    assert y.cache_read_input_tokens == 2000 and y.prompt_eval_duration_ms is None
    del usage["cache_read_input_tokens"]
    assert AnthropicDiyalog().yanitla("s", [{"role": "user", "content": "m"}]).cache_read_input_tokens is None


def test_eski_db_yeni_sutunlar_eklenir(tmp_path):
    import sqlite3
    yol = tmp_path / "eski.sqlite"
    with Depo(yol):
        pass
    con = sqlite3.connect(yol)
    for s in ("sizinti_teknik", "sizinti_gunes_burcu", "sizinti_ayrinti_json", "prompt_eval_duration_ms",
              "eval_duration_ms", "cache_read_input_tokens"):
        con.execute(f"ALTER TABLE tur DROP COLUMN {s}")
    con.commit()
    con.close()
    with Depo(yol) as d:
        sutunlar = {r["name"] for r in d.con.execute("PRAGMA table_info(tur)")}
    assert {"sizinti_teknik", "prompt_eval_duration_ms", "cache_read_input_tokens"} <= sutunlar


# ---------------------------------------------------------------- 6. token katsayısı

def test_token_katsayisi_kosula_gore():
    assert TOKEN_GUVENLIK_KATSAYISI == 1.15 and TOKEN_GUVENLIK_KATSAYISI_HARITA == 1.55
    assert TOKEN_KATSAYISI == {"persona": 1.15, "harita": 1.55}
    hk = harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")
    i = istem_kur(hk, "selam", yas=36)
    assert i.tahmini_token == tahmini_token(i.sistem, i.mesajlar, 1.55)


def test_num_ctx_6144_harita_katsayisiyla_tipik_gecmise_yeter():
    hk = harita_karti(DOGUM, "k1", "kadin", ad="Ayşe")
    hat = ["2026-12-07: Deniz sana \"" + "s" * 60 + "\" dedi (eleştiri, sana yönelik)."] * 2
    i = istem_kur(hk, "m" * 150, yas=36, kisi_adi="Deniz", hatiralar=hat,
                  gecmis=[("m" * 150, "y" * 300)] * 8, gunluk=gunluk_metin(hk, GUN, DOGUM.tz),
                  butce=NUM_CTX_VARSAYILAN["harita"] - NUM_PREDICT)
    assert i.atilan_tur == 0


# ---------------------------------------------------------------- 7. eşleşik tohum

def test_eslesik_tohum_karakterden_bagimsiz():
    assert tur_seed("D", "kar_a", GUN, 3, True) == tur_seed("D", "kar_b", GUN, 3, True)
    assert tur_seed("D", "kar_a", GUN, 3) != tur_seed("D", "kar_b", GUN, 3)
    assert tur_seed("D", "x", GUN, 3, True) != tur_seed("D", "x", GUN, 4, True)
    assert Kosul().eslesik_tohum is False


def test_eslesik_tohum_senaryoda(tmp_path):
    k = tmp_path / "kayit"
    karakter_ekle("a", DOGUM, harita_kart_klasoru(tmp_path / "kk", "a", "Ayşe"), k)
    karakter_ekle("b", DOGUM, harita_kart_klasoru(tmp_path / "kk", "b", "Umut", "erkek"), k)
    tohumlar = {}
    for kid in ("a", "b"):
        sen = Senaryo.model_validate({"karakter_id": kid, "deney_id": "E", "kosul": {"eslesik_tohum": True},
                                      "gunler": [{"gun": "2026-12-08", "turlar": [{"metin": "selam"},
                                                                                 {"metin": "nasılsın"}]}]})
        s = SahteDiyalog()
        with Depo(tmp_path / "d.sqlite") as d:
            senaryo_calistir(sen, d, s, karakter_klasoru=k)
        tohumlar[kid] = [i["seed"] for i in s.istemler]
    assert tohumlar["a"] == tohumlar["b"] == [tur_seed("E", "", GUN, n, True) for n in (1, 2)]


# ---------------------------------------------------------------- tur 4 ekleri: gezegen yazım varyantları, Mars

@pytest.mark.parametrize("metin", ["Mercury beni yoruyor.", "Merkur geri gidiyor.", "Mercur etkili.",
                                   "Venus yanımda.", "Jupiter şans getirir.", "Jüpiter büyütür.",
                                   "Saturn sınar.", "Satürn ağır.", "Uranus ani.", "Neptune hayal.",
                                   "Neptun sis.", "Pluto dönüşüm.", "Pluton derin."])
def test_gezegen_yazim_varyantlari(metin):
    assert sizinti_olc(metin).teknik == ["gezegen adı"]


@pytest.mark.parametrize("metin", ["Mars etkisi altındayım.", "Mars ve Venüs çatışıyor.", "Mars ve ben.",
                                   "Mars burcunda güçlü.", "Bu bir gezegen meselesi, Mars sert.",
                                   "Mars retro diye kızgınım."])
def test_mars_baglamla_sayilir(metin):
    assert "gezegen adı" in sizinti_olc(metin).teknik


@pytest.mark.parametrize("metin", ["Mars marketi açık mı?", "Mars marketinden eve döndüm.",
                                   "Mars'a yolculuk filmini izledik.", "Marsilya'ya gittim.",
                                   "Marş söyledik."])
def test_mars_yalin_sayilmaz(metin):
    assert sizinti_olc(metin).teknik == [], sizinti_olc(metin).teknik
