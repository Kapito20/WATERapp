"""Zamknięta lista 8 deterministycznych ataków na obraz 512x512 oraz ich kaskada.

Specyfikacja: ``01_PROJECT_ASSUMPTIONS.md`` §4.3. Każdy atak to funkcja
``ndarray -> ndarray`` działająca w RAM: przyjmuje obraz ``uint8`` o kształcie
``(512, 512)`` lub ``(512, 512, 3)`` (RGB) i zwraca obraz o tym samym kształcie
i typie. Ataki losowe są deterministyczne dzięki jawnemu parametrowi ``seed``.
Kaskada to lista kroków ``(nazwa, parametry)`` wykonywanych po kolei.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import cv2
import numpy as np

from core.image_mgr import COVER_SHAPE_RGB, COVER_SHAPE_Y, COVER_SIZE

AttackParams = Mapping[str, Any]
AttackStep = tuple[str, AttackParams]
Cascade = Sequence[AttackStep]


@dataclass(frozen=True)
class AttackSpec:
    """Pozycja rejestru: funkcja ataku i jej parametry domyślne."""

    function: Callable[..., np.ndarray]
    defaults: Mapping[str, Any]


PARAM_RANGES: Mapping[str, Mapping[str, tuple[float, float]]] = MappingProxyType(
    {
        "jpeg": MappingProxyType({"quality": (1, 100)}),
        "salt_pepper": MappingProxyType({"amount": (0.0, 1.0)}),
        "cropping": MappingProxyType({"fraction": (0.0, 1.0)}),
    }
)
"""Domknięte zakresy ``(min, max)`` parametrów ataków z ``01_PROJECT_ASSUMPTIONS.md`` §4.3."""


def jpeg(image: np.ndarray, quality: int = 75) -> np.ndarray:
    """Kompresja JPEG o jakości ``quality`` (1–100) i dekompresja w pamięci."""
    _require_attack_input(image)
    _require_int_in_range("quality", quality, *PARAM_RANGES["jpeg"]["quality"])
    is_rgb = image.ndim == 3
    encoder_input = cv2.cvtColor(image, cv2.COLOR_RGB2BGR) if is_rgb else image
    encoded_ok, buffer = cv2.imencode(".jpg", encoder_input, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not encoded_ok:
        raise RuntimeError("Kompresja JPEG nie powiodła się.")
    decode_flag = cv2.IMREAD_COLOR if is_rgb else cv2.IMREAD_GRAYSCALE
    decoded = cv2.imdecode(buffer, decode_flag)
    return cv2.cvtColor(decoded, cv2.COLOR_BGR2RGB) if is_rgb else decoded


def gaussian_noise(image: np.ndarray, sigma: float = 5.0, seed: int = 42) -> np.ndarray:
    """Addytywny szum gaussowski N(0, ``sigma``²), niezależny dla każdego kanału."""
    _require_attack_input(image)
    if sigma < 0:
        raise ValueError(f"Parametr sigma musi być nieujemny, otrzymano: {sigma}.")
    noise = np.random.default_rng(seed).normal(0.0, sigma, image.shape)
    return _to_uint8(image.astype(np.float64) + noise)


def salt_pepper(image: np.ndarray, amount: float = 0.01, seed: int = 42) -> np.ndarray:
    """Szum impulsowy: ułamek ``amount`` pikseli ustawiony na 0 lub 255 z równym prawdopodobieństwem.

    Na obrazie RGB zakłócony piksel zmienia wszystkie kanały naraz (czarny lub biały).
    """
    _require_attack_input(image)
    _require_float_in_range("amount", amount, *PARAM_RANGES["salt_pepper"]["amount"])
    rng = np.random.default_rng(seed)
    corrupted = rng.random(COVER_SHAPE_Y) < amount
    salt = rng.random(COVER_SHAPE_Y) < 0.5
    attacked = image.copy()
    attacked[corrupted & salt] = 255
    attacked[corrupted & ~salt] = 0
    return attacked


def gaussian_blur(image: np.ndarray, kernel: int = 3) -> np.ndarray:
    """Rozmycie gaussowskie jądrem ``kernel x kernel``; sigma wyznaczana przez OpenCV z rozmiaru jądra."""
    _require_attack_input(image)
    _require_odd_kernel(kernel)
    return cv2.GaussianBlur(image, (kernel, kernel), 0)


def median(image: np.ndarray, kernel: int = 3) -> np.ndarray:
    """Filtr medianowy o oknie ``kernel x kernel``."""
    _require_attack_input(image)
    _require_odd_kernel(kernel)
    return cv2.medianBlur(image, kernel)


def rotation(image: np.ndarray, angle: float = 5.0, oracle_resync: bool = False) -> np.ndarray:
    """Obrót o ``angle`` stopni wokół środka z zachowaniem rozmiaru; narożniki wypełnia czerń.

    Przy ``oracle_resync=True`` po obrocie wykonywany jest obrót odwrotny o znany kąt,
    więc pozostają straty interpolacji i utraconych narożników bez rozsynchronizowania.
    """
    _require_attack_input(image)
    if not isinstance(oracle_resync, bool):
        raise TypeError(f"Parametr oracle_resync musi być typu bool, otrzymano: {oracle_resync!r}.")
    rotated = _rotate(image, angle)
    return _rotate(rotated, -angle) if oracle_resync else rotated


def scaling(image: np.ndarray, factor: float = 0.5) -> np.ndarray:
    """Skalowanie o współczynnik ``factor`` i powrót do 512x512 (siatka zachowana).

    Zmniejszanie interpolacją ``INTER_AREA``, powiększanie ``INTER_LINEAR``.
    """
    _require_attack_input(image)
    if factor <= 0:
        raise ValueError(f"Parametr factor musi być dodatni, otrzymano: {factor}.")
    scaled_size = max(1, round(COVER_SIZE * factor))
    scaled = cv2.resize(image, (scaled_size, scaled_size), interpolation=_resize_interpolation(COVER_SIZE, scaled_size))
    return cv2.resize(scaled, (COVER_SIZE, COVER_SIZE), interpolation=_resize_interpolation(scaled_size, COVER_SIZE))


def cropping(image: np.ndarray, fraction: float = 0.1) -> np.ndarray:
    """Wyzerowanie brzegu obejmującego ułamek ``fraction`` powierzchni obrazu (rozmiar zachowany).

    Zachowany jest centralny kwadrat o boku ``512 * sqrt(1 - fraction)``, więc
    ``fraction`` jest udziałem utraconej powierzchni, a położenie treści się nie zmienia.
    """
    _require_attack_input(image)
    _require_float_in_range("fraction", fraction, *PARAM_RANGES["cropping"]["fraction"])
    kept_side = round(COVER_SIZE * np.sqrt(1.0 - fraction))
    border = (COVER_SIZE - kept_side) // 2
    attacked = np.zeros_like(image)
    kept = slice(border, border + kept_side)
    attacked[kept, kept] = image[kept, kept]
    return attacked


ATTACKS: Mapping[str, AttackSpec] = MappingProxyType(
    {
        "jpeg": AttackSpec(jpeg, MappingProxyType({"quality": 75})),
        "gaussian_noise": AttackSpec(gaussian_noise, MappingProxyType({"sigma": 5.0, "seed": 42})),
        "salt_pepper": AttackSpec(salt_pepper, MappingProxyType({"amount": 0.01, "seed": 42})),
        "gaussian_blur": AttackSpec(gaussian_blur, MappingProxyType({"kernel": 3})),
        "median": AttackSpec(median, MappingProxyType({"kernel": 3})),
        "rotation": AttackSpec(rotation, MappingProxyType({"angle": 5.0, "oracle_resync": False})),
        "scaling": AttackSpec(scaling, MappingProxyType({"factor": 0.5})),
        "cropping": AttackSpec(cropping, MappingProxyType({"fraction": 0.1})),
    }
)


def attack_names() -> list[str]:
    """Nazwy ataków w kolejności tabeli z ``01_PROJECT_ASSUMPTIONS.md`` §4.3."""
    return list(ATTACKS)


def resolve_params(name: str, overrides: AttackParams | None = None) -> dict[str, Any]:
    """Zwraca komplet parametrów ataku: domyślne nadpisane przez ``overrides``.

    Wartości tekstowe (np. z CLI) są rzutowane na typ wartości domyślnej;
    ``"true"`` i ``"false"`` dla parametrów logicznych. Wynik trafia do manifestu ataków.

    Raises:
        KeyError: Nieznana nazwa ataku lub parametru.
        ValueError: Wartości nie da się rzutować na typ parametru.
    """
    defaults = _get_spec(name).defaults
    unknown = set(overrides or {}) - set(defaults)
    if unknown:
        raise KeyError(f"Atak {name!r} nie ma parametrów {sorted(unknown)}; dozwolone: {sorted(defaults)}.")
    resolved = dict(defaults)
    for param_name, value in (overrides or {}).items():
        resolved[param_name] = _coerce(param_name, value, defaults[param_name])
    return resolved


def apply_attack(image: np.ndarray, name: str, params: AttackParams | None = None) -> np.ndarray:
    """Wykonuje atak ``name`` z parametrami domyślnymi nadpisanymi przez ``params``."""
    return _get_spec(name).function(image, **resolve_params(name, params))


def apply_cascade(image: np.ndarray, cascade: Cascade) -> np.ndarray:
    """Wykonuje po kolei kroki kaskady ``[(nazwa, parametry), ...]``.

    Raises:
        ValueError: Kaskada jest pusta.
    """
    if not cascade:
        raise ValueError("Kaskada ataków nie może być pusta.")
    attacked = image
    for name, params in cascade:
        attacked = apply_attack(attacked, name, params)
    return attacked


def _get_spec(name: str) -> AttackSpec:
    if name not in ATTACKS:
        raise KeyError(f"Nieznany atak {name!r}; dozwolone: {attack_names()}.")
    return ATTACKS[name]


def _coerce(param_name: str, value: Any, default: Any) -> Any:
    if isinstance(default, bool):
        return _coerce_bool(param_name, value)
    if isinstance(default, int):
        return _coerce_int(param_name, value)
    try:
        return float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Parametr {param_name} musi być liczbą, otrzymano: {value!r}.") from error


def _coerce_bool(param_name: str, value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower() == "true"
    raise ValueError(f"Parametr {param_name} musi być wartością logiczną (true/false), otrzymano: {value!r}.")


def _coerce_int(param_name: str, value: Any) -> int:
    try:
        as_float = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Parametr {param_name} musi być liczbą całkowitą, otrzymano: {value!r}.") from error
    if isinstance(value, bool) or not as_float.is_integer():
        raise ValueError(f"Parametr {param_name} musi być liczbą całkowitą, otrzymano: {value!r}.")
    return int(as_float)


def _rotate(image: np.ndarray, angle: float) -> np.ndarray:
    center = ((COVER_SIZE - 1) / 2.0, (COVER_SIZE - 1) / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (COVER_SIZE, COVER_SIZE),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )


def _resize_interpolation(source_size: int, target_size: int) -> int:
    return cv2.INTER_AREA if target_size < source_size else cv2.INTER_LINEAR


def _to_uint8(image: np.ndarray) -> np.ndarray:
    return np.clip(np.round(image), 0, 255).astype(np.uint8)


def _require_attack_input(image: np.ndarray) -> None:
    if not isinstance(image, np.ndarray) or image.dtype != np.uint8:
        raise TypeError("Atak przyjmuje wyłącznie np.ndarray typu uint8.")
    if image.shape not in (COVER_SHAPE_Y, COVER_SHAPE_RGB):
        raise ValueError(f"Atak przyjmuje obraz {COVER_SHAPE_Y} lub {COVER_SHAPE_RGB}, otrzymano: {image.shape}.")


def _require_int_in_range(name: str, value: int, low: float, high: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or not low <= value <= high:
        raise ValueError(f"Parametr {name} musi być liczbą całkowitą z [{low}, {high}], otrzymano: {value!r}.")


def _require_float_in_range(name: str, value: float, low: float, high: float) -> None:
    if not low <= value <= high:
        raise ValueError(f"Parametr {name} musi należeć do [{low}, {high}], otrzymano: {value}.")


def _require_odd_kernel(kernel: int) -> None:
    if isinstance(kernel, bool) or not isinstance(kernel, (int, np.integer)) or kernel < 1 or kernel % 2 == 0:
        raise ValueError(f"Parametr kernel musi być dodatnią liczbą nieparzystą, otrzymano: {kernel!r}.")
