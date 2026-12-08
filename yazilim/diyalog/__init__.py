"""diyalog: sabit kart + günlük durum + olay belleği + ilişki ile karakter diyaloğu (Aşama 2, YYI-1046).

İstem kurucu haritayı hiç almaz; ruh hâli ve ilişki sözel olarak girer. Sağlayıcılar: Ollama,
Anthropic (ham HTTP) ve deterministik Sahte. Ana kayıt SQLite (`bellek.depo`); her gerçek LLM
çağrısı ölçere amac="diyalog" ile yazılır.
"""

from .dongu import Oturum, TurKaydi, tur_seed
from .istem import ISTEM_SURUMU, Istem, IstemTasmasi, Kosul, istem_kur, kart_metni
from .karakter import KarakterKaydi, karakter_ekle, karakter_yukle, kart_hash, kart_oku
from .saglayici import (
    AnthropicDiyalog,
    DiyalogYaniti,
    OllamaDiyalog,
    SahteDiyalog,
    saglayici_olustur,
    yanit_ayristir,
    yanit_semasi,
)
from .senaryo import Senaryo, senaryo_calistir, senaryo_oku
from .uyaran import sinifla

__all__ = [
    "AnthropicDiyalog",
    "DiyalogYaniti",
    "ISTEM_SURUMU",
    "Istem",
    "IstemTasmasi",
    "KarakterKaydi",
    "Kosul",
    "OllamaDiyalog",
    "Oturum",
    "SahteDiyalog",
    "Senaryo",
    "TurKaydi",
    "istem_kur",
    "karakter_ekle",
    "karakter_yukle",
    "kart_hash",
    "kart_metni",
    "kart_oku",
    "saglayici_olustur",
    "senaryo_calistir",
    "senaryo_oku",
    "sinifla",
    "tur_seed",
    "yanit_ayristir",
    "yanit_semasi",
]
