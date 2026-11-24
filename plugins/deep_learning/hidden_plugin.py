"""
Algorytm: HiDDeN (koder i dekoder konwolucyjny trenowane z warstwami szumu) na kaflach obrazu RGB.
Źródło naukowe: J. Zhu, R. Kaplan, J. Johnson, L. Fei-Fei, "HiDDeN: Hiding Data With Deep
Networks", European Conference on Computer Vision (ECCV) 2018, arXiv:1807.09937.
Wagi domyślne: replikacja HiDDeN z repozytorium P. Fernandez i in., "The Stable Signature: Rooting
Watermarks in Latent Diffusion Models", ICCV 2023 (facebookresearch/stable_signature, katalog
``hidden/``, plik ``hidden_replicate.pth``, licencja CC-BY-NC 4.0).
Domena: DL (kafle obrazu RGB).
Typ ekstrakcji: Blind.

Opis działania i mapowanie pseudokodu (plugin.md §4.6):
- Wariant wybiera zawartość checkpointu: plik z kluczami ``encoder_decoder`` i ``params`` to wagi
  Meta (``MetaHidden48Codec``), plik z kluczem ``meta`` to wagi z ``training/train_hidden.py``
  (``Hidden64Codec``) → ``WatermarkPlugin._build_codec``.
- Dodatek A artykułu, koder: bloki Conv-BN-aktywacja (64 filtry 3x3) na obrazie, wiadomość
  powielona przestrzennie i złączona kanałowo z cechami oraz obrazem, blok Conv-BN-aktywacja
  i splot 1x1 do 3 kanałów → ``Encoder``, ``MetaEncoder``.
- Dodatek A, dekoder: bloki Conv-BN-aktywacja (64), blok do L kanałów, średnia przestrzenna,
  warstwa liniowa L × L → ``Decoder``, ``MetaDecoder``.
- Wagi Meta: obraz w [0, 1] znormalizowany statystykami ImageNet; wiadomość bipolarna ±1;
  I_w = I + strength · JND(I) · tanh(E(I, M)), gdzie JND to mapa progu widoczności luminancji
  i kontrastu (``jnd_heatmap``); bit = znak logitu dekodera → ``MetaHidden48Codec``.
- Wagi własne: obraz w [−1, 1], wiadomość {0, 1}, I_w = I_co + strength · (I_en − I_co),
  bit = wyjście dekodera > 0,5 („round each entry to 0 or 1”, dodatek A) → ``Hidden64Codec``.
- Końcowe ``clip/round/uint8`` zgodnie z kontraktem → ``WatermarkPlugin.embed``.

Ograniczenia i pojemność:
- Wyłącznie profil A (1024 bity). Wagi Meta niosą 48 bitów na obraz: obraz 512x512 dzielony jest
  na 64 kafle 64x64 (3072 miejsca), każdy bit ładunku zapisany 3 razy w odległych kaflach
  (kopia r zajmuje miejsca [1024·r, 1024·(r+1)) w kolejności rastrowej kafli), a odczyt sumuje
  logity kopii, jak parametr ``redundancy`` w kodzie źródłowym. Profil B wymagałby kafli 32x32
  i daje BER ok. 0,3 przy 40 dB (``logs/dev_journal.md``).
- Wagi własne: 16 kafli 128x128 × 64 bity; kafle bez bitów ładunku pozostają nietknięte.
- Kafle kodowane są niezależnie: atak lokalny niszczy bity obejmowanych kafli, a ataki
  geometryczne (``rotation``) przesuwają siatkę kafli względem dekodera.
- Wagi z ``checkpoints/<checkpoint>`` ładowane raz w ``__init__()``; brak pliku →
  ``FileNotFoundError``, parametry checkpointu niezgodne z architekturą → ``ValueError``.
  ``hidden_replicate.pth`` nie jest częścią repozytorium (licencja CC-BY-NC) – instrukcja
  pobrania w ``README.md``.
- Hiperparametry domyślne: checkpoint="hidden_replicate.pth", device="cpu", strength=1.0.
  Kalibracja siły i porównanie wariantów: ``logs/dev_journal.md``.

Odstępstwa od artykułu:
- Wagi Meta: aktywacja GELU zamiast ReLU, BatchNorm z eps = 1e-3, tanh na wyjściu kodera,
  dekoder z 8 blokami zamiast 7, L = 48 zamiast 30, trening na obrazach 256x256 ze stratą BCE
  dla wiadomości ±1, bez straty obrazu (λ_I = 0); niewidoczność zapewnia mnożnik JND przy
  osadzaniu. Kafle 64x64 są czterokrotnie mniejsze niż obrazy treningowe, co podnosi surowy
  BER kafla; nadmiar ×3 częściowo to kompensuje.
- Wagi własne: L = 64 zamiast 30, wejście RGB w [−1, 1] zamiast YUV, losowe wycinki 128x128,
  warstwy szumu Identity, JpegMask i Crop z kwantyzacją straight-through, 8000 obrazów COCO.
  Po 400 epokach BER walidacji bez ataku ≈ 0,29 (wynik negatywny, ``logs/dev_journal.md``).
- Parametr ``strength`` nie występuje w artykule; służy kalibracji PSNR wspólnej dla wszystkich
  wtyczek (01 §4.4).
- Obliczenia w ``float32`` (precyzja wag sieci) zamiast ``float64`` z plugin.md §3.
"""

import argparse
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

from plugins.base_plugin import BasePlugin

COVER_SIZE: int = 512
COLOR_CHANNELS: int = 3
CAPACITY_BITS: int = 1024
CONV_CHANNELS: int = 64
MIN_STRENGTH: float = 0.1
MAX_STRENGTH: float = 3.0
CHECKPOINT_CHOICES: tuple[str, ...] = ("hidden_replicate.pth", "hidden64.pt")
DEVICE_CHOICES: tuple[str, ...] = ("cpu", "cuda")
PIXEL_MAX: float = 255.0

TILE_SIZE: int = 128
MESSAGE_LENGTH: int = 64
ENCODER_BLOCKS: int = 4
DECODER_BLOCKS: int = 7
BIT_THRESHOLD: float = 0.5
PIXEL_SCALE: float = 127.5
CHECKPOINT_META: dict[str, Any] = {
    "architecture": "HiDDeN",
    "block_size": TILE_SIZE,
    "message_length": MESSAGE_LENGTH,
    "message_encoding": "binary01",
    "normalization": "minus1_plus1",
}

META_TILE_SIZE: int = 64
META_MESSAGE_LENGTH: int = 48
META_COPIES: int = 3
META_ENCODER_BLOCKS: int = 4
META_DECODER_BLOCKS: int = 8
META_BATCHNORM_EPS: float = 1e-3
META_EXPECTED_PARAMS: dict[str, Any] = {
    "encoder": "hidden",
    "decoder": "hidden",
    "num_bits": META_MESSAGE_LENGTH,
    "redundancy": 1,
    "encoder_depth": META_ENCODER_BLOCKS,
    "decoder_depth": META_DECODER_BLOCKS,
    "encoder_channels": CONV_CHANNELS,
    "decoder_channels": CONV_CHANNELS,
    "use_tanh": True,
}
IMAGENET_MEAN: tuple[float, float, float] = (0.485, 0.456, 0.406)
IMAGENET_STD: tuple[float, float, float] = (0.229, 0.224, 0.225)
LUMA_WEIGHTS: tuple[float, float, float] = (0.299, 0.587, 0.114)
JND_CONTRAST_WEIGHT: float = 0.3

PLUGIN_CONFIG: dict[str, Any] = {
    "name": "HiDDeN",
    "version": "2.0.0",
    "summary": "koder i dekoder konwolucyjny trenowane z warstwami szumu, osadzające bity na kaflach obrazu RGB",
    "source": {
        "title": "HiDDeN: Hiding Data With Deep Networks",
        "authors": ["J. Zhu", "R. Kaplan", "J. Johnson", "L. Fei-Fei"],
        "year": 2018,
        "venue": "European Conference on Computer Vision (ECCV 2018)",
        "identifier": "arXiv:1807.09937",
        "note": "Wagi domyślne: replikacja z repozytorium facebookresearch/stable_signature (P. Fernandez i in., "
                "„The Stable Signature: Rooting Watermarks in Latent Diffusion Models”, ICCV 2023), "
                "licencja CC-BY-NC 4.0.",
    },
    "domain": "DL",
    "supported_colorspaces": ["RGB"],
    "supported_profiles": ["Profile_A"],
    "max_capacity_bits": CAPACITY_BITS,
    "is_blind": True,
    "requires_gpu": False,
    "params": {
        "checkpoint": {"default": "hidden_replicate.pth", "type": "str", "choices": list(CHECKPOINT_CHOICES),
                       "tunable": False,
                       "description": "Plik wag w plugins/deep_learning/checkpoints/: hidden_replicate.pth "
                                      "(Meta, pobierany według README) lub hidden64.pt (training/train_hidden.py)."},
        "device": {"default": "cpu", "type": "str", "choices": list(DEVICE_CHOICES), "tunable": False,
                   "description": "Urządzenie inferencji; determinizm weryfikowany na CPU."},
        "strength": {"default": 1.0, "type": "float", "min": MIN_STRENGTH, "max": MAX_STRENGTH, "tunable": True,
                     "description": "Siła znaku: mnożnik JND·Δ (wagi Meta) albo różnicy I_en − I_co "
                                    "(hidden64.pt); większa wartość monotonicznie zwiększa zniekształcenie."},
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
    """Koder HiDDeN (wagi własne): obraz ``(B, 3, H, W)`` i wiadomość ``(B, L)`` → obraz zakodowany."""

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
    """Dekoder HiDDeN (wagi własne): obraz ``(B, 3, H, W)`` → przewidziana wiadomość ``(B, L)``."""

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


class MetaConvBlock(nn.Module):
    """Blok Conv-BN-GELU replikacji Meta; atrybut ``layers`` odpowiada kluczom ich ``state_dict``."""

    def __init__(self, in_channels: int, out_channels: int) -> None:
        """Splot 3x3 (krok 1, dopełnienie 1), BatchNorm z eps = 1e-3 i GELU."""
        super().__init__()
        self.layers = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, kernel_size=3, stride=1, padding=1),
            nn.BatchNorm2d(out_channels, eps=META_BATCHNORM_EPS),
            nn.GELU(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Przejście przez blok."""
        return self.layers(x)


class MetaEncoder(nn.Module):
    """Koder replikacji Meta: obraz znormalizowany i wiadomość ±1 → zmiana obrazu Δ ∈ (−1, 1)."""

    def __init__(self) -> None:
        """Cztery bloki na obrazie, blok po złączeniu z wiadomością i obrazem, splot 1x1 i tanh."""
        super().__init__()
        self.conv_bns = nn.Sequential(
            MetaConvBlock(COLOR_CHANNELS, CONV_CHANNELS),
            *[MetaConvBlock(CONV_CHANNELS, CONV_CHANNELS) for _ in range(META_ENCODER_BLOCKS - 1)],
        )
        self.after_concat_layer = MetaConvBlock(CONV_CHANNELS + COLOR_CHANNELS + META_MESSAGE_LENGTH, CONV_CHANNELS)
        self.final_layer = nn.Conv2d(CONV_CHANNELS, COLOR_CHANNELS, kernel_size=1)

    def forward(self, image: torch.Tensor, message: torch.Tensor) -> torch.Tensor:
        """Kolejność złączenia kanałów (wiadomość, cechy, obraz) jak w ``hidden/models.py``."""
        message_volume = message[:, :, None, None].expand(-1, -1, image.shape[2], image.shape[3])
        joined = torch.cat([message_volume, self.conv_bns(image), image], dim=1)
        return torch.tanh(self.final_layer(self.after_concat_layer(joined)))


class MetaDecoder(nn.Module):
    """Dekoder replikacji Meta: obraz znormalizowany → logity 48 bitów (znak = bit)."""

    def __init__(self) -> None:
        """Osiem bloków (64), blok do 48 kanałów, średnia przestrzenna i warstwa liniowa 48 × 48."""
        super().__init__()
        self.layers = nn.Sequential(
            MetaConvBlock(COLOR_CHANNELS, CONV_CHANNELS),
            *[MetaConvBlock(CONV_CHANNELS, CONV_CHANNELS) for _ in range(META_DECODER_BLOCKS - 1)],
            MetaConvBlock(CONV_CHANNELS, META_MESSAGE_LENGTH),
            nn.AdaptiveAvgPool2d(1),
        )
        self.linear = nn.Linear(META_MESSAGE_LENGTH, META_MESSAGE_LENGTH)

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        """Logity ``(B, 48)``."""
        return self.linear(self.layers(image).flatten(1))


def jnd_heatmap(image: torch.Tensor) -> torch.Tensor:
    """Mapa JND ``(B, 1, H, W)`` w skali [0, 1] dla obrazu RGB ``(B, 3, H, W)`` w [0, 1].

    Model progu widoczności z ``hidden/attenuations.py`` (Meta, za active_indexing): maskowanie
    luminancją ``la`` (średnia ważona 5x5 jasności) i kontrastem ``cm`` (moduł gradientu Sobela),
    łączone wzorem ``la + cm − 0,3 · min(la, cm)``.
    """
    luma = PIXEL_MAX * sum(weight * image[:, channel : channel + 1] for channel, weight in enumerate(LUMA_WEIGHTS))
    kernel_lum = torch.tensor(
        [[1, 1, 1, 1, 1], [1, 2, 2, 2, 1], [1, 2, 0, 2, 1], [1, 2, 2, 2, 1], [1, 1, 1, 1, 1]],
        dtype=image.dtype, device=image.device,
    )[None, None]
    kernel_x = torch.tensor([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=image.dtype, device=image.device)[None, None]
    background = F.conv2d(luma, kernel_lum, padding=2) / 32
    luminance_mask = torch.where(
        background <= 127,
        17 * (1 - torch.sqrt(background.clamp(min=0) / 127)) + 3,
        3 / 128 * (background - 127) + 3,
    )
    gradient = torch.sqrt(
        F.conv2d(luma, kernel_x, padding=1) ** 2 + F.conv2d(luma, kernel_x.transpose(-1, -2), padding=1) ** 2
    )
    contrast_mask = 0.117 * 16 * gradient**2.4 / (gradient**2 + 26**2)
    combined = luminance_mask + contrast_mask - JND_CONTRAST_WEIGHT * torch.minimum(luminance_mask, contrast_mask)
    return combined / PIXEL_MAX


def split_tiles(image: torch.Tensor, tile: int) -> torch.Tensor:
    """``(C, 512, 512)`` → ``(n², C, tile, tile)``, kafle wiersz po wierszu."""
    channels, per_side = image.shape[0], COVER_SIZE // tile
    grid = image.reshape(channels, per_side, tile, per_side, tile)
    return grid.permute(1, 3, 0, 2, 4).reshape(per_side * per_side, channels, tile, tile)


def merge_tiles(tiles: torch.Tensor) -> torch.Tensor:
    """``(n², C, tile, tile)`` → ``(C, 512, 512)``; odwrotność ``split_tiles``."""
    count, channels, tile = tiles.shape[0], tiles.shape[1], tiles.shape[-1]
    per_side = int(round(count**0.5))
    grid = tiles.reshape(per_side, per_side, channels, tile, tile)
    return grid.permute(2, 0, 3, 1, 4).reshape(channels, COVER_SIZE, COVER_SIZE)


class Hidden64Codec:
    """Wagi własne (``training/train_hidden.py``): 16 kafli 128x128 × 64 bity, wejście w [−1, 1]."""

    def __init__(self, state: dict[str, Any], device: torch.device, strength: float) -> None:
        """Sprawdza ``meta`` i ładuje koder oraz dekoder.

        Raises:
            ValueError: ``meta`` niezgodne z ``CHECKPOINT_META``.
        """
        meta = state.get("meta", {})
        mismatched = {key: meta.get(key) for key, value in CHECKPOINT_META.items() if meta.get(key) != value}
        if mismatched:
            raise ValueError(f"Checkpoint niezgodny z architekturą {CHECKPOINT_META}: {mismatched}.")
        self.device = device
        self.strength = strength
        self.encoder = freeze(Encoder(), state["state_dict"]["encoder"], device)
        self.decoder = freeze(Decoder(), state["state_dict"]["decoder"], device)

    def embed(self, image: np.ndarray, bits: np.ndarray) -> np.ndarray:
        """Piksele ``float64`` obrazu z ``bits`` (≤ 1024) w kolejnych kaflach; reszta kafli bez zmian."""
        tiles = split_tiles(self._to_tensor(image), TILE_SIZE)
        carrier_count = -(-bits.size // MESSAGE_LENGTH)
        padded = np.zeros(carrier_count * MESSAGE_LENGTH, dtype=np.float32)
        padded[: bits.size] = bits
        messages = torch.from_numpy(padded.reshape(carrier_count, MESSAGE_LENGTH)).to(self.device)
        with torch.no_grad():
            encoded = self.encoder(tiles[:carrier_count], messages)
        marked = tiles.clone()
        marked[:carrier_count] = tiles[:carrier_count] + self.strength * (encoded - tiles[:carrier_count])
        return (merge_tiles(marked).permute(1, 2, 0).cpu().numpy().astype(np.float64) + 1.0) * PIXEL_SCALE

    def decode(self, image: np.ndarray) -> np.ndarray:
        """1024 bity: dodatek A, „round each entry to 0 or 1” (próg 0,5)."""
        with torch.no_grad():
            decoded = self.decoder(split_tiles(self._to_tensor(image), TILE_SIZE))
        return (decoded.cpu().numpy().ravel() > BIT_THRESHOLD).astype(np.uint8)

    def _to_tensor(self, image: np.ndarray) -> torch.Tensor:
        normalized = image.astype(np.float32) / PIXEL_SCALE - 1.0
        return torch.from_numpy(normalized).permute(2, 0, 1).to(self.device)


class MetaHidden48Codec:
    """Wagi Meta: 64 kafle 64x64 × 48 bitów = 1024 bity × 3 kopie, osadzanie z mnożnikiem JND."""

    def __init__(self, state: dict[str, Any], device: torch.device, strength: float) -> None:
        """Sprawdza ``params`` treningu i ładuje koder oraz dekoder (prefiksy ``module.`` usunięte).

        Raises:
            ValueError: Parametry treningu niezgodne z ``META_EXPECTED_PARAMS``.
        """
        params = vars(state["params"])
        mismatched = {key: params.get(key) for key, value in META_EXPECTED_PARAMS.items() if params.get(key) != value}
        if mismatched:
            raise ValueError(f"Checkpoint Meta niezgodny z architekturą {META_EXPECTED_PARAMS}: {mismatched}.")
        weights = {key.removeprefix("module."): value for key, value in state["encoder_decoder"].items()}
        self.device = device
        self.strength = strength
        self.encoder = freeze(MetaEncoder(), select_prefix(weights, "encoder."), device)
        self.decoder = freeze(MetaDecoder(), select_prefix(weights, "decoder."), device)
        self.mean = torch.tensor(IMAGENET_MEAN, device=device).view(1, COLOR_CHANNELS, 1, 1)
        self.std = torch.tensor(IMAGENET_STD, device=device).view(1, COLOR_CHANNELS, 1, 1)

    def embed(self, image: np.ndarray, bits: np.ndarray) -> np.ndarray:
        """Piksele ``float64``: I_w = I + strength · JND(I) · Δ w przestrzeni znormalizowanej."""
        unit = self._to_unit(image)
        padded = np.zeros(CAPACITY_BITS, dtype=np.float32)
        padded[: bits.size] = bits
        slots = np.tile(padded, META_COPIES).reshape(-1, META_MESSAGE_LENGTH)
        messages = torch.from_numpy(2.0 * slots - 1.0).to(self.device)
        # Mapa JND liczona na całym obrazie, a nie na kaflach, aby uniknąć zawyżonych gradientów Sobela
        # na sztucznych krawędziach kafli wyznaczonych przez dopełnienie zerami.
        heatmap = split_tiles(jnd_heatmap(unit[None])[0], META_TILE_SIZE)
        normalized = self._normalize(split_tiles(unit, META_TILE_SIZE))
        with torch.no_grad():
            delta = self.encoder(normalized, messages)
        marked = (normalized + self.strength * heatmap * delta) * self.std + self.mean
        return merge_tiles(marked).permute(1, 2, 0).cpu().numpy().astype(np.float64) * PIXEL_MAX

    def decode(self, image: np.ndarray) -> np.ndarray:
        """1024 bity: znak sumy logitów trzech kopii (``redundancy`` w ``hidden/models.py``)."""
        normalized = self._normalize(split_tiles(self._to_unit(image), META_TILE_SIZE))
        with torch.no_grad():
            logits = self.decoder(normalized)
        copies = logits.cpu().numpy().reshape(META_COPIES, CAPACITY_BITS)
        return (copies.sum(axis=0) > 0).astype(np.uint8)

    def _to_unit(self, image: np.ndarray) -> torch.Tensor:
        return torch.from_numpy(image.astype(np.float32) / PIXEL_MAX).permute(2, 0, 1).to(self.device)

    def _normalize(self, unit_tiles: torch.Tensor) -> torch.Tensor:
        return (unit_tiles - self.mean) / self.std


def select_prefix(weights: dict[str, torch.Tensor], prefix: str) -> dict[str, torch.Tensor]:
    """Wagi podsieci: klucze zaczynające się od ``prefix`` z usuniętym prefiksem."""
    return {key.removeprefix(prefix): value for key, value in weights.items() if key.startswith(prefix)}


def freeze(model: nn.Module, weights: dict[str, torch.Tensor], device: torch.device) -> nn.Module:
    """Ładuje wagi ściśle, przenosi na urządzenie i zamraża (``eval``: BatchNorm ze statystyk treningu)."""
    model.load_state_dict(weights)
    model.to(device)
    model.eval()
    model.requires_grad_(False)
    return model


class WatermarkPlugin(BasePlugin):
    """Znakowanie 1024 bitami (profil A) przez wytrenowany koder i dekoder HiDDeN na kaflach obrazu."""

    def __init__(self, checkpoint: str = "hidden_replicate.pth", device: str = "cpu", strength: float = 1.0) -> None:
        """Ładuje jednorazowo wagi z ``checkpoints/<checkpoint>`` i wybiera wariant po ich zawartości.

        Raises:
            ValueError: Parametr poza zakresem, niedostępne CUDA lub checkpoint niezgodny z architekturą.
            FileNotFoundError: Brak pliku checkpointu.
        """
        self._require_checkpoint_name(checkpoint)
        self._require_device(device)
        self._require_in_range("strength", strength, MIN_STRENGTH, MAX_STRENGTH)
        self.checkpoint = checkpoint
        self.device = torch.device(device)
        self.strength = strength
        state = self._load_checkpoint(Path(__file__).parent / "checkpoints" / checkpoint)
        self._codec = self._build_codec(state)

    def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray:
        """Osadza pierwsze 1024 bity ładunku w kaflach obrazu.

        Args:
            image: Obraz RGB ``(512, 512, 3)``, ``uint8``.
            payload_bits: Wektor ``(N,)`` o wartościach ``{0, 1}``, ``uint8``.

        Returns:
            Obraz RGB ze znakiem wodnym ``(512, 512, 3)``, ``uint8``.
        """
        self._validate_image(image)
        bits = self._validate_payload(payload_bits)[:CAPACITY_BITS]
        watermarked = self._codec.embed(image, bits)
        return np.clip(np.round(watermarked), 0, 255).astype(np.uint8)

    def extract(
        self,
        watermarked_image: np.ndarray,
        expected_length: int = 1024,
        reference_image: np.ndarray | None = None,
    ) -> np.ndarray:
        """Dekoduje 1024 bity z kafli; bity powyżej pojemności są dopełniane zerami.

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
        bits = self._codec.decode(watermarked_image)
        readable = min(expected_length, CAPACITY_BITS)
        extracted = np.zeros(expected_length, dtype=np.uint8)
        extracted[:readable] = bits[:readable]
        return extracted

    def _load_checkpoint(self, path: Path) -> dict[str, Any]:
        if not path.is_file():
            raise FileNotFoundError(
                f"Brak checkpointu {path}; hidden_replicate.pth pobierz według README (Dodatek D3), "
                "hidden64.pt tworzy training/train_hidden.py (plugin.md §4.6)."
            )
        # Checkpoint Meta zawiera argparse.Namespace z parametrami treningu; dopuszczenie tej jednej
        # klasy zachowuje bezpieczne wczytywanie weights_only=True (bez wykonywania dowolnego kodu).
        with torch.serialization.safe_globals([argparse.Namespace]):
            return torch.load(path, map_location=self.device, weights_only=True)

    def _build_codec(self, state: dict[str, Any]) -> Hidden64Codec | MetaHidden48Codec:
        if "meta" in state:
            return Hidden64Codec(state, self.device, self.strength)
        if "encoder_decoder" in state and "params" in state:
            return MetaHidden48Codec(state, self.device, self.strength)
        raise ValueError(f"Nieznany format checkpointu {self.checkpoint!r}: klucze {sorted(state)}.")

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
        if checkpoint not in CHECKPOINT_CHOICES:
            raise ValueError(f"Parametr checkpoint={checkpoint!r} spoza {list(CHECKPOINT_CHOICES)}.")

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
