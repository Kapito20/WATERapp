"""Minimalny trening HiDDeN-64 (wagi własne ``hidden64.pt`` wtyczki ``hidden``).

Architekturę kodera i dekodera importuje z ``plugins/deep_learning/hidden_plugin.py`` (jedno
źródło dla treningu i inferencji). Straty według równań (1)–(2) artykułu Zhu i in. (ECCV 2018):
``L_M + λ_I·L_I + λ_G·L_G`` dla kodera i dekodera oraz ``L_A`` dla dyskryminatora. Warstwy szumu:
kwantyzacja do uint8 z estymatorem straight-through stosowana zawsze, następnie dla każdego
minibatcha losowo Identity, JpegMask albo Crop. Hiperparametry z §3 artykułu: Adam 1e-3,
batch 12, 400 epok przy wielu warstwach szumu, λ_I = 0,7, λ_G = 0,001, Crop p = 0,035.

Na CUDA sieci liczą w mieszanej precyzji (autocast float16 z ``GradScaler``), co skraca krok
około 2,6 raza; kwantyzacja, warstwy szumu, straty i walidacja pozostają w float32, a inferencja
wtyczki działa w float32.

Po każdej epoce zapisywane są checkpoint wtyczki i pełny stan treningu (``<output>_state.pt``:
trzy sieci, optymalizatory, skalery i generatory losowe), więc przerwany trening (Ctrl+C)
kontynuuje opcja ``--resume`` od ostatniej ukończonej epoki.

Uruchomienie z korzenia repozytorium::

    python -m training.train_hidden --data workspace/datasets/coco9k
    python -m training.train_hidden --data workspace/datasets/coco9k --resume
"""

import argparse
import math
import os
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.nn import functional as F
from torch.utils.data import DataLoader, Dataset

from core.image_mgr import IMAGE_EXTENSIONS
from plugins.deep_learning.hidden_plugin import (
    CHECKPOINT_META,
    COLOR_CHANNELS,
    CONV_CHANNELS,
    MESSAGE_LENGTH,
    PIXEL_SCALE,
    TILE_SIZE,
    Decoder,
    Encoder,
    conv_bn_relu,
)

PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT: Path = PROJECT_ROOT / "plugins" / "deep_learning" / "checkpoints" / "hidden64.pt"
CHECKPOINT_VERSION: str = "1.0.0"
NOISE_LAYER_NAMES: list[str] = ["Identity", "Quantization", "JpegMask", "Crop"]
TRAINING_STATE_SUFFIX: str = "_state"

DEFAULT_EPOCHS: int = 400
DEFAULT_BATCH_SIZE: int = 12
DEFAULT_LEARNING_RATE: float = 1e-3
DEFAULT_VAL_COUNT: int = 1000
DEFAULT_SEED: int = 42
DEFAULT_WORKERS: int = 4
IMAGE_LOSS_WEIGHT: float = 0.7
ADVERSARIAL_LOSS_WEIGHT: float = 0.001
CROP_AREA_FRACTION: float = 0.035
DISCRIMINATOR_BLOCKS: int = 3
COVER_LABEL: float = 0.0
ENCODED_LABEL: float = 1.0
BIT_THRESHOLD: float = 0.5
PIXEL_MAX: float = 255.0
MIXED_PRECISION_DTYPE: torch.dtype = torch.float16

DCT_BLOCK: int = 8
JPEG_MASK_LUMA_SIDE: int = 5
JPEG_MASK_CHROMA_SIDE: int = 3
RGB_TO_YUV: list[list[float]] = [
    [0.299, 0.587, 0.114],
    [-0.168736, -0.331264, 0.5],
    [0.5, -0.418688, -0.081312],
]


class Discriminator(nn.Module):
    """Dyskryminator z dodatku A: trzy bloki Conv-BN-ReLU, średnia przestrzenna, jeden logit."""

    def __init__(self) -> None:
        """Buduje warstwy dyskryminatora."""
        super().__init__()
        self.features = nn.Sequential(
            conv_bn_relu(COLOR_CHANNELS, CONV_CHANNELS),
            *[conv_bn_relu(CONV_CHANNELS, CONV_CHANNELS) for _ in range(DISCRIMINATOR_BLOCKS - 1)],
            nn.AdaptiveAvgPool2d(1),
        )
        self.linear = nn.Linear(CONV_CHANNELS, 1)

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        """Logit prawdopodobieństwa, że obraz zawiera znak (``ENCODED_LABEL``)."""
        return self.linear(self.features(image).flatten(1))


class JpegMask(nn.Module):
    """Różniczkowalne przybliżenie JPEG z §3: zerowanie wysokich częstotliwości DCT 8x8 w YUV.

    Zachowuje 5 × 5 = 25 współczynników w Y i 3 × 3 = 9 w U, V. Przesunięcia barw YUV zmieniają
    wyłącznie składową DC, która nie jest maskowana, więc przekształcenie jest liniowe bez nich.
    """

    def __init__(self) -> None:
        """Wyznacza macierze barw, bazę DCT i maskę współczynników."""
        super().__init__()
        rgb_to_yuv = torch.tensor(RGB_TO_YUV)
        self.register_buffer("rgb_to_yuv", rgb_to_yuv)
        self.register_buffer("yuv_to_rgb", torch.linalg.inv(rgb_to_yuv))
        self.register_buffer("dct_basis", self._dct_matrix())
        self.register_buffer("coefficient_mask", self._coefficient_mask())

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        """Obraz RGB ``(B, 3, H, W)`` o bokach podzielnych przez 8 → obraz po masce DCT."""
        yuv = torch.einsum("ij,bjhw->bihw", self.rgb_to_yuv, image)
        blocks = self._to_blocks(yuv)
        coefficients = self.dct_basis @ blocks @ self.dct_basis.T
        restored = self.dct_basis.T @ (coefficients * self.coefficient_mask) @ self.dct_basis
        return torch.einsum("ij,bjhw->bihw", self.yuv_to_rgb, self._from_blocks(restored, image.shape))

    @staticmethod
    def _dct_matrix() -> torch.Tensor:
        # Ortonormalna DCT-II: C[k, n] = a_k · cos(π(2n + 1)k / 16), a_0 = sqrt(1/8), a_k = sqrt(2/8).
        index = torch.arange(DCT_BLOCK, dtype=torch.float32)
        basis = torch.cos(math.pi * (2 * index[None, :] + 1) * index[:, None] / (2 * DCT_BLOCK))
        scale = torch.full((DCT_BLOCK, 1), math.sqrt(2 / DCT_BLOCK))
        scale[0, 0] = math.sqrt(1 / DCT_BLOCK)
        return basis * scale

    @staticmethod
    def _coefficient_mask() -> torch.Tensor:
        mask = torch.zeros(COLOR_CHANNELS, 1, 1, DCT_BLOCK, DCT_BLOCK)
        mask[0, ..., :JPEG_MASK_LUMA_SIDE, :JPEG_MASK_LUMA_SIDE] = 1.0
        mask[1:, ..., :JPEG_MASK_CHROMA_SIDE, :JPEG_MASK_CHROMA_SIDE] = 1.0
        return mask

    @staticmethod
    def _to_blocks(image: torch.Tensor) -> torch.Tensor:
        batch, channels, height, width = image.shape
        grid = image.reshape(batch, channels, height // DCT_BLOCK, DCT_BLOCK, width // DCT_BLOCK, DCT_BLOCK)
        return grid.permute(0, 1, 2, 4, 3, 5)

    @staticmethod
    def _from_blocks(blocks: torch.Tensor, shape: torch.Size) -> torch.Tensor:
        return blocks.permute(0, 1, 2, 4, 3, 5).reshape(shape)


def quantize_ste(image: torch.Tensor) -> torch.Tensor:
    """Kwantyzacja do siatki uint8 z obcięciem; gradient przechodzi bez zmian (straight-through)."""
    pixels = torch.clamp(torch.round((image + 1.0) * PIXEL_SCALE), 0.0, PIXEL_MAX)
    return image + (pixels / PIXEL_SCALE - 1.0 - image).detach()


def crop_side(size: int) -> int:
    """Bok kwadratu Crop o polu ``CROP_AREA_FRACTION`` obrazu o boku ``size``."""
    return max(1, round(size * math.sqrt(CROP_AREA_FRACTION)))


def random_crop(image: torch.Tensor) -> torch.Tensor:
    """Warstwa Crop z §3: losowy kwadrat o polu p, przekazywany dekoderowi w zmniejszonym rozmiarze."""
    side = crop_side(image.shape[-1])
    top, left = (int(value) for value in torch.randint(0, image.shape[-1] - side + 1, (2,)))
    return image[..., top : top + side, left : left + side]


def center_crop(image: torch.Tensor) -> torch.Tensor:
    """Deterministyczny wariant Crop do walidacji."""
    side = crop_side(image.shape[-1])
    start = (image.shape[-1] - side) // 2
    return image[..., start : start + side, start : start + side]


@dataclass(frozen=True)
class TrainingConfig:
    """Parametry wywołania skryptu."""

    data: Path
    output: Path
    epochs: int
    batch_size: int
    learning_rate: float
    val_count: int
    seed: int
    device: torch.device
    workers: int
    resume: bool


class TileDataset(Dataset):
    """Wycinki 128x128 obrazów RGB znormalizowane do [−1, 1]: losowe (trening) lub środkowe (walidacja)."""

    def __init__(self, files: Sequence[Path], random_position: bool) -> None:
        """Zapamiętuje listę plików i tryb wyboru wycinka."""
        self.files = list(files)
        self.random_position = random_position

    def __len__(self) -> int:
        """Liczba obrazów."""
        return len(self.files)

    def __getitem__(self, index: int) -> torch.Tensor:
        """Wycinek ``(3, 128, 128)`` obrazu o numerze ``index``."""
        with Image.open(self.files[index]) as source:
            image = self._ensure_min_side(source.convert("RGB"))
        pixels = np.asarray(image, dtype=np.float32)
        top, left = self._crop_origin(pixels.shape[0], pixels.shape[1])
        tile = pixels[top : top + TILE_SIZE, left : left + TILE_SIZE]
        return torch.from_numpy(tile / PIXEL_SCALE - 1.0).permute(2, 0, 1)

    def _crop_origin(self, height: int, width: int) -> tuple[int, int]:
        if not self.random_position:
            return (height - TILE_SIZE) // 2, (width - TILE_SIZE) // 2
        return int(torch.randint(0, height - TILE_SIZE + 1, ())), int(torch.randint(0, width - TILE_SIZE + 1, ()))

    @staticmethod
    def _ensure_min_side(image: Image.Image) -> Image.Image:
        shorter = min(image.size)
        if shorter >= TILE_SIZE:
            return image
        scale = TILE_SIZE / shorter
        return image.resize((math.ceil(image.width * scale), math.ceil(image.height * scale)), Image.BICUBIC)


@dataclass
class Networks:
    """Koder, dekoder, dyskryminator, ich optymalizatory i skalery gradientu mieszanej precyzji."""

    encoder: Encoder
    decoder: Decoder
    discriminator: Discriminator
    jpeg_mask: JpegMask
    codec_optimizer: torch.optim.Optimizer
    discriminator_optimizer: torch.optim.Optimizer
    codec_scaler: torch.amp.GradScaler
    discriminator_scaler: torch.amp.GradScaler
    mixed_precision: bool

    def autocast(self) -> torch.autocast:
        """Kontekst float16 dla przejść sieci na CUDA; na CPU nieaktywny."""
        return torch.autocast(device_type="cuda", dtype=MIXED_PRECISION_DTYPE, enabled=self.mixed_precision)

    def trainable_modules(self) -> dict[str, nn.Module]:
        """Sieci z wagami uczonymi (zapisywane w stanie wznowienia)."""
        return {"encoder": self.encoder, "decoder": self.decoder, "discriminator": self.discriminator}

    def optimizers(self) -> dict[str, torch.optim.Optimizer]:
        """Optymalizatory kodera z dekoderem oraz dyskryminatora."""
        return {"codec": self.codec_optimizer, "discriminator": self.discriminator_optimizer}

    def scalers(self) -> dict[str, torch.amp.GradScaler]:
        """Skalery gradientu mieszanej precyzji odpowiadające optymalizatorom."""
        return {"codec": self.codec_scaler, "discriminator": self.discriminator_scaler}

    def train(self) -> None:
        """Tryb treningu (BatchNorm uczy statystyk)."""
        for module in (self.encoder, self.decoder, self.discriminator):
            module.train()

    def eval(self) -> None:
        """Tryb ewaluacji (BatchNorm używa zapamiętanych statystyk)."""
        for module in (self.encoder, self.decoder, self.discriminator):
            module.eval()


def build_networks(config: TrainingConfig) -> Networks:
    """Tworzy sieci na urządzeniu treningu i optymalizatory Adam z §3 artykułu."""
    encoder = Encoder().to(config.device)
    decoder = Decoder().to(config.device)
    discriminator = Discriminator().to(config.device)
    codec_parameters = [*encoder.parameters(), *decoder.parameters()]
    mixed_precision = config.device.type == "cuda"
    return Networks(
        encoder=encoder,
        decoder=decoder,
        discriminator=discriminator,
        jpeg_mask=JpegMask().to(config.device),
        codec_optimizer=torch.optim.Adam(codec_parameters, lr=config.learning_rate),
        discriminator_optimizer=torch.optim.Adam(discriminator.parameters(), lr=config.learning_rate),
        codec_scaler=torch.amp.GradScaler("cuda", enabled=mixed_precision),
        discriminator_scaler=torch.amp.GradScaler("cuda", enabled=mixed_precision),
        mixed_precision=mixed_precision,
    )


def noise_layers(networks: Networks, deterministic: bool) -> dict[str, Callable[[torch.Tensor], torch.Tensor]]:
    """Warstwy szumu stosowane po kwantyzacji; ``deterministic`` wybiera środkowy Crop."""
    return {
        "Identity": lambda image: image,
        "JpegMask": networks.jpeg_mask,
        "Crop": center_crop if deterministic else random_crop,
    }


def labels(batch_size: int, value: float, device: torch.device) -> torch.Tensor:
    """Wektor etykiet dyskryminatora ``(B, 1)``."""
    return torch.full((batch_size, 1), value, device=device)


def train_step(networks: Networks, cover: torch.Tensor, layers: dict[str, Callable]) -> dict[str, float]:
    """Jeden krok równań (2) i (1): najpierw dyskryminator, potem koder i dekoder."""
    batch_size = cover.shape[0]
    messages = torch.randint(0, 2, (batch_size, MESSAGE_LENGTH), device=cover.device).float()
    with networks.autocast():
        encoded = networks.encoder(cover, messages).float()
        cover_logits = networks.discriminator(cover).float()
        encoded_logits = networks.discriminator(encoded.detach()).float()

    discriminator_loss = F.binary_cross_entropy_with_logits(
        cover_logits, labels(batch_size, COVER_LABEL, cover.device)
    ) + F.binary_cross_entropy_with_logits(encoded_logits, labels(batch_size, ENCODED_LABEL, cover.device))
    networks.discriminator_optimizer.zero_grad(set_to_none=True)
    networks.discriminator_scaler.scale(discriminator_loss).backward()
    networks.discriminator_scaler.step(networks.discriminator_optimizer)
    networks.discriminator_scaler.update()

    layer = list(layers.values())[int(torch.randint(0, len(layers), ()))]
    noised = layer(quantize_ste(encoded))
    with networks.autocast():
        decoded = networks.decoder(noised).float()
        adversarial_logits = networks.discriminator(encoded).float()
    message_loss = F.mse_loss(decoded, messages)
    image_loss = F.mse_loss(encoded, cover)
    adversarial_loss = F.binary_cross_entropy_with_logits(
        adversarial_logits, labels(batch_size, COVER_LABEL, cover.device)
    )
    total = message_loss + IMAGE_LOSS_WEIGHT * image_loss + ADVERSARIAL_LOSS_WEIGHT * adversarial_loss
    networks.codec_optimizer.zero_grad(set_to_none=True)
    networks.codec_scaler.scale(total).backward()
    networks.codec_scaler.step(networks.codec_optimizer)
    networks.codec_scaler.update()
    return {
        "L_M": message_loss.item(),
        "L_I": image_loss.item(),
        "L_G": adversarial_loss.item(),
        "L_A": discriminator_loss.item(),
    }


def train_epoch(networks: Networks, loader: DataLoader, device: torch.device) -> dict[str, float]:
    """Średnie strat z jednej epoki."""
    networks.train()
    layers = noise_layers(networks, deterministic=False)
    totals: dict[str, float] = {}
    for cover in loader:
        for name, value in train_step(networks, cover.to(device, non_blocking=True), layers).items():
            totals[name] = totals.get(name, 0.0) + value
    return {name: value / len(loader) for name, value in totals.items()}


def psnr_per_image(cover: torch.Tensor, marked: torch.Tensor) -> torch.Tensor:
    """PSNR [dB] na skali [0, 255] dla każdego obrazu batcha."""
    mse = (((marked - cover) * PIXEL_SCALE) ** 2).flatten(1).mean(dim=1)
    return 10.0 * torch.log10(PIXEL_MAX**2 / torch.clamp(mse, min=1e-12))


@torch.no_grad()
def evaluate(networks: Networks, loader: DataLoader, device: torch.device, seed: int) -> dict[str, float]:
    """BER każdej warstwy szumu i PSNR po kwantyzacji na zbiorze walidacyjnym ze stałą wiadomością."""
    networks.eval()
    layers = noise_layers(networks, deterministic=True)
    generator = torch.Generator(device="cpu").manual_seed(seed)
    errors = {name: 0.0 for name in layers}
    psnr_sum, bits, images = 0.0, 0, 0
    for cover in loader:
        cover = cover.to(device)
        messages = torch.randint(0, 2, (cover.shape[0], MESSAGE_LENGTH), generator=generator).float().to(device)
        marked = quantize_ste(networks.encoder(cover, messages))
        psnr_sum += psnr_per_image(cover, marked).sum().item()
        for name, layer in layers.items():
            decoded = (networks.decoder(layer(marked)) > BIT_THRESHOLD).float()
            errors[name] += (decoded != messages).sum().item()
        bits += messages.numel()
        images += cover.shape[0]
    return {**{f"BER_{name}": count / bits for name, count in errors.items()}, "PSNR": psnr_sum / images}


def save_atomically(state: dict[str, Any], path: Path) -> None:
    """Zapis przez plik tymczasowy, aby przerwanie w trakcie zapisu nie uszkodziło pliku."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    torch.save(state, temporary)
    os.replace(temporary, path)


def save_checkpoint(networks: Networks, output: Path) -> None:
    """Zapis wag kodera i dekodera w formacie wczytywanym przez wtyczkę ``hidden``."""
    state = {
        "state_dict": {"encoder": networks.encoder.state_dict(), "decoder": networks.decoder.state_dict()},
        "meta": {**CHECKPOINT_META, "version": CHECKPOINT_VERSION, "noise_layers": NOISE_LAYER_NAMES},
    }
    save_atomically(state, output)


def training_state_path(output: Path) -> Path:
    """Plik stanu wznowienia obok checkpointu: ``hidden64.pt`` → ``hidden64_state.pt``."""
    return output.with_name(f"{output.stem}{TRAINING_STATE_SUFFIX}{output.suffix}")


def resume_signature(config: TrainingConfig) -> dict[str, Any]:
    """Parametry, które muszą być równe przy wznowieniu, aby kontynuować ten sam przebieg."""
    return {
        "data": config.data.resolve().as_posix(),
        "seed": config.seed,
        "batch_size": config.batch_size,
        "learning_rate": config.learning_rate,
        "val_count": config.val_count,
    }


def save_training_state(networks: Networks, epoch: int, config: TrainingConfig) -> None:
    """Pełny stan po epoce: trzy sieci, optymalizatory, skalery AMP i generatory losowe."""
    state = {
        "epoch": epoch,
        "signature": resume_signature(config),
        "modules": {name: module.state_dict() for name, module in networks.trainable_modules().items()},
        "optimizers": {name: optimizer.state_dict() for name, optimizer in networks.optimizers().items()},
        "scalers": {name: scaler.state_dict() for name, scaler in networks.scalers().items()},
        "rng_cpu": torch.get_rng_state(),
        "rng_cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else [],
    }
    save_atomically(state, training_state_path(config.output))


def restore_training_state(networks: Networks, config: TrainingConfig) -> int:
    """Wczytuje stan z ``training_state_path`` i zwraca numer ostatniej ukończonej epoki.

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
    for name, module in networks.trainable_modules().items():
        module.load_state_dict(state["modules"][name])
    for name, optimizer in networks.optimizers().items():
        optimizer.load_state_dict(state["optimizers"][name])
    for name, scaler in networks.scalers().items():
        scaler.load_state_dict(state["scalers"][name])
    torch.set_rng_state(state["rng_cpu"])
    if state["rng_cuda"] and torch.cuda.is_available():
        torch.cuda.set_rng_state_all(state["rng_cuda"])
    return int(state["epoch"])


def list_images(folder: Path) -> list[Path]:
    """Posortowane pliki obrazów z folderu; podkatalogi pomijane, także o nazwie z rozszerzeniem obrazu."""
    return sorted(path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS)


def split_files(files: list[Path], val_count: int, seed: int) -> tuple[list[Path], list[Path]]:
    """Deterministyczny podział: permutacja ``seed``, ostatnie ``val_count`` plików to walidacja."""
    if not 0 < val_count < len(files):
        raise ValueError(f"val_count={val_count} musi leżeć w (0, {len(files)}).")
    order = np.random.default_rng(seed).permutation(len(files))
    shuffled = [files[index] for index in order]
    return shuffled[:-val_count], shuffled[-val_count:]


def build_loaders(config: TrainingConfig) -> tuple[DataLoader, DataLoader]:
    """Loader treningowy (losowe wycinki, tasowanie) i walidacyjny (środkowe wycinki)."""
    train_files, val_files = split_files(list_images(config.data), config.val_count, config.seed)
    common = {
        "batch_size": config.batch_size,
        "num_workers": config.workers,
        "pin_memory": config.device.type == "cuda",
        "persistent_workers": config.workers > 0,
    }
    train_loader = DataLoader(TileDataset(train_files, random_position=True), shuffle=True, drop_last=True, **common)
    val_loader = DataLoader(TileDataset(val_files, random_position=False), shuffle=False, **common)
    return train_loader, val_loader


def format_metrics(metrics: dict[str, float]) -> str:
    """Wiersz ``nazwa=wartość`` z czterema cyframi znaczącymi."""
    return "  ".join(f"{name}={value:.4g}" for name, value in metrics.items())


def run(config: TrainingConfig) -> None:
    """Pętla epok: trening, walidacja, zapis checkpointu i stanu wznowienia po każdej epoce."""
    torch.manual_seed(config.seed)
    train_loader, val_loader = build_loaders(config)
    networks = build_networks(config)
    completed = restore_training_state(networks, config) if config.resume else 0
    print(
        f"Trening HiDDeN-64: {len(train_loader.dataset)} obrazów treningowych, {len(val_loader.dataset)} "
        f"walidacyjnych, urządzenie {config.device}, epoki {config.epochs}, batch {config.batch_size}"
        + (f", wznowienie po epoce {completed}" if config.resume else ""),
        flush=True,
    )
    for epoch in range(completed + 1, config.epochs + 1):
        started = time.perf_counter()
        losses = train_epoch(networks, train_loader, config.device)
        validation = evaluate(networks, val_loader, config.device, config.seed)
        save_checkpoint(networks, config.output)
        save_training_state(networks, epoch, config)
        elapsed = time.perf_counter() - started
        print(
            f"epoka {epoch}/{config.epochs}  {format_metrics(losses)}  {format_metrics(validation)}  czas={elapsed:.1f}s",
            flush=True,
        )
    print(f"Zapisano checkpoint: {config.output}", flush=True)


def parse_args(argv: Sequence[str] | None = None) -> TrainingConfig:
    """Argumenty wiersza poleceń z wartościami domyślnymi z §3 artykułu."""
    default_device = "cuda" if torch.cuda.is_available() else "cpu"
    parser = argparse.ArgumentParser(description="Minimalny trening HiDDeN-64.")
    parser.add_argument("--data", type=Path, required=True, help="Folder obrazów RGB, np. workspace/datasets/coco9k.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Plik checkpointu (.pt).")
    parser.add_argument("--epochs", type=int, default=DEFAULT_EPOCHS)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--lr", type=float, default=DEFAULT_LEARNING_RATE)
    parser.add_argument("--val-count", type=int, default=DEFAULT_VAL_COUNT, help="Liczba obrazów walidacyjnych.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--device", choices=["cpu", "cuda"], default=default_device)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="Procesy ładowania danych.")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Kontynuuj od ostatniej ukończonej epoki z pliku <output>_state.pt (te same --data, --seed, "
        "--batch-size, --lr, --val-count).",
    )
    args = parser.parse_args(argv)
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("--device cuda wymaga torch z obsługą CUDA.")
    return TrainingConfig(
        data=args.data,
        output=args.output,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.lr,
        val_count=args.val_count,
        seed=args.seed,
        device=torch.device(args.device),
        workers=args.workers,
        resume=args.resume,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Punkt wejścia skryptu."""
    run(parse_args(argv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
