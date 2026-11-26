# Wytyczne Implementacji Algorytmu Znakowania Wodnego (Plugin Specification)

Niniejszy dokument stanowi ścisłą specyfikację inżynierską (przepis wykonawczy) służącą do przekształcenia pseudokodu lub opisu matematycznego z artykułu naukowego w działający moduł języka Python (`.py`), w pełni kompatybilny z architekturą benchmarku **WMBench-ET**.

Ten plik jest jedynym źródłem dwóch elementów: specyfikacji typów i kształtów danych metod wtyczki (§2) oraz struktury pliku wtyczki (§3); kod szablonu to plik `plugins/plugin_template.py` opisany w §4. Kontrakt plug and play (sygnatury, `PLUGIN_CONFIG`, `params`, `reference_image`), wymagania metodologiczne i reguły rodzin algorytmów opisuje `plugin.md`. Oba dokumenty obowiązują łącznie.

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
* **Wejście `watermarked_image` (`np.ndarray`):** Macierz `np.uint8` o kształcie `(512, 512)` lub `(512, 512, 3)` (potencjalnie zdegradowana przez potok ataków albo całkowicie nieznakowana w planie analizy FPR, `03_TOOLS_AND_ENV.md` §3.1).
* **Wejście `expected_length` (`int`, opcjonalnie domyślnie `1024`):** Oczekiwana liczba bitów ładunku do wyodrębnienia, równa długości $N$ profilu; wartość ujemna (`expected_length < 0`) musi zgłaszać `ValueError`.
* **Wejście `reference_image` (`np.ndarray | None`, domyślnie `None`):** Macierz `np.uint8` o kształcie identycznym z `watermarked_image` albo `None`. Kiedy i co silnik przekazuje (w tym sąsiedni nośnik w planie FPR dla wtyczek nieślepych): `plugin.md` §1.4 i §3.
* **Wyjście `extracted_bits` (`np.ndarray`):** Jednowymiarowy wektor `np.uint8` o kształcie `(expected_length,)`, zawierający wyłącznie wartości `0` i `1` (zwracany bezpiecznie bez wyjątków i `NaN` także dla obrazu bez znaku lub po silnym ataku).

---

## 3. Obowiązkowa Struktura Pliku `.py`

Każdy plik algorytmu musi składać się z **3 sekcji** ułożonych w ścisłej kolejności:

### Sekcja A: Nagłówek Modułu (Docstring na samym początku pliku)
Plik musi rozpoczynać się od docstringu opisującego pochodzenie algorytmu, transformatę, parametry oraz mapowanie pseudokodu z artykułu na funkcje w kodzie. Pola „Domena” (wartość `domain` z `plugin.md` §1.3) i „Typ ekstrakcji” (wyłącznie `ślepa` / `Blind` albo `nieślepa` / `Non-Blind`, zgodnie z `is_blind`; zakaz terminu `Semi-Blind`, gdy ekstrakcja wymaga `reference_image`); wymagane pozycje docstringu (mapowanie równań, „Odstępstwa od artykułu”): `plugin.md` §2 krok 7.

### Sekcja B: Słownik Metadanych (`PLUGIN_CONFIG`)
Deklaracja na poziomie modułu. Schemat i reguły pól: `plugin.md` §1.3.

### Sekcja C: Klasa `WatermarkPlugin` i funkcje obowiązkowe
Klasa dziedziczy po `BasePlugin`, implementuje `__init__()`, `embed()` i `extract()` o sygnaturach z `plugin.md` §1.2 (oraz nadpisuje `effective_capacity_bits()`, jeśli pojemność zależy od `params`), korzysta z chronionych pomocników walidacji `BasePlugin` (`_validate_image`, `_validate_payload`, `_require_in_range`, `_require_choice`) z granicami z jednego źródła (`PLUGIN_CONFIG["params"]` lub stałe modułu) oraz zawiera:
1. Metody pomocnicze (`_nazwa_kroku`) – rozbicie pseudokodu z artykułu na czytelne podfunkcje (np. podział na bloki $8 \times 8$, transformata prosta, eliminacja warunków niejednoznacznych, kwantyzacja, transformata odwrotna).

---

## 4. Szablon Wzorcowy Pliku Algorytmu (`plugins/plugin_template.py`)

Jedynym źródłem kodu szablonu jest plik `plugins/plugin_template.py`: działający przykład (QIM średniej bloku 8x8 kanału Y; B. Chen, G. W. Wornell, 2001), który przechodzi `test_plugin.py` (test w `tests/test_core.py`). Nazwa pliku nie pasuje do wzorca `*_plugin.py`, więc silnik go nie wykrywa; nowy algorytm powstaje z kopii `<klucz>_plugin.py`, gdzie klucz identyfikuje algorytm bez nazwiska autora i roku (`plugin.md` §1.1, §7). Szablon pokazuje:
* sekcję A z polami „Algorytm”, „Źródło naukowe”, „Domena” (wartość `domain` z `plugin.md` §1.3), „Typ ekstrakcji” (ślepa albo nieślepa – `is_blind`), mapowaniem kroków na metody, pojemnością, kalibracją i „Odstępstwami od artykułu”;
* sekcję B: `PLUGIN_CONFIG` z kompletem kluczy z `plugin.md` §1.3, parametrem sterowalnym (`delta`, symbol `Δ`) i stałym kluczem (`seed`);
* sekcję C: `__init__()` z walidacją zakresów i skończoności liczb (`ValueError` przez pomocniki `BasePlugin` na granicach z jednego źródła) i kolejnością bloków wyliczoną raz z `seed`; `embed()` i `extract()` z walidacją obrazu i ładunku, osadzeniem pierwszych `effective_capacity_bits()` bitów (domyślnie `max_capacity_bits`), dopełnieniem zerami w `extract()` i końcowym `clip/round/uint8`; metody kroków `_nazwa_kroku` oraz jawną kompensację obcinania (`plugin.md` §3);
* kalibrację parametru siły do PSNR 40 ± 1 dB dla profilu A z wartościami odrzuconymi w docstringu (`plugin.md` §5).

Wtyczka `"RGB"` waliduje kształt `(512, 512, 3)`, a wtyczka z `is_blind=False` zgłasza w `extract()` `ValueError` dla `reference_image=None` (`plugin.md` §1.4).
