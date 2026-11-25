"""Ładunek znaku wodnego: profile A i B, tryb ``logo`` i tryb ``random``.

Specyfikacja: ``01_PROJECT_ASSUMPTIONS.md`` §3. Ładunek to zawsze wektor ``uint8``
o kształcie ``(n_bits,)`` z wartościami ``{0, 1}``.
"""

import zlib
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from core.image_mgr import load_original_rgb

DEFAULT_RANDOM_SEED: int = 42
GRAY_LEVEL_MAX: int = 255
ALPHA_IMAGE_CHANNELS: int = 4
SCALED_MASK_THRESHOLD: float = 0.5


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

    Logo z kanałem przezroczystości (RGBA) jest kompozytowane na białym tle przed konwersją
    do skali szarości, więc przezroczyste tło nie staje się czarne (``01_PROJECT_ASSUMPTIONS.md`` §3.2).

    Raises:
        FileNotFoundError: Plik nie istnieje.
        ValueError: Plik jest uszkodzony albo nie jest obsługiwanym obrazem.
    """
    source = Path(path)
    raw = _read_logo_file(source)
    decoded = _decode_logo(raw, cv2.IMREAD_UNCHANGED, source)
    if _has_alpha(decoded):
        return cv2.cvtColor(_composite_on_white(decoded), cv2.COLOR_RGB2GRAY)
    if decoded.ndim == 2 and decoded.dtype == np.uint8:
        return decoded
    return _decode_logo(raw, cv2.IMREAD_GRAYSCALE, source)


def load_logo_rgb(path: str | Path) -> np.ndarray:
    """Wczytuje plik logo jako RGB ``uint8`` w oryginalnym rozmiarze (import i przygotowanie logo).

    Kanał przezroczystości jest kompozytowany na białym tle jak w ``load_logo``; obraz bez niego
    jest wczytywany przez ``image_mgr.load_original_rgb``.

    Raises:
        FileNotFoundError: Plik nie istnieje.
        ValueError: Plik jest uszkodzony, nie jest obsługiwanym obrazem albo jego zawartość
            nie jest dostępna lokalnie.
    """
    source = Path(path)
    if source.is_file():
        decoded = cv2.imdecode(np.fromfile(source, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if decoded is not None and _has_alpha(decoded):
            return _composite_on_white(decoded)
    return load_original_rgb(source)


@dataclass(frozen=True)
class BinaryLogo:
    """Logo czarno-białe w rozmiarze profilu i próg, którym je zbinaryzowano."""

    image: np.ndarray
    threshold: int
    automatic: bool

    @property
    def white_fraction(self) -> float:
        """Udział pikseli białych (bitów ``1``)."""
        return float(np.mean(self.image > 0))

    def describe_threshold(self) -> str:
        """Próg w postaci do wyświetlenia: ``Otsu 127`` albo ``stały 200``."""
        return f"{'Otsu' if self.automatic else 'stały'} {self.threshold}"


def binarize_logo(
    logo: np.ndarray, profile: PayloadProfile, threshold: int | None = None, invert: bool = False
) -> BinaryLogo:
    """Sprowadza logo do obrazu czarno-białego ``(side, side)`` profilu (``01_PROJECT_ASSUMPTIONS.md`` §3.2).

    Kolejność: binaryzacja w pełnej rozdzielczości (piksel jaśniejszy od progu jest biały),
    dopełnienie do kwadratu kolorem tła, skalowanie maski do boku profilu z progiem 0,5.

    Args:
        logo: Obraz szary ``(H, W)`` lub RGB ``(H, W, 3)``, ``uint8``.
        profile: Profil ładunku wyznaczający bok logo.
        threshold: Próg ``0..254``; ``None`` – próg Otsu.
        invert: Zamiana czerni i bieli po binaryzacji.

    Returns:
        Logo ``(side, side)`` z wartościami ``{0, 255}`` i zastosowany próg.

    Raises:
        ValueError: Próg spoza ``0..254`` lub nieobsługiwany kształt logo.
    """
    gray = _as_grayscale(logo)
    level = _otsu_threshold(gray) if threshold is None else _require_threshold(threshold)
    mask = gray > level
    if invert:
        mask = ~mask
    scaled = _scale_mask(_pad_to_square(mask), profile.side)
    return BinaryLogo(image=scaled.astype(np.uint8) * GRAY_LEVEL_MAX, threshold=level, automatic=threshold is None)


def logo_to_bits(logo: np.ndarray, profile: PayloadProfile) -> np.ndarray:
    """Zamienia logo na ładunek: ``binarize_logo`` z progiem Otsu, spłaszczenie wierszami.

    Piksel jaśniejszy od progu Otsu daje bit ``1``.

    Args:
        logo: Obraz szary ``(H, W)`` lub RGB ``(H, W, 3)``, ``uint8``.
        profile: Profil ładunku wyznaczający bok logo.

    Returns:
        Wektor ``uint8`` o kształcie ``(profile.n_bits,)`` z wartościami ``{0, 1}``.
    """
    return (binarize_logo(logo, profile).image > 0).flatten().astype(np.uint8)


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


def _read_logo_file(source: Path) -> np.ndarray:
    if not source.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku logo: {source}")
    # cv2.imread nie obsługuje na Windows ścieżek spoza ASCII, stąd dekodowanie z bufora.
    return np.fromfile(source, dtype=np.uint8)


def _decode_logo(raw: np.ndarray, flags: int, source: Path) -> np.ndarray:
    decoded = cv2.imdecode(raw, flags)
    if decoded is None:
        raise ValueError(f"Plik logo jest uszkodzony albo nie jest obsługiwanym obrazem: {source}")
    return decoded


def _has_alpha(decoded: np.ndarray) -> bool:
    return decoded.ndim == 3 and decoded.shape[2] == ALPHA_IMAGE_CHANNELS


def _composite_on_white(bgra: np.ndarray) -> np.ndarray:
    # Kompozycja „over” na białym tle: C = α·C_obraz + (1 − α)·1 w skali [0, 1] głębi pliku (8 lub 16 bitów).
    full_scale = float(np.iinfo(bgra.dtype).max) if np.issubdtype(bgra.dtype, np.integer) else 1.0
    color_rgb = bgra[..., 2::-1].astype(np.float64) / full_scale
    alpha = bgra[..., 3:].astype(np.float64) / full_scale
    composite = color_rgb * alpha + (1.0 - alpha)
    return np.clip(np.round(composite * GRAY_LEVEL_MAX), 0, GRAY_LEVEL_MAX).astype(np.uint8)


def _as_grayscale(logo: np.ndarray) -> np.ndarray:
    if not isinstance(logo, np.ndarray) or logo.dtype != np.uint8:
        raise TypeError("Logo musi być obiektem numpy.ndarray typu uint8.")
    if logo.ndim == 2:
        return logo
    if logo.ndim == 3 and logo.shape[2] == 3:
        return cv2.cvtColor(logo, cv2.COLOR_RGB2GRAY)
    raise ValueError(f"Oczekiwano logo szarego (H, W) lub RGB (H, W, 3), otrzymano: {logo.shape}.")


def _otsu_threshold(gray: np.ndarray) -> int:
    level, _ = cv2.threshold(gray, 0, GRAY_LEVEL_MAX, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return int(level)


def _require_threshold(threshold: int) -> int:
    if not 0 <= threshold < GRAY_LEVEL_MAX:
        raise ValueError(f"Próg binaryzacji musi należeć do 0..{GRAY_LEVEL_MAX - 1}, otrzymano: {threshold}.")
    return int(threshold)


def _pad_to_square(mask: np.ndarray) -> np.ndarray:
    """Dopełnia maskę do kwadratu wartością przeważającą na brzegu, aby skalowanie nie zmieniło proporcji."""
    height, width = mask.shape
    if height == width:
        return mask
    border = np.concatenate((mask[0], mask[-1], mask[:, 0], mask[:, -1]))
    background = bool(np.mean(border) >= SCALED_MASK_THRESHOLD)
    side = max(height, width)
    top, left = (side - height) // 2, (side - width) // 2
    square = np.full((side, side), background)
    square[top : top + height, left : left + width] = mask
    return square


def _scale_mask(mask: np.ndarray, side: int) -> np.ndarray:
    """Skaluje maskę binarną: przy zmniejszaniu udział bieli w polu piksela, przy powiększaniu najbliższy sąsiad."""
    interpolation = cv2.INTER_AREA if mask.shape[0] >= side else cv2.INTER_NEAREST
    scaled = cv2.resize(mask.astype(np.float32), (side, side), interpolation=interpolation)
    return scaled >= SCALED_MASK_THRESHOLD


def _require_bit_vector(bits: np.ndarray, expected_length: int) -> np.ndarray:
    flat = np.asarray(bits).ravel()
    if flat.size != expected_length:
        raise ValueError(f"Oczekiwano {expected_length} bitów, otrzymano: {flat.size}.")
    if not np.isin(flat, (0, 1)).all():
        raise ValueError("Wektor bitów może zawierać wyłącznie wartości 0 i 1.")
    return flat.astype(np.uint8)
