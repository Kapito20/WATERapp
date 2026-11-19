"""Przygotowanie obrazów nośnych: wczytanie, reguła 512x512, pomost YCbCr, zapis PNG.

Specyfikacja: ``01_PROJECT_ASSUMPTIONS.md`` §2. Obraz nośny w aplikacji to zawsze
macierz RGB ``uint8`` o kształcie ``(512, 512, 3)``; obraz szary jest powielany do
trzech równych kanałów, co czyni pomost YCbCr dla niego bezstratnym. Obraz innego
rozmiaru jest kadrowany centralnie (oba boki ≥ 512) albo najpierw powiększany tak,
by krótszy bok miał 512 px – proporcje treści nie zmieniają się.
"""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

COVER_SIZE: int = 512
COVER_SHAPE_RGB: tuple[int, int, int] = (COVER_SIZE, COVER_SIZE, 3)
COVER_SHAPE_Y: tuple[int, int] = (COVER_SIZE, COVER_SIZE)

IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".pgm", ".ppm", ".webp"})

OPERATION_UNCHANGED: str = "unchanged"
OPERATION_CROP: str = "crop"
OPERATION_UPSCALE: str = "upscale"
UPSCALE_INTERPOLATION: int = cv2.INTER_LINEAR


@dataclass(frozen=True)
class CoverOperation:
    """Operacja sprowadzenia obrazu ``(height, width)`` do 512x512 (``01_PROJECT_ASSUMPTIONS.md`` §2).

    ``scaled_*`` to rozmiar po ewentualnym powiększeniu, a ``top``/``left`` – przesunięcie
    środkowego kadru 512x512 w obrazie po powiększeniu.
    """

    height: int
    width: int
    kind: str
    scaled_height: int
    scaled_width: int
    top: int
    left: int

    @property
    def scale(self) -> float:
        """Współczynnik powiększenia (1.0 bez skalowania)."""
        return self.scaled_height / self.height

    def describe(self) -> str:
        """Opis operacji do podglądu przed wczytaniem pliku: rozmiar pierwotny i wykonane kroki."""
        original = f"{self.width}x{self.height} px"
        if self.kind == OPERATION_UNCHANGED:
            return f"{original}: bez zmian"
        crop = f"kadr środkowy {COVER_SIZE}x{COVER_SIZE} (x={self.left}, y={self.top})"
        if self.kind == OPERATION_CROP:
            return f"{original}: {crop}, bez skalowania"
        return f"{original}: powiększenie ×{self.scale:.3f} do {self.scaled_width}x{self.scaled_height} px, {crop}"


def load_image(path: str | Path) -> np.ndarray:
    """Wczytuje obraz z dysku jako nośnik RGB ``uint8`` o kształcie ``(512, 512, 3)`` (reguła 512x512).

    Raises:
        FileNotFoundError: Plik nie istnieje.
        ValueError: Pliku nie da się zdekodować jako obrazu.
    """
    return to_cover(load_original_rgb(path))


def load_original_rgb(path: str | Path) -> np.ndarray:
    """Wczytuje obraz z dysku jako RGB ``uint8`` w rozmiarze pierwotnym (podgląd i import plików).

    Raises:
        FileNotFoundError: Plik nie istnieje.
        ValueError: Pliku nie da się zdekodować jako obrazu.
    """
    return cv2.cvtColor(_decode_image_file(Path(path)), cv2.COLOR_BGR2RGB)


def cover_operation(shape: tuple[int, ...]) -> CoverOperation:
    """Wyznacza operację reguły 512x512 dla obrazu o kształcie ``(H, W)`` lub ``(H, W, C)``.

    O wyborze decyduje krótszy bok ``S``: ``S ≥ 512`` – kadr bez skalowania; ``S < 512`` –
    powiększenie do ``S = 512`` (dłuższy bok ``round(L · 512 / S)``) i kadr. Przesunięcie
    kadru wynosi ``(bok − 512) // 2``.

    Raises:
        ValueError: Kształt ma mniej niż dwa wymiary albo zerowy bok.
    """
    if len(shape) < 2 or min(shape[:2]) < 1:
        raise ValueError(f"Oczekiwano kształtu obrazu (H, W[, C]) o dodatnich bokach, otrzymano: {shape}.")
    height, width = int(shape[0]), int(shape[1])
    shorter = min(height, width)
    if shorter >= COVER_SIZE:
        scaled_height, scaled_width = height, width
    else:
        scaled_height = _scaled_side(height, shorter)
        scaled_width = _scaled_side(width, shorter)
    if (height, width) == COVER_SHAPE_Y:
        kind = OPERATION_UNCHANGED
    elif shorter >= COVER_SIZE:
        kind = OPERATION_CROP
    else:
        kind = OPERATION_UPSCALE
    return CoverOperation(
        height=height,
        width=width,
        kind=kind,
        scaled_height=scaled_height,
        scaled_width=scaled_width,
        top=(scaled_height - COVER_SIZE) // 2,
        left=(scaled_width - COVER_SIZE) // 2,
    )


def to_cover(image: np.ndarray) -> np.ndarray:
    """Sprowadza obraz szary ``(H, W)`` lub RGB ``(H, W, 3)`` do nośnika RGB 512x512 regułą z §2.

    Operację opisuje ``cover_operation``. Wejście nie jest modyfikowane.

    Raises:
        TypeError: Obraz nie jest ``np.ndarray`` typu ``uint8``.
        ValueError: Kształt nie odpowiada obrazowi szaremu ani RGB.
    """
    rgb = _as_rgb(image)
    operation = cover_operation(rgb.shape)
    if operation.kind == OPERATION_UPSCALE:
        rgb = cv2.resize(rgb, (operation.scaled_width, operation.scaled_height), interpolation=UPSCALE_INTERPOLATION)
    window = rgb[operation.top : operation.top + COVER_SIZE, operation.left : operation.left + COVER_SIZE]
    return window.copy()


def split_luminance(cover_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Rozdziela nośnik RGB na kanał ``Y`` i chrominancję (BT.601, pełny zakres, 8 bitów).

    Returns:
        Krotka ``(y, chroma)``: ``y`` o kształcie ``(512, 512)`` oraz ``chroma``
        o kształcie ``(512, 512, 2)`` z kanałami ``Cr``, ``Cb`` w kolejności OpenCV.
    """
    _require_cover_rgb(cover_rgb)
    ycrcb = cv2.cvtColor(cover_rgb, cv2.COLOR_RGB2YCrCb)
    return np.ascontiguousarray(ycrcb[..., 0]), np.ascontiguousarray(ycrcb[..., 1:])


def merge_luminance(y_channel: np.ndarray, chroma: np.ndarray) -> np.ndarray:
    """Scala kanał ``Y'`` z oryginalną chrominancją ``(Cr, Cb)`` w nośnik RGB ``uint8``.

    Raises:
        TypeError: Wejście nie jest ``np.ndarray`` typu ``uint8``.
        ValueError: Kształty nie odpowiadają ``(512, 512)`` i ``(512, 512, 2)``.
    """
    _require_uint8(y_channel)
    _require_uint8(chroma)
    if y_channel.shape != COVER_SHAPE_Y:
        raise ValueError(f"Kanał Y musi mieć kształt {COVER_SHAPE_Y}, otrzymano: {y_channel.shape}.")
    if chroma.shape != (*COVER_SHAPE_Y, 2):
        raise ValueError(f"Chrominancja musi mieć kształt {(*COVER_SHAPE_Y, 2)}, otrzymano: {chroma.shape}.")
    ycrcb = np.dstack((y_channel, chroma))
    return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)


def save_png(image: np.ndarray, path: str | Path) -> Path:
    """Zapisuje obraz szary ``(H, W)`` lub RGB ``(H, W, 3)`` bezstratnie jako PNG.

    Katalog nadrzędny jest tworzony, jeśli nie istnieje.

    Returns:
        Ścieżka zapisanego pliku.

    Raises:
        ValueError: Ścieżka nie ma rozszerzenia ``.png`` lub kształt obrazu jest nieobsługiwany.
        OSError: Kodowanie PNG nie powiodło się.
    """
    target = Path(path)
    if target.suffix.lower() != ".png":
        raise ValueError(f"Obrazy zapisywane są wyłącznie jako PNG, otrzymano: {target.name}.")
    encodable = _to_opencv_channel_order(image)
    encoded_ok, buffer = cv2.imencode(".png", encodable)
    if not encoded_ok:
        raise OSError(f"Nie udało się zakodować obrazu PNG: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    buffer.tofile(target)
    return target


def _decode_image_file(path: Path) -> np.ndarray:
    # cv2.imread nie obsługuje na Windows ścieżek spoza ASCII (np. polskich znaków),
    # dlatego plik jest czytany przez NumPy i dekodowany z bufora.
    if not path.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku obrazu: {path}")
    raw = np.fromfile(path, dtype=np.uint8)
    bgr = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError(f"Plik nie jest obsługiwanym obrazem (dekodowanie nie powiodło się): {path}")
    return bgr


def _scaled_side(side: int, shorter: int) -> int:
    if side == shorter:
        return COVER_SIZE
    return round(side * COVER_SIZE / shorter)


def _as_rgb(image: np.ndarray) -> np.ndarray:
    _require_uint8(image)
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
    if image.ndim == 3 and image.shape[2] == 3:
        return image
    raise ValueError(f"Oczekiwano obrazu szarego (H, W) lub RGB (H, W, 3), otrzymano: {image.shape}.")


def _to_opencv_channel_order(image: np.ndarray) -> np.ndarray:
    _require_uint8(image)
    if image.ndim == 2:
        return image
    if image.ndim == 3 and image.shape[2] == 3:
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    raise ValueError(f"Oczekiwano obrazu szarego (H, W) lub RGB (H, W, 3), otrzymano: {image.shape}.")


def _require_cover_rgb(image: np.ndarray) -> None:
    _require_uint8(image)
    if image.shape != COVER_SHAPE_RGB:
        raise ValueError(f"Nośnik musi mieć kształt {COVER_SHAPE_RGB}, otrzymano: {image.shape}.")


def _require_uint8(image: np.ndarray) -> None:
    if not isinstance(image, np.ndarray):
        raise TypeError("Obraz musi być obiektem numpy.ndarray.")
    if image.dtype != np.uint8:
        raise TypeError(f"Wymagany typ obrazu to uint8, otrzymano: {image.dtype}.")
