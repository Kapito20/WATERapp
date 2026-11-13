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

## 2. Biblioteki Warstw CLI i GUI
Role warstw opisuje `02_ARCHITECTURE.md` §1.
- **CLI:** `Typer` + `Rich`.
- **GUI:** `Streamlit` + `Pandas` + `Plotly`.

Aplikacja nie używa serwera HTTP ani bazy danych.

## 3. Biblioteki Algorytmiczne i Metryki
- **Przetwarzanie obrazów i DCT:** `OpenCV` (`cv2.dct`, `cv2.idct`, konwersje `cv2.COLOR_RGB2YCrCb` i `cv2.COLOR_YCrCb2RGB`), `Pillow`, `SciPy` (`scipy.fft`) oraz `NumPy`.
- **Transformata falkowa (DWT):** `PyWavelets` (`pywt.dwt2`, `pywt.idwt2`, `pywt.wavedec2`).
- **Deep Learning (tylko Dodatki D3 i D4):** `PyTorch` (`torch`, `torchvision`). Zakres bazowy nie importuje `torch`.
- **Metryki:**
  - Niewidoczność: **PSNR** oraz **SSIM** (`scikit-image`), liczone na obrazie zrekonstruowanym do RGB.
  - Odporność ekstrakcji: **BER** (Bit Error Rate) oraz **NCC** (Normalized Cross-Correlation).
  - Progi sukcesu (kolumna `passed`): $\text{PSNR} \ge 38\text{ dB}$, $\text{SSIM} \ge 0.95$, $\text{BER} \le 0.15$, $\text{NCC} \ge 0.85$.
  - Wydajność: **czas wykonania** osobno dla `embed()` i `extract()`.

## 4. Narzędzia Deweloperskie
- Testy: `pytest`.
- Kontrola czystości kodu: `pre-commit` (hooki blokujące `print`, operacje dyskowe i importy GUI we wtyczkach oraz komentarze konwersacyjne).
- Szybka weryfikacja wtyczki: `python test.py --plugin <ścieżka>`.
