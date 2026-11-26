# Plan Poprawek Poaudytowych i Rozszerzeń WATERapp

Szczegółowy harmonogram realizacji celów **9–14**, dodatku **D4** (podpunkty `1)`–`4)`) oraz celu **E** (`E.1`–`E.3`) z `instrukcje.md`, opracowany na podstawie audytu technicznego i przeglądu literatury. Zadania podzielono na krótkie, niezależnie weryfikowalne etapy.

**Reguły pracy (zgodne z `instrukcje.md` i `CLAUDE.md` §5):**
1. Wykonywany jest **jeden krótki etap na raz**, zgodnie z zalecaną kolejnością wykonawczą (niżej). Po weryfikacji w terminalu agent zatrzymuje się i czeka na potwierdzenie użytkownika.
2. Agent tworzy i zmienia wyłącznie pliki wskazane w danym etapie. Nowe pliki wymagają dopisania do `05_PROJECT_STRUCTURE.md` i uruchomienia `python agents/tool/check_docs.py`.
3. **Podwójne oznaczanie wykonania:** po zaliczeniu etapu agent oznacza go `[wykonane]` w tym pliku (`audyt_poprawki.md`), a po zamknięciu odpowiadającego punktu głównego (lub podpunktu D4 / E) – także `[wykonane]` w `instrukcje.md` (oraz w `CLAUDE.md` §5 po zamknięciu całego celu).
4. Po każdym etapie agent dopisuje wpis w `logs/dev_journal.md` w formacie z `CLAUDE.md` §4 (w tym wszystkie decyzje, odrzucone warianty i kalibracje).
5. Sekcje `plik.md §n` czytaj narzędziem `python agents/tool/doc_section.py`, wtyczki sprawdzaj zbiorczo przez `python agents/tool/check_plugins.py --calibration`, a spójność dokumentacji przez `python agents/tool/check_docs.py`.
6. **Zalecana kolejność wykonawcza:** `9.1 → 9.2 → 9.3 → 9.4 → 13.1 → 13.2 → 13.3 (przebieg 1) → 11.1 → 11.2 → 13.4 → 13.5 → 13.6 → 12.1 → 12.2 → 12.3 → 10.1 → D4.1 → D4.2 → D4.3 → D4.4 → 10.2 → 13.3 (przebieg 2) → E.3 → E.1 → E.2 → 14.1 → 14.2` (najpierw domknięcie poprawek i deduplikacji GUI/CLI/`report_mgr` z pierwszym przebiegiem `13.3`, następnie utwardzenie kontraktu i wtyczek `11`, potem ergonomia paneli, symetria przycisków i pełna deduplikacja GUI `13.4–13.6` według audytu UX/UI, nowa wtyczka `12`, ataki DL `10/D4` testowane już na finalnym zestawie wtyczek i uporządkowanym GUI, drugi przebieg `13.3` z nowymi atakami DL, wtyczką i regułami GUI, benchmark `E.3` dostarczający liczb do `E.2`, a na końcu audyt `14`).

---

## Cele (wymierne)

* **Cel 9 (Poprawki krytyczne, FPR i plany analizy):** usunięte defekty rdzenia (dynamiczna pojemność, priorytet `get_plugin`, `requires_gpu`, `is_file()`, RGBA logo, walidacja `attack_mgr`); rozwiązany paradoks logiczny `passed`; metryka NCC spójna z literaturą; dostępny opcjonalny plan analizy **FPR** na obrazach nieznakowanych (`fpr_results.csv`) w `core`, CLI i GUI; poprawiona statystyka wykresu kompromisu (równe ważenie kategorii ataków, rozdzielona dyspersja i 95% CI) oraz typowe plany analizy benchmarkowej; `pytest tests/` zielony.
* **Cel 10 (Ataki oparte na uczeniu głębokim – DL):** zarejestrowane i zweryfikowane w `core/attack_mgr.py` (z leniwym importem `torch`, `PARAM_RANGES` i `PARAM_INFO`, dostępne w GUI i CLI) dwa ataki DL wg taksonomii WAVES: jeden **atak regeneracyjny** (`dl_regen`) oraz jeden **atak adwersarialny** (`dl_adv`, zrealizowany w podpunktach `D4.1–D4.4`).
* **Dodatek D4 (Opracowanie ataku adwersarialnego):** zrealizowane podpunkty `1)–4)` (`D4.1–D4.4`): wybrana ścieżka i funkcja straty, wdrożone `training/adversarial_env.py` w RAM, przeprowadzony trening na zbiorze rozłącznym ze zbiorem testowym `E.3` oraz integracja inferencji `dl_adv` w `core/attack_mgr.py`.
* **Cel 11 (Dopracowanie zasad tworzenia pluginów):** `BasePlugin` obsługuje dynamiczną pojemność `effective_capacity_bits()`, `test_plugin.py` wykrywa dodatkowe operacje I/O bez fałszywych alarmów, `plugin.md` i `projekt.md` stanowią samodzielny przewodnik dla zewnętrznego inżyniera, a wtyczki `dwt`, `dwt_svd` i `dwt_dct` mają usunięte wykryte uchybienia.
* **Cel 12 (Odporny algorytm DCT lub lepiej dopasowana metoda z literatury):** nowy odporny algorytm niewidocznego znakowania (klasyczny średniopasmowy DCT lub lepiej dopasowana metoda z katalogu `Literatura/`) zaimplementowany przez zewnętrznego inżyniera wyłącznie na podstawie `plugin.md` i `projekt.md`, zaliczający `test_plugin.py` oraz `check_plugins.py --calibration` (PSNR 40 ± 1 dB, SSIM ≥ 0,95, BER ≤ 0,01 dla profilu A) i włączony do zestawu porównawczego.
* **Cel 13 (Poprawki rozjazdów specyfikacji interfejsów, logiki i ergonomii UX/UI – weryfikacja):** brak rozjazdów między specyfikacją a GUI/CLI (`app.py`, `attack.py`, `home.py`, `cli_app.py`), wielostronicowa paginacja i spójność kolorów w `core/report_mgr.py`, uporządkowana ergonomia paneli bez rozciągania sąsiadów, pełna symetria przycisków (w tym układ 2+1 i `Session` 3+2), wyeliminowane duplikaty paneli i przycisków w GUI (przy zachowaniu 4-kolumnowego wiersza `Lab`/`Analysis`) oraz pełne pokrycie testami regresyjnymi i `AppTest`.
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

10.1. Opracowanie i integracja ataku regeneracyjnego DL (`dl_regen`).
Przeczytaj `01_PROJECT_ASSUMPTIONS.md` §4.3, `03_TOOLS_AND_ENV.md` §3 oraz artykuł WAVES (An i in., 2024) z `Literatura/`. Zmieniaj `core/attack_mgr.py`, `gui/views/__init__.py`, `test_plugin.py`, `tests/test_core.py` (oraz ewentualny moduł modelu DL i `05_PROJECT_STRUCTURE.md`):
* (1) **Wybór i wdrożenie modelu:** zaimplementuj jeden deterministyczny, lokalny atak regeneracyjny DL (zgodny z klasą *Regeneration* w WAVES, np. lekki lokalny autoenkoder/VAE lub pretrenowany denoiser CNN pracujący na `512x512` bez wymagania wielogigabajtowego modelu dyfuzyjnego i z możliwością działania na CPU/GPU). Zapisz uzasadnienie wyboru modelu, jego licencję i pochodzenie wag (z sumą SHA-256) w `logs/dev_journal.md`.
* (2) **Leniwa integracja i rozdział ataków klasycznych/DL w `core/attack_mgr.py`:** zarejestruj atak `dl_regen` w `ATTACKS`, `PARAM_RANGES` i `PARAM_INFO` (parametr siły/stopnia rekonstrukcji, np. `strength` lub `noise_std`, + `device`/`seed`); import `torch` wyłącznie leniwy wewnątrz funkcji obsługi ataku DL, inferencja w `with torch.no_grad():`, jednorazowe buforowanie modelu w pamięci i czytelny `FileNotFoundError` przy braku pobranych wag. Wydziel w `core/attack_mgr.py` jawny podział na ataki klasyczne i DL (`CLASSICAL_ATTACKS` / `classical_attack_names()` oraz `dl_attack_names()` obok pełnego `attack_names()`).
* (3) **GUI, CLI, `test_plugin.py` i testy:** przepnij `gui/views/__init__.py` (`default_attacks()`) oraz `test_plugin.py` (`check_engine()`) na `attack_mgr.classical_attack_names()`, aby zachować 8 ataków klasycznych jako domyślną listę startową GUI i weryfikacji wtyczek bez niejawnego importu `torch`, umożliwiając jednocześnie jawne dodanie `dl_regen` przez „Dodaj atak” w GUI i `--attack dl_regen:...` w CLI; dodaj testy determinizmu, rozmiaru `512x512` `uint8` i braku importu `torch` przy samych atakach klasycznych w `tests/test_core.py`.
Weryfikacja: `pytest tests/` zielony; `python -m cli.cli_app run src/example.png --plugin dwt --attack dl_regen` kończy się kodem 0 i zapisuje `attack_psnr`, `attack_ssim` oraz `ber` w `results.csv`; `check_docs.py` bez błędów.

10.2. Weryfikacja zbiorcza ataków DL (regeneracyjnego i adwersarialnego z D4).
Wykonaj dopiero po ukończeniu `10.1` oraz wszystkich podpunktów `D4.1–D4.4` (sekcja `§D4` niżej).
* Przeprowadź test integracyjny obu ataków DL (`dl_regen` i `dl_adv`) w pełnym potoku `engine.benchmark()` (CLI oraz GUI `Attack`/`Lab`/`Analysis`) na reprezentatywnym podzbiorze obrazów dla wszystkich wtyczek klasycznych oraz `HiDDeN`.
* Zweryfikuj raportowanie osobnej kategorii ataków DL w tabelach scenariuszy i w PDF oraz upewnij się, że brak pobranych wag DL nie blokuje uruchamiania ataków klasycznych.
Weryfikacja: `pytest tests/` zielony; `check_docs.py` bez błędów; wpis w `logs/dev_journal.md` z porównawczym podsumowaniem wpływu `dl_regen` i `dl_adv` na `BER` i `attack_psnr`.

---

### D4. Opracowanie ataku adwersarialnego

Realizuje podpunkty `1)–4)` punktu `D4` z `instrukcje.md` zgodnie ze specyfikacją `aplikacja.md` §D4.

D4.1. (Podpunkt 1) Projekt architektury, ścieżki optymalizacji i podziału danych.
Przeczytaj `aplikacja.md` §D4, `01_PROJECT_ASSUMPTIONS.md` §4.3 i §4.5 oraz artykuły z `Literatura/` dotyczące ataków adwersarialnych (WAVES). Nie pisz jeszcze pełnego treningu.
* Uzgodnij z użytkownikiem i udokumentuj w `logs/dev_journal.md`:
  * wybór ścieżki pokonania nieróżniczkowalności wtyczek klasycznych (model zastępczy / surrogate różniczkowalny albo trening przeciwko różniczkowalnemu dekoderowi z transferem na wtyczki klasyczne, albo optymalizacja bezgradientowa);
  * architekturę lekkiego generatora perturbacji (np. residual U-Net z ograniczeniem budżetu perturbacji $\epsilon$ w normie $L_\infty$ / $L_2$);
  * definicję funkcji straty $L = \lambda_1(1-\text{SSIM}) + \lambda_2(0.5-\text{BER})^2 + \lambda_3|\text{NCC}|$ i hiperparametry treningowe;
  * **ścisły rozdział zbioru danych (brak przecieku):** wskaż dokładnie zbiór treningowy/walidacyjny (np. `workspace/datasets/coco9k/` lub rozłączny podzbiór `BOWS2` poza pierwszą setką) tak, aby żaden obraz treningowy nie wystąpił w 100-obrazowym zbiorze testowym `E.3`.
Weryfikacja: akceptacja decyzji przez użytkownika i wpis w `logs/dev_journal.md`.

D4.2. (Podpunkt 2) Implementacja środowiska treningowego `training/adversarial_env.py`.
Przeczytaj `aplikacja.md` §D4 i ustalenia z `D4.1`. Utwórz `training/adversarial_env.py`:
* Adapter działający w całości w RAM jednego procesu, importujący wtyczki i `core.metrics` bez zapisu do `workspace/current/`.
* Zamrożona wyrocznia (`requires_grad_(False)` / `torch.no_grad()` przy ewaluacji), opcjonalnie `torch.amp` dla GPU, obsługa deterministycznego ziarna oraz poprawny zapis checkpointu wraz z metadanymi (architektura, $\epsilon$, lista wtyczek wyroczni, rozłączny zbiór treningowy, epoki).
* Skrypt uruchamialny z CLI: `python -m training.adversarial_env --data <folder_treningowy> --output <checkpoint>` z opcją krótkiego przebiegu testowego (`--epochs 1 --max-images 4`) do weryfikacji dymnej.
Weryfikacja: przebieg dymny na 4 obrazach i 1 epoce zapisuje poprawny checkpoint i loguje `SSIM`, `BER`, `NCC`; `pytest tests/` zielony; `check_docs.py` bez błędów.

D4.3. (Podpunkt 3) Trening, kalibracja i walidacja generatora ataku adwersarialnego.
Przeprowadź właściwy trening generatora na rozłącznym zbiorze treningowym ustalonym w `D4.1`.
* Dobierz wagi straty $\lambda_1, \lambda_2, \lambda_3$ i budżet perturbacji $\epsilon$ tak, aby na zbiorze walidacyjnym atak zauważalnie podnosił `BER` (ku `0.5`) przy zachowaniu wysokiej jakości wizualnej (`attack_psnr` / `attack_ssim`).
* Zapisz finalne wagi modelu (w `plugins/deep_learning/checkpoints/` lub ustalonej ścieżce poza Gitem, jeśli plik jest duży), wyznacz ich sumę kontrolną SHA-256 i udokumentuj krzywą uczenia oraz wyniki walidacji (w tym transferowalność między wtyczkami) w `logs/dev_journal.md`.
Weryfikacja: powtarzalna ewaluacja zapisanego checkpointu na zbiorze walidacyjnym; wpis z wynikami i SHA-256 w `logs/dev_journal.md`.

D4.4. (Podpunkt 4) Integracja wyuczonego ataku adwersarialnego `dl_adv` w `core/attack_mgr.py`.
Przeczytaj `01_PROJECT_ASSUMPTIONS.md` §4.3 i `aplikacja.md` §D4.
* Zarejestruj atak `dl_adv` w `core/attack_mgr.py` (`ATTACKS`, `PARAM_RANGES`, `PARAM_INFO`) z parametrem siły/budżetu perturbacji (np. `epsilon` lub `strength`) i `device`.
* Zaimplementuj leniwy import `torch`, jednorazowe ładowanie i buforowanie wag (`weights_only=True`), deterministyczną inferencję w `with torch.no_grad():`, walidację metadanych checkpointu oraz czytelny `FileNotFoundError` przy braku pliku wag.
* Dopisz testy integracyjne w `tests/test_core.py` (determinizm na CPU, kształt `(512, 512, 3)` `uint8`, walidacja zakresu parametru, brak wpływu na działanie 8 ataków klasycznych). Zaktualizuj `05_PROJECT_STRUCTURE.md`, jeśli dodano nowe pliki.
Weryfikacja: `pytest tests/` zielony; `python -m cli.cli_app run src/example.png --plugin dwt --attack dl_adv` działa bez błędów; `check_docs.py` bez błędów.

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

Wtyczka z tego celu ma zostać opracowana przez zewnętrznego inżyniera wyłącznie na podstawie `plugin.md`, `projekt.md` oraz `plugins/plugin_template.py` (praktyczny test modułowości i jakości dokumentacji projektu).

12.1. Wybór publikacji i przygotowanie karty zadania dla zewnętrznego inżyniera.
Przeczytaj `plugin.md` §1, §2, §4.2 i §7 oraz przejrzyj publikacje w `Literatura/`.
* Wybierz wspólnie z użytkownikiem docelowy algorytm:
  * **Wariant A (klasyczny odporny DCT średniopasmowy):** np. porównanie par współczynników średnich częstotliwości (Koch & Zhao 1995) lub średniopasmowy DCT-QIM w blokach 8×8 (`dct_koch1995_plugin.py` lub `dct_qim_plugin.py`), który rzetelnie uzupełnia kruchy, odwracalny `dct_plugin.py` (Chang i in. 2007);
  * **Wariant B (lepiej dopasowany algorytm niewidocznego znakowania z `Literatura/`):** np. metoda z katalogu `Literatura/` lepiej pasująca do 1024-bitowego protokołu i odporności na kompresję/geometrię (np. Coria i in. 2009 RS-AQIM lub Hsu & Wu 1998).
* Zdecyduj o roli dotychczasowego `dct_plugin.py` (pozostaje jako wariant RDH/kruchy w celach porównawczych albo zostaje jasno oznaczony w dokumentacji jako RDH).
* Zapisz decyzję w `logs/dev_journal.md` i przekaż zewnętrznemu inżynierowi wyłącznie: wybrany artykuł, `agents/project_rules/plugin.md`, `agents/project_rules/projekt.md`, `plugins/plugin_template.py`, `test.py` oraz `test_plugin.py`.
Weryfikacja: wpis decyzji w `logs/dev_journal.md` i potwierdzenie gotowości pakietu handoff.

12.2. Odbiór i weryfikacja dostarczonej wtyczki.
Po otrzymaniu pliku `<klucz>_plugin.py` od zewnętrznego inżyniera:
* Uruchom `python test_plugin.py --plugin <plik>` (wymagany kod wyjścia `0` – „WYNIK: PRZYJĘTO”).
* Uruchom `python test.py --plugin <plik> --profile A --psnr-range 39 41` (wymagany kod wyjścia `0`, PSNR 40 ± 1 dB, SSIM ≥ 0,95, BER ≤ 0,01) oraz sprawdź wszystkie zadeklarowane profile.
* Przeprowadź przegląd kodu pod kątem `plugin.md` §2 krok 7 (mapowanie równań, „Odstępstwa od artykułu”) i §6 (brak antywzorców, brak danych pomocniczych z ładunku, brak operacji I/O, determinizm).
* Odnotuj ewentualne uwagi do `plugin.md` (czy zewnętrzny inżynier napotkał niejasności w specyfikacji?) w `logs/dev_journal.md`.
Weryfikacja: wynik `test_plugin.py` i `test.py --psnr-range 39 41` z kodem 0 oraz notatka z odbioru w `logs/dev_journal.md`.

12.3. Włączenie nowej wtyczki do repozytorium i potoku porównawczego.
* Umieść zaakceptowany plik w `plugins/classic/<klucz>_plugin.py` (albo w `workspace/plugins/`, jeśli użytkownik zdecyduje o demonstracji trybu wtyczki użytkownika) i zaktualizuj `05_PROJECT_STRUCTURE.md` (dla wtyczki bazowej w `plugins/classic/`).
* Zweryfikuj automatyczne wykrywanie w `cli/cli_app.py plugins`, `gui/views/home.py`, `Embedding`, `Lab` i `Analysis`, bez żadnej ingerencji w kod `core/`, `cli/` ani `gui/` (dowód architektury Plug and Play!).
* Wykonaj próbny bieg porównawczy nowej wtyczki przeciwko `dct_plugin.py` (Chang 2007) na `jpeg` i `gaussian_noise`, zapisując obserwacje w `logs/dev_journal.md`.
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
* **Przebieg 2 (po `10.2`, przed `E.3`):**
  * Powtórz pełny test `AppTest` 7 zakładek i weryfikację równoważności GUI ↔ CLI z uwzględnieniem poprawek ergonomii, symetrii i deduplikacji z etapów `13.4`–`13.6`, nowej wtyczki z Celu `12` oraz obu ataków DL (`dl_regen` i `dl_adv` z Celu `10` / `D4`), potwierdzając brak regresji dla ataków klasycznych i bezbłędną pracę sesji z atakami DL.
  * Po zaliczeniu oznacz cały etap `13.3` i Cel `13` jako `[wykonane]` w `audyt_poprawki.md`, `instrukcje.md` i `CLAUDE.md` §5.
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
* **Przygotowanie zbioru 100 obrazów:** wyznacz deterministyczny podzbiór dokładnie **100 obrazów** (np. pierwsze 100 posortowanych alfabetycznie plików z `workspace/datasets/BOWS2/cover/`, zapisane w `workspace/datasets/bows2_100/` lub wskazane jawnie; ściśle **rozłączny** ze zbiorem treningowym użytym w `D4.3`!).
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
