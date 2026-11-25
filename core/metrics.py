"""Metryki niewidoczności i odporności, progi robocze, raport zbiorczy i mapa różnic.

Specyfikacja: ``03_TOOLS_AND_ENV.md`` §3.1 (definicje), §3.2 (progi) oraz
``02_ARCHITECTURE.md`` §3 (raport zbiorczy z ``results.csv``). PSNR i SSIM liczone
są na obrazach RGB ``uint8`` – dla pary nośnik → obraz ze znakiem (``psnr``, ``ssim``)
i dla pary obraz ze znakiem → obraz po ataku (``attack_psnr``, ``attack_ssim``); BER i NCC
na wektorach bitów ``{0, 1}``. Mapa różnic jest podglądem GUI (``agents/prompts/gui.md`` §6)
i nie trafia do ``results.csv``.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np
import pandas as pd
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

PIXEL_DATA_RANGE: int = 255

PSNR_MIN_DB: float = 38.0
SSIM_MIN: float = 0.95
BER_MAX_ATTACKED: float = 0.15
BER_MAX_UNATTACKED: float = 0.01
NCC_MIN: float = 0.85

RANDOM_GUESS_BER: float = 0.5
"""BER odczytu losowego: ekstrakcja bez informacji o znaku myli średnio połowę bitów."""

NO_ATTACK: str = "none"

SUMMARY_GROUP_COLUMNS: tuple[str, ...] = ("plugin", "params", "profile", "payload", "attack", "attack_params")
SUMMARY_VALUE_COLUMNS: tuple[str, ...] = (
    "psnr",
    "ssim",
    "attack_psnr",
    "attack_ssim",
    "ber",
    "ncc",
    "embed_time_s",
    "extract_time_s",
)
SUMMARY_STATISTICS: tuple[str, ...] = ("mean", "std")
RANGE_STATISTICS: tuple[str, ...] = ("min", "max")
SUMMARY_COUNT_COLUMN: str = "n"

METRIC_DECIMALS: Mapping[str, int] = MappingProxyType(
    {
        "psnr": 2,
        "ssim": 4,
        "attack_psnr": 2,
        "attack_ssim": 4,
        "ber": 4,
        "ncc": 4,
        "bpp": 5,
        "embed_time_s": 4,
        "extract_time_s": 4,
    }
)


@dataclass(frozen=True)
class ThresholdResult:
    """Wynik oceny progów roboczych dla jednego wiersza ``results.csv``.

    ``baseline_ok`` to warunek spójności bazowej (``03_TOOLS_AND_ENV.md`` §3.2): dla wiersza
    z atakiem – ``passed`` wiersza ``none`` tej samej kombinacji obraz × wtyczka × ``params``,
    dla wiersza ``none`` zawsze ``True``.
    """

    psnr_ok: bool
    ssim_ok: bool
    ber_ok: bool
    ncc_ok: bool
    baseline_ok: bool

    @property
    def passed(self) -> bool:
        """Wartość kolumny ``passed``: spełnienie wszystkich progów naraz i warunku spójności bazowej."""
        return self.psnr_ok and self.ssim_ok and self.ber_ok and self.ncc_ok and self.baseline_ok


def psnr(cover: np.ndarray, watermarked: np.ndarray) -> float:
    """PSNR w dB między nośnikiem a obrazem ze znakiem, liczony na RGB.

    Ta sama funkcja daje ``attack_psnr`` dla pary obraz ze znakiem → obraz po ataku.
    Dla obrazów identycznych (MSE = 0) zwraca ``inf``.

    Raises:
        TypeError: Obraz nie jest ``np.ndarray`` typu ``uint8``.
        ValueError: Obraz nie jest RGB ``(H, W, 3)`` lub kształty są różne.
    """
    _require_rgb_pair(cover, watermarked)
    if np.array_equal(cover, watermarked):
        return float("inf")
    return float(peak_signal_noise_ratio(cover, watermarked, data_range=PIXEL_DATA_RANGE))


def ssim(cover: np.ndarray, watermarked: np.ndarray) -> float:
    """SSIM między nośnikiem a obrazem ze znakiem, liczony na RGB z uśrednieniem kanałów.

    Ta sama funkcja daje ``attack_ssim`` dla pary obraz ze znakiem → obraz po ataku.

    Raises:
        TypeError: Obraz nie jest ``np.ndarray`` typu ``uint8``.
        ValueError: Obraz nie jest RGB ``(H, W, 3)`` lub kształty są różne.
    """
    _require_rgb_pair(cover, watermarked)
    return float(structural_similarity(cover, watermarked, channel_axis=2, data_range=PIXEL_DATA_RANGE))


def difference_map(reference: np.ndarray, compared: np.ndarray) -> np.ndarray:
    """Mapa różnic ``max_c |B − A|``: największa bezwzględna różnica kanałów RGB w każdym pikselu.

    Args:
        reference: Obraz odniesienia ``A`` (nośnik albo obraz ze znakiem przed atakiem).
        compared: Obraz porównywany ``B`` (obraz ze znakiem albo obraz po ataku).

    Returns:
        Macierz ``uint8`` o kształcie ``(H, W)`` z wartościami ``0–255``.

    Raises:
        TypeError: Obraz nie jest ``np.ndarray`` typu ``uint8``.
        ValueError: Obraz nie jest RGB ``(H, W, 3)`` lub kształty są różne.
    """
    _require_rgb_pair(reference, compared)
    channel_differences = np.abs(compared.astype(np.int16) - reference.astype(np.int16))
    return channel_differences.max(axis=2).astype(np.uint8)


def ber(reference_bits: np.ndarray, extracted_bits: np.ndarray) -> float:
    """Bitowa stopa błędów ``(1/K) · Σ [w_i ≠ w'_i]``.

    Raises:
        ValueError: Wektory puste, o różnej długości lub z wartościami spoza ``{0, 1}``.
    """
    w, w_prime = _require_bit_pair(reference_bits, extracted_bits)
    return float(np.mean(w != w_prime))


def ncc(reference_bits: np.ndarray, extracted_bits: np.ndarray) -> float:
    """Wycentrowana korelacja znormalizowana (Pearsona) na bitach ``{0, 1}``.

    ``Σ (w_i − w̄)(w'_i − w̄') / sqrt(Σ (w_i − w̄)² · Σ (w'_i − w̄')²)`` według Verma i Jha (2015,
    równ. 3) oraz Islam i Laskar (2018, równ. 11). Wynik należy do ``[−1, 1]``: ``1`` dla idealnego
    odtworzenia, ``−1`` dla odwrócenia wszystkich bitów, wartość oczekiwana ``0`` dla odczytu losowego
    niezależnie od udziału jedynek w ładunku. Wektor stały (same zera albo same jedynki) daje zerowy
    mianownik i NCC = 0.

    Raises:
        ValueError: Wektory puste, o różnej długości lub z wartościami spoza ``{0, 1}``.
    """
    w, w_prime = (bits.astype(np.float64) for bits in _require_bit_pair(reference_bits, extracted_bits))
    w_centered = w - w.mean()
    w_prime_centered = w_prime - w_prime.mean()
    denominator = float(np.sqrt(np.sum(w_centered * w_centered) * np.sum(w_prime_centered * w_prime_centered)))
    if denominator == 0.0:
        return 0.0
    return float(np.sum(w_centered * w_prime_centered) / denominator)


def evaluate_thresholds(
    psnr_db: float,
    ssim_value: float,
    ber_value: float,
    ncc_value: float,
    attack: str,
    baseline_passed: bool | None = None,
) -> ThresholdResult:
    """Ocenia progi robocze z ``03_TOOLS_AND_ENV.md`` §3.2.

    Dla ``attack == "none"`` próg BER zaostrza się do 0.01 (wymóg poprawności metody
    bez ataku), dla pozostałych wariantów wynosi 0.15. Wiersz z atakiem może zostać
    zaliczony wyłącznie wtedy, gdy zaliczony został jego wiersz bazowy ``none``, więc stan
    ``none = False``, ``atak = True`` jest wykluczony.

    Args:
        baseline_passed: ``passed`` wiersza ``none`` tej samej kombinacji obraz × wtyczka × ``params``;
            wymagany dla wariantu z atakiem, ignorowany dla ``none``.

    Raises:
        ValueError: Wariant z atakiem bez ``baseline_passed``.
    """
    unattacked = attack == NO_ATTACK
    if not unattacked and baseline_passed is None:
        raise ValueError(f"Wariant z atakiem {attack!r} wymaga statusu passed wiersza bazowego {NO_ATTACK!r}.")
    return ThresholdResult(
        psnr_ok=bool(psnr_db >= PSNR_MIN_DB),
        ssim_ok=bool(ssim_value >= SSIM_MIN),
        ber_ok=bool(ber_value <= (BER_MAX_UNATTACKED if unattacked else BER_MAX_ATTACKED)),
        ncc_ok=bool(ncc_value >= NCC_MIN),
        baseline_ok=unattacked or bool(baseline_passed),
    )


def summarize_results(results: pd.DataFrame, statistics: Sequence[str] = SUMMARY_STATISTICS) -> pd.DataFrame:
    """Raport zbiorczy: średnia, odchylenie standardowe i liczebność ``n`` w grupach.

    Grupowanie po ``plugin, params, profile, payload, attack, attack_params``. Odchylenie
    standardowe jest próbkowe (``ddof=1``), bo obrazy zbioru testowego są próbą; dla
    grupy z ``n = 1`` ma wartość ``NaN``. ``attack_psnr`` i ``attack_ssim`` wierszy
    ``none`` są puste (``NaN``), więc ich statystyki w tych grupach też są ``NaN``.

    Args:
        results: Wiersze ``results.csv``.
        statistics: Statystyki ``pandas`` w kolejności kolumn; scenariusze analizy dodają
            ``RANGE_STATISTICS`` (wąsy min–max wykresów).

    Returns:
        Ramka z kolumnami grupującymi, kolumnami ``<metryka>_<statystyka>`` dla metryk
        ``SUMMARY_VALUE_COLUMNS`` oraz kolumną ``n``.

    Raises:
        ValueError: Brak wymaganej kolumny ``results.csv``.
    """
    group_columns = list(SUMMARY_GROUP_COLUMNS)
    value_columns = list(SUMMARY_VALUE_COLUMNS)
    missing = [column for column in group_columns + value_columns if column not in results.columns]
    if missing:
        raise ValueError(f"Brak kolumn w wynikach: {', '.join(missing)}.")

    grouped = results.groupby(group_columns, sort=True, dropna=False)
    summary = grouped[value_columns].agg(list(statistics))
    summary.columns = [f"{metric}_{statistic}" for metric, statistic in summary.columns]
    summary[SUMMARY_COUNT_COLUMN] = grouped.size()
    return summary.reset_index()


def _require_rgb_pair(cover: np.ndarray, watermarked: np.ndarray) -> None:
    for image in (cover, watermarked):
        if not isinstance(image, np.ndarray) or image.dtype != np.uint8:
            raise TypeError("Obraz musi być obiektem numpy.ndarray typu uint8.")
        if image.ndim != 3 or image.shape[2] != 3:
            raise ValueError(f"Oczekiwano obrazu RGB (H, W, 3), otrzymano: {image.shape}.")
    if cover.shape != watermarked.shape:
        raise ValueError(f"Różne kształty obrazów: {cover.shape} i {watermarked.shape}.")


def _require_bit_pair(reference_bits: np.ndarray, extracted_bits: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    w = np.asarray(reference_bits).ravel()
    w_prime = np.asarray(extracted_bits).ravel()
    if w.size == 0:
        raise ValueError("Wektor bitów nie może być pusty.")
    if w.size != w_prime.size:
        raise ValueError(f"Różne długości wektorów bitów: {w.size} i {w_prime.size}.")
    for bits in (w, w_prime):
        if not np.isin(bits, (0, 1)).all():
            raise ValueError("Wektor bitów może zawierać wyłącznie wartości 0 i 1.")
    return w.astype(np.uint8), w_prime.astype(np.uint8)
