# Wytyczne Implementacji Algorytmu Znakowania Wodnego (Plugin Specification)

Niniejszy dokument stanowi ścisłą specyfikację inżynierską (przepis wykonawczy) służącą do przekształcenia pseudokodu lub opisu matematycznego z artykułu naukowego w działający moduł języka Python (`.py`), w pełni kompatybilny z architekturą benchmarku **WMBench-ET**.

Ten plik jest jedynym źródłem dwóch elementów: specyfikacji typów i kształtów danych metod wtyczki (§2) oraz szablonu kodu pliku wtyczki (§3–§4). Kontrakt plug and play (sygnatury, `PLUGIN_CONFIG`, `params`, `reference_image`), wymagania metodologiczne i reguły rodzin algorytmów opisuje `plugin.md`. Oba dokumenty obowiązują łącznie.

---

## 1. Wymagania Metodologiczne (Rzetelność Benchmarku)

Izolacja stanu między `embed()` a `extract()`, determinizm, obsługa nadmiaru i niedoboru pojemności oraz zakaz operacji dyskowych: `plugin.md` §3 i §6.

---

## 2. Specyfikacja Danych Wejściowych i Wyjściowych

Główny silnik aplikacji (`ImageManager` oraz `PayloadManager`) odpowiada za wstępne przygotowanie danych przed wywołaniem wtyczki oraz za scalenie kanałów po jej zakończeniu.

### Dane wejściowe metody `embed(image, payload_bits)`
* **`image` (`np.ndarray`):**
  * Typ danych: `np.uint8` (zakres wartości `[0, 255]`).
  * Rozmiar: Sztywno `512 x 512` pikseli (`(512, 512)` dla skali szarości / kanału $Y$, `(512, 512, 3)` dla RGB).
* **`payload_bits` (`np.ndarray`):**
  * Typ danych: `np.uint8`.
  * Kształt: `(N,)` – jednowymiarowy wektor bitów przyjmujący wyłącznie wartości `0` lub `1`.
  * Długość $N$ wynika z profilu ładunku: `01_PROJECT_ASSUMPTIONS.md` §3.

### Format wyjściowy metody `embed(image, payload_bits) -> watermarked_image`
* **`watermarked_image` (`np.ndarray`):**
  * Typ danych: `np.uint8` (wszelkie operacje zmiennoprzecinkowe typu DCT/IDCT lub inferencja tensorowa muszą zostać na końcu przycięte funkcją `np.clip(img, 0, 255)`, zaokrąglone `np.round()` i zrzutowane na `np.uint8`).
  * Kształt: Identyczny z wejściową macierzą `image` (`(512, 512)` lub `(512, 512, 3)`).

### Dane wejściowe i wyjściowe metody `extract(watermarked_image, expected_length, reference_image) -> extracted_bits`
* **Wejście `watermarked_image` (`np.ndarray`):** Macierz `np.uint8` o kształcie `(512, 512)` lub `(512, 512, 3)` (potencjalnie zdegradowana przez potok ataków).
* **Wejście `expected_length` (`int`, opcjonalnie domyślnie `1024`):** Oczekiwana liczba bitów ładunku do wyodrębnienia, równa długości $N$ profilu.
* **Wejście `reference_image` (`np.ndarray | None`, domyślnie `None`):** Macierz `np.uint8` o kształcie identycznym z `watermarked_image` albo `None`. Kiedy i co silnik przekazuje: `plugin.md` §1.4.
* **Wyjście `extracted_bits` (`np.ndarray`):** Jednowymiarowy wektor `np.uint8` o kształcie `(expected_length,)`, zawierający wyłącznie wartości `0` i `1`.

---

## 3. Obowiązkowa Struktura Pliku `.py`

Każdy plik algorytmu musi składać się z **4 sekcji** ułożonych w ścisłej kolejności:

### Sekcja A: Nagłówek Modułu (Docstring na samym początku pliku)
Plik musi rozpoczynać się od docstringu opisującego pochodzenie algorytmu, transformatę, parametry oraz mapowanie pseudokodu z artykułu na funkcje w kodzie. Wymagane pozycje docstringu (mapowanie równań, „Odstępstwa od artykułu”): `plugin.md` §2 krok 7.

### Sekcja B: Słownik Metadanych (`PLUGIN_CONFIG`)
Deklaracja na poziomie modułu. Schemat i reguły pól: `plugin.md` §1.3.

### Sekcja C: Klasa `WatermarkPlugin` i funkcje obowiązkowe
Klasa implementuje `__init__()`, `embed()` i `extract()` o sygnaturach z `plugin.md` §1.2 oraz:
1. Metody pomocnicze (`_nazwa_kroku`) – rozbicie pseudokodu z artykułu na czytelne podfunkcje (np. podział na bloki $8 \times 8$, transformata prosta, eliminacja warunków niejednoznacznych, kwantyzacja, transformata odwrotna).

---

## 4. Szablon Wzorcowy Pliku Algorytmu (`template_plugin.py`)

Poniższy szablon stanowi bezpośrednią bazę konstrukcyjną dla każdego nowego algorytmu:

```python
"""
Algorytm: [Nazwa algorytmu / akronim, np. Chang-DCT-2007]
Źródło naukowe: [Autorzy, "Tytuł artykułu", Czasopismo/Konferencja, Rok, DOI]
Domena: [Spatial / DCT / DWT / DFT / SVD / Deep Learning]
Typ ekstrakcji: [Blind / Semi-Blind]

Opis działania i mapowanie pseudokodu:
- Krok 1 (Pre-processing): Podział obrazu 512x512 na niepokrywające się bloki (np. 8x8) i transformacja.
- Krok 2 (Embedding): Modyfikacja wybranych współczynników zgodnie z równaniami z artykułu.
- Krok 3 (Post-processing): Transformacja odwrotna, obcięcie do zakresu [0, 255] i rzutowanie na uint8.
- Krok 4 (Extraction): Odtworzenie przestrzeni transformaty i odczyt bitów na podstawie reguł decyzyjnych.

Ograniczenia i pojemność:
- Maksymalna pojemność teoretyczna dla 512x512: [np. 36 864 bitów]
- Hiperparametry domyślne: [np. L=9, modyfikowana tablica kwantyzacji, seed=42]
"""

from typing import Any
import numpy as np
import cv2

from plugins.base_plugin import BasePlugin

# =====================================================================
# 1. METADANE WTYCZKI (Wymagane przez silnik WMBench-ET)
# =====================================================================
PLUGIN_CONFIG: dict[str, Any] = {
    "name": "Template_Algorithm_Name",
    "version": "1.0.0",
    "author_reference": "Author et al. (Year)",
    "domain": "DCT",                           # Spatial | DCT | DWT | DWT-DCT | DWT-SVD | DL
    "supported_colorspaces": ["Grayscale"],    # ["Grayscale"] (kanał Y z YCbCr) lub ["RGB"]
    "supported_profiles": ["Profile_A", "Profile_B"],
    "max_capacity_bits": 36864,
    "is_blind": True,
    "requires_gpu": False,
    "params": {
        "seed": {"default": 42, "type": "int", "min": 0, "max": 2**31 - 1, "tunable": False,
                 "description": "Ziarno lokalnego generatora losowego."},
    },
}


# =====================================================================
# 2. GŁÓWNA KLASA ALGORYTMU
# =====================================================================
class WatermarkPlugin(BasePlugin):
    """Implementacja algorytmu znakowania wodnego zgodna z kontraktem WMBench-ET."""

    def __init__(self, seed: int = 42) -> None:
        """
        Inicjalizacja parametrów algorytmu, tablic stałych lub wag modelu (.pt).
        Argumenty odpowiadają kluczom PLUGIN_CONFIG["params"] i mają identyczne wartości domyślne.
        Wszystkie operacje kosztowne pamięciowo muszą znaleźć się tutaj.
        """
        self.seed = seed
        self.default_expected_length = 1024
        self._init_constants()

    def _init_constants(self) -> None:
        """Inicjalizacja tablic kwantyzacji, masek częstotliwości lub wag sieci."""
        pass

    def _validate_image(self, image: np.ndarray) -> None:
        """Wewnętrzna weryfikacja zgodności wymiarów i typu obrazu wejściowego."""
        if not isinstance(image, np.ndarray):
            raise TypeError("Obraz wejściowy musi być obiektem numpy.ndarray.")
        if image.dtype != np.uint8:
            raise ValueError(f"Wymagany typ obrazu to uint8, otrzymano: {image.dtype}.")
        if "Grayscale" in PLUGIN_CONFIG["supported_colorspaces"] and image.shape != (512, 512):
            raise ValueError(f"Oczekiwano kształtu (512, 512), otrzymano: {image.shape}.")

    def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray:
        """
        Osadza jednowymiarowy wektor bitów w obrazie nośnym.

        Args:
            image: Macierz obrazu nośnego (512, 512) lub (512, 512, 3), dtype=uint8.
            payload_bits: Wektor bitów (N,) o wartościach {0, 1}, dtype=uint8.

        Returns:
            Macierz obrazu ze znakiem wodnym o tym samym kształcie i dtype=uint8.
        """
        self._validate_image(image)
        bits = np.asarray(payload_bits, dtype=np.uint8).flatten()
        rng = np.random.default_rng(self.seed)

        work_img = image.astype(np.float64)

        # --- MIEJSCE NA IMPLEMENTACJĘ PSEUDOKODU OSADZANIA ---
        # Przykład pomocniczy (do zastąpienia logiką z artykułu):
        flat_img = work_img.flatten()
        limit = min(len(bits), len(flat_img))
        flat_img[:limit] = (flat_img[:limit].astype(np.uint8) & 0xFE) | bits[:limit]
        watermarked = flat_img.reshape(image.shape)
        # -----------------------------------------------------

        return np.clip(np.round(watermarked), 0, 255).astype(np.uint8)

    def extract(
        self,
        watermarked_image: np.ndarray,
        expected_length: int = 1024,
        reference_image: np.ndarray | None = None,
    ) -> np.ndarray:
        """
        Wyodrębnia wektor bitów znaku wodnego z obrazu.

        Args:
            watermarked_image: Macierz obrazu ze znakiem wodnym, dtype=uint8.
            expected_length: Liczba bitów do wyodrębnienia (1024 / 4096 dla Profili A / B; 32768 dla Profilu C z Dodatku D1).
            reference_image: Oryginalny nośnik dla wtyczek z is_blind=False; wtyczki ślepe go ignorują.

        Returns:
            Jednowymiarowy wektor wyodrębnionych bitów (expected_length,), dtype=uint8.
        """
        self._validate_image(watermarked_image)
        work_img = watermarked_image.astype(np.float64)

        extracted = np.zeros(expected_length, dtype=np.uint8)

        # --- MIEJSCE NA IMPLEMENTACJĘ PSEUDOKODU EKSTRAKCJI ---
        # Przykład pomocniczy (do zastąpienia logiką z artykułu):
        flat_img = work_img.flatten().astype(np.uint8)
        limit = min(expected_length, len(flat_img))
        extracted[:limit] = flat_img[:limit] & 1
        # ------------------------------------------------------

        return (extracted > 0).astype(np.uint8)