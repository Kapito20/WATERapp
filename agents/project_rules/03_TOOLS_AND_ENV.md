# Stos Technologiczny i Środowisko

## 1. Środowisko Wykonawcze
- **Język:** Python 3.12
- **Izolacja:** Lokalne środowisko `.venv` zarządzane przez `requirements.txt` (bez Dockera). Plik `requirements.txt` w korzeniu repozytorium jest jedynym źródłem listy i wersji zależności.
- **Inicjalizacja:**
  ```bash
  python3.12 -m venv .venv
  # Aktywacja (Linux/macOS): source .venv/bin/activate
  # Aktywacja (Windows): .venv\Scripts\activate
  pip install --upgrade pip
  pip install -r requirements.txt
  ```

## 2. Biblioteki Warstw CLI i GUI oraz Raportu PDF
Role warstw opisuje `02_ARCHITECTURE.md` §1.
- **CLI:** `Typer` + `Rich`.
- **GUI:** `Streamlit` + `Pandas` + `Plotly`. Okna Eksploratora Windows (wczytanie, „Zapisz jako”, wybór folderu): `tkinter.filedialog` z biblioteki standardowej Pythona (instalator python.org dla Windows zawiera `tkinter` domyślnie; poza `requirements.txt`). Zasady użycia: `gui.md` §6.
- **Raport PDF (`core/report_mgr.py`):** `matplotlib` bez `pyplot` (`matplotlib.figure.Figure`, `matplotlib.backends.backend_pdf.PdfPages`), wbudowana czcionka DejaVu Sans z polskimi znakami. Bez eksportu wykresów Plotly do obrazów (`kaleido` wymaga przeglądarki Chrome). Zawartość raportu: `02_ARCHITECTURE.md` §3.

Aplikacja nie używa serwera HTTP ani bazy danych; serwer Streamlit nasłuchuje wyłącznie na `localhost` (`gui.md` §2).

## 3. Biblioteki Algorytmiczne i Metryki
- **Przetwarzanie obrazów i DCT:** `OpenCV` (`cv2.dct`, `cv2.idct`, konwersje `cv2.COLOR_RGB2YCrCb` i `cv2.COLOR_YCrCb2RGB`), `Pillow`, `SciPy` (`scipy.fft`) oraz `NumPy`.
- **Transformata falkowa (DWT):** `PyWavelets` (`pywt.dwt2`, `pywt.idwt2`, `pywt.wavedec2`).
- **SVD:** `np.linalg.svd`.
- **Deep Learning (tylko Dodatki D3 i D4):** `PyTorch` (`torch`, `torchvision`). Zakres bazowy nie importuje `torch`.

### 3.1. Definicje metryk
Oznaczenia: `I` – obraz nośny z `0_cover/`, `I_w` – obraz ze znakiem (RGB, `uint8`), `I_a` – obraz po ataku z `2_attacked/` (dla kaskady obraz końcowy), `w`, `w'` – bity oryginalne i wyodrębnione, `w, w' ∈ {0, 1}`, `K = capacity_bits`.

| Metryka | Definicja | Implementacja |
|---|---|---|
| PSNR | `10·log10(255² / MSE(I, I_w))` na RGB | `skimage.metrics.peak_signal_noise_ratio(..., data_range=255)` |
| SSIM | SSIM na RGB, kanały uśrednione | `skimage.metrics.structural_similarity(..., channel_axis=2, data_range=255)` |
| PSNR po ataku (`attack_psnr`) | `10·log10(255² / MSE(I_w, I_a))` na RGB; puste dla `none` | ta sama funkcja co PSNR (`metrics.psnr`) |
| SSIM po ataku (`attack_ssim`) | SSIM pary `I_w`, `I_a` na RGB; puste dla `none` | ta sama funkcja co SSIM (`metrics.ssim`) |
| BER | `(1/K) · Σ [w_i ≠ w'_i]` | `numpy` |
| NCC | `Σ w_i·w'_i / sqrt(Σ w_i² · Σ w'_i²)`, bity `{0,1}`; gdy mianownik = 0, NCC = 0 | `numpy` |

- NCC w postaci na bitach `{0,1}` to wariant stosowany w pracach o znakowaniu logo binarnym, co pozwala porównać wyniki z literaturą. Dla kodowania `{−1,+1}` ta sama formuła daje `1 − 2·BER` i nie wnosi informacji ponad BER.
- NCC zależy od udziału jedynek w ładunku; w trybie `random` losowa ekstrakcja daje NCC ≈ 0,5.
- BER porównuje się między metodami wyłącznie przy tym samym profilu i trybie ładunku; redundancja metody jest częścią `params`.
- **Odczyt losowy:** ekstrakcja bez informacji o znaku myli średnio połowę bitów, więc BER ≈ 0,5 (`metrics.RANDOM_GUESS_BER`) oznacza utratę znaku; wykresy BER pokazują ten poziom linią kropkowaną (`gui.md` §8).
- **Jakość obrazu po ataku** (`attack_psnr`, `attack_ssim`) mierzy siłę ataku: im niższa, tym silniej atak zniszczył obraz ze znakiem, a odporność przy niskiej jakości po ataku ma mniejszą wartość praktyczną (porównanie odporności przy tej samej degradacji obrazu). **Zastrzeżenie dla ataków geometrycznych:** dla `rotation`, `scaling` i `cropping` miary porównują piksele w tych samych współrzędnych, więc obejmują także przesunięcie treści (utratę synchronizacji), a nie tylko degradację widoczną dla oka – PSNR po obrocie o kilka stopni jest niski, choć obraz wygląda prawie tak samo. Porównuj je w obrębie jednego rodzaju ataku, a nie między atakami geometrycznymi i sygnałowymi.

### 3.2. Progi robocze (kolumna `passed`)
$\text{PSNR} \ge 38\text{ dB}$, $\text{SSIM} \ge 0.95$, $\text{BER} \le 0.15$, $\text{NCC} \ge 0.85$.

Są to progi robocze projektu, zgodne z praktyką ewaluacyjną, a nie uniwersalny standard literaturowy. Bez ataku wymagany jest BER ≤ 0.01. Domyślna siła wtyczek jest kalibrowana do PSNR 40 ± 1 dB (`01_PROJECT_ASSUMPTIONS.md` §4.4).

### 3.3. Wydajność
Czas wykonania osobno dla `embed()` i `extract()`. Parametry sprzętu i wersje bibliotek zapisywane są w `manifest.json` (`02_ARCHITECTURE.md` §3).

## 4. Narzędzia Deweloperskie
- Testy: `pytest`.
- Kontrola czystości kodu: `pre-commit` (hooki blokujące `print`, operacje dyskowe i importy GUI we wtyczkach oraz komentarze konwersacyjne).
- Narzędzia agenta w `agents/tool/` (opis: `CLAUDE.md` §2); `pdf2txt.py` wymaga `pypdf` albo programu `pdftotext` (Poppler).
- Szybka weryfikacja kontraktu wtyczki: `python test.py --plugin <ścieżka>`. `test.py` jest narzędziem deweloperskim: liczy BER w kanale Y bez przejścia przez RGB i nie jest źródłem wyników pracy.
