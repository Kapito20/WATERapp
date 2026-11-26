"""Różniczkowalne odpowiedniki ekstraktorów wtyczek wyroczni ataku adwersarialnego (Dodatek D4, etap D4.2).

Specyfikacja: ``aplikacja.md`` §D4 i ustalenia D4.1 w ``logs/dev_journal.md``. Każdy odpowiednik
odtwarza w PyTorch potok ``extract()`` jednej wtyczki wyroczni (dekoder zastępczy z konstrukcji),
a twardą decyzję bitu zastępuje marginesem ``z`` znormalizowanym do ±1 w punkcie osadzenia
(``z > 0`` – bit 1, ``z ≤ 0`` – bit 0):

* DWT (Kundur): głos trójki ``−cos(π·(r_2 − r_1)/Δ)``; w przód bilans głosów ±1 jak w głosowaniu
  większościowym wtyczki (remis rozstrzyga bit losowania wtyczki), wstecz gradient średniej
  marginesów głosów (BPDA);
* DWT-SVD (Lai i Tsai): ``−cos(2π·S[0]/Δ)`` największej wartości osobliwej bloku 4x4;
* DCT-STDM (Chen i Wornell): ``−cos(2π·(ỹ + d_0)/Δ)`` rzutu ``ỹ`` z ditherem kraty bitu 0;
* DWT-DCT (Singh, nieślepa): ``(f′ − f) / (f_1 − f)``, gdzie ``f_1`` to nośnik po osadzeniu bitu 1.

Gradient przechodzi przez gładki margines zamiast przez parzystość węzła lub znak (BPDA –
Athalye, Carlini, Wagner 2018; atak adaptacyjny – Tramèr i in. 2020). Materiał klucza (permutacje,
wektory rozpraszające, dither, nośniki wtyczki nieślepej, bity remisów) pochodzi z funkcji wtyczki
dla danego ``seed``, więc odpowiednik nie powiela losowania. Odpowiedniki liczą w float64 jak
wtyczki NumPy: w float32 szum zaokrągleń współczynników DWT (ok. 1e-4) zmienia parzystość węzłów
trójek o Δ < 1e-3 w płaskich obszarach (``logs/dev_journal.md``, D4.2).
"""

import functools
import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import Any, ClassVar

import numpy as np
import pywt
import torch
from scipy.fft import dct
from torch.nn import functional as F

from core.engine import PluginInfo
from plugins.base_plugin import BasePlugin

COVER_SIZE: int = 512
COVER_SHAPE: tuple[int, int] = (COVER_SIZE, COVER_SIZE)
SURROGATE_DTYPE: torch.dtype = torch.float64
PIXEL_MAX: float = 255.0
DCT_BLOCK_SIZE: int = 8
SVD_BLOCK_SIZE: int = 4
OPENCV_LUMA_WEIGHTS: tuple[int, int, int] = (4899, 9617, 1868)
OPENCV_LUMA_SHIFT: int = 14
BT601_LUMA_WEIGHTS: tuple[float, float, float] = (0.299, 0.587, 0.114)
CONTINUOUS_MARGIN_TEMPERATURE: float = 0.25
"""Temperatura marginesów ciągłych: BER~ w punkcie osadzenia σ(−4) ≈ 0,018 (``logs/dev_journal.md``, D4.2)."""
VOTE_BALANCE_TEMPERATURE: float = 0.05
"""Temperatura bilansu głosów DWT: mediana s·z obrazu znakowanego 0,33 (``logs/dev_journal.md``, D4.2)."""


def round_ste(pixels: torch.Tensor) -> torch.Tensor:
    """Obcięcie do [0, 255] i zaokrąglenie do całkowitych poziomów jasności z estymatorem straight-through.

    W przód wynik równa się ``np.clip(np.round(x), 0, 255)``; wstecz zaokrąglenie przepuszcza gradient
    bez zmian, a obcięcie zeruje go poza zakresem.
    """
    clipped = pixels.clamp(0.0, PIXEL_MAX)
    return clipped + (torch.round(clipped) - clipped).detach()


def rgb_to_luminance_ste(rgb: torch.Tensor) -> torch.Tensor:
    """Pomost RGB → Y z ``core.image_mgr.split_luminance`` z estymatorem straight-through.

    Args:
        rgb: Obraz ``(B, 3, H, W)`` o całkowitych wartościach [0, 255] (np. po ``round_ste``).

    Returns:
        Luminancja ``(B, H, W)``; w przód identyczna z ``cv2.cvtColor(..., COLOR_RGB2YCrCb)`` dla ``uint8``,
        wstecz gradient wag BT.601.
    """
    red, green, blue = rgb.unbind(dim=1)
    # OpenCV liczy Y obrazu uint8 w arytmetyce stałoprzecinkowej (wagi BT.601 · 2^14, zaokrąglenie
    # przez dodanie 2^13 i przesunięcie): zwykłe round(0,299R + 0,587G + 0,114B) różni się w ok. 0,2% pikseli.
    fixed_red, fixed_green, fixed_blue = OPENCV_LUMA_WEIGHTS
    scale = float(1 << OPENCV_LUMA_SHIFT)
    exact = torch.floor((fixed_red * red + fixed_green * green + fixed_blue * blue + scale / 2.0) / scale)
    weight_red, weight_green, weight_blue = BT601_LUMA_WEIGHTS
    linear = weight_red * red + weight_green * green + weight_blue * blue
    return linear + (exact - linear).detach()


@functools.lru_cache(maxsize=None)
def _wavelet_filters(wavelet: str) -> tuple[np.ndarray, np.ndarray]:
    """Filtry analizy ``(dec_lo, dec_hi)`` falki z ``pywt``."""
    filters = pywt.Wavelet(wavelet)
    return np.asarray(filters.dec_lo, dtype=np.float64), np.asarray(filters.dec_hi, dtype=np.float64)


@functools.lru_cache(maxsize=None)
def _dct_matrix(size: int) -> np.ndarray:
    """Ortonormalna macierz DCT-II ``C`` (``C @ x`` = ``scipy.fft.dct(x, norm="ortho")``)."""
    return dct(np.eye(size), norm="ortho", axis=0)


def _periodic_analysis(signal: torch.Tensor, filters: torch.Tensor, along_rows: bool) -> torch.Tensor:
    """Jeden krok analizy falkowej ``mode="periodization"`` wzdłuż osi 0 (wiersze) albo 1 (kolumny).

    Args:
        signal: ``(N, 1, H, W)``.
        filters: ``(2, F)`` – filtry dolno- i górnoprzepustowy analizy.

    Returns:
        ``(N, 2, H/2, W)`` albo ``(N, 2, H, W/2)``: kanał 0 – aproksymacja, kanał 1 – detal.
    """
    # pywt (periodization): out[o] = Σ_j f[j]·x[(2o + F/2 − j) mod N]; conv2d liczy korelację, więc filtr
    # jest odwrócony, a dopełnienie okresowe ma F/2 − 1 próbek z lewej i F/2 z prawej.
    length = filters.shape[1]
    before, after = length // 2 - 1, length // 2
    kernel = torch.flip(filters, dims=(1,))
    if along_rows:
        padded = F.pad(signal, (0, 0, before, after), mode="circular")
        return F.conv2d(padded, kernel[:, None, :, None], stride=(2, 1))
    padded = F.pad(signal, (before, after, 0, 0), mode="circular")
    return F.conv2d(padded, kernel[:, None, None, :], stride=(1, 2))


def dwt2(image: torch.Tensor, wavelet: str) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    """Jednopoziomowa DWT 2-D jak ``pywt.dwt2(..., mode="periodization")``.

    Args:
        image: ``(B, H, W)`` o parzystych ``H`` i ``W``.

    Returns:
        ``(cA, cH, cV, cD)``, każde ``(B, H/2, W/2)``; ``cH`` – detal wzdłuż osi 0, ``cV`` – wzdłuż osi 1.
    """
    low, high = _wavelet_filters(wavelet)
    filters = torch.as_tensor(np.stack([low, high]), dtype=image.dtype, device=image.device)
    batch, height, width = image.shape
    rows = _periodic_analysis(image[:, None], filters, along_rows=True)
    both = _periodic_analysis(rows.reshape(batch * 2, 1, height // 2, width), filters, along_rows=False)
    subbands = both.reshape(batch, 2, 2, height // 2, width // 2)
    return subbands[:, 0, 0], subbands[:, 1, 0], subbands[:, 0, 1], subbands[:, 1, 1]


def wavedec2(image: torch.Tensor, wavelet: str, level: int) -> list[Any]:
    """Wielopoziomowa DWT 2-D jak ``pywt.wavedec2(..., mode="periodization")``.

    Returns:
        ``[cA_L, (cH_L, cV_L, cD_L), …, (cH_1, cV_1, cD_1)]``.
    """
    details: list[tuple[torch.Tensor, torch.Tensor, torch.Tensor]] = []
    approximation = image
    for _ in range(level):
        approximation, horizontal, vertical, diagonal = dwt2(approximation, wavelet)
        details.append((horizontal, vertical, diagonal))
    return [approximation, *reversed(details)]


def split_blocks(image: torch.Tensor, block_size: int) -> torch.Tensor:
    """Podział ``(B, H, W)`` na bloki ``(B, n, s, s)`` w kolejności rastrowej (jak ``_split_blocks`` wtyczek)."""
    batch, height, width = image.shape
    grid = image.reshape(batch, height // block_size, block_size, width // block_size, block_size)
    return grid.transpose(2, 3).reshape(batch, -1, block_size, block_size)


def block_dct(blocks: torch.Tensor) -> torch.Tensor:
    """Ortonormalna DCT-II 2-D bloków ``(…, s, s)`` jako mnożenie macierzy ``C·X·Cᵀ``."""
    size = blocks.shape[-1]
    matrix = torch.as_tensor(_dct_matrix(size), dtype=blocks.dtype, device=blocks.device)
    return matrix @ blocks @ matrix.T


def gather_blocks(blocks: torch.Tensor, indices: torch.Tensor) -> torch.Tensor:
    """Bloki ``(B, K, s, s)`` o indeksach ``(B, K)`` z ``(B, n, s, s)``."""
    rows = torch.arange(blocks.shape[0], device=blocks.device)[:, None]
    return blocks[rows, indices]


def hard_bits(margins: torch.Tensor) -> torch.Tensor:
    """Twarda decyzja odpowiednika: bit 1 dla ``z > 0``."""
    return (margins > 0).to(torch.uint8)


def soft_bit_error_rate(margins: torch.Tensor, bits: torch.Tensor, temperature: float) -> torch.Tensor:
    """Oczekiwany BER przy miękkiej decyzji: ``mean_i σ(−s_i·z_i/T)``, ``s_i = 2w_i − 1`` (``aplikacja.md`` §D4).

    Args:
        margins: Marginesy ``(B, K)`` odpowiednika.
        bits: Ładunek ``(B, K)`` o wartościach ``{0, 1}``.
        temperature: ``SurrogateExtractor.temperature`` odpowiednika, który wyznaczył marginesy.

    Returns:
        ``(B,)`` – po jednej wartości na obraz.
    """
    antipodal = 2.0 * bits.to(margins.dtype) - 1.0
    return torch.sigmoid(-antipodal * margins / temperature).mean(dim=-1)


def stack_key_material(
    materials: Sequence[Mapping[str, np.ndarray]], device: torch.device | str = "cpu"
) -> dict[str, torch.Tensor]:
    """Łączy materiał klucza kolejnych próbek w tensory ``(B, …)`` na urządzeniu docelowym."""
    return {
        name: torch.as_tensor(np.stack([material[name] for material in materials]), device=device)
        for name in materials[0]
    }


def _module_constant(plugin_class: type[BasePlugin], name: str) -> Any:
    """Stała modułu wtyczki (jedno źródło wartości, np. ``MIN_BIN_WIDTH``)."""
    return getattr(sys.modules[plugin_class.__module__], name)


class SurrogateExtractor(ABC):
    """Odpowiednik ``extract()`` jednej wtyczki: luminancja ``(B, 512, 512)`` → marginesy decyzji ``(B, K)``.

    Parametry wtyczki poza ``seed`` są stałe dla odpowiednika; klucz zmienia się między próbkami
    i trafia do ``margins()`` jako materiał klucza z ``key_material()``.
    """

    PLUGIN_NAME: ClassVar[str]
    PLUGIN_VERSION: ClassVar[str]
    IS_BLIND: ClassVar[bool] = True
    TEMPERATURE: ClassVar[float] = CONTINUOUS_MARGIN_TEMPERATURE

    def __init__(self, plugin_class: type[BasePlugin], params: Mapping[str, Any], payload_length: int) -> None:
        """Sprawdza parametry na instancji wtyczki i zapamiętuje stałe potoku.

        Raises:
            ValueError: Parametr odrzucony przez wtyczkę albo ładunek dłuższy niż jej pojemność.
        """
        self.plugin_class = plugin_class
        self.params = dict(params)
        self.payload_length = payload_length
        template = self.keyed_plugin(int(self.params["seed"]))
        capacity = template.effective_capacity_bits()
        if not 0 < payload_length <= capacity:
            raise ValueError(f"Długość ładunku {payload_length} poza zakresem 1–{capacity} wtyczki {self.PLUGIN_NAME}.")
        self._configure(template)

    @property
    def temperature(self) -> float:
        """Temperatura ``T`` miękkiej decyzji dla marginesów tego odpowiednika."""
        return self.TEMPERATURE

    def keyed_plugin(self, seed: int) -> BasePlugin:
        """Instancja wtyczki z parametrami odpowiednika i kluczem ``seed``."""
        return self.plugin_class(**{**self.params, "seed": seed})

    def key_material(self, seed: int, reference: np.ndarray | None = None) -> dict[str, np.ndarray]:
        """Materiał klucza jednej próbki z funkcji wtyczki (procesy robocze ``DataLoader``).

        Args:
            seed: Klucz wtyczki.
            reference: Oryginalny kanał Y ``(512, 512)``, ``uint8`` – wymagany dla wtyczki nieślepej.

        Raises:
            ValueError: Brak ``reference`` dla wtyczki nieślepej.
        """
        if not self.IS_BLIND and reference is None:
            raise ValueError(f"Wtyczka nieślepa {self.PLUGIN_NAME}: materiał klucza wymaga reference (nośnika).")
        return self._key_material(self.keyed_plugin(seed), reference)

    def margins(self, luminance: torch.Tensor, key: Mapping[str, torch.Tensor]) -> torch.Tensor:
        """Marginesy decyzji ``(B, K)`` w float64 dla luminancji ``(B, 512, 512)`` o wartościach [0, 255].

        Args:
            luminance: Kanał Y w dowolnym typie zmiennoprzecinkowym; gradient wraca do typu wejścia.
            key: Materiał klucza z ``stack_key_material`` (pierwszy wymiar ``B``).

        Raises:
            ValueError: Kształt inny niż ``(B, 512, 512)``.
        """
        if luminance.dim() != 3 or tuple(luminance.shape[1:]) != COVER_SHAPE:
            raise ValueError(f"Oczekiwano luminancji (B, {COVER_SIZE}, {COVER_SIZE}), otrzymano: {tuple(luminance.shape)}.")
        return self._margins(luminance.to(SURROGATE_DTYPE), key)

    @abstractmethod
    def _margins(self, luminance: torch.Tensor, key: Mapping[str, torch.Tensor]) -> torch.Tensor:
        """Marginesy decyzji ``(B, K)`` luminancji float64."""

    @abstractmethod
    def _configure(self, template: BasePlugin) -> None:
        """Zapamiętuje parametry potoku niezależne od klucza."""

    @abstractmethod
    def _key_material(self, plugin: BasePlugin, reference: np.ndarray | None) -> dict[str, np.ndarray]:
        """Materiał klucza dla instancji z danym ``seed``."""


class KundurSurrogate(SurrogateExtractor):
    """DWT (Kundur i Hatzinakos 1998): parzystość węzła środkowego współczynnika trójki, głosowanie po poziomach."""

    PLUGIN_NAME = "DWT"
    PLUGIN_VERSION = "1.0.0"
    TEMPERATURE = VOTE_BALANCE_TEMPERATURE

    def _configure(self, template: BasePlugin) -> None:
        self.wavelet: str = template.wavelet
        self.level: int = template.level
        self.bin_count: int = 2 * template.q - 1
        self.voting_levels: int = 1 if template.extraction_levels == "coarsest" else template.level
        self.min_bin_width: float = _module_constant(self.plugin_class, "MIN_BIN_WIDTH")

    def _key_material(self, plugin: BasePlugin, reference: np.ndarray | None) -> dict[str, np.ndarray]:
        """Indeks bitu pozycji głosujących poziomów (od najgrubszego), liczba głosów bitu i bity remisów.

        Bity remisów to losowanie ``_majority_vote`` wtyczki z tym samym stanem generatora co w ``extract()``.
        """
        detail_levels = plugin._decompose(np.zeros(COVER_SHAPE))[1:]
        rng = np.random.default_rng(plugin.seed)
        assignments = plugin._level_assignments(detail_levels, self.payload_length, rng)
        tie_bits = plugin._majority_vote(np.zeros(self.payload_length), rng)
        assignment = np.concatenate(assignments[: self.voting_levels])
        vote_count = np.bincount(assignment, minlength=self.payload_length)
        return {"assignment": assignment, "vote_count": vote_count, "tie_bits": tie_bits}

    def _margins(self, luminance: torch.Tensor, key: Mapping[str, torch.Tensor]) -> torch.Tensor:
        """§2.2 p. 2–3: w przód bilans głosów ±1 na głos, wstecz gradient średniej marginesów głosów."""
        detail_levels = wavedec2(luminance, self.wavelet, self.level)[1 : 1 + self.voting_levels]
        votes = torch.cat([self._node_parity_margins(bands) for bands in detail_levels], dim=1)
        vote_count = key["vote_count"].to(votes.dtype)
        soft = self._sum_votes(votes, key["assignment"]) / vote_count
        balance = self._sum_votes(torch.sign(votes), key["assignment"])
        # Remis głosowania (bilans 0) rozstrzyga bit losowania wtyczki; przesunięcie o pół głosu
        # nie zmienia znaku żadnego bilansu różnego od zera.
        tie_offset = torch.where(balance == 0, key["tie_bits"].to(votes.dtype) - 0.5, torch.zeros_like(balance))
        hard = (balance + tie_offset) / vote_count
        return soft + (hard - soft).detach()

    def _sum_votes(self, votes: torch.Tensor, assignment: torch.Tensor) -> torch.Tensor:
        """Suma głosów ``(B, P)`` każdego bitu ``(B, K)``."""
        return votes.new_zeros(votes.shape[0], self.payload_length).scatter_add_(1, assignment, votes)

    def _node_parity_margins(self, bands: tuple[torch.Tensor, torch.Tensor, torch.Tensor]) -> torch.Tensor:
        """Równanie (3): ``−cos(π·(r_2 − r_1)/Δ)``; ``+1`` w węźle nieparzystym (bit 1), 0 dla Δ = 0."""
        triples = torch.stack(bands, dim=-1).flatten(1, 2)
        low, middle, high = torch.sort(triples, dim=-1).values.unbind(dim=-1)
        bin_width = (high - low) / self.bin_count
        usable = bin_width > self.min_bin_width
        position = (middle - low) / torch.where(usable, bin_width, torch.ones_like(bin_width))
        return torch.where(usable, -torch.cos(torch.pi * position), torch.zeros_like(position))


class LaiTsaiSurrogate(SurrogateExtractor):
    """DWT-SVD (Lai i Tsai 2010): parzystość węzła kraty Δ/2 największej wartości osobliwej bloków LH i HL."""

    PLUGIN_NAME = "DWT-SVD"
    PLUGIN_VERSION = "1.0.0"

    def _configure(self, template: BasePlugin) -> None:
        self.wavelet: str = _module_constant(self.plugin_class, "WAVELET")
        self.delta: float = float(template.delta)

    def _key_material(self, plugin: BasePlugin, reference: np.ndarray | None) -> dict[str, np.ndarray]:
        """Bloki nośne podpasm LH i HL w kolejności bitów (permutacje ``_block_orders``)."""
        horizontal_order, vertical_order = plugin._block_orders()
        first, second = plugin._half_lengths(self.payload_length)
        return {"horizontal_blocks": horizontal_order[:first], "vertical_blocks": vertical_order[:second]}

    def _margins(self, luminance: torch.Tensor, key: Mapping[str, torch.Tensor]) -> torch.Tensor:
        """Równanie (5) w wariancie QIM: ``−cos(2π·S[0]/Δ)``; ``+1`` w węzłach Δ·(m + 1/2) (bit 1)."""
        _, horizontal, vertical, _ = dwt2(luminance, self.wavelet)
        largest = torch.cat(
            [
                torch.linalg.svdvals(gather_blocks(split_blocks(subband, SVD_BLOCK_SIZE), key[name]))[..., 0]
                for subband, name in ((horizontal, "horizontal_blocks"), (vertical, "vertical_blocks"))
            ],
            dim=1,
        )
        return -torch.cos(2.0 * torch.pi * largest / self.delta)


class SinghSurrogate(SurrogateExtractor):
    """DWT-DCT (Singh 2017, nieślepa): względna zmiana nośnika DCT bloków aproksymacji DWT."""

    PLUGIN_NAME = "DWT-DCT"
    PLUGIN_VERSION = "1.0.0"
    IS_BLIND = False

    def _configure(self, template: BasePlugin) -> None:
        self.wavelet: str = template.wavelet

    def _key_material(self, plugin: BasePlugin, reference: np.ndarray | None) -> dict[str, np.ndarray]:
        """Nośniki, ich wartości ``f`` w oryginale i zmiana ``f_1 − f`` po osadzeniu bitu 1 (równanie (11))."""
        original = plugin._block_dct(plugin._decompose(reference)[0]).reshape(-1)
        carriers = plugin._select_carriers(original, self.payload_length)
        carried = original[carriers]
        unit_change = plugin._modulate_carriers(carried, np.ones(self.payload_length, dtype=np.uint8)) - carried
        if not np.all(unit_change != 0):
            raise ValueError("Zerowa zmiana nośnika (alpha·|f| = min_change = 0): bit nie ma marginesu decyzji.")
        return {"carriers": carriers, "original": carried, "unit_change": unit_change}

    def _margins(self, luminance: torch.Tensor, key: Mapping[str, torch.Tensor]) -> torch.Tensor:
        """Równanie (12): ``(f′ − f)/(f_1 − f)`` ma znak ``(f′ − f)·sgn(f)``; ``±1`` w punktach osadzenia."""
        approximation = dwt2(luminance, self.wavelet)[0]
        coefficients = block_dct(split_blocks(approximation, DCT_BLOCK_SIZE)).flatten(1)
        received = torch.gather(coefficients, 1, key["carriers"])
        return (received - key["original"].to(received.dtype)) / key["unit_change"].to(received.dtype)


class StdmSurrogate(SurrogateExtractor):
    """DCT-STDM (Chen i Wornell 2001, §V-B): dekoder minimalnej odległości od dwóch krat z ditherem."""

    PLUGIN_NAME = "DCT-STDM"
    PLUGIN_VERSION = "1.0.0"

    def _configure(self, template: BasePlugin) -> None:
        self.delta: float = float(template.delta)
        rows, cols = template._band_positions()
        self.band_rows: np.ndarray = rows
        self.band_cols: np.ndarray = cols

    def _key_material(self, plugin: BasePlugin, reference: np.ndarray | None) -> dict[str, np.ndarray]:
        """Bloki nośne, wektory rozpraszające ``v`` i dither ``d_0`` kraty bitu 0."""
        carriers = plugin._order[: self.payload_length]
        dither_zero = plugin._dither(carriers, np.zeros(self.payload_length, dtype=np.uint8))
        return {"carriers": carriers, "spreading": plugin._spreading[carriers], "dither": dither_zero}

    def _margins(self, luminance: torch.Tensor, key: Mapping[str, torch.Tensor]) -> torch.Tensor:
        """Rzut ``ỹ = yᵀv`` (równanie (6)) i ``−cos(2π·(ỹ + d_0)/Δ)``; krata bitu 1 leży o Δ/2 od kraty bitu 0."""
        blocks = gather_blocks(split_blocks(luminance, DCT_BLOCK_SIZE), key["carriers"])
        band = block_dct(blocks)[:, :, self.band_rows, self.band_cols]
        projections = (band * key["spreading"].to(band.dtype)).sum(dim=-1)
        return -torch.cos(2.0 * torch.pi * (projections + key["dither"].to(band.dtype)) / self.delta)


SURROGATE_CLASSES: Mapping[str, type[SurrogateExtractor]] = {
    surrogate.PLUGIN_NAME: surrogate for surrogate in (KundurSurrogate, SinghSurrogate, LaiTsaiSurrogate, StdmSurrogate)
}


def surrogate_for(
    info: PluginInfo, payload_length: int, params: Mapping[str, Any] | None = None
) -> SurrogateExtractor:
    """Odpowiednik wtyczki wyroczni wskazanej przez ``PLUGIN_CONFIG["name"]``.

    Args:
        info: Wtyczka z ``core.engine.get_plugin``.
        payload_length: Liczba bitów ``K`` (1024 dla profilu A).
        params: Parametry wtyczki; ``None`` – domyślne z ``PLUGIN_CONFIG["params"]``.

    Raises:
        KeyError: Wtyczka spoza wyroczni.
        ValueError: Wersja wtyczki inna niż odtworzona przez odpowiednik.
    """
    name = str(info.config["name"])
    if name not in SURROGATE_CLASSES:
        raise KeyError(f"Brak odpowiednika dla wtyczki {name!r}; wyrocznia: {sorted(SURROGATE_CLASSES)}.")
    surrogate_class = SURROGATE_CLASSES[name]
    if info.config["version"] != surrogate_class.PLUGIN_VERSION:
        raise ValueError(
            f"Odpowiednik {name} odtwarza wersję {surrogate_class.PLUGIN_VERSION}, wtyczka ma {info.config['version']}."
        )
    resolved = info.default_params() if params is None else {**info.default_params(), **params}
    return surrogate_class(info.plugin_class, resolved, payload_length)
