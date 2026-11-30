# WATERapp SDK

Minimalny zestaw do tworzenia i weryfikacji wtyczek znakowania wodnego obrazów bez GUI. Wtyczka zaliczająca `test_plugin.py` w tym zestawie jest przyjmowana przez aplikację WMBench bez zmian (zakładka Menu → „Załaduj swój algorytm” albo `python -m cli.cli_app import --plugin <plik>`).

## Instalacja

Wymagany jest Python 3.12. Polecenia uruchamiaj z katalogu głównego zestawu.

```bash
python3.12 -m venv .venv              # Windows: py -3.12 -m venv .venv
source .venv/bin/activate             # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Pakiet `torch` jest potrzebny tylko wtyczce wzorcowej HiDDeN i wtyczkom DL. Jeśli konsola Windows zgłasza `UnicodeEncodeError`, ustaw `PYTHONUTF8=1`.

## Zawartość

```text
WATERapp_SDK/
├── plugins/
│   ├── base_plugin.py         kontrakt BasePlugin: embed(), extract(), effective_capacity_bits(), pomocniki walidacji
│   ├── plugin_template.py     szablon: działająca wtyczka QIM średniej bloku 8x8 do skopiowania
│   ├── classic/               wtyczki wzorcowe: lsb, dct, dwt, dwt_dct, dwt_svd
│   └── deep_learning/         wtyczka wzorcowa hidden (HiDDeN) z wagami w checkpoints/
├── core/                      moduły silnika używane przez testy: obraz 512x512, ładunek, ataki klasyczne, metryki, potok
├── src/                       example.png (obraz nośny kalibracji) i logo.png (logo ładunku)
├── docs/                      opisy 10 algorytmów (spis: docs/README.md): teoria, pseudokod, decyzje projektowe, ocena
├── workspace/                 katalog roboczy testów (plugins/, logs/)
├── test.py                    szybka kontrola kontraktu i kalibracja siły
└── test_plugin.py             pełna weryfikacja wtyczki (bramka wczytania do WMBench)
```

## Kontrakt wtyczki

Plik `<klucz>_plugin.py` (klucz: małe litery ASCII, cyfry i `_`) definiuje na poziomie modułu słownik `PLUGIN_CONFIG` i klasę `WatermarkPlugin(BasePlugin)`:

```python
class WatermarkPlugin(BasePlugin):
    def __init__(self, delta: float = 15.0, seed: int = 42) -> None: ...
    def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray: ...
    def extract(self, watermarked_image: np.ndarray, expected_length: int = 1024,
                reference_image: np.ndarray | None = None) -> np.ndarray: ...
```

* **Dane:** obraz `uint8` o kształcie `(512, 512)` (kanał Y, `supported_colorspaces: ["Grayscale"]`) albo `(512, 512, 3)` (`["RGB"]`); ładunek to wektor `uint8` bitów `{0, 1}`. Silnik sprowadza każdy obraz do 512x512, a wtyczce w skali szarości przekazuje kanał Y i po osadzeniu scala Y' z kanałami Cb i Cr.
* **Profile ładunku:** `Profile_A` – 1024 bity (logo 32x32), `Profile_B` – 4096 bitów (logo 64x64).
* **`PLUGIN_CONFIG`** – wymagane klucze: `name`, `summary`, `source` (`title`, `authors`, `year`, `venue`, `identifier`), `domain` (`Spatial`, `DCT`, `DWT`, `DWT-DCT`, `DWT-SVD`, `DL`), `supported_colorspaces`, `supported_profiles`, `max_capacity_bits`, `is_blind`, `requires_gpu`, `params`. Każdy wpis `params` podaje `default`, `type`, granice `min`/`max` (`int`, `float`) albo `choices` (`str`), `tunable` i `description`, a co najmniej jeden parametr ma `tunable: True`; hiperparametry trafiają do `__init__()` jako jawne argumenty nazwane, a wartości spoza granic kończą się `ValueError`.
* **`embed()`** osadza pierwsze `effective_capacity_bits()` bitów i kończy się `np.clip(np.round(img), 0, 255).astype(np.uint8)`.
* **`extract()`** zwraca `expected_length` bitów; bity ponad pojemność są zerami. Wtyczka nieślepa (`is_blind: False`) dostaje oryginalny nośnik w `reference_image`; danych pomocniczych wyprowadzonych z ładunku przechowywać nie wolno.
* **Zero I/O:** wtyczka działa wyłącznie w pamięci – bez operacji na plikach, `print`, `eval`/`exec` i bibliotek GUI. Dozwolone importy: `numpy`, `cv2`, `pywt`, `scipy`, `skimage`, `torch`, `torchvision`, `plugins.base_plugin` oraz moduły biblioteki standardowej bez I/O (`abc`, `collections`, `dataclasses`, `enum`, `functools`, `itertools`, `math`, `numbers`, `typing`). Losowość wyłącznie z `np.random.default_rng(seed)`.

## Opisy algorytmów

Katalog `docs/` pokazuje, jak artykuły naukowe przeniesiono na wtyczki. Pliki 01–06 opisują wtyczki wzorcowe z tego zestawu, a 07, 08 i 10 wtyczki użytkownika, których kod jest w wydaniu WMBench (`workspace/plugins/`): odporną DCT-STDM przyjętą bez zmian, widoczną COCOA przyjętą z ostrzeżeniami kalibracji i nieślepą nBLIND-DWT-SVD. Plik 09 opisuje DWT-Haar-SVD, odrzuconą przez `test_plugin.py` z powodu danych pomocniczych wyprowadzonych z ładunku (kodu nie ma w wydaniu).

## Przebieg pracy

1. Skopiuj szablon: `plugins/plugin_template.py` → `moj_algorytm_plugin.py`; zastąp docstring (źródło, mapowanie kroków artykułu na metody, ograniczenia, odstępstwa), `PLUGIN_CONFIG` i metody kroków.
2. Sprawdź kontrakt i BER bez ataku dla obu profili:

   ```bash
   python test.py --plugin moj_algorytm_plugin.py --profile A
   python test.py --plugin moj_algorytm_plugin.py --profile B
   ```

3. Skalibruj siłę na profilu A do PSNR 40 ± 1 dB i SSIM ≥ 0,95 (wtyczki w domenie `Spatial` są z tego zwolnione), np. zmieniając wartość domyślną parametru siły:

   ```bash
   python test.py --plugin moj_algorytm_plugin.py --psnr-range 39 41 --param delta=15
   ```

4. Uruchom pełną weryfikację – tę samą, którą WMBench wykonuje przy wczytaniu pliku:

   ```bash
   python test_plugin.py --plugin moj_algorytm_plugin.py
   ```

   Kolejne grupy kontroli: plik (nazwa, składnia), skan statyczny (importy, Zero I/O), import i rejestr (`PLUGIN_CONFIG`, klasa, konflikty klucza i nazwy), kontrakt (profile, pojemność, ekstrakcja z obrazu nieznakowanego, odrzucanie błędnych parametrów) oraz silnik (pełny potok z 8 atakami klasycznymi w tymczasowym katalogu roboczym). Kod wyjścia 0 oznacza przyjęcie; `--json` wypisuje raport jako jedną linię JSON.

5. Przenieś plik do WMBench: zakładka Menu → „Załaduj swój algorytm” albo `python -m cli.cli_app import --plugin moj_algorytm_plugin.py`.

Wtyczki wzorcowe weryfikuje się tak samo, np. `python test_plugin.py --plugin plugins/classic/dwt_svd_plugin.py`. HiDDeN przy domyślnym `strength=1.0` ma BER bez ataku ok. 0,04, więc `test.py` zalicza go z progiem `--max-ber 0.05` albo przy `--param strength=2.0`.

## Licencja

MIT (`LICENSE`). Wagi Meta HiDDeN (`hidden_replicate.pth`) są objęte licencją CC-BY-NC 4.0.
