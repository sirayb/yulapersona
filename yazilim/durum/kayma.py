"""Gün içi kayma: uyaranla değişen anlık PAD.

Δ_t = λ·Δ_{t−1} + U(uyaran);  PAD_anlık = clip(PAD_gün + Δ_t);  gün başında Δ = 0.
"""

from __future__ import annotations

from .kurallar import LAMBDA, UYARAN_ETKISI
from .modeller import PAD, Vektor

SIFIR: Vektor = (0.0, 0.0, 0.0)


def uyaran_etkisi(uyaran: str, pad_gun: PAD) -> Vektor:
    """U(uyaran). Eleştiride D'nin işareti günlük D'nin işaretidir (D_gün = 0 → +)."""
    if uyaran not in UYARAN_ETKISI:
        raise ValueError(f"bilinmeyen uyaran: {uyaran!r}")
    p, a, d = UYARAN_ETKISI[uyaran]
    if uyaran == "elestiri":
        d = abs(d) if pad_gun.d >= 0 else -abs(d)
    return (p, a, d)


def kayma_adim(delta: Vektor, uyaran: str, pad_gun: PAD, lam: float = LAMBDA) -> Vektor:
    u = uyaran_etkisi(uyaran, pad_gun)
    return (lam * delta[0] + u[0], lam * delta[1] + u[1], lam * delta[2] + u[2])


def anlik_pad(pad_gun: PAD, delta: Vektor) -> PAD:
    return PAD.vektorden((pad_gun.p + delta[0], pad_gun.a + delta[1], pad_gun.d + delta[2]))
