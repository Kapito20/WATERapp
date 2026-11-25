"""Przygotowanie obrazów nośnych: wczytanie, reguła 512x512, pomost YCbCr, zapis PNG.

Specyfikacja: ``01_PROJECT_ASSUMPTIONS.md`` §2. Obraz nośny w aplikacji to zawsze
macierz RGB ``uint8`` o kształcie ``(512, 512, 3)``; obraz szary jest powielany do
trzech równych kanałów, co czyni pomost YCbCr dla niego bezstratnym. Obraz innego
rozmiaru jest kadrowany centralnie (oba boki ≥ 512) albo najpierw powiększany tak,
by krótszy bok miał 512 px – proporcje treści nie zmieniają się. Przy wczytywaniu
z dysku regułę można zastosować do wskazanego obszaru obrazu (``CropRegion``), tak
jak do fragmentu w ataku ``cropping``.

Moduł jest też jedynym miejscem listowania plików obrazów w folderze (``image_files``),
sprawdzania kolizji nazw bez rozszerzenia (``require_distinct_stems``) i bezpiecznego
odczytu pliku obrazu (``read_image_file``) dla silnika, importu, ładunku i GUI.
"""

import os
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

COVER_SIZE: int = 512
COVER_SHAPE_RGB: tuple[int, int, int] = (COVER_SIZE, COVER_SIZE, 3)
COVER_SHAPE_Y: tuple[int, int] = (COVER_SIZE, COVER_SIZE)

IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".pgm", ".ppm", ".webp"})

# Atrybuty plików zastępczych dostawców chmury (Windows: Phone Link/CrossDevice, OneDrive „tylko online”):
# FILE_ATTRIBUTE_OFFLINE, FILE_ATTRIBUTE_RECALL_ON_OPEN, FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS.
CLOUD_PLACEHOLDER_ATTRIBUTES: int = 0x1000 | 0x40000 | 0x400000

OPERATION_UNCHANGED: str = "unchanged"
OPERATION_CROP: str = "crop"
OPERATION_UPSCALE: str = "upscale"
UPSCALE_INTERPOLATION: int = cv2.INTER_LINEAR
THUMBNAIL_INTERPOLATION: int = cv2.INTER_AREA


@dataclass(frozen=True)
class CropRegion:
    """Obszar ``obraz[y : y + height, x : x + width]`` obrazu pierwotnego w pikselach."""

    x: int
    y: int
    width: int
    height: int

    def describe(self) -> str:
        """Obszar w postaci do opisu operacji."""
        return f"obszar {self.width}x{self.height} px (x={self.x}, y={self.y})"


@dataclass(frozen=True)
class CoverOperation:
    """Operacja sprowadzenia obrazu ``(height, width)`` do 512x512 (``01_PROJECT_ASSUMPTIONS.md`` §2).

    Reguła działa na obszarze ``region`` (``None`` – cały obraz). ``scaled_*`` to rozmiar
    obszaru po ewentualnym powiększeniu, a ``top``/``left`` – przesunięcie środkowego kadru
    512x512 w obszarze po powiększeniu.
    """

    height: int
    width: int
    kind: str
    scaled_height: int
    scaled_width: int
    top: int
    left: int
    region: CropRegion | None = None

    @property
    def scale(self) -> float:
        """Współczynnik powiększenia obszaru (1.0 bez skalowania)."""
        source_height = self.height if self.region is None else self.region.height
        return self.scaled_height / source_height

    def describe(self) -> str:
        """Opis operacji do podglądu przed wczytaniem pliku: rozmiar pierwotny, obszar i wykonane kroki."""
        original = f"{self.width}x{self.height} px"
        if self.kind == OPERATION_UNCHANGED:
            return f"{original}: bez zmian"
        steps = [] if self.region is None else [self.region.describe()]
        crop = f"kadr środkowy {COVER_SIZE}x{COVER_SIZE} (x={self.left}, y={self.top})"
        if self.kind == OPERATION_UPSCALE:
            steps += [f"powiększenie ×{self.scale:.3f} do {self.scaled_width}x{self.scaled_height} px", crop]
        elif (self.scaled_height, self.scaled_width) == COVER_SHAPE_Y:
            steps.append("bez skalowania")
        else:
            steps += [crop, "bez skalowania"]
        return f"{original}: {', '.join(steps)}"


@dataclass(frozen=True)
class Thumbnail:
    """Pomniejszony podgląd obrazu pierwotnego do zaznaczania obszaru myszą.

    ``scale_x`` i ``scale_y`` to stosunek boku podglądu do boku obrazu pierwotnego (1.0 bez pomniejszenia).
    """

    pixels: np.ndarray
    scale_x: float
    scale_y: float

    def to_original(self, x_range: Sequence[float], y_range: Sequence[float]) -> tuple[list[float], list[float]]:
        """Granice zaznaczenia na podglądzie → granice w pikselach obrazu pierwotnego."""
        # Środek piksela j podglądu odpowiada punktowi (j + 0,5) / skala − 0,5 obrazu pierwotnego;
        # to samo przekształcenie afiniczne przenosi krawędzie pikseli (j ± 0,5).
        return (
            [(value + 0.5) / self.scale_x - 0.5 for value in x_range],
            [(value + 0.5) / self.scale_y - 0.5 for value in y_range],
        )

    def to_preview(self, region: CropRegion) -> tuple[list[float], list[float]]:
        """Krawędzie obszaru obrazu pierwotnego na podglądzie (odwrotność ``to_original``)."""
        # Obszar zajmuje piksele x … x + width − 1, czyli krawędzie x − 0,5 i x + width − 0,5.
        return (
            [region.x * self.scale_x - 0.5, (region.x + region.width) * self.scale_x - 0.5],
            [region.y * self.scale_y - 0.5, (region.y + region.height) * self.scale_y - 0.5],
        )


@dataclass(frozen=True)
class EncodedImage:
    """Zawartość pliku obrazu odczytana z dysku jednym odczytem; dekodowanie w dowolnym trybie OpenCV z pamięci."""

    path: Path
    raw: np.ndarray

    def decode(self, flags: int = cv2.IMREAD_COLOR) -> np.ndarray:
        """Dekoduje zawartość pliku (``cv2.imdecode`` z trybem ``flags``).

        Raises:
            ValueError: Pliku nie da się zdekodować jako obrazu albo jego zawartość nie jest dostępna
                lokalnie (plik zastępczy dostawcy chmury).
        """
        decoded = cv2.imdecode(self.raw, flags)
        if decoded is not None:
            return decoded
        if _is_unavailable_locally(self.path, self.raw):
            raise ValueError(
                "Zawartość pliku nie jest dostępna lokalnie (plik zastępczy dostawcy chmury, np. Phone Link "
                f"albo OneDrive, którego nie pobrano) – skopiuj plik na dysk lokalny: {self.path}"
            )
        raise ValueError(f"Plik nie jest obsługiwanym obrazem (dekodowanie nie powiodło się): {self.path}")


def read_image_file(path: str | Path) -> EncodedImage:
    """Odczytuje plik obrazu z dysku (nośnik, logo, podgląd) bez dekodowania.

    Raises:
        FileNotFoundError: Plik nie istnieje.
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku obrazu: {source}")
    # cv2.imread nie obsługuje na Windows ścieżek spoza ASCII (np. polskich znaków),
    # dlatego plik jest czytany przez NumPy i dekodowany z bufora.
    return EncodedImage(source, np.fromfile(source, dtype=np.uint8))


def is_image_name(name: str) -> bool:
    """Czy nazwa pliku ma rozszerzenie obrazu z ``IMAGE_EXTENSIONS`` (bez rozróżniania wielkości liter)."""
    return Path(name).suffix.lower() in IMAGE_EXTENSIONS


def file_name_order(name: str) -> tuple[str, str]:
    """Klucz sortowania nazw plików: bez rozróżniania wielkości liter, przy równych nazwach – nazwa dokładna."""
    return name.casefold(), name


def image_files(folder: str | Path) -> list[Path]:
    """Pliki obrazów leżące wprost w folderze (rozszerzenia ``IMAGE_EXTENSIONS``, bez podkatalogów).

    Kolejność wyznacza ``file_name_order``, więc ten sam folder daje tę samą listę w silniku,
    imporcie folderu i GUI niezależnie od systemu plików. Podkatalog o nazwie z rozszerzeniem
    obrazu (np. ``zbior.png/``) jest pomijany; ścieżka, która nie jest folderem, daje pustą listę.
    """
    directory = Path(folder)
    if not directory.is_dir():
        return []
    with os.scandir(directory) as entries:
        names = [entry.name for entry in entries if entry.is_file() and is_image_name(entry.name)]
    return [directory / name for name in sorted(names, key=file_name_order)]


def require_distinct_stems(paths: Sequence[Path], destination: str) -> None:
    """Sprawdza, czy pliki zapisywane jako ``<nazwa bez rozszerzenia>.png`` nie kolidują w ``destination``.

    Porównanie pomija wielkość liter, bo na Windows ``a.png`` i ``A.png`` to ten sam plik.

    Raises:
        ValueError: Dwa pliki mają tę samą nazwę bez rozszerzenia (np. ``a.png`` i ``A.jpg``).
    """
    counts = Counter(path.stem.casefold() for path in paths)
    duplicates = sorted({path.stem for path in paths if counts[path.stem.casefold()] > 1}, key=file_name_order)
    if duplicates:
        raise ValueError(f"Pliki o tej samej nazwie bez rozszerzenia kolidują w {destination}: {duplicates}.")


def load_image(path: str | Path) -> np.ndarray:
    """Wczytuje obraz z dysku jako nośnik RGB ``uint8`` o kształcie ``(512, 512, 3)`` (reguła 512x512).

    Raises:
        FileNotFoundError: Plik nie istnieje.
        ValueError: Pliku nie da się zdekodować jako obrazu albo jego zawartość nie jest dostępna lokalnie.
    """
    return to_cover(load_original_rgb(path))


def load_original_rgb(path: str | Path) -> np.ndarray:
    """Wczytuje obraz z dysku jako RGB ``uint8`` w rozmiarze pierwotnym (podgląd i import plików).

    Raises:
        FileNotFoundError: Plik nie istnieje.
        ValueError: Pliku nie da się zdekodować jako obrazu albo jego zawartość nie jest dostępna
            lokalnie (plik zastępczy dostawcy chmury).
    """
    return cv2.cvtColor(read_image_file(path).decode(cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)


def cover_operation(shape: tuple[int, ...], region: CropRegion | None = None) -> CoverOperation:
    """Wyznacza operację reguły 512x512 dla obrazu o kształcie ``(H, W)`` lub ``(H, W, C)``.

    Reguła działa na obszarze ``region`` obrazu (``None`` – cały obraz). O wyborze decyduje
    krótszy bok ``S`` obszaru: ``S ≥ 512`` – kadr bez skalowania; ``S < 512`` – powiększenie
    do ``S = 512`` (dłuższy bok ``round(L · 512 / S)``) i kadr. Przesunięcie kadru wynosi
    ``(bok − 512) // 2``.

    Raises:
        ValueError: Kształt ma mniej niż dwa wymiary albo zerowy bok; obszar nie ma dodatnich
            wymiarów albo wychodzi poza obraz.
    """
    if len(shape) < 2 or min(shape[:2]) < 1:
        raise ValueError(f"Oczekiwano kształtu obrazu (H, W[, C]) o dodatnich bokach, otrzymano: {shape}.")
    height, width = int(shape[0]), int(shape[1])
    if region is not None:
        _require_region_inside(region, height, width)
    source_height, source_width = (height, width) if region is None else (region.height, region.width)
    shorter = min(source_height, source_width)
    if shorter >= COVER_SIZE:
        scaled_height, scaled_width = source_height, source_width
    else:
        scaled_height = _scaled_side(source_height, shorter)
        scaled_width = _scaled_side(source_width, shorter)
    if (height, width) == COVER_SHAPE_Y and (source_height, source_width) == COVER_SHAPE_Y:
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
        region=region,
    )


def to_cover(image: np.ndarray, region: CropRegion | None = None) -> np.ndarray:
    """Sprowadza obraz szary ``(H, W)`` lub RGB ``(H, W, 3)`` do nośnika RGB 512x512 regułą z §2.

    Przy podanym ``region`` reguła działa na fragmencie ``obraz[y : y + height, x : x + width]``,
    jak fragment w ataku ``cropping``. Operację opisuje ``cover_operation``. Wejście nie jest
    modyfikowane.

    Raises:
        TypeError: Obraz nie jest ``np.ndarray`` typu ``uint8``.
        ValueError: Kształt nie odpowiada obrazowi szaremu ani RGB albo obszar wychodzi poza obraz.
    """
    rgb = _as_rgb(image)
    operation = cover_operation(rgb.shape, region)
    if region is not None:
        rgb = rgb[region.y : region.y + region.height, region.x : region.x + region.width]
    if operation.kind == OPERATION_UPSCALE:
        rgb = cv2.resize(rgb, (operation.scaled_width, operation.scaled_height), interpolation=UPSCALE_INTERPOLATION)
    window = rgb[operation.top : operation.top + COVER_SIZE, operation.left : operation.left + COVER_SIZE]
    return window.copy()


def center_region(shape: tuple[int, ...]) -> CropRegion:
    """Obszar obrazu pierwotnego objęty kadrem środkowym reguły 512x512 bez obszaru (§2).

    Dla obrazu o krótszym boku ``S ≥ 512`` jest to dokładnie okno 512x512 kadru, więc
    ``to_cover(obraz, center_region(...))`` równa się ``to_cover(obraz)``. Dla ``S < 512`` kadr
    obejmuje kwadrat ``S x S`` obrazu pierwotnego, a jego położenie jest zaokrąglone do piksela.

    Raises:
        ValueError: Kształt ma mniej niż dwa wymiary albo zerowy bok.
    """
    operation = cover_operation(shape)
    shorter = min(operation.height, operation.width)
    if shorter >= COVER_SIZE:
        return CropRegion(operation.left, operation.top, COVER_SIZE, COVER_SIZE)
    scale = operation.scale
    return CropRegion(round(operation.left / scale), round(operation.top / scale), shorter, shorter)


def thumbnail(image: np.ndarray, max_side: int) -> Thumbnail:
    """Podgląd obrazu pierwotnego o dłuższym boku ≤ ``max_side`` (``cv2.INTER_AREA``) do zaznaczania obszaru.

    Obraz mieszczący się w limicie jest zwracany bez zmian (skala 1.0). Podgląd służy wyłącznie
    do wyświetlenia; obszar jest wycinany z obrazu pierwotnego (``Thumbnail.to_original``).

    Raises:
        ValueError: ``max_side`` nie jest dodatni albo kształt nie odpowiada obrazowi.
    """
    if max_side < 1:
        raise ValueError(f"Limit boku podglądu musi być dodatni, otrzymano: {max_side}.")
    height, width = image.shape[:2]
    longer = max(height, width)
    if longer <= max_side:
        return Thumbnail(image, 1.0, 1.0)
    preview_width = max(1, round(width * max_side / longer))
    preview_height = max(1, round(height * max_side / longer))
    pixels = cv2.resize(image, (preview_width, preview_height), interpolation=THUMBNAIL_INTERPOLATION)
    return Thumbnail(pixels, preview_width / width, preview_height / height)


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


def _is_unavailable_locally(path: Path, raw: np.ndarray) -> bool:
    # Gdy dostawca chmury nie działa, odczyt pliku zastępczego zwraca same zera o rozmiarze oryginału
    # zamiast błędu systemu plików; atrybuty istnieją tylko na Windows.
    attributes = getattr(path.stat(), "st_file_attributes", 0)
    return bool(attributes & CLOUD_PLACEHOLDER_ATTRIBUTES) or (raw.size > 0 and not raw.any())


def _require_region_inside(region: CropRegion, height: int, width: int) -> None:
    values = (region.x, region.y, region.width, region.height)
    if any(isinstance(value, bool) or not isinstance(value, (int, np.integer)) for value in values):
        raise ValueError(f"Obszar musi mieć całkowite x, y, width, height, otrzymano: {region}.")
    if region.width < 1 or region.height < 1:
        raise ValueError(f"Obszar musi mieć dodatnie wymiary, otrzymano: {region.width}x{region.height}.")
    if region.x < 0 or region.y < 0 or region.x + region.width > width or region.y + region.height > height:
        raise ValueError(
            f"Obszar (x={region.x}, y={region.y}, width={region.width}, height={region.height}) "
            f"musi mieścić się w obrazie {width}x{height}."
        )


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
