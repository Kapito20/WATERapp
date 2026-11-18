"""Abstrakcyjny kontrakt wtyczki znakowania wodnego WMBench-ET.

Każda wtyczka w ``plugins/`` definiuje klasę ``WatermarkPlugin`` dziedziczącą
po ``BasePlugin`` oraz słownik ``PLUGIN_CONFIG`` na poziomie modułu
(``plugin.md`` §1). Typy i kształty danych: ``projekt.md`` §2.
"""

from abc import ABC, abstractmethod

import numpy as np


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
