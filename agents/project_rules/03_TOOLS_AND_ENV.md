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
- **Przetwarzanie obrazów i DCT:** `OpenCV` (`cv2.dct`, `cv2.idct`, konwersja `cv2.COLOR_RGB2YCrCb`; scalenie `Y'` z nośnikiem RGB addytywne, `01_PROJECT_ASSUMPTIONS.md` §2), `Pillow`, `SciPy` (`scipy.fft`) oraz `NumPy`.
- **Transformata falkowa (DWT):** `PyWavelets` (`pywt.dwt2`, `pywt.idwt2`, `pywt.wavedec2`).
- **SVD:** `np.linalg.svd`.
- **Deep Learning (Dodatek D3 oraz ataki DL z celu 14 / D4):** `PyTorch` (`torch`, `torchvision`). Moduły klasyczne nie importują `torch`; ataki DL w `core/attack_mgr.py` stosują import leniwy wyłącznie w momencie wywołania ataku DL. Architektury ataków DL (kodek `bmshj2018-factorized`, generator `dl_adv`) są przepisane w PyTorch w `core/dl_attacks.py` – bez `compressai` i `diffusers`; inferencja ataków na GPU, jeśli `torch.cuda.is_available()`, w przeciwnym razie na CPU (bez parametru `device`); trening D4 na GPU.

### 3.1. Definicje metryk
Oznaczenia: `I` – obraz nośny z `0_cover/`, `I_w` – obraz ze znakiem (RGB, `uint8`), `I_a` – obraz po ataku z `2_attacked/` (dla kaskady obraz końcowy), `w`, `w'` – bity oryginalne i wyodrębnione, `w, w' ∈ {0, 1}`, `w̄`, `w̄'` – ich średnie arytmetyczne, `K = capacity_bits`.

| Metryka | Definicja | Implementacja |
|---|---|---|
| PSNR | `10·log10(255² / MSE(I, I_w))` na RGB | `skimage.metrics.peak_signal_noise_ratio(..., data_range=255)` |
| SSIM | SSIM na RGB, kanały uśrednione | `skimage.metrics.structural_similarity(..., channel_axis=2, data_range=255)` |
| PSNR po ataku (`attack_psnr`) | `10·log10(255² / MSE(I_w, I_a))` na RGB; puste dla `none` | ta sama funkcja co PSNR (`metrics.psnr`) |
| SSIM po ataku (`attack_ssim`) | SSIM pary `I_w`, `I_a` na RGB; puste dla `none` | ta sama funkcja co SSIM (`metrics.ssim`) |
| BER | `(1/K) · Σ [w_i ≠ w'_i]` | `numpy` |
| NCC | `Σ (w_i − w̄)(w'_i − w̄') / sqrt(Σ (w_i − w̄)² · Σ (w'_i − w̄')²)` (korelacja wycentrowana Pearsona); gdy mianownik = 0, NCC = 0 | `numpy` |
| FPR (opcjonalny plan analizy, cel 9) | `(1/N_neg) · Σ [BER(w, extract(I_j)) ≤ τ]` na nieznakowanych obrazach `I_j ∈ 0_cover/` (domyślnie `τ = BER_MAX_ATTACKED` oraz krzywa progów `FPR(τ)` / `TPR@FPR`) | `numpy` (zapis do `fpr_results.csv`, bez zmiany 18 kolumn `results.csv`) |
| Weryfikacja podpisu (tryb `signature`, `aplikacja.md` §D1) | `HD = Σ [s_i ≠ s'_i]`, `signature_ber = HD / L`, próg `τ_L` (`P(Bin(L, 1/2) ≤ τ_L) ≤ α`), `verified = (HD ≤ τ_L)`, `exact = (HD = 0)` | `core/metrics.py` (`signature_threshold`, `verify_signature`, `repetition_error_probability`, `wilson_interval`) |

- **NCC wycentrowane (Pearsona):** eliminuje zawyżenie korelacji przy niezbalansowanym logo (w wariancie niecentrowanym na `{0,1}` odczyt losowy lub wektor samych jedynek dawał zawyżone NCC ≈ 0,58–0,79 dla `src/logo.png`). Postać wycentrowana (zgodna z Verma i Jha, 2015 równ. 3; Islam i Laskar, 2018 równ. 11) zwraca `1,0` dla idealnego odtworzenia, `0,0` dla wektora stałego oraz wartość oczekiwaną `0,0` dla odczytu losowego niezależnie od proporcji zer i jedynek w ładunku. Dla bitów `±1` korelacja znormalizowana wynosi `ρ = 1 − 2·P_E` (Kundur i Hatzinakos 1998, równ. 4), a wycentrowane NCC na `{0, 1}` spełnia `NCC ≈ 1 − 2·BER` (2380 wierszy z atakiem sesji `classic_A_compare`, usuniętej w `19.1` wraz z innymi sesjami sprzed `19.0a`; mediana odchyłki 0,0007, źródło: `logs/dev_journal.md`, 2026-11-29), więc próg NCC jest wyprowadzony z progu BER (§3.2).
- **SSIM – wariant implementacji:** `structural_similarity` z `skimage` w ustawieniach domyślnych używa okna jednorodnego 7×7, a SSIM Wanga i in. (2004) – okna Gaussa 11×11 o σ = 1,5; wartości projektu nie są więc wprost porównywalne z tabelami literatury (np. `gaussian_noise` σ = 5 na `src/example.png`: 0,8466 wobec 0,8401 na RGB). Kod SSIM pozostaje bez zmian, bo jego różniczkowalny odpowiednik (`training/adversarial_env.ssim_per_image`) jest częścią funkcji straty wytrenowanego ataku `dl_adv` (`audyt_poprawki.md` §19.0, etap 19.0b).
- **FPR (False Positive Rate):** realizowany w osobnym, opcjonalnym planie analizy (Macq i in. 2004; An i in. 2024 WAVES) do oceny ryzyka fałszywego wykrycia znaku w obrazach nieznakowanych. Fałszywy alarm: `BER ≤ τ` (domyślnie `τ = BER_MAX_ATTACKED`); krzywa `FPR(τ)` na siatce progów od 0 do 0,5 co 0,01. Obok empirycznego `FPR(τ)` raportowana jest teoretyczna referencja rozkładu dwumianowego dla losowej ekstrakcji `K = capacity_bits` bitów: liczba błędów `E ~ Bin(K, 1/2)`, `P_fa(τ) = Σ_{e ≤ ⌊τK⌋} C(K, e) / 2^K` (liczona dokładnie na liczbach całkowitych i podawana jako logarytm, bo dla `K = 4096` leży poniżej zakresu `float`), oraz próg dwumianowy – największy `τ = e/K` z `P_fa(τ) ≤ α`. Docelowy FPR `α = 0,1%` (`metrics.FPR_TARGET`, jak TPR@0.1%FPR w WAVES; decyzja użytkownika 2026-11-25). Gdy sesja zawiera także `results.csv`, wyznaczane jest zestawienie `TPR@FPR`: `τ*` – największy próg siatki z empirycznym `FPR(τ*) ≤ α` na obrazach nieznakowanych wariantu wtyczki, `TPR` – udział wierszy `results.csv` grupy (wariant wtyczki × wariant ataku) z `BER ≤ τ*`; bez progu spełniającego `α` detektor nie może niczego zgłosić (`TPR = 0`). **Niepewność empirycznego FPR:** komórka `fpr` podsumowania podaje udział `k/N_neg` i górną granicę 95% przedziału Wilsona (1927; `metrics.wilson_interval`), np. `0.000 (≤ 0.037)` dla `0/100`. Przy `N_neg` obrazach `FPR ≤ α = 0,1%` oznacza w praktyce zero fałszywych alarmów, a zero zdarzeń potwierdza `α` z ufnością 95% dopiero przy `N_neg ≥ 3/α ≈ 3000` (reguła trzech, Hanley i Lippman-Hand 1983); `τ*` z mniejszej próby jest progiem empirycznym, a progiem odniesienia pozostaje dwumianowy `binomial_tau` (notki tabel FPR i `TPR@FPR` w CLI, GUI i PDF).
- **Parowanie referencji wtyczek nieślepych w planie FPR (`is_blind=False`, decyzja użytkownika 2026-11-25):** obrazem referencyjnym obrazu `I_j` jest sąsiedni nieznakowany nośnik (następny w kolejności nazw, cyklicznie; kolumna `reference_image` w `fpr_results.csv`), a ładunkiem odniesienia `w` – ładunek tego nośnika (właściciela oryginału). Własny nośnik jako referencja daje zerową różnicę, czyli sztuczny wektor stały zamiast odczytu z obrazu bez znaku (DWT-DCT: same zera, BER równy udziałowi jedynek ładunku, NCC = 0). Plan z jednym obrazem nie ocenia wtyczek nieślepych (błąd kombinacji w `app_errors.jsonl`).
- **Miary trybu `signature` (`aplikacja.md` §D1):** dla podpisu o długości `L ∈ {32, 64, 128, 256}` bitów odkodowanego głosowaniem większościowym `r` kopii liczy się odległość Hamminga `HD = Σ [s_i ≠ s'_i]`, `signature_ber = HD / L`, próg dwumianowy `τ_L` z `binomial_threshold(L, α)` (największe `e` spełniające `P(Bin(L, 1/2) ≤ e) ≤ α = 0,1%`: `6 / 19 / 46 / 102` bity), werdykt weryfikacji `verified = (HD ≤ τ_L)` oraz odczyt dokładny `exact = (HD = 0)`. Teoretyczną krzywą błędu bitu po głosowaniu w kanale z błędami niezależnymi o BER `p` daje `P_rep(p, r) = Σ_{i > r/2} C(r, i)·p^i·(1 − p)^(r − i) + ½·C(r, r/2)·p^(r/2)·(1 − p)^(r/2)·[r parzyste]` (Darbon i in. 2001, tab. 1, z członem remisu rozstrzyganego kopią pierwszą; `P_rep(p, 2m) = P_rep(p, 2m − 1)`). Udziały (`verified`, `exact`, fałszywe potwierdzenia) raportuje się z 95% przedziałem ufności Wilsona (1927) w `[0, 1]`.
- BER porównuje się między metodami wyłącznie przy tym samym profilu i trybie ładunku; redundancja metody jest częścią `params`.
- **Odczyt losowy:** ekstrakcja bez informacji o znaku myli średnio połowę bitów, więc BER ≈ 0,5 (`metrics.RANDOM_GUESS_BER`) oznacza utratę znaku; wykresy BER pokazują ten poziom linią kropkowaną (`gui.md` §8).
- **Jakość obrazu po ataku** (`attack_psnr`, `attack_ssim`) mierzy siłę ataku: im niższa, tym silniej atak zniszczył obraz ze znakiem, a odporność przy niskiej jakości po ataku ma mniejszą wartość praktyczną (porównanie odporności przy tej samej degradacji obrazu). **Zastrzeżenie dla ataków geometrycznych:** dla `rotation`, `scaling` i `cropping` miary porównują piksele w tych samych współrzędnych, więc obejmują także przesunięcie treści (utratę synchronizacji), a nie tylko degradację widoczną dla oka – PSNR po obrocie o kilka stopni jest niski, choć obraz wygląda prawie tak samo. Porównuj je w obrębie jednego rodzaju ataku, a nie między atakami geometrycznymi i sygnałowymi.

### 3.2. Progi robocze (kolumna `passed`)
$\text{PSNR} \ge 38\text{ dB}$, $\text{SSIM} \ge 0.95$, $\text{BER} \le 0.15$ (po ataku) / $\text{BER} \le 0.01$ (bez ataku `none`), $\text{NCC} \ge 0.70$ (`metrics.NCC_MIN = 1 − 2·BER_MAX_ATTACKED`).

Próg NCC jest wyprowadzony z progu BER po ataku z zależności `NCC ≈ 1 − 2·BER` (§3.1; Kundur i Hatzinakos 1998), więc oba progi oceniają ten sam poziom błędów. Dawny próg `NCC ≥ 0,85` odpowiadał `BER ≲ 0,077` i w praktyce zastępował próg `BER ≤ 0,15` (zmiana: `audyt_poprawki.md` §19.0, etap 19.0b).

Są to progi robocze projektu, zgodne z praktyką ewaluacyjną, a nie uniwersalny standard literaturowy. Domyślna siła wtyczek jest kalibrowana do PSNR 40 ± 1 dB (`01_PROJECT_ASSUMPTIONS.md` §4.4).

* **Warunek spójności bazowej (brak paradoksu logicznego):** wiersz z atakiem (`attack != none`) może uzyskać `passed = True` wyłącznie wtedy, gdy spełnia progi po ataku **oraz** odpowiadający mu wiersz bazowy `none` (ta sama kombinacja obraz × wtyczka × `params`) spełnił progi bez ataku (`passed = True`). Jeżeli wtyczka nie przechodzi kryterium bazowego bez ataku, żaden wiersz z atakiem dla tej kombinacji nie może zostać zaliczony; do porównywania takich konfiguracji (np. `HiDDeN` skalibrowany do 40 dB) służą metryki ciągłe (`BER`, `NCC`).

### 3.3. Wydajność
Czas wykonania osobno dla `embed()` i `extract()`. Parametry sprzętu i wersje bibliotek zapisywane są w `manifest.json` (`02_ARCHITECTURE.md` §3).

## 4. Narzędzia Deweloperskie
- Testy: `pytest`.
- Kontrola czystości kodu: `pre-commit` (hooki blokujące `print`, operacje dyskowe i importy GUI we wtyczkach oraz komentarze konwersacyjne).
- Narzędzia agenta w `agents/tool/` (opis: `CLAUDE.md` §2); `pdf2txt.py` wymaga `pypdf` albo programu `pdftotext` (Poppler).
- Szybka weryfikacja kontraktu wtyczki: `python test.py --plugin <ścieżka>`. `test.py` jest narzędziem deweloperskim: ładuje logo przez `core.payload_mgr` (ten sam wektor bitów i obsługa ścieżek co silnik), obsługuje przypadek `MSE = 0` (`PSNR = inf`), liczy BER w kanale Y bez przejścia przez RGB i nie jest źródłem wyników pracy.
