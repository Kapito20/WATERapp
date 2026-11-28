# Plan Poprawek Poaudytowych i Rozszerzeń WATERapp

Szczegółowy harmonogram realizacji celów **9–14**, dodatków **D4** i **D1** (podpunkty `1)`–`5)`) oraz celu **E** (`E.1`–`E.3`) z `instrukcje.md`, opracowany na podstawie audytu technicznego i przeglądu literatury. Zadania podzielono na krótkie, niezależnie weryfikowalne etapy.

**Reguły pracy (zgodne z `instrukcje.md` i `CLAUDE.md` §5):**
1. Wykonywany jest **jeden krótki etap na raz**, zgodnie z zalecaną kolejnością wykonawczą (niżej). Po weryfikacji w terminalu agent zatrzymuje się i czeka na potwierdzenie użytkownika.
2. Agent tworzy i zmienia wyłącznie pliki wskazane w danym etapie. Nowe pliki wymagają dopisania do `05_PROJECT_STRUCTURE.md` i uruchomienia `python agents/tool/check_docs.py`.
3. **Podwójne oznaczanie wykonania:** po zaliczeniu etapu agent oznacza go `[wykonane]` w tym pliku (`audyt_poprawki.md`), a po zamknięciu odpowiadającego punktu głównego (lub podpunktu D4 / E) – także `[wykonane]` w `instrukcje.md` (oraz w `CLAUDE.md` §5 po zamknięciu całego celu).
4. Po każdym etapie agent dopisuje wpis w `logs/dev_journal.md` w formacie z `CLAUDE.md` §4 (w tym wszystkie decyzje, odrzucone warianty i kalibracje).
5. Sekcje `plik.md §n` czytaj narzędziem `python agents/tool/doc_section.py`, wtyczki sprawdzaj zbiorczo przez `python agents/tool/check_plugins.py --calibration`, a spójność dokumentacji przez `python agents/tool/check_docs.py`.
6. **Zalecana kolejność wykonawcza:** `9.1 → 9.2 → 9.3 → 9.4 → 13.1 → 13.2 → 13.3 (przebieg 1) → 11.1 → 11.2 → 13.4 → 13.5 → 13.6 → 13.7 → 12.1 → 12.2 → 12.3 → 10.1 → 10.2 → D4.1 → D4.2 → D4.3 → D4.4 → D4.5 → 10.3 → (D1.1 → D1.2 → D1.3 → D1.4 → D1.5 →)*dodatek 13.3 (przebieg 2) → E.3 → E.1 → E.2 → 14.1 → 14.2` (najpierw domknięcie poprawek i deduplikacji GUI/CLI/`report_mgr` z pierwszym przebiegiem `13.3`, następnie utwardzenie kontraktu i wtyczek `11`, potem ergonomia paneli, symetria przycisków i pełna deduplikacja GUI `13.4–13.6` według audytu UX/UI oraz przeniesienie planera badania do `Lab` z poprawkami planów analizy `13.7`, nowa wtyczka `12`, ataki DL `10/D4` testowane już na finalnym zestawie wtyczek i uporządkowanym GUI, dodatek `D1` (podpis tekstowy SHA3 z głosowaniem, zlecony 2026-11-28) przed drugim przebiegiem `13.3`, aby regresja GUI ↔ CLI objęła tryb `signature`, drugi przebieg `13.3` z nowymi atakami DL, wtyczką, trybem `signature` i regułami GUI, benchmark `E.3` dostarczający liczb do `E.2`, a na końcu audyt `14`).

---

## Cele (wymierne)

* **Cel 9 (Poprawki krytyczne, FPR i plany analizy):** usunięte defekty rdzenia (dynamiczna pojemność, priorytet `get_plugin`, `requires_gpu`, `is_file()`, RGBA logo, walidacja `attack_mgr`); rozwiązany paradoks logiczny `passed`; metryka NCC spójna z literaturą; dostępny opcjonalny plan analizy **FPR** na obrazach nieznakowanych (`fpr_results.csv`) w `core`, CLI i GUI; poprawiona statystyka wykresu kompromisu (równe ważenie kategorii ataków, rozdzielona dyspersja i 95% CI) oraz typowe plany analizy benchmarkowej; `pytest tests/` zielony.
* **Cel 10 (Ataki oparte na uczeniu głębokim – DL):** zarejestrowane i zweryfikowane w `core/attack_mgr.py` (leniwy import `torch`, inferencja na GPU, jeśli dostępne (inaczej na CPU), `PARAM_RANGES` i `PARAM_INFO`, dostępne w GUI i CLI) dwa ataki DL wg taksonomii WAVES, niezależne od wtyczki i klucza: **atak regeneracyjny** `dl_regen` (Regen-VAE – kodek `bmshj2018-factorized`, parametr `quality`) oraz **atak adwersarialny** `dl_adv` (generator perturbacji z budżetem $L_\infty$ `epsilon`, podpunkty `D4.1–D4.5`); raporty z osobnymi agregatami rodzin ataków klasycznych i DL.
* **Dodatek D4 (Opracowanie ataku adwersarialnego):** zrealizowane podpunkty `1)–5)` (`D4.1–D4.5`): zatwierdzona ścieżka optymalizacji, skład wyroczni i funkcja straty, różniczkowalne odpowiedniki ekstraktorów zgodne z wtyczkami (≥ 99% bitów), `training/adversarial_env.py` w RAM, trening na zbiorze rozłącznym ze zbiorem testowym `E.3` z oceną przewagi nad szumem o równym PSNR i transferu oraz integracja inferencji `dl_adv` w `core/attack_mgr.py`.
* **Dodatek D1 (Podpis tekstowy SHA3 z głosowaniem większościowym):** zrealizowane podpunkty `1)–5)` (`D1.1–D1.5`): tryb ładunku `signature` (SHA3-256 tekstu po NFC obcięty do `L ∈ {32, 64, 128, 256}` bitów, powtórzony `r = N/L` razy na nośniku profilu A lub B) z dekodowaniem przez głosowanie większościowe; `signature_results.csv` z weryfikacją (`HD ≤ τ_L`, `P_fa ≤ 0,1%`) i odczytem dokładnym (`HD = 0`); profil analizy podpisu bez obrazów znaku w `Lab`, `Ekstrakcja`, `Analiza` i PDF; CLI z `--payload signature --text`; przebieg kontrolny porównujący wyniki z teorią `P_rep` (Darbon i in. 2001) oraz fałszywą weryfikację na obrazach nieznakowanych z `P_fa(τ_L)`; wtyczki i 18 kolumn `results.csv` bez zmian.
* **Cel 11 (Dopracowanie zasad tworzenia pluginów):** `BasePlugin` obsługuje dynamiczną pojemność `effective_capacity_bits()`, `test_plugin.py` wykrywa dodatkowe operacje I/O bez fałszywych alarmów, `plugin.md` i `projekt.md` stanowią samodzielny przewodnik dla zewnętrznego inżyniera, a wtyczki `dwt`, `dwt_svd` i `dwt_dct` mają usunięte wykryte uchybienia.
* **Cel 12 (Odporny algorytm DCT lub lepiej dopasowana metoda z literatury):** nowy odporny algorytm niewidocznego znakowania (klasyczny średniopasmowy DCT lub lepiej dopasowana metoda z katalogu `Literatura/`) zaimplementowany przez zewnętrznego inżyniera wyłącznie na podstawie `plugin.md` i `projekt.md`, zaliczający `test_plugin.py` oraz `check_plugins.py --calibration` (PSNR 40 ± 1 dB, SSIM ≥ 0,95, BER ≤ 0,01 dla profilu A) i włączony do zestawu porównawczego.
* **Cel 13 (Poprawki rozjazdów specyfikacji interfejsów, logiki i ergonomii UX/UI – weryfikacja):** brak rozjazdów między specyfikacją a GUI/CLI (`app.py`, `attack.py`, `home.py`, `cli_app.py`), wielostronicowa paginacja i spójność kolorów w `core/report_mgr.py`, uporządkowana ergonomia paneli bez rozciągania sąsiadów, pełna symetria przycisków (w tym układ 2+1 i `Session` 3+2), wyeliminowane duplikaty paneli i przycisków w GUI (przy zachowaniu 4-kolumnowego wiersza `Lab`), planer badania w `Lab` z `Analysis` jako podglądem wyników sesji oraz pełne pokrycie testami regresyjnymi i `AppTest`.
* **Cel E (Finalizacja, dokumentacja i pełny benchmark na 100 obrazach):** aktualny `README.md` (`E.1`), kompletna dokumentacja końcowa `docs/dokumentacja.md` z zerem oznaczeń `[BRAK ŹRÓDŁA]` (`E.2`) oraz przeprowadzony i zapisany w `workspace/saved/` pełny benchmark statystyczny na **100 obrazach** (format 18 kolumn + raporty PDF) dla wszystkich dostępnych trybów analizy (`E.3`).
* **Cel 14 (Audyt końcowy):** wszystkie testy automatyczne (`pytest`, `check_plugins.py --calibration`, `check_docs.py`, `pre-commit`) przechodzą z kodem 0; repozytorium jest czyste i odtwarzalne z `requirements.txt`; zweryfikowano wszystkie 5 wymagań celu pracy oraz komplet materiałów dla promotora.

---

## Zadania

### 9. Realizacja poprawek krytycznych, FPR i planów analizy

9.1. Krytyczne poprawki rdzenia silnika i walidacji wejścia. [wykonane]
Przeczytaj `01_PROJECT_ASSUMPTIONS.md` §3.2 i §4.3, `02_ARCHITECTURE.md` §2 i §3 oraz `plugin.md` §1.2–§1.3. Wprowadź poprawki wyłącznie w `plugins/base_plugin.py`, `core/engine.py`, `core/payload_mgr.py`, `core/storage_mgr.py`, `core/attack_mgr.py`, `training/train_hidden.py` oraz `tests/test_core.py`:
* (1) **Dynamiczna pojemność:** dodaj metodę/właściwość `effective_capacity_bits()` w `BasePlugin` (domyślnie `PLUGIN_CONFIG["max_capacity_bits"]`) i użyj jej w `engine._capacity_bits()` dla instancji wtyczki (nadpisz w `lsb_plugin.py`, `dwt_plugin.py` i `dct_plugin.py`, gdzie pojemność zależy od `step`, `level` lub `num_sets`).
* (2) **Spójność rejestru wtyczek:** dopisz `"requires_gpu"` do `engine.REQUIRED_CONFIG_KEYS`; wyrównaj `engine.get_plugin()` do `discover_plugins()`, aby wtyczka bazowa miała zawsze pierwszeństwo nad duplikatem z `workspace/plugins/`.
* (3) **Bezpieczne skanowanie katalogów:** dodaj warunek `path.is_file()` w `engine.resolve_images()` oraz w zbieraniu obrazów w `training/train_hidden.py` (katalog o nazwie kończącej się na `.png` nie powoduje błędu dekodowania).
* (4) **Obsługa logo RGBA i typ błędów:** w `payload_mgr.load_logo()` (i `storage_mgr.prepare_logo()`) kompozytuj obraz z kanałem alfa na białe tło przed konwersją do skali szarości; dla uszkodzonego lub nieobsługiwanego pliku logo rzucaj spójny `ValueError`.
* (5) **Bezpośrednia walidacja ataków:** w `attack_mgr` waliduj zakresy `PARAM_RANGES`, nieparzystość `kernel` oraz skończoność liczb (`math.isfinite`, odrzucenie `NaN`/`inf` → `ValueError`) także przy bezpośrednim wywołaniu funkcji ataku (np. `apply_attack`), nie tylko w `resolve_params`.
Weryfikacja: dopisz testy regresyjne w `tests/test_core.py` (zmienny `dwt:level`, duplikat wtyczki w `get_plugin`, podkatalog `.png`, logo RGBA z przezroczystym tłem, `NaN`/`inf` i wartości spoza zakresu w `attack_mgr`); uruchom `pytest tests/` i `check_plugins.py --calibration`.

9.2. Rozwiązanie paradoksu `passed`, rewizja NCC i ujednolicenie `test.py` oraz walidacji parametrów. [wykonane]
Przeczytaj `03_TOOLS_AND_ENV.md` §3.1, §3.2 i §4 oraz `02_ARCHITECTURE.md` §3. Zmieniaj `core/metrics.py`, `core/engine.py`, `test.py`, `gui/views/home.py`, `tests/test_metrics.py`, `tests/test_core.py` i `tests/test_report.py`:
* (1) **Rozwiązanie paradoksu `passed`:** zmień logikę oceny progów w `core/metrics.py` i `core/engine.py` tak, aby wiersz z atakiem (`attack != "none"`) mógł uzyskać `passed = True` wyłącznie wtedy, gdy odpowiadający mu wiersz bazowy `none` (ta sama kombinacja obraz × wtyczka × `params`) również spełnia progi bazowe (`BER <= 0.01`, `PSNR >= 38 dB`, `SSIM >= 0.95`, `NCC >= 0.85`). Niespójny stan `none=False, attack=True` jest wykluczony. Zaktualizuj fiksturę w `tests/test_report.py` (`_result_row` przekazuje status wiersza bazowego `none`, a oczekiwany `passed_share` nie opisuje stanu paradoksalnego).
* (2) **Rewizja NCC wg literatury:** w `core/metrics.py` wdróż zdefiniowany w `03_TOOLS_AND_ENV.md` §3.1 wycentrowany (Pearsonowski) współczynnik korelacji znormalizowanej (zgodny z Verma & Jha 2015 równ. 3 oraz Islam & Laskar 2018 równ. 11), w którym dla wektora stałego (same zera lub same jedynki) NCC = 0, a dla odczytu losowego NCC ≈ 0 niezależnie od niezbalansowania logo; zaktualizuj wzór prezentowany w `gui/views/home.py` i komentarze w `test.py`.
* (3) **Pełne ujednolicenie `test.py` i walidacji parametrów (usunięcie duplikacji):**
  * Zastąp zduplikowaną logikę w `test.py` (`read_image`, `build_payload_bits`, `split_luminance`, `merge_luminance`, `bit_error_rate`, `normalized_cross_correlation`, bezpośrednie wywołania `skimage` PSNR/SSIM oraz lokalną stałą `MIN_SSIM`) bezpośrednimi importami z `core.payload_mgr` (`load_logo`, `logo_to_bits`, `PROFILES` – z zachowaniem obsługi pomocniczego `Profile_C` przez `load_logo`), `core.image_mgr` (`split_luminance`, `merge_luminance`) oraz `core.metrics` (`psnr`, `ssim`, `ber`, `ncc`, `SSIM_MIN`), zapewniając identyczny wektor bitów, obsługę `MSE == 0` (`PSNR = inf`) i poprawną obsługę ścieżek Unicode na Windows.
  * Zastąp w `test.py` statyczny odczyt `max_capacity_bits` wywołaniem `plugin.effective_capacity_bits()` (spójnie z `core/engine.py` z etapu `9.1`).
  * W `core/engine.py` (`_coerce_plugin_param()`) dodaj walidację skończoności `math.isfinite()` dla `float` (spójnie z `core/attack_mgr.py` z `9.1`, aby `NaN`/`inf` nie omijały kontroli `min`/`max`), a w `test.py` (`parse_param_overrides()`) wykorzystaj wspólną logikę parsowania i walidacji parametrów z `core.engine` zamiast własnej konwersji typów i flag logicznych.
Weryfikacja: `pytest tests/test_metrics.py tests/test_core.py tests/test_report.py` (testy na brak paradoksu `passed`, odrzucanie `NaN`/`inf` w `engine.resolve_plugin_params()`, wektor samych jedynek/zer dla NCC, identyczność bitów i metryk `test.py` z `core`); `check_plugins.py --calibration` 5/5.

9.3. Dodanie metryki FPR (False Positive Rate) jako opcjonalnego planu analizy. [wykonane]
Przeczytaj `03_TOOLS_AND_ENV.md` §3.1, `02_ARCHITECTURE.md` §2–§4 oraz `gui.md` §7.6 i §8. Zmieniaj `core/metrics.py`, `core/storage_mgr.py`, `core/engine.py`, `core/report_mgr.py`, `cli/cli_app.py`, `gui/views/analysis.py`, `tests/test_metrics.py`, `tests/test_core.py` i `tests/test_report.py` oraz (decyzja użytkownika 2026-11-25) dokumentację `02_ARCHITECTURE.md` §2–§4 (sygnatura `evaluate_fpr()`, tryb `fpr` w `manifest.json`, kolumny `fpr_results.csv`, komendy `fpr` i `benchmark --fpr`), `03_TOOLS_AND_ENV.md` §3.1 (cel `α` dla `TPR@FPR` i progu dwumianowego, parowanie referencji wtyczek nieślepych) i `gui.md` §7.6 (przełącznik szablonu 4):
* (1) **Metryki FPR w `core/metrics.py`:** dodaj obliczanie empirycznego `FPR(τ)` (odsetek nieznakowanych obrazów z `BER <= τ`, domyślnie dla `τ = BER_MAX_ATTACKED` oraz siatki progów), teoretycznego progu dwumianowego odniesienia (Macq i in. 2004) oraz opcjonalnego `TPR@FPR` przy zestawieniu z wynikami znakowanymi.
* (2) **Potok silnika i zapis:** dodaj w `core/engine.py` funkcję `evaluate_fpr()` (lub `benchmark_fpr()`), która uruchamia `extract()` wyłącznie na nieznakowanych obrazach z `0_cover/` dla wybranych wtyczek i profilu, zapisując wynik w `fpr_results.csv` bieżącej sesji bez naruszania 18 kolumn `results.csv` (z pełną zgodnością wsteczną istniejących sesji). Dla wtyczek nieślepych (`is_blind=False`) wyraźnie obsłuż i udokumentuj parowanie obrazu referencyjnego (ten sam czysty obraz vs losowy/sąsiedni nośnik, aby nie generować sztucznego wektora zerowego!).
* (3) **CLI, GUI i raport:** dodaj opcję/komendę CLI uruchamiającą plan FPR (np. `benchmark --fpr` albo `fpr`), czwarty szablon „Analiza FPR (obrazy nieznakowane)” w planerze zakładki `Analysis` oraz kafelek scenariusza FPR w `report_mgr.py` i raporcie PDF.
Weryfikacja: `pytest tests/` zielony; przebieg CLI i GUI dla planu FPR zapisuje `fpr_results.csv`, raportuje empiryczny `FPR` dla wszystkich 5 wtyczek klasycznych i nie psuje odczytu starszych sesji bez `fpr_results.csv`.

9.4. Opracowanie typowych planów analizy benchmarkowej, naprawa statystyki i ujednolicenie `report_mgr` ↔ `Analysis`. [wykonane]
Przeczytaj `02_ARCHITECTURE.md` §3 oraz `gui.md` §7.6 i §8. Zmieniaj `core/metrics.py`, `core/report_mgr.py`, `gui/views/__init__.py`, `gui/views/analysis.py`, `cli/cli_app.py` i `tests/test_report.py` oraz (decyzja użytkownika 2026-11-25) `tests/test_metrics.py`, `gui/app.py` (komendy CLI zakładki Analysis w oknie „Pomoc”) i dokumentację `02_ARCHITECTURE.md` §3–§4 (definicja 95% CI, zestawienie dwóch sesji, komenda `report --compare`) oraz `gui.md` §7.6 i §8 (widok szablonu 5 i kafelek zestawienia):
* (1) **Równe ważenie na wykresie kompromisu:** popraw `report_mgr._tradeoff_table()` tak, aby średni `BER` po atakach był najpierw agregowany w obrębie kategorii (nazwy ataku), a dopiero potem uśredniany po kategoriach z równą wagą (przeszukiwanie 10 jakości JPEG nie dominuje średniej nad pozostałymi atakami).
* (2) **Rozdzielenie dyspersji i 95% przedział ufności (CI):** w `metrics.summarize_results()` i `report_mgr.scenario_table()` rozdziel odchylenie standardowe i 95% przedział ufności po obrazach (dla stałego ataku) od rozrzutu po kategoriach ataków; dołącz przedział ufności do tabel scenariuszy i raportu zbiorczego.
* (3) **Zestaw planów analizy w `Analysis` i CLI:** dopracuj szablony planera w `gui/views/analysis.py` (porównanie algorytmów, wpływ parametru ataku, kompromis parametru wtyczki, analiza FPR oraz zestawienie porównawcze dwóch zapisanych sesji, np. Profil A vs Profil B) i upewnij się, że każdy z nich ma prosty odpowiednik CLI.
* (4) **Czytelność zastrzeżeń geometrycznych:** dodaj w `Analysis` i PDF wyraźną adnotację przy wykresie `BER vs attack_psnr` przypominającą o nieporównywalności `attack_psnr` ataków geometrycznych z sygnałowymi (`03_TOOLS_AND_ENV.md` §3.1).
* (5) **Jedno źródło prawdy `report_mgr.py` ↔ `gui/views/analysis.py` (usunięcie duplikacji):** przenieś lub wyeksponuj publicznie w `core/report_mgr.py` i wykorzystaj w `gui/views/analysis.py` oraz `gui/views/__init__.py` wspólne: progi metryk i etykietę losowego zgadywania (`METRIC_THRESHOLDS`, `RANDOM_GUESS_LABEL` zamiast lokalnych `THRESHOLDS`/`RANDOM_GUESS_TEXT`), kolejność ataków (`attack_rank()` / `ordered_attacks()` zamiast tworzenia sztucznej ramki `DataFrame` w `analysis._attack_rank()`), formatowanie metryk (`report_mgr.format_number()` w `format_metric()`), pomocniki kaskad i plików odzyskanego znaku (`row_cascade()`, `recovered_mark_path()`), powiększanie logo (`enlarge_logo()` z parametrem rozmiaru zamiast powielonych `_grid_mark()` i `_reference_logo()`) oraz pełne nazwy wyświetlanych wtyczek (`PLUGIN_CONFIG["name"]`) również w tytułach, legendach i tabelach PDF.
Weryfikacja: `pytest tests/test_report.py tests/test_metrics.py` zielony (test równego ważenia kategorii przy nierównej liczbie wariantów ataku oraz poprawności 95% CI); eksport PDF i renderowanie `Analysis` bez błędów i z identycznymi progami, kolejnością oraz nazwami wtyczek.

---

### 10. Ataki oparte na uczeniu głębokim (DL)

**Ustalenia wspólne celu 10 i D4 (przegląd literatury 2026-11-26; źródła, pomiary i odrzucone warianty: `logs/dev_journal.md`):**
* **Atak niezależny od wtyczki i klucza:** atak DL, tak jak klasyczny, jest funkcją `ndarray → ndarray` bez dostępu do wtyczki – jeden przebieg sieci w przód, bez odpytywania ekstraktora. Wyklucza to ataki zapytaniowe (WEvade-B-Q, Jiang i in. 2023) i optymalizację per obraz przeciw dekoderowi konkretnej wtyczki.
* **Urządzenie wybierane automatycznie, bez parametrów `device` i `seed` (decyzja użytkownika 2026-11-26: ataki DL działają optymalnie, na GPU, jeśli dostępne):** `core/dl_attacks.py` wybiera `cuda`, gdy `torch.cuda.is_available()`, w przeciwnym razie CPU; model ładowany raz na urządzenie. Na GPU `torch.backends.cudnn.deterministic = True` i `torch.backends.cudnn.benchmark = False` (powtarzalność w obrębie urządzenia). Wynik `uint8` może się różnić między CPU i GPU o pojedyncze poziomy jasności po zaokrągleniu, dlatego użyte urządzenie trafia do środowiska sesji w `manifest.json`, a testy determinizmu działają na CPU. CPU pozostaje pełnoprawną ścieżką bez GPU – pomiar (8 wątków): kodek `bmshj2018-factorized` 0,11 s (q1–5) i 0,23 s (q6–8), generator U-Net (1,9 mln parametrów) 0,20 s na obraz 512x512. Urządzenie nie jest parametrem ataku: tekstowy `device` nie mieści się w walidacji `PARAM_RANGES` (liczby i `bool`) i zmieniałby tożsamość wariantu ataku w `attack_params`.
* **Moduł i wagi:** architektury i inferencja w nowym `core/dl_attacks.py` (import `torch` na poziomie modułu; `core/attack_mgr.py` importuje go wyłącznie wewnątrz funkcji ataku DL; `training/adversarial_env.py` importuje z niego klasę generatora – jedno źródło architektury, jak w `plugin.md` §4.6). Wagi w nowym katalogu `core/checkpoints/` z regułami `.gitignore` jak `plugins/deep_learning/checkpoints/`: wagi pobierane pozostają poza Gitem, a SHA-256 jest sprawdzane przy pierwszym ładowaniu; własne wagi `dl_adv` trafiają do repozytorium jako wyjątek (jak `hidden64.pt`), jeśli plik ma ≤ 10 MB.
* **Bez nowych zależności:** architektury przepisane w PyTorch (bez `compressai` i `diffusers`); regeneracja dyfuzyjna i ataki PGD optymalizowane per obraz pozostają poza zakresem (`01_PROJECT_ASSUMPTIONS.md` §4.7).

10.1. Opracowanie i integracja ataku regeneracyjnego DL (`dl_regen`). [wykonane]
Przeczytaj `01_PROJECT_ASSUMPTIONS.md` §4.3, `03_TOOLS_AND_ENV.md` §3, `plugin.md` §4.6 (wzorzec ładowania wag) oraz źródła: WAVES (An i in., ICML 2024, §3.2 i dodatek F.2 – Regen-VAE: bmshj2018, `quality` 1–7; kod `regeneration/regen.py`), Zhao i in. (NeurIPS 2024, równanie (1) i §3.2), Ballé i in. (ICLR 2018) i model zoo CompressAI (Bégaint i in. 2020). Zmieniaj wyłącznie `core/dl_attacks.py` (nowy), `core/checkpoints/.gitkeep` (nowy), `core/attack_mgr.py`, `core/storage_mgr.py` (urządzenie ataków DL w środowisku `manifest.json`), `.gitignore`, `gui/views/__init__.py`, `gui/views/attack.py`, `gui/views/home.py`, `gui/app.py`, `test_plugin.py`, `tests/test_core.py`, `01_PROJECT_ASSUMPTIONS.md` §4.3 i `05_PROJECT_STRUCTURE.md` oraz (decyzja użytkownika 2026-11-26) `core/engine.py` (zapis urządzenia w `engine.attack()` – w chwili wykonania ataków, bez nadpisywania przez późniejsze etapy) i `02_ARCHITECTURE.md` §3 (klucz `dl_attack_device` w przykładzie `environment`):
* (1) **Model (Regen-VAE wg WAVES):** wyuczony kodek obrazu `bmshj2018-factorized` (Ballé i in. 2018; model domyślny Regen-VAE w kodzie WAVES, regen-VAE u Zhao i in. z poziomami 1–6) w 8 poziomach jakości model zoo CompressAI (strata MSE, zbiór Vimeo-90K; q1–5: N = 128, M = 192; q6–8: N = 192, M = 320). W `core/dl_attacks.py` przepisz wyłącznie analizę `g_a` i syntezę `g_s` (sploty 5x5 z krokiem 2, GDN i IGDN z reparametryzacją `NonNegativeParametrizer`) oraz kwantyzację ewaluacyjną wąskiego gardła `ŷ = round(y − m) + m` (mediany `m = quantiles[:, :, 1]`); `x̂ = clamp(g_s(ŷ), 0, 1)`. Bez kodowania entropijnego (nie zmienia `x̂`) i bez dodatkowego szumu (Zhao i in. §3.2: VAE próbkuje z rozkładu a posteriori).
* (2) **Wagi:** pliki `bmshj2018-factorized-prior-<q>-<prefiks>.pth.tar` z `https://compressai.s3.amazonaws.com/models/v1/` w `core/checkpoints/` (poza Gitem). Stała pełnych sum SHA-256 w `core/dl_attacks.py`, sprawdzana przy pierwszym ładowaniu (niezgodność → `ValueError`); prefiks sumy równy sufiksowi nazwy pliku (konwencja `torch.hub`, której CompressAI nie sprawdza). `torch.load(..., weights_only=True)`, `model.eval()`, bufor modelu w procesie (`functools.lru_cache` dla każdego `quality`); brak pliku → `FileNotFoundError` z adresem URL i ścieżką docelową. Licencja: kod CompressAI – BSD 3-Clause Clear, wagi bez odrębnej licencji; pochodzenie, licencję i SHA-256 zapisz w `logs/dev_journal.md`.
* (3) **Wejście i wyjście:** RGB `uint8` → `float32` [0, 1] → `x̂` → `round(255·x̂)` jako `uint8`; obraz 2-D powielony do 3 kanałów, a wynik sprowadzony do luminancji Y pomostem z `core/image_mgr.py`.
* (4) **Rejestracja i rodziny ataków w `core/attack_mgr.py`:** `dl_regen(image, quality=3)` z `_validated_attack`; `PARAM_RANGES["dl_regen"] = {"quality": (1, 8)}` (int; domyślnie 3 – środek zakresu 1–6 u Zhao i in.), `PARAM_INFO` (etykieta „Poziom jakości kodeka”; 1 – najsilniejsza kompresja i regeneracja, 8 – najsłabsza); import `core.dl_attacks` wyłącznie w funkcji ataku, inferencja w `torch.no_grad()`. Jawny podział rodzin: `CLASSICAL_ATTACKS`, `classical_attack_names()`, `dl_attack_names()` i `attack_family(nazwa)` (kaskada z krokiem DL należy do rodziny DL) obok pełnego `attack_names()` (ataki DL po klasycznych). Dopisz wiersze `dl_regen` do obu tabel `01_PROJECT_ASSUMPTIONS.md` §4.3.
* (5) **GUI, CLI i `test_plugin.py`:** `default_attacks()` w `gui/views/__init__.py` oraz `test_plugin.py` (dziś `attack_mgr.attack_names()` w `check_engine()`) przepnij na `classical_attack_names()` – 8 ataków klasycznych pozostaje listą startową i zestawem bramki wtyczek bez importu `torch`; `dl_regen` jest dostępny przez „Dodaj atak” (podgląd w RAM; brak wag → `st.error` przez istniejące `USER_INPUT_ERRORS`) i `--attack dl_regen:quality=...` w CLI. Liczniki i opisy „8 ataków” w `gui/app.py`, `gui/views/home.py` i `gui/views/attack.py` pokazują „8 klasycznych + N DL” (N z `dl_attack_names()`).
* (6) **Testy w `tests/test_core.py`:** brak `torch` w `sys.modules` po `import core.attack_mgr` i wykonaniu 8 ataków klasycznych – sprawdzany w osobnym podprocesie (inne testy importują `torch` przez wtyczkę HiDDeN); walidacja `quality` (0, 9, 2.5, `NaN` → `ValueError`); rodziny ataków i kaskady mieszane; wybór urządzenia (bez CUDA – CPU) i jego zapis w `manifest.json`. Testy wymagające wag – determinizm dwóch wywołań, kształt i typ `(512, 512, 3)` oraz `(512, 512)` `uint8`, `attack_psnr` niemalejący względem `quality` na `src/example.png` – są pomijane przez `pytest.skip` z komunikatem, gdy wag brak.
Weryfikacja: `pytest tests/` zielony z wagami i bez nich; jednorazowe porównanie `x̂` z implementacją referencyjną CompressAI w tymczasowym środowisku poza `.venv` (bez zmiany `requirements.txt`): identyczny wynik `uint8` albo maks. |Δx̂| ≤ 1e-4; w kopii repozytorium (własny cwd, sprawdzony `storage_mgr.WORKSPACE_DIR` – sloty `workspace/` są współdzielone) `python -m cli.cli_app run src/example.png --plugin dwt --attack dl_regen` kończy się kodem 0 i zapisuje `attack_psnr`, `attack_ssim` i `ber` w `results.csv`, a przebieg `--attack dl_regen:quality=1..8..1` dla `dwt` i `dwt_svd` daje tabelę `quality` → `attack_psnr`, BER i czas na obraz na GPU i CPU (z maksymalną różnicą obrazów `uint8` między urządzeniami) w `logs/dev_journal.md`; `check_docs.py` bez błędów.

10.2. Osobne agregaty rodzin ataków klasycznych i DL w raportach. [wykonane]
Przeczytaj `02_ARCHITECTURE.md` §3 (raport zbiorczy, równe ważenie kategorii ataków) i `gui.md` §8. Zmieniaj wyłącznie `core/report_mgr.py`, `gui/views/analysis.py`, `tests/test_report.py`, `02_ARCHITECTURE.md` §3 i `gui.md` §8:
* Agregaty równo ważone po kategoriach ataków (`_equal_weight_robustness`: tabela i wykres kompromisu, porównanie algorytmów) licz osobno w obrębie rodziny (`attack_mgr.attack_family`). Dotychczasowe kolumny obejmują wyłącznie ataki klasyczne (definicja bez zmian, wyniki porównywalne z sesjami bez DL); rodzina DL dostaje osobne kolumny (co najmniej średnia i liczba kategorii) i osobną serię na wykresie kompromisu. Uzasadnienie: WAVES raportuje rodziny ataków oddzielnie, a dołączenie silnych ataków DL do jednej średniej zmieniałoby ranking metod zależnie od składu sesji.
* Scenariusze pojedynczych ataków, przebiegi parametru, „Odporność a degradacja obrazu po ataku” i macierze algorytm × atak pozostają bez zmian (ataki DL jako kolejne kategorie po klasycznych); PDF i zakładka `Analiza` opisują agregat jako „ataki klasyczne”.
Weryfikacja: `tests/test_report.py` – sesja syntetyczna z atakami klasycznymi i DL (agregat klasyczny równy wynikowi tej samej sesji bez wierszy DL, kolumny rodziny DL, kaskada mieszana w rodzinie DL, PDF bez błędu); `pytest tests/`; `check_docs.py` bez błędów.

10.3. Weryfikacja zbiorcza ataków DL (regeneracyjnego i adwersarialnego z D4). [wykonane]
Wykonaj dopiero po `10.1`, `10.2` i wszystkich podpunktach `D4.1–D4.5` (sekcja `§D4` niżej). Akcje silnika uruchamiaj wyłącznie w kopii repozytorium (własny cwd, sprawdzony `storage_mgr.WORKSPACE_DIR`).
* Przeprowadź test integracyjny obu ataków DL (`dl_regen` i `dl_adv` z parametrami domyślnymi) w pełnym potoku `engine.benchmark()` (CLI oraz GUI `Atak`/`Lab`/`Analiza` przez `AppTest`) na `workspace/datasets/classic/` dla wszystkich wtyczek klasycznych, DCT-STDM z celu 12 oraz `HiDDeN` (raportowanego osobno), z atakami odniesienia `gaussian_noise` i `jpeg`.
* Zweryfikuj raportowanie rodziny DL w tabelach scenariuszy i w PDF (etap `10.2`) oraz to, że brak pobranych wag DL nie blokuje ataków klasycznych (w kopii repozytorium wagi przeniesione tymczasowo: `FileNotFoundError` w `app_errors.jsonl` wyłącznie dla wierszy DL, komplet wierszy klasycznych).
* Porównaj odporność przy równej degradacji obrazu: BER po `dl_regen` i `dl_adv` zestawiony z BER po `gaussian_noise` i `jpeg` o zbliżonym `attack_psnr` (scenariusz „Odporność a degradacja obrazu po ataku”).
Weryfikacja: `pytest tests/` zielony; `check_docs.py` bez błędów; wpis w `logs/dev_journal.md` z porównawczym podsumowaniem wpływu `dl_regen` i `dl_adv` na `BER`, `NCC` i `attack_psnr` oraz z czasem ataku na obraz na GPU i CPU.

---

### D4. Opracowanie ataku adwersarialnego

Realizuje podpunkty `1)–5)` punktu `D4` z `instrukcje.md` zgodnie ze specyfikacją `aplikacja.md` §D4 (projekt rekomendowany po przeglądzie literatury 2026-11-26, zatwierdzany w `D4.1`).

D4.1. (Podpunkt 1) Zatwierdzenie ścieżki optymalizacji, wyroczni, architektury, straty i podziału danych. [wykonane]
Przeczytaj `aplikacja.md` §D4, `01_PROJECT_ASSUMPTIONS.md` §4.3, §4.5 i §4.7 oraz wpis przeglądu literatury w `logs/dev_journal.md` (2026-11-26). Nie pisz kodu. Zmieniaj wyłącznie `logs/dev_journal.md` oraz (decyzja użytkownika 2026-11-26) `01_PROJECT_ASSUMPTIONS.md` §2 i §4.5 (rozmiar kopii `BOWS2`: 256x256).
* Przedstaw użytkownikowi projekt rekomendowany z `aplikacja.md` §D4 wraz z alternatywami i ich kosztem; po decyzji zapisz w `logs/dev_journal.md`:
  * **ścieżkę optymalizacji:** rekomendowane analityczne różniczkowalne odpowiedniki ekstraktorów (dekoder zastępczy z konstrukcji: transformaty `extract()` odtworzone w PyTorch, twarda decyzja zastąpiona marginesem – BPDA, Athalye i in. 2018; atak adaptacyjny, Tramèr i in. 2020); rezerwowo uczone dekodery zastępcze (Lukas i in. 2024 – w ich pracy jedyna droga dla nieróżniczkowalnych DwtDct i DwtDctSvd); odrzucone z uzasadnieniem: transfer z dekodera `HiDDeN` na metody klasyczne (problem transferowalności – WAVES §4.4; Wu i Chandrasekaran 2024), optymalizacja bezgradientowa (wymaga wtyczki w czasie ataku), PGD per obraz wg WAVES AdvEmb (dodatek F.3.1: 200 iteracji, krok 0,05ε – ok. 19 s na obraz na CPU; cel niezwiązany z BER; wariant z ResNet18 wykluczony z rankingu WAVES jako nieskuteczny, dodatek E.5);
  * **skład wyroczni:** w pętli gradientowej wtyczki o gładkiej regule decyzyjnej – DWT (Kundur), DWT-DCT (Singh), DWT-SVD (Lai i Tsai) oraz DCT-STDM (cel 12); LSB i DCT (Chang) wyłącznie w ewaluacji (kruche – niszczy je sama kwantyzacja), `HiDDeN` wyłącznie jako cel transferu (wagi CC-BY-NC, raportowany osobno);
  * **klucze i ładunki:** losowe ładunki profilu A i losowe `seed` wtyczek różne od 42 w treningu, ewaluacja z `seed = 42` (klucz benchmarku) – atak bez znajomości klucza (zasada Kerckhoffsa; klucze zastępcze – Lukas i in. 2024);
  * **generator i budżet:** residual U-Net na luminancji (wejście Y i stały kanał ε/ε_max, wyjście δ_Y = ε·tanh(G)), ostatnia warstwa inicjowana zerami (start od ataku tożsamościowego – wniosek z plateau HiDDeN-64), ε_train losowane z {2, 4, 6, 8} poziomów jasności (siatka WAVES 2/255–8/255);
  * **stratę i hiperparametry:** $L = \lambda_1(1-\text{SSIM}) + \lambda_2(0.5-\widetilde{\text{BER}})^2 + \lambda_3|\widetilde{\text{NCC}}|$ w postaci różniczkowalnej z `aplikacja.md` §D4 (cel BER = 0,5, nie 1,0); siatka kalibracji λ i ε_train (≤ 6 konfiguracji);
  * **podział danych (brak przecieku):** zbiór testowy `E.3` = pierwsze 100 nazw w kolejności `sorted()` z `workspace/datasets/BOWS2/cover/`; walidacja i trening wyłącznie z pozostałych 9900 plików (np. walidacja: pozycje 101–500, trening: od 501), opcjonalnie z domieszką `coco9k` (obrazy barwne); `workspace/datasets/classic/` i `src/` wyłączone; listy plików z SHA-256 w metadanych checkpointu i asercja rozłączności w skrypcie.
Weryfikacja: akceptacja decyzji przez użytkownika i wpis w `logs/dev_journal.md`.

D4.2. (Podpunkt 2) Różniczkowalne odpowiedniki ekstraktorów i test zgodności. [wykonane]
Przeczytaj `aplikacja.md` §D4, ustalenia `D4.1` i kod `extract()` wtyczek wyroczni. Utwórz `training/surrogate_extractors.py` i `tests/test_adversarial.py` (oraz wpisy w `05_PROJECT_STRUCTURE.md`):
* Dla każdej wtyczki wyroczni funkcja PyTorch: luminancja `Y` (B×512×512) [i `reference` dla wtyczki nieślepej] → marginesy decyzji `z` (B×K), odtwarzająca potok `extract()`: falki `db5`/`haar` z `mode="periodization"` (splot z dopełnieniem okresowym), DCT 8x8 jako mnożenie macierzy, `torch.linalg.svdvals` bloków 4x4, sortowanie trójek (Kundur), rzut i dither (STDM), głosowanie po powtórzeniach jako suma marginesów. Materiał klucza (permutacje, wektory rozpraszające, dither) pobieraj z funkcji wtyczki dla danego `seed`, bez przepisywania.
* Kwantyzacja obrazu do `uint8` i pomost RGB → Y jako zaokrąglenie z estymatorem straight-through.
Weryfikacja: `tests/test_adversarial.py` (pomijany bez `torch`): zgodność twardych bitów odpowiednika z `plugin.extract()` ≥ 99% dla każdej wtyczki wyroczni na 20 obrazach walidacyjnych × 3 klucze – na obrazach znakowanych oraz po `gaussian_noise` (σ = 2) i `jpeg` (Q = 90); transformaty zgodne z `pywt` i `scipy.fft` do 1e-4; gradient względem obrazu skończony i niezerowy; `pytest tests/`; `check_docs.py` bez błędów. Wtyczka poniżej progu zgodności przechodzi na dekoder uczony (rezerwa z `D4.1`) – decyzja w dzienniku.

D4.3. (Podpunkt 3) Implementacja środowiska treningowego `training/adversarial_env.py`. [wykonane]
Przeczytaj `aplikacja.md` §D4 i ustalenia `D4.1`. Utwórz `training/adversarial_env.py`, dodaj klasę generatora do `core/dl_attacks.py` i testy do `tests/test_adversarial.py`:
* Adapter w RAM jednego procesu: osadzanie prawdziwymi wtyczkami z pomostem YCbCr z `core/image_mgr.py` (losowy ładunek profilu A, losowy klucz ≠ 42) w procesach roboczych `DataLoader`, bez zapisu do `workspace/`; ewaluacja walidacyjna prawdziwym `plugin.extract()` i `core.metrics` (BER, NCC, `attack_psnr`, `attack_ssim`) dla wszystkich wtyczek, także spoza wyroczni, wraz z odniesieniem `gaussian_noise` o równym `attack_psnr`.
* SSIM różniczkowalne zgodne z `core.metrics.ssim` (okno 7x7 jednostajne jak domyślnie w `skimage`, różnica ≤ 1e-3); deterministyczne ziarno, opcjonalnie `torch.amp` na GPU; zapis stanu po każdej epoce i wznawianie (`--resume` – wniosek z D3); checkpoint z metadanymi: architektura i wersja, zakres ε_train, wtyczki wyroczni z `params`, zakres kluczy, listy plików treningowych i walidacyjnych z SHA-256, epoki, wagi λ.
* CLI: `python -m training.adversarial_env --data <folder> --output <checkpoint> [--epochs N] [--max-images M] [--device cuda] [--resume]`.
Weryfikacja: przebieg dymny (`--epochs 1 --max-images 4`) zapisuje checkpoint z kompletem metadanych i loguje SSIM, BER, NCC; wznowienie od zapisanego stanu działa; asercja rozłączności odrzuca plik ze zbioru `E.3`; test `|δ| ≤ ε`; `pytest tests/`; `check_docs.py` bez błędów.

D4.4. (Podpunkt 4) Trening, kalibracja i walidacja generatora ataku adwersarialnego. [wykonane]
Przeprowadź właściwy trening (GPU) na zbiorze ustalonym w `D4.1`. Zmieniaj wyłącznie (decyzja użytkownika 2026-11-27) `training/adversarial_env.py` (tryb `--evaluate` oceny zapisanego checkpointu z zatrzymaniem plikiem `.stop`), `tests/test_adversarial.py`, `.gitignore`, `05_PROJECT_STRUCTURE.md` (wpis `dl_adv_generator.pt`) i `logs/dev_journal.md`; potok siatka → wybór → trening finalny → ewaluacja uruchamiaj jako wznawialny skrypt roboczy w `agents/scratchpad/` (pomija ukończone etapy, wznawia przerwany, jeden plik zatrzymania dla całości), a jego komendy zapisz w dzienniku. Budżet (decyzja użytkownika 2026-11-27): siatka 8 epok na podzbiorze 2000 obrazów (walidacja 100 obrazów po epoce), wybór na 400 obrazach walidacji przy ε = 4, trening finalny 10 epok; wagami finalnymi jest najlepsza epoka treningu finalnego wg kryterium wyboru z `D4.1` (decyzja użytkownika 2026-11-27: wahania walidacji między epokami większe od 95% CI).
* Skalibruj λ1, λ2, λ3 i ε_train siatką ≤ 6 konfiguracji na zbiorze walidacyjnym; odrzucone konfiguracje i krzywe uczenia zapisz w `logs/dev_journal.md`.
* Oceń generator na walidacji z kluczem `seed = 42` dla ε ∈ {2, 4, 6, 8}: BER, NCC, `attack_psnr`, `attack_ssim` każdej wtyczki. **Przewaga adwersarialna:** ΔBER = BER(`dl_adv`) − BER(`gaussian_noise` o równym `attack_psnr`) z 95% CI po obrazach – bez przewagi atak nie różni się od szumu (wynik dopuszczalny, opisany jako negatywny, jak HiDDeN-64). **Transfer:** wtyczki spoza wyroczni (LSB, DCT, `HiDDeN`), opcjonalnie jeden przebieg leave-one-out (np. bez DCT-STDM).
* Wagi finalne zapisz w `core/checkpoints/dl_adv_generator.pt` (wyjątek w `.gitignore` przy rozmiarze ≤ 10 MB, w przeciwnym razie poza Gitem z instrukcją pobrania), a SHA-256 w dzienniku.
Weryfikacja: powtarzalna ewaluacja zapisanego checkpointu (dwa przebiegi z identycznym wynikiem); wpis z wynikami, ΔBER z 95% CI i SHA-256 w `logs/dev_journal.md`.

D4.5. (Podpunkt 5) Integracja wyuczonego ataku adwersarialnego `dl_adv` w `core/attack_mgr.py`. [wykonane]
Przeczytaj `01_PROJECT_ASSUMPTIONS.md` §4.3 i `aplikacja.md` §D4. Zmieniaj wyłącznie `core/dl_attacks.py`, `core/attack_mgr.py`, `.gitignore`, `tests/test_core.py`, `01_PROJECT_ASSUMPTIONS.md` §4.3 i `05_PROJECT_STRUCTURE.md`:
* `dl_adv(image, epsilon=4.0)` w rodzinie DL: `PARAM_RANGES["dl_adv"] = {"epsilon": (0.0, 8.0)}` (poziomy jasności, zakres treningu), `PARAM_INFO` (etykieta „Budżet perturbacji ε [poziomy jasności]”); wiersze `dl_adv` w obu tabelach `01_PROJECT_ASSUMPTIONS.md` §4.3.
* Leniwy import, jednorazowe ładowanie (`weights_only=True`), inferencja na urządzeniu wybranym automatycznie (§10: GPU, jeśli dostępne) w `torch.no_grad()`, walidacja metadanych checkpointu (architektura, wersja, zakres ε) → `ValueError`, brak pliku → `FileNotFoundError`. Obraz RGB: δ_Y dodane do R, G i B; obraz 2-D: do Y; na końcu `clip/round/uint8`.
* Testy w `tests/test_core.py` (pomijane bez wag): `epsilon = 0` zwraca obraz wejściowy; `max |I_a − I_w| ≤ ⌈ε⌉`; determinizm na CPU; kształty `(512, 512, 3)` i `(512, 512)` `uint8`; walidacja zakresu; 8 ataków klasycznych bez importu `torch`.
Weryfikacja: `pytest tests/` zielony; w kopii repozytorium `python -m cli.cli_app run src/example.png --plugin dwt --attack dl_adv` kończy się kodem 0; `check_docs.py` bez błędów.

---

### D1. Ładunek tekstowy: podpis SHA3 z redundancją i głosowaniem większościowym

Realizuje podpunkty `1)–5)` punktu `D1` z `instrukcje.md` zgodnie ze specyfikacją `aplikacja.md` §D1 (zlecenie użytkownika 2026-11-28; projekt po przeglądzie literatury: Darbon i in. 2001 – kod powtórzeniowy i głosowanie, Fernandez i in. 2023 – test dwumianowy podpisu; uzasadnienia i odrzucone warianty: `logs/dev_journal.md`). Wtyczki, kontrakt `embed()`/`extract()` i 18 kolumn `results.csv` pozostają bez zmian; nośnik podpisu jest zwykłym ładunkiem profilu A lub B. Przed `D1.1` użytkownik zatwierdza otwarte decyzje projektu (domyślne `L = 64`, podpis jawny bez klucza HMAC, rezygnacja z dawnego Profilu C – logo szarego 32 768 bitów); zmiana decyzji trafia do `aplikacja.md` §D1 i dziennika przed kodem.

D1.1. (Podpunkt 1) Rdzeń podpisu: skrót SHA3, kod powtórzeniowy, głosowanie i miary weryfikacji.
Przeczytaj `aplikacja.md` §D1, `01_PROJECT_ASSUMPTIONS.md` §3 i `03_TOOLS_AND_ENV.md` §3.1. Zmieniaj wyłącznie `core/payload_mgr.py`, `core/metrics.py`, `test.py`, `tests/test_core.py`, `tests/test_metrics.py`, `01_PROJECT_ASSUMPTIONS.md` §3.2 (wiersz trybu `signature`) i `03_TOOLS_AND_ENV.md` §3.1 (definicje miar podpisu):
* (1) **`core/payload_mgr.py`:**
  * stałe `SIGNATURE_LENGTHS = (32, 64, 128, 256)`, `DEFAULT_SIGNATURE_BITS = 64`, `SIGNATURE_TEXT_MAX_CHARS = 1024`;
  * `signature_bits(text, n_bits)` – NFC (`unicodedata.normalize`) → UTF-8 → `hashlib.sha3_256` → `np.unpackbits` w kolejności MSB-first → pierwsze `n_bits`; pusty tekst, same białe znaki, tekst ponad limit i `n_bits` spoza listy → `ValueError`;
  * `signature_hex()` i `signature_from_hex()` – zapis szesnastkowy `L/4` cyfr (manifest, panel podpisu);
  * `repeat_signature(signature, n_bits)` – kopia `k` na pozycjach `k·L … k·L + L − 1`, wymagane `n_bits % L == 0`;
  * `decode_signature(carrier, signature_length, capacity_bits)` – głosowanie większościowe pełnych kopii w `capacity_bits`; wynik z bitami podpisu, `copies` (`r_eff`) i `ties` (remis rozstrzyga kopia pierwsza); `r_eff = 0` → `ValueError`.
* (2) **`core/metrics.py`:**
  * `signature_threshold(n_bits, target=FPR_TARGET)` – próg w bitach z istniejącego `binomial_threshold()`, bez nowej implementacji rozkładu;
  * `verify_signature(reference, decoded, tau_bits)` – `hamming`, `signature_ber`, `verified` (`HD ≤ τ`) i `exact` (`HD = 0`);
  * `repetition_error_probability(p, copies)` – Darbon i in. 2001, tab. 1, z członem remisu dla parzystej liczby kopii;
  * `wilson_interval(successes, n, level=CONFIDENCE_LEVEL)` – 95% CI udziału (podpisy potwierdzone, odczyty dokładne, fałszywe potwierdzenia).
* (3) **`test.py`:** usuń pomocniczy profil `C` (logo szare, 8 bitów na piksel). Po redefinicji D1 narzędzie obsługuje wyłącznie profile z `payload_mgr.PROFILES`.
* (4) **Dokumentacja:** wiersz trybu `signature` w tabeli `01_PROJECT_ASSUMPTIONS.md` §3.2 (odesłanie do `aplikacja.md` §D1); w `03_TOOLS_AND_ENV.md` §3.1 definicje `HD`, BER podpisu, `τ_L`, `verified`, `exact`, `P_rep` i 95% CI Wilsona.
Weryfikacja: testy w `tests/test_core.py` i `tests/test_metrics.py`:
* wektor znany FIPS 202: `SHA3-256("abc") = 3a985da7…11431532`, pierwsze bity `00111010`;
* ten sam podpis dla `"zażółć"` w postaci złożonej i rozłożonej (NFC);
* round-trip `repeat_signature → decode_signature` dla każdego `L` w profilach A i B;
* korekcja `⌊(r − 1)/2⌋` błędnych kopii bitu i błąd przy większości błędnych kopii;
* remis przy parzystym `r` rozstrzygany kopią pierwszą i zliczany w `ties`; obcięcie do `capacity_bits`;
* `τ_L` = 6 / 19 / 46 / 102 dla `L` = 32 / 64 / 128 / 256; `P_rep(0,1; 3) = 0,028`; `P_rep(p, 2m) = P_rep(p, 2m − 1)`;
* przedział Wilsona dla `0/n` i `n/n` w `[0, 1]`.

Ponadto `pytest tests/` zielony, `check_plugins.py --calibration` bez zmian wyników (regresja `test.py`) i `check_docs.py` bez błędów.

D1.2. (Podpunkt 2) Tryb `signature` w silniku, zapis `signature_results.csv` i CLI.
Przeczytaj `aplikacja.md` §D1 oraz `02_ARCHITECTURE.md` §2–§4. Zmieniaj wyłącznie `core/engine.py`, `core/storage_mgr.py`, `cli/cli_app.py`, `tests/test_core.py`, `02_ARCHITECTURE.md` §2–§4 (tryb `signature` w `manifest.json`, `signature_results.csv`, opcje CLI) i `05_PROJECT_STRUCTURE.md` (opisy `payload_mgr.py`, `storage_mgr.py` i `current/`):
* (1) **Tryb ładunku (`core/engine.py`):**
  * `PAYLOAD_SIGNATURE = "signature"`; `PayloadSpec` z polami `text`, `hash`, `signature_bits` i `digest` o wartościach domyślnych `None`, więc manifesty starszych sesji czytają się bez zmian;
  * `label` = `signature:sha3-256:L=<L>:<8 cyfr szesnastkowych>`; `bits()` = `repeat_signature(signature_from_hex(digest), profile.n_bits)` – ten sam nośnik dla każdego obrazu;
  * `make_payload(mode, logo, seed, text=None, signature_bits=DEFAULT_SIGNATURE_BITS)`; argumenty `text` i `signature_bits` w `embed()`, `run()`, `benchmark()` i `evaluate_fpr()`;
  * walidacja przed przeniesieniem sesji: `L` dzieli długość profilu, a `capacity_bits // L ≥ 1` dla każdej wtyczki (inaczej `ValueError` z nazwą wtyczki).
* (2) **`signature_results.csv` (`core/storage_mgr.py`, `core/engine.py`):**
  * `SIGNATURE_RESULT_COLUMNS`, `signature_results_path()`, `write_signature_results(rows, marked, workspace)` (zastępuje wyłącznie wiersze o tej samej wartości `marked`) i `read_signature_results()` (brak pliku → pusta ramka, bez błędu dla starszych sesji);
  * `evaluate()` dopisuje wiersz podpisu do każdego wiersza `results.csv` sesji `signature` (`marked = True`, `raw_ber` równe `ber` wiersza);
  * `_fpr_stage()` dopisuje wiersze obrazów nieznakowanych (`marked = False`, `attack = none`);
  * cykl życia jak `fpr_results.csv`: nowy `0_cover/` usuwa plik, a ponowne `attack` lub `extract` przepisuje tylko wiersze `marked = True`.
* (3) **Plik własny:** `extract_file(…, text=None, signature_bits=DEFAULT_SIGNATURE_BITS)` – przy `text` odczyt przez głosowanie i weryfikacja (`FileExtraction.signature`: `hamming`, `tau_bits`, `verified`, `exact`, `ties`, skrót oczekiwany i odczytany). `text` i `logo` wykluczają się (`ValueError`).
* (4) **CLI (`cli/cli_app.py`):**
  * `--payload signature`, `--text` i `--signature-bits {32,64,128,256}` w `embed`, `run`, `benchmark` i `fpr`; brak `--text` przy `signature` → `typer.BadParameter`;
  * `extract --file … --text "…" [--signature-bits L]` wypisuje skrót oczekiwany i odczytany, `HD/L`, `τ_L`, werdykt i odczyt dokładny;
  * `session status` i nagłówek `report` z etykietą ładunku.
Weryfikacja: w kopii izolowanej repozytorium (własny `cwd` i sprawdzony `WORKSPACE_DIR`):
* `run src/example.png --plugin dwt --plugin dct_stdm --attack jpeg:quality=50 --attack cropping --payload signature --text "WATERapp 2026"` → `results.csv` (18 kolumn bez zmian) i `signature_results.csv` z wierszem na każdy wiersz wyników; wariant `none` → `exact = True`;
* potok trzech komend `embed`, `attack`, `extract` daje identyczny `signature_results.csv`;
* `fpr --payload signature` na `workspace/datasets/classic/` → wiersze `marked = False`;
* `extract --file` z tekstem poprawnym i błędnym → `verified` odpowiednio `True` i `False`;
* starsza sesja z `saved/` (bez `signature_results.csv`) czyta się bez błędu.

Ponadto `pytest tests/` zielony i `check_docs.py` bez błędów.

D1.3. (Podpunkt 3) Profil analizy podpisu w `core/report_mgr.py` i raporcie PDF (bez obrazów znaku).
Przeczytaj `aplikacja.md` §D1, `gui.md` §8 oraz `02_ARCHITECTURE.md` §3 (raport zbiorczy i PDF). Zmieniaj wyłącznie `core/report_mgr.py`, `cli/cli_app.py` (podsumowanie podpisu w `report`), `tests/test_report.py`, `02_ARCHITECTURE.md` §3 (raport PDF) i `gui.md` §8 (tabela scenariuszy):
* (1) **Dane:** `is_signature_session(manifest)`; `payload_text()` dla trybu `signature` (algorytm, `L`, `r`, tekst w cudzysłowie); `signature_summary(signature_results)` – grupowanie jak w raporcie zbiorczym (`plugin, params, profile, payload, attack, attack_params`, osobno `marked`): `n`, udział `verified` i `exact` z 95% CI Wilsona oraz średnie `raw_ber`, `signature_ber`, `hamming` i `ties`.
* (2) **Scenariusze podpisu** (wykrywane z `signature_results.csv`, ta sama lista w `Analiza` i PDF):
  * macierz algorytm × atak udziału podpisów potwierdzonych (adnotacja `k/n`, skala barw z okna „Wykresy”) i odczytów dokładnych;
  * zysk z głosowania: `signature_ber` względem `raw_ber` – punkty grup z 95% CI, krzywa `P_rep(p, r)` sesji, przekątna `y = x` „bez głosowania”, pozioma linia `τ_L / L` i linia odczytu losowego;
  * rozkład `HD` obrazów podpisanych (`none` i z atakiem) oraz nieznakowanych z planu FPR, z rozkładem `Bin(L, 1/2)` i progiem `τ_L`;
  * weryfikacja w funkcji parametru ataku (łamane punkt-do-punktu; warunek wykrycia jak „Przebieg parametru ataku”);
  * fałszywa weryfikacja (wiersze `marked = False`): liczba fałszywych potwierdzeń z 95% CI Wilsona względem `P_fa(τ_L)`.
* (3) **Bez obrazów znaku:** sesja podpisu nie generuje scenariusza „Znaki odzyskane” ani strony znaków w PDF. Czwarty panel strony obrazów etapów to panel tekstowy podpisu (skrót oczekiwany i odczytany, `HD/L`, werdykt) zamiast znaku odzyskanego. Pozostałe scenariusze `results.csv` (jakość, odporność kanału, kompromis, koszt czasowy) bez zmian.
* (4) **CLI `report`:** tabela `signature_summary` pod raportem zbiorczym, gdy sesja ma `signature_results.csv` (średnie w formacie `report_mgr.format_summary`, udziały z 95% CI).
Weryfikacja: `tests/test_report.py` z fiksturą sesji podpisu (wiersze podpisane i nieznakowane):
* wykrycie scenariuszy podpisu i brak scenariusza znaków;
* krzywa `P_rep` zgodna z `metrics.repetition_error_probability`; przedział Wilsona;
* PDF bez rysowania znaku (brak obrazu logo), strona etapów z panelem tekstowym;
* sesje `logo` i `random` z identyczną listą scenariuszy jak przed zmianą.

Ponadto `report --pdf` dla sesji podpisu kończy się kodem 0, a strony sprawdza się wizualnie przez zapis `Figure` do PNG w `agents/scratchpad/`; `pytest tests/` zielony; `check_docs.py` bez błędów.

D1.4. (Podpunkt 4) GUI: tryb „Podpis tekstowy (SHA3)” i widok „Weryfikacja podpisu”.
Przeczytaj `aplikacja.md` §D1 oraz `gui.md` §5, §6, §7.2, §7.4, §7.5, §7.6, §8 i §10; przed kodem skill `developing-with-streamlit` (dokumentacja Streamlit z `.venv`). Zmieniaj wyłącznie `gui/app.py` (okno „Pomoc”), `gui/views/__init__.py`, `gui/views/embedding.py`, `gui/views/extraction.py`, `gui/views/lab.py`, `gui/views/analysis.py`, `tests/test_core.py` (pomocniki GUI bez Streamlit) i `gui.md` §6–§8 i §10:
* (1) **Krok ładunku (`payload_step`: `Osadzanie` i kolumna 2 `Lab`):**
  * trzeci tryb `signature` z etykietą „Podpis tekstowy (SHA3)”;
  * kontrolki konfiguracji wspólnej `config-signature-text` (`st.text_input`, `max_chars = SIGNATURE_TEXT_MAX_CHARS`) i `config-signature-bits` (`st.segmented_control` 32 / 64 / 128 / 256), zachowywane po zmianie zakładki przez `ui.persist_configuration` i `_seed` (bez `value=` i `index=`);
  * podgląd tekstowy w kafelku o stałej wysokości – skrót w `st.code`, chipy `L`, `r = N/L`, `τ_L`, `P_fa` – zamiast podglądu logo, więc przełączenie trybów nie zmienia wysokości kafelka;
  * pusty tekst → `st.info` „Nie wybrano: treść podpisu” i nieaktywny przycisk akcji (W17); `st.warning` przy `r < 3` (głosowanie nie koryguje błędów).
* (2) **`Lab`:** tryb `signature` w planach 1–5 bez zmiany kontraktów planów; „Odpowiednik CLI” z `--payload signature --text "…" --signature-bits L`; piąta kolumna siatki kombinacji to „Podpis odczytany” (panel podpisu) zamiast „Znak odzyskany”; w planie 5 tryb `signature` jest ładunkiem zrównoważonym jak `random` (bez ostrzeżenia o referencji `Bin(K, 1/2)`).
* (3) **`Ekstrakcja`:**
  * wyniki sesji podpisu: kafelek obraz weryfikowany | panel podpisu (skrót oczekiwany i odczytany z wyróżnieniem różniących się cyfr `:red[…]`; chipy `HD/L`, `τ_L`, „podpis potwierdzony”, „odczyt dokładny”, BER kanału, remisy);
  * plik własny: przy wyborze „Podpis tekstowy” pola tekstu i `L` zamiast logo wzorcowego, przycisk „Zweryfikuj podpis” (`engine.extract_file(…, text=…)`), wynik w panelu podpisu bez obrazu znaku.
* (4) **`Analiza`:** trzecia opcja „Widok” w „Konfiguracji wykresów” – „Weryfikacja podpisu” (widoczna i domyślna wyłącznie dla sesji podpisu) z kafelkami scenariuszy z `D1.3`; pasek KPI sesji podpisu z „Podpisy potwierdzone” zamiast `passed`; kafelek „Znaki odzyskane” nie występuje; zestawienie dwóch sesji bez zmian.
* (5) **Okno „Pomoc” (`gui/app.py`):** opcje `--payload signature --text --signature-bits` oraz `extract --file … --text`.
Weryfikacja: `AppTest` w kopii izolowanej (skrypt jednorazowy w `agents/scratchpad/`):
* tryb podpisu w `Osadzanie` i `Lab` bez elementu obrazu w kafelku ładunku; `config-signature-*` zachowane po zmianie zakładki; blokada W17 przy pustym tekście;
* plan 1 z podpisem → siatka `Lab` z panelem podpisu, bez obrazu znaku;
* `Ekstrakcja` sesji oraz pliku własnego z tekstem poprawnym i błędnym;
* `Analiza` – widok „Weryfikacja podpisu” z kafelkami `D1.3`, bez kafelka znaków; sesja `random` bez zmian;
* brak zapisu do `workspace/` bez kliknięcia przycisku akcji;
* komenda „Odpowiednik CLI” z `Lab` odtwarza te same `results.csv` i `signature_results.csv`.

Ponadto `pytest tests/` zielony, `check_docs.py` OK, `pre-commit run --all-files` OK oraz ocena wizualna w przeglądarce.

D1.5. (Podpunkt 5) Przebieg kontrolny, porównanie z teorią i zamknięcie dodatku.
Przeczytaj `aplikacja.md` §D1. Zmieniaj wyłącznie `logs/dev_journal.md`, `aplikacja.md` §D1 (status „zrealizowany” i wnioski) oraz oznaczenia `[wykonane]`. Sesje wykonuj w kopii izolowanej i zapisuj w `workspace/saved/`:
* plan „Porównanie algorytmów” na `workspace/datasets/classic/` (5 obrazów): wszystkie wtyczki profilu A (z `HiDDeN`), 8 ataków klasycznych, ładunek `signature` z jednym tekstem dla `L = 32`, `L = 64` i `L = 256` oraz profil B z `L = 256` (bez `HiDDeN`);
* plan FPR z ładunkiem `signature` (`L = 64`) na tym samym zbiorze.

Zapisz w dzienniku:
* udział podpisów potwierdzonych i odczytów dokładnych algorytm × atak;
* zgodność empirycznego `signature_ber` z `P_rep(raw_ber, r)` dla ataków sygnałowych i odchylenie dla ataków geometrycznych i `cropping` (błędy skorelowane);
* liczbę fałszywych potwierdzeń na obrazach nieznakowanych względem `P_fa(τ_L)`;
* niewidoczność: PSNR i SSIM z ładunkiem `signature` w progach kalibracji wtyczek (40 ± 1 dB, SSIM ≥ 0,95);
* potwierdzenie albo korektę kompromisu `L` ↔ `r` z tabeli `aplikacja.md` §D1.

Włączenie sesji podpisu do benchmarku `E.3` rozstrzyga użytkownik przy `E.3` (zapis w dzienniku).
Weryfikacja: sesje zapisane z raportami PDF (kod 0); wpis z wynikami i wnioskami w `logs/dev_journal.md`; `pytest tests/` zielony; `check_docs.py` bez błędów; oznaczenie `[wykonane]` w `audyt_poprawki.md`, `instrukcje.md` i `CLAUDE.md` §5.

---

### 11. Dopracowanie zasad tworzenia pluginów

11.1. Utwardzenie kontraktu, skanu AST `test_plugin.py`, eliminacja duplikacji i pakiet dla autora zewnętrznego. [wykonane]
Przeczytaj `plugin.md` §1–§7 oraz `projekt.md`. Zmieniaj `plugins/base_plugin.py`, `core/engine.py`, `test_plugin.py`, `agents/tool/check_plugins.py`, `plugins/plugin_template.py`, `tests/test_core.py` (oraz ewentualnie doprecyzuj sformułowania w `plugin.md` §7):
* (1) **Utwardzenie skanu AST w `test_plugin.py`:** zablokuj operacje I/O z `skimage.io`, `scipy.io`, `torchvision.io`, `torch.hub` i `imageio`, a jednocześnie rozpoznawaj obiekt wywołania tak, aby prywatne/instancyjne metody typu `self.load()` lub `self.save()` nie dawały fałszywych odrzuceń.
* (2) **Kontrola dynamicznej pojemności i zgodności z planem FPR:** dodaj w `test_plugin.py` sprawdzenie, że `effective_capacity_bits()` (z `9.1`) zwraca dodatnią liczbę całkowitą spójną z `max_capacity_bits` przy domyślnych `params` oraz poprawnie aktualizuje się dla niestandardowych wartości `params`, jeśli wtyczka ją nadpisuje; sprawdź również, że `extract()` działa bez błędu na nieznakowanym obrazie naturalnym (a dla `is_blind=False` także dla pary dwóch różnych obrazów nośnych – wymaganie planu FPR z `plugin.md` §3).
* (3) **Samowystarczalność pakietu wdrożeniowego:** zaktualizuj `plugins/plugin_template.py` zgodnie z najnowszym kontraktem (w tym chronione pomocniki `BasePlugin`) i zweryfikuj, czy zestaw `plugin.md` + `projekt.md` + `plugins/plugin_template.py` zawiera wszystkie aktualne wymagania dla zewnętrznego inżyniera (Cel 12) bez konieczności czytania kodu `core/`.
* (4) **Eliminacja duplikacji w narzędziach weryfikacji i bazie wtyczek:**
  * Usuń w `test_plugin.py` zduplikowane doklejanie `"requires_gpu"` do `REQUIRED_CONFIG_KEYS` – użyj bezpośrednio `engine.REQUIRED_CONFIG_KEYS` (zaktualizowanego w `9.1`).
  * Wydziel wspólną funkcję `is_builtin_plugin(path)` w `core/engine.py` i zastąp nią powielone sprawdzanie ścieżki `plugins/` w `core/engine.py` oraz `test_plugin.py`.
  * Współdziel domyślne stałe kalibracyjne (`39–41 dB`, domena `Spatial`, profil `A`) między `test_plugin.py` a `agents/tool/check_plugins.py`.
  * Dodaj w `plugins/base_plugin.py` chronione metody pomocnicze walidacji wejścia i parametrów (`_validate_image`, `_validate_payload`, `_require_in_range` z odrzucaniem `NaN`/`inf` i `bool` jako liczby, `_require_choice`) ujednolicające typy wyjątków (`TypeError` dla braku `np.ndarray`, `ValueError` dla złego `dtype`/kształtu/ładunku/zakresu) bez naruszania samowystarczalności pliku wtyczki, i zastosuj je w `plugins/plugin_template.py` (`plugin.md` §1.2, `projekt.md` §3–§4).
Weryfikacja: `pytest tests/test_core.py` (testy nowych reguł AST: blokada `skimage.io.imread`, przepuszczenie `self.save()`, kontrola dynamicznej pojemności i pomocników `BasePlugin`); `python test_plugin.py --plugin` dla wszystkich 5 wtyczek klasycznych i kopii `plugin_template.py` kończy się kodem 0; `check_docs.py` bez błędów.

11.2. Poprawki merytoryczne, terminologiczne i ujednolicenie walidacji wtyczek klasycznych. [wykonane]
Przeczytaj `plugin.md` §1.3, §1.4, §4.3, §4.4 i §4.5. Zmieniaj wyłącznie `plugins/classic/*.py` (głównie `dwt_plugin.py`, `dwt_svd_plugin.py`, `dwt_dct_plugin.py`, a w zakresie punktu (4) także `lsb_plugin.py`, `dct_plugin.py`) oraz `tests/test_core.py`:
* (1) **`dwt_plugin.py` (Kundur & Hatzinakos 1998):** zmień `"tunable": True` dla parametru `extraction_levels` (umożliwia badanie trybu `"coarsest"` vs `"all"` z Rys. 3 artykułu w GUI i planerze bez łamania domyślnego `"all"`).
* (2) **`dwt_svd_plugin.py`:** w `_quantize_largest()` zaostrz warunek z `quantized < second` na `quantized <= second` (eliminacja zamiany kolejności wartości osobliwych przy równości), zbadaj przyczynę anomalii `gaussian_blur` (`BER ≈ 0,747`) i zachowanie na blokach płaskich (`S[0] ≈ 0`), a wnioski zapisz w docstringu „Odstępstwa od artykułu” i `logs/dev_journal.md`. Decyzja użytkownika po pomiarze: warunek `<` pozostawiony (równość zachodzi tylko w bloku zerowym; `<=` obniżało PSNR profilu A z 40,37 do 36,80 dB), wyjątek bloku zerowego dopisany do `plugin.md` §4.5.
* (3) **`dwt_dct_plugin.py`:** popraw opis w docstringu z `"Semi-Blind"` na `"Non-Blind (nieślepa)"`, aby był spójny z `is_blind=False` i `plugin.md` §1.4.
* (4) **Ujednolicenie walidacji i stałych parametrów we wtyczkach klasycznych:** zastąp powieloną walidację obrazu/ładunku i niespójne typy wyjątków (`TypeError` vs `ValueError` przy złym `dtype`) chronionymi metodami z `BasePlugin` (`11.1`), a granice `min`/`max` sprawdzane w `__init__` czytaj ze wspólnych stałych modułu lub z `PLUGIN_CONFIG["params"]` (jedno źródło prawdy).
Weryfikacja: `python agents/tool/check_plugins.py --calibration` 5/5 (wszystkie metryki kalibracyjne w progach); `pytest tests/` zielony; wpis w `logs/dev_journal.md`.

---

### 12. Nowy odporny algorytm DCT lub metoda z literatury

Wtyczkę z tego celu opracował zewnętrzny inżynier wyłącznie na podstawie `plugin.md`, `projekt.md` oraz `plugins/plugin_template.py` (praktyczny test modułowości i jakości dokumentacji projektu). Plik `workspace/plugins/dct_stdm_plugin.py` (DCT-STDM, Chen i Wornell 2001) pozostaje w katalogu wtyczek użytkownika jako demonstracja trybu Plug and Play.

12.1. Wybór publikacji i przygotowanie karty zadania dla zewnętrznego inżyniera. [wykonane]
* Wybrano wariant A (klasyczny odporny DCT średniopasmowy): STDM – spread-transform dither modulation w średnim paśmie bloków 8×8 DCT kanału Y (B. Chen, G. W. Wornell, „Quantization Index Modulation…”, IEEE Trans. Inf. Theory 47(4), 2001, DOI 10.1109/18.923725, §V-B). Wtyczka uzupełnia kruchy, odwracalny `dct_plugin.py` (Chang i in. 2007).
* Pracę zlecono na podstawie pakietu handoff: artykuł, `agents/project_rules/plugin.md`, `agents/project_rules/projekt.md`, `plugins/plugin_template.py`, `test.py` oraz `test_plugin.py`. Zasady z `plugin.md` zostały przetestowane w praktyce przez zewnętrznego wykonawcę.
* Dostarczony plik: `workspace/plugins/dct_stdm_plugin.py` (klucz `dct_stdm`, `is_blind=True`, profile A i B, `Δ = 132`).
* Rola dotychczasowego `dct_plugin.py` (wariant RDH/kruchy w celach porównawczych albo jawne oznaczenie w dokumentacji jako RDH) jest rozstrzygana w `12.3`.
Weryfikacja: wpis decyzji w `logs/dev_journal.md`.

12.2. Odbiór i weryfikacja dostarczonej wtyczki `workspace/plugins/dct_stdm_plugin.py`. [wykonane]
* Uruchom `python test_plugin.py --plugin workspace/plugins/dct_stdm_plugin.py` (wymagany kod wyjścia `0` – „WYNIK: PRZYJĘTO”).
* Uruchom `python test.py --plugin workspace/plugins/dct_stdm_plugin.py --profile A --psnr-range 39 41` (wymagany kod wyjścia `0`, PSNR 40 ± 1 dB, SSIM ≥ 0,95, BER ≤ 0,01) oraz sprawdź profil B (deklarowany w docstringu: 34,02 dB, SSIM 0,834 – poza progiem kalibracji, tylko odnotować).
* Potwierdź na `src/example.png` wartości kalibracji podane w docstringu jako „do potwierdzenia” (zestaw kontrolny inżyniera: `astronaut`, odtworzony pomost YCbCr).
* Przeprowadź przegląd kodu pod kątem `plugin.md` §2 krok 7 (mapowanie równań, „Odstępstwa od artykułu”) i §6 (brak antywzorców, brak danych pomocniczych z ładunku, brak operacji I/O, determinizm).
* Odnotuj w `logs/dev_journal.md` uwagi zewnętrznego inżyniera do `plugin.md` (niejasności w specyfikacji, wnioski z testu zasad).
Weryfikacja: wynik `test_plugin.py` i `test.py --psnr-range 39 41` z kodem 0 oraz notatka z odbioru w `logs/dev_journal.md`.

12.3. Włączenie nowej wtyczki do potoku porównawczego (bez przenoszenia z `workspace/plugins/`). [wykonane]
* Plik pozostaje w `workspace/plugins/` (wtyczka użytkownika, `05_PROJECT_STRUCTURE.md` bez zmian).
* Zweryfikuj automatyczne wykrywanie w `cli/cli_app.py plugins`, `Menu` (`gui/views/home.py`), `Osadzanie`, `Lab` i `Analiza`, bez żadnej ingerencji w kod `core/`, `cli/` ani `gui/` (dowód architektury Plug and Play!).
* Zdecyduj z użytkownikiem o roli `dct_plugin.py` i zapisz decyzję w `logs/dev_journal.md`. Decyzja użytkownika (2026-11-26): kruchy punkt odniesienia RDH we wszystkich porównaniach (obok LSB) z nazwą wyświetlaną `DCT-RDH` (klucz `dct` bez zmian). Zmieniaj (po weryfikacji wykrywania): `plugins/classic/dct_plugin.py` (`PLUGIN_CONFIG["name"]`), `tests/test_core.py` i `tests/test_report.py` (oczekiwane nazwy), `agents/project_rules/plugin.md` §1.3 (lista akronimów), `agents/prompts/gui.md` (przykłady tytułów) oraz docstring `plugin_title` w `gui/views/__init__.py` (wyłącznie tekst przykładu); opisy w `README.md` i `docs/` – w `E.1`/`E.2`.
* Wykonaj próbny bieg porównawczy `dct_stdm` przeciwko `dct_plugin.py` (Chang 2007) na `jpeg` i `gaussian_noise`, zapisując obserwacje w `logs/dev_journal.md`.
Weryfikacja: `python agents/tool/check_plugins.py --calibration` przechodzi dla wszystkich wtyczek (w tym nowej); `pytest tests/` i `check_docs.py` bez błędów.

---

### 13. Poprawki rozjazdów specyfikacji interfejsów i logiki – weryfikacja

13.1. Usunięcie rozjazdów specyfikacji oraz duplikacji w GUI, CLI i warstwie I/O. [wykonane]
Przeczytaj `02_ARCHITECTURE.md` §4 oraz `gui.md` §3, §5, §7.1 i §7.3. Zmieniaj `gui/app.py`, `gui/views/__init__.py`, `gui/views/home.py`, `gui/views/embedding.py`, `gui/views/attack.py`, `gui/views/extraction.py`, `gui/views/lab.py`, `gui/views/analysis.py`, `cli/cli_app.py`, `core/image_mgr.py`, `core/payload_mgr.py`, `core/storage_mgr.py`, `core/engine.py` oraz odpowiednie testy w `tests/`:
* (1) **`gui/app.py` (okno „Pomoc”):** uzupełnij listę komend CLI w oknie „Pomoc” o brakujące polecenia (`import --plugin`, `plugins --remove`, `import --region`, `logo`, komendę planu FPR) zgodnie z `02_ARCHITECTURE.md` §4.
* (2) **`gui/views/attack.py`:** usuń pozostałe bloki `st.form` w trybie sesji (spójność z konfiguracją wspólną W23 / zadaniem 8.8b), zachowując warunek, że żadna zmiana kontrolki nie uruchamia silnika bez kliknięcia przycisku akcji.
* (3) **`cli/cli_app.py`:** dodaj `attack_psnr` i `attack_ssim` do `RESULT_DISPLAY_COLUMNS`, aby tabela wyników w terminalu pokazywała pełny zestaw metryk jakości po ataku jak w GUI.
* (4) **Brak wewnętrznych ścieżek w UI:** usuń odwołania do `agents/project_rules/...` z komunikatów użytkownika w `gui/views/home.py` i `cli/cli_app.py` (zastąp czytelnym opisem odsyłającym do dokumentacji / Pomocy).
* (5) **Eliminacja duplikacji i zabezpieczenie stanu w warstwie GUI (`gui/views/`):**
  * Napraw `manifest_plugins()` w `gui/views/__init__.py`, aby wyznaczało klucz wtyczki przez `manifest_plugin_key()` zamiast `engine.get_plugin(plugin["path"])` (brak `FileNotFoundError` w `embedding.py`/`attack.py`, gdy sesja odnosi się do usuniętej wtyczki użytkownika).
  * Ujednolić budowanie i odczyt kluczy `st.session_state` w `gui/views/__init__.py` przez wspólną parę pomocników używaną zarówno przez kontrolki (`plugin_queue_tiles`, `plugin_range_bounds_control`, `attack_range_bounds_control`), jak i funkcje odczytu (`_state_params`, `_state_plugin_requests`, `_state_attacks`).
  * Wydziel powielone bloki widoków do `gui/views/__init__.py`: obsługę kroku „Własny obraz” (wspólną dla `attack.py` i `extraction.py`), podgląd pojedynczego nośnika (wspólny dla `embedding.py` i `lab.py`), pomocnik `_options_key` (wspólny dla `extraction.py` i `analysis.py`) oraz zastąp ręczną stałą `PAYLOADS_DIR` wywołaniem `storage_mgr.payloads_dir()`.
* (6) **Ujednolicenie ścieżek, kaskad i parsowania opcji (`core` ↔ `cli` ↔ `gui`):** zastąp powieloną konwersję ścieżek (`_display_path`/`_from_stored_path` w `engine.py` vs `display_path`/`project_path` w `gui/views/__init__.py`), parsowanie parametrów wtyczek i flag logicznych (`_parse_plugin_option`, `_parse_bool`, `as_bool`) oraz formatowanie kaskad ataków wspólnymi funkcjami w `core/`.
* (7) **Ujednolicenie skanowania katalogów obrazów i dekodowania plików (`core/`):**
  * Wydziel wspólną funkcję listowania plików obrazów (z `is_file()`, `SUPPORTED_EXTENSIONS` i jednolitym deterministycznym sortowaniem bez rozbieżności wielkości liter) oraz sprawdzania kolizji nazw bazowych (`stem`), zastępując powielone implementacje w `engine.resolve_images()`, `storage_mgr.scan_import_folder()` i `gui/views/__init__.py`.
  * Wydziel w `core/image_mgr.py` wspólny pomocnik bezpiecznego dekodowania pliku ze świadomością plików zastępczych w chmurze (`_is_unavailable_locally`) i użyj go w `payload_mgr.load_logo()` oraz `load_logo_rgb()` (usuwając jednocześnie podwójny odczyt z dysku dla plików bez kanału alfa w `load_logo_rgb()`).
Weryfikacja: `pytest tests/` zielony (w tym test regresyjny `manifest_plugins()` dla usuniętej wtyczki użytkownika oraz spójności sortowania obrazów); przegląd ręczny lub `AppTest` dla okna „Pomoc”, `Home` i `Attack` oraz test wyjścia CLI `run` / `report`.

13.2. Poprawki logiki generowania raportów PDF (`core/report_mgr.py`). [wykonane]
Przeczytaj `02_ARCHITECTURE.md` §3 oraz `gui.md` §8. Zmieniaj `core/report_mgr.py` i `tests/test_report.py`:
* (1) **Paginacja `_text_page()`:** dodaj automatyczne dzielenie długich bloków tekstowych (szczególnie listy 100 obrazów w sekcji manifestu z `E.3`) na kolejne strony A4 bez obcinania linii poza dolnym marginesem.
* (2) **Spójność kolorów i kolejności z `workspace`:** przekazuj argument `workspace` (lub ścieżkę katalogu roboczego) do `plugin_order()` i `plugin_color()`, aby wtyczki użytkownika w raportach PDF i testach izolowanych zawsze otrzymywały deterministyczne kolory.
* (3) **Spójne wykrywanie wariantów osadzonych (`_embedded_branches`):** odczytuj pary `(plugin_key, params)` z `manifest.json` sesji (z bezpiecznym fallbackiem dla starszych sesji), spójnie z `gui/views/attack.py`, zamiast dzielenia nazw plików z `1_embedded/` po prefiksie (uniknięcie kolizji przy podkreśleniach w nazwach obrazów lub krótkich kluczach typu `dwt` vs `dwt_svd`).
* (4) **Odczyt flagi `passed` (uzupełnienie po `13.1` (6)):** zastąp `report_mgr._is_true` wspólną funkcją `storage_mgr.as_bool` (tekst `true` bez względu na wielkość liter, pusta komórka `NaN` to `False`), spójnie z CLI i GUI.
Weryfikacja: dopisz testy w `tests/test_report.py` dla manifestu ze 100 obrazami (weryfikacja wielostronicowości bez utraty treści), wtyczki użytkownika w izolowanym `workspace`, wykrywania gałęzi dla nazwy obrazu z podkreśleniami oraz udziału `passed` dla flag tekstowych i pustej komórki; uruchom `pytest tests/test_report.py`.

13.3. Weryfikacja regresyjna i równoważność GUI ↔ CLI (dwa przebiegi).
Przeczytaj `02_ARCHITECTURE.md` §4 i `gui.md` §10. Etap wykonywany jest **dwukrotnie**:
* **Przebieg 1 (po `13.2`, przed `11.1`):** [wykonane]
  * Wykonaj kompleksowy test `streamlit.testing.v1.AppTest` (skrypt jednorazowy w `agents/scratchpad/`, niezatwierdzany w repozytorium) obejmujący wszystkie 7 zakładek po refaktoryzacji `9` + `13.1` + `13.2`: brak wyjątków, zachowanie konfiguracji wspólnej, gotowość przycisków W17, brak zapisu do `workspace/` przy zmianie kontrolek bez kliknięcia, szablony planera (w tym FPR i porównanie dwóch sesji z `9.4`) oraz okno „Pomoc”.
  * Zweryfikuj równoważność potoku `embed → attack → extract` wykonanego w GUI i w CLI na tym samym obrazie dla metod klasycznych (identyczne metryki `psnr`, `ssim`, `attack_psnr`, `attack_ssim`, `ber`, `ncc`, `passed`).
  * Po zaliczeniu oznacz przebieg 1 w `logs/dev_journal.md` (punkt `13` w `instrukcje.md` pozostaje otwarty do przebiegu 2).
* **Przebieg 2 (po `10.3`, przed `E.3`):**
  * Powtórz pełny test `AppTest` 7 zakładek i weryfikację równoważności GUI ↔ CLI z uwzględnieniem poprawek ergonomii, symetrii i deduplikacji z etapów `13.4`–`13.7`, nowej wtyczki z Celu `12`, obu ataków DL (`dl_regen` i `dl_adv` z Celu `10` / `D4`) oraz trybu ładunku `signature` z dodatku `D1` (profil analizy podpisu bez obrazów znaku), potwierdzając brak regresji dla ataków klasycznych i trybów `logo`/`random` oraz bezbłędną pracę sesji z atakami DL i sesji podpisu.
  * Po zaliczeniu oznacz cały etap `13.3` i Cel `13` jako `[wykonane]` w `audyt_poprawki.md`, `instrukcje.md` i `CLAUDE.md` §5.
  * **Notka – stan przebiegu 2 (2026-11-28, decyzja użytkownika):** część bez trybu `signature` wykonana przed `D1` i zaliczona: skrypt `agents/scratchpad/apptest_133b.py` w kopii `agents/scratchpad/iso_133b/` – 142 kontrole, 0 niezaliczonych (potok GUI ↔ CLI na 6 wtyczkach z DCT-STDM i 10 atakach z `dl_regen`/`dl_adv`, 5 planów `Lab` wobec „Odpowiednika CLI”, blokady Celu G, `Analiza`, zestawienie sesji, PDF, `Sesja`); `pytest tests/` 599 passed, `check_docs.py` OK, `pre-commit` Passed. Etap `13.3` i Cel `13` pozostają otwarte: po `D1.5` ten sam skrypt dogrywa część `signature` i dopiero wtedy etap otrzymuje `[wykonane]`. Rozbieżności wykryte w przebiegu poprawiono poza listą plików etapu (decyzja użytkownika 2026-11-28; zmienione `gui.md` §2, §3, §7.5, §8, §10, `plugin.md` §1.3, `plugins/classic/dwt_plugin.py`, `core/report_mgr.py`, `tests/test_report.py`): (1) dwa okna `st.dialog` powiększenia znaków w `gui/views/analysis.py` i (2) reguła `.st-key-config-plan button` z `font-size` w `gui/theme.css` (obie z decyzji 2026-11-28) dopisane do `gui.md` bez zmian w kodzie; (3) opis parametru `extraction_levels` wtyczki DWT cytuje artykuł jako „rozdz. 4 i rys. 3” zamiast `§4`, a zakaz `§` w opisach `PLUGIN_CONFIG` zapisano w `gui.md` §10 i `plugin.md` §1.3; (4) podpisy punktów strony kompromisu PDF nie nachodzą na siebie (`report_mgr._place_point_labels`, punkt przebiegu podpisany samą wartością parametru, jeden podpis wariantu przy bliskich punktach obu rodzin ataków; test `test_tradeoff_point_labels_of_close_sweep_points_do_not_overlap`).
Weryfikacja (każdy przebieg): `pytest tests/` zielony; `check_docs.py` bez błędów; podsumowanie testów w `logs/dev_journal.md`.

13.4. (Priorytet P0) Ergonomia paneli, zwijany panel `Lab` i symetria przycisków (układ 2+1 i `Session` 3+2). [wykonane]
Przeczytaj `gui.md` §5, §6, §7.1, §7.3, §7.5, §7.7 i §10. Zmieniaj wyłącznie `gui/app.py`, `gui/views/__init__.py`, `gui/views/attack.py`, `gui/views/lab.py`, `gui/views/session.py` i `gui/views/home.py`:
* (1) **Symetria przycisków 2+1 w kafelkach listy kaskad i przyciskach pomocniczych (`gui/views/__init__.py`):**
  * W `_render_cascade_entry()` nadaj `width="stretch"` obu przyciskom w wierszu 1 (`Edytuj` i `Usuń` w `st.container(horizontal=True, wrap=False)` albo `st.columns(2)`) oraz samotnemu przyciskowi `Dodaj krok` w wierszu 2, tak aby `Dodaj krok` miał dokładnie tę samą szerokość co oba przyciski powyżej wraz z przerwą między nimi.
  * Nadaj `width="stretch"` przyciskowi `Dodaj atak` (`attack_list_control()`), przyciskom importu (`_image_import_button()`), przyciskowi `Wybierz folder…` (`folder_choice_control()`), przyciskom resetu kadru (`region_selector()` – `Kadr środkowy` / `Cały obraz`), parom przycisków `Zatwierdź` / `Anuluj` (`_image_import_pending()`, `_folder_import_pending()`) oraz `Zatwierdź krok` / `Anuluj` (`_step_editor()`, w układzie bez zawijania równej szerokości).
  * W `gui/views/home.py` nadaj `width="stretch"` przyciskowi `Usuń` na kafelku wtyczki użytkownika (`_plugin_card()`) oraz spójne wyrównanie przyciskowi `Zamknij raport` (`_render_plugin_report()`).
* (2) **Eliminacja rozciągania sąsiednich paneli w `Attack` (`gui/views/attack.py`):**
  * W `_render_session_builder()` i `_render_own_file_builder()` utwórz pełnoszerokościowy kontener `attack_grid = st.container()` **pod** wierszem wyboru (`st.columns([1, 2])` / `st.columns([1, 2, 1])`) i przekaż go jako `grid=attack_grid` do `ui.attack_steps(preview, grid=attack_grid)` (identycznie jak w `Lab` i planerze `Analysis`). Kafelki listy kaskad układają się w 4-kolumnowej siatce pod wierszem wyboru zamiast rozciągać pionowo kafelki `1. Obraz do podglądu`, `1. Obraz własny` i `3. Zapis`.
* (3) **Symetria kafelków akcji w `Session` i wyrównanie „Pomocy” (`gui/views/session.py`, `gui/app.py`):**
  * W `gui/views/session.py` (`_render_actions()`) zmień drugi wiersz akcji z `delete_column, clear_column, _ = st.columns(3)` na `delete_column, clear_column = st.columns(2)`, aby oba kafelki wiersza 2 wraz z przerwą domykały pełną szerokość 3 kafelków wiersza 1 (bez pustej trzeciej kolumny).
  * W `gui/app.py` (`main()`) osadź `st.popover("Pomoc", icon=":material/help:")` w kontenerze `st.container(horizontal=True, horizontal_alignment="right")` w prawej kolumnie paska sesji, aby wyrównać go do prawej krawędzi razem z przyciskiem `Eksport PDF` w nagłówkach widoków.
* (4) **Zwijany panel konfiguracji w `Lab` (`gui/views/lab.py`):**
  * Zastąp niezwijany kafelek `ui.tile(ui.TILE_INPUT, "lab-configuration")` w `_render_configuration()` zwijanym panelem `ui.panel("Konfiguracja analizy pojedynczej", PANEL_KEY, expanded=results is None)` z funkcją zwrotną `on_click=ui.collapse_panel` na przycisku `Uruchom analizę` (spójnie z `Embedding`, `Attack`, `Extraction` i `Analysis`). **Zachowaj 4-kolumnowy wiersz wyboru (`st.columns(4)`) bez zmian układu** (decyzja użytkownika 2026-11-26).
* (5) **Poprawki po przeglądzie (decyzja użytkownika 2026-11-26, `gui/views/__init__.py`, `gui/views/embedding.py`, `gui/views/attack.py`, `gui/views/extraction.py`):**
  * Kafelek pozycji listy kaskad objętej zakresem parametru ataku pokazuje zakres ustawiony do analizy: chip kroku z tekstem `start..stop..step` i tag `orange` „Zakres <atak>.<parametr> · <n> wariantów” (dymek – wartości z `engine.range_values`); kafelki rysuje `ui.cascade_grid` po kontrolce zakresu. Silnik bez zmian (rozwinięcie zakresu i równe ważenie kategorii już istnieją).
  * Przejścia do kolejnych zakładek pod wynikami (`Embedding`, `Attack`, `Extraction`) w stylu przycisku: `ui.stage_links` (`st.button` `secondary`, `width="stretch"`, jeden wiersz `st.columns(n)`, `st.switch_page` z `query_params`) zamiast `st.page_link`. [wykonane]
Weryfikacja: `pytest tests/` zielony; `check_docs.py` OK; `pre-commit run --all-files` OK; `AppTest` w kopii izolowanej dla 7 zakładek (brak wyjątków, zwijanie panelu `Lab` po uruchomieniu, `Attack` z siatką 4 kolumn, `Session` 3+2) i ocena wizualna w przeglądarce; wpis w `logs/dev_journal.md`.

13.5. (Priorytet P1) Eliminacja duplikatów paneli i przycisków w widokach GUI. [wykonane]
Przeczytaj `gui.md` §3, §6, §7.1, §7.2, §7.3, §7.4, §7.5, §7.6, §7.7 i §10. Zmieniaj wyłącznie `gui/views/__init__.py`, `gui/views/home.py`, `gui/views/embedding.py`, `gui/views/attack.py`, `gui/views/extraction.py`, `gui/views/analysis.py` i `gui/views/session.py`:
* (1) **Jedna lista wybranych algorytmów (`gui/views/__init__.py`):**
  * Usuń zduplikowaną pionową listę wpisów `#n · <name>` z przyciskami `Usuń` z `plugin_queue_editor()` (w kolumnie wyboru zostają wyłącznie `st.selectbox` „Algorytm”, przycisk `Dodaj do analizy`, krótki podpis przy pustej liście i kontrolka zakresu parametru algorytmu).
  * Przenieś czerwony przycisk `Usuń` (`danger_key`, `width="stretch"`) do każdego kafelka wpisu w `plugin_queue_tiles()` jako jedyne miejsce usuwania algorytmu z analizy. **Zachowaj 4-kolumnowy panel w `Lab` i `Analysis` bez zmian struktury kolumn** (decyzja użytkownika 2026-11-26).
* (2) **Pełna deduplikacja przycisków nawigacji i trybu `Folder` (decyzja użytkownika 2026-11-26):**
  * **`Home` (`gui/views/home.py`):** usuń z kafelka opisowego przycisk `Znakowanie` (duplikat zakładki `Embedding`); przenieś przycisk `Załaduj swój algorytm` z kafelka opisowego do nagłówka sekcji `Wtyczki znakowania` (obok zarządzania kafelkami wtyczek), a `_render_plugin_report()` wyświetlaj bezpośrednio pod tym nagłówkiem; w kafelku opisowym zostaje wyłącznie `Zaplanuj badanie`.
  * **`Extraction` (`gui/views/extraction.py`):** usuń przycisk `Analiza statystyczna` z nagłówka `page_header` (w nagłówku zostaje wyłącznie `Eksport PDF`, jak w `Analysis`); umieść odnośnik `st.page_link` „Przejdź do zakładki Analysis (Analiza statystyczna)” z `query_params={"session": "current"}` na dole strony pod wynikami sesji (spójnie z `Embedding` i `Attack`).
  * **Tryb `Folder` (`gui/views/__init__.py`, `embedding.py`, `analysis.py`):** w `image_source_step()` dla `SOURCE_KIND_FOLDER` usuń zduplikowany przycisk `Wczytaj z dysku…` i pozostaw wyłącznie `Wczytaj folder…` (`width="stretch"`, bez zbędnego `source_import_controls` z dwoma niezależnymi podglądami); `Wczytaj z dysku…` zostaje wyłącznie w trybach pojedynczego obrazu (`Embedding` „Jeden obraz”, `Lab`, plik własny w `Attack`/`Extraction`).
* (3) **Konsolidacja paneli u góry `Analysis` i ukrycie nieużywanych ataków w trybie samego FPR (`gui/views/analysis.py`, `gui/views/__init__.py`):**
  * Scal kafelek `Źródło wyników` z kafelkiem `Konfiguracja sesji <slot> (manifest.json)` w jeden spójny blok (usuń powielone `_session_description()`), a kafelek `Konfiguracja wspólna (następne uruchomienie)` wyświetlaj obok niego wyłącznie, gdy `Planer badania` jest zwinięty (przy otwartym planerze unikamy duplikowania otwartych kontrolek).
  * W `_render_planner()` dla `TEMPLATE_FPR` przy `with_benchmark == False` zachowaj 4-kolumnowy wiersz bez przeskoku kolumn, ale **ukryj siatkę 8 kafelków `attack_grid`** pod wierszem i wyświetl w kolumnie 4 krótki podpis, że lista ataków nie jest używana bez przełącznika `TPR@FPR`.
* (4) **Usunięcie duplikatów w `Attack`, `Extraction` i rozbicia w `Session`:**
  * W `Attack` (`gui/views/attack.py`) zsynchronizuj (lub jednoznacznie odróżnij etykietą z dziedziczeniem wyboru) dwa pola `Obraz ze znakiem` (`PREVIEW_SOURCE_KEY` i `RESULT_SOURCE_KEY`) oraz usuń potrójne powielenie `st.info` przy braku obrazów z `Embedding` (pojedynczy komunikat stanu pustego).
  * W `Extraction` (`gui/views/extraction.py`) usuń podwójne `st.info("Brak aktywnej sesji…")` widoczne jednocześnie w panelu sterowania i pod nim.
  * W `Session` (`gui/views/session.py`, `_render_export()`) zestaw przycisk `Wybierz folder…` (`width="stretch"`) bezpośrednio z polem tylko do odczytu `Folder docelowy` (bez rozdzielania przez `st.form`, zachowując uruchomienie `storage_mgr.export_session` wyłącznie w gałęzi `if st.button("Eksportuj sesję"):`).
Weryfikacja: `pytest tests/` zielony; `check_docs.py` OK; `pre-commit run --all-files` OK; `AppTest` w kopii izolowanej (usunięcie wpisu z kafelka `plugin_queue_tiles`, brak duplikatów na `Home`/`Extraction`/`Analysis`/`Attack`, tryb `Folder` z jednym przyciskiem `Wczytaj folder…`, Szablon 4 bez `TPR@FPR` bez siatki ataków, brak zmian w `workspace/` bez kliknięcia przycisku akcji) i przegląd wizualny; wpis w `logs/dev_journal.md`.

13.6. (Priorytet P2) Szlify spójności UI, drobne rozjazdy specyfikacji i kosmetyka widoków. [wykonane]
Przeczytaj `gui.md` §4, §5, §6, §7.2, §7.4, §7.5, §7.6, §7.7 i §10. Zmieniaj wyłącznie `gui/app.py`, `gui/views/__init__.py`, `gui/views/embedding.py`, `gui/views/extraction.py`, `gui/views/lab.py`, `gui/views/analysis.py`, `gui/views/session.py`, `core/report_mgr.py` i `tests/test_report.py`:
* (1) **Zgodność tekstów UI ze specyfikacją (`gui/app.py`, `gui/views/__init__.py`, `core/report_mgr.py`):**
  * W `gui/app.py` (`render_help()`, sekcja „Progi kolumny `passed`”) dopisz warunek spójności bazowej z `03_TOOLS_AND_ENV.md` §3.2 (wiersz z atakiem wymaga zaliczonego wiersza bazowego `none`), wymagany przez `gui.md` §5.
  * W `gui/views/__init__.py` usuń wyciek wewnętrznej nazwy dokumentu (`01_PROJECT_ASSUMPTIONS.md §4.3`) ze stałej `CROP_MODE_HELP`.
  * W `core/report_mgr.py` (`geometric_note()`) usuń wyciek nazwy dokumentu (`03_TOOLS_AND_ENV.md §3.1`) z zastrzeżenia o ataku geometrycznym widocznego w `Analysis` i w raporcie PDF; test w `tests/test_report.py` sprawdza brak `.md`/`§` (decyzja użytkownika 2026-11-26 – wyciek wykryty przez `AppTest` etapu).
* (2) **Kosmetyka `Embedding`, `Extraction` i podglądu logo:**
  * W `gui/views/__init__.py` (`payload_step()`) wyświetlaj podgląd logo w kompaktowej, stałej szerokości (`LOGO_PREVIEW_SIZE`), aby przełączenie `logo ↔ random` nie rozciągało gwałtownie wysokości kafelka i sąsiadów.
  * ~~W `gui/views/embedding.py` (`_render_comparison()`) umieść dwa przejścia (`Attack` i `Pomiń ataki – przejdź do zakładki Extraction`) w jednym symetrycznym wierszu `st.columns(2)`.~~ Wykonane w `13.4` (5) (`ui.stage_links`).
  * W `gui/views/extraction.py` usuń zbędny wrapper `st.form("extraction-form")` w `_render_session_controls()` (zastąp bezpośrednim `st.button` jak w `Attack`), a w trybie pliku własnego (`_render_own_file_controls()`) rozciągnij kafelek parametrów wtyczki na pełną szerokość wyrównaną z przyciskiem `Odczytaj znak` (zamiast samotnej środkowej kolumny `_, params_column, _ = st.columns(3)`).
* (3) **Brak pustych kolumn filtrów, siatki i porządki w `Lab`, `Analysis`, `Session`:**
  * W `gui/views/extraction.py` (`_filtered_rows()`) i `gui/views/analysis.py` (`_render_chart_configuration()`) twórz `st.columns(2)` (`Algorytmy` | `Ataki`) dla sesji jednoobrazowej i `st.columns(3)` z wyborem obrazu dopiero dla sesji wieloobrazowej.
  * W `gui/views/analysis.py` (`_marks_chart()`, `_reference_mark_row()`) dobieraj liczbę kolumn wiersza siatki znaków dynamicznie do liczby wariantów ataku (ograniczoną od góry przez `MARK_GRID_COLUMNS`), bez pozostawiania szerokiego pustego pasa przy małej liczbie ataków.
  * W `gui/views/lab.py` (`_render_combination()`) dla wariantu `none` nie wyświetlaj powtórzonego identycznego pliku `Obraz ze znakiem` w kolumnie 4 – pokaż wyraźną komórkę zastępczą „Bez ataku (wariant none)” przy zachowaniu 5-kolumnowego wiersza.
  * W `gui/views/session.py` zastąp ręczny kontener chipów w `_render_current_session()` wspólnym `ui.badge_row()`, a powielone budowanie etykiety slotu w `_slot_row()` wspólnym `ui.session_slot_label()`.
Weryfikacja: `pytest tests/` zielony; `check_docs.py` OK; `pre-commit run --all-files` OK; `AppTest` w kopii izolowanej (brak `.md`/`§` w widocznych dymkach, warunek spójności bazowej w `Pomocy`, układ filtrów 2 vs 3 kolumny, wariant `none` w `Lab`, linki `Embedding` w jednym wierszu); wpis w `logs/dev_journal.md`.

13.7. (Priorytet P1) Planer badania w `Lab`, `Analysis` jako podgląd wyników sesji i poprawki planów analizy (decyzja użytkownika 2026-11-26). [wykonane]
Przeczytaj `gui.md` §6, §7.1, §7.5, §7.6, §8 i §10 oraz `02_ARCHITECTURE.md` §4. Zmieniaj wyłącznie `gui/views/lab.py`, `gui/views/analysis.py`, `gui/views/home.py`, `gui/views/__init__.py`, `gui/app.py`, `core/report_mgr.py` (docstring), `tests/test_core.py`, `gui.md`, `02_ARCHITECTURE.md` §3–§4, `05_PROJECT_STRUCTURE.md` (opisy widoków), `aplikacja.md` (mapa źródeł) i `README.md` (tabela zakładek):
* (1) **Jeden panel `Lab` z planem analizy (`gui/views/lab.py`, `gui/views/__init__.py`):** panel „Konfiguracja analizy” z wyborem „Plan analizy” (`ui.plan_control`, klucz konfiguracji wspólnej `config-plan`): analiza pojedyncza (`engine.run`), porównanie algorytmów, odporność w funkcji parametru ataku, kompromis parametr wtyczki – jakość oraz analiza FPR (`engine.benchmark`, `engine.evaluate_fpr`, przełącznik `TPR@FPR`). Wiersz 4 kolumn bez zmiany układu; kolumna 1 – obraz (plan pojedynczy) albo folder (pozostałe plany). Pod przyciskiem akcji odpowiednik CLI planu (`run`, `benchmark [--fpr]`, `fpr`), na dole przejście do `Analysis`. Przycisk „Zaplanuj badanie” w `Home` otwiera panel `Lab` (`plan=1`), a okno „Pomoc” przypisuje komendy `benchmark` i `fpr` zakładce `Lab`.
* (2) **`Analysis` wyłącznie jako podgląd sesji (`gui/views/analysis.py`):** usuń planer badania i kafelek „Konfiguracja wspólna (następne uruchomienie)”; zostaje „Źródło wyników” (slot i konfiguracja z `manifest.json`) z przełącznikiem zestawienia z drugą sesją (dawny szablon 5, `report_mgr.compare_sessions`), pasek KPI, „Konfiguracja wykresów”, kafelki scenariuszy, kafelek FPR, raport zbiorczy i „Eksport PDF”.
* (3) **Gotowość planów przebiegu parametru (W17):** plany „Odporność w funkcji parametru ataku” i „Kompromis parametr wtyczki – jakość” wymagają zakresu dającego co najmniej `report_mgr.MIN_SWEEP_VALUES` wartości (`ui.range_value_count`), a plan parametru ataku – zakresu na ataku jednoetapowym (przebieg parametru w `report_mgr` dotyczy wyłącznie ataków pojedynczych); bez tego `st.info` „Nie wybrano: …” i nieaktywny przycisk.
* (4) **Przebieg kontrolny wszystkich planów:** w kopii izolowanej uruchom każdy plan (pojedynczy, 1–4 oraz zestawienie sesji Profilu A i Profilu B) i sprawdź jego wizualizację w `Analysis`.
Weryfikacja: `pytest tests/` zielony (test `ui.range_value_count`); `check_docs.py` OK; `pre-commit run --all-files` OK; `AppTest` w kopii izolowanej (brak planera i konfiguracji wspólnej w `Analysis`, „Zaplanuj badanie” → otwarty panel `Lab`, gotowość planów 1–3 przy 1 wpisie, zakresie 2-wartościowym i zakresie na kroku kaskady, ukryta siatka ataków w samym FPR, brak zmian w `workspace/` bez kliknięcia, przebiegi kontrolne planów z kafelkami `attack_param`, `plugin_param`, FPR, `TPR@FPR` i zestawieniem sesji, zachowany `config-plan` po zmianie zakładki) i ocena wizualna; wpis w `logs/dev_journal.md`.

---

### E. Finalizacja, dokumentacja i pełny benchmark statystyczny

> **Uwaga kolejnościowa:** najpierw wykonaj **`E.3`** (pełny benchmark na 100 obrazach), następnie **`E.1`** (`README.md`) i **`E.2`** (`docs/dokumentacja.md`), tak aby dokumentacja końcowa opierała się na rzeczywistych, zapisanych wynikach ze 100 obrazów.

#### E.1. Aktualizacja `README.md`
Przeczytaj `01_PROJECT_ASSUMPTIONS.md`, `02_ARCHITECTURE.md` §3–§4, `03_TOOLS_AND_ENV.md` i `plugin.md` §7. Zaktualizuj `README.md` (zastępuje nieaktualną część zadania `8.9` z `instrukcje.md`):
* Opis 7 zakładek GUI (z podglądem roli każdej zakładki, ciemnym motywem i uruchomieniem lokalnym bez monitów na `http://localhost:8501`).
* Pełna lista komend CLI (`plugins`, `embed`, `attack`, `extract`, `run`, `benchmark`, `report`, `session`, `import`, `import --region`, `import --plugin`, `plugins --remove`, `logo`, plan FPR) wraz ze składnią kaskad i zakresów `start..stop..step`.
* Opis schematu 18 kolumn `results.csv`, opcjonalnego `fpr_results.csv`, slotów sesji (`current/`, `previous/`, `saved/`), reguły 512×512, raportu PDF oraz dodawania własnych wtyczek.
* Instrukcja pobrania i weryfikacji SHA-256 wag DL (`hidden_replicate.pth` oraz wag ataków DL z Celu 10 / D4) i przykład odtworzenia pełnego benchmarku ze `E.3`.
Weryfikacja: wszystkie komendy podane w `README.md` są zgodne z `python -m cli.cli_app --help`; `check_docs.py` bez błędów.

#### E.2. Sporządzenie dokumentacji końcowej (`docs/dokumentacja.md`)
Wykonaj **po `E.3`**. Przeczytaj `01_PROJECT_ASSUMPTIONS.md`, `02_ARCHITECTURE.md`, `03_TOOLS_AND_ENV.md` §3, `logs/dev_journal.md`, docstringi modułów wszystkich wtyczek (wyłącznie docstringi) oraz `manifest.json`, `results.csv` i `fpr_results.csv` sesji z `E.3` zapisanych w `workspace/saved/`.
Utwórz `docs/dokumentacja.md` zawierający sekcje:
1. Cel i zakres pracy (zgodność ze wszystkimi wymaganiami projektu inżynierskiego).
2. Architektura i przepływ danych (silnik `core/`, wzorzec Plug and Play, CLI, GUI 7 zakładek, sesje i raport PDF).
3. Protokół badawczy: obrazy 512×512, pomost YCbCr, profile A i B, tryby ładunku, ataki klasyczne i DL, metryki (PSNR, SSIM, `attack_psnr`, `attack_ssim`, BER, NCC, FPR), progi robocze bez paradoksu `passed`, sprawiedliwość porównania i przedziały ufności.
4. Algorytmy: źródła literaturowe, mapowanie równań na metody, odstępstwa od artykułów, kalibracja parametrów (w tym nowy odporny algorytm z Celu 12 oraz rola kruchego/RDH `dct_plugin.py`).
5. Decyzje projektowe i poprawki poaudytowe z uzasadnieniami z `logs/dev_journal.md`.
6. Ograniczenia (w tym jawne uzasadnienie wykluczenia literatury znakowania widocznego z katalogu `Visible/` oraz ograniczenia metryk geometrycznych).
7. Odtworzenie wszystkich eksperymentów krok po kroku komendami CLI.
8. Analiza wyników statystycznych ze 100 obrazów (`E.3`): porównanie metod klasycznych (Profil A i B), krzywe degradacji parametrów ataków, krzywe kompromisu siły osadzania, osobny rozdział dla `HiDDeN` (D3), analiza ataków DL (`dl_regen` i `dl_adv` z D4) oraz analiza fałszywych alarmów **FPR** (wraz z omówieniem zjawiska obciążenia ekstraktorów `DCT` i `DWT-DCT` ku zerom na niezbalansowanym logo vs trybie `random` oraz roli scramblingu i wycentrowanego NCC na podstawie notatki z `9.3` w `logs/dev_journal.md`).
Nie wymyślaj liczb ani uzasadnień: każda liczba musi mieć wskazany plik źródłowy (sesja z `workspace/saved/` lub `logs/dev_journal.md`), a brak źródła oznacz `[BRAK ŹRÓDŁA]`.
Weryfikacja: wypisz spis sekcji i potwierdź liczbę wystąpień `[BRAK ŹRÓDŁA]` równą `0`; `check_docs.py` bez błędów.

#### E.3. Przeprowadzenie i zapis pełnego benchmarku statystycznego na 100 obrazach
Przeczytaj `01_PROJECT_ASSUMPTIONS.md` §4.4–§4.5 i `02_ARCHITECTURE.md` §3.
* **Przygotowanie zbioru 100 obrazów:** wyznacz deterministyczny podzbiór dokładnie **100 obrazów** (np. pierwsze 100 posortowanych alfabetycznie plików z `workspace/datasets/BOWS2/cover/`, zapisane w `workspace/datasets/bows2_100/` lub wskazane jawnie; ściśle **rozłączny** ze zbiorem treningowym użytym w `D4.4` – ta sama lista co w asercji rozłączności `D4.1`/`D4.3`!).
* **Przeprowadzenie i zapis sesji w `workspace/saved/`** (każda sesja w aktualnym 18-kolumnowym formacie `results.csv` + wygenerowany raport PDF z `report --pdf`):
  1. `bench100_A_classic_compare` – **porównanie algorytmów klasycznych** (wszystkie wtyczki klasyczne, w tym nowa wtyczka z Celu 12), Profil A, ładunek `random` (`seed=42`), 8 ataków klasycznych + ataki DL (`dl_regen`, `dl_adv`);
  2. `bench100_A_attack_sweep` – **wpływ parametru ataku** na 100 obrazach dla wybranych reprezentatywnych ataków z zakresem `start..stop..step` (np. `jpeg:quality=10..90..10`, `gaussian_noise:sigma=2..20..3`, `rotation:angle=-15..15..5`, `scaling:factor=0.25..1.0..0.25`);
  3. `bench100_A_plugin_sweep` – **kompromis niewidoczność–odporność w funkcji parametru siły wtyczki** (`start..stop..step`) dla reprezentatywnych metod i ataków;
  4. `bench100_B_classic_compare` – **porównanie pojemności (Profil B, 4096 bitów)** dla wszystkich wtyczek obsługujących Profil B na tych samych 100 obrazach i zestawieniu ataków (do porównania A vs B);
  5. `bench100_A_hidden_dl` – **osobny benchmark wtyczki DL `HiDDeN`** (`hidden_replicate.pth`, Profil A, ładunek `random`, ataki klasyczne + DL), zgodnie z zasadą odrębnego raportowania metod DL;
  6. `bench100_A_fpr` – **plan analizy FPR** na 100 nieznakowanych obrazach dla wszystkich algorytmów, Profil A, ładunek `random` (`seed=42`, spełniający założenie referencji dwumianowej $\text{Bin}(K, 1/2)$ niezależnie od obciążenia ekstraktorów; `fpr_results.csv` + raport PDF).
* Usuń lub wyraźnie zarchiwizuj stare 5-obrazowe sesje 16-kolumnowe (`classic_A_benchmark`, `classic_B_benchmark`), aby w `workspace/saved/` znajdowały się spójne wyniki końcowe.
Weryfikacja: każda sesja z listy 1–6 istnieje w `workspace/saved/`, ma `manifest.json` z dokładnie 100 obrazami, kompletny 18-kolumnowy `results.csv` (lub `fpr_results.csv`), brak nieoczekiwanych błędów w `workspace/logs/app_errors.jsonl` oraz wygenerowany, czytelny raport PDF. Zapisz podsumowanie przebiegów i czasów wykonania w `logs/dev_journal.md`.

---

### 14. Audyt końcowy

14.1. Weryfikacja automatyczna, czystość środowiska i higiena repozytorium.
* Uruchom pełny zestaw testów i kontroli:
  * `pytest tests/` (0 błędów, 0 ostrzeżeń krytycznych),
  * `python agents/tool/check_plugins.py --calibration` (wszystkie wtyczki klasyczne: kod 0),
  * `python test_plugin.py --plugin <wtyczka>` dla każdej wtyczki klasycznej oraz szablonu `plugin_template.py`,
  * `python agents/tool/check_docs.py` (`[refs] OK`, `[terms] OK`, `[tree] OK`),
  * `pre-commit run --all-files` (wszystkie hooki `Passed`).
* Zweryfikuj spójność `.venv` z `requirements.txt` (w tym obecność `pypdf` lub aktualizację wpisu narzędziowego, oraz brak nieudokumentowanych zależności).
* Wyczyść ciężkie pliki tymczasowe z `agents/scratchpad/` (w szczególności profile przeglądarki `edge_profile_*`).
* Zweryfikuj `git status` (brak niezatwierdzonych zmian roboczych); wyeksportuj lub skopiuj `logs/dev_journal.md` (ignorowany przez `.gitignore`) do pakietu materiałów przekazywanych promotorowi.
Weryfikacja: komplet logów wyjścia powyższych komend z kodem 0 oraz czyste `git status`.

14.2. Ostateczny przegląd akademicki i zamknięcie list zadań.
* Zweryfikuj wszystkie 5 wymagań celu pracy inżynierskiej (tabela: wymaganie | status | dowód w kodzie i w sesjach `E.3`):
  1. osadzanie, ekstrakcja i weryfikacja odporności znaków wodnych,
  2. metody wbudowane + łatwa integracja zewnętrznych algorytmów (potwierdzona w Celu 12),
  3. ataki sygnałowe, geometryczne i oparte na uczeniu głębokim (Cel 10 / D4),
  4. metryki detekcyjne (BER, NCC, FPR) i jakości obrazu (PSNR, SSIM, `attack_psnr`, `attack_ssim`),
  5. zautomatyzowany potok na 100 obrazach z analizą statystyczną i kompromisem trwałość–niedostrzegalność (`E.3`).
* Przejrzyj wygenerowane raporty PDF z `E.3` (brak uciętych linii, czytelne wykresy, poprawne polskie znaki, spójność liczb z `docs/dokumentacja.md`).
* Potwierdź, że wszystkie wykonane punkty mają status `[wykonane]` zarówno w `audyt_poprawki.md`, jak i w `instrukcje.md` oraz zaznaczone cele w `CLAUDE.md` §5.
Weryfikacja: końcowy wpis podsumowujący w `logs/dev_journal.md` i raport gotowości do oddania promotorowi.
