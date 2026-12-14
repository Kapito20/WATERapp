"""Środowisko treningu generatora ataku adwersarialnego ``dl_adv``.

Generator
``core.dl_attacks.AdversarialGenerator`` uczy się perturbacji luminancji ``δ_Y = ε·tanh(G)``, która
zbliża odczyt wtyczek wyroczni do losowego (BER = 0,5, NCC = 0) przy zachowanym SSIM::

    L = λ1·(1 − SSIM) + λ2·mean_k (0,5 − BER~_k)² + λ3·mean_k |NCC~_k| + λ_sat·mean relu(|G| − 3)²

Ostatni wyraz trzyma wyjście ``G`` przed tanh w zakresie z niezerowym gradientem: bez niego
``|G|`` rosło do tysięcy, tanh nasycało się w każdym pikselu i generator przestawał się uczyć.

* Dane w RAM: procesy robocze ``DataLoader`` osadzają znak prawdziwymi wtyczkami wyroczni potokiem
  silnika (pomost YCbCr ``core.image_mgr``) z losowym ładunkiem profilu A i losowym kluczem
  ``seed ≠ 42``; nic nie trafia do ``workspace/``.
* Krok treningu: obraz po ataku ``round_STE(I_w + δ_Y)`` (ta sama ``δ_Y`` w R, G i B), SSIM
  różniczkowalne zgodne z ``core.metrics.ssim`` i różniczkowalne odpowiedniki ekstraktorów
  (``training/surrogate_extractors.py``); w partii każda wtyczka wyroczni ma tyle samo próbek.
* Ewaluacja walidacyjna w warunkach benchmarku (klucz ``seed = 42``, logo ``src/logo.png``):
  prawdziwe ``plugin.extract()`` i ``core.metrics`` dla wtyczek wyroczni i celów transferu (LSB, DCT,
  HiDDeN) wraz z dwoma odniesieniami szumowymi o równym ``attack_psnr``: ``gaussian_noise``
  niezależnym w R, G i B (przewaga ΔBER) i szumem achromatycznym ``δR = δG = δB = n`` (przewaga ΔBER_Y).
  Perturbacja ``dl_adv`` jest achromatyczna (``ΔY = δ_Y``), więc przy równym PSNR RGB niesie do Y tę
  samą energię co szum achromatyczny, a szum niezależny wnosi do Y tylko ``0,299² + 0,587² + 0,114²
  ≈ 0,447`` tej energii (−3,5 dB). Wtyczki ``Grayscale`` czytają wyłącznie Y, więc ΔBER miesza zysk
  adwersarialny z koncentracją mocy w luminancji, a ΔBER_Y mierzy sam zysk adwersarialny.
* Podział danych: pozycje 0–99 listy ``sorted()`` nazw ``BOWS2/cover`` to zbiór testowy benchmarku,
  100–499 walidacja, od 500 trening; pozostałe foldery ``--data`` są w całości treningowe, a każda
  epoka losuje z domen po tyle samo obrazów (1:1). Rozłączność ze zbiorem testowym, ``bows2_100/``,
  ``classic/`` i ``src/`` jest sprawdzana po ścieżkach i SHA-256.
* Po każdej epoce zapisywany jest checkpoint (wagi i metadane), a epoka najlepsza wg kryterium wyboru
  (``SELECTION_EPSILON``, ``SELECTION_MIN_SSIM``) trafia też do ``<output>_best.pt``. Stan wznowienia ``<output>_state.pt``
  powstaje co ``--save-every`` kroków, po treningu epoki i po jej walidacji; ``--resume`` kontynuuje
  od zapisanego kroku z tymi samymi partiami, co przebieg bez przerwy.
* Zatrzymanie bez utraty postępu: Ctrl+C albo utworzenie pliku ``<output>.stop`` kończy trening po
  bieżącym kroku z zapisem stanu (kod wyjścia 130); ponowne Ctrl+C przerywa natychmiast, a stan
  pozostaje z ostatniego zapisu.
* Ocena zapisanego checkpointu: ``--evaluate <checkpoint> --records <csv>`` – pierwsze
  ``--val-count`` obrazów walidacji (rozłącznych ze zbiorem testowym i z obrazami treningowymi
  checkpointu) dla budżetów ``--val-epsilons``; wiersz na obraz × wtyczka × ε trafia do CSV dopiero
  po ukończeniu oceny, a zatrzymanie (Ctrl+C albo plik ``<csv>.stop``) kończy ją bez pliku wyników.

Uruchomienie z korzenia repozytorium::

    python -m training.adversarial_env --data workspace/datasets/BOWS2/cover workspace/datasets/coco9k --device cuda
    python -m training.adversarial_env --data workspace/datasets/BOWS2/cover workspace/datasets/coco9k --resume
    python -m training.adversarial_env --evaluate core/checkpoints/dl_adv_generator.pt --records dl_adv_eval.csv --val-epsilons 2 4 6 8
"""

import argparse
import concurrent.futures
import functools
import math
import multiprocessing
import os
import signal
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import FrameType
from typing import Any, TypeVar

import numpy as np
import pandas as pd
import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader, Dataset, Sampler

from core import attack_mgr, engine, metrics, payload_mgr
from core.dl_attacks import (
    CHECKPOINTS_DIR,
    EPSILON_MAX,
    AdversarialGenerator,
    file_sha256,
    generator_signature,
)
from core.image_mgr import is_image_name, load_image
from core.storage_mgr import WORKSPACE_DIR
from plugins.base_plugin import BasePlugin
from training.surrogate_extractors import (
    PIXEL_MAX,
    SurrogateExtractor,
    rgb_to_luminance_ste,
    round_ste,
    soft_bit_error_rate,
    stack_key_material,
    surrogate_for,
)

PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
DATASETS_DIR: Path = WORKSPACE_DIR / "datasets"
SPLIT_SOURCE_DIR: Path = DATASETS_DIR / "BOWS2" / "cover"
TEST_SET_SIZE: int = 100
"""Pozycje 0–99 listy ``sorted()`` nazw ``SPLIT_SOURCE_DIR``: zbiór testowy benchmarku (identyczny z ``bows2_100/``)."""
VALIDATION_END: int = 500
"""Pozycje 100–499: walidacja; od 500: trening."""
PROTECTED_DIRS: tuple[Path, ...] = (DATASETS_DIR / "bows2_100", DATASETS_DIR / "classic", PROJECT_ROOT / "src")
DEFAULT_OUTPUT: Path = CHECKPOINTS_DIR / "dl_adv_generator.pt"
TRAINING_STATE_SUFFIX: str = "_state"
BEST_CHECKPOINT_SUFFIX: str = "_best"
STOP_FILE_SUFFIX: str = ".stop"
STOPPED_EXIT_CODE: int = 130
"""Kod wyjścia po zatrzymaniu (128 + SIGINT), aby łańcuch komend siatki kalibracji nie ruszył dalej."""

ORACLE_PLUGIN_KEYS: tuple[str, ...] = ("dwt", "dwt_dct", "dwt_svd", "dct_stdm")
TRANSFER_PLUGIN_KEYS: tuple[str, ...] = ("lsb", "dct", "hidden")
PAYLOAD_PROFILE: payload_mgr.PayloadProfile = payload_mgr.PROFILES["A"]
BENCHMARK_KEY: int = 42
KEY_LOW: int = 0
KEY_HIGH: int = 2**31 - 1
VALIDATION_LOGO: Path = PROJECT_ROOT / "src" / "logo.png"
RANDOM_READ_BER: float = metrics.RANDOM_GUESS_BER

EPSILON_GRID: tuple[float, ...] = (2.0, 4.0, 6.0, 8.0)
EPSILON_DISCRETE: str = "discrete"
EPSILON_CONTINUOUS: str = "continuous"
EPSILON_MODES: tuple[str, ...] = (EPSILON_DISCRETE, EPSILON_CONTINUOUS)
DEFAULT_VALIDATION_EPSILONS: tuple[float, ...] = (4.0,)
SELECTION_EPSILON: float = 4.0
SELECTION_MIN_SSIM: float = 0.95
"""Kryterium wyboru (konfiguracja siatki i najlepsza epoka treningu): największa średnia ΔBER
(względem szumu RGB) wtyczek wyroczni przy ``ε = 4`` przy średnim ``attack_ssim`` wyroczni ≥ 0,95."""
SELECTION_COLUMNS: tuple[str, ...] = ("ber_advantage", "attack_ssim")

DEFAULT_EPOCHS: int = 10
DEFAULT_BATCH_SIZE: int = 8
DEFAULT_LEARNING_RATE: float = 2e-4
DEFAULT_VAL_COUNT: int = VALIDATION_END - TEST_SET_SIZE
DEFAULT_SEED: int = 0
DEFAULT_WORKERS: int = 6
GENERATOR_BATCH: int = 8
LOG_EVERY_STEPS: int = 100
DEFAULT_SAVE_EVERY_STEPS: int = 250
"""Ok. 100 s treningu na RTX 3050 (0,4 s na krok); zapis stanu (generator i Adam, ok. 23 MB) trwa ułamek sekundy."""
MIXED_PRECISION_DTYPE: torch.dtype = torch.bfloat16
"""bfloat16 ma zakres wykładnika float32: aktywacje dekodera rosną w treningu do ok. 6·10⁴ i w float16
(maks. 65 504) przechodzą w ``inf``; czas kroku jak float16."""
SATURATION_THRESHOLD: float = 3.0
"""Próg ``|G|`` kary nasycenia: ``tanh(3) ≈ 0,995``, więc pełny budżet ``ε`` pozostaje osiągalny,
a pochodna ``1 − tanh²`` nie spada poniżej ok. 0,01 (bez kary ``|G|`` rosło do ok. 6·10³)."""
MIN_GRADIENT_SCALE: float = 1.0
"""Skala ``GradScaler`` startuje od 2¹⁶ i maleje o połowę po każdym kroku z nieskończonym gradientem;
spadek poniżej 1 oznacza powtarzające się kroki odrzucone, a przy skali 0 wagi stają się NaN."""
SAMPLE_SEED_HIGH: int = 2**63 - 1
HASH_THREADS: int = 8

SSIM_WINDOW: int = 7
SSIM_K1: float = 0.01
SSIM_K2: float = 0.03
CORRELATION_EPS: float = 1e-12

NOISE_REFERENCE_SEED: int = 42
NOISE_PSNR_TOLERANCE_DB: float = 0.05
NOISE_SECANT_STEPS: int = 8
NOISE_SIGMA_MIN: float = 1e-2
NOISE_SIGMA_MAX: float = attack_mgr.PARAM_RANGES["gaussian_noise"]["sigma"][1]
ROUNDING_NOISE_VARIANCE: float = 1.0 / 12.0
MSE_FLOOR: float = 1e-12

T = TypeVar("T")
R = TypeVar("R")
NoiseFunction = Callable[[np.ndarray, float], np.ndarray]


@dataclass(frozen=True)
class LossWeights:
    """Wagi λ straty ``λ1·(1 − SSIM) + λ2·mean_k (0,5 − BER~_k)² + λ3·mean_k |NCC~_k| + λ_sat·mean relu(|G| − 3)²``."""

    ssim: float = 3.0
    ber: float = 4.0
    ncc: float = 1.0
    saturation: float = 1.0


@dataclass(frozen=True)
class TrainingConfig:
    """Parametry wywołania skryptu."""

    data: tuple[Path, ...]
    output: Path
    epochs: int
    max_images: int | None
    val_count: int
    validation_epsilons: tuple[float, ...]
    batch_size: int
    learning_rate: float
    loss_weights: LossWeights
    epsilon_mode: str
    seed: int
    device: torch.device
    workers: int
    resume: bool
    save_every: int = DEFAULT_SAVE_EVERY_STEPS


@dataclass(frozen=True)
class EvaluationConfig:
    """Parametry oceny zapisanego checkpointu (``--evaluate``)."""

    checkpoint: Path
    records: Path
    val_count: int
    validation_epsilons: tuple[float, ...]
    device: torch.device
    workers: int


@dataclass
class EpochProgress:
    """Ukończone kroki bieżącej epoki i sumy miar treningu (średnie epoki nie zależą od przerw)."""

    step: int = 0
    totals: dict[str, float] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)

    def add(self, values: Mapping[str, float]) -> None:
        """Dolicza miary ukończonego kroku."""
        self.step += 1
        for name, value in values.items():
            self.totals[name] = self.totals.get(name, 0.0) + value
            self.counts[name] = self.counts.get(name, 0) + 1

    def means(self) -> dict[str, float]:
        """Średnie miar z dotychczasowych kroków epoki."""
        return {name: self.totals[name] / self.counts[name] for name in self.totals}


class TrainingStopped(Exception):
    """Trening zatrzymany na prośbę użytkownika; stan wznowienia pozostaje z ostatniego zapisu."""


class StopRequest:
    """Prośba o zatrzymanie treningu: Ctrl+C (SIGINT) albo plik zatrzymania obok checkpointu.

    Obsługa SIGINT tylko ustawia flagę, więc bieżący krok i zapis stanu kończą się w całości; po
    pierwszym Ctrl+C wraca obsługa domyślna, a ponowne Ctrl+C przerywa natychmiast. Plik zatrzymania
    działa także dla procesu uruchomionego bez konsoli i jest usuwany przy wejściu i wyjściu.
    """

    def __init__(self, stop_file: Path) -> None:
        """Zapamiętuje ścieżkę pliku zatrzymania."""
        self.stop_file = stop_file
        self.interrupted = False
        self._previous_handler: Any = None

    def __enter__(self) -> "StopRequest":
        """Usuwa pozostały plik zatrzymania i przejmuje obsługę SIGINT."""
        self.stop_file.unlink(missing_ok=True)
        self._previous_handler = signal.signal(signal.SIGINT, self._interrupt)
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Przywraca poprzednią obsługę SIGINT i usuwa plik zatrzymania."""
        previous = signal.default_int_handler if self._previous_handler is None else self._previous_handler
        signal.signal(signal.SIGINT, previous)
        self.stop_file.unlink(missing_ok=True)

    def _interrupt(self, signum: int, frame: FrameType | None) -> None:
        self.interrupted = True
        signal.signal(signal.SIGINT, signal.default_int_handler)

    @property
    def requested(self) -> bool:
        """Czy zgłoszono zatrzymanie (Ctrl+C albo plik zatrzymania)."""
        return self.interrupted or self.stop_file.is_file()

    def raise_if_requested(self, message: str) -> None:
        """Zgłasza ``TrainingStopped`` z opisem miejsca zatrzymania, jeśli zgłoszono zatrzymanie."""
        if self.requested:
            raise TrainingStopped(message)


@contextmanager
def stop_on_request(stop_file: Path, interrupted_message: str) -> Iterator[StopRequest]:
    """``StopRequest``, w którym przerwanie procesów po zgłoszeniu zatrzymania staje się ``TrainingStopped``.

    Na Windows Ctrl+C trafia też do procesów puli ewaluacji: zadanie zwraca ``KeyboardInterrupt`` albo
    proces kończy się i pula jest uszkodzona. Bez zgłoszonego zatrzymania wyjątek przechodzi bez zmian.
    """
    with StopRequest(stop_file) as stop:
        try:
            yield stop
        except (KeyboardInterrupt, concurrent.futures.BrokenExecutor) as error:
            if not stop.requested:
                raise
            raise TrainingStopped(interrupted_message) from error


@dataclass(frozen=True)
class DataSplit:
    """Pliki treningowe (osobno dla każdej domeny ``--data``) i walidacyjne z sumami SHA-256."""

    domains: tuple[tuple[Path, ...], ...]
    validation: tuple[Path, ...]
    digests: Mapping[Path, str]

    @property
    def training(self) -> list[Path]:
        """Pliki treningowe wszystkich domen w kolejności domen."""
        return [path for domain in self.domains for path in domain]


@dataclass(frozen=True)
class SampleSpec:
    """Próbka treningowa: obraz, wtyczka wyroczni, ziarno klucza i ładunku oraz budżet ``ε``."""

    file_index: int
    plugin_index: int
    seed: int
    epsilon: float


@dataclass(frozen=True)
class EvaluationTask:
    """Ocena jednego obrazu walidacyjnego ze znakiem wtyczki po ataku ``dl_adv`` z budżetem ``epsilon``."""

    plugin_key: str
    image_index: int
    cover_path: Path
    epsilon: float
    watermarked: np.ndarray
    attacked: np.ndarray


@dataclass
class Trainer:
    """Generator, optymalizator, skaler gradientu mieszanej precyzji i odpowiedniki wyroczni."""

    generator: AdversarialGenerator
    optimizer: torch.optim.Optimizer
    scaler: torch.amp.GradScaler
    surrogates: tuple[SurrogateExtractor, ...]
    loss_weights: LossWeights
    device: torch.device

    @property
    def mixed_precision(self) -> bool:
        """Autocast bfloat16 generatora wyłącznie na CUDA."""
        return self.device.type == "cuda"

    def autocast(self) -> torch.autocast:
        """Kontekst bfloat16 dla przejścia generatora na CUDA; na CPU nieaktywny.

        ``GradScaler`` pozostaje włączony nie dla zakresu (bfloat16 go nie wymaga), lecz jako pominięcie
        kroku z nieskończonym gradientem, który bez niego od razu trafiłby do wag przez Adama.
        """
        return torch.autocast(device_type="cuda", dtype=MIXED_PRECISION_DTYPE, enabled=self.mixed_precision)


def require_stable_gradient_scale(scaler: torch.amp.GradScaler, where: str) -> None:
    """Przerywa trening, zanim powtarzające się nieskończone gradienty wyzerują skalę i wagi staną się NaN.

    Raises:
        FloatingPointError: Skala włączonego ``GradScaler`` spadła poniżej ``MIN_GRADIENT_SCALE``; stan
            wznowienia pozostaje z ostatniego zapisu (wagi skończone).
    """
    if scaler.is_enabled() and scaler.get_scale() < MIN_GRADIENT_SCALE:
        raise FloatingPointError(
            f"Skala gradientu {scaler.get_scale():g} < {MIN_GRADIENT_SCALE:g} {where}: powtarzające się kroki "
            "z nieskończonym gradientem; stan wznowienia pozostaje z ostatniego zapisu."
        )


def list_images(folder: Path) -> list[Path]:
    """Pliki obrazów leżące wprost w folderze w kolejności ``sorted()`` nazw."""
    names = sorted(entry.name for entry in folder.iterdir() if entry.is_file() and is_image_name(entry.name))
    return [folder / name for name in names]


def split_source_files(source: Path = SPLIT_SOURCE_DIR) -> tuple[list[Path], list[Path], list[Path]]:
    """Zbiór testowy, walidacyjny i pula treningowa z pozycji listy ``sorted()`` nazw ``source``.

    Raises:
        FileNotFoundError: Brak folderu ``source``.
        ValueError: Folder ma nie więcej obrazów niż ``VALIDATION_END``.
    """
    if not source.is_dir():
        raise FileNotFoundError(f"Brak zbioru źródłowego podziału danych: {source}.")
    files = list_images(source)
    if len(files) <= VALIDATION_END:
        raise ValueError(f"Zbiór {source} ma {len(files)} obrazów, podział danych wymaga więcej niż {VALIDATION_END}.")
    return files[:TEST_SET_SIZE], files[TEST_SET_SIZE:VALIDATION_END], files[VALIDATION_END:]


def protected_files(source: Path = SPLIT_SOURCE_DIR) -> list[Path]:
    """Pliki wyłączone z treningu i walidacji: zbiór testowy oraz obrazy ``PROTECTED_DIRS``."""
    test_files = split_source_files(source)[0]
    return [*test_files, *(path for folder in PROTECTED_DIRS if folder.is_dir() for path in list_images(folder))]


def file_digests(paths: Iterable[Path]) -> dict[Path, str]:
    """Sumy SHA-256 plików liczone równolegle (odczyt dysku i ``hashlib`` zwalniają GIL)."""
    unique = list(dict.fromkeys(paths))
    with concurrent.futures.ThreadPoolExecutor(max_workers=HASH_THREADS) as pool:
        return dict(zip(unique, pool.map(file_sha256, unique), strict=True))


def require_disjoint(candidates: Mapping[Path, str], protected: Sequence[Path]) -> None:
    """Asercja rozłączności: żaden plik treningowy ani walidacyjny nie jest plikiem chronionym ani jego kopią.

    Args:
        candidates: Pliki treningowe i walidacyjne z sumami SHA-256.
        protected: Zbiór testowy i pozostałe pliki chronione (``protected_files``).

    Raises:
        ValueError: Ta sama ścieżka albo ta sama suma SHA-256 co plik chroniony.
    """
    protected_paths = {path.resolve(): path for path in protected}
    protected_digests = {digest: path for path, digest in file_digests(protected).items()}
    for path, digest in candidates.items():
        clash = protected_paths.get(path.resolve()) or protected_digests.get(digest)
        if clash is not None:
            raise ValueError(f"Plik {path} pokrywa się z plikiem chronionym {clash} (zbiór testowy, classic/ lub src/).")


def build_split(
    data_dirs: Sequence[Path], max_images: int | None, val_count: int, seed: int, source: Path = SPLIT_SOURCE_DIR
) -> DataSplit:
    """Podział danych z asercją rozłączności.

    Folder ``source`` w ``data_dirs`` wnosi do treningu pozycje od ``VALIDATION_END``, pozostałe foldery
    wszystkie obrazy. ``max_images`` ogranicza trening do tylu obrazów (po równo z każdej domeny,
    deterministycznie z ziarna ``seed``) i walidację do ``min(val_count, max_images)`` pierwszych pozycji.

    Raises:
        FileNotFoundError: Brak folderu danych.
        ValueError: Pusty folder danych, niedodatnie limity albo plik pokrywający się ze zbiorem chronionym.
    """
    if val_count < 1 or (max_images is not None and max_images < 1):
        raise ValueError(f"Liczby obrazów muszą być dodatnie: val_count={val_count}, max_images={max_images}.")
    _, validation, source_training = split_source_files(source)
    domains = [_domain_files(folder, source, source_training) for folder in data_dirs]
    if max_images is not None:
        rng = np.random.default_rng(seed)
        per_domain = max(1, max_images // len(domains))
        domains = [_domain_subset(files, per_domain, rng) for files in domains]
    validation = validation[: min(val_count, max_images or val_count)]
    digests = file_digests([*(path for files in domains for path in files), *validation])
    require_disjoint(digests, protected_files(source))
    return DataSplit(domains=tuple(tuple(files) for files in domains), validation=tuple(validation), digests=digests)


def _domain_files(folder: Path, source: Path, source_training: list[Path]) -> list[Path]:
    if not folder.is_dir():
        raise FileNotFoundError(f"Brak folderu danych treningowych: {folder}.")
    files = source_training if folder.resolve() == source.resolve() else list_images(folder)
    if not files:
        raise ValueError(f"Folder danych treningowych nie zawiera obrazów: {folder}.")
    return files


def _domain_subset(files: list[Path], count: int, rng: np.random.Generator) -> list[Path]:
    chosen = np.sort(rng.permutation(len(files))[: min(count, len(files))])
    return [files[index] for index in chosen]


def draw_training_key(rng: np.random.Generator) -> int:
    """Klucz wtyczki z ``[0, 2³¹ − 1] \\ {42}`` z rozkładu jednostajnego (klucz benchmarku nie występuje w treningu)."""
    key = int(rng.integers(KEY_LOW, KEY_HIGH))
    return key + int(key >= BENCHMARK_KEY)


def draw_epsilons(rng: np.random.Generator, count: int, mode: str) -> np.ndarray:
    """Budżety ``ε_train``: jednostajnie z siatki ``EPSILON_GRID`` albo z przedziału ``(0, ε_max]``."""
    if mode == EPSILON_DISCRETE:
        return rng.choice(np.asarray(EPSILON_GRID), size=count)
    return EPSILON_MAX * (1.0 - rng.random(count))


@functools.lru_cache(maxsize=None)
def plugin_info(key: str) -> engine.PluginInfo:
    """Wtyczka z rejestru silnika (bufor procesu, także procesu roboczego)."""
    return engine.get_plugin(key)


@functools.lru_cache(maxsize=None)
def oracle_surrogates(keys: tuple[str, ...] = ORACLE_PLUGIN_KEYS) -> tuple[SurrogateExtractor, ...]:
    """Odpowiedniki wtyczek wyroczni z domyślnymi ``params`` dla ładunku profilu A."""
    return tuple(surrogate_for(plugin_info(key), PAYLOAD_PROFILE.n_bits) for key in keys)


@functools.lru_cache(maxsize=None)
def benchmark_plugin(key: str) -> BasePlugin:
    """Instancja wtyczki z domyślnymi ``params`` silnika, w tym kluczem benchmarku ``seed = 42``."""
    info = plugin_info(key)
    return info.plugin_class(**engine.resolve_plugin_params(info))


@functools.lru_cache(maxsize=1)
def validation_bits() -> np.ndarray:
    """Ładunek walidacji: logo ``src/logo.png`` w profilu A (jak ``engine.make_payload("logo")``)."""
    return engine.make_payload(engine.PAYLOAD_LOGO, VALIDATION_LOGO).bits(VALIDATION_LOGO.name, PAYLOAD_PROFILE)


class WatermarkedDataset(Dataset):
    """Obrazy treningowe ze znakiem wtyczki wyroczni osadzonym w RAM procesu roboczego ``DataLoader``.

    Każda próbka ma losowy ładunek profilu A i losowy klucz ``≠ 42`` wyznaczone przez ``SampleSpec.seed``,
    więc zawartość partii nie zależy od liczby procesów roboczych.
    """

    def __init__(self, files: Sequence[Path], oracle_keys: tuple[str, ...] = ORACLE_PLUGIN_KEYS) -> None:
        """Zapamiętuje pliki i klucze wtyczek wyroczni (odpowiedniki budowane leniwie w procesie)."""
        self.files = list(files)
        self.oracle_keys = oracle_keys

    def __len__(self) -> int:
        """Liczba obrazów treningowych."""
        return len(self.files)

    def __getitem__(self, sample: SampleSpec) -> dict[str, Any]:  # type: ignore[override]
        """Obraz RGB ze znakiem ``(3, 512, 512)``, ładunek, wtyczka, ``ε`` i materiał klucza odpowiednika."""
        rng = np.random.default_rng(sample.seed)
        key = draw_training_key(rng)
        bits = rng.integers(0, 2, PAYLOAD_PROFILE.n_bits, dtype=np.uint8)
        surrogate = oracle_surrogates(self.oracle_keys)[sample.plugin_index]
        info = plugin_info(self.oracle_keys[sample.plugin_index])
        cover = load_image(self.files[sample.file_index])
        watermarked, _ = engine._embed_one(surrogate.keyed_plugin(key), info, cover, bits)
        reference = None if info.is_blind else engine._to_plugin_space(cover, info)[0]
        return {
            "image": torch.from_numpy(watermarked).permute(2, 0, 1).contiguous(),
            "bits": torch.from_numpy(bits),
            "plugin": sample.plugin_index,
            "epsilon": sample.epsilon,
            "key": surrogate.key_material(key, reference),
        }


def collate_samples(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Partia: obrazy, ładunki, wtyczki, ``ε`` i materiał klucza zgrupowany po wtyczce w kolejności próbek."""
    plugins = [int(item["plugin"]) for item in items]
    return {
        "image": torch.stack([item["image"] for item in items]),
        "bits": torch.stack([item["bits"] for item in items]),
        "plugin": torch.tensor(plugins),
        "epsilon": torch.tensor([item["epsilon"] for item in items], dtype=torch.float32),
        "keys": {
            index: stack_key_material([item["key"] for item in items if item["plugin"] == index])
            for index in sorted(set(plugins))
        },
    }


class BalancedBatchSampler(Sampler[list[SampleSpec]]):
    """Partie z domen w proporcji 1:1 i z równą liczbą próbek każdej wtyczki wyroczni.

    Losowanie zależy wyłącznie od ``(seed, epoka)``: wznowiony trening odtwarza kolejność danych,
    klucze, ładunki i budżety ``ε`` kolejnych epok.
    """

    def __init__(
        self, domain_sizes: Sequence[int], plugin_count: int, batch_size: int, epsilon_mode: str, seed: int
    ) -> None:
        """Zapamiętuje rozmiary domen (kolejne odcinki indeksów ``WatermarkedDataset``) i parametry losowania."""
        self.domain_sizes = list(domain_sizes)
        self.offsets = np.cumsum([0, *self.domain_sizes[:-1]])
        self.per_domain = min(self.domain_sizes)
        self.plugin_count = plugin_count
        self.batch_size = batch_size
        self.epsilon_mode = epsilon_mode
        self.seed = seed
        self.epoch = 1
        self.start_batch = 0

    def set_epoch(self, epoch: int, start_batch: int = 0) -> None:
        """Numer epoki wyznaczający losowanie kolejnej iteracji i liczba jej pierwszych partii do pominięcia.

        Pominięte partie są losowane jak zwykle, więc po wznowieniu w trakcie epoki kolejne partie
        są identyczne z przebiegiem bez przerwy.
        """
        self.epoch = epoch
        self.start_batch = start_batch

    def __len__(self) -> int:
        """Liczba wszystkich partii epoki, łącznie z pomijanymi (ostatnia może być niepełna)."""
        return math.ceil(self.per_domain * len(self.domain_sizes) / self.batch_size)

    def __iter__(self) -> Iterator[list[SampleSpec]]:
        """Partie ``SampleSpec`` epoki ``self.epoch`` od partii ``self.start_batch``."""
        rng = np.random.default_rng([self.seed, self.epoch])
        chosen = np.concatenate(
            [
                offset + rng.permutation(size)[: self.per_domain]
                for offset, size in zip(self.offsets, self.domain_sizes, strict=True)
            ]
        )
        order = rng.permutation(chosen)
        for batch_index, start in enumerate(range(0, len(order), self.batch_size)):
            files = order[start : start + self.batch_size]
            plugins = (int(rng.integers(self.plugin_count)) + np.arange(len(files))) % self.plugin_count
            seeds = rng.integers(0, SAMPLE_SEED_HIGH, len(files))
            epsilons = draw_epsilons(rng, len(files), self.epsilon_mode)
            if batch_index < self.start_batch:
                continue
            yield [
                SampleSpec(int(file_index), int(plugin), int(seed), float(epsilon))
                for file_index, plugin, seed, epsilon in zip(files, plugins, seeds, epsilons, strict=True)
            ]


def ssim_per_image(reference: torch.Tensor, compared: torch.Tensor) -> torch.Tensor:
    """SSIM obrazów RGB ``(B, 3, H, W)`` w poziomach jasności, zgodne z ``core.metrics.ssim``.

    Jak ``skimage.metrics.structural_similarity`` z ``data_range=255``: okno jednostajne 7x7, wariancje
    i kowariancja próbkowe (czynnik ``N/(N − 1)``), średnia mapy bez pasa 3 px przy brzegach
    (``avg_pool2d`` bez dopełnienia daje dokładnie ten obszar) oraz średnia kanałów.

    Returns:
        ``(B,)`` – SSIM każdego obrazu.
    """
    x = reference / PIXEL_MAX
    y = compared / PIXEL_MAX
    count = SSIM_WINDOW * SSIM_WINDOW
    covariance_scale = count / (count - 1)

    def local_mean(values: torch.Tensor) -> torch.Tensor:
        return F.avg_pool2d(values, SSIM_WINDOW, stride=1)

    mean_x, mean_y = local_mean(x), local_mean(y)
    variance_x = covariance_scale * (local_mean(x * x) - mean_x * mean_x)
    variance_y = covariance_scale * (local_mean(y * y) - mean_y * mean_y)
    covariance = covariance_scale * (local_mean(x * y) - mean_x * mean_y)
    c1, c2 = SSIM_K1**2, SSIM_K2**2
    similarity = ((2 * mean_x * mean_y + c1) * (2 * covariance + c2)) / (
        (mean_x * mean_x + mean_y * mean_y + c1) * (variance_x + variance_y + c2)
    )
    return similarity.mean(dim=(1, 2, 3))


def soft_normalized_correlation(margins: torch.Tensor, bits: torch.Tensor) -> torch.Tensor:
    """``NCC~``: korelacja Pearsona ładunku ``w`` z marginesami ``z``, ``(B,)``."""
    payload = bits.to(margins.dtype)
    payload = payload - payload.mean(dim=-1, keepdim=True)
    centered = margins - margins.mean(dim=-1, keepdim=True)
    norms = (payload * payload).sum(dim=-1) * (centered * centered).sum(dim=-1)
    return (payload * centered).sum(dim=-1) / torch.sqrt(norms + CORRELATION_EPS)


def attack_rgb(generator: AdversarialGenerator, images: torch.Tensor, epsilon: torch.Tensor) -> torch.Tensor:
    """Obraz po ataku ``round_STE(I_w + δ_Y)``: ta sama ``δ_Y`` w R, G i B zmienia wyłącznie luminancję.

    Args:
        images: RGB ``(B, 3, H, W)`` w poziomach jasności (float).
        epsilon: Budżety ``(B,)``.
    """
    delta = generator(rgb_to_luminance_ste(images), epsilon)
    return round_ste(images + delta[:, None])


def attack_rgb_with_logits(
    generator: AdversarialGenerator, images: torch.Tensor, epsilon: torch.Tensor
) -> tuple[torch.Tensor, torch.Tensor]:
    """``attack_rgb`` oraz wyjście ``G`` ``(B, H, W)`` przed tanh, odczytane z ostatniej warstwy generatora.

    Odczyt przez hak warstwy ``output`` pozostawia ``forward`` generatora (wspólny z inferencją ``dl_adv``)
    bez zmian.
    """
    logits: list[torch.Tensor] = []
    handle = generator.output.register_forward_hook(lambda module, inputs, output: logits.append(output))
    try:
        attacked = attack_rgb(generator, images, epsilon)
    finally:
        handle.remove()
    return attacked, logits[0][:, 0].float()


def saturation_penalty(logits: torch.Tensor) -> torch.Tensor:
    """Kara ``mean relu(|G| − SATURATION_THRESHOLD)²``: zero w aktywnym zakresie tanh, kwadratowa poza nim."""
    return F.relu(logits.abs() - SATURATION_THRESHOLD).square().mean()


def build_trainer(config: TrainingConfig, surrogates: tuple[SurrogateExtractor, ...]) -> Trainer:
    """Generator z ``core.dl_attacks`` na urządzeniu treningu, optymalizator Adam i skaler gradientu."""
    generator = AdversarialGenerator().to(config.device)
    return Trainer(
        generator=generator,
        optimizer=torch.optim.Adam(generator.parameters(), lr=config.learning_rate),
        scaler=torch.amp.GradScaler("cuda", enabled=config.device.type == "cuda"),
        surrogates=surrogates,
        loss_weights=config.loss_weights,
        device=config.device,
    )


def train_step(trainer: Trainer, batch: Mapping[str, Any]) -> dict[str, float]:
    """Jeden krok gradientowy straty ``L`` z karą nasycenia; zwraca wyrazy straty i miary miękkie każdej wtyczki."""
    device = trainer.device
    images = batch["image"].to(device, non_blocking=True).float()
    bits = batch["bits"].to(device, non_blocking=True)
    plugins = batch["plugin"].to(device, non_blocking=True)
    epsilon = batch["epsilon"].to(device, non_blocking=True)
    with trainer.autocast():
        attacked, logits = attack_rgb_with_logits(trainer.generator, images, epsilon)
    saturation_loss = saturation_penalty(logits)
    attacked_luminance = rgb_to_luminance_ste(attacked)
    similarity_loss = (1.0 - ssim_per_image(images, attacked)).mean()
    ber_terms: list[torch.Tensor] = []
    ncc_terms: list[torch.Tensor] = []
    logs: dict[str, float] = {}
    for index, key in batch["keys"].items():
        surrogate = trainer.surrogates[index]
        selected = plugins == index
        device_key = {name: tensor.to(device, non_blocking=True) for name, tensor in key.items()}
        margins = surrogate.margins(attacked_luminance[selected], device_key)
        soft_ber = soft_bit_error_rate(margins, bits[selected], surrogate.temperature)
        soft_ncc = soft_normalized_correlation(margins, bits[selected])
        ber_terms.append(((RANDOM_READ_BER - soft_ber) ** 2).mean())
        ncc_terms.append(soft_ncc.abs().mean())
        logs[f"BER~[{surrogate.PLUGIN_NAME}]"] = soft_ber.mean().item()
        logs[f"|NCC~|[{surrogate.PLUGIN_NAME}]"] = soft_ncc.abs().mean().item()
    weights = trainer.loss_weights
    ber_loss = torch.stack(ber_terms).mean().float()
    ncc_loss = torch.stack(ncc_terms).mean().float()
    loss = (
        weights.ssim * similarity_loss
        + weights.ber * ber_loss
        + weights.ncc * ncc_loss
        + weights.saturation * saturation_loss
    )
    trainer.optimizer.zero_grad(set_to_none=True)
    trainer.scaler.scale(loss).backward()
    trainer.scaler.step(trainer.optimizer)
    trainer.scaler.update()
    changed = (attacked.detach() - images).abs().mean().item()
    saturated = (logits.detach().abs() > SATURATION_THRESHOLD).float().mean().item()
    return {
        "L": loss.item(),
        "1-SSIM": similarity_loss.item(),
        "|dI|": changed,
        "sat": saturation_loss.item(),
        f"|G|>{SATURATION_THRESHOLD:g}": saturated,
        **logs,
    }


def train_epoch(
    trainer: Trainer,
    loader: DataLoader,
    epoch: int,
    progress: EpochProgress,
    save_state: Callable[[], None],
    stop: StopRequest,
    save_every: int,
) -> dict[str, float]:
    """Kroki epoki od ``progress.step + 1``; średnie wyrazów straty i miar miękkich z całej epoki.

    Stan wznowienia (``save_state``) jest zapisywany co ``save_every`` kroków, po ostatnim kroku
    i przy zatrzymaniu; postęp jest logowany co ``LOG_EVERY_STEPS`` kroków.

    Raises:
        TrainingStopped: Ctrl+C albo plik zatrzymania; stan zapisany po ostatnim ukończonym kroku.
    """
    trainer.generator.train()
    total = len(loader)
    if progress.step < total and not stop.requested:
        loader.batch_sampler.set_epoch(epoch, progress.step)
        for batch in batches_until_stop(loader, stop):
            progress.add(train_step(trainer, batch))
            require_stable_gradient_scale(trainer.scaler, f"po kroku {progress.step}/{total} epoki {epoch}")
            if progress.step % LOG_EVERY_STEPS == 0:
                print(f"  epoka {epoch} krok {progress.step}/{total}  {format_metrics(progress.means())}", flush=True)
            if stop.requested:
                break
            if progress.step % save_every == 0:
                save_state()
    save_state()
    stop.raise_if_requested(f"Zatrzymano po kroku {progress.step}/{total} epoki {epoch}.")
    return progress.means()


def batches_until_stop(loader: DataLoader, stop: StopRequest) -> Iterator[Any]:
    """Partie loadera; po Ctrl+C koniec bez błędu, także gdy przerwanie zakończyło procesy robocze.

    Na Windows Ctrl+C trafia do wszystkich procesów konsoli: procesy robocze ``DataLoader`` kończą się
    po cichu, a pobranie kolejnej partii zgłasza ``RuntimeError``.
    """
    batches = iter(loader)
    while True:
        try:
            batch = next(batches)
        except StopIteration:
            return
        except RuntimeError:
            if stop.requested:
                return
            raise
        yield batch


@torch.no_grad()
def attack_images(
    generator: AdversarialGenerator, images: np.ndarray, epsilon: float, device: torch.device
) -> np.ndarray:
    """Atak inferencyjny ``(N, 512, 512, 3)`` ``uint8`` → ``uint8``: ``clip(round(I_w + δ_Y))`` w float32.

    Deterministyczne sploty cuDNN bez TF32 (jak ``core.dl_attacks.inference_device``) czynią wynik
    powtarzalnym w obrębie urządzenia.
    """
    generator.eval()
    attacked = np.empty_like(images)
    with torch.backends.cudnn.flags(enabled=True, benchmark=False, deterministic=True, allow_tf32=False):
        for start in range(0, len(images), GENERATOR_BATCH):
            chunk = torch.from_numpy(images[start : start + GENERATOR_BATCH]).to(device).permute(0, 3, 1, 2).float()
            budget = torch.full((chunk.shape[0],), float(epsilon), device=device)
            delta = generator(rgb_to_luminance_ste(chunk), budget)
            result = torch.clamp(torch.round(chunk + delta[:, None]), 0.0, PIXEL_MAX).to(torch.uint8)
            attacked[start : start + GENERATOR_BATCH] = result.permute(0, 2, 3, 1).cpu().numpy()
    return attacked


def embed_validation_image(task: tuple[str, Path]) -> np.ndarray:
    """Obraz walidacyjny ze znakiem wtyczki w warunkach benchmarku (``seed = 42``, logo ``src/logo.png``)."""
    key, path = task
    return engine._embed_one(benchmark_plugin(key), plugin_info(key), load_image(path), validation_bits())[0]


def rgb_reference_noise(image: np.ndarray, sigma: float) -> np.ndarray:
    """``gaussian_noise`` ``N(0, σ²)`` niezależny w R, G i B z ziarnem ``NOISE_REFERENCE_SEED``."""
    return attack_mgr.gaussian_noise(image, sigma=sigma, seed=NOISE_REFERENCE_SEED)


def luminance_reference_noise(image: np.ndarray, sigma: float) -> np.ndarray:
    """Szum achromatyczny obrazu RGB: ``δR = δG = δB = n``, ``n ~ N(0, σ²)`` z ziarnem ``NOISE_REFERENCE_SEED``.

    Jedno pole ``n`` o kształcie ``(H, W)`` trafia do trzech kanałów, a wynik jest zaokrąglany
    i przycinany do ``uint8`` jak w ``attack_mgr``, więc kanały różnią się tylko w pikselach przyciętych.
    Jak perturbacja ``dl_adv`` szum zmienia wyłącznie Y (``ΔY = n``), więc przy równym MSE RGB
    wnosi do Y tę samą energię co atak.
    """
    noise = np.random.default_rng(NOISE_REFERENCE_SEED).normal(0.0, sigma, image.shape[:2])
    return np.clip(np.round(image.astype(np.float64) + noise[:, :, None]), 0.0, PIXEL_MAX).astype(np.uint8)


@dataclass(frozen=True)
class NoiseBaseline:
    """Szum odniesienia o ``attack_psnr`` równym atakowi ``dl_adv``.

    Kolumny wiersza ewaluacji: ``<prefix>_sigma``, ``<prefix>_psnr``, ``<prefix>_ber``, ``<prefix>_ncc``
    i przewaga ``<advantage> = ber − <prefix>_ber``; podsumowanie dodaje ``<advantage>_ci_low/high``.
    """

    prefix: str
    advantage: str
    noise_label: str
    advantage_label: str
    add_noise: NoiseFunction


NOISE_BASELINES: tuple[NoiseBaseline, ...] = (
    NoiseBaseline("noise", "ber_advantage", "szum RGB", "ΔBER", rgb_reference_noise),
    NoiseBaseline("luma_noise", "luma_ber_advantage", "szum Y", "ΔBER_Y", luminance_reference_noise),
)
"""Przy równym MSE RGB szum niezależny wnosi do Y ``Σ w_c² ≈ 0,447`` (wagi BT.601) energii szumu
achromatycznego i perturbacji ``dl_adv``: ΔBER_Y oddziela zysk adwersarialny od koncentracji mocy w Y."""


def matched_noise(image: np.ndarray, target_psnr: float, add_noise: NoiseFunction) -> tuple[np.ndarray, float]:
    """Szum ``add_noise(image, σ)`` z ``attack_psnr`` równym ``target_psnr`` z dokładnością ``NOISE_PSNR_TOLERANCE_DB``.

    Metoda siecznych na ``ln σ`` dla ``ln MSE(σ)``; zaokrąglenie do ``uint8`` dodaje do wariancji szumu
    ok. 1/12, stąd start ``σ_0 = sqrt(MSE − 1/12)``. Nieskończone ``target_psnr`` (atak nie zmienił
    obrazu) daje ``σ = 0`` i obraz bez zmian, a cel poza zakresem ``[NOISE_SIGMA_MIN, NOISE_SIGMA_MAX]``
    – najbliższą granicę ``σ``.

    Returns:
        Obraz z szumem i ``σ``.
    """
    if not math.isfinite(target_psnr):
        return image.copy(), 0.0
    target_mse = PIXEL_MAX**2 / 10.0 ** (target_psnr / 10.0)
    tolerance = math.log(10.0 ** (NOISE_PSNR_TOLERANCE_DB / 10.0))

    def log_mse_gap(log_sigma: float) -> tuple[float, np.ndarray]:
        noisy = add_noise(image, math.exp(log_sigma))
        mse = float(np.mean((noisy.astype(np.float64) - image) ** 2))
        return math.log(mse + MSE_FLOOR) - math.log(target_mse), noisy

    bounds = (math.log(NOISE_SIGMA_MIN), math.log(NOISE_SIGMA_MAX))
    start = math.sqrt(max(target_mse - ROUNDING_NOISE_VARIANCE, NOISE_SIGMA_MIN**2))
    points = [min(max(math.log(start), bounds[0]), bounds[1])]
    points.append(points[0] + 0.05 if points[0] < bounds[1] else points[0] - 0.05)
    trials = [log_mse_gap(point) for point in points]
    for _ in range(NOISE_SECANT_STEPS):
        # Krok siecznej obcięty drugi raz do tej samej granicy σ powtarza punkt: cel poza zakresem σ.
        if abs(trials[-1][0]) <= tolerance or points[-1] == points[-2]:
            break
        slope = (trials[-1][0] - trials[-2][0]) / (points[-1] - points[-2])
        if slope == 0.0:
            break
        points.append(min(max(points[-1] - trials[-1][0] / slope, bounds[0]), bounds[1]))
        trials.append(log_mse_gap(points[-1]))
    best = min(range(len(trials)), key=lambda index: abs(trials[index][0]))
    return trials[best][1], math.exp(points[best])


def evaluate_attacked(task: EvaluationTask) -> dict[str, Any]:
    """Prawdziwe ``plugin.extract()`` i ``core.metrics`` po ataku ``dl_adv`` i po szumach ``NOISE_BASELINES`` o równym ``attack_psnr``."""
    info = plugin_info(task.plugin_key)
    plugin = benchmark_plugin(task.plugin_key)
    reference = None if info.is_blind else engine._to_plugin_space(load_image(task.cover_path), info)[0]
    expected = validation_bits()[: engine._capacity_bits(plugin, PAYLOAD_PROFILE)]

    def read_mark(image: np.ndarray) -> tuple[float, float]:
        extracted = engine._extract_one(plugin, info, image, PAYLOAD_PROFILE, reference)[0][: len(expected)]
        return metrics.ber(expected, extracted), metrics.ncc(expected, extracted)

    attack_psnr = metrics.psnr(task.watermarked, task.attacked)
    ber_value, ncc_value = read_mark(task.attacked)
    record: dict[str, Any] = {
        "plugin": task.plugin_key,
        "image": task.image_index,
        "epsilon": task.epsilon,
        "ber": ber_value,
        "ncc": ncc_value,
        "attack_psnr": attack_psnr,
        "attack_ssim": metrics.ssim(task.watermarked, task.attacked),
    }
    for baseline in NOISE_BASELINES:
        noisy, sigma = matched_noise(task.watermarked, attack_psnr, baseline.add_noise)
        noise_ber, noise_ncc = read_mark(noisy)
        record |= {
            f"{baseline.prefix}_sigma": sigma,
            f"{baseline.prefix}_psnr": metrics.psnr(task.watermarked, noisy),
            f"{baseline.prefix}_ber": noise_ber,
            f"{baseline.prefix}_ncc": noise_ncc,
            baseline.advantage: ber_value - noise_ber,
        }
    return record


def evaluation_plugin_keys() -> tuple[str, ...]:
    """Wtyczki ewaluacji: wyrocznia i cele transferu (LSB, DCT, HiDDeN – raportowany osobno)."""
    return (*ORACLE_PLUGIN_KEYS, *TRANSFER_PLUGIN_KEYS)


@contextmanager
def evaluation_executor(workers: int) -> Iterator[concurrent.futures.Executor | None]:
    """Pula procesów ewaluacji (``spawn``) albo ``None`` – obliczenia w bieżącym procesie przy ``workers = 0``.

    Każdy proces dostaje ``cpu_count // workers`` wątków ``torch``: ekstrakcja HiDDeN na CPU trwa
    1,26 s w jednym wątku i 0,77 s w dwóch. Przy wyjątku (np. po
    Ctrl+C) zadania jeszcze nierozpoczęte są anulowane, więc zamknięcie puli nie czeka na resztę walidacji.
    """
    if workers == 0:
        yield None
        return
    threads = max(1, (os.cpu_count() or 1) // workers)
    executor = concurrent.futures.ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_limit_worker_threads,
        initargs=(threads,),
    )
    try:
        yield executor
    finally:
        executor.shutdown(wait=True, cancel_futures=True)


def _limit_worker_threads(threads: int) -> None:
    torch.set_num_threads(threads)


def map_tasks(function: Callable[[T], R], tasks: Sequence[T], executor: concurrent.futures.Executor | None) -> list[R]:
    """Wyniki ``function`` dla zadań w kolejności zadań (pula procesów albo bieżący proces)."""
    if executor is None:
        return [function(task) for task in tasks]
    return list(executor.map(function, tasks, chunksize=max(1, len(tasks) // (8 * (os.cpu_count() or 1)))))


def embed_validation_set(
    files: Sequence[Path], executor: concurrent.futures.Executor | None
) -> dict[str, np.ndarray]:
    """Obrazy walidacyjne ze znakiem każdej wtyczki ewaluacji: klucz wtyczki → ``(N, 512, 512, 3)`` ``uint8``."""
    keys = evaluation_plugin_keys()
    embedded = map_tasks(embed_validation_image, [(key, path) for key in keys for path in files], executor)
    count = len(files)
    return {key: np.stack(embedded[index * count : (index + 1) * count]) for index, key in enumerate(keys)}


def evaluate(
    generator: AdversarialGenerator,
    watermarked: Mapping[str, np.ndarray],
    files: Sequence[Path],
    epsilons: Sequence[float],
    device: torch.device,
    executor: concurrent.futures.Executor | None,
    stop: StopRequest | None = None,
) -> pd.DataFrame:
    """Wiersz na obraz × wtyczka × ``ε``: BER, NCC, ``attack_psnr``, ``attack_ssim`` i odniesienia ``NOISE_BASELINES``.

    Raises:
        TrainingStopped: Zatrzymanie zgłoszone przed kolejną grupą wtyczka × ``ε``.
    """
    records: list[dict[str, Any]] = []
    for key, images in watermarked.items():
        for epsilon in epsilons:
            if stop is not None:
                stop.raise_if_requested("Zatrzymano w trakcie walidacji; wznowienie powtórzy całą walidację.")
            attacked = attack_images(generator, images, epsilon, device)
            tasks = [
                EvaluationTask(key, index, files[index], float(epsilon), images[index], attacked[index])
                for index in range(len(files))
            ]
            records.extend(map_tasks(evaluate_attacked, tasks, executor))
    return pd.DataFrame.from_records(records)


def summarize_validation(records: pd.DataFrame) -> list[dict[str, Any]]:
    """Średnie metryk na wtyczkę i ``ε`` oraz przewagi ``NOISE_BASELINES`` (ΔBER, ΔBER_Y) z 95% CI po obrazach."""
    grouped = records.groupby(["plugin", "epsilon"], sort=False)
    baseline_columns = [name for baseline in NOISE_BASELINES for name in (f"{baseline.prefix}_ber", baseline.advantage)]
    summary = grouped[["ber", "ncc", "attack_psnr", "attack_ssim", *baseline_columns]].mean()
    counts = grouped.size()
    for baseline in NOISE_BASELINES:
        deviation = grouped[baseline.advantage].std()
        low, high = metrics.confidence_bounds(summary[baseline.advantage], deviation, counts, domain=(-1.0, 1.0))
        summary[f"{baseline.advantage}_ci_low"] = low
        summary[f"{baseline.advantage}_ci_high"] = high
    summary["n"] = counts
    return [
        {"plugin": plugin, "epsilon": float(epsilon), **{name: float(value) for name, value in row.items()}}
        for (plugin, epsilon), row in summary.iterrows()
    ]


def oracle_means(
    summary: Sequence[Mapping[str, Any]], epsilon: float, columns: Sequence[str] = SELECTION_COLUMNS
) -> dict[str, float]:
    """Średnie kolumn wtyczek wyroczni przy budżecie ``epsilon``; domyślnie ΔBER i ``attack_ssim`` (kryterium wyboru)."""
    rows = [row for row in summary if row["plugin"] in ORACLE_PLUGIN_KEYS and row["epsilon"] == epsilon]
    return {name: float(np.mean([row[name] for row in rows])) for name in columns}


def selection_score(summary: Sequence[Mapping[str, Any]]) -> float | None:
    """Średnia ΔBER wyroczni przy ``SELECTION_EPSILON`` albo ``None``: brak tego ``ε`` w walidacji lub SSIM poniżej ``SELECTION_MIN_SSIM``."""
    if not any(row["epsilon"] == SELECTION_EPSILON for row in summary):
        return None
    means = oracle_means(summary, SELECTION_EPSILON)
    return means["ber_advantage"] if means["attack_ssim"] >= SELECTION_MIN_SSIM else None


def best_epoch(history: Sequence[Mapping[str, Any]]) -> int | None:
    """Epoka historii z największym ``selection_score`` (przy remisie wcześniejsza) albo ``None``."""
    best: tuple[float, int] | None = None
    for entry in history:
        score = selection_score(entry["validation"])
        if score is not None and (best is None or score > best[0]):
            best = (score, int(entry["epoch"]))
    return None if best is None else best[1]


def format_metrics(values: Mapping[str, float]) -> str:
    """Wiersz ``nazwa=wartość`` z czterema cyframi znaczącymi."""
    return "  ".join(f"{name}={value:.4g}" for name, value in values.items())


def reported_baselines(rows: Sequence[Mapping[str, Any]]) -> list[NoiseBaseline]:
    """Odniesienia szumowe obecne we wszystkich wierszach podsumowania.

    Historia epok zapisana przed wprowadzeniem szumu achromatycznego (checkpointy i stany ``--resume``)
    ma tylko kolumny szumu RGB.
    """
    return [baseline for baseline in NOISE_BASELINES if all(baseline.advantage in row for row in rows)]


def format_oracle_means(summary: Sequence[Mapping[str, Any]], epsilon: float) -> str:
    """Średnie przewag i ``attack_ssim`` wtyczek wyroczni przy budżecie ``epsilon``."""
    baselines = reported_baselines(summary)
    means = oracle_means(summary, epsilon, [*(baseline.advantage for baseline in baselines), "attack_ssim"])
    advantages = "".join(f"{baseline.advantage_label}={means[baseline.advantage]:+.4f}  " for baseline in baselines)
    return f"{advantages}SSIM={means['attack_ssim']:.4f}"


def format_baseline(row: Mapping[str, Any], baseline: NoiseBaseline) -> str:
    """BER po szumie odniesienia i przewaga względem niego z 95% CI."""
    advantage = baseline.advantage
    return (
        f"{baseline.noise_label} {row[f'{baseline.prefix}_ber']:.4f} {baseline.advantage_label}={row[advantage]:+.4f} "
        f"[{row[f'{advantage}_ci_low']:+.4f}, {row[f'{advantage}_ci_high']:+.4f}]"
    )


def format_validation(summary: Sequence[Mapping[str, Any]]) -> str:
    """Wiersze walidacji: wtyczka, ``ε``, BER, BER szumów odniesienia z przewagą (95% CI), NCC, ``attack_psnr``, ``attack_ssim``.

    Pierwsze wiersze podają dla każdego ``ε`` średnie przewagi i średni ``attack_ssim`` wtyczek wyroczni;
    kryterium wyboru konfiguracji to ΔBER (szum RGB) i ``attack_ssim``.
    """
    lines = [
        f"    wyrocznia ε={epsilon:g}: {format_oracle_means(summary, epsilon)}"
        for epsilon in dict.fromkeys(row["epsilon"] for row in summary)
    ]
    for row in summary:
        baselines = "  ".join(format_baseline(row, baseline) for baseline in reported_baselines([row]))
        lines.append(
            f"    {plugin_info(row['plugin']).display_name:<9} ε={row['epsilon']:g}  BER={row['ber']:.4f}  {baselines}  "
            f"NCC={row['ncc']:.4f}  PSNR={row['attack_psnr']:.2f} dB  SSIM={row['attack_ssim']:.4f}  n={int(row['n'])}"
        )
    return "\n".join(lines)


def file_listing(paths: Sequence[Path], digests: Mapping[Path, str]) -> dict[str, dict[str, Any]]:
    """Lista plików do metadanych: folder (względem korzenia repozytorium) → nazwy plików i sumy SHA-256.

    Sumy są zapisane bajtowo jako ``uint8 (N, 32)``, a ścieżka folderu raz na folder, aby checkpoint
    z listami ok. 18,5 tys. plików mieścił się w limicie 10 MB pliku wag w repozytorium.
    """
    folders: dict[Path, list[Path]] = {}
    for path in paths:
        folders.setdefault(path.parent, []).append(path)
    return {_display_path(folder): _folder_listing(files, digests) for folder, files in folders.items()}


def _folder_listing(files: Sequence[Path], digests: Mapping[Path, str]) -> dict[str, Any]:
    digest_bytes = np.frombuffer(b"".join(bytes.fromhex(digests[path]) for path in files), dtype=np.uint8)
    return {
        "names": [path.name for path in files],
        "sha256": torch.from_numpy(digest_bytes.reshape(len(files), 32).copy()),
    }


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    if resolved.is_relative_to(PROJECT_ROOT):
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    return resolved.as_posix()


def epsilon_train_meta(mode: str) -> dict[str, Any]:
    """Zakres ``ε_train`` do metadanych checkpointu."""
    if mode == EPSILON_DISCRETE:
        return {"mode": mode, "values": list(EPSILON_GRID)}
    return {"mode": mode, "range": [0.0, EPSILON_MAX]}


def checkpoint_meta(
    config: TrainingConfig, split: DataSplit, surrogates: Sequence[SurrogateExtractor], epochs: int, history: list[Any]
) -> dict[str, Any]:
    """Metadane checkpointu: architektura i wersja, ``ε_train``, wyrocznia, klucze, dane, epoki, wagi λ."""
    return {
        **generator_signature(),
        "epsilon_train": epsilon_train_meta(config.epsilon_mode),
        "saturation_threshold": SATURATION_THRESHOLD,
        "oracle": [
            {
                "key": key,
                "name": surrogate.PLUGIN_NAME,
                "version": surrogate.PLUGIN_VERSION,
                "params": {name: value for name, value in surrogate.params.items() if name != "seed"},
                "temperature": surrogate.temperature,
            }
            for key, surrogate in zip(ORACLE_PLUGIN_KEYS, surrogates, strict=True)
        ],
        "keys": {"low": KEY_LOW, "high": KEY_HIGH, "excluded": BENCHMARK_KEY},
        "payload_profile": PAYLOAD_PROFILE.name,
        "loss_weights": asdict(config.loss_weights),
        "epochs": epochs,
        "batch_size": config.batch_size,
        "learning_rate": config.learning_rate,
        "seed": config.seed,
        "train_files": file_listing(split.training, split.digests),
        "validation_files": file_listing(split.validation, split.digests),
        "history": history,
    }


def write_atomically(path: Path, write: Callable[[Path], None]) -> None:
    """Zapis przez plik tymczasowy: przerwanie w trakcie zapisu nie uszkadza pliku ani nie zostawia niepełnego."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    write(temporary)
    os.replace(temporary, path)


def save_atomically(state: Mapping[str, Any], path: Path) -> None:
    """Zapis słownika ``torch.save`` przez plik tymczasowy."""
    write_atomically(path, functools.partial(torch.save, dict(state)))


def training_state_path(output: Path) -> Path:
    """Plik stanu wznowienia obok checkpointu: ``dl_adv_generator.pt`` → ``dl_adv_generator_state.pt``."""
    return output.with_name(f"{output.stem}{TRAINING_STATE_SUFFIX}{output.suffix}")


def best_checkpoint_path(output: Path) -> Path:
    """Checkpoint najlepszej epoki obok checkpointu: ``dl_adv.pt`` → ``dl_adv_best.pt``."""
    return output.with_name(f"{output.stem}{BEST_CHECKPOINT_SUFFIX}{output.suffix}")


def training_stop_path(output: Path) -> Path:
    """Plik zatrzymania obok checkpointu: ``dl_adv_generator.pt`` → ``dl_adv_generator.stop``."""
    return output.with_suffix(STOP_FILE_SUFFIX)


def resume_signature(config: TrainingConfig) -> dict[str, Any]:
    """Parametry, które muszą być równe przy wznowieniu, aby kontynuować ten sam przebieg."""
    return {
        "data": [folder.resolve().as_posix() for folder in config.data],
        "max_images": config.max_images,
        "val_count": config.val_count,
        "validation_epsilons": list(config.validation_epsilons),
        "batch_size": config.batch_size,
        "learning_rate": config.learning_rate,
        "loss_weights": asdict(config.loss_weights),
        "epsilon_mode": config.epsilon_mode,
        "seed": config.seed,
    }


def save_training_state(
    trainer: Trainer, completed_epochs: int, progress: EpochProgress, history: list[Any], config: TrainingConfig
) -> None:
    """Pełny stan: generator, optymalizator, skaler AMP, generatory losowe, historia i postęp następnej epoki.

    Args:
        completed_epochs: Liczba epok ukończonych razem z walidacją.
        progress: Kroki i sumy miar epoki ``completed_epochs + 1``.
    """
    state = {
        "epoch": completed_epochs,
        "step": progress.step,
        "epoch_totals": progress.totals,
        "epoch_counts": progress.counts,
        "signature": resume_signature(config),
        "generator": trainer.generator.state_dict(),
        "optimizer": trainer.optimizer.state_dict(),
        "scaler": trainer.scaler.state_dict(),
        "history": history,
        "rng_cpu": torch.get_rng_state(),
        "rng_cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else [],
    }
    save_atomically(state, training_state_path(config.output))


def restore_training_state(trainer: Trainer, config: TrainingConfig) -> tuple[int, EpochProgress, list[Any]]:
    """Wczytuje stan z ``training_state_path``; zwraca liczbę ukończonych epok, postęp następnej i historię.

    Raises:
        FileNotFoundError: Brak pliku stanu.
        ValueError: Plik stanu pochodzi z przebiegu o innych danych lub hiperparametrach.
    """
    path = training_state_path(config.output)
    if not path.is_file():
        raise FileNotFoundError(f"Brak pliku stanu {path}; uruchom trening bez --resume.")
    state = torch.load(path, map_location="cpu", weights_only=True)
    if state["signature"] != resume_signature(config):
        raise ValueError(f"Stan {path} pochodzi z innego przebiegu: {state['signature']} ≠ {resume_signature(config)}.")
    trainer.generator.load_state_dict(state["generator"])
    trainer.optimizer.load_state_dict(state["optimizer"])
    trainer.scaler.load_state_dict(state["scaler"])
    torch.set_rng_state(state["rng_cpu"])
    if state["rng_cuda"] and torch.cuda.is_available():
        torch.cuda.set_rng_state_all(state["rng_cuda"])
    progress = EpochProgress(int(state["step"]), dict(state["epoch_totals"]), dict(state["epoch_counts"]))
    return int(state["epoch"]), progress, list(state["history"])


def require_output_outside_workspace(output: Path) -> None:
    """Checkpoint i wyniki oceny nie mogą trafić do ``workspace/`` (środowisko działa wyłącznie w RAM).

    Raises:
        ValueError: Ścieżka wyjściowa leży w ``workspace/``.
    """
    if output.resolve().is_relative_to(WORKSPACE_DIR.resolve()):
        raise ValueError(f"Checkpoint ani wyniki oceny nie mogą leżeć w {WORKSPACE_DIR}: {output}.")


def build_loader(config: TrainingConfig, split: DataSplit, plugin_count: int) -> DataLoader:
    """Loader treningowy z partiami ``BalancedBatchSampler`` i osadzaniem w procesach roboczych.

    Procesy robocze kończą się z końcem epoki (``persistent_workers=False``), aby nie działały razem
    z pulą ewaluacji: każdy proces z ``torch`` rezerwuje pamięć bibliotek CUDA, a 12 procesów naraz
    przekroczyło plik stronicowania Windows (``WinError 1455``).
    """
    sampler = BalancedBatchSampler(
        [len(files) for files in split.domains], plugin_count, config.batch_size, config.epsilon_mode, config.seed
    )
    return DataLoader(
        WatermarkedDataset(split.training),
        batch_sampler=sampler,
        collate_fn=collate_samples,
        num_workers=config.workers,
        pin_memory=config.device.type == "cuda",
        persistent_workers=False,
    )


def run(config: TrainingConfig) -> list[dict[str, Any]]:
    """Trening z walidacją i checkpointem po każdej epoce; zatrzymanie Ctrl+C albo plikiem ``<output>.stop``.

    Returns:
        Historia epok (miary treningu i podsumowanie walidacji).

    Raises:
        TrainingStopped: Zatrzymanie na prośbę użytkownika; ``--resume`` kontynuuje od zapisanego stanu.
    """
    require_output_outside_workspace(config.output)
    interrupted = "Przerwano przed zapisem bieżącego kroku; obowiązuje ostatni zapisany stan."
    with stop_on_request(training_stop_path(config.output), interrupted) as stop:
        return _run_epochs(config, stop)


def _run_epochs(config: TrainingConfig, stop: StopRequest) -> list[dict[str, Any]]:
    torch.manual_seed(config.seed)
    split = build_split(config.data, config.max_images, config.val_count, config.seed)
    surrogates = oracle_surrogates()
    trainer = build_trainer(config, surrogates)
    completed, progress, history = (
        restore_training_state(trainer, config) if config.resume else (0, EpochProgress(), [])
    )
    if not config.resume:
        best_checkpoint_path(config.output).unlink(missing_ok=True)
    loader = build_loader(config, split, len(surrogates))
    resumed = f", wznowienie: epoka {completed + 1} od kroku {progress.step + 1}" if config.resume else ""
    print(
        f"Trening dl_adv: {len(split.training)} obrazów treningowych ({len(split.domains)} domen, "
        f"{loader.batch_sampler.per_domain} na domenę w epoce), {len(split.validation)} walidacyjnych, "
        f"urządzenie {config.device}, epoki {config.epochs}, batch {config.batch_size}, ε_train {config.epsilon_mode}, "
        f"λ={asdict(config.loss_weights)}{resumed}\n"
        f"Zatrzymanie z zapisem stanu: Ctrl+C albo plik {training_stop_path(config.output)}; "
        f"stan co {config.save_every} kroków w {training_state_path(config.output)}.",
        flush=True,
    )
    with evaluation_executor(config.workers) as executor:
        watermarked = embed_validation_set(split.validation, executor)
    for epoch in range(completed + 1, config.epochs + 1):
        started = time.perf_counter()
        save_state = functools.partial(save_training_state, trainer, epoch - 1, progress, history, config)
        losses = train_epoch(trainer, loader, epoch, progress, save_state, stop, config.save_every)
        trained = time.perf_counter()
        with evaluation_executor(config.workers) as executor:
            records = evaluate(
                trainer.generator, watermarked, split.validation, config.validation_epsilons, config.device, executor,
                stop,
            )
        summary = summarize_validation(records)
        history.append({"epoch": epoch, "train": losses, "validation": summary})
        checkpoint = {
            "state_dict": trainer.generator.state_dict(),
            "meta": checkpoint_meta(config, split, surrogates, epoch, history),
        }
        save_atomically(checkpoint, config.output)
        best = best_epoch(history)
        if best == epoch:
            save_atomically(checkpoint, best_checkpoint_path(config.output))
        progress = EpochProgress()
        save_training_state(trainer, epoch, progress, history, config)
        print(
            f"epoka {epoch}/{config.epochs}  {format_metrics(losses)}  trening={trained - started:.1f}s  "
            f"walidacja={time.perf_counter() - trained:.1f}s  najlepsza epoka: {best}\n"
            f"{format_validation(summary)}",
            flush=True,
        )
    best = best_epoch(history)
    saved_best = f"; najlepsza epoka {best}: {best_checkpoint_path(config.output)}" if best is not None else ""
    print(f"Zapisano checkpoint: {config.output}{saved_best}", flush=True)
    return history


def load_generator(checkpoint: Path, device: torch.device) -> tuple[AdversarialGenerator, dict[str, Any]]:
    """Generator w trybie ewaluacji i metadane checkpointu zapisanego przez ``run``.

    Raises:
        FileNotFoundError: Brak pliku checkpointu.
        ValueError: Architektura, wersja, rozmiar albo ``ε_max`` inne niż w ``core.dl_attacks``.
    """
    if not checkpoint.is_file():
        raise FileNotFoundError(f"Brak checkpointu generatora: {checkpoint}.")
    saved = torch.load(checkpoint, map_location="cpu", weights_only=True)
    meta = saved["meta"]
    expected = generator_signature()
    found = {name: meta.get(name) for name in expected}
    if found != expected:
        raise ValueError(f"Checkpoint {checkpoint} nie pasuje do generatora z core.dl_attacks: {found} ≠ {expected}.")
    generator = AdversarialGenerator()
    generator.load_state_dict(saved["state_dict"])
    return generator.to(device).eval(), meta


def listed_digests(listing: Mapping[str, Mapping[str, Any]]) -> set[str]:
    """Sumy SHA-256 (zapis szesnastkowy) z listy plików metadanych checkpointu (``file_listing``)."""
    return {row.tobytes().hex() for folder in listing.values() for row in folder["sha256"].numpy()}


def evaluation_files(val_count: int, meta: Mapping[str, Any]) -> list[Path]:
    """Pierwsze ``val_count`` obrazów walidacji, rozłącznych ze zbiorem testowym i z obrazami treningowymi checkpointu.

    Raises:
        ValueError: Obraz walidacji pokrywa się z plikiem chronionym albo z obrazem treningowym checkpointu.
    """
    files = split_source_files()[1][:val_count]
    digests = file_digests(files)
    require_disjoint(digests, protected_files())
    trained = listed_digests(meta["train_files"])
    leaked = [path.name for path, digest in digests.items() if digest in trained]
    if leaked:
        raise ValueError(f"Obrazy walidacji {leaked[:3]} były obrazami treningowymi checkpointu.")
    return files


def evaluate_checkpoint(config: EvaluationConfig) -> pd.DataFrame:
    """Ocena zapisanego checkpointu w warunkach benchmarku z zapisem wierszy ``evaluate`` do CSV.

    Atak inferencyjny jest deterministyczny w obrębie urządzenia, a szumy odniesienia mają stałe ziarno,
    więc dwa przebiegi na tym samym urządzeniu dają identyczny plik wyników.

    Raises:
        TrainingStopped: Ctrl+C albo plik ``<records>.stop``; plik wyników nie powstaje.
    """
    require_output_outside_workspace(config.records)
    stop_file = training_stop_path(config.records)
    with stop_on_request(stop_file, "Przerwano ocenę; plik wyników nie powstał.") as stop:
        generator, meta = load_generator(config.checkpoint, config.device)
        files = evaluation_files(config.val_count, meta)
        print(
            f"Ocena dl_adv: {config.checkpoint} (epoki {meta['epochs']}, λ={meta['loss_weights']}, "
            f"ε_train {meta['epsilon_train']['mode']}), {len(files)} obrazów walidacji, "
            f"ε {list(config.validation_epsilons)}, urządzenie {config.device}\n"
            f"Zatrzymanie: Ctrl+C albo plik {stop_file}.",
            flush=True,
        )
        with evaluation_executor(config.workers) as executor:
            watermarked = embed_validation_set(files, executor)
            records = evaluate(
                generator, watermarked, files, config.validation_epsilons, config.device, executor, stop
            )
    write_atomically(config.records, functools.partial(records.to_csv, index=False))
    print(
        f"{format_validation(summarize_validation(records))}\nZapisano wyniki: {config.records} "
        f"(checkpoint SHA-256 {file_sha256(config.checkpoint)})",
        flush=True,
    )
    return records


def parse_args(argv: Sequence[str] | None = None) -> TrainingConfig | EvaluationConfig:
    """Argumenty wiersza poleceń z wartościami domyślnymi treningu; ``--evaluate`` wybiera ocenę checkpointu."""
    default_device = "cuda" if torch.cuda.is_available() else "cpu"
    defaults = LossWeights()
    parser = argparse.ArgumentParser(description="Trening generatora ataku adwersarialnego dl_adv.")
    parser.add_argument(
        "--data", type=Path, nargs="+",
        help=f"Trening: foldery domen treningowych; {SPLIT_SOURCE_DIR.relative_to(PROJECT_ROOT).as_posix()} wnosi "
        f"pozycje od {VALIDATION_END} (podział danych), pozostałe – wszystkie obrazy.",
    )
    parser.add_argument(
        "--evaluate", type=Path, metavar="CHECKPOINT",
        help="Ocena zapisanego checkpointu zamiast treningu: pierwsze --val-count obrazów walidacji, budżety --val-epsilons.",
    )
    parser.add_argument(
        "--records", type=Path, help="Plik CSV wyników --evaluate (wiersz na obraz × wtyczka × ε) poza workspace/."
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Plik checkpointu (.pt) poza workspace/.")
    parser.add_argument("--epochs", type=int, default=DEFAULT_EPOCHS)
    parser.add_argument(
        "--max-images", type=int, default=None,
        help="Limit obrazów treningowych (po równo z domen) i walidacyjnych (min z --val-count).",
    )
    parser.add_argument("--val-count", type=int, default=DEFAULT_VAL_COUNT, help="Liczba obrazów walidacyjnych.")
    parser.add_argument(
        "--val-epsilons", type=float, nargs="+", default=list(DEFAULT_VALIDATION_EPSILONS),
        help="Budżety ε walidacji (poziomy jasności).",
    )
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--lr", type=float, default=DEFAULT_LEARNING_RATE)
    parser.add_argument("--lambda-ssim", type=float, default=defaults.ssim, help="λ1 wyrazu 1 − SSIM.")
    parser.add_argument("--lambda-ber", type=float, default=defaults.ber, help="λ2 wyrazu (0,5 − BER~)².")
    parser.add_argument("--lambda-ncc", type=float, default=defaults.ncc, help="λ3 wyrazu |NCC~|.")
    parser.add_argument(
        "--lambda-saturation", type=float, default=defaults.saturation,
        help=f"λ_sat kary nasycenia mean relu(|G| − {SATURATION_THRESHOLD:g})².",
    )
    parser.add_argument("--epsilon-train", choices=EPSILON_MODES, default=EPSILON_DISCRETE, help="Losowanie ε_train.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Ziarno inicjalizacji i losowania partii.")
    parser.add_argument("--device", choices=["cpu", "cuda"], default=default_device)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="Procesy osadzania i ewaluacji (0 – bieżący).")
    parser.add_argument(
        "--resume", action="store_true",
        help="Kontynuuj od ostatniego zapisanego kroku z pliku <output>_state.pt (te same dane i hiperparametry).",
    )
    parser.add_argument(
        "--save-every", type=int, default=DEFAULT_SAVE_EVERY_STEPS,
        help="Zapis stanu wznowienia co tyle kroków; Ctrl+C albo plik <output>.stop zapisuje go od razu i kończy trening.",
    )
    args = parser.parse_args(argv)
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("--device cuda wymaga torch z obsługą CUDA.")
    if not all(0.0 <= epsilon <= EPSILON_MAX for epsilon in args.val_epsilons):
        parser.error(f"--val-epsilons muszą należeć do [0, {EPSILON_MAX:g}].")
    if min(args.epochs, args.batch_size, args.save_every, args.val_count) < 1 or args.workers < 0:
        parser.error("--epochs, --batch-size, --save-every i --val-count muszą być dodatnie, a --workers nieujemne.")
    if (args.data is None) == (args.evaluate is None):
        parser.error("Podaj --data (trening) albo --evaluate (ocena checkpointu).")
    if args.evaluate is not None:
        if args.records is None or args.resume:
            parser.error("--evaluate wymaga --records i nie łączy się z --resume.")
        return EvaluationConfig(
            checkpoint=args.evaluate,
            records=args.records,
            val_count=args.val_count,
            validation_epsilons=tuple(args.val_epsilons),
            device=torch.device(args.device),
            workers=args.workers,
        )
    if args.records is not None:
        parser.error("--records dotyczy wyłącznie --evaluate.")
    return TrainingConfig(
        data=tuple(args.data),
        output=args.output,
        epochs=args.epochs,
        max_images=args.max_images,
        val_count=args.val_count,
        validation_epsilons=tuple(args.val_epsilons),
        batch_size=args.batch_size,
        learning_rate=args.lr,
        loss_weights=LossWeights(
            ssim=args.lambda_ssim, ber=args.lambda_ber, ncc=args.lambda_ncc, saturation=args.lambda_saturation
        ),
        epsilon_mode=args.epsilon_train,
        seed=args.seed,
        device=torch.device(args.device),
        workers=args.workers,
        resume=args.resume,
        save_every=args.save_every,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Punkt wejścia skryptu."""
    # Log przekierowany do pliku na Windows dostaje kodowanie cp1252, w którym polskie znaki przerwałyby trening.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    config = parse_args(argv)
    try:
        if isinstance(config, EvaluationConfig):
            evaluate_checkpoint(config)
        else:
            run(config)
    except TrainingStopped as stopped:
        print(f"{stopped} {continuation_hint(config)}", flush=True)
        return STOPPED_EXIT_CODE
    return 0


def continuation_hint(config: TrainingConfig | EvaluationConfig) -> str:
    """Jak kontynuować po zatrzymaniu: ocena od początku, trening od zapisanego stanu."""
    if isinstance(config, EvaluationConfig):
        return "Ponowne uruchomienie tej samej komendy powtórzy ocenę."
    state = training_state_path(config.output)
    return f"Kontynuacja: ta sama komenda z --resume (stan {state})." if state.is_file() else "Brak zapisanego stanu."


if __name__ == "__main__":
    sys.exit(main())
