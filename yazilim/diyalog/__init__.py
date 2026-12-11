"""diyalog: sabit kart + günlük durum + olay belleği + ilişki ile karakter diyaloğu (Aşama 2, YYI-1046).

İki kart koşulu: "harita" (varsayılan; doğum haritasının sıkı metni istemde, model kendisi yorumlar)
ve "persona" (eski LLM persona kartı, karşılaştırma). Tetik koşulu (`Kosul.tetik`, `diyalog.tetik`):
mesajın/günün dokunduğu ham harita satırları son mesajın önüne yeniden verilir. Ruh hâli ve ilişki sözel olarak girer. Sağlayıcılar: Ollama,
Anthropic (ham HTTP) ve deterministik Sahte. Ana kayıt SQLite (`bellek.depo`); her gerçek LLM
çağrısı ölçere amac="diyalog" ile yazılır.
"""

from .dongu import Oturum, TurKaydi, tur_seed
from .istem import (
    ISTEM_SURUMU,
    NUM_CTX_VARSAYILAN,
    Istem,
    IstemTasmasi,
    Kosul,
    harita_metni,
    istem_kur,
    kart_metni,
    varsayilan_num_ctx,
)
from .karakter import (
    KarakterKaydi,
    karakter_ekle,
    karakter_yukle,
    kart_hash,
    kart_oku,
    kart_turu_bul,
    yas_hesapla,
)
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
from .tetik import Tetik, konu_bul, tetik_sec
from .uyaran import sinifla

__all__ = [
    "AnthropicDiyalog",
    "DiyalogYaniti",
    "ISTEM_SURUMU",
    "NUM_CTX_VARSAYILAN",
    "Istem",
    "IstemTasmasi",
    "KarakterKaydi",
    "Kosul",
    "OllamaDiyalog",
    "Oturum",
    "SahteDiyalog",
    "Senaryo",
    "Tetik",
    "TurKaydi",
    "harita_metni",
    "istem_kur",
    "karakter_ekle",
    "karakter_yukle",
    "kart_hash",
    "kart_metni",
    "kart_oku",
    "kart_turu_bul",
    "konu_bul",
    "saglayici_olustur",
    "senaryo_calistir",
    "senaryo_oku",
    "sinifla",
    "tetik_sec",
    "tur_seed",
    "varsayilan_num_ctx",
    "yanit_ayristir",
    "yanit_semasi",
    "yas_hesapla",
]
