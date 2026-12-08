"""Tester (bağımsız) kart testleri: denetle() kenar durumları, kart_uret yeniden deneme, Anthropic anahtarı."""

from __future__ import annotations

import copy
import json

import pytest

from kart.sema import KarakterKarti, astroloji_terimleri, denetle
from kart.uretici import AnthropicSaglayici, SaglayiciHatasi, kart_uret
from tests.kart_ornek import ornek_girdi, ornek_kart_verisi


@pytest.fixture
def girdi():
    return ornek_girdi()


def _hata(girdi, mut):
    v = copy.deepcopy(ornek_kart_verisi(girdi))
    mut(v)
    return denetle(KarakterKarti.model_validate(v), girdi)


def test_temel_gecer(girdi):
    assert _hata(girdi, lambda v: None) == []


def test_dayanak_uydurma(girdi):
    h = _hata(girdi, lambda v: v["duruslar"][0].__setitem__("dayanak", ["gezegen:Plüton2", "gezegen:Ay"]))
    assert any("duruslar[0]" in x and "Plüton2" in x for x in h) and len(h) == 1


def test_yas_ve_sira(girdi):
    def m(v):
        v["hayat_zaman_cizelgesi"][1]["yas"] = 35  # girdi yaşı 34
        v["hayat_zaman_cizelgesi"][2]["yas"] = 20  # sıra bozuk (35 sonrası 20)
    h = _hata(girdi, m)
    assert any("[1]" in x and "büyük" in x for x in h)
    assert any("[2]" in x and "sıra" in x for x in h)


def test_esit_yas_serbest_ve_sinir_yas(girdi):
    def m(v):
        v["hayat_zaman_cizelgesi"][-1]["yas"] = 34
    assert _hata(girdi, m) == []


def test_kopya_kosul(girdi):
    def m(v):
        v["tepki_kurallari"][3]["kosul"] = v["tepki_kurallari"][0]["kosul"] + "."
    assert any("kopya" in x for x in _hata(girdi, m))


@pytest.mark.parametrize("yol", ["ozet", "mot", "durus", "kosul", "tepki", "ton", "hitap", "sik", "kac", "durum", "replik", "olay"])
def test_terim_her_alanda(girdi, yol):
    T = "Akrep burcu gibi"
    def m(v):
        {"ozet": lambda: v.__setitem__("kimlik_ozeti", "Sakin biri. " + T),
         "mot": lambda: v["motivasyonlar"][0].__setitem__("metin", T),
         "durus": lambda: v["duruslar"][1].__setitem__("metin", T),
         "kosul": lambda: v["tepki_kurallari"][2].__setitem__("kosul", "Eğer " + T),
         "tepki": lambda: v["tepki_kurallari"][2].__setitem__("tepki", "O zaman " + T),
         "ton": lambda: v["uslup"].__setitem__("ton", T),
         "hitap": lambda: v["uslup"].__setitem__("hitap", T),
         "sik": lambda: v["uslup"]["sik_ifadeler"].__setitem__(0, T),
         "kac": lambda: v["uslup"]["kacindiklari"].__setitem__(0, T),
         "durum": lambda: v["konusma_ornekleri"][1].__setitem__("durum", T),
         "replik": lambda: v["konusma_ornekleri"][1].__setitem__("replik", T),
         "olay": lambda: v["hayat_zaman_cizelgesi"][0].__setitem__("olay", T)}[yol]()
    h = _hata(girdi, m)
    assert len(h) == 1 and "astroloji" in h[0], h


def test_dayanak_alani_muaf(girdi):
    assert _hata(girdi, lambda v: v["duruslar"][0].__setitem__("dayanak", ["aci:Güneş-Ay-kare" if False else "gezegen:Güneş"])) == []


@pytest.mark.parametrize("m", ["Ay sonu", "Güneşli bir gün", "Terazi tartısı", "kare masa", "koç gibi",
                               "Ay ışığı", "Balık tutmaya gider", "Aslan gibi güçlü", "Güneş doğar"])
def test_yanlis_pozitif_yok(m):
    assert astroloji_terimleri(m) == []


@pytest.mark.parametrize("m", ["Ay Kova'da doğdu", "Akrep burcu", "yükselenim", "Merkür retrosu", "Venüs", "doğum haritası"])
def test_pozitif(m):
    assert astroloji_terimleri(m)


class Sahte:
    saglayici, model = "sahte", "sahte-1"

    def __init__(self, yanitlar):
        self.y, self.n, self.mesajlar, self.tam = yanitlar, 0, [], []

    def uret(self, sistem, mesajlar, **kw):
        self.mesajlar.append(len(mesajlar))
        self.tam.append([dict(m) for m in mesajlar])
        r = self.y[min(self.n, len(self.y) - 1)]
        self.n += 1
        return r


def test_deneme_siniri_ve_basarisiz(girdi, monkeypatch, tmp_path):
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "x.sqlite"))
    s = Sahte(["bu json değil"])
    r = kart_uret(girdi, s, "t1", deneme=2)
    assert s.n == 3 and not r.basarili and r.hatalar and r.kart is None
    assert r.meta["deneme_sayisi"] == 3 and len(r.meta["deneme_hatalari"]) == 3
    # Yeni tasarım: geçmiş birikmez; her yeniden denemede [ilk istem, SON yanıt, düzeltme]
    assert s.mesajlar == [1, 3, 3]


def test_yeniden_denemede_son_yanit_gonderilir(girdi, monkeypatch, tmp_path):
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "x.sqlite"))
    s = Sahte(["yanit-bir", "yanit-iki", "yanit-uc"])
    kart_uret(girdi, s, "t1b", deneme=2)
    assert s.n == 3
    ilk = s.tam[0][0]
    for cagri in (1, 2):
        m = s.tam[cagri]
        assert m[0] == ilk and [x["role"] for x in m] == ["user", "assistant", "user"]
        assert m[1]["content"] == s.y[cagri - 1]  # en son yanıt
        assert m[2]["content"].startswith("Önceki yanıtın geçersiz")
    assert all(x["content"] != "yanit-bir" for x in s.tam[2])  # eski yanıt düşer


def test_deneme_sifir_ve_ikinci_denemede_basari(girdi):
    s0 = Sahte(["{}"])
    assert not kart_uret(girdi, s0, "t2", deneme=0).basarili and s0.n == 1
    iyi = json.dumps(ornek_kart_verisi(girdi), ensure_ascii=False)
    s = Sahte(["{}", iyi])
    r = kart_uret(girdi, s, "t3", deneme=2)
    assert r.basarili and s.n == 2 and r.hatalar == [] and r.meta["deneme_hatalari"][1] == []


def test_negatif_deneme(girdi):
    with pytest.raises(ValueError):
        kart_uret(girdi, Sahte(["{}"]), "t", deneme=-1)


def test_anthropic_anahtar_yok(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SaglayiciHatasi, match="ANTHROPIC_API_KEY"):
        AnthropicSaglayici("m", db=tmp_path / "o.sqlite").uret("s", [{"role": "user", "content": "x"}])


# ---------------------------------------------------------------- tur 4: kart düzeltmeleri doğrulaması (Tester)

import io
import urllib.error

import kart.uretici as _ur
from kart.__main__ import main as _kart_main
from kart.uretici import OllamaSaglayici, kart_kaydet, kart_yolu


@pytest.mark.parametrize("m", [
    "Burç", "BURCU", "Burcuna", "burçlarımız", "Burcunu", "Ay burcu", "AY BURCU", "Burç meselesi",
    "IŞIK burcu", "bu burçta", "burclar", "BURÇLARDAN", "burç̧",           # madde 1 (+ NFD ç)
    "Kale burcu. Ay burcu", "kale burcu ve burcum", "Yükselen burcu", "Mars burcu", "Aslan burcundan",
])
def test_t_burc_cekimleri(m):
    assert astroloji_terimleri(m), m


@pytest.mark.parametrize("m", [
    "Ay Kova’da", "Güneş Koç’ta", "Ay Kova‘da", "Ay Kovaʼda", "Ay Kova´da", "Ay Kova`da", "AY KOVA’DA",
    "AY İKİZLER’DE", "AY IKIZLER'DE", "Ay AKREP’TE", "Güneş Yay’da", "AY BALIK’TA", "Ay Kova’dadır",
])
def test_t_tipografik_kesme_ve_buyuk_harf(m):
    assert astroloji_terimleri(m), m


@pytest.mark.parametrize("m", [
    "Gezegen", "gezegeni", "Gezegenler", "GEZEGENİMİZ", "Zodiak", "zodiaklar", "ZODİAK", "ZODYAK",
    "Yıldız haritası", "yıldız haritasında", "Yıldız   haritam", "YILDIZ HARİTASI",
])
def test_t_gezegen_zodiak_yildiz_haritasi(m):
    assert astroloji_terimleri(m), m


@pytest.mark.parametrize("m", [
    "kale burcu", "surun burcu", "Kalenin burcu yıkıldı", "burcu burcu koktu", "Burcu burcu kokuyordu",
    "burçak çorbası", "hisarın burcu", "Burç Kulesi", "burç duvarı", "Surların burcunda nöbet",
    "Kuyruklu yıldız", "yıldızlar parlıyor", "Ay’ın ışığı", "Ay Kova gibi",
])
def test_t_burc_yanlis_alarm_yok(m):
    assert astroloji_terimleri(m) == [], m


@pytest.mark.parametrize("m", ["Kale’nin burcu", "Kale'nin burcu", "Sur’un burcu"])
def test_t_mimari_burc_kesmeli_yanlis_alarm(m):
    assert astroloji_terimleri(m) == [], m


# --- sağlayıcı hata/yanıt biçimleri (ağ yok)

class _Y:
    def __init__(self, b): self.b = b
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.fixture
def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "o.sqlite"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-gizli-t")


def _http(monkeypatch, kod, govde: bytes):
    def f(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, kod, "x", {}, io.BytesIO(govde))
    monkeypatch.setattr(_ur.urllib.request, "urlopen", f)


@pytest.mark.parametrize("govde", [b"[1]", b"null", b'{"error":null}', b'{"error":""}', b'"s"', b"\xff\xfe{",
                                   b"<html>x</html>"])
def test_t_ollama_http_garip_govde_yalniz_kod(_db, monkeypatch, govde):
    _http(monkeypatch, 404, govde)
    with pytest.raises(SaglayiciHatasi) as e:
        OllamaSaglayici("m").uret("s", [{"role": "user", "content": "x"}])
    assert str(e.value) == "Ollama HTTP 404"


def test_t_ollama_http_error_uzun_kisaltilir(_db, monkeypatch):
    _http(monkeypatch, 500, json.dumps({"error": "a" * 5000, "baska": "ham"}).encode())
    with pytest.raises(SaglayiciHatasi) as e:
        OllamaSaglayici("m").uret("s", [{"role": "user", "content": "x"}])
    assert len(str(e.value)) < 400 and "ham" not in str(e.value)


@pytest.mark.parametrize("sag", ["ollama", "anthropic"])
@pytest.mark.parametrize("ham", [b"null", b"[]", b'"s"', b"3"])
def test_t_200_json_ama_nesne_degil_saglayici_hatasi(_db, monkeypatch, sag, ham):
    """BULGU: Ollama (hepsi) ve Anthropic (yalnız `null`) nesne olmayan JSON'da ham AttributeError veriyor."""
    monkeypatch.setattr(_ur.urllib.request, "urlopen", lambda *a, **k: _Y(ham))
    s = OllamaSaglayici("m") if sag == "ollama" else AnthropicSaglayici("m")
    with pytest.raises(SaglayiciHatasi):
        s.uret("s", [{"role": "user", "content": "x"}])


@pytest.mark.parametrize("sag,govde", [
    ("ollama", {"message": "abc", "prompt_eval_count": 1, "eval_count": 1}),
    ("anthropic", {"content": ["a"], "usage": {"input_tokens": 1, "output_tokens": 1}}),
])
def test_t_yanit_alani_beklenmeyen_tip(_db, monkeypatch, sag, govde):
    monkeypatch.setattr(_ur.urllib.request, "urlopen", lambda *a, **k: _Y(json.dumps(govde).encode()))
    s = OllamaSaglayici("m") if sag == "ollama" else AnthropicSaglayici("m")
    with pytest.raises(SaglayiciHatasi):
        s.uret("s", [{"role": "user", "content": "x"}])


# --- kayıt adlandırma (madde 6)

class _S:
    saglayici, model = "d", "m"

    def __init__(self, y): self.y = y

    def uret(self, *a, **k): return self.y


def test_t_basarisiz_kayit_baska_kartin_dosyasini_ezmez(girdi, tmp_path, monkeypatch):
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "o.sqlite"))
    iyi = kart_uret(girdi, _S(json.dumps(ornek_kart_verisi(girdi))), "a.basarisiz")
    with pytest.raises(ValueError):  # düzeltme: '.basarisiz' ile biten kimlik baştan reddedilir
        kart_kaydet(iyi, tmp_path)
    kotu = kart_uret(girdi, _S("bozuk"), "a", deneme=0)
    kart_kaydet(kotu, tmp_path)
    assert not (tmp_path / "a.basarisiz.json").read_text(encoding="utf-8").count('"basarili": true')


def test_t_kart_yolu_adlari(tmp_path):
    assert kart_yolu("x", tmp_path).name == "x.json"
    assert kart_yolu("x", tmp_path, basarisiz=True).name == "x.basarisiz.json"
    for kotu in ("", ".", "..", "a/b", "a\b", "a b", "../x"):
        with pytest.raises(ValueError):
            kart_yolu(kotu, tmp_path)


def test_t_cli_basarili_kart_sonrasi_basarisiz_deneme_karti_bozmaz(girdi, tmp_path, monkeypatch, capsys):
    """Kart var; --uzerine-yaz'sız CLI ağa çıkmadan reddeder, .basarisiz.json oluşmaz."""
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "o.sqlite"))
    (tmp_path / "k.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(_ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    rc = _kart_main(["uret", "--tarih", "1990-05-17", "--saat", "14:30", "--tz", "Europe/Istanbul",
                     "--enlem", "41.02", "--boylam", "40.52", "--meslek", "eczacı", "--yas", "34",
                     "--saglayici", "ollama", "--model", "m", "--karakter-id", "k", "--klasor", str(tmp_path)])
    assert rc == 2 and not (tmp_path / "k.basarisiz.json").exists()


# ---- Tur 5 (Tester, bağımsız): girdiye özel şema + alan düzeyinde onarım

class _S:
    saglayici = "diger"
    model = "s"

    def __init__(self, yanitlar):
        self.yanitlar, self.cagrilar = list(yanitlar), []

    def uret(self, sistem, mesajlar, *, karakter_id=None, deney_id=None, sema=None, amac=None):
        self.cagrilar.append((sistem, mesajlar, sema, amac))
        return self.yanitlar.pop(0)


def _tum_dayanaklar(sema):
    """Şemadaki tüm 'dayanak' özelliklerini (kök + $defs) döndürür."""
    return [t["properties"]["dayanak"] for t in [sema, *sema["$defs"].values()]
            if "dayanak" in t.get("properties", {})]


def test_t5_sema_enum_ve_ozgun_sabit(girdi):
    from kart.uretici import kart_semasi
    once = json.dumps(KarakterKarti.model_json_schema(), sort_keys=True)
    sema = kart_semasi(girdi)
    d = _tum_dayanaklar(sema)
    assert len(d) >= 2
    assert all(x["items"]["enum"] == sorted(girdi.harita.kimlikler()) for x in d)
    assert json.dumps(KarakterKarti.model_json_schema(), sort_keys=True) == once


def test_t5_onarim_kucuk_dogru_alan_ve_terimler(girdi):
    v = copy.deepcopy(ornek_kart_verisi(girdi))
    v["tepki_kurallari"][1]["tepki"] = "O zaman Akrep burcu gibi davranır."
    s = _S([json.dumps(v, ensure_ascii=False),
            json.dumps({"tepki_kurallari[1].tepki": "O zaman sessizce bekler."}, ensure_ascii=False)])
    r = kart_uret(girdi, s, "t", deneme=2)
    assert r.basarili and len(s.cagrilar) == 2
    assert r.kart.tepki_kurallari[1].tepki == "O zaman sessizce bekler."
    assert r.kart.tepki_kurallari[0] == KarakterKarti.model_validate(ornek_kart_verisi(girdi)).tepki_kurallari[0]
    _, mesajlar, sema, amac = s.cagrilar[1]
    assert amac == "kart_onarim" and s.cagrilar[0][3] != "kart_onarim"
    metin = json.dumps(mesajlar, ensure_ascii=False)
    assert "Akrep" in metin and "burç" in metin          # hatalı terimler modele söyleniyor
    assert len(metin) < len(json.dumps(v, ensure_ascii=False)) // 2  # tam kart gitmedi
    assert list(sema["properties"]) == ["tepki_kurallari[1].tepki"]
    assert r.meta["deneme_turleri"] == ["uretim", "onarim"]


def test_t5_cagri_siniri_ve_dayanak_tam_yeniden(girdi):
    v = copy.deepcopy(ornek_kart_verisi(girdi))
    v["kimlik_ozeti"] = "Akrep burcu."
    bos = {"kimlik_ozeti": "Güneş Akrep burcu."}
    s = _S([json.dumps(v, ensure_ascii=False)] + [json.dumps(bos, ensure_ascii=False)] * 5)
    r = kart_uret(girdi, s, "t", deneme=3)
    assert not r.basarili and len(s.cagrilar) <= 4
    v2 = copy.deepcopy(ornek_kart_verisi(girdi))
    v2["motivasyonlar"][0]["dayanak"] = ["yok:yok"]
    v2["kimlik_ozeti"] = "Akrep burcu."
    s2 = _S([json.dumps(v2, ensure_ascii=False), json.dumps(ornek_kart_verisi(girdi), ensure_ascii=False)])
    r2 = kart_uret(girdi, s2, "t", deneme=2)
    assert r2.basarili and r2.meta["deneme_turleri"] == ["uretim", "uretim"]
    assert all(c[3] != "kart_onarim" for c in s2.cagrilar)
