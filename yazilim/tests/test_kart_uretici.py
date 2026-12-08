"""kart.uretici: yeniden deneme akışı, sağlayıcı adaptörleri (sahte urlopen), kayıt, CLI. Ağ yok."""

from __future__ import annotations

import io
import json
import urllib.error

import pytest

import olcer.sarmalayici as _sarm

import kart.uretici as ur
from kart.__main__ import main as kart_main
from kart.sema import KarakterKarti
from kart.uretici import (
    AnthropicSaglayici,
    OllamaSaglayici,
    SaglayiciHatasi,
    istem_hash,
    json_ayikla,
    kart_kaydet,
    kart_uret,
)
from kart_ornek import ornek_girdi, ornek_kart_verisi
from olcer.defter import satirlar

DOGUM_ARGS = ["--tarih", "1990-05-17", "--saat", "14:30", "--tz", "Europe/Istanbul",
              "--enlem", "41.02", "--boylam", "40.52", "--meslek", "eczacı", "--yas", "34"]


@pytest.fixture(autouse=True)
def _gecici_db(tmp_path, monkeypatch):
    """Gerçek olcer.sqlite'a asla yazılmasın."""
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "olcer.sqlite"))
    return tmp_path / "olcer.sqlite"


@pytest.fixture(scope="module")
def girdi():
    return ornek_girdi()


class SahteSaglayici:
    saglayici = "diger"
    model = "sahte-1"

    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar)
        self.cagrilar = []
        self.semalar = []
        self.amaclar = []

    def uret(self, sistem, mesajlar, *, karakter_id=None, deney_id=None, sema=None, amac=None):
        self.cagrilar.append((sistem, [dict(m) for m in mesajlar], karakter_id))
        self.semalar.append(sema)
        self.amaclar.append(amac)
        return self.yanitlar.pop(0)


# ---------------------------------------------------------------- kart_uret

def test_ilk_bozuk_ikinci_gecerli(girdi):
    gecerli = json.dumps(ornek_kart_verisi(girdi), ensure_ascii=False)
    s = SahteSaglayici(['{"kimlik_ozeti": "yarım', "```json\n" + gecerli + "\n```"])
    sonuc = kart_uret(girdi, s, "k1", deneme=2)
    assert sonuc.basarili and sonuc.kart is not None
    assert sonuc.meta["deneme_sayisi"] == 2
    assert sonuc.meta["deneme_hatalari"][0][0].startswith("JSON ayrıştırılamadı")
    assert sonuc.meta["deneme_hatalari"][1] == []
    # ikinci çağrıda önceki yanıt + hata geri beslenmiş
    _, mesajlar, kid = s.cagrilar[1]
    assert kid == "k1"
    assert [m["role"] for m in mesajlar] == ["user", "assistant", "user"]
    assert mesajlar[1]["content"] == '{"kimlik_ozeti": "yarım'
    assert "JSON ayrıştırılamadı" in mesajlar[2]["content"]
    for anahtar in ("model", "istem_surumu", "istem_hash", "girdi_hash", "zaman_utc", "sure_s"):
        assert sonuc.meta[anahtar]
    assert sonuc.meta["istem_hash"] == istem_hash()


def test_denetim_hatasi_geri_beslenir(girdi):
    kotu = ornek_kart_verisi(girdi)
    kotu["tepki_kurallari"][0]["dayanak"] = ["gezegen:Chiron"]
    s = SahteSaglayici([json.dumps(kotu), json.dumps(ornek_kart_verisi(girdi))])
    sonuc = kart_uret(girdi, s, "k2")
    assert sonuc.basarili and sonuc.meta["deneme_sayisi"] == 2
    assert "gezegen:Chiron" in s.cagrilar[1][1][2]["content"]


def test_sema_hatasi_geri_beslenir_ve_deneme_tukenir(girdi):
    kotu = ornek_kart_verisi(girdi)
    kotu["fazladan"] = 1
    s = SahteSaglayici([json.dumps(kotu)] * 3)
    sonuc = kart_uret(girdi, s, "k3", deneme=2)
    assert not sonuc.basarili and sonuc.kart is None
    assert sonuc.meta["deneme_sayisi"] == 3 and len(s.cagrilar) == 3
    assert any("fazladan" in h for h in sonuc.hatalar)
    assert sonuc.son_yanit == json.dumps(kotu)


def test_deneme_sifir_tek_cagri(girdi):
    s = SahteSaglayici(["bozuk"])
    sonuc = kart_uret(girdi, s, "k4", deneme=0)
    assert not sonuc.basarili and len(s.cagrilar) == 1


def test_istem_dogum_verisi_icermez(girdi):
    s = SahteSaglayici([json.dumps(ornek_kart_verisi(girdi))])
    kart_uret(girdi, s, "k5")
    sistem, mesajlar, _ = s.cagrilar[0]
    tum = sistem + "".join(m["content"] for m in mesajlar)
    for yasak in ("1990", "14:30", "41.02", "40.52", "Europe", "Istanbul", "Rize", "julian"):
        assert yasak not in tum
    assert girdi.model_dump_json(indent=1) in tum
    assert '"tepki_kurallari"' in tum  # şema istemde
    assert "dayanak" in sistem and "astroloji" in sistem
    assert "dayanak" in sistem and "HİÇBİR alanda" in sistem


def test_json_ayikla():
    assert json_ayikla('Açıklama {"a": 1} son') == {"a": 1}
    assert json_ayikla('```json\n{"a": [1]}\n```') == {"a": [1]}
    with pytest.raises(ValueError):
        json_ayikla("json yok")


def test_kart_kaydet(girdi, tmp_path):
    s = SahteSaglayici([json.dumps(ornek_kart_verisi(girdi))])
    yol = kart_kaydet(kart_uret(girdi, s, "eczaci-01"), tmp_path / "kartlar")
    assert yol.name == "eczaci-01.json"
    v = json.loads(yol.read_text(encoding="utf-8"))
    assert v["basarili"] is True
    KarakterKarti.model_validate(v["kart"])
    assert v["girdi"]["meslek"] == "eczacı"
    sonuc = kart_uret(girdi, SahteSaglayici([json.dumps(ornek_kart_verisi(girdi))]), "../kaç")
    with pytest.raises(ValueError):
        kart_kaydet(sonuc, tmp_path)


# ---------------------------------------------------------------- sahte urlopen

class _Yanit(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _sahte_urlopen(monkeypatch, govde: dict, yakala: list):
    def urlopen(istek, timeout=None):
        yakala.append(istek)
        return _Yanit(json.dumps(govde).encode("utf-8"))
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)


def test_anthropic_istek_ve_usage(monkeypatch, girdi, _gecici_db):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anahtar")
    kart_metni = json.dumps(ornek_kart_verisi(girdi), ensure_ascii=False)
    yanit = {
        "id": "msg_1", "model": "claude-opus-5-5", "stop_reason": "end_turn",
        "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": kart_metni}],
        "usage": {"input_tokens": 3000, "output_tokens": 2500, "cache_read_input_tokens": 0,
                  "cache_creation_input_tokens": 0},
    }
    yakala = []
    _sahte_urlopen(monkeypatch, yanit, yakala)
    sonuc = kart_uret(girdi, AnthropicSaglayici("claude-opus-5-5", effort="high"), "k-a")
    assert sonuc.basarili
    istek = yakala[0]
    assert istek.full_url == "https://api.anthropic.com/v1/messages"
    assert istek.get_method() == "POST"
    basliklar = {k.lower(): v for k, v in istek.header_items()}
    assert basliklar["x-api-key"] == "test-anahtar"
    assert basliklar["anthropic-version"] == "2026-10-21"
    assert basliklar["content-type"] == "application/json"
    govde = json.loads(istek.data)
    assert govde["model"] == "claude-opus-5-5" and govde["max_tokens"] == 16000
    assert govde["system"] == ur.sistem_istemi()
    assert govde["messages"][0]["role"] == "user"
    assert govde["output_config"] == {"effort": "high"}
    assert not {"temperature", "top_p", "top_k"} & set(govde)
    rows = satirlar(_gecici_db)
    assert len(rows) == 1
    r = rows[0]
    assert (r["saglayici"], r["model"], r["amac"], r["karakter_id"]) == (
        "anthropic", "claude-opus-5-5", "kart_uretimi", "k-a")
    assert (r["input_tokens"], r["output_tokens"], r["basari"]) == (3000, 2500, 1)


def test_anthropic_anahtar_yoksa_acik_hata(monkeypatch, girdi):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    with pytest.raises(SaglayiciHatasi, match="ANTHROPIC_API_KEY"):
        kart_uret(girdi, AnthropicSaglayici("claude-opus-5-5"), "k")


def test_anthropic_http_hatasi_kaydedilir(monkeypatch, girdi, _gecici_db):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")

    def urlopen(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, 400, "Bad", {}, io.BytesIO(b'{"error":"kotu"}'))
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    with pytest.raises(SaglayiciHatasi, match="HTTP 400"):
        kart_uret(girdi, AnthropicSaglayici("claude-opus-5-5"), "k")
    r = satirlar(_gecici_db)[0]
    assert r["basari"] == 0 and "HTTP 400" in r["hata"]


def test_anthropic_ret(monkeypatch, girdi):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    _sahte_urlopen(monkeypatch, {"model": "m", "stop_reason": "refusal", "content": [],
                                 "usage": {"input_tokens": 1, "output_tokens": 0}}, [])
    with pytest.raises(SaglayiciHatasi, match="reddetti"):
        kart_uret(girdi, AnthropicSaglayici("claude-opus-5-5"), "k")


def test_ollama_istek_ve_kayit(monkeypatch, girdi, _gecici_db):
    yanit = {"model": "qwen2.5:7b", "message": {"role": "assistant",
             "content": json.dumps(ornek_kart_verisi(girdi))}, "done": True,
             "total_duration": 2_000_000_000, "prompt_eval_count": 4000, "eval_count": 1800}
    yakala = []
    _sahte_urlopen(monkeypatch, yanit, yakala)
    sonuc = kart_uret(girdi, OllamaSaglayici("qwen2.5:7b"), "k-o", deney_id="D1")
    assert sonuc.basarili
    istek = yakala[0]
    assert istek.full_url == "http://localhost:11434/api/chat"
    govde = json.loads(istek.data)
    assert govde["stream"] is False and govde["options"]["num_ctx"] == 16384
    assert govde["options"]["num_predict"] == ur.CIKTI_PAYI == 4096
    assert govde["format"] == ur.kart_semasi(girdi)
    assert govde["messages"][0] == {"role": "system", "content": ur.sistem_istemi()}
    r = satirlar(_gecici_db)[0]
    assert (r["saglayici"], r["amac"], r["karakter_id"], r["deney_id"]) == (
        "ollama", "kart_uretimi", "k-o", "D1")
    assert (r["input_tokens"], r["output_tokens"], r["sure_ms"]) == (4000, 1800, 2000.0)


# ---------------------------------------------------------------- CLI

def test_cli_girdi(capsys):
    assert kart_main(["girdi", *DOGUM_ARGS]) == 0
    cikti = capsys.readouterr().out
    d = json.loads(cikti)
    assert d["cinsiyet"] is None and d["yas"] == 34
    for yasak in ("1990", "41.02", "Europe"):
        assert yasak not in cikti


def test_cli_girdi_istem(capsys):
    assert kart_main(["girdi", *DOGUM_ARGS, "--cinsiyet", "kadın", "--istem"]) == 0
    cikti = capsys.readouterr().out
    assert "=== SİSTEM ===" in cikti and '"kadın"' in cikti
    for yasak in ("1990", "41.02", "Europe", "Istanbul"):
        assert yasak not in cikti


def test_cli_denetle(tmp_path, girdi, capsys):
    yol = kart_kaydet(kart_uret(girdi, SahteSaglayici([json.dumps(ornek_kart_verisi(girdi))]), "k"),
                      tmp_path)
    assert kart_main(["denetle", str(yol)]) == 0
    assert "geçti" in capsys.readouterr().out
    v = json.loads(yol.read_text(encoding="utf-8"))
    v["kart"]["hayat_zaman_cizelgesi"][0]["yas"] = 60
    yol.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    assert kart_main(["denetle", str(yol)]) == 1
    assert "mevcut yaştan" in capsys.readouterr().out
    # çıplak kart, girdi yok: yalnız şema
    ciplak = tmp_path / "ciplak.json"
    ciplak.write_text(json.dumps(ornek_kart_verisi(girdi), ensure_ascii=False), encoding="utf-8")
    assert kart_main(["denetle", str(ciplak)]) == 3  # girdisiz: anlamsal denetim yapılmadı
    assert "girdi yok" in capsys.readouterr().err


def test_cli_num_ctx(monkeypatch, tmp_path, girdi):
    yanit = {"model": "m", "message": {"content": json.dumps(ornek_kart_verisi(girdi))},
             "done": True, "prompt_eval_count": 1, "eval_count": 1}
    for arg, beklenen in ((["--num-ctx", "24576"], 24576), ([], 16384)):
        yakala = []
        _sahte_urlopen(monkeypatch, yanit, yakala)
        kod = kart_main(["uret", *DOGUM_ARGS, "--saglayici", "ollama", "--model", "m",
                         "--karakter-id", f"nc{beklenen}", "--klasor", str(tmp_path), *arg])
        assert kod == 0
        assert json.loads(yakala[0].data)["options"]["num_ctx"] == beklenen


def test_cli_uret_sahte_ollama(monkeypatch, tmp_path, girdi, capsys):
    yanit = {"model": "qwen2.5:7b", "message": {"content": json.dumps(ornek_kart_verisi(girdi))},
             "done": True, "prompt_eval_count": 1, "eval_count": 1}
    _sahte_urlopen(monkeypatch, yanit, [])
    kod = kart_main(["uret", *DOGUM_ARGS, "--cinsiyet", "kadın", "--saglayici", "ollama",
                     "--model", "qwen2.5:7b", "--karakter-id", "cli1", "--klasor", str(tmp_path)])
    assert kod == 0
    assert "GEÇTİ" in capsys.readouterr().out
    assert (tmp_path / "cli1.json").exists()


# ---------------------------------------------------------------- tur 3: bağlam, kesilme, ağ hataları

def test_yeniden_denemede_gecmis_birikmez(girdi):
    s = SahteSaglayici(["bozuk-1", "bozuk-2", "bozuk-3", "bozuk-4"])
    sonuc = kart_uret(girdi, s, "kb", deneme=3)
    assert not sonuc.basarili and len(s.cagrilar) == 4
    ilk_istem = s.cagrilar[0][1][0]["content"]
    for i in (1, 2, 3):
        _, mesajlar, _ = s.cagrilar[i]
        assert [m["role"] for m in mesajlar] == ["user", "assistant", "user"]
        assert mesajlar[0]["content"] == ilk_istem
        assert mesajlar[1]["content"] == f"bozuk-{i}"  # yalnız SON yanıt
        assert "JSON ayrıştırılamadı" in mesajlar[2]["content"]


def test_bos_yanit_gecmise_bos_asistan_mesaji_koymaz(girdi):
    s = SahteSaglayici(["", json.dumps(ornek_kart_verisi(girdi))])
    assert kart_uret(girdi, s, "kb2").basarili
    assert s.cagrilar[1][1][1]["content"].strip()


def test_kart_uret_kesilen_yaniti_hata_sayar_ve_ayristirmaz(girdi, monkeypatch):
    class Kesici(SahteSaglayici):
        def uret(self, sistem, mesajlar, **kw):
            self.cagrilar.append((sistem, [dict(m) for m in mesajlar], None))
            if len(self.cagrilar) == 1:
                raise ur.KesildiHatasi("kesildi-test", '{"kimlik_ozeti": "yarım')
            return json.dumps(ornek_kart_verisi(girdi))

    ayristirma = []
    gercek = ur.json_ayikla
    monkeypatch.setattr(ur, "json_ayikla", lambda m: (ayristirma.append(m), gercek(m))[1])
    s = Kesici([])
    sonuc = kart_uret(girdi, s, "kk")
    assert sonuc.basarili and sonuc.meta["deneme_sayisi"] == 2
    assert sonuc.meta["deneme_hatalari"][0][0].startswith("yanıt kesildi")
    assert ayristirma == [json.dumps(ornek_kart_verisi(girdi))]  # kesik metin ayrıştırılmadı
    assert s.cagrilar[1][1][1]["content"] == '{"kimlik_ozeti": "yarım'


def test_ollama_done_reason_length_kesildi(monkeypatch, girdi):
    _sahte_urlopen(monkeypatch, {"model": "m", "message": {"content": '{"a": '}, "done": True,
                                 "done_reason": "length", "prompt_eval_count": 1, "eval_count": 1}, [])
    with pytest.raises(ur.KesildiHatasi, match="kesildi") as e:
        OllamaSaglayici("m").uret("s", [{"role": "user", "content": "x"}])
    assert e.value.yanit == '{"a": '
    # kart_uret ölümcül saymaz
    sonuc = kart_uret(girdi, OllamaSaglayici("m"), "kol", deneme=1)
    assert not sonuc.basarili and sonuc.meta["deneme_sayisi"] == 2
    assert all(h[0].startswith("yanıt kesildi") for h in sonuc.meta["deneme_hatalari"])


def test_anthropic_max_tokens_kesildi(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    _sahte_urlopen(monkeypatch, {"model": "m", "stop_reason": "max_tokens",
                                 "content": [{"type": "text", "text": '{"a"'}],
                                 "usage": {"input_tokens": 1, "output_tokens": 1}}, [])
    with pytest.raises(ur.KesildiHatasi, match="max_tokens") as e:
        AnthropicSaglayici("m").uret("s", [{"role": "user", "content": "x"}])
    assert e.value.yanit == '{"a"'


def test_ollama_varsayilan_num_ctx():
    assert OllamaSaglayici("m").num_ctx == 16384


def test_ollama_baglam_siniri_tam_sinirda_gecer_bir_fazlasi_hata(monkeypatch):
    sag = OllamaSaglayici("m", num_ctx=8192)
    sinir = 8192 - ur.CIKTI_PAYI  # izin verilen en çok tahmini girdi tokenı
    # sistem "" ; tahmin = karakter // 3
    tam = "a" * (sinir * 3)
    fazla = "a" * (sinir * 3 + 3)  # tahmin = sinir + 1
    assert ur.tahmini_token("", [{"content": tam}]) == sinir
    assert ur.tahmini_token("", [{"content": fazla}]) == sinir + 1
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(
        urllib.error.URLError("x")))
    with pytest.raises(SaglayiciHatasi, match="bağlantı"):  # sınırda geçer, ağa çıkılır
        sag.uret("", [{"role": "user", "content": tam}])
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    with pytest.raises(SaglayiciHatasi, match="--num-ctx") as e:
        sag.uret("", [{"role": "user", "content": fazla}])
    assert str(sinir + 1) in str(e.value) and str(ur.CIKTI_PAYI) in str(e.value) \
        and "8192" in str(e.value)


def test_ollama_baglam_esigi_uyarisi(monkeypatch):
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    buyuk = "a" * 30000  # ~10000 token + 4096 > 8192
    with pytest.raises(SaglayiciHatasi, match="num_ctx"):
        OllamaSaglayici("m", num_ctx=8192).uret("s", [{"role": "user", "content": buyuk}])
    # eşik altı: ağa çıkılır
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(
        urllib.error.URLError("x")))
    with pytest.raises(SaglayiciHatasi, match="bağlantı"):
        OllamaSaglayici("m").uret("s", [{"role": "user", "content": "kısa"}])


def test_tipik_yeniden_deneme_istemi_varsayilan_num_ctx_icinde(girdi):
    mesajlar = [{"role": "user", "content": ur.kullanici_istemi(girdi)},
                {"role": "assistant", "content": json.dumps(ornek_kart_verisi(girdi))},
                {"role": "user", "content": ur.duzeltme_istemi(["x"] * 5)}]
    assert ur.tahmini_token(ur.sistem_istemi(), mesajlar) + ur.CIKTI_PAYI <= OllamaSaglayici("m").num_ctx


@pytest.mark.parametrize("istisna", [
    urllib.error.URLError("bağlantı reddedildi"),
    TimeoutError("zaman aşımı"),
    ConnectionResetError("sıfırlandı"),
    urllib.error.HTTPError("http://x", 500, "Hata", {}, io.BytesIO(b"{}")),
])
@pytest.mark.parametrize("sag", ["ollama", "anthropic"])
def test_ag_hatalari_saglayici_hatasina_sarilir(monkeypatch, istisna, sag):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "gizli-anahtar-123")

    def urlopen(istek, timeout=None):
        raise istisna
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    s = OllamaSaglayici("m") if sag == "ollama" else AnthropicSaglayici("m")
    with pytest.raises(SaglayiciHatasi) as e:
        s.uret("s", [{"role": "user", "content": "x"}])
    assert "gizli-anahtar-123" not in str(e.value) and "x-api-key" not in str(e.value).lower()


@pytest.mark.parametrize("sag", ["ollama", "anthropic"])
def test_bozuk_json_yaniti_saglayici_hatasi(monkeypatch, sag):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: _Yanit(b"<html>502</html>"))
    s = OllamaSaglayici("m") if sag == "ollama" else AnthropicSaglayici("m")
    with pytest.raises(SaglayiciHatasi, match="JSON değil"):
        s.uret("s", [{"role": "user", "content": "x"}])


def test_anthropic_http_hata_govdesinden_yalniz_type_ve_message(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-gizli")
    govde = {"type": "error", "error": {"type": "invalid_request_error", "message": "kotu istek sk-gizli"},
             "headers_echo": {"x-api-key": "sk-gizli"}, "request_id": "ham-alan"}

    def urlopen(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, 400, "Bad", {}, io.BytesIO(json.dumps(govde).encode()))
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    with pytest.raises(SaglayiciHatasi) as e:
        AnthropicSaglayici("m").uret("s", [{"role": "user", "content": "x"}])
    m = str(e.value)
    assert "HTTP 400" in m and "invalid_request_error" in m and "kotu istek" in m
    assert "sk-gizli" not in m and "headers_echo" not in m and "ham-alan" not in m


def test_anthropic_http_hata_govdesi_json_degilse_ham_yazilmaz(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")

    def urlopen(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, 502, "Bad", {}, io.BytesIO(b"<html>x-api-key: x</html>"))
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    with pytest.raises(SaglayiciHatasi) as e:
        AnthropicSaglayici("m").uret("s", [{"role": "user", "content": "x"}])
    assert str(e.value) == "Anthropic HTTP 502"


# ---------------------------------------------------------------- tur 3: üzerine yazma

def test_kart_kaydet_var_olani_ezmez(girdi, tmp_path):
    sonuc = kart_uret(girdi, SahteSaglayici([json.dumps(ornek_kart_verisi(girdi))]), "ezme")
    yol = kart_kaydet(sonuc, tmp_path)
    ilk = yol.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        kart_kaydet(sonuc, tmp_path)
    assert yol.read_text(encoding="utf-8") == ilk
    sonuc.meta["deney_id"] = "yeni"
    kart_kaydet(sonuc, tmp_path, uzerine_yaz=True)
    assert json.loads(yol.read_text(encoding="utf-8"))["meta"]["deney_id"] == "yeni"


def _cli_uret(tmp_path, *ek, kid="cli2"):
    return kart_main(["uret", *DOGUM_ARGS, "--saglayici", "ollama", "--model", "m",
                      "--karakter-id", kid, "--klasor", str(tmp_path), *ek])


def test_cli_var_olan_kart_icin_cagri_yapmadan_hata(monkeypatch, tmp_path, girdi, capsys):
    (tmp_path / "cli2.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    assert _cli_uret(tmp_path) == 2
    err = capsys.readouterr().err
    assert "zaten var" in err and "--uzerine-yaz" in err and "Traceback" not in err
    assert (tmp_path / "cli2.json").read_text(encoding="utf-8") == "{}"
    yanit = {"model": "m", "message": {"content": json.dumps(ornek_kart_verisi(girdi))},
             "done": True, "prompt_eval_count": 1, "eval_count": 1}
    monkeypatch.undo()
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "o.sqlite"))
    _sahte_urlopen(monkeypatch, yanit, [])
    assert _cli_uret(tmp_path, "--uzerine-yaz") == 0
    assert json.loads((tmp_path / "cli2.json").read_text(encoding="utf-8"))["basarili"] is True


def test_cli_ag_hatasi_turkce_hata_kodu_2(monkeypatch, tmp_path, capsys):
    def urlopen(istek, timeout=None):
        raise urllib.error.URLError("bağlantı reddedildi")
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    assert _cli_uret(tmp_path, kid="cli3") == 2
    err = capsys.readouterr().err
    assert "Hata:" in err and "bağlantı" in err and "Traceback" not in err
    assert not (tmp_path / "cli3.json").exists()


def test_cli_negatif_deneme_kod_2(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    assert _cli_uret(tmp_path, "--deneme", "-1", kid="cli4") == 2
    err = capsys.readouterr().err
    assert "deneme" in err and "Traceback" not in err


def test_cli_gecersiz_karakter_id_kod_2(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    assert _cli_uret(tmp_path, kid="../kaç") == 2
    assert "karakter_id" in capsys.readouterr().err


# ---------------------------------------------------------------- kontrolcü düzeltmeleri

def test_ollama_http_hata_govdesinden_yalniz_error(monkeypatch):
    govde = {"error": "model 'x' bulunamadı", "baska": "ham-alan", "headers": {"x-api-key": "gizli"}}

    def urlopen(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, 404, "NF", {}, io.BytesIO(json.dumps(govde).encode()))
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    with pytest.raises(SaglayiciHatasi) as e:
        OllamaSaglayici("x").uret("s", [{"role": "user", "content": "x"}])
    m = str(e.value)
    assert "HTTP 404" in m and "bulunamadı" in m
    assert "ham-alan" not in m and "gizli" not in m


def test_ollama_http_hata_govdesi_json_degilse_ham_yazilmaz(monkeypatch):
    def urlopen(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, 500, "x", {}, io.BytesIO(b"<html>sir</html>"))
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    with pytest.raises(SaglayiciHatasi) as e:
        OllamaSaglayici("x").uret("s", [{"role": "user", "content": "x"}])
    assert str(e.value) == "Ollama HTTP 500"


@pytest.mark.parametrize("sag", ["ollama", "anthropic"])
def test_olcer_yanit_ayristirma_hatasi_saglayici_hatasina_cevrilir(monkeypatch, sag):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    # JSON geçerli ama ölçerin beklediği alanlar yok -> ölçer KeyError vb. fırlatabilir.
    def urlopen(istek, timeout=None):
        return _Yanit(json.dumps({"beklenmeyen": 1}).encode())
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)

    def patla(_):
        raise KeyError("usage")
    monkeypatch.setitem(_sarm._AYRISTIRICI, sag, patla)
    s = OllamaSaglayici("m") if sag == "ollama" else AnthropicSaglayici("m")
    with pytest.raises(SaglayiciHatasi, match="beklenen biçimde değil"):
        s.uret("s", [{"role": "user", "content": "x"}])


def test_cli_olcer_ayristirma_hatasi_traceback_gostermez(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: _Yanit(b'{"x": 1}'))

    def patla(_):
        raise KeyError("usage")
    monkeypatch.setitem(_sarm._AYRISTIRICI, "ollama", patla)
    assert _cli_uret(tmp_path, kid="cli4") == 2
    err = capsys.readouterr().err
    assert "Hata:" in err and "Traceback" not in err


def test_basarisiz_uretim_basarisiz_json_olarak_kaydedilir(girdi, tmp_path):
    from kart.uretici import kart_yolu
    sonuc = kart_uret(girdi, SahteSaglayici(["bozuk"] * 2), "bs", deneme=1)
    assert not sonuc.basarili
    yol = kart_kaydet(sonuc, tmp_path)
    assert yol.name == "bs.basarisiz.json" and yol == kart_yolu("bs", tmp_path, basarisiz=True)
    assert not (tmp_path / "bs.json").exists()
    assert json.loads(yol.read_text(encoding="utf-8"))["basarili"] is False
    kart_kaydet(sonuc, tmp_path)  # başarısız kayıt yeniden denemede yenilenir, hata vermez


def test_basarili_kart_json_ve_basarisiz_kaydi_ezmez(girdi, tmp_path):
    iyi = kart_uret(girdi, SahteSaglayici([json.dumps(ornek_kart_verisi(girdi))]), "bk")
    yol = kart_kaydet(iyi, tmp_path)
    assert yol.name == "bk.json"
    kotu = kart_uret(girdi, SahteSaglayici(["bozuk"]), "bk", deneme=0)
    kart_kaydet(kotu, tmp_path)
    assert json.loads(yol.read_text(encoding="utf-8"))["basarili"] is True  # kart dokunulmadı
    assert (tmp_path / "bk.basarisiz.json").exists()


def test_cli_basarisiz_uretim_basarisiz_json(monkeypatch, tmp_path, capsys):
    yanit = {"model": "m", "message": {"content": "bozuk"}, "done": True,
             "prompt_eval_count": 1, "eval_count": 1}
    _sahte_urlopen(monkeypatch, yanit, [])
    assert _cli_uret(tmp_path, "--deneme", "0", kid="cli5") == 1
    assert (tmp_path / "cli5.basarisiz.json").exists() and not (tmp_path / "cli5.json").exists()
    assert "KALDI" in capsys.readouterr().out


# ---------------------------------------------------------------- kart düzeltmeleri, tur 2

@pytest.mark.parametrize("sag", ["ollama", "anthropic"])
@pytest.mark.parametrize("ham", [b"null", b"[]", b'"s"', b"3"])
def test_200_nesne_olmayan_json_saglayici_hatasi(monkeypatch, sag, ham):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: _Yanit(ham))
    s = OllamaSaglayici("m") if sag == "ollama" else AnthropicSaglayici("m")
    with pytest.raises(SaglayiciHatasi, match="JSON nesnesi değil"):
        s.uret("s", [{"role": "user", "content": "x"}])


@pytest.mark.parametrize("sag,govde", [
    ("ollama", {"message": "abc"}),
    ("ollama", {"message": {"content": 5}}),
    ("anthropic", {"content": ["a"], "usage": {"input_tokens": 1, "output_tokens": 1}}),
    ("anthropic", {"content": "abc", "usage": {"input_tokens": 1, "output_tokens": 1}}),
    ("anthropic", {"content": [{"type": "text", "text": 3}], "usage": {"input_tokens": 1}}),
])
def test_yanit_alani_beklenmeyen_tip_saglayici_hatasi(monkeypatch, sag, govde):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: _Yanit(json.dumps(govde).encode()))
    s = OllamaSaglayici("m") if sag == "ollama" else AnthropicSaglayici("m")
    with pytest.raises(SaglayiciHatasi, match="beklenen biçimde değil"):
        s.uret("s", [{"role": "user", "content": "x"}])


def test_olcer_db_yazma_hatasi_ayri_mesaj(monkeypatch):
    import sqlite3
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: _Yanit(
        json.dumps({"message": {"content": "x"}}).encode()))

    def kaydet_patla(**kw):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(_sarm, "kaydet", kaydet_patla)
    with pytest.raises(SaglayiciHatasi) as e:
        OllamaSaglayici("m").uret("s", [{"role": "user", "content": "x"}])
    assert "ölçer kaydı yazılamadı" in str(e.value) and "beklenen biçimde değil" not in str(e.value)


@pytest.mark.parametrize("hata", [{"code": 1}, ["x"], 5])
def test_ollama_error_str_degilse_yalniz_http_kod(monkeypatch, hata):
    def urlopen(istek, timeout=None):
        raise urllib.error.HTTPError(istek.full_url, 500, "x", {}, io.BytesIO(json.dumps({"error": hata}).encode()))
    monkeypatch.setattr(ur.urllib.request, "urlopen", urlopen)
    with pytest.raises(SaglayiciHatasi) as e:
        OllamaSaglayici("x").uret("s", [{"role": "user", "content": "x"}])
    assert str(e.value) == "Ollama HTTP 500"


def test_basarisiz_ile_biten_karakter_id_reddedilir(girdi, tmp_path):
    with pytest.raises(ValueError, match="basarisiz"):
        ur.kart_yolu("a.basarisiz", tmp_path)
    with pytest.raises(ValueError, match="basarisiz"):
        ur.kart_yolu("a.basarisiz", tmp_path, basarisiz=True)
    assert ur.kart_yolu("a.basarisiz2", tmp_path).name == "a.basarisiz2.json"


@pytest.mark.parametrize("kimlik", ["a.BASARISIZ", "a.Basarisiz", "a.basarIsiz"])
def test_basarisiz_ile_biten_karakter_id_harf_farkiyla_da_reddedilir(kimlik, tmp_path):
    """Windows/NTFS harfe duyarsız: 'a.BASARISIZ.json' ile 'a.basarisiz.json' aynı dosyadır."""
    with pytest.raises(ValueError, match="basarisiz"):
        ur.kart_yolu(kimlik, tmp_path)


def test_cli_basarisiz_ile_biten_karakter_id_kod_2(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ur.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ağa çıkıldı"))
    assert _cli_uret(tmp_path, kid="a.basarisiz") == 2
    assert "karakter_id" in capsys.readouterr().err


def test_istem_zodyak_ve_yildiz_haritasini_yasaklar_ve_surum():
    s = ur.sistem_istemi()
    assert "zodyak" in s and "yıldız haritası" in s
    assert ur.ISTEM_SURUMU == "kart-istem-4"
