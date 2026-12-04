"""Ortak fixture'lar: bağımsız referans (skyfield + JPL DE421)."""

from __future__ import annotations

from pathlib import Path

import pytest

DATA_DIR = Path(__file__).parent / "data"
DE421 = DATA_DIR / "de421.bsp"


@pytest.fixture(scope="session")
def jpl():
    """(skyfield timescale, DE421 kernel). Dosya yoksa test başarısız olur (atlanmaz)."""
    from skyfield.api import Loader, load_file

    if not DE421.exists():
        pytest.fail(f"{DE421} yok; JPL DE421 indirilmeden bağımsız doğrulama yapılamaz.")
    loader = Loader(str(DATA_DIR), verbose=False)
    return loader.timescale(), load_file(str(DE421))
