# Stos Technologiczny i Środowisko

## 1. Środowisko Wykonawcze
- **Język:** Python 3.12
- **Izolacja:** Lokalny wirtualny ekosystem Pythona (`.venv`) zarządzany przez plik `requirements.txt` (bez konteneryzacji Docker, co zapewnia bezpośredni dostęp do lokalnego GPU/CPU). Plik `requirements.txt` w korzeniu repozytorium jest jedynym źródłem listy i wersji zależności.
- **Inicjalizacja:**
  ```bash
  python3.12 -m venv .venv
  # Aktywacja (Linux/macOS): source .venv/bin/activate
  # Aktywacja (Windows): .venv\Scripts\activate
  pip install --upgrade pip
  pip install -r requirements.txt
  ```

## 2. Biblioteki Warstw Backend, CLI i Frontend
Role warstw opisuje `02_ARCHITECTURE.md` §1.
- **API i Serwer:** `FastAPI` + `Uvicorn`, zadania w tle przez `BackgroundTasks`.
- **CLI:** `Typer` + `Rich`.
- **Frontend (Web GUI):** `Streamlit` + `Requests` + `Pandas` + `Plotly`, powiadomienia `st.toast`.

## 3. Biblioteki Algorytmiczne (DCT, DWT, DL) i Metryki
- **Przetwarzanie Obrazów i DCT:** `OpenCV` (`cv2.dct`, `cv2.idct`, konwersje `cv2.COLOR_RGB2YCrCb` i `cv2.COLOR_YCrCb2RGB`), `Pillow` (PIL), `SciPy` (`scipy.fft`) oraz `NumPy` do operacji blokowych $8 \times 8$ i standaryzacji macierzy pikseli.
- **Transformata Falkowa (DWT):** `PyWavelets` (`pywt`) do wielopoziomowej dyskretnej dekompozycji i rekonstrukcji falkowej 2D (`pywt.dwt2`, `pywt.idwt2`, `pywt.wavedec2`).
- **Deep Learning:** `PyTorch` (`torch`, `torchvision`). Zasady ładowania wag i inferencji: `plugin.md` §4.6.
- **Analiza Sygnału i Metryki:**
  - Wskaźniki niewidoczności: **PSNR** oraz **SSIM** (`scikit-image`), obliczane na zrekonstruowanym obrazie w przestrzeni RGB.
  - Wskaźniki odporności ekstrakcji: **BER** (Bit Error Rate), **NCC** (Normalized Cross-Correlation) oraz efektywna pojemność w **bpp** (bits per pixel).
  - Kryteria sukcesu benchmarku: domyślne progi $\text{PSNR} \ge 38\text{ dB}$, $\text{SSIM} \ge 0.95$, $\text{BER} \le 0.15$, $\text{NCC} \ge 0.85$.
  - Profilowanie wydajności: pomiar **czasu wykonania (execution time)** osobno dla fazy `embed()` oraz `extract()`.

## 4. Narzędzia Deweloperskie
- Testy jednostkowe i integracyjne: `pytest`.
- Kontrola czystości kodu: `pre-commit` hooks (skanery blokujące konwersacyjne artefakty po modelach LLM).