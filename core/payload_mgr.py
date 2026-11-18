"""Ładunek znaku wodnego: profile A i B, tryb ``logo`` i tryb ``random``.

Specyfikacja: ``01_PROJECT_ASSUMPTIONS.md`` §3. Ładunek to zawsze wektor ``uint8``
o kształcie ``(n_bits,)`` z wartościami ``{0, 1}``.
"""

import zlib
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

DEFAULT_RANDOM_SEED: int = 42


@dataclass(frozen=True)
class PayloadProfile:
    """Profil ładunku: binarne logo kwadratowe o boku ``side`` pikseli."""

    name: str
    side: int

    @property
    def n_bits(self) -> int:
        """Liczba bitów ładunku (jeden bit na piksel logo)."""
        return self.side * self.side

    @property
    def config_key(self) -> str:
        """Nazwa profilu w ``PLUGIN_CONFIG["supported_profiles"]``."""
        return f"Profile_{self.name}"


PROFILES: dict[str, PayloadProfile] = {
    "A": PayloadProfile(name="A", side=32),
    "B": PayloadProfile(name="B", side=64),
}


def get_profile(name: str) -> PayloadProfile:
    """Zwraca profil po nazwie ``"A"`` / ``"B"`` lub kluczu ``"Profile_A"`` / ``"Profile_B"``.

    Raises:
        ValueError: Nieznany profil.
    """
    key = name.strip().removeprefix("Profile_").upper()
    if key not in PROFILES:
        raise ValueError(f"Nieznany profil ładunku: {name!r}. Dostępne: {', '.join(PROFILES)}.")
    return PROFILES[key]


def load_logo(path: str | Path) -> np.ndarray:
    """Wczytuje plik logo jako obraz szary ``uint8`` w oryginalnym rozmiarze.

    Raises:
        FileNotFoundError: Plik nie istnieje lub nie jest obsługiwanym obrazem.
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku logo: {source}")
    # cv2.imread nie obsługuje na Windows ścieżek spoza ASCII, stąd dekodowanie z bufora.
    gray = cv2.imdecode(np.fromfile(source, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise FileNotFoundError(f"Nie można zdekodować pliku logo: {source}")
    return gray


def logo_to_bits(logo: np.ndarray, profile: PayloadProfile) -> np.ndarray:
    """Zamienia logo na ładunek: skalowanie do boku profilu, binaryzacja Otsu, spłaszczenie wierszami.

    Piksel jaśniejszy od progu Otsu daje bit ``1``.

    Args:
        logo: Obraz szary ``(H, W)`` lub RGB ``(H, W, 3)``, ``uint8``.
        profile: Profil ładunku wyznaczający bok logo.

    Returns:
        Wektor ``uint8`` o kształcie ``(profile.n_bits,)`` z wartościami ``{0, 1}``.
    """
    gray = _as_grayscale(logo)
    resized = cv2.resize(gray, (profile.side, profile.side), interpolation=cv2.INTER_AREA)
    _, binary = cv2.threshold(resized, 0, 1, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary.flatten().astype(np.uint8)


def bits_to_logo(bits: np.ndarray, profile: PayloadProfile) -> np.ndarray:
    """Odtwarza obraz logo ``(side, side)`` z wartościami ``{0, 255}`` z wektora bitów.

    Raises:
        ValueError: Długość wektora różna od ``profile.n_bits`` lub wartości spoza ``{0, 1}``.
    """
    flat = _require_bit_vector(bits, profile.n_bits)
    return (flat.reshape(profile.side, profile.side) * 255).astype(np.uint8)


def random_bits(image_name: str, profile: PayloadProfile, seed: int = DEFAULT_RANDOM_SEED) -> np.ndarray:
    """Generuje deterministyczny ładunek losowy dla danego obrazu.

    Ziarno generatora to ``[seed, crc32(rdzeń_nazwy)]``, gdzie rdzeń to nazwa pliku
    bez katalogu i rozszerzenia. Dzięki temu ``datasets/boss/1.pgm`` i jego kopia
    ``0_cover/1.png`` w sesji dostają ten sam ładunek.

    Raises:
        ValueError: Ujemne ``seed`` lub pusta nazwa obrazu.
    """
    if seed < 0:
        raise ValueError(f"Ziarno ładunku musi być nieujemne, otrzymano: {seed}.")
    name_stem = Path(image_name).stem
    if not name_stem:
        raise ValueError("Nazwa obrazu dla ładunku random nie może być pusta.")
    rng = np.random.default_rng([seed, zlib.crc32(name_stem.encode("utf-8"))])
    return rng.integers(0, 2, size=profile.n_bits, dtype=np.uint8)


def _as_grayscale(logo: np.ndarray) -> np.ndarray:
    if not isinstance(logo, np.ndarray) or logo.dtype != np.uint8:
        raise TypeError("Logo musi być obiektem numpy.ndarray typu uint8.")
    if logo.ndim == 2:
        return logo
    if logo.ndim == 3 and logo.shape[2] == 3:
        return cv2.cvtColor(logo, cv2.COLOR_RGB2GRAY)
    raise ValueError(f"Oczekiwano logo szarego (H, W) lub RGB (H, W, 3), otrzymano: {logo.shape}.")


def _require_bit_vector(bits: np.ndarray, expected_length: int) -> np.ndarray:
    flat = np.asarray(bits).ravel()
    if flat.size != expected_length:
        raise ValueError(f"Oczekiwano {expected_length} bitów, otrzymano: {flat.size}.")
    if not np.isin(flat, (0, 1)).all():
        raise ValueError("Wektor bitów może zawierać wyłącznie wartości 0 i 1.")
    return flat.astype(np.uint8)
