"""
Algorytm: HiDDeN-64 (koder i dekoder konwolucyjny trenowane z warstwą szumu, L = 64 bity na kafel).
Źródło naukowe: J. Zhu, R. Kaplan, J. Johnson, L. Fei-Fei, "HiDDeN: Hiding Data With Deep
Networks", European Conference on Computer Vision (ECCV) 2018, arXiv:1807.09937.
Domena: DL (kafle 128x128 obrazu RGB).
Typ ekstrakcji: Blind.

Opis działania i mapowanie pseudokodu:
- Kafelkowanie (plugin.md §4.6): obraz 512x512 → 4 × 4 kafle 128x128 jako jeden batch
  ``(16, 3, 128, 128)``; bity ``[64·k, 64·(k+1))`` trafiają do kafla ``k`` w kolejności
  rastrowej → ``_split_tiles``, ``_merge_tiles``, ``_tile_messages``.
- Dodatek A, koder: cztery bloki Conv-BN-ReLU (64 filtry 3x3) na obrazie → ``Encoder.image_features``;
  wiadomość powielona przestrzennie do bryły L × H × W i złączona kanałowo z cechami oraz
  obrazem (64 + L + 3 kanały) → ``Encoder.forward``; blok Conv-BN-ReLU (64) i splot 1x1 do
  3 kanałów bez aktywacji → ``Encoder.fusion``, ``Encoder.output``.
- Dodatek A, dekoder: siedem bloków Conv-BN-ReLU (64), blok Conv-BN-ReLU (L), średnia po
  wymiarach przestrzennych i warstwa liniowa L × L → ``Decoder``.
- Dodatek A, „round each entry to 0 or 1”: próg 0,5 na wyjściu dekodera → ``_decode_bits``.
- Równania (1)–(2) (straty L_M, L_I, L_G, L_A) oraz warstwy szumu z §3 dotyczą treningu
  → ``training/train_hidden.py``, który importuje ``Encoder`` i ``Decoder`` z tego modułu.
- Siła osadzania: I_w = I_co + strength · (I_en − I_co) → ``_apply_strength``.
- Normalizacja ``x / 127.5 − 1`` i odwrotna → ``_to_tensor``, ``_to_pixels``; końcowe
  ``clip/round/uint8`` zgodnie z kontraktem.

Ograniczenia i pojemność:
- 16 kafli × 64 bity = 1024 bity: wyłącznie profil A (profil B wymagałby 256 bitów na kafel).
  Ładunek krótszy od pojemności wypełnia kolejne kafle, ostatni dopełniony zerami; kafle bez
  bitów ładunku pozostają nietknięte.
- Kafle są kodowane niezależnie, więc atak lokalny niszczy tylko bity kafli, które obejmuje;
  ataki geometryczne (``rotation``) przesuwają siatkę kafli względem dekodera.
- Wagi z ``checkpoints/<checkpoint>`` ładowane raz w ``__init__()``; brak pliku →
  ``FileNotFoundError``, ``meta`` niezgodne z architekturą → ``ValueError``.
- Hiperparametry domyślne: checkpoint="hidden64.pt", device="cpu", strength=1.0.
  Przebieg treningu i kalibracja siły: ``logs/dev_journal.md``.

Odstępstwa od artykułu:
- L = 64 zamiast L = 30: 16 kafli × 64 bity daje 1024 bity profilu A; 64 bity to także
  oszacowanie ładunku Digimarc z dodatku B artykułu.
- Wejście RGB znormalizowane do [−1, 1] zamiast YUV: konwersja przestrzeni barw należy do
  ``ImageManager`` (plugin.md §6); warstwa JpegMask liczy YUV wewnątrz siebie podczas treningu.
- Obraz 512x512 dzielony na 16 niezależnych kafli 128x128 (rozmiar z artykułu); na granicach
  kafli mogą powstać nieciągłości.
- Trening na losowych wycinkach 128x128 zamiast obrazów COCO przeskalowanych do 128x128,
  aby statystyka danych odpowiadała kaflom obrazu 512x512.
- Warstwy szumu ograniczone do Identity, JpegMask i Crop (plugin.md §4.6) zamiast pełnego
  zestawu modelu „Combined”; dodana zawsze stosowana kwantyzacja do uint8 z estymatorem
  straight-through, bo inferencja kończy się ``np.round``.
- Parametr ``strength`` (skalowanie różnicy I_en − I_co przy inferencji) nie występuje
  w artykule; służy kalibracji PSNR wspólnej dla wszystkich wtyczek (01 §4.4).
- Zbiór treningowy: 8000 obrazów COCO train2017 i 1000 walidacyjnych zamiast 10 000 i 1000.
- Dyskryminator z jednym logitem i BCE zamiast dwóch logitów; obie postaci są równoważne.
- Obliczenia w ``float32`` (precyzja wag sieci) zamiast ``float64`` z plugin.md §3.
"""

from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn

from plugins.base_plugin import BasePlugin

COVER_SIZE: int = 512
COLOR_CHANNELS: int = 3
TILE_SIZE: int = 128
TILES_PER_SIDE: int = COVER_SIZE // TILE_SIZE
TILE_COUNT: int = TILES_PER_SIDE * TILES_PER_SIDE
MESSAGE_LENGTH: int = 64
CAPACITY_BITS: int = TILE_COUNT * MESSAGE_LENGTH
CONV_CHANNELS: int = 64
ENCODER_BLOCKS: int = 4
DECODER_BLOCKS: int = 7
BIT_THRESHOLD: float = 0.5
PIXEL_SCALE: float = 127.5
MIN_STRENGTH: float = 0.1
MAX_STRENGTH: float = 3.0
CHECKPOINT_SUFFIX: str = ".pt"
DEVICE_CHOICES: tuple[str, ...] = ("cpu", "cuda")

CHECKPOINT_META: dict[str, Any] = {
    "architecture": "HiDDeN",
    "block_size": TILE_SIZE,
    "message_length": MESSAGE_LENGTH,
    "message_encoding": "binary01",
    "normalization": "minus1_plus1",
}

PLUGIN_CONFIG: dict[str, Any] = {
    "name": "HiDDeN-64_Zhu2018",
    "version": "1.0.0",
    "author_reference": "Zhu, Kaplan, Johnson, Fei-Fei (2018), ECCV 2018, arXiv:1807.09937",
    "domain": "DL",
    "supported_colorspaces": ["RGB"],
    "supported_profiles": ["Profile_A"],
    "max_capacity_bits": CAPACITY_BITS,
    "is_blind": True,
    "requires_gpu": False,
    "params": {
        "checkpoint": {"default": "hidden64.pt", "type": "str",
                       "description": "Plik wag w plugins/deep_learning/checkpoints/ (training/train_hidden.py)."},
        "device": {"default": "cpu", "type": "str", "choices": list(DEVICE_CHOICES),
                   "description": "Urządzenie inferencji; determinizm weryfikowany na CPU."},
        "strength": {"default": 1.0, "type": "float", "min": MIN_STRENGTH, "max": MAX_STRENGTH,
                     "description": "Mnożnik różnicy I_en − I_co (1 = wyjście kodera); "
                                    "większa wartość monotonicznie zwiększa zniekształcenie."},
    },
}


def conv_bn_relu(in_channels: int, out_channels: int) -> nn.Sequential:
    """Blok Conv-BN-ReLU z dodatku A: splot 3x3, krok 1, dopełnienie 1."""
    return nn.Sequential(
        nn.Conv2d(in_channels, out_channels, kernel_size=3, stride=1, padding=1),
        nn.BatchNorm2d(out_channels),
        nn.ReLU(inplace=True),
    )


class Encoder(nn.Module):
    """Koder HiDDeN: obraz ``(B, 3, H, W)`` i wiadomość ``(B, L)`` → obraz zakodowany ``(B, 3, H, W)``."""

    def __init__(self, message_length: int = MESSAGE_LENGTH) -> None:
        """Buduje warstwy kodera z dodatku A dla wiadomości o długości ``message_length``."""
        super().__init__()
        self.image_features = nn.Sequential(
            conv_bn_relu(COLOR_CHANNELS, CONV_CHANNELS),
            *[conv_bn_relu(CONV_CHANNELS, CONV_CHANNELS) for _ in range(ENCODER_BLOCKS - 1)],
        )
        self.fusion = conv_bn_relu(CONV_CHANNELS + message_length + COLOR_CHANNELS, CONV_CHANNELS)
        self.output = nn.Conv2d(CONV_CHANNELS, COLOR_CHANNELS, kernel_size=1)

    def forward(self, image: torch.Tensor, message: torch.Tensor) -> torch.Tensor:
        """Łączy cechy obrazu, bryłę wiadomości powieloną przestrzennie i sam obraz."""
        features = self.image_features(image)
        message_volume = message[:, :, None, None].expand(-1, -1, image.shape[2], image.shape[3])
        return self.output(self.fusion(torch.cat([features, message_volume, image], dim=1)))


class Decoder(nn.Module):
    """Dekoder HiDDeN: obraz ``(B, 3, H, W)`` dowolnego rozmiaru → przewidziana wiadomość ``(B, L)``."""

    def __init__(self, message_length: int = MESSAGE_LENGTH) -> None:
        """Buduje warstwy dekodera z dodatku A dla wiadomości o długości ``message_length``."""
        super().__init__()
        self.features = nn.Sequential(
            conv_bn_relu(COLOR_CHANNELS, CONV_CHANNELS),
            *[conv_bn_relu(CONV_CHANNELS, CONV_CHANNELS) for _ in range(DECODER_BLOCKS - 1)],
            conv_bn_relu(CONV_CHANNELS, message_length),
            nn.AdaptiveAvgPool2d(1),
        )
        self.linear = nn.Linear(message_length, message_length)

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        """Średnia przestrzenna czyni dekoder niezależnym od rozmiaru wejścia (warstwa Crop)."""
        return self.linear(self.features(image).flatten(1))


class WatermarkPlugin(BasePlugin):
    """Znakowanie 64 bitami na kafel 128x128 przez wytrenowany koder i dekoder HiDDeN."""

    def __init__(self, checkpoint: str = "hidden64.pt", device: str = "cpu", strength: float = 1.0) -> None:
        """Ładuje jednorazowo wagi kodera i dekodera z ``checkpoints/<checkpoint>``.

        Raises:
            ValueError: Parametr poza zakresem, niedostępne CUDA lub ``meta`` niezgodne z architekturą.
            FileNotFoundError: Brak pliku checkpointu.
        """
        self._require_checkpoint_name(checkpoint)
        self._require_device(device)
        self._require_in_range("strength", strength, MIN_STRENGTH, MAX_STRENGTH)
        self.checkpoint = checkpoint
        self.device = torch.device(device)
        self.strength = strength
        state = self._load_checkpoint(Path(__file__).parent / "checkpoints" / checkpoint)
        self.encoder = self._frozen(Encoder(), state["state_dict"]["encoder"])
        self.decoder = self._frozen(Decoder(), state["state_dict"]["decoder"])

    def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray:
        """Koduje kolejne 64-bitowe fragmenty ładunku w kaflach 128x128.

        Ładunek dłuższy niż ``CAPACITY_BITS`` jest osadzany w pierwszych ``CAPACITY_BITS`` bitach.

        Args:
            image: Obraz RGB ``(512, 512, 3)``, ``uint8``.
            payload_bits: Wektor ``(N,)`` o wartościach ``{0, 1}``, ``uint8``.

        Returns:
            Obraz RGB ze znakiem wodnym ``(512, 512, 3)``, ``uint8``.
        """
        self._validate_image(image)
        bits = self._validate_payload(payload_bits)[:CAPACITY_BITS]
        tiles = self._split_tiles(self._to_tensor(image))
        messages, carrier_count = self._tile_messages(bits)
        with torch.no_grad():
            encoded = self.encoder(tiles[:carrier_count], messages)
        marked = tiles.clone()
        marked[:carrier_count] = self._apply_strength(tiles[:carrier_count], encoded)
        watermarked = self._to_pixels(self._merge_tiles(marked))
        return np.clip(np.round(watermarked), 0, 255).astype(np.uint8)

    def extract(
        self,
        watermarked_image: np.ndarray,
        expected_length: int = 1024,
        reference_image: np.ndarray | None = None,
    ) -> np.ndarray:
        """Dekoduje 64 bity z każdego kafla i spłaszcza je w kolejności rastrowej kafli.

        Bity powyżej ``CAPACITY_BITS`` są dopełniane zerami.

        Args:
            watermarked_image: Obraz RGB ``(512, 512, 3)``, ``uint8``, potencjalnie po ataku.
            expected_length: Liczba bitów do wyodrębnienia (1024 dla profilu A).
            reference_image: Ignorowany (wtyczka ślepa).

        Returns:
            Wektor ``(expected_length,)`` o wartościach ``{0, 1}``, ``uint8``.
        """
        self._validate_image(watermarked_image)
        if expected_length < 0:
            raise ValueError(f"expected_length musi być nieujemne, otrzymano: {expected_length}.")
        tiles = self._split_tiles(self._to_tensor(watermarked_image))
        with torch.no_grad():
            decoded = self.decoder(tiles)
        bits = self._decode_bits(decoded)
        readable = min(expected_length, CAPACITY_BITS)
        extracted = np.zeros(expected_length, dtype=np.uint8)
        extracted[:readable] = bits[:readable]
        return extracted

    def _load_checkpoint(self, path: Path) -> dict[str, Any]:
        if not path.is_file():
            raise FileNotFoundError(
                f"Brak checkpointu {path}; wagi tworzy training/train_hidden.py (plugin.md §4.6)."
            )
        state = torch.load(path, map_location=self.device, weights_only=True)
        self._validate_meta(state.get("meta", {}))
        return state

    def _frozen(self, model: nn.Module, weights: dict[str, torch.Tensor]) -> nn.Module:
        model.load_state_dict(weights)
        model.to(self.device)
        model.eval()
        model.requires_grad_(False)
        return model

    def _to_tensor(self, image: np.ndarray) -> torch.Tensor:
        normalized = image.astype(np.float32) / PIXEL_SCALE - 1.0
        return torch.from_numpy(normalized).permute(2, 0, 1).to(self.device)

    @staticmethod
    def _to_pixels(tensor: torch.Tensor) -> np.ndarray:
        return ((tensor.permute(1, 2, 0).cpu().numpy() + 1.0) * PIXEL_SCALE).astype(np.float64)

    @staticmethod
    def _split_tiles(image: torch.Tensor) -> torch.Tensor:
        """``(3, 512, 512)`` → ``(16, 3, 128, 128)``, kafle wiersz po wierszu."""
        grid = image.reshape(COLOR_CHANNELS, TILES_PER_SIDE, TILE_SIZE, TILES_PER_SIDE, TILE_SIZE)
        return grid.permute(1, 3, 0, 2, 4).reshape(TILE_COUNT, COLOR_CHANNELS, TILE_SIZE, TILE_SIZE)

    @staticmethod
    def _merge_tiles(tiles: torch.Tensor) -> torch.Tensor:
        """``(16, 3, 128, 128)`` → ``(3, 512, 512)``; odwrotność ``_split_tiles``."""
        grid = tiles.reshape(TILES_PER_SIDE, TILES_PER_SIDE, COLOR_CHANNELS, TILE_SIZE, TILE_SIZE)
        return grid.permute(2, 0, 3, 1, 4).reshape(COLOR_CHANNELS, COVER_SIZE, COVER_SIZE)

    def _tile_messages(self, bits: np.ndarray) -> tuple[torch.Tensor, int]:
        """Wiadomości kafli niosących bity; ostatnia dopełniona zerami do ``MESSAGE_LENGTH``."""
        carrier_count = -(-bits.size // MESSAGE_LENGTH)
        padded = np.zeros(carrier_count * MESSAGE_LENGTH, dtype=np.float32)
        padded[: bits.size] = bits
        messages = torch.from_numpy(padded.reshape(carrier_count, MESSAGE_LENGTH))
        return messages.to(self.device), carrier_count

    def _apply_strength(self, cover: torch.Tensor, encoded: torch.Tensor) -> torch.Tensor:
        return cover + self.strength * (encoded - cover)

    @staticmethod
    def _decode_bits(decoded: torch.Tensor) -> np.ndarray:
        """Dodatek A: każde wyjście dekodera zaokrąglane do 0 lub 1 (próg 0,5)."""
        return (decoded.cpu().numpy().ravel() > BIT_THRESHOLD).astype(np.uint8)

    @staticmethod
    def _validate_meta(meta: dict[str, Any]) -> None:
        mismatched = {key: meta.get(key) for key, value in CHECKPOINT_META.items() if meta.get(key) != value}
        if mismatched:
            raise ValueError(f"Checkpoint niezgodny z architekturą wtyczki {CHECKPOINT_META}: {mismatched}.")

    @staticmethod
    def _validate_image(image: np.ndarray) -> None:
        if not isinstance(image, np.ndarray):
            raise TypeError("Obraz wejściowy musi być obiektem numpy.ndarray.")
        if image.dtype != np.uint8:
            raise ValueError(f"Wymagany typ obrazu to uint8, otrzymano: {image.dtype}.")
        if image.shape != (COVER_SIZE, COVER_SIZE, COLOR_CHANNELS):
            raise ValueError(
                f"Oczekiwano kształtu ({COVER_SIZE}, {COVER_SIZE}, {COLOR_CHANNELS}), otrzymano: {image.shape}."
            )

    @staticmethod
    def _validate_payload(payload_bits: np.ndarray) -> np.ndarray:
        bits = np.asarray(payload_bits).ravel()
        if not np.isin(bits, (0, 1)).all():
            raise ValueError("Ładunek może zawierać wyłącznie bity 0 i 1.")
        return bits.astype(np.uint8)

    @staticmethod
    def _require_checkpoint_name(checkpoint: str) -> None:
        if Path(checkpoint).name != checkpoint or not checkpoint.endswith(CHECKPOINT_SUFFIX):
            raise ValueError(f"checkpoint musi być nazwą pliku {CHECKPOINT_SUFFIX} w checkpoints/: {checkpoint!r}.")

    @staticmethod
    def _require_device(device: str) -> None:
        if device not in DEVICE_CHOICES:
            raise ValueError(f"Parametr device={device!r} spoza {list(DEVICE_CHOICES)}.")
        if device == "cuda" and not torch.cuda.is_available():
            raise ValueError("device='cuda' wymaga torch z obsługą CUDA i dostępnej karty GPU.")

    @staticmethod
    def _require_in_range(name: str, value: float, low: float, high: float) -> None:
        if not low <= value <= high:
            raise ValueError(f"Parametr {name}={value} poza zakresem [{low}, {high}].")
