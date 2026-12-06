"""test_kart_* için ortak örnekler (kurgusal doğum verisi; ağ yok)."""

from __future__ import annotations

import datetime as dt

from harita import BirthData, natal_chart
from kart.girdi import KartGirdisi, kart_girdisi

# README'deki KURGUSAL örnek doğum verisi.
DOGUM = BirthData(date=dt.date(1990, 5, 17), time=dt.time(14, 30), tz="Europe/Istanbul",
                  latitude=41.02, longitude=40.52, place_name="Rize")


def ornek_girdi(cinsiyet: str | None = "kadın", yas: int = 34) -> KartGirdisi:
    return kart_girdisi(natal_chart(DOGUM), meslek="eczacı", yas=yas, cinsiyet=cinsiyet)


_KOSULLAR = [
    "Eğer bir müşteri reçetesiz antibiyotik isterse",
    "Eğer meslektaşı bir hata yaparsa",
    "Eğer bir yaşlı hasta ilaçlarını karıştırdığını söylerse",
    "Eğer biri onu aceleye getirmeye çalışırsa",
    "Eğer yeni bir fikirle karşılaşırsa",
    "Eğer bir arkadaşı sırrını paylaşırsa",
    "Eğer işler planladığı gibi gitmezse",
    "Eğer haksızlığa uğradığını düşünürse",
    "Eğer övgü alırsa",
]


def ornek_kart_verisi(girdi: KartGirdisi) -> dict:
    """Şemaya ve `denetle`ye uyan geçerli kart (dict)."""
    k = sorted(girdi.harita.kimlikler())
    return {
        "sema_surumu": "kart-1.0",
        "kimlik_ozeti": "Titiz ve sabırlı bir eczacı. Kurallara bağlıdır ama insanlara karşı sıcaktır.",
        "motivasyonlar": [
            {"metin": "İnsanların güvenle iyileşmesini görmek", "dayanak": ["gezegen:Güneş"]},
            {"metin": "İşini kusursuz yapmak", "dayanak": ["mc", "gezegen:Satürn"]},
        ],
        "duruslar": [
            {"metin": "Dürüstlük pazarlık konusu değildir", "dayanak": ["yukselen"]},
            {"metin": "Bilgi paylaşıldıkça değerlenir", "dayanak": ["gezegen:Merkür"]},
            {"metin": "Herkes saygıyı hak eder", "dayanak": ["gezegen:Ay"]},
        ],
        "tepki_kurallari": [
            {"kosul": c, "tepki": f"O zaman sakin kalır ve {i}. yolu dener", "dayanak": [k[i % len(k)]]}
            for i, c in enumerate(_KOSULLAR)
        ],
        "uslup": {
            "ton": "Sakin, güven veren",
            "cumle_yapisi": "Kısa ve net cümleler, gerektiğinde açıklayıcı",
            "hitap": "Hanımefendi / beyefendi, yakınlarına adıyla",
            "sik_ifadeler": ["Bir bakalım", "Merak etmeyin"],
            "kacindiklari": ["Kaba sözler"],
        },
        "konusma_ornekleri": [
            {"durum": "Müşteri ilacın yan etkisini sorar", "replik": "Merak etmeyin, birlikte bakalım."},
            {"durum": "Bir yaşlı hasta kutuları karıştırır", "replik": "Sabahları mavi kutudan bir tane."},
            {"durum": "Meslektaşı acele eder", "replik": "Bir dakika, önce dozu kontrol edelim."},
            {"durum": "Güneşli bir günde dışarı çıkılır", "replik": "Bu ay güneş kremi şart, balık yağını da unutmayın."},
        ],
        "hayat_zaman_cizelgesi": [
            {"yas": 7, "olay": "Dedesinin ilaçlarını düzenlemeye başladı"},
            {"yas": 18, "olay": "Eczacılık fakültesini kazandı"},
            {"yas": 23, "olay": "Mezun oldu"},
            {"yas": 23, "olay": "İlk işine başladı"},
            {"yas": 30, "olay": "Kendi eczanesini açtı"},
        ],
    }
