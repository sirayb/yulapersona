"""Transit → PAD kural tablosu ve gün içi kayma sabitleri (sürümlü).

Tablo, geleneksel anahtar anlam → duygu sözcüğü → PAD sekizlisi zinciriyle işaretlendi;
büyüklükler TASARIM KARARIDIR ve `python -m durum dagilim` ile ayarlanır. Astrolojinin
doğruluğu iddia edilmez. Bu dosyadaki herhangi bir sayı değişirse KURAL_SURUMU artırılır.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from .modeller import Vektor

KURAL_SURUMU = "pad-kural-2"

# Kalibrasyon hedefleri (`python -m durum dagilim` ve README tek kaynak olarak bunları kullanır;
# hedef değeri değişirse PAD üretimi değişmez, KURAL_SURUMU artmaz).
STD_HEDEF = (0.2, 0.45)   # boyut başına toplam std aralığı
UC_ESIK = 0.9             # |x| > UC_ESIK "uç gün"
UC_ORAN_HEDEF = 0.05      # uç gün oranı üst sınırı

# Açı türü → tablo sütunu.
ACI_SINIFI: Mapping[str, str] = MappingProxyType({
    "trine": "uyumlu",
    "sextile": "uyumlu",
    "square": "gergin",
    "opposition": "gergin",
    "conjunction": "kavusum",
})

# Transit cisim → {sınıf: (P, A, D)}. Düğüm (TrueNode) tabloda yok: h = 0.
TABLO: Mapping[str, Mapping[str, Vektor]] = MappingProxyType({
    "Sun":     MappingProxyType({"uyumlu": (0.2, 0.1, 0.2),  "gergin": (-0.1, 0.2, 0.1),   "kavusum": (0.1, 0.2, 0.2)}),
    "Moon":    MappingProxyType({"uyumlu": (0.3, 0.0, 0.0),  "gergin": (-0.3, 0.2, -0.1),  "kavusum": (0.0, 0.2, 0.0)}),
    "Mercury": MappingProxyType({"uyumlu": (0.1, 0.2, 0.1),  "gergin": (-0.1, 0.3, -0.1),  "kavusum": (0.0, 0.3, 0.0)}),
    "Venus":   MappingProxyType({"uyumlu": (0.4, 0.0, 0.0),  "gergin": (-0.1, 0.1, 0.0),   "kavusum": (0.3, 0.0, 0.0)}),
    "Mars":    MappingProxyType({"uyumlu": (0.1, 0.3, 0.3),  "gergin": (-0.3, 0.4, 0.3),   "kavusum": (0.0, 0.4, 0.3)}),
    "Jupiter": MappingProxyType({"uyumlu": (0.4, 0.1, 0.3),  "gergin": (0.1, 0.2, 0.1),    "kavusum": (0.3, 0.1, 0.2)}),
    "Saturn":  MappingProxyType({"uyumlu": (0.0, -0.2, 0.2), "gergin": (-0.4, -0.3, -0.2), "kavusum": (-0.2, -0.2, 0.0)}),
    "Uranus":  MappingProxyType({"uyumlu": (0.1, 0.3, 0.1),  "gergin": (-0.2, 0.4, -0.2),  "kavusum": (0.0, 0.4, 0.0)}),
    "Neptune": MappingProxyType({"uyumlu": (0.1, -0.2, -0.1), "gergin": (-0.2, -0.2, -0.3), "kavusum": (0.0, -0.2, -0.2)}),
    "Pluto":   MappingProxyType({"uyumlu": (0.1, 0.2, 0.3),  "gergin": (-0.3, 0.3, 0.2),   "kavusum": (-0.1, 0.3, 0.2)}),
})

# h: transit cismin ağırlığı.
TRANSIT_AGIRLIK: Mapping[str, float] = MappingProxyType({
    "Moon": 1.0,
    "Sun": 0.8, "Mercury": 0.8, "Venus": 0.8, "Mars": 0.8,
    "Jupiter": 0.6, "Saturn": 0.6,
    "Uranus": 0.5, "Neptune": 0.5, "Pluto": 0.5,
    "TrueNode": 0.0,
})

# t: natal hedef ağırlığı; listede olmayan hedef NATAL_DIGER.
NATAL_AGIRLIK: Mapping[str, float] = MappingProxyType({
    "Sun": 1.0, "Moon": 1.0,
    "Mercury": 0.7, "Venus": 0.7, "Mars": 0.7,
})
NATAL_DIGER = 0.4

# f: faz ağırlığı (faz bilinmiyorsa 1,0).
FAZ_AGIRLIK: Mapping[str, float] = MappingProxyType({
    "applying": 1.0, "exact": 1.0, "separating": 0.7,
})

# Boyut başına kazanç: PAD_b = tanh(KAZANC[b]·Σ w·v_b). pad-kural-1'de kazanç 1'di ve günlük std
# hedefin altındaydı (P .193, A .140, D .113). pad-kural-2 kazançları
# `python -m durum dagilim --ornek 30 --baslangic 2026-01-01 --bitis 2026-12-31` ile seçildi
# (30 kurgusal doğum × 365 gün): toplam std P .306, A .240, D .297; |x|>0,9 gün oranı P %0,02,
# A %3,35, D %0,42; karakterler arası ort |r| P .148, A .153, D .147. Hedef std ≈ 0,28–0,32 A için
# TUTMADI: A'nın ham toplamı pozitif ortalamalı (ort 0,277), kazanç artınca tanh doyup std ≈ 0,26'da
# düzleşir ve uç oranı hızla büyür (kazanç 3'te %9); 2,5 uç < %5 kuralıyla seçilen en yüksek değerdir.
# Tablonun işaret/oranları değişmedi (A'daki pozitif yanlılık tablo kararıdır; plana bağlı).
KAZANC: Mapping[str, float] = MappingProxyType({"p": 1.7, "a": 2.5, "d": 3.2})

# Günlük taban (baz); ilk dilimde sıfır.
BAZ: Vektor = (0.0, 0.0, 0.0)

# ---------------------------------------------------------------- gün içi kayma

# Δ_t = λ·Δ_{t−1} + U(uyaran)
LAMBDA = 0.7
# Eleştiride D büyüklüğü UYARAN_ETKISI["elestiri"][2]; işareti sign(D_gün) (D_gün = 0 → +).
UYARAN_ETKISI: Mapping[str, Vektor] = MappingProxyType({
    "notr": (0.0, 0.0, 0.0),
    "ovgu": (0.3, 0.1, 0.1),
    "elestiri": (-0.3, 0.2, 0.15),
    "kriz": (-0.2, 0.4, -0.2),
    "gormezden_gelinme": (-0.2, -0.1, -0.1),
})
