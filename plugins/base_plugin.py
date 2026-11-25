"""Abstrakcyjny kontrakt wtyczki znakowania wodnego WMBench-ET.

Każda wtyczka w ``plugins/`` definiuje klasę ``WatermarkPlugin`` dziedziczącą
po ``BasePlugin`` oraz słownik ``PLUGIN_CONFIG`` na poziomie modułu
(``plugin.md`` §1). Typy i kształty danych: ``projekt.md`` §2.
"""

import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any

import numpy as np

PLUGIN_CONFIG_NAME: str = "PLUGIN_CONFIG"
CAPACITY_CONFIG_KEY: str = "max_capacity_bits"


class BasePlugin(ABC):
    """Wspólny interfejs osadzania i ekstrakcji znaku wodnego w pamięci RAM."""

    @abstractmethod
    def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray:
        """Osadza wektor bitów w obrazie nośnym bez modyfikacji wejścia w miejscu.

        Args:
            image: Obraz nośny ``uint8`` o kształcie ``(512, 512)`` (kanał Y)
                lub ``(512, 512, 3)`` (RGB).
            payload_bits: Wektor ``uint8`` o kształcie ``(N,)`` z wartościami ``{0, 1}``.

        Returns:
            Obraz ``uint8`` o kształcie identycznym z ``image``, zakończony
            ``np.clip(np.round(img), 0, 255).astype(np.uint8)``.
        """

    @abstractmethod
    def extract(
        self,
        watermarked_image: np.ndarray,
        expected_length: int = 1024,
        reference_image: np.ndarray | None = None,
    ) -> np.ndarray:
        """Wyodrębnia wektor bitów znaku wodnego z obrazu.

        Args:
            watermarked_image: Obraz ``uint8`` o kształcie ``(512, 512)`` lub
                ``(512, 512, 3)``, potencjalnie zdegradowany atakami.
            expected_length: Liczba bitów do wyodrębnienia (długość profilu ładunku).
            reference_image: Oryginalny nośnik w przestrzeni wtyczki, przekazywany
                wyłącznie wtyczkom z ``is_blind=False``; wtyczka nieślepa zgłasza
                ``ValueError`` przy ``None``, wtyczka ślepa go ignoruje.

        Returns:
            Wektor ``uint8`` o kształcie ``(expected_length,)`` z wartościami ``{0, 1}``.
        """

    def effective_capacity_bits(self) -> int:
        """Rzeczywista pojemność w bitach przy bieżących parametrach instancji (``plugin.md`` §1.2).

        Domyślnie ``PLUGIN_CONFIG["max_capacity_bits"]`` modułu wtyczki; wtyczka, której
        pojemność zależy od ``params`` (np. ``level``, ``step``, ``num_sets``), nadpisuje tę metodę.
        """
        return int(_plugin_config(type(self))[CAPACITY_CONFIG_KEY])


def _plugin_config(plugin_class: type[BasePlugin]) -> Mapping[str, Any]:
    module = sys.modules.get(plugin_class.__module__)
    config = getattr(module, PLUGIN_CONFIG_NAME, None)
    if config is None:
        # Moduł wczytany z pliku bez rejestracji w sys.modules (test.py dla wtyczki spoza projektu):
        # jego przestrzeń nazw to globals metody embed() zdefiniowanej w klasie wtyczki.
        config = plugin_class.embed.__globals__.get(PLUGIN_CONFIG_NAME)
    if not isinstance(config, Mapping):
        raise TypeError(f"Moduł {plugin_class.__module__} nie definiuje słownika {PLUGIN_CONFIG_NAME}.")
    return config
