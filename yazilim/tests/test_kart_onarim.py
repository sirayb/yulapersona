"""Girdiye özel şema (kısıtlı çözümleme) ve alan düzeyinde onarım (ağ yok)."""

from __future__ import annotations

import copy
import io
import json

import pytest

import kart.uretici as ur
from kart.sema import KarakterKarti
from kart.uretici import OllamaSaglayici, kart_uret
from kart_ornek import ornek_girdi, ornek_kart_verisi
from olcer.defter import satirlar


@pytest.fixture(autouse=True)
def _gecici_db(tmp_path, monkeypatch):
    monkeypatch.setenv("OLCER_DB", str(tmp_path / "olcer.sqlite"))
    return tmp_path / "olcer.sqlite"


@pytest.fixture(scope="module")
def girdi():
    return ornek_girdi()


class Sahte:
    saglayici = "diger"
    model = "sahte-1"

    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar)
        self.cagrilar = []  # (sistem, mesajlar, sema, amac)

    def uret(self, sistem, mesajlar, *, karakter_id=None, deney_id=None, sema=None, amac=None):
        self.cagrilar.append((sistem, [dict(m) for m in mesajlar], sema, amac))
        return self.yanitlar.pop(0)


def _kart(girdi, **degisiklik):
    v = ornek_kart_verisi(girdi)
    v.update(degisiklik)
    return v


def _metin_hatali(girdi):
    v = ornek_kart_verisi(girdi)
    v["kimlik_ozeti"] = "Güneş Akrep burcu etkisiyle sakin biridir."
    return v


# ---------------------------------------------------------------- iş A: girdiye özel şema

def test_kart_semasi_dayanak_enum(girdi):
    sema = ur.kart_semasi(girdi)
    beklenen = sorted(girdi.harita.kimlikler())
    tanimlar = [t for t in sema["$defs"].values() if "dayanak" in t["properties"]]
    assert {t["title"] for t in tanimlar} == {"DayanakliMadde", "TepkiKurali"}
    for t in tanimlar:
        assert t["properties"]["dayanak"]["items"] == {"type": "string", "enum": beklenen}


def test_kart_semasi_ozgun_sema_degismez(girdi):
    once = copy.deepcopy(KarakterKarti.model_json_schema())
    ur.kart_semasi(girdi)
    assert KarakterKarti.model_json_schema() == once
    assert "enum" not in json.dumps(once["$defs"]["TepkiKurali"]["properties"]["dayanak"])


def test_sistem_istemi_sabit_enum_yalniz_formatta(girdi):
    assert "enum" not in ur.sistem_istemi()
    assert ur.sistem_istemi() == ur.sistem_istemi()
    assert ur.sema_json() == json.dumps(KarakterKarti.model_json_schema(), ensure_ascii=False, sort_keys=True)


class _Yanit(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _sahte_urlopen(monkeypatch, govdeler, yakala):
    def urlopen(istek, timeout=None):
        yakala.append(json.loads(istek.data))
        return _Yanit(json.dumps({"model": "m", "done": True,
                                  "message": {"role": "assistant", "content": govdeler.pop(0)},
                                  "prompt_eval_count": 10, "eval_count": 5,
                                  "total_duration": 1_000_000_000}).encode())
    monkeypatch.setattr("urllib.request.urlopen", urlopen)


def test_ollama_format_girdiye_ozel_sema(monkeypatch, girdi):
    yakala = []
    _sahte_urlopen(monkeypatch, [json.dumps(ornek_kart_verisi(girdi))], yakala)
    assert kart_uret(girdi, OllamaSaglayici("m"), "k").basarili
    assert yakala[0]["format"] == ur.kart_semasi(girdi)
    assert yakala[0]["messages"][0]["content"] == ur.sistem_istemi()


def test_ollama_sema_ile_false_json(monkeypatch, girdi):
    yakala = []
    _sahte_urlopen(monkeypatch, [json.dumps(ornek_kart_verisi(girdi))], yakala)
    kart_uret(girdi, OllamaSaglayici("m", sema_ile=False), "k")
    assert yakala[0]["format"] == "json"


def test_anthropic_govdesi_sema_icermez(girdi):
    g = ur.AnthropicSaglayici("m").istek_govdesi("s", [{"role": "user", "content": "x"}])
    assert "format" not in g and "sema" not in g


# ---------------------------------------------------------------- iş B: onarım

def test_metin_hatasi_onarimla_duzelir(girdi):
    s = Sahte([json.dumps(_metin_hatali(girdi), ensure_ascii=False),
               json.dumps({"kimlik_ozeti": "Sakin ve sabırlı biridir."}, ensure_ascii=False)])
    sonuc = kart_uret(girdi, s, "k1", deneme=2)
    assert sonuc.basarili
    assert sonuc.kart.kimlik_ozeti == "Sakin ve sabırlı biridir."
    # diğer alanlar korunur
    assert sonuc.kart.motivasyonlar[0].metin == ornek_kart_verisi(girdi)["motivasyonlar"][0]["metin"]
    assert sonuc.meta["deneme_sayisi"] == 2
    assert sonuc.meta["deneme_turleri"] == ["uretim", "onarim"]
    assert sonuc.meta["deneme_hata_sayilari"] == [1, 0]
    # üretim: girdiye özel şema, onarım: küçük istem, onarım şeması, ayrı amaç
    sistem, mesajlar, sema, amac = s.cagrilar[0]
    assert sema == ur.kart_semasi(girdi) and amac is None
    sistem2, mesajlar2, sema2, amac2 = s.cagrilar[1]
    assert amac2 == "kart_onarim"
    assert sema2 == ur.onarim_semasi(["kimlik_ozeti"])
    assert sema2["required"] == ["kimlik_ozeti"]
    assert len(mesajlar2) == 1 and "Akrep burcu" in mesajlar2[0]["content"]
    assert "kimlik_ozeti" in mesajlar2[0]["content"]
    tum = sistem2 + mesajlar2[0]["content"]
    assert len(tum) < 2500 and "tepki_kurallari" not in tum and "konusma_ornekleri" not in tum
    assert girdi.model_dump_json(indent=1) not in tum


def test_yama_dogru_alana_iner(girdi):
    v = ornek_kart_verisi(girdi)
    v["tepki_kurallari"][3]["tepki"] = "O zaman Ay Kova'da gibi davranır"
    v["uslup"]["sik_ifadeler"][1] = "Gezegenler hizalandı"
    v["konusma_ornekleri"][0]["replik"] = "Yükselen burcum sağ olsun."
    s = Sahte([json.dumps(v, ensure_ascii=False),
               json.dumps({"tepki_kurallari[3].tepki": "O zaman sakin kalır",
                           "uslup.sik_ifadeler[1]": "Bir de şuna bakalım",
                           "konusma_ornekleri[0].replik": "Teşekkürler, iyiyim."}, ensure_ascii=False)])
    sonuc = kart_uret(girdi, s, "k2")
    assert sonuc.basarili
    assert sonuc.kart.tepki_kurallari[3].tepki == "O zaman sakin kalır"
    assert sonuc.kart.uslup.sik_ifadeler == ["Bir başka", "Bir de şuna bakalım"][:0] or \
        sonuc.kart.uslup.sik_ifadeler[1] == "Bir de şuna bakalım"
    assert sonuc.kart.uslup.sik_ifadeler[0] == v["uslup"]["sik_ifadeler"][0]
    assert sonuc.kart.konusma_ornekleri[0].replik == "Teşekkürler, iyiyim."
    assert sonuc.kart.tepki_kurallari[2].tepki == v["tepki_kurallari"][2]["tepki"]
    assert set(s.cagrilar[1][2]["required"]) == {
        "tepki_kurallari[3].tepki", "uslup.sik_ifadeler[1]", "konusma_ornekleri[0].replik"}


def test_kopya_kosul_kosul_alani_onarilir(girdi):
    v = ornek_kart_verisi(girdi)
    v["tepki_kurallari"][5]["kosul"] = v["tepki_kurallari"][1]["kosul"]
    s = Sahte([json.dumps(v, ensure_ascii=False),
               json.dumps({"tepki_kurallari[5].kosul": "Eğer biri ona yalan söylerse"},
                          ensure_ascii=False)])
    sonuc = kart_uret(girdi, s, "k3")
    assert sonuc.basarili and s.cagrilar[1][3] == "kart_onarim"
    assert sonuc.kart.tepki_kurallari[5].kosul == "Eğer biri ona yalan söylerse"
    assert list(s.cagrilar[1][2]["properties"]) == ["tepki_kurallari[5].kosul"]


def test_onarim_basarisizsa_sinira_kadar_devam(girdi):
    kotu = json.dumps(_metin_hatali(girdi), ensure_ascii=False)
    hala_kotu = json.dumps({"kimlik_ozeti": "Akrep burcu hâlâ burada."}, ensure_ascii=False)
    s = Sahte([kotu, hala_kotu, "bozuk json", hala_kotu])
    sonuc = kart_uret(girdi, s, "k4", deneme=3)
    assert not sonuc.basarili and sonuc.kart is None
    assert len(s.cagrilar) == 4  # 1 + deneme
    assert sonuc.meta["deneme_turleri"] == ["uretim", "onarim", "onarim", "onarim"]
    assert [c[3] for c in s.cagrilar] == [None, "kart_onarim", "kart_onarim", "kart_onarim"]
    assert any("onarım yanıtı kullanılamadı" in h for h in sonuc.meta["deneme_hatalari"][2])
    assert any("astroloji" in h for h in sonuc.hatalar)
    assert json.loads(sonuc.son_yanit)["kimlik_ozeti"] == "Akrep burcu hâlâ burada."


def test_onarim_yamasi_sema_siniri_asarsa_kart_korunur(girdi):
    kotu = json.dumps(_metin_hatali(girdi), ensure_ascii=False)
    s = Sahte([kotu, json.dumps({"kimlik_ozeti": "x" * 900}),
               json.dumps({"kimlik_ozeti": "Sakin biri."})])
    sonuc = kart_uret(girdi, s, "k5")
    assert sonuc.basarili
    assert sonuc.meta["deneme_turleri"] == ["uretim", "onarim", "onarim"]
    assert any("şemaya uymadı" in h for h in sonuc.meta["deneme_hatalari"][1])


def test_dayanak_hatasinda_tam_yeniden_uretim(girdi):
    v = ornek_kart_verisi(girdi)
    v["tepki_kurallari"][0]["dayanak"] = ["gezegen:Chiron"]
    s = Sahte([json.dumps(v), json.dumps(ornek_kart_verisi(girdi))])
    sonuc = kart_uret(girdi, s, "k6")
    assert sonuc.basarili and sonuc.meta["deneme_turleri"] == ["uretim", "uretim"]
    assert [c[3] for c in s.cagrilar] == [None, None]
    assert [m["role"] for m in s.cagrilar[1][1]] == ["user", "assistant", "user"]


def test_karisik_hata_dayanak_ve_metin_tam_yeniden_uretim(girdi):
    v = _metin_hatali(girdi)
    v["tepki_kurallari"][0]["dayanak"] = ["gezegen:Chiron"]
    s = Sahte([json.dumps(v, ensure_ascii=False), json.dumps(ornek_kart_verisi(girdi))])
    sonuc = kart_uret(girdi, s, "k7")
    assert sonuc.basarili and sonuc.meta["deneme_turleri"] == ["uretim", "uretim"]


def test_sema_ve_json_hatasinda_tam_yeniden_uretim(girdi):
    kotu = ornek_kart_verisi(girdi)
    kotu["fazladan"] = 1
    s = Sahte(["bozuk", json.dumps(kotu), json.dumps(ornek_kart_verisi(girdi))])
    sonuc = kart_uret(girdi, s, "k8", deneme=2)
    assert sonuc.basarili
    assert sonuc.meta["deneme_turleri"] == ["uretim"] * 3


def test_yas_hatasi_tam_yeniden_uretim(girdi):
    v = ornek_kart_verisi(girdi)
    v["hayat_zaman_cizelgesi"][-1]["yas"] = girdi.yas + 5
    s = Sahte([json.dumps(v), json.dumps(ornek_kart_verisi(girdi))])
    assert kart_uret(girdi, s, "k9").meta["deneme_turleri"] == ["uretim", "uretim"]


def test_deneme_sifirda_onarim_yok(girdi):
    s = Sahte([json.dumps(_metin_hatali(girdi), ensure_ascii=False)])
    sonuc = kart_uret(girdi, s, "k10", deneme=0)
    assert not sonuc.basarili and len(s.cagrilar) == 1


def test_olcer_amac_ayrimi(monkeypatch, girdi, _gecici_db):
    yakala = []
    _sahte_urlopen(monkeypatch, [json.dumps(_metin_hatali(girdi), ensure_ascii=False),
                                 json.dumps({"kimlik_ozeti": "Sakin biri."})], yakala)
    sonuc = kart_uret(girdi, OllamaSaglayici("m", db=_gecici_db), "k-o")
    assert sonuc.basarili
    assert [r["amac"] for r in satirlar(_gecici_db)] == ["kart_uretimi", "kart_onarim"]
    # onarım çağrısı: onarım sistem istemi ve onarım şeması
    assert yakala[1]["format"] == ur.onarim_semasi(["kimlik_ozeti"])
    assert yakala[1]["messages"][0]["content"] == ur._ONARIM_SISTEM
    assert "tepki_kurallari" not in json.dumps(yakala[1]["messages"], ensure_ascii=False)


def test_onarim_istemi_degisince_istem_hash_degisir(monkeypatch):
    h = ur.istem_hash()
    monkeypatch.setattr(ur, "_ONARIM_SISTEM", ur._ONARIM_SISTEM + "x")
    assert ur.istem_hash() != h


def test_kart_kaydet_meta_turleri(girdi, tmp_path):
    s = Sahte([json.dumps(_metin_hatali(girdi), ensure_ascii=False),
               json.dumps({"kimlik_ozeti": "Sakin biri."})])
    sonuc = kart_uret(girdi, s, "k11")
    yol = ur.kart_kaydet(sonuc, tmp_path)
    meta = json.loads(yol.read_text(encoding="utf-8"))["meta"]
    assert meta["deneme_turleri"] == ["uretim", "onarim"]
    assert meta["deneme_hata_sayilari"] == [1, 0]
