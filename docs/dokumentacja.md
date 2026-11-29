# WATERapp (WMBench-ET) – dokumentacja końcowa

Dokumentacja opisuje cel, architekturę, protokół badawczy, zaimplementowane algorytmy, decyzje projektowe, ograniczenia, sposób odtworzenia eksperymentów oraz wyniki benchmarku statystycznego na 100 obrazach (etap `19.1`). Opisy pojedynczych algorytmów (teoria, pseudokod) zawierają pliki `docs/01_LSB.md` – `docs/09_DWT_Haar_SVD.md` (spis: `docs/README.md`), a proces dostosowania HiDDeN – `docs/d3_HiDDeN.md`.

## Spis treści

0. [Konwencja źródeł](#0-konwencja-źródeł)
1. [Cel i zakres pracy](#1-cel-i-zakres-pracy)
2. [Architektura i przepływ danych](#2-architektura-i-przepływ-danych)
3. [Protokół badawczy](#3-protokół-badawczy)
4. [Algorytmy](#4-algorytmy)
5. [Decyzje projektowe i poprawki poaudytowe](#5-decyzje-projektowe-i-poprawki-poaudytowe)
6. [Ograniczenia](#6-ograniczenia)
7. [Odtworzenie eksperymentów](#7-odtworzenie-eksperymentów)
8. [Analiza wyników statystycznych ze 100 obrazów](#8-analiza-wyników-statystycznych-ze-100-obrazów)

---

## 0. Konwencja źródeł

Każda liczba ma znacznik pliku, z którego pochodzi. Wyniki pomiarów pochodzą z sesji zapisanych w `workspace/saved/` albo z dziennika `logs/dev_journal.md`; wartości ustalone protokołem (progi, rozmiary, parametry domyślne) wskazują plik specyfikacji albo docstring wtyczki.

| Znacznik | Plik źródłowy |
|---|---|
| [S1] | `workspace/saved/bows100_A_compare_all7_logo/` (`manifest.json`, `results.csv`) |
| [S2] | `workspace/saved/bows100_B_compare_classic6_logo/` (`manifest.json`, `results.csv`) |
| [S3] | `workspace/saved/bows100_A_attack-sweep_robust4_logo/` (`manifest.json`, `results.csv`) |
| [S4] | `workspace/saved/bows100_A_plugin-sweep_stdm-svd-dwtdct_logo/` (`manifest.json`, `results.csv`) |
| [S5] | `workspace/saved/bows100_A_fpr_all7_rand42/` (`manifest.json`, `fpr_results.csv`) |
| [S6] | `workspace/saved/bows100_A_fpr_all7_sha3L64/` (`manifest.json`, `fpr_results.csv`, `signature_results.csv`) |
| [S7] | `workspace/saved/classic5_A_compare_all7_logo/` (`manifest.json`, `results.csv`) |
| [J data · temat] | wpis `logs/dev_journal.md` z podaną datą; temat to etap lub moduł z nagłówka wpisu |
| [A01 §n], [A02 §n], [A03 §n] | `agents/project_rules/01_PROJECT_ASSUMPTIONS.md`, `02_ARCHITECTURE.md`, `03_TOOLS_AND_ENV.md` |
| [D klucz] | docstring modułu wtyczki o danym kluczu (`plugins/classic/<klucz>_plugin.py`, `workspace/plugins/dct_stdm_plugin.py`, `plugins/deep_learning/hidden_plugin.py`) |

Średnie, odchylenia standardowe, przedziały ufności i udziały z sesji [S1]–[S7] liczono regułami raportu zbiorczego (`metrics.summarize_results`, grupowanie po `plugin, params, profile, payload, attack, attack_params`) oraz funkcjami `report_mgr` (kompromis, FPR, podpis), więc te same wartości podaje `python -m cli.cli_app report --session <nazwa>`, zakładka Analiza i raport PDF sesji.

---

## 1. Cel i zakres pracy

### 1.1. Cel

Celem pracy jest lokalna aplikacja do powtarzalnego porównania algorytmów niewidocznego cyfrowego znakowania wodnego obrazów według jednego, stałego protokołu: osadzenie znaku, opcjonalny atak, ekstrakcja oraz pomiar niewidoczności, odporności i czasu, dla pojedynczego obrazu albo statystycznie dla zbioru obrazów, równoważnie w GUI i CLI [A01 §1]. Wynikiem badawczym są wyłącznie dane z silnika (`results.csv` i pliki pochodne), a `test.py` jest narzędziem deweloperskim kontraktu wtyczki [A01 §1].

### 1.2. Zgodność z wymaganiami projektu inżynierskiego

| Wymaganie | Realizacja | Dowód |
|---|---|---|
| 1. Osadzanie, ekstrakcja i weryfikacja odporności znaków wodnych | etapy `embed`, `attack`, `extract`, `evaluate` silnika `core/engine.py`, każdy uruchamialny samodzielnie w GUI i CLI | sesje [S1]–[S4] i [S7] z kompletnym `results.csv` (7700, 6600, 7200, 7500 i 385 wierszy) |
| 2. Metody wbudowane i łatwa integracja zewnętrznych algorytmów | 5 wtyczek klasycznych i HiDDeN w `plugins/`; wtyczka DCT-STDM napisana przez zewnętrznego inżyniera wyłącznie na podstawie `plugin.md` i `projekt.md`, przyjęta przez `test_plugin.py` bez zmian w kodzie silnika | [J 2026-11-26 · 12.1], [J 2026-11-26 · 12.2], [J 2026-11-26 · 12.3]; DCT-STDM w [S1]–[S6] |
| 3. Ataki sygnałowe, geometryczne i oparte na uczeniu głębokim | 8 ataków klasycznych (5 sygnałowych, 3 geometryczne) i 2 ataki DL (`dl_regen`, `dl_adv`) w `core/attack_mgr.py` | [A01 §4.3]; ataki w [S1], [S2], [S3] |
| 4. Metryki detekcyjne i jakości obrazu | BER, NCC, FPR, weryfikacja podpisu; PSNR, SSIM, `attack_psnr`, `attack_ssim` w `core/metrics.py` | [A03 §3.1]; kolumny `results.csv`, `fpr_results.csv`, `signature_results.csv` sesji [S1]–[S6] |
| 5. Zautomatyzowany potok na 100 obrazach z analizą statystyczną i kompromisem trwałość–niedostrzegalność | presety i komenda `benchmark`, raport zbiorczy ze średnią, odchyleniem, 95% CI i `n`, scenariusz kompromisu z równym ważeniem kategorii ataków | sesje [S1]–[S6] na 100 obrazach; rozdział 8 |

### 1.3. Zakres

Zakres zasadniczy obejmuje wtyczki LSB, DCT (RDH, Chang 2007), DWT, DWT-DCT, DWT-SVD i odporną wtyczkę DCT-STDM (cel 13), wtyczki użytkownika z `workspace/plugins/`, profile ładunku A i B, tryby ładunku `logo`, `random` i `signature`, 8 ataków klasycznych i 2 ataki DL, plan analizy FPR, GUI z 7 zakładkami, CLI, raporty PDF i benchmark na 100 obrazach [A01 §4.6]. Dodatki: D1 (podpis tekstowy SHA3 z głosowaniem większościowym) – zrealizowany; D2 (scrambling ładunku) – niezrealizowany (opcjonalny); D3 (HiDDeN) – zrealizowany i raportowany osobno; D4 (atak adwersarialny `dl_adv`) – zrealizowany w celu 14 [A01 §4.6].

---

## 2. Architektura i przepływ danych

### 2.1. Warstwy

Aplikacja działa w jednym procesie, bez serwera HTTP i bez bazy danych [A02 §1]:

* **Silnik `core/`** – cała logika: obrazy (`image_mgr`), ładunek (`payload_mgr`), ataki (`attack_mgr`, `dl_attacks`), metryki (`metrics`), sesja i presety (`storage_mgr`), raporty i PDF (`report_mgr`), potok (`engine`). Nie importuje `gui/` ani `cli/`.
* **Wtyczki `plugins/`** – algorytmy znakowania jako bezstanowe czarne skrzynki `embed()` / `extract()` działające wyłącznie w RAM na `np.ndarray`.
* **CLI `cli/cli_app.py`** (Typer) i **GUI `gui/`** (Streamlit, wyłącznie `localhost`) – zbierają parametry, wywołują jedną funkcję silnika i prezentują wynik; nie zawierają logiki obliczeniowej.

```text
GUI (Streamlit, 7 zakładek)        CLI (Typer)
            \                       /
             +---- core/engine.py --+------------------------------+
             |  embed() -> attack() -> extract() -> evaluate()      |
             |  run() / benchmark() = pętla po etapach              |
             |  evaluate_fpr()  attack_file()  extract_file()       |
             |  image_mgr payload_mgr attack_mgr metrics            |
             |  storage_mgr report_mgr                              |
             +-------------------+--------------------+-------------+
                                 |                    |
                     plugins/ (RAM, zero I/O)    workspace/ (pliki sesji)
```

### 2.2. Etapy silnika

| Funkcja | Wejście | Wyjście |
|---|---|---|
| `embed()` | obraz lub folder, profil, tryb ładunku, lista wtyczek z `params` | przeniesienie `current/` do `previous/`, `0_cover/`, `1_embedded/`, `manifest.json` |
| `attack()` | `1_embedded/` bieżącej sesji, lista ataków lub kaskad | `2_attacked/` |
| `extract()` | `1_embedded/` (jako `none`) i `2_attacked/` | `3_extracted/`, następnie `evaluate()` |
| `evaluate()` | `manifest.json` i katalogi etapów | `results.csv`; w trybie `signature` także `signature_results.csv` |
| `run()`, `benchmark()` | obraz albo folder, wtyczki, ataki (`benchmark` z opcją `fpr=True`) | pełny potok; z `fpr=True` także `fpr_results.csv` |
| `evaluate_fpr()` | folder nieznakowanych obrazów, wtyczki | `fpr_results.csv` (sesja w trybie `fpr`) |
| `attack_file()`, `extract_file()` | plik własny | pliki w folderze wyjściowym; sesja bez zmian |

Źródło: [A02 §2]. Algorytmy dodane do analizy to niezależne gałęzie jednego nośnika: każdy wariant wtyczki osadza znak w tym samym obrazie z `0_cover/`. Kaskada ataków to lista kroków (`jpeg:quality=50+gaussian_noise:sigma=5`), a parametr liczbowy wtyczki lub ataku może być zakresem `start..stop..step` rozwijanym przez silnik na gałęzie lub kaskady [A02 §2]. Błąd wtyczki lub ataku trafia do `workspace/logs/app_errors.jsonl`, a `benchmark()` kontynuuje od następnej kombinacji [A02 §2].

### 2.3. Wzorzec Plug and Play

Wtyczka to plik `<klucz>_plugin.py` z klasą dziedziczącą po `BasePlugin` i słownikiem `PLUGIN_CONFIG` (nazwa, domena, profile, pojemność, `is_blind`, `requires_gpu`, `params` z typami i zakresami). Kontrakt:

* `embed(image, payload_bits) -> np.ndarray`, kończące się `np.clip(np.round(img), 0, 255).astype(np.uint8)`;
* `extract(watermarked_image, expected_length, reference_image=None) -> np.ndarray`; `reference_image` (oryginalny nośnik) otrzymują wyłącznie wtyczki nieślepe (`is_blind=False`), a dane pomocnicze wyprowadzone z ładunku są zakazane;
* hiperparametry jako jawne argumenty nazwane `__init__()`, pojemność instancji `effective_capacity_bits()`;
* zero operacji dyskowych, logowania i importów GUI.

Pełny kontrakt opisuje `agents/project_rules/plugin.md` §1, a typy i kształty danych – `projekt.md` §2 [A02 §6].

Wtyczka użytkownika wczytana w zakładce Menu albo komendą `import --plugin` przechodzi `test_plugin.py` w osobnym procesie (skan statyczny, kontrakt, granice parametrów, ekstrakcja z obrazu nieznakowanego, potok silnika z atakami) i dopiero wtedy jest kopiowana do `workspace/plugins/` [A02 §3, reguła 9]. Mechanizm sprawdzono w praktyce: DCT-STDM została dostarczona jako plik zewnętrzny, przyjęta wynikiem „PRZYJĘTO” i włączona do benchmarku bez zmian w silniku [J 2026-11-26 · 12.2], [J 2026-11-26 · 12.3].

### 2.4. Przepływ danych jednej kombinacji

1. `image_mgr.load_image` – obraz z dysku sprowadzony do 512×512 RGB `uint8` (`0_cover/`).
2. Wtyczki „Grayscale”: `split_luminance` – kanał `Y` (BT.601); HiDDeN: obraz RGB.
3. `plugin.embed(Y, bity)` → `Y'`; `replace_luminance(cover, Y')` – scalenie addytywne `RGB + δY` z korektą gamy; zapis PNG w `1_embedded/`.
4. Atak lub kaskada (`attack_mgr`) na obrazie RGB; zapis PNG w `2_attacked/`.
5. Ponowne `split_luminance`, `plugin.extract(...)` → bity; odzyskane logo w `3_extracted/`.
6. `metrics`: PSNR i SSIM nośnik–znak, `attack_psnr` i `attack_ssim` znak–atak, BER i NCC na `capacity_bits` bitach, czasy `embed()`/`extract()`, `passed`; wiersz `results.csv`.

Źródło: [A01 §2], [A02 §2–§3].

### 2.5. GUI i CLI

| Zakładka GUI | Rola | Komenda CLI |
|---|---|---|
| Menu | opis protokołu, kafelki algorytmów, metryk i testu FPR, wczytanie i usuwanie wtyczek użytkownika | `plugins`, `import --plugin`, `plugins --remove` |
| Osadzanie | osadzenie znaku w obrazie lub folderze, import z dysku, przygotowanie logo | `embed`, `import`, `logo` |
| Atak | ataki i kaskady na sesji albo pliku własnym | `attack`, `attack --file` |
| Ekstrakcja | ekstrakcja i ocena, plik własny, raport PDF | `extract`, `extract --file`, `report --pdf` |
| Lab | planer badań (analiza pojedyncza, porównanie, przebiegi parametru ataku i wtyczki, FPR) i presety | `run`, `benchmark`, `benchmark --fpr`, `fpr`, `preset list`, `preset run` |
| Analiza | raport zbiorczy, scenariusze i wykresy, zestawienie dwóch sesji, PDF | `report`, `report --compare`, `report --pdf` |
| Sesja | sloty `current`, `previous`, `saved/<nazwa>`, eksport, presety | `session …`, `preset save`, `preset delete` |

Źródło: [A02 §4]. GUI uruchamia się poleceniem `python -m streamlit run gui/app.py`, CLI – `python -m cli.cli_app <komenda>` [A02 §4].

### 2.6. Sesja robocza i pliki wyników

Stan aplikacji to wyłącznie pliki w `workspace/`: slot bieżący `current/`, jedna poprzednia sesja `previous/` (nowa analiza przenosi do niej `current/`) i sesje zapisane `saved/<nazwa>/`, samodzielne dzięki kopii nośników w `0_cover/` [A02 §3]. `manifest.json` zapisuje datę, tryb, listę obrazów, profil, ładunek, wtyczki z `params`, ataki, etapy i środowisko (wersje bibliotek, CPU, urządzenie ataków DL) [A02 §3].

`results.csv` ma 18 stałych kolumn: `image, plugin, params, profile, payload, attack, attack_params, capacity_bits, bpp, psnr, ssim, attack_psnr, attack_ssim, ber, ncc, embed_time_s, extract_time_s, passed` – jeden wiersz na kombinację obraz × wariant wtyczki × wariant ataku, z wierszem `none` dla każdej gałęzi [A02 §3]. Plan FPR zapisuje `fpr_results.csv` (`image, plugin, params, profile, payload, reference_image, capacity_bits, ber, ncc, false_positive, extract_time_s`), a tryb `signature` – `signature_results.csv` z odległością Hamminga, progiem i werdyktami [A02 §3].

### 2.7. Raport PDF i scenariusze analizy

`report_mgr.export_pdf` składa raport dowolnego slotu (biblioteka `matplotlib` bez `pyplot`): metadane i środowisko, progi `passed`, obrazy etapów pierwszego obrazu, raport zbiorczy oraz wykres każdego wykrytego scenariusza – jakość osadzenia, odporność na atak, macierz BER algorytm × atak, przebieg parametru ataku i wtyczki, kompromis niewidoczność–odporność, degradacja obrazu po ataku, czasy, znaki odzyskane, FPR i scenariusze podpisu [A02 §3]. Zakładka Analiza i CLI korzystają z tych samych funkcji, więc liczby w GUI, terminalu i PDF są identyczne [A02 §3].

---

## 3. Protokół badawczy

### 3.1. Obrazy

Każdy obraz nośny jest sprowadzany do 512×512 bez zmiany proporcji treści: obraz o obu bokach ≥ 512 – środkowy kadr; krótszy bok < 512 – powiększenie `cv2.INTER_LINEAR` i kadr środkowy [A01 §2]. Obrazy etapów zapisywane są wyłącznie jako PNG, aby zapis nie był niezamierzonym atakiem [A01 §2].

Zbiór statystyczny `workspace/datasets/bows2_100/` to pierwsze 100 nazw z `BOWS2/cover/` w kolejności `sorted()`, od `1.ppm` do `1087.ppm` [S1]. Kopia BOWS2 ma obrazy 256×256 w skali szarości, powiększane ×2, więc mają mało wysokich częstotliwości [J 2026-11-26 · D4.1 rozmiar BOWS2]. Zbiór jest rozłączny z danymi treningu ataku `dl_adv` (trening: BOWS2 od pozycji 500 i `coco9k`, 18 500 obrazów; walidacja: 400 obrazów) [J 2026-11-28 · D4.4]. Sesja pokazowa używa 5 kolorowych obrazów USC-SIPI z `workspace/datasets/classic/` [S7].

### 3.2. Pomost YCbCr

Wtyczki „Grayscale” (LSB, DCT-RDH, DWT, DWT-DCT, DWT-SVD, DCT-STDM) dostają kanał `Y` BT.601 o kształcie (512, 512). Od etapu `19.0a` obraz ze znakiem powstaje addytywnie: `RGB + δY`, `δY = Y' − Y`, bo odwrotna macierz BT.601 ma przy `Y` współczynnik 1 dla R, G i B; w pikselach poza gamą niedobór `Y` jest przenoszony na kanały nienasycone (rzutowanie POCS), więc scalony obraz ma zawsze `Y = Y'` [A01 §2]. Pomiar korekty na 7 obrazach × 6 wtyczek × profile A i B: 102 557 pikseli poza gamą na starcie pierwszego przebiegu, 26 na starcie trzeciego, szarość awaryjna 0 razy, chrominancja zmieniona w 1,47% zmienionych pikseli [J 2026-11-29 · 19.0a]. HiDDeN działa bezpośrednio na RGB [D hidden].

### 3.3. Profile i tryby ładunku

| Profil | Bity | Logo | bpp |
|---|---|---|---|
| A (główny profil porównawczy) | 1024 | 32×32 | 0,0039 |
| B (wysoka pojemność) | 4096 | 64×64 | 0,0156 |

Źródło: [A01 §3.1].

* `logo` – plik binaryzowany progiem Otsu, dopełniony do kwadratu i skalowany do boku profilu [A01 §3.2]. W sesjach ze znakiem z `19.1` użyto logo rozpoznawalnego wzrokowo: `workspace/payloads/verified_badge_32.png` w Profilu A (47,6% jedynek) i `src/logo.png` w Profilu B (46,1% jedynek) [J 2026-11-29 · 19.1].
* `random` – bity z `np.random.default_rng([seed, crc32(nazwa_obrazu)])`, ziarno 42; każdy obraz ma inny ładunek, wspólny dla wszystkich algorytmów [A01 §3.2]. W `19.1` tylko w planie FPR, bo referencja `Bin(K, 1/2)` wymaga bitów równomiernych [J 2026-11-29 · 19.1].
* `signature` (dodatek D1) – pierwsze `L ∈ {32, 64, 128, 256}` bitów SHA3-256 tekstu po normalizacji NFC, powtórzone `r = N/L` razy i dekodowane głosowaniem większościowym [A01 §3.2].

### 3.4. Ataki

| Atak | Rodzina | Parametry w sesjach porównawczych [S1], [S2] | Zakresy w przebiegu [S3] |
|---|---|---|---|
| `jpeg` | sygnałowy | `quality` 75 | 10..90..20 |
| `gaussian_noise` | sygnałowy | `sigma` 5, `seed` 42 | 2..20..6 |
| `salt_pepper` | sygnałowy | `amount` 0,01, `seed` 42 | – |
| `gaussian_blur` | sygnałowy | `kernel` 3 | – |
| `median` | sygnałowy | `kernel` 3 | – |
| `rotation` | geometryczny | `angle` 5°, bez `oracle_resync` | 1..13..4 |
| `scaling` | geometryczny | `factor` 0,5 | 0,25..0,85..0,2 |
| `cropping` | geometryczny | `fraction` 0,1 (wyzerowany brzeg, położenie treści zachowane) | – |
| `dl_regen` | DL | `quality` 3 | – |
| `dl_adv` | DL | `epsilon` 4 | – |

Źródło parametrów: `manifest.json` sesji [S1], [S2], [S3]; definicje i zakresy: [A01 §4.3].

* **`dl_regen`** – atak regeneracyjny Regen-VAE z taksonomii WAVES: kompresja i rekonstrukcja wyuczonym kodekiem `bmshj2018-factorized` (Ballé i in. 2018, wagi model zoo CompressAI), architektura przepisana w PyTorch [J 2026-11-26 · plan 10.1]. Na `src/example.png` poziom `quality` 1–8 daje `attack_psnr` od 27,40 do 38,02 dB [J 2026-11-26 · 10.1 przebieg CLI].
* **`dl_adv`** – generator perturbacji luminancji (residual U-Net, 4 poziomy, 32 kanały bazowe, ok. 1,93 mln parametrów) z budżetem `L∞` ε, wytrenowany przeciw różniczkowalnym odpowiednikom ekstraktorów DWT, DWT-DCT, DWT-SVD i DCT-STDM na losowych kluczach różnych od 42 [J 2026-11-26 · D4.1 projekt]. Wagi `core/checkpoints/dl_adv_generator.pt` mają SHA-256 `901a3258…0082f` i 8 758 339 B [J 2026-11-28 · D4.4].
* Ataki DL nie znają wtyczki ani klucza, działają na GPU, jeśli dostępne; urządzenie trafia do `manifest.json` [A01 §4.3]. Na GPU wyłączono TF32, bo zmieniał wynik o 23–27 poziomów jasności względem CPU; po zmianie różnica CPU/GPU to maks. 4 poziomy na 0,002–0,17% wartości [J 2026-11-26 · 10.1 TF32]. Sesje [S1], [S2], [S4] wykonano z atakami DL na `cuda (NVIDIA GeForce RTX 3050)` [S1], [S2], [S4].

### 3.5. Metryki

| Metryka | Definicja | Uwagi |
|---|---|---|
| PSNR | `10·log10(255² / MSE(I, I_w))` na RGB | `inf` przy MSE = 0 |
| SSIM | `skimage` na RGB, kanały uśrednione | okno jednorodne 7×7 |
| `attack_psnr`, `attack_ssim` | PSNR i SSIM pary obraz ze znakiem – obraz po ataku | puste dla `none`; miara siły ataku |
| BER | `(1/K) · Σ [w_i ≠ w'_i]`, `K = capacity_bits` | 0,5 = odczyt losowy |
| NCC | korelacja wycentrowana Pearsona bitów `{0, 1}`; 0 przy zerowym mianowniku | `NCC ≈ 1 − 2·BER` |
| FPR | udział nieznakowanych obrazów z `BER ≤ τ`, domyślnie `τ = 0,15`, krzywa `FPR(τ)` na siatce 0..0,5 co 0,01 | referencja dwumianowa i granica Wilsona |
| Weryfikacja podpisu | `HD ≤ τ_L`, `exact = (HD = 0)` | `τ_L` z `P(Bin(L, 1/2) ≤ τ_L) ≤ α` |

Źródło: [A03 §3.1].

* **NCC wycentrowane** zastąpiło wariant niecentrowany, który dla logo z przewagą jedynek dawał 0,576 przy odczycie losowym i 0,787 dla wektora samych jedynek [J 2026-11-25 · 9.2(2)]. Dla wycentrowanego NCC zachodzi `NCC ≈ 1 − 2·BER` (2380 wierszy z atakiem sesji sprzed `19.1`, mediana odchyłki 0,0007) [A03 §3.1], [J 2026-11-29 · audyt backendu].
* **SSIM** `skimage` używa okna 7×7, a SSIM Wanga i in. (2004) – okna Gaussa 11×11, σ = 1,5; przykład: `gaussian_noise` σ = 5 na `src/example.png` daje 0,8466 wobec 0,8401 [J 2026-11-29 · 19.0b]. Kod SSIM pozostał bez zmian, bo jego różniczkowalny odpowiednik jest częścią straty wytrenowanego `dl_adv` [J 2026-11-29 · 19.0b].
* **Referencja dwumianowa FPR:** `P_fa(τ) = Σ_{e ≤ ⌊τK⌋} C(K, e) / 2^K` liczone dokładnie na liczbach całkowitych; przy `τ = 0,15` wynosi 10^−122,09 dla `K = 1024`; próg dwumianowy dla `α = 0,1%` to 0,4512 (`K = 1024`) i 0,4756 (`K = 4096`) [J 2026-11-25 · 9.3(1)].
* **Niepewność FPR:** udział `k/N_neg` podawany jest z górną granicą 95% przedziału Wilsona, np. `0,000 (≤ 0,037)` dla 0/100; potwierdzenie `α = 0,1%` przy zerze zdarzeń wymaga `N_neg ≥ 3000` (reguła trzech) [J 2026-11-29 · 19.0c].
* **Podpis (D1):** progi `τ_L` = 6 / 19 / 46 / 102 bity dla `L` = 32 / 64 / 128 / 256 przy `α = 0,1%` (`P_fa` = 2,7·10⁻⁴ / 7,8·10⁻⁴ / 9,3·10⁻⁴ / 6,9·10⁻⁴) [J 2026-11-28 · D1 próg weryfikacji].

### 3.6. Progi robocze i kolumna `passed`

`PSNR ≥ 38 dB`, `SSIM ≥ 0,95`, `BER ≤ 0,01` bez ataku i `BER ≤ 0,15` po ataku, `NCC ≥ 0,70` [A03 §3.2]. Próg NCC jest wyprowadzony w kodzie jako `1 − 2·BER_MAX_ATTACKED`, więc oba progi oceniają ten sam poziom błędów; dawny próg 0,85 odpowiadał `BER ≲ 0,077` [J 2026-11-29 · 19.0b].

**Brak paradoksu `passed`:** wiersz z atakiem może być zaliczony tylko wtedy, gdy wiersz `none` tej samej kombinacji obraz × wtyczka × `params` spełnił progi bez ataku [A03 §3.2]. Wcześniej możliwy był stan `none = False`, `atak = True` (np. BER bez ataku 0,02) [J 2026-11-25 · 9.2(1)]. Konfiguracje, które nie przechodzą kryterium bazowego (HiDDeN przy 40 dB), porównuje się metrykami ciągłymi BER i NCC [A03 §3.2].

### 3.7. Sprawiedliwość porównania

* Wszystkie metody w sesji korzystają z tego samego zbioru obrazów, profilu, ładunku, listy ataków z parametrami i zestawu metryk [A01 §4.4].
* Domyślna siła każdej wtyczki poza LSB jest skalibrowana do PSNR 40 ± 1 dB na `src/example.png` (rozdział 4) [A01 §4.4]. Kalibracja dotyczy jednego obrazu; jej przeniesienie na zbiór `bows2_100` omawia rozdział 8.2.
* Ataki działają na obrazie ze znakiem niezależnie od wtyczki, więc siła ataku (`attack_psnr`) jest praktycznie równa dla wszystkich metod; w porównaniu DCT-RDH i DCT-STDM różnica nie przekraczała 0,15 dB [J 2026-11-26 · 12.3].
* Redundancja metody jest jawnym parametrem wtyczki widocznym w kolumnie `params` [A01 §4.4].

### 3.8. Statystyka

* Raport zbiorczy: średnia, odchylenie standardowe próbkowe (`ddof = 1`), 95% przedział ufności średniej z rozkładu t-Studenta `średnia ± t(0,975; n − 1)·s/√n`, przycięty do dziedziny metryki, oraz `n` [A02 §3]. Rozrzut w grupie to rozrzut po obrazach przy stałym wariancie ataku.
* Kompromis niewidoczność–odporność: PSNR z wierszy `none`, BER równo ważony po kategoriach ataków (kategoria = nazwa ataku), osobno dla rodziny klasycznej (`ber_mean`) i DL (`dl_ber_mean`); 95% CI po obrazach [A02 §3].
* Udziały (fałszywe alarmy, potwierdzone i dokładne odczyty podpisu): 95% przedział Wilsona [A03 §3.1].

---

## 4. Algorytmy

### 4.1. Zestawienie

| Algorytm (klucz) | Źródło | Domena | Ekstrakcja | Pojemność | Parametry domyślne | PSNR kalibracji, Profil A, `src/example.png` |
|---|---|---|---|---|---|---|
| LSB (`lsb`) | Bamatraf, Ibrahim, Mohd Salleh, ICCAIE 2010 | przestrzenna, 4. i 3. LSB kanału Y | ślepa | 12 978 bitów | `start_row=199`, `start_col=0`, `step=5`, `lower_bit_plane=2` | 57,91 dB (siła stała) |
| DCT-RDH (`dct`) | Chang, Lin, Tseng, Tai, Inf. Sci. 177 (2007) | DCT 8×8 kanału Y | ślepa | ≤ 8192 bitów (zależna od obrazu) | `quant_scale=0.7`, `num_sets=2`, `seed=42` | 40,95 dB |
| DWT (`dwt`) | Kundur, Hatzinakos, ICASSP 1998 | DWT `db5`, 3 poziomy | ślepa | 4096 bitów | `q=3`, `level=3`, `extraction_levels=all`, `seed=42` | 39,86 dB |
| DWT-DCT (`dwt_dct`) | Singh, MTAP 76 (2017) | DWT Haar + DCT 8×8 aproksymacji | nieślepa | 15 360 bitów | `alpha=0.21`, `min_change=8.0`, `seed=42` | 40,32 dB |
| DWT-SVD (`dwt_svd`) | Lai, Tsai, IEEE TIM 59(11) (2010), wariant QIM | DWT Haar + SVD 4×4 podpasm LH i HL | ślepa | 8192 bity | `delta=52.0`, `seed=42` | 40,14 dB |
| DCT-STDM (`dct_stdm`) | Chen, Wornell, IEEE Trans. Inf. Theory 47(4) (2001) | DCT 8×8, pasmo zigzag 10–25 | ślepa | 4096 bitów | `delta=132.0`, `band_start=10`, `band_length=16`, `seed=42` | 40,04 dB |
| HiDDeN (`hidden`) | Zhu i in., ECCV 2018; wagi replikacji Meta (Fernandez i in., ICCV 2023) | sieć CNN, kafle RGB 64×64 | ślepa | 1024 bity (tylko Profil A) | `checkpoint=hidden_replicate.pth`, `strength=1.0`, `device=cpu` | 40,05 dB |

Źródła: pojemności i parametry – [D lsb], [D dct], [D dwt], [D dwt_dct], [D dwt_svd], [D dct_stdm], [D hidden] oraz `manifest.json` sesji [S1]; PSNR kalibracji LSB, DCT-RDH, DWT, DWT-DCT, DWT-SVD po etapie `19.0a` – [J 2026-11-29 · 19.0a]; DCT-STDM – [J 2026-11-26 · 12.2]; HiDDeN – [J 2026-11-20 · kalibracja strength]. Wartości DCT-STDM i HiDDeN zmierzono przed `19.0a`; HiDDeN pracuje na RGB i zmiana pomostu go nie dotyczy [D hidden].

### 4.2. LSB – punkt odniesienia (Bamatraf i in. 2010)

* **Mapowanie:** siatka pikseli nośnych z rys. 3 artykułu (start `y = 200, x = 1`, skok 5) → `_carrier_pixels`; bit `2k` zastępuje 4. LSB, bit `2k+1` – 3. LSB piksela `k` → `_write_bit_plane`; ekstrakcja z rys. 4 → `_read_bit_plane` [D lsb].
* **Odstępstwa:** pominięty 10-bitowy nagłówek długości (długość daje kontrakt), ekstrakcja z tą samą sekwencją współrzędnych co osadzanie (pseudokod rys. 4 pomija przejście wiersza), indeksy MATLAB przeliczone na NumPy [D lsb], [J 2026-11-18 · lsb_plugin].
* **Zniekształcenie:** dla losowych bitów `E[ΔY²] = 0,5·4² + 0,5·8² = 40` na piksel nośny, co daje 59,2 dB (Y) w Profilu A i 53,2 dB w Profilu B; artykuł podaje dla 512×512 61,1–61,8 dB przy 128 B [D lsb]. Pomiar audytu: 59,16 dB (Y) wobec modelu 59,20 dB [J 2026-11-29 · audyt backendu].
* **Rola:** metoda krucha – każda zmiana z przeniesieniem przez bit 2 przekłamuje odczyt; siła jest stała, bez kalibracji do 40 dB [D lsb].

### 4.3. DCT-RDH (Chang i in. 2007) – metoda krucha i odwracalna

* **Mapowanie:** podział Y na bloki 8×8, permutacja bloków `seed`, DCT (równ. 1), kwantyzacja tablicą z rys. 2 × `quant_scale`; zbiory R_i jako przekątne od najwyższej częstotliwości; warunki A/B/C (równ. 4–6); osadzanie w ciągu zer `b_i ≥ 2` (równ. 3); ekstrakcja regułami 1–6 z §3.2 [D dct]. Logikę sprawdzono na przykładzie z rys. 7 i tab. 1 artykułu [J 2026-11-18 · dct_plugin].
* **Odstępstwa:** kwantowane są tylko pozycje pierwszych `num_sets` zbiorów (pełna kwantyzacja JPEG sama obniżyłaby PSNR poniżej 40 dB); `num_sets = 2` zamiast L = 9 (L = 9 daje w artykule PSNR < 30 dB); kompensacja obcinania przesunięciem DC; procedura odtwarzania nośnika (§3.3) pominięta, bo kontrakt jej nie ma [D dct].
* **Problem i poprawka:** BER 0,02–0,04 bez ataku niezależnie od siły – ±1 osadzone w płaskich nasyconych blokach traciło połowę amplitudy po `np.clip`; po kompensacji BER = 0, koszt ok. 2 dB PSNR [J 2026-11-18 · dct BER bez ataku].
* **Kalibracja `quant_scale`** (przed `19.0a`): 0,46 → 42,31 dB; 0,65 → 40,28; 0,70 → 39,97; 0,75 → 39,65; 1,00 → 37,72 dB; przyjęto 0,7 – mnożnik z artykułu [J 2026-11-18 · kalibracja quant_scale].
* **Rola:** algorytm odwracalnego ukrywania danych w obrazach skompresowanych, z założenia kruchy: zmiana statusu ciągu zer jednego zbioru przesuwa wszystkie kolejne bity [D dct]. W porównaniu z DCT-STDM na 5 obrazach `classic` DCT-RDH ma próg „wszystko albo nic” między JPEG q60 (BER 0,0006) a q50 (0,124), a dla szumu σ = 5 BER 0,070 [J 2026-11-26 · 12.3]. Pełni rolę kruchego odniesienia w dziedzinie DCT, a odporną metodą DCT jest DCT-STDM [J 2026-11-26 · 12.3].

### 4.4. DWT (Kundur, Hatzinakos 1998)

* **Mapowanie:** 3-poziomowa DWT `db5`; trójki (h, v, d) pozycji; sortowanie (równ. 1); szerokość przedziału `Δ = (f_k3 − f_k1)/(2Q − 1)` (równ. 2); przesunięcie środkowego współczynnika do węzła o parzystości bitu; ekstrakcja przez parzystość najbliższego węzła i głosowanie większościowe po poziomach [D dwt]. Zgodność z §2.2 i §4 artykułu potwierdzono porównaniem z tekstem [J 2026-11-19 · weryfikacja wtyczek].
* **Odstępstwa:** klucz jako permutacja na każdym poziomie (każdy poziom niesie komplet bitów; umożliwia tryb `coarsest`); Q = 3 zamiast 4; brak kompensacji obcinania [D dwt].
* **Kalibracja `q`** (przed `19.0a`): 2 → 35,49 dB; 3 → 39,74; 4 → 42,46; 5 → 44,42 dB; przyjęto 3 [J 2026-11-18 · kalibracja q].
* **Własność:** margines Δ/2 zależy od lokalnego kontrastu trójki; na poziomie 1 aż 62% pozycji ma Δ < 1, a głosy z Δ < 0,5 mylą się w 48–49% [J 2026-11-18 · dwt BER profil B]. Profil A ma 84 głosy na bit, Profil B – 21 [D dwt].
* **Tryb `coarsest`:** obniża średni BER na 6 obrazach po JPEG z 0,29 do 0,10 i po rozmyciu z 0,29 do 0,07 kosztem BER 0,005 bez ataku [D dwt]; nie został domyślnym, bo w Profilu B daje BER bez ataku 0,0017–0,070 [J 2026-11-29 · etap 0 poprawek poaudytowych].

### 4.5. DWT-DCT (Singh 2017)

* **Mapowanie:** DWT Haar 1 poziomu, DCT 8×8 podpasma aproksymacji; modulacja `f' = f + α·f·w(k)` (równ. 11); odczyt `w = sgn((f' − f)/(α·f))` z `f` oryginalnego nośnika (równ. 12) → wtyczka nieślepa [D dwt_dct].
* **Odstępstwa:** ścieżka obrazowa artykułu (SVD znaku) wymaga do ekstrakcji `U_w`, `V_w` znaku – zakazanych danych z ładunku – więc bity osadzane są regułą ścieżki tekstowej (11)–(12); SVD po ortonormalnej DCT sprowadzałoby schemat do DWT-SVD (wartości osobliwe `C·A·Cᵀ` = wartości osobliwe `A`); nośniki to N największych |f| średniego pasma (`u + v ∈ [3, 6]`) [D dwt_dct], [J 2026-11-18 · dwt_dct_plugin].
* **Problemy i poprawki:** reguła w każdym bloku dawała BER 0,13 (w płaskich blokach `f ≈ 0`) – wybór globalny największych |f| dał BER 0 [J 2026-11-18 · dwt_dct reguła (11)]; strefa martwa zaokrąglenia (zmiana c < 4 znika po zaokrągleniu) – próg `min_change = 8`, przy którym BER Profilu B na obrazach deweloperskich spadł do 0 kosztem ≤ 0,2 dB [J 2026-11-18 · dwt_dct profil B].
* **Kalibracja `alpha`** (przed `19.0a`): 0,18 → 41,43 dB; 0,20 → 40,61; 0,21 → 40,21; 0,22 → 39,85; 0,25 → 38,82 dB; przyjęto 0,21 [J 2026-11-18 · kalibracja alpha].

### 4.6. DWT-SVD (Lai, Tsai 2010, wariant ślepy QIM)

* **Mapowanie:** DWT Haar 1 poziomu, SVD bloków 4×4 podpasm LH i HL (równ. 1), podział ładunku na połowy W¹ i W²; kwantyzacja QIM największej wartości osobliwej z krokiem Δ zamiast addytywnego `S + α·W` (równ. 2); odczyt parzystości `round(2·S*[0]/Δ)` [D dwt_svd].
* **Odstępstwa:** wariant addytywny wymaga do ekstrakcji `U_W`, `V_W` z SVD macierzy zależnej od ładunku – zakazanych danych pomocniczych; SVD bloków 4×4 zamiast całego podpasma (256 wartości osobliwych to mniej niż 1024 bity); wymuszenie `S'[0] ≥ S[1]`; kompensacja obcinania przesunięciem bloków 8×8 [D dwt_svd].
* **Problem i poprawka:** BER 0,0166 bez ataku przy Δ = 96 przez 897 pikseli poza [0, 255] po IDWT; kompensacja daje BER 0 kosztem ok. 4 dB PSNR (44,47 → 40,40 dB na Y przy Δ = 52) [J 2026-11-18 · dwt_svd BER], [J 2026-11-18 · dwt_svd koszt kompensacji].
* **Kalibracja `delta`** (przed `19.0a`): 40 → 42,57 dB; 44 → 41,70; 48 → 40,96; 52 → 40,18; 56 → 39,45; 64 → 38,16; 96 → 34,09 dB; przyjęto 52 [J 2026-11-18 · kalibracja delta].
* **Własność QIM:** brak niezmienniczości względem skalowania amplitudy – rozmycie 3×3 tłumi S[0] o czynnik 0,31–0,44 (mediana), co w gładkich obszarach zamienia węzły Δ/2 i Δ, stąd BER powyżej 0,5 (0,747 na `4.2.01_splash`) [D dwt_svd], [J 2026-11-26 · 11.2(2) anomalia gaussian_blur].

### 4.7. DCT-STDM (Chen, Wornell 2001) – odporny algorytm z celu 13

* **Wybór:** wariant A planu – STDM (§V-B artykułu) w średnim paśmie bloków 8×8 DCT kanału Y; implementacja zlecona zewnętrznemu inżynierowi na podstawie pakietu `plugin.md`, `projekt.md`, `plugins/plugin_template.py`, `test.py`, `test_plugin.py`, co było jednocześnie testem zasad tworzenia wtyczek [J 2026-11-26 · 12.1].
* **Mapowanie:** rzut `x̃ = xᵀv` (równ. 6) → `_project`; dither `d[0] ~ U[−Δ/2, Δ/2)`, `d[1] = d[0] ± Δ/2` → `_dither`; `s̃ = q(x̃ + d(m)) − d(m)` (równ. 27) → `_quantize_projections`; `s = x + (s̃ − x̃)·v` (równ. 7) → `_reconstruct_band`; dekoder minimalnej odległości → `_decode_projections` [D dct_stdm], [J 2026-11-26 · 12.2 przegląd kodu].
* **Odstępstwa:** wektor hosta to pasmo zigzag 10–25 DCT 8×8 (artykuł nie wskazuje transformaty); `v` i dither osobne dla bloku; brak kodowania korekcyjnego; kompensacja obcinania (POCS) zachowująca rzut `s̃` [D dct_stdm].
* **Zniekształcenie:** `MSE = Δ²/(12·64)` na piksel bloku nośnego niezależnie od treści [D dct_stdm]; audyt: PSNR_Y 40,46 / 34,46 dB (Profil A / B) wobec teorii 40,59 / 34,57 dB [J 2026-11-29 · audyt backendu].
* **Kalibracja `delta`:** 128 → 40,30 dB; 132 → 40,04 dB (SSIM 0,9555); 136 → 39,79 dB; BER bez ataku 0 [J 2026-11-26 · 12.2].
* **Odbiór:** `test_plugin.py` – „PRZYJĘTO” bez zmian w pliku; `embed()` 5 ms (A), `extract()` 2 ms [J 2026-11-26 · 12.2]. Wtyczka pozostała w `workspace/plugins/` jako demonstracja Plug and Play [J 2026-11-26 · 12.1].

### 4.8. HiDDeN (dodatek D3)

* **Wagi własne (wynik negatywny):** HiDDeN-64 trenowany 400 epok na 8000/1000 obrazach COCO (10,7 h na RTX 3050) osiągnął BER walidacji 0,293 bez ataku i na `src/example.png` PSNR 35,31 dB przy BER 0,156 [J 2026-11-19 · pełny trening HiDDeN-64]; dotrenowanie bez warstwy Crop dało tylko niewielką poprawę (BER walidacji 0,293 → 0,282) [J 2026-11-19 · test hipotezy Crop].
* **Wagi Meta (domyślne):** `hidden_replicate.pth` (48 bitów, licencja CC-BY-NC); Profil A przez 64 kafle 64×64 po 48 bitów = 3072 miejsca, czyli 1024 bity × 3 kopie; odczyt przez sumę logitów kopii (na 6 obrazach przy `strength` 1,0 BER 0,109 wobec 0,151 dla głosowania twardego) [J 2026-11-20 · integracja wag Meta]. Profil B odrzucony (kafle 32×32: BER 0,298 przy 40,7 dB) [J 2026-11-20 · integracja wag Meta].
* **Kalibracja `strength`** (`src/example.png`, logo): 1,0 → 40,05 dB, BER 0,043 (przyjęte dla porównania przy równym PSNR); 1,25 → 38,13 dB, 0,027; 1,5 → 36,55 dB, 0,0127; 2,0 → 34,12 dB, 0,0039; 2,5 → 32,22 dB, 0,0029 [J 2026-11-20 · kalibracja strength].
* **Odstępstwa:** architektura Meta (GELU, tanh, 8 bloków dekodera, `L = 48`, tłumienie JND), kafle czterokrotnie mniejsze niż obrazy treningowe, parametr `strength` spoza artykułu [D hidden].

---

## 5. Decyzje projektowe i poprawki poaudytowe

### 5.1. Decyzje projektowe

| Obszar | Decyzja | Uzasadnienie | Źródło |
|---|---|---|---|
| Metryki | PSNR = `inf` przy MSE = 0; odchylenie próbkowe `ddof = 1`; próg BER 0,01 dla `none` i 0,15 po ataku | obrazy zbioru są próbą; wiersz `none` jest kontrolą poprawności metody | [J 2026-11-18 · core/metrics.py] |
| Progi jakości | kontrola SSIM ≥ 0,95 i PSNR 40 ± 1 dB tylko dla profilu kalibracji A | Profil B osadza 4× więcej bitów, co daje ok. −6 dB (DCT B: 34,37 dB, SSIM 0,9297) | [J 2026-11-18 · progi jakości 4.1a] |
| Pojemność | `effective_capacity_bits()` instancji zamiast stałej z `PLUGIN_CONFIG` | DWT z `level=4` liczył BER na 4096 bitach, z których 3072 były dopełnieniem (BER ≈ 0,375 bez ataku) | [J 2026-11-25 · 9.1(1)] |
| FPR, wtyczki nieślepe | referencją jest sąsiedni nieznakowany nośnik | własny nośnik daje sztuczny wektor stały (DWT-DCT: 1024 zera, BER 0,620, NCC 0) | [J 2026-11-25 · 9.3(2)] |
| FPR, referencja | `P_fa` dokładnie na liczbach całkowitych, wynik jako `log10` | `scipy` zwraca `−inf` poniżej zakresu `float` (K = 4096: 10^−483) | [J 2026-11-25 · 9.3(1)] |
| Kompromis | równe ważenie kategorii ataków, osobne agregaty rodzin klasycznej i DL | przebieg wielu wariantów jednego ataku nie dominuje średniej; ranking nie zależy od składu sesji (WAVES raportuje rodziny osobno) | [A02 §3] |
| `dl_regen` | Regen-VAE `bmshj2018-factorized` | model domyślny w kodzie WAVES; dyfuzja i KL-VAE odrzucone ze względu na rozmiar i czas na CPU | [J 2026-11-26 · plan 10.1] |
| `dl_adv` | różniczkowalne odpowiedniki ekstraktorów (BPDA) i zamortyzowany generator | wtyczki NumPy nie przepuszczają gradientu; PGD dla każdego obrazu kosztuje ok. 19 s na obraz na CPU; transfer z dekodera HiDDeN słaby | [J 2026-11-26 · D4.1 projekt] |
| `dl_adv`, kalibracja | λ = (SSIM 3, BER 4, NCC 1, nasycenie 1), ε_train dyskretne {2, 4, 6, 8} | wybór na 400 obrazach walidacji przy ε = 4: ΔBER +0,1015 przy SSIM 0,9775; λ1 = 1 odrzucone (SSIM < 0,95), λ1 = 10 – atak słaby | [J 2026-11-28 · D4.4] |
| HiDDeN | wagi Meta zamiast własnych | przy ok. 35 dB BER 0,019 wobec ok. 0,28 dla wag własnych | [J 2026-11-20 · test wag Meta] |
| D1, kod | kod powtórzeniowy z głosowaniem, remis rozstrzyga kopia pierwsza | powtórzenie chroni monotonicznie do BER kanału 0,5, BCH zawodzi powyżej 0,1 (Darbon i in. 2001); `P_rep(p, 2m) = P_rep(p, 2m − 1)` | [J 2026-11-28 · D1 kod nadmiarowy] |
| D1, długość | domyślne `L = 64` | w Profilu A (r = 16) `P(exact)` = 0,998 przy BER kanału 0,1; `L = 256` daje 0,001 | [J 2026-11-28 · D1 próg weryfikacji] |
| DCT-STDM | wtyczka użytkownika w `workspace/plugins/` | demonstracja integracji zewnętrznego algorytmu | [J 2026-11-26 · 12.1] |
| Benchmark `19.1` | wersja pośrednia ok. 12 GB (7 sesji) zamiast 15 sesji 25–30 GB; logo w sesjach ze znakiem, `random` tylko w FPR | sesje dobrane do celu pracy; logo pozwala ocenić znak wzrokowo | [J 2026-11-29 · 19.1] |

### 5.2. Poprawki krytyczne (cel 9)

* **Paradoks `passed`** – patrz 3.6 [J 2026-11-25 · 9.2(1)].
* **NCC wycentrowane** – patrz 3.5 [J 2026-11-25 · 9.2(2)].
* **Walidacja wejścia:** logo RGBA kompozytowane na białym tle, `NaN`/`inf` i wartości spoza `PARAM_RANGES` odrzucane także przy bezpośrednim wywołaniu ataku, pierwszeństwo wtyczki bazowej nad duplikatem [J 2026-11-25 · 9.1(2)–(3)], [J 2026-11-25 · 9.1(4)], [J 2026-11-25 · 9.1(5)].
* **Ujednolicenie `test.py`** z funkcjami `core` (te same bity, metryki i walidacja parametrów) [J 2026-11-25 · 9.2(3)].

### 5.3. Audyt backendu i poprawki poaudytowe (2026-11-29)

Audyt potwierdził poprawność progów `τ_L`, `log10 P_fa`, `P_rep`, przedziałów Wilsona i t-Studenta oraz odtworzył 330 wierszy sesji `classic_A_compare` z różnicą 0 w PSNR, SSIM, BER i NCC [J 2026-11-29 · audyt backendu]. Wykazał trzy problemy wdrożone jako etapy `19.0a–c` przed benchmarkiem:

| Etap | Problem | Poprawka | Skutek |
|---|---|---|---|
| `19.0a` | scalanie `Y'` przez `cv2.COLOR_YCrCb2RGB` ponownie kwantowało chrominancję (samo przejście RGB → YCbCr → RGB: PSNR 52,1–52,9 dB) i obcinało piksele poza gamą (BER bez ataku LSB 0,0234 na `4.2.07_peppers`) | scalanie addytywne `RGB + δY` z korektą gamy (POCS) | BER bez ataku 0 dla wszystkich wtyczek w Profilu A; PSNR LSB 52,52 → 58,97 dB, DWT-SVD 42,90 → 43,26 dB (średnia 8 obrazów) |
| `19.0b` | `NCC ≥ 0,85` odpowiadał `BER ≲ 0,077` i zastępował próg BER (146 wierszy z BER ≤ 0,15 i NCC < 0,85) | `NCC_MIN = 1 − 2·BER_MAX_ATTACKED = 0,70` | w sesji `classic_A_compare` `passed` 114 → 128 przy niezmienionych metrykach |
| `19.0c` | `FPR ≤ 0,1%` przy `N_neg = 100` oznacza zero alarmów; górna granica 95% to 3,7% | granica Wilsona w komórce FPR, notka o regule trzech | komórka `0,000 (≤ 0,037)` dla 0/100 |

Źródła: [J 2026-11-29 · audyt backendu], [J 2026-11-29 · 19.0a], [J 2026-11-29 · 19.0b], [J 2026-11-29 · 19.0c].

Odrzucone propozycje: kalibracja siły osobno dla każdego obrazu (łamie grupowanie wyników po `params`), tryb DWT `coarsest` jako domyślny (Profil B bez ataku BER 0,0017–0,070), przeprojektowanie kompensacji DWT-SVD, zmiana SSIM na wariant Wanga (wymagałaby ponownego treningu `dl_adv`) [J 2026-11-29 · etap 0 poprawek poaudytowych]. Sesje sprzed `19.0a` usunięto z `workspace/saved/`; ich liczby pozostały w dzienniku [J 2026-11-29 · 19.1].

---

## 6. Ograniczenia

### 6.1. Wykluczenie znakowania widocznego (`Visible/`)

Katalog literatury `Visible/` zawiera prace o znakowaniu widocznym (m.in. praca Tsaia o metodzie COCOA – „A visible watermarking algorithm based on the content and contrast aware (COCOA) technique” – oraz „A contrast-sensitive visible watermarking scheme”; specyfikacja wymienia też prace Huanga i Wu oraz Braudawaya). Znakowanie widoczne jest poza zakresem implementacji i benchmarku [A01 §4.7], ponieważ:

* cel pracy i progi `PSNR ≥ 38 dB`, `SSIM ≥ 0,95` dotyczą znakowania niewidocznego; znak widoczny z definicji narusza te progi, więc kolumna `passed` nie miałaby sensu [A01 §4.7];
* protokół mierzy odzyskanie ładunku bitowego (BER, NCC, FPR), a znak widoczny służy oznaczeniu własności w treści obrazu, a jego odporność to odporność na usunięcie, nie na przekłamanie bitów;
* prace z `Visible/` służą wyłącznie jako kontekst taksonomiczny [A01 §4.7].

Wtyczka użytkownika COCOA w `workspace/plugins/` (poza Gitem) była użyta w przebiegu kontrolnym podpisu D1 [J 2026-11-29 · 17.5], ale nie należy do zestawu 7 algorytmów benchmarku [J 2026-11-29 · 19.1].

### 6.2. Ataki geometryczne i ograniczenia metryk

* Żadna metoda nie ma mechanizmu resynchronizacji; `rotation` i `cropping` z obszarem są testem obciążeniowym bez synchronizacji [A01 §4.3]. Synchronizacja geometryczna jest poza zakresem [A01 §4.7].
* `attack_psnr` i `attack_ssim` porównują piksele w tych samych współrzędnych, więc dla `rotation`, `scaling` i `cropping` obejmują przesunięcie treści, a nie tylko degradację widoczną dla oka; porównuje się je w obrębie jednego rodzaju ataku [A03 §3.1]. Przykład: `cropping` z wyzerowanym brzegiem 10% ma średnio `attack_psnr` 15,30 dB przy BER 0,006–0,080 metod klasycznych [S1].
* Szum `gaussian_noise` dodawany jest niezależnie do kanałów RGB, więc w kanale Y ma mniejsze odchylenie (σ = 5 w RGB to σ_Y = 3,35) [J 2026-11-29 · audyt backendu].
* SSIM projektu nie jest wprost porównywalny z tabelami literatury (okno 7×7 zamiast Gaussa 11×11) [J 2026-11-29 · 19.0b].
* PSNR i SSIM liczone są na RGB; dla wtyczek „Grayscale” zmienia się tylko luminancja [A03 §3.1].

### 6.3. Statystyka i kalibracja

* Przy 100 obrazach nieznakowanych zero fałszywych alarmów daje górną granicę 95% FPR równą 3,7%; potwierdzenie `α = 0,1%` wymaga ok. 3000 obrazów [J 2026-11-29 · 19.0c]. Empiryczny próg `τ*` z 100 obrazów jest progiem empirycznym, a progiem odniesienia pozostaje próg dwumianowy [A03 §3.1].
* Kalibracja 40 ± 1 dB dotyczy jednego obrazu (`src/example.png`); na innych obrazach PSNR metod adaptacyjnych względem treści rozkłada się szeroko (rozdział 8.2) [J 2026-11-29 · audyt backendu].
* Każda konfiguracja ma jeden klucz (`seed = 42`) i jedną realizację ataków losowych (`seed = 42`) [S1].
* Obrazy BOWS2 są powiększone z 256×256, więc porównywalność z pracami na BOWS2 512×512 jest ograniczona [J 2026-11-26 · D4.1 rozmiar BOWS2].
* Ładunek 1024 bitów jest znacznie większy niż typowe 64 bity w zastosowaniach DRM, co obniża odporność wszystkich metod w jednakowym stopniu [A01 §4.7].

### 6.4. Metody DL

* HiDDeN obsługuje tylko Profil A i przy 40 dB ma niezerowy BER bez ataku, więc wiersze z atakiem nie przechodzą warunku spójności bazowej [A03 §3.2], [S1].
* `dl_adv` jest skuteczny głównie wobec DWT; dla 3 z 4 wtyczek wyroczni nie osiąga BER = 0,5 (wynik częściowo negatywny), a wobec DCT-STDM przy ε ≤ 4 nie może zmienić bitu bez znajomości klucza (granica analityczna Δ/4 = 33 > 8ε) [J 2026-11-28 · D4.4], [J 2026-11-26 · D4.1 granice wykonalności].
* Poza zakresem pozostają ciężkie ataki DL (regeneracja dyfuzyjna, KL-VAE), ataki adwersarialne optymalizowane dla każdego obrazu i ataki zapytaniowe, a także ataki kryptograficzne i protokołowe, druk–skan, pełny kanał zrzutu ekranu i subiektywna ocena jakości [A01 §4.7].

### 6.5. Odtwarzalność

Do dokładnego odtworzenia sesji potrzebne są pliki spoza Gitu: `workspace/plugins/dct_stdm_plugin.py`, `workspace/payloads/verified_badge_32.png` (logo `src/logo.png` w Profilu A różni się od niego w 2 z 1024 bitów), zbiory obrazów i wagi DL [J 2026-11-29 · 19.2]. Wynik ataku DL na CPU i GPU może różnić się o pojedyncze poziomy jasności [J 2026-11-26 · 10.1 TF32].

---

## 7. Odtworzenie eksperymentów

Polecenia uruchamia się z katalogu głównego repozytorium.

**Krok 1 – środowisko** (Python 3.12):

```bash
python3.12 -m venv .venv              # Windows: py -3.12 -m venv .venv
source .venv/bin/activate             # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

**Krok 2 – dane i wagi.** Zbiór `workspace/datasets/BOWS2/cover/`, folder `workspace/datasets/classic/` i plik `workspace/payloads/verified_badge_32.png` pochodzą z wydania WMBench. Podzbiór testowy:

```bash
python -c "import os, shutil; src = 'workspace/datasets/BOWS2/cover'; dst = 'workspace/datasets/bows2_100'; os.makedirs(dst, exist_ok=True); [shutil.copy2(os.path.join(src, n), dst) for n in sorted(os.listdir(src))[:100]]"
```

Wagi `hidden_replicate.pth` i `bmshj2018-factorized-prior-3-5c6f152b.pth.tar` pobiera się i weryfikuje sumą SHA-256 według sekcji „Wagi modeli DL” w `README.md`; `dl_adv_generator.pt` jest w repozytorium.

**Krok 3 – wtyczka DCT-STDM i kontrola wtyczek:**

```bash
python -m cli.cli_app import --plugin <ścieżka>/dct_stdm_plugin.py
python -m cli.cli_app plugins
pytest tests/
python agents/tool/check_plugins.py --calibration
```

**Krok 4 – siedem sesji `19.1` z presetów** (każda: analiza, zapis w `workspace/saved/`, raport PDF):

```bash
mkdir -p raporty
for name in bows100_A_compare_all7_logo bows100_B_compare_classic6_logo bows100_A_attack-sweep_robust4_logo \
            bows100_A_plugin-sweep_stdm-svd-dwtdct_logo bows100_A_fpr_all7_rand42 bows100_A_fpr_all7_sha3L64 \
            classic5_A_compare_all7_logo; do
  python -m cli.cli_app preset run "$name"
  python -m cli.cli_app session save "$name" --overwrite
  python -m cli.cli_app report --session "$name" --pdf "raporty/$name.pdf"
done
```

**Równoważne komendy jawne** (rozwijają się do tych samych wtyczek, parametrów i ataków co `manifest.json` sesji [S1]–[S7]; po każdej komendzie `session save <nazwa> --overwrite`):

```bash
# S1: bows100_A_compare_all7_logo (dla S7 folder workspace/datasets/classic)
python -m cli.cli_app benchmark workspace/datasets/bows2_100 --profile A --payload logo --logo workspace/payloads/verified_badge_32.png \
  -p lsb -p dct -p dwt -p dwt_dct -p dwt_svd -p dct_stdm -p hidden \
  -a jpeg:quality=75 -a gaussian_noise:sigma=5 -a salt_pepper:amount=0.01 -a gaussian_blur:kernel=3 -a median:kernel=3 \
  -a rotation:angle=5 -a scaling:factor=0.5 -a cropping:fraction=0.1 -a dl_regen:quality=3 -a dl_adv:epsilon=4

# S2: bows100_B_compare_classic6_logo
python -m cli.cli_app benchmark workspace/datasets/bows2_100 --profile B --payload logo --logo src/logo.png \
  -p lsb -p dct -p dwt -p dwt_dct -p dwt_svd -p dct_stdm \
  -a jpeg:quality=75 -a gaussian_noise:sigma=5 -a salt_pepper:amount=0.01 -a gaussian_blur:kernel=3 -a median:kernel=3 \
  -a rotation:angle=5 -a scaling:factor=0.5 -a cropping:fraction=0.1 -a dl_regen:quality=3 -a dl_adv:epsilon=4

# S3: bows100_A_attack-sweep_robust4_logo
python -m cli.cli_app benchmark workspace/datasets/bows2_100 --profile A --payload logo --logo workspace/payloads/verified_badge_32.png \
  -p dct_stdm -p dwt_svd -p dwt_dct -p dwt \
  -a jpeg:quality=10..90..20 -a gaussian_noise:sigma=2..20..6 -a rotation:angle=1..13..4 -a scaling:factor=0.25..0.85..0.2

# S4: bows100_A_plugin-sweep_stdm-svd-dwtdct_logo
python -m cli.cli_app benchmark workspace/datasets/bows2_100 --profile A --payload logo --logo workspace/payloads/verified_badge_32.png \
  -p dct_stdm:delta=72..192..30 -p dwt_svd:delta=22..82..15 -p dwt_dct:alpha=0.07..0.35..0.07 \
  -a jpeg:quality=75 -a gaussian_noise:sigma=5 -a gaussian_blur:kernel=3 -a dl_regen:quality=3

# S5: bows100_A_fpr_all7_rand42
python -m cli.cli_app fpr workspace/datasets/bows2_100 --profile A --payload random --seed 42 \
  -p lsb -p dct -p dwt -p dwt_dct -p dwt_svd -p dct_stdm -p hidden

# S6: bows100_A_fpr_all7_sha3L64
python -m cli.cli_app fpr workspace/datasets/bows2_100 --profile A --payload signature \
  --text "WATERapp – podpis testowy 2026" --signature-bits 64 \
  -p lsb -p dct -p dwt -p dwt_dct -p dwt_svd -p dct_stdm -p hidden
```

**Krok 5 – przegląd wyników:**

```bash
python -m cli.cli_app report --session bows100_A_compare_all7_logo
python -m cli.cli_app report --session bows100_A_compare_all7_logo --compare bows100_B_compare_classic6_logo
python -m streamlit run gui/app.py        # zakładka Analiza, wybór sesji zapisanej
```

**Opcjonalnie – modele DL.** Wagi własne HiDDeN: `python -m training.train_hidden --data workspace/datasets/coco9k` (`--resume` wznawia przerwany trening). Generator `dl_adv` powstał w `training/adversarial_env.py` (trening ok. 3 h 25 min na RTX 3050, metadane checkpointu zawierają listy plików treningowych z SHA-256) [J 2026-11-28 · D4.4].

Czasy i rozmiary przebiegów `19.1` (ataki DL na GPU RTX 3050, HiDDeN na CPU): S1 1366 s i 3,5 GB; S2 830 s i 3,1 GB; S3 819 s i 3,4 GB; S4 905 s i 3,5 GB; S5 49 s i 50 MB; S6 48 s i 50 MB; S7 73 s i 180 MB; razem ok. 67 min i 14 GB [J 2026-11-29 · 19.1].

---

## 8. Analiza wyników statystycznych ze 100 obrazów

### 8.1. Przegląd sesji

| Sesja | Obrazy | Warianty wtyczek | Warianty ataków + `none` | Wiersze |
|---|---|---|---|---|
| [S1] porównanie 7 algorytmów, Profil A | 100 | 7 | 10 + 1 | 7700 |
| [S2] porównanie 6 algorytmów, Profil B | 100 | 6 | 10 + 1 | 6600 |
| [S3] przebieg parametru ataku | 100 | 4 | 17 + 1 | 7200 |
| [S4] przebieg siły osadzania | 100 | 15 | 4 + 1 | 7500 |
| [S5] plan FPR, ładunek `random` | 100 | 7 | – | 700 (`fpr_results.csv`) |
| [S6] fałszywa weryfikacja podpisu | 100 | 7 | – | 700 + 700 (`signature_results.csv`) |
| [S7] sesja pokazowa `classic` | 5 | 7 | 10 + 1 | 385 |

Źródło: `manifest.json` i pliki wyników sesji [S1]–[S7]; liczby wierszy także [J 2026-11-29 · 19.1]. Wszystkie przebiegi zakończyły się kodem 0 bez wpisów w `app_errors.jsonl` [J 2026-11-29 · 19.1].

### 8.2. Niewidoczność i koszt osadzania (Profil A)

| Algorytm | PSNR [dB] średnia ± sd | PSNR min–max | SSIM średnia (min) | BER bez ataku: średnia (maks.) | `passed` bez ataku | `embed` / `extract` [ms] |
|---|---|---|---|---|---|---|
| LSB | 57,87 ± 0,47 | 55,85–59,62 | 0,9995 (0,9982) | 0 (0) | 100/100 | 0,3 / 0,1 |
| DCT-RDH | 39,27 ± 3,32 | 32,94–51,61 | 0,9869 (0,9756) | 0 (0) | 59/100 | 21,1 / 8,6 |
| DWT | 40,55 ± 4,18 | 34,43–53,21 | 0,9855 (0,9701) | 0,0036 (0,2275) | 59/100 | 25,1 / 17,5 |
| DWT-DCT | 43,39 ± 3,95 | 38,22–53,57 | 0,9961 (0,9881) | 0,0000 (0,0020) | 100/100 | 11,7 / 12,7 |
| DWT-SVD | 42,87 ± 2,41 | 37,31–47,51 | 0,9759 (0,9218) | 0 (0) | 91/100 | 15,5 / 9,2 |
| DCT-STDM | 40,28 ± 0,26 | 39,24–40,71 | 0,9692 (0,9259) | 0 (0) | 87/100 | 6,1 / 2,7 |
| HiDDeN | 40,28 ± 2,48 | 36,56–47,29 | 0,9819 (0,9368) | 0,0858 (0,3457) | 1/100 | 270,2 / 394,8 |

Źródło: wiersze `attack = none` sesji [S1]; czasy to pojedyncze wywołania na CPU.

**Przyczyny niezaliczenia wiersza `none`** [S1]: DCT-RDH – PSNR < 38 dB na 41 obrazach; DWT – PSNR < 38 dB na 39 obrazach i BER > 0,01 na 2; DWT-SVD – PSNR < 38 dB na 2 i SSIM < 0,95 na 8; DCT-STDM – SSIM < 0,95 na 13; HiDDeN – BER > 0,01 na 98 obrazach. Ograniczenie wynika więc głównie z progów jakości, a nie z błędów odczytu: BER bez ataku jest zerowy dla LSB, DCT-RDH, DWT-SVD i DCT-STDM na wszystkich 100 obrazach, a DWT-DCT ma jeden obraz z BER 0,0020 [S1].

**Kalibracja a zbiór BOWS2.** Średni PSNR na `bows2_100` odbiega od kalibracji 40 ± 1 dB z `src/example.png` dla DWT-DCT (43,39 dB) i DWT-SVD (42,87 dB) [S1], co zapowiadał audyt (na obrazach `classic` przed `19.0a` od 40,26 dB dla DCT-STDM do 42,90 dB dla DWT-SVD) [J 2026-11-29 · audyt backendu]. Rozrzut między obrazami zależy od adaptacji siły do treści: korelacja rang Spearmana PSNR z średnim modułem gradientu luminancji nośnika wynosi −0,96 dla DWT, −0,93 dla DCT-RDH i HiDDeN, −0,88 dla DWT-DCT, +0,65 dla DWT-SVD oraz −0,07 (p = 0,51) dla DCT-STDM [S1], [J 2026-11-29 · 19.3]. Zgadza się to z mechanizmami z docstringów: w DWT szerokość przedziału rośnie z kontrastem trójki, w DWT-DCT zmiana jest proporcjonalna do |f|, w HiDDeN maska JND zależy od luminancji i kontrastu, w DWT-SVD bity w gładkich obszarach trafiają na węzły Δ/2 i Δ (większa zmiana), a DCT-STDM ma zniekształcenie `Δ²/(12·64)` niezależne od nośnika [D dwt], [D dwt_dct], [D hidden], [D dwt_svd], [D dct_stdm]. Tylko DCT-STDM zachowuje zatem kalibrację na całym zbiorze (40,28 ± 0,26 dB) [S1]. Kalibracji dla każdego obrazu nie wprowadzono, bo łamałaby grupowanie wyników po `params` [J 2026-11-29 · etap 0 poprawek poaudytowych].

### 8.3. Odporność metod klasycznych (Profil A)

Średni BER po ataku (100 obrazów; kolumny DL omawia 8.9) [S1]:

| Algorytm | JPEG 75 | szum σ = 5 | sól i pieprz 1% | rozmycie 3 | mediana 3 | obrót 5° | skala 0,5 | wycięcie 10% | `dl_regen` 3 | `dl_adv` ε = 4 |
|---|---|---|---|---|---|---|---|---|---|---|
| LSB | 0,472 | 0,408 | 0,002 | 0,470 | 0,453 | 0,497 | 0,490 | 0,016 | 0,498 | 0,481 |
| DCT-RDH | 0,000 | 0,057 | 0,408 | 0,393 | 0,459 | 0,480 | 0,445 | 0,080 | 0,477 | 0,017 |
| DWT | 0,257 | 0,158 | 0,048 | 0,328 | 0,428 | 0,501 | 0,448 | 0,006 | 0,482 | 0,476 |
| DWT-DCT | 0,000 | 0,001 | 0,070 | 0,171 | 0,180 | 0,475 | 0,304 | 0,047 | 0,186 | 0,016 |
| DWT-SVD | 0,121 | 0,000 | 0,202 | 0,641 | 0,573 | 0,499 | 0,494 | 0,065 | 0,503 | 0,001 |
| DCT-STDM | 0,000 | 0,000 | 0,060 | 0,253 | 0,389 | 0,520 | 0,455 | 0,061 | 0,488 | 0,000 |
| HiDDeN | 0,336 | 0,100 | 0,193 | 0,299 | 0,335 | 0,356 | 0,382 | 0,104 | 0,476 | 0,098 |

Liczba obrazów z `passed = True` (na 100) [S1]:

| Algorytm | JPEG 75 | szum σ = 5 | sól i pieprz 1% | rozmycie 3 | mediana 3 | obrót 5° | skala 0,5 | wycięcie 10% | `dl_regen` 3 | `dl_adv` ε = 4 |
|---|---|---|---|---|---|---|---|---|---|---|
| LSB | 0 | 0 | 100 | 0 | 0 | 0 | 0 | 100 | 0 | 5 |
| DCT-RDH | 59 | 57 | 0 | 1 | 0 | 0 | 0 | 59 | 0 | 59 |
| DWT | 0 | 20 | 53 | 0 | 0 | 0 | 0 | 59 | 0 | 0 |
| DWT-DCT | 100 | 100 | 87 | 21 | 19 | 0 | 1 | 100 | 56 | 100 |
| DWT-SVD | 82 | 91 | 0 | 0 | 0 | 0 | 0 | 91 | 0 | 91 |
| DCT-STDM | 87 | 87 | 87 | 0 | 0 | 0 | 0 | 87 | 0 | 87 |
| HiDDeN | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 1 |

Siła ataku (średnia po wszystkich wierszach ataku):

| | JPEG 75 | szum σ = 5 | sól i pieprz 1% | rozmycie 3 | mediana 3 | obrót 5° | skala 0,5 | wycięcie 10% | `dl_regen` 3 | `dl_adv` ε = 4 |
|---|---|---|---|---|---|---|---|---|---|---|
| `attack_psnr` [dB] | 32,00 | 34,30 | 24,70 | 29,73 | 28,34 | 14,33 | 27,43 | 15,30 | 27,24 | 39,49 |
| `attack_ssim` | 0,921 | 0,888 | 0,814 | 0,887 | 0,835 | 0,338 | 0,805 | 0,906 | 0,784 | 0,980 |

Źródło trzech tabel: [S1]. Łącznie zaliczono 1950 z 7000 wierszy z atakiem [S1].

**Wnioski:**

* **Kompresja i szum.** DCT-STDM, DWT-DCT i DCT-RDH przenoszą JPEG 75 bez błędów (BER 0,000), a DCT-STDM, DWT-SVD i DWT-DCT – szum σ = 5 (BER ≤ 0,001) [S1]. W tych przypadkach liczba zaliczonych obrazów jest równa liczbie zaliczonych wierszy `none` (JPEG: 87, 100, 59; szum: 87, 91, 100), więc ogranicza ją kryterium bazowe, a nie atak [S1]. DWT-SVD po JPEG 75 ma BER 0,121 i 82 zaliczone obrazy [S1].
* **Filtracja dolnoprzepustowa.** Rozmycie i mediana 3×3 niszczą znak wszystkich metod poza częściowo DWT-DCT (BER 0,171 i 0,180) [S1]. DWT-SVD ma BER powyżej 0,5 (0,641 i 0,573) przy ujemnym NCC (−0,285 i −0,157) – to opisana w 4.6 zamiana węzłów kraty QIM po stłumieniu amplitudy [S1], [D dwt_svd].
* **Sól i pieprz 1%.** Najlepiej znosi go LSB (BER 0,002), bo zmienia tylko 1% pikseli, a siatka LSB jest rzadka; DCT-RDH traci synchronizację (0,408) [S1], [D dct].
* **Geometria.** Obrót o 5° daje BER 0,475–0,520 dla wszystkich metod klasycznych, czyli odczyt losowy; HiDDeN ma 0,356 [S1]. Skalowanie 0,5 niszczy znak wszystkich metod (najlepiej DWT-DCT, 0,304) [S1]. Wycięcie z wyzerowanym brzegiem 10%, które zachowuje położenie treści, prawie nie zmienia odczytu (BER metod klasycznych 0,006–0,080), choć `attack_psnr` wynosi 15,30 dB – ilustracja zastrzeżenia z 6.2 [S1].
* **NCC** śledzi BER zgodnie z `NCC ≈ 1 − 2·BER`, np. DCT-STDM po JPEG NCC 1,000, LSB po JPEG 0,057 [S1].

### 8.4. Kompromis niewidoczność–odporność (Profil A)

| Algorytm | PSNR [dB] | `ber_mean` klasyczne [95% CI] | min–max po kategoriach | `dl_ber_mean` [95% CI] |
|---|---|---|---|---|
| DWT-DCT (nieślepa) | 43,39 | 0,156 [0,153; 0,160] | 0,000–0,475 | 0,101 [0,090; 0,112] |
| DCT-STDM | 40,28 | 0,217 [0,216; 0,219] | 0,000–0,520 | 0,244 [0,241; 0,247] |
| HiDDeN | 40,28 | 0,263 [0,252; 0,274] | 0,100–0,382 | 0,287 [0,279; 0,295] |
| DWT | 40,55 | 0,272 [0,262; 0,281] | 0,006–0,501 | 0,479 [0,466; 0,493] |
| DCT-RDH | 39,27 | 0,290 [0,287; 0,293] | 0,000–0,480 | 0,247 [0,245; 0,248] |
| DWT-SVD | 42,87 | 0,325 [0,321; 0,328] | 0,000–0,641 | 0,252 [0,250; 0,254] |
| LSB | 57,87 | 0,351 [0,349; 0,353] | 0,002–0,497 | 0,490 [0,473; 0,506] |

Źródło: scenariusz kompromisu `report_mgr` dla [S1] (8 kategorii klasycznych, 2 kategorie DL, `n = 100` obrazów).

Najniższy średni BER po atakach klasycznych ma nieślepa DWT-DCT przy najwyższym PSNR spośród metod odpornych (43,39 dB), ale korzysta z oryginalnego nośnika przy ekstrakcji [S1], [D dwt_dct]. Wśród metod ślepych najlepsza jest DCT-STDM (0,217 przy 40,28 dB), przed HiDDeN (0,263) i DWT (0,272) [S1]. DWT-SVD ma najwyższy BER wśród metod odpornych przez wynik dla rozmycia i mediany (0,641 i 0,573), choć jest najlepsza dla szumu [S1]. Przedziały ufności są wąskie (szerokość ≤ 0,022) i nie nakładają się poza parą HiDDeN–DWT [S1].

### 8.5. Profil B (4096 bitów) wobec Profilu A

| Algorytm | PSNR A → B [dB] | `passed` bez ataku A → B | `ber_mean` klasyczne A → B | JPEG 75 A → B | szum σ = 5 A → B |
|---|---|---|---|---|---|
| LSB | 57,87 → 51,74 | 100 → 100 | 0,351 → 0,352 | 0,472 → 0,471 | 0,408 → 0,396 |
| DCT-RDH | 39,27 → 33,38 | 59 → 4 | 0,290 → 0,287 | 0,000 → 0,000 | 0,057 → 0,059 |
| DWT | 40,55 → 40,57 | 59 → 41 | 0,272 → 0,330 | 0,257 → 0,366 | 0,158 → 0,265 |
| DWT-DCT | 43,39 → 40,95 | 100 → 72 | 0,156 → 0,176 | 0,000 → 0,002 | 0,001 → 0,003 |
| DWT-SVD | 42,87 → 36,60 | 91 → 24 | 0,325 → 0,323 | 0,121 → 0,121 | 0,000 → 0,000 |
| DCT-STDM | 40,28 → 34,36 | 87 → 0 | 0,217 → 0,209 | 0,000 → 0,000 | 0,000 → 0,000 |

Źródło: [S1] i [S2] (scenariusz kompromisu i średnie wierszy `none`, `jpeg`, `gaussian_noise`).

* Metody oznaczające tylko bloki niosące bity tracą ok. 6 dB (DCT-RDH, DWT-SVD, DCT-STDM, LSB), zgodnie z czterokrotnym wzrostem liczby nośników [S1], [S2], [D dwt_svd]. DWT oznacza wszystkie pozycje niezależnie od profilu, więc jej PSNR się nie zmienia, a DWT-DCT traci 2,4 dB, bo w Profilu B sięga po słabsze współczynniki [S1], [S2], [D dwt], [D dwt_dct].
* W Profilu B żaden wiersz DCT-STDM nie przechodzi progów (PSNR < 38 dB na 100 obrazach), a DCT-RDH i DWT-SVD – w 4 i 24 przypadkach [S2]. Łącznie zaliczono 704 z 6000 wierszy z atakiem [S2].
* BER na bit metod z jedną jednostką nośną na bit (DCT-STDM, DWT-SVD, DCT-RDH) praktycznie się nie zmienia; DWT pogarsza się (JPEG 0,257 → 0,366), bo ma 21 zamiast 84 głosów na bit, i ma BER > 0,01 bez ataku na 20 obrazach [S1], [S2], [D dwt].
* Zestawienie obu sesji daje `report --session bows100_A_compare_all7_logo --compare bows100_B_compare_classic6_logo`.

### 8.6. Krzywe degradacji parametru ataku

Średni BER metod odpornych w funkcji parametru ataku (Profil A, 100 obrazów) i średni `attack_psnr` wariantu [S3]:

| Atak | `attack_psnr` [dB] | DCT-STDM | DWT-SVD | DWT-DCT | DWT |
|---|---|---|---|---|---|
| JPEG q = 10 | 25,21 | 0,466 | 0,499 | 0,135 | 0,491 |
| JPEG q = 30 | 28,26 | 0,194 | 0,483 | 0,023 | 0,427 |
| JPEG q = 50 | 29,72 | 0,001 | 0,388 | 0,006 | 0,367 |
| JPEG q = 70 | 31,40 | 0,000 | 0,176 | 0,001 | 0,288 |
| JPEG q = 90 | 35,62 | 0,000 | 0,001 | 0,000 | 0,107 |
| szum σ = 2 | 42,13 | 0,000 | 0,000 | 0,000 | 0,049 |
| szum σ = 8 | 30,28 | 0,000 | 0,024 | 0,007 | 0,273 |
| szum σ = 14 | 25,51 | 0,000 | 0,238 | 0,033 | 0,416 |
| szum σ = 20 | 22,51 | 0,015 | 0,469 | 0,067 | 0,464 |
| obrót 1° | 18,86 | 0,506 | 0,550 | 0,435 | 0,497 |
| obrót 5° | 14,33 | 0,520 | 0,499 | 0,475 | 0,501 |
| obrót 9° | 12,80 | 0,527 | 0,502 | 0,477 | 0,499 |
| obrót 13° | 11,89 | 0,529 | 0,502 | 0,477 | 0,503 |
| skala 0,25 | 24,59 | 0,533 | 0,489 | 0,471 | 0,496 |
| skala 0,45 | 26,75 | 0,470 | 0,506 | 0,407 | 0,457 |
| skala 0,65 | 28,80 | 0,324 | 0,609 | 0,244 | 0,381 |
| skala 0,85 | 30,72 | 0,139 | 0,668 | 0,124 | 0,303 |

Źródło: [S3].

* **JPEG:** DCT-STDM ma BER ≤ 0,001 do q = 50 i zalicza 87 obrazów od q = 50, 44 przy q = 30 i 0 przy q = 10 [S3]. DWT-DCT jest najodporniejsza (0,135 przy q = 10; zalicza 67 obrazów przy q = 10 i 99–100 od q = 30) [S3]. DWT-SVD zalicza 26 obrazów przy q = 70 i 91 przy q = 90, a DWT dopiero przy q = 90 zalicza 30 obrazów [S3]. Wynik DCT-STDM jest zgodny z wcześniejszym biegiem na 5 obrazach `classic` (BER ≤ 0,01 średnio do q50) [J 2026-11-26 · 12.3].
* **Szum:** DCT-STDM utrzymuje BER 0 do σ = 14 i 0,015 przy σ = 20 (87 zaliczonych obrazów przy każdym σ) [S3]; zgadza się to z modelem błędu STDM `BER ≈ 2Q(33/σ_Y)` sprawdzonym wcześniej na 5 obrazach (σ = 20: teoria 0,0136, pomiar 0,0148) [J 2026-11-26 · 12.3]. DWT-SVD załamuje się między σ = 8 a 14, DWT już od σ = 8 [S3].
* **Obrót:** już 1° daje odczyt losowy dla wszystkich metod (BER 0,435–0,550), a od 5° krzywe są płaskie [S3]; braku synchronizacji nie kompensuje mniejszy kąt [A01 §4.3].
* **Skalowanie:** BER DCT-STDM, DWT-DCT i DWT maleje wraz z `factor` (DCT-STDM zalicza 48 obrazów przy 0,85, DWT-DCT 78) [S3]. BER DWT-SVD rośnie z 0,489 do 0,668, bo skalowanie z powrotem do 512×512 działa jak filtr dolnoprzepustowy tłumiący amplitudę S[0] [S3], [A01 §4.3], [D dwt_svd].

### 8.7. Krzywe kompromisu siły osadzania

| Wariant | PSNR [dB] | SSIM | `passed` bez ataku | JPEG 75 | szum σ = 5 | rozmycie 3 | `dl_regen` 3 | `ber_mean` klasyczne [95% CI] |
|---|---|---|---|---|---|---|---|---|
| DCT-STDM Δ = 72 | 45,59 | 0,989 | 100 | 0,000 | 0,000 | 0,300 | 0,508 | 0,100 [0,096; 0,104] |
| DCT-STDM Δ = 102 | 42,54 | 0,980 | 100 | 0,000 | 0,000 | 0,272 | 0,497 | 0,091 [0,088; 0,093] |
| DCT-STDM Δ = 132 (domyślna) | 40,28 | 0,969 | 87 | 0,000 | 0,000 | 0,253 | 0,488 | 0,084 [0,082; 0,086] |
| DCT-STDM Δ = 162 | 38,48 | 0,958 | 56 | 0,000 | 0,000 | 0,240 | 0,480 | 0,080 [0,078; 0,082] |
| DCT-STDM Δ = 192 | 36,98 | 0,946 | 0 | 0,000 | 0,000 | 0,233 | 0,476 | 0,078 [0,076; 0,079] |
| DWT-SVD Δ = 22 | 52,06 | 0,996 | 100 | 0,443 | 0,143 | 0,586 | 0,490 | 0,390 [0,383; 0,398] |
| DWT-SVD Δ = 37 | 46,57 | 0,987 | 100 | 0,248 | 0,010 | 0,615 | 0,496 | 0,291 [0,284; 0,298] |
| DWT-SVD Δ = 52 (domyślna) | 42,87 | 0,976 | 91 | 0,121 | 0,000 | 0,641 | 0,503 | 0,254 [0,248; 0,261] |
| DWT-SVD Δ = 67 | 40,07 | 0,963 | 66 | 0,053 | 0,000 | 0,665 | 0,517 | 0,239 [0,234; 0,245] |
| DWT-SVD Δ = 82 | 37,79 | 0,949 | 38 | 0,020 | 0,000 | 0,686 | 0,530 | 0,236 [0,231; 0,240] |
| DWT-DCT α = 0,07 | 51,15 | 0,999 | 100 | 0,006 | 0,005 | 0,362 | 0,352 | 0,125 [0,120; 0,129] |
| DWT-DCT α = 0,14 | 46,59 | 0,998 | 100 | 0,001 | 0,002 | 0,260 | 0,260 | 0,088 [0,085; 0,091] |
| DWT-DCT α = 0,21 (domyślna) | 43,39 | 0,996 | 100 | 0,000 | 0,001 | 0,171 | 0,186 | 0,058 [0,055; 0,060] |
| DWT-DCT α = 0,28 | 41,03 | 0,993 | 71 | 0,000 | 0,001 | 0,113 | 0,135 | 0,038 [0,036; 0,040] |
| DWT-DCT α = 0,35 | 39,16 | 0,990 | 50 | 0,000 | 0,000 | 0,074 | 0,101 | 0,025 [0,023; 0,027] |

Źródło: [S4]; `ber_mean` – scenariusz kompromisu `report_mgr` (3 kategorie klasyczne: JPEG, szum, rozmycie). Wartości domyślne zawarte w zakresach łączą krzywe z sesją [S1] (te same wiersze dla Δ = 132, Δ = 52 i α = 0,21) [J 2026-11-29 · 19.1].

* **DCT-STDM:** JPEG 75 i szum σ = 5 dają BER 0 dla każdej Δ, więc wzrost siły poprawia tylko odporność na rozmycie (0,300 → 0,233) i `dl_regen` w znikomym stopniu (0,508 → 0,476) [S4]. Kosztem są progi jakości: przy Δ = 192 żaden obraz nie przechodzi kryterium bazowego (PSNR 36,98 dB) [S4]. Dla JPEG 75 i szumu σ = 5 już Δ = 72 daje tę samą odporność przy 45,59 dB [S4].
* **DWT-SVD:** większa Δ obniża BER po JPEG (0,443 → 0,020), ale podnosi BER po rozmyciu (0,586 → 0,686) i `dl_regen` (0,490 → 0,530) – większy krok kraty nie chroni przed tłumieniem amplitudy [S4], [D dwt_svd].
* **DWT-DCT:** BER maleje monotonicznie dla wszystkich ataków (rozmycie 0,362 → 0,074, `dl_regen` 0,352 → 0,101), a kryterium bazowe ogranicza PSNR (50 obrazów przy α = 0,35) [S4].
* Krzywe potwierdzają, że ranking metod zależy od wybranego punktu kompromisu: przy PSNR ok. 40 dB (DCT-STDM Δ = 132, DWT-SVD Δ = 67, DWT-DCT α = 0,28) `ber_mean` wynosi 0,084, 0,239 i 0,038 [S4].

### 8.8. HiDDeN (dodatek D3) – raportowany osobno

| Miara | Wartość | Źródło |
|---|---|---|
| PSNR osadzenia | 40,28 ± 2,48 dB (36,56–47,29) | [S1] |
| SSIM | 0,9819 (min 0,9368) | [S1] |
| BER bez ataku | średnia 0,0858, mediana 0,0640, 90. percentyl 0,1684; BER ≤ 0,15 na 83% obrazów | [S1] |
| NCC bez ataku | 0,830 | [S1] |
| `passed` bez ataku | 1/100 (BER > 0,01 na 98 obrazach) | [S1] |
| Czas `embed` / `extract` (CPU) | 270 / 395 ms (metody klasyczne ≤ 26 ms) | [S1] |
| `ber_mean` klasyczne / DL | 0,263 [0,252; 0,274] / 0,287 [0,279; 0,295] | [S1] |
| Fałszywe alarmy | 0/100, średni BER 0,5005 | [S5] |

* Przy PSNR ok. 40 dB HiDDeN nie spełnia kryterium bazowego BER ≤ 0,01, więc żaden wiersz z atakiem nie może być zaliczony; porównanie opiera się na BER i NCC [S1], [A03 §3.2]. Wariant `strength = 2,0` daje BER ≤ 0,01 przy ok. 34 dB [J 2026-11-20 · kalibracja strength].
* HiDDeN ma najwęższy zakres BER po atakach klasycznych (0,100–0,382): nie jest najlepszy w żadnej kategorii sygnałowej, ale jako jedyny daje BER wyraźnie poniżej 0,5 po obrocie o 5° (0,356 wobec 0,475–0,520 metod klasycznych) [S1].
* `dl_adv` (wytrenowany bez HiDDeN w wyroczni) podnosi BER HiDDeN tylko z 0,0858 do 0,098, co potwierdza słaby transfer zmierzony w D4.4 (ΔBER +0,012 przy ε = 4) [S1], [J 2026-11-28 · D4.4]. `dl_regen` usuwa znak (0,476) [S1].
* Wynik na `classic`: PSNR 40,92 dB, BER bez ataku 0,1148 [S7]; wcześniejsze wagi własne HiDDeN-64 pozostają wynikiem negatywnym (BER ok. 0,29) [J 2026-11-19 · pełny trening HiDDeN-64].

### 8.9. Ataki DL

**`dl_regen` (quality 3)** ma średni `attack_psnr` 27,24 dB i `attack_ssim` 0,784 – siłę zbliżoną do skalowania 0,5 (27,43 dB) i mediany 3×3 (28,34 dB) [S1]. Usuwa znak wszystkich metod (BER 0,476–0,503), z wyjątkiem częściowo DWT-DCT (BER 0,186, NCC 0,636, 56 zaliczonych obrazów) [S1]. Przy równej degradacji obrazu `dl_regen` jest silniejszy od szumu dla każdej metody poza LSB, a od JPEG – dla DWT, DWT-DCT, DCT-STDM i HiDDeN (5 obrazów `classic`, BER interpolowany przy tym samym `attack_psnr`) [J 2026-11-28 · 10.3]. Wynik jest zgodny z obserwacją Zhao i in., że regeneracja VAE usuwa większość znaków DwtDctSvd [J 2026-11-26 · plan 10.1].

**`dl_adv` (ε = 4)** jest najmniej degradującym atakiem w sesji (`attack_psnr` 39,49 dB, `attack_ssim` 0,980) [S1]. Wyniki na `bows2_100` pokrywają się z oceną D4.4 na 400 obrazach walidacji (logo `src/logo.png`):

| Algorytm | Rola w treningu | BER [S1] | BER ataku w ocenie D4.4 | BER szumu o równym PSNR w D4.4 |
|---|---|---|---|---|
| DWT | wyrocznia | 0,476 | 0,483 | 0,062 |
| DWT-DCT | wyrocznia | 0,016 | 0,016 | ≤ 0,0001 |
| DWT-SVD | wyrocznia | 0,001 | 0,0019 | – |
| DCT-STDM | wyrocznia | 0,000 | 0 | – |
| LSB | transfer | 0,481 | 0,453 | 0,266 |
| DCT-RDH | transfer | 0,017 | 0,020 | – |
| HiDDeN | transfer | 0,098 | 0,091 | 0,078 |

Źródła: [S1], [J 2026-11-28 · D4.4] (kolumny D4.4 dla ε = 4; „–” oznacza wartość niepodaną w dzienniku).

* Przewaga adwersarialna jest duża tylko dla DWT (ΔBER +0,421 [+0,407; +0,435] przy ε = 4), mała dla DWT-DCT (+0,016) i DWT-SVD (+0,001), zerowa dla DCT-STDM, zgodnie z granicami analitycznymi D4.1 [J 2026-11-28 · D4.4], [J 2026-11-26 · D4.1 granice wykonalności].
* LSB (BER 0,481) jest metodą kruchą, więc perturbacja niszczy ją niezależnie od celu ataku; DCT-RDH nie ulega transferowi (0,017) [S1], [J 2026-11-28 · D4.4].
* Agregat rodziny DL (`dl_ber_mean`, tabela 8.4) jest najniższy dla DWT-DCT (0,101), a najwyższy dla LSB (0,490) i DWT (0,479) [S1].

### 8.10. Fałszywe alarmy (FPR)

**Plan FPR z ładunkiem `random`** (100 nieznakowanych obrazów, `τ = 0,15`, `K = 1024`) [S5]:

| Algorytm | Fałszywe alarmy | FPR (≤ górna granica Wilsona) | BER średnia ± sd | BER min–max | NCC średnia ± sd | `τ*` (α = 0,1%) |
|---|---|---|---|---|---|---|
| LSB | 0/100 | 0,000 (≤ 0,037) | 0,5004 ± 0,0147 | 0,4629–0,5303 | −0,0004 ± 0,0296 | 0,46 |
| DCT-RDH | 0/100 | 0,000 (≤ 0,037) | 0,5020 ± 0,0173 | 0,4600–0,5361 | −0,0017 ± 0,0325 | 0,45 |
| DWT | 0/100 | 0,000 (≤ 0,037) | 0,5016 ± 0,0154 | 0,4688–0,5479 | −0,0034 ± 0,0306 | 0,46 |
| DWT-DCT | 0/100 | 0,000 (≤ 0,037) | 0,5016 ± 0,0169 | 0,4561–0,5400 | −0,0018 ± 0,0295 | 0,45 |
| DWT-SVD | 0/100 | 0,000 (≤ 0,037) | 0,5008 ± 0,0141 | 0,4707–0,5332 | −0,0000 ± 0,0279 | 0,47 |
| DCT-STDM | 0/100 | 0,000 (≤ 0,037) | 0,4998 ± 0,0147 | 0,4639–0,5371 | 0,0001 ± 0,0294 | 0,46 |
| HiDDeN | 0/100 | 0,000 (≤ 0,037) | 0,5005 ± 0,0162 | 0,4492–0,5342 | −0,0014 ± 0,0335 | 0,44 |

Źródło: `report_mgr.fpr_tables` dla [S5]; referencja dwumianowa: `log10 P_fa(0,15) = −122,09`, próg dwumianowy 0,4512 [S5].

* Wszystkie 7 metod daje odczyt zgodny z losowym: średni BER 0,4998–0,5020 i odchylenie 0,014–0,017, bliskie odchyleniu rozkładu `Bin(1024, 1/2)/1024`, równemu √(0,25/1024) ≈ 0,0156 [S5]. Najmniejszy BER na obrazie nieznakowanym (0,4492, HiDDeN) leży daleko nad progiem 0,15 [S5].
* Zero fałszywych alarmów na 100 obrazach ogranicza FPR do 3,7% (95%), a nie do celu α = 0,1%; potwierdzenie α wymaga ok. 3000 obrazów [S5], [J 2026-11-29 · 19.0c]. Empiryczne `τ*` (0,44–0,47) wynika wyłącznie z najmniejszego zaobserwowanego BER i nie zastępuje progu dwumianowego 0,4512 [S5], [A03 §3.1].
* Sesja [S5] jest samodzielnym planem FPR (bez `results.csv`), więc zestawienie `TPR@FPR` nie jest liczone; wymaga przebiegu `benchmark --fpr` [A02 §2].

**Fałszywa weryfikacja podpisu SHA3-256** (`L = 64`, `r = 16`, `τ_64 = 19`, tekst „WATERapp – podpis testowy 2026”) [S6]:

| Algorytm | Fałszywe weryfikacje | HD średnia ± sd | HD min–max | BER kanału | NCC | Remisy na podpis |
|---|---|---|---|---|---|---|
| LSB | 0/100 | 32,19 ± 4,68 | 21–43 | 0,502 | 0,003 | 10,62 |
| DCT-RDH | 0/100 | 24,00 ± 0,14 | 23–25 | 0,400 | 0,000 | 0,03 |
| DWT | 0/100 | 31,73 ± 4,51 | 22–45 | 0,499 | 0,001 | 12,50 |
| DWT-DCT | 0/100 | 24,02 ± 0,32 | 22–26 | 0,387 | −0,007 | 0,24 |
| DWT-SVD | 0/100 | 28,18 ± 4,48 | 21–40 | 0,471 | 0,010 | 7,78 |
| DCT-STDM | 0/100 | 32,31 ± 3,34 | 22–42 | 0,502 | 0,003 | 11,33 |
| HiDDeN | 0/100 | 39,19 ± 2,41 | 30–43 | 0,587 | −0,136 | 3,72 |

Źródło: `signature_results.csv` i `fpr_results.csv` sesji [S6]. Łącznie 0/700 fałszywych weryfikacji, górna granica Wilsona 0,0055; najmniejsza odległość Hamminga 21 leży 2 bity nad progiem `τ_64 = 19` [S6]. Ten sam tekst na 5 obrazach `classic` dał 0/40 przy HD min 23 [J 2026-11-29 · 17.5].

### 8.11. Obciążenie ekstraktorów DCT i DWT-DCT, ładunek a scrambling

Na obrazach bez znaku ekstraktory DCT-RDH i DWT-DCT zwracają wektor prawie samych zer [J 2026-11-25 · 9.3 notatka metodologiczna]:

* DCT-RDH – skwantowane współczynniki AC obrazów naturalnych skupiają się w zerze, więc reguły odczytu rzadko dają bit 1 [J 2026-11-25 · 9.3 notatka metodologiczna];
* DWT-DCT – efekt regresji do średniej w ekstrakcji nieślepej z sąsiednim nośnikiem: nośniki to pozycje największych |f| obrazu referencyjnego, a w niezależnym obrazie zachodzi niemal zawsze `f'·sgn(f) < |f|`, więc równanie (12) zwraca 0 [J 2026-11-25 · 9.3 notatka metodologiczna].

Dla odczytu z prawdopodobieństwem jedynki `q` i ładunku z udziałem jedynek `p` zachodzi `E[BER] = p + q − 2pq` [J 2026-11-25 · 9.3 notatka metodologiczna]. Konsekwencje w sesjach `19.1`:

* **Ładunek `random` (p = 0,5):** obciążenie znosi się dokładnie do 0,5 – DCT-RDH i DWT-DCT mają w [S5] średni BER 0,5020 i 0,5016, jak pozostałe metody [S5].
* **Podpis o ustalonej wadze:** podpis `L = 64` tego tekstu ma 24 jedynki [J 2026-11-29 · 17.5]. DCT-RDH i DWT-DCT dają w [S6] HD 24,00 i 24,02 przy rozrzucie 23–25 i 22–26 oraz BER kanału 0,400 i 0,387 – czyli odczyt samych zer, a HD równy wadze podpisu [S6]. Margines nad progiem `τ_64 = 19` wynosi tylko 3 bity w najgorszym przypadku (HD 22) i zwykle 5 bitów, a gwarancja `P_fa` dotyczy losowości skrótu po tekstach, a nie obrazów dla ustalonego tekstu [S6], [J 2026-11-29 · 17.5].
* **Logo:** w sesjach ze znakiem z `19.1` logo jest prawie zbalansowane (47,6% jedynek w Profilu A) [J 2026-11-29 · 19.1]. Dla logo z przewagą zer (np. p = 0,10) obciążenie ku zerom obniżyłoby BER obrazów nieznakowanych poniżej 0,15 i zawyżyło FPR wbrew modelowi `Bin(K, 1/2)`; dlatego plan FPR `19.1` używa ładunku `random` [J 2026-11-25 · 9.3 notatka metodologiczna], [J 2026-11-29 · 19.1].
* **Wycentrowane NCC** jest odporne na to obciążenie: w [S6] DCT-RDH i DWT-DCT mają NCC 0,000 i −0,007 mimo BER 0,400 i 0,387, bo wektor prawie stały ma zerową korelację wycentrowaną [S6], [A03 §3.1].
* **Scrambling (D2)** – XOR ładunku z ciągiem pseudolosowym zależnym od klucza – sprowadziłby każdy ładunek do `p ≈ 0,5`, jak tryb `random`, i usunął zależność FPR od struktury logo [J 2026-11-25 · 9.3 notatka metodologiczna]. D2 nie został zlecony [A01 §4.6].
* HiDDeN odczytuje z obrazów nieznakowanych wektor przeciwnie skorelowany z tym podpisem (BER 0,587, NCC −0,136), co oddala HD od progu (min 30) i nie zwiększa ryzyka fałszywej weryfikacji [S6].

### 8.12. Sesja pokazowa `classic` (5 obrazów)

| Algorytm | PSNR [dB] | `ber_mean` klasyczne [95% CI] | `dl_ber_mean` |
|---|---|---|---|
| LSB | 57,53 | 0,356 [0,348; 0,365] | 0,459 |
| DCT-RDH | 42,26 | 0,293 [0,273; 0,313] | 0,247 |
| DWT | 40,85 | 0,267 [0,232; 0,301] | 0,481 |
| DWT-DCT | 41,85 | 0,141 [0,116; 0,167] | 0,107 |
| DWT-SVD | 43,62 | 0,328 [0,315; 0,340] | 0,252 |
| DCT-STDM | 40,27 | 0,212 [0,207; 0,216] | 0,246 |
| HiDDeN | 40,92 | 0,300 [0,260; 0,340] | 0,316 |

Źródło: [S7]. Ranking metod odpornych jest taki sam jak na `bows2_100` (DWT-DCT, DCT-STDM, DWT, DWT-SVD), przy kilkakrotnie szerszych przedziałach ufności wynikających z `n = 5` [S7], [S1].

### 8.13. Podsumowanie wyników

1. **Niewidoczność:** przy kalibracji 40 ± 1 dB tylko DCT-STDM utrzymuje PSNR niezależny od treści obrazu (40,28 ± 0,26 dB); pozostałe metody adaptacyjne mają na `bows2_100` rozrzut kilku decybeli, przez co kryterium bazowe odrzuca 9–41% obrazów DCT-RDH, DWT, DWT-SVD i DCT-STDM [S1].
2. **Odporność sygnałowa:** wśród metod ślepych najlepsza jest DCT-STDM (BER ≤ 0,001 po JPEG do q = 50 i 0 po szumie do σ = 14), a wśród wszystkich – nieślepa DWT-DCT [S1], [S3]. Filtracja dolnoprzepustowa (rozmycie, mediana, skalowanie 0,5) pozostaje najsłabszym punktem wszystkich metod średniopasmowych [S1].
3. **Geometria:** bez resynchronizacji obrót już o 1° daje odczyt losowy we wszystkich metodach klasycznych; wycięcie z zachowaniem położenia treści jest nieszkodliwe [S1], [S3].
4. **Ataki DL:** regeneracja VAE usuwa znaki niemal uniwersalnie przy degradacji porównywalnej z medianą 3×3, a generator adwersarialny jest skuteczny głównie wobec DWT [S1], [J 2026-11-28 · D4.4].
5. **Pojemność:** przejście na Profil B kosztuje ok. 6 dB metod jednostkowych i wyklucza je z progów jakości przy sile skalibrowanej dla Profilu A [S2].
6. **Fałszywe alarmy:** 0/700 dla planu `random` i 0/700 dla podpisu SHA3; przy 100 obrazach to ograniczenie FPR do 3,7% na metodę [S5], [S6].
7. **HiDDeN:** przy 40 dB nie osiąga bezbłędnego odczytu, ale jest jedyną metodą częściowo zachowującą znak po obrocie [S1].
