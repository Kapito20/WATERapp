# Plan Poprawek GUI, Wizualizacji i Raportów WATERapp

Zamknięty harmonogram realizacji poprawek warstwy GUI (`Lab`, `Analiza`, pasek górny `app.py`), wizualizacji oraz generatora raportu PDF ze sprzężeniem zwrotnym użytkownika po każdym etapie. Dokument uzupełnia `agents/prompts/audyt_poprawki.md` i jest zaprojektowany w tej samej konwencji (krótkie, niezależnie weryfikowalne etapy z twardą blokadą scope creep).

**Reguły pracy (zgodne z `instrukcje.md`, `audyt_poprawki.md` i `CLAUDE.md` §5):**
1. Wykonywany jest **jeden krótki etap na raz**, ściśle w kolejności `G.1 → G.2 → G.3 → G.4 → G.5 → G.6`.
2. **Podwójna bramka sprzężenia zwrotnego:** po każdym etapie agent wykonuje pełną weryfikację automatyczną w terminalu (`pytest tests/`, `AppTest` w kopii izolowanej, `python agents/tool/check_docs.py`, `pre-commit run --all-files`), po czym **zatrzymuje się i czeka na przegląd wizualny oraz potwierdzenie użytkownika** przed przejściem do kolejnego etapu.
3. **Zamknięta lista plików i izolacja od `D4.4`:** agent tworzy i zmienia wyłącznie pliki wskazane w bieżącym etapie. W etapach `G.1–G.5` obowiązuje zakaz modyfikacji `core/engine.py`, `core/attack_mgr.py`, `core/dl_attacks.py`, `core/metrics.py`, `plugins/`, `training/` oraz zawartości slotów `workspace/current/`, `workspace/previous/` i `workspace/saved/`. Etap `G.6` (zapis presetów w `workspace/presets/`) jest realizowany **na samym końcu**, dopiero po pełnym dowiezieniu i akceptacji `G.1–G.5`.
4. **Oznaczanie wykonania i dziennik:** po akceptacji etapu agent oznacza go `[wykonane]` w tym pliku (`poprawki_gui.md`) i dopisuje wpis decyzji/przyczyn w `logs/dev_journal.md` w formacie z `CLAUDE.md` §4.
5. **Twarde ograniczenia projektu:** zero nowych zależności spoza `requirements.txt`, zero wstrzykiwania HTML (`unsafe_allow_html=True`), CSS wyłącznie `.st-key-*` w `gui/theme.css`, zero emoji w GUI, zero logiki obliczeniowej w GUI/CLI (wszystkie agregaty, statystyki i przedziały ufności wyłącznie w `core/report_mgr.py`).
6. Sekcje `plik.md §n` czytaj przez `python agents/tool/doc_section.py`, a po każdej zmianie dokumentacji lub struktury uruchom `python agents/tool/check_docs.py`.

---

## Cele (wymierne)

* **Cel G (Poprawki GUI ze sprzężeniem zwrotnym, wiarygodna analiza, PDF i presety):**
  * zamrożone i egzekwowane przez GUI kontrakty 5 planów analizy w `Lab` (+ zestawienie dwóch sesji w `Analiza`) bez przecieków stanu konfiguracji między planami;
  * **kreator trzykolumnowy `Lab` (Wariant 2B)**: kolumna 1 – nośnik (obraz albo folder), kolumna 2 – profil i ładunek, kolumna 3 – sekcje `Algorytmy` oraz `Ataki i kaskady` ułożone pionowo jedna pod drugą (siatki kafelków pod wierszem 3 kolumn);
  * naprawiony, stabilny mechanizm ustawiania parametrów stałych i zakresów `start..stop..step` (adaptacyjny krok suwaków, stabilne ID ataków, niezależne zakresy per atak jednoetapowy, wykluczenie `seed` i nieaktywnych pól `cropping`, walidacja na żywo);
  * twarde dostosowanie opcji wyboru do aktywnego planu (wybranie dostępnych opcji nie może powodować błędów wykonania ani zaburzać czytelności wykresów);
  * precyzyjne, czytelne i wiarygodne naukowo wizualizacje w `Analiza` oraz w raporcie PDF: zero krzywych LOESS na osiach kategorycznych, uczciwe łamane punkt-do-punktu + empiryczna frontiera Pareto w `Tradeoff`, wspólny wykres wieloalgorytmiczny `attack_param`, rozszerzony wykres WAVES `Degradation` (`attack_psnr`/`attack_ssim`, `BER`/`NCC`/`TPR@0.1%FPR`), percepcyjna skala barw macierzy BER (domyślnie **`inferno`**, przełączana z panelu obok `Pomocy`) z jawnym oznaczeniem inwersji `BER > 0.5`, dwutematyczna paleta WCAG 3:1 (ciemne GUI + biały PDF) z redundantnymi markerami i stylami linii, spójne 95% CI, skala logarytmiczna `Timing`, podział podrodzin ataków oraz czysty PDF bez wycieku nazw dokumentów wewnętrznych;
  * na zakończenie (`G.6`, po pełnym dowiezieniu `G.1–G.5`): trwały zapis i wczytywanie presetów analizy jako plików w `workspace/presets/` (analogicznie do slotów sesji w `workspace/saved/`), z pełną równoważnością GUI i CLI.

---

## Zamknięte kontrakty planów analizy (jedno źródło prawdy dla `G.1–G.6`)

| Plan (`Lab`) | Silnik / Nośnik | Dozwolone wybory | Twarde blokady i walidacje (guardrails) | Wykresy w `Analiza` i `PDF` |
| :--- | :--- | :--- | :--- | :--- |
| **1. Analiza pojedyncza** | `engine.run` · 1 obraz | Profil A/B · `logo` lub `random` · ≥ 1 algorytm (wartości stałe) · ataki i kaskady (wartości stałe) | **Zakresy wtyczek i ataków ukryte i ignorowane** · zgodność wtyczek z profilem (`HiDDeN` tylko dla Profilu A) · brak duplikatów `(wtyczka, params)` · ostrzeżenie dla wtyczki widocznej/niestanowej | Macierz 5 kolumn w `Lab` · w `Analiza`/`PDF`: Jakość (`n=1`, bez wąsów), Odporność kategoryczna (punkty/słupki bez LOESS), Macierz BER (+ `BER > 0.5`), Kompromis (podrodziny), Czas, Odzyskane znaki |
| **2. Porównanie algorytmów** | `engine.benchmark` · folder (`n ≥ 1`) | Profil A/B · `random` (sugerowany) lub `logo` · **≥ 2 warianty algorytmów** (wartości stałe) · ataki i kaskady (wartości stałe) | **Zakresy wtyczek i ataków ukryte i ignorowane** · zgodność profilu · brak duplikatów · ostrzeżenie przy mieszaniu znakowania widocznego (`COCOA`, ~30 dB) z niewidocznym (~40 dB) | Jakość (dot-and-interval z 95% CI, bez LOESS) · Odporność po atakach (kategoryczna bez linii) · Macierz BER · Kompromis PSNR vs BER (filtr podrodzin: Sygnałowe / Geometryczne / Kaskady / DL) · Czas (lin/log) · Rozkład dla `n ≥ 10` |
| **3. Odporność w funkcji parametru ataku** | `engine.benchmark` · folder (`n ≥ 1`) | Profil A/B · `random` / `logo` · ≥ 1 algorytm (wartości stałe) · ataki z **niezależnymi zakresami per atak jednoetapowy** | **Zakresy wtyczek ukryte i ignorowane** · zakres dostępny **tylko na atakach jednoetapowych** i tylko dla parametrów siły (bez `seed` i bez nieaktywnych pól `cropping`) · min. 1 zakres z `≥ 3` wartościami (`start < stop`, nieparzysty `kernel`) · podgląd liczby wierszy | **Wspólny wykres wieloalgorytmiczny** `BER / NCC vs parametr ataku` (łamane + 95% CI) · kafelki per algorytm (`BER` + `attack_psnr`) · **WAVES Degradation** (`BER`/`NCC`/`TPR@0.1%FPR` vs `attack_psnr`/`attack_ssim`) · Macierz BER · Tabela siły ataku |
| **4. Kompromis parametr wtyczki – jakość** | `engine.benchmark` · folder (`n ≥ 1`) | Profil A/B · `random` / `logo` · ≥ 1 algorytm z **niezależnym zakresem per kafelek** (`≥ 3` wartości) + opcjonalne stałe wtyczki referencyjne · stałe ataki | **Zakresy ataków ukryte i ignorowane** · min. 1 wtyczka z poprawnym zakresem `≥ 3` wartości · walidacja `start < stop`, `step > 0` · ostrzeżenie powyżej progu czytelności (`> 15` pkt) · stałe wtyczki jako **pozioma linia referencyjna** | Przebieg parametru wtyczki (`PSNR`, `SSIM`, `BER` vs parametr – łamane + linie referencyjne) · **Krzywe operacyjne / empiryczna frontiera Pareto** (`PSNR vs BER`) · Próbkowane znaki (`representative_series()`) · *bez zniekształconego `degradation_sweep` po stałym ataku* |
| **5. Analiza FPR (obrazy nieznakowane)** | `engine.evaluate_fpr` lub `benchmark(..., fpr=True)` · folder | Profil A/B · sugerowany `random (seed=42)` · ≥ 1 algorytm (wartości stałe) · przełącznik `TPR@FPR` (gdy ON: stałe ataki) | **Zakresy wtyczek i ataków ukryte i ignorowane** · przy `is_blind=False` twardy wymóg **`n ≥ 2` obrazy** · przy wyłączonym `TPR@FPR` sekcja ataków ukryta · jawne ostrzeżenie przy wyborze `logo` (zaburza referencję $\mathrm{Bin}(K, \tfrac{1}{2})$) | Krzywa `FPR(τ)` vs $\mathrm{Bin}(K, \tfrac{1}{2})$ · próg $\tau^*$ i `FPR(0.15)` · przy `TPR@FPR`: macierz i wykres `TPR@0.1%FPR` po atakach oraz jako oś Y w `Degradation` |
| *(W `Analiza`)* **Zestawienie dwóch sesji** | `report_mgr.compare_sessions` | Dwie zapisane sesje (np. Profil A vs B, `bows2_100` vs `classic`, klasyczne vs `HiDDeN`) | Czytelna informacja o części wspólnej algorytmów/ataków i różnicach profilu lub zbioru | Wykresy różnicowe (punktowe / dumbbell z 95% CI, bez LOESS) · tabela różnic metryk |

---

## Zadania

### G.1. [wykonane] Specyfikacja kontraktów planów, 3-kolumnowego `Lab` i standardu wizualizacji w `gui.md`
Przeczytaj `gui.md` §2, §5, §6, §7.5, §7.6, §8 i §10 oraz `02_ARCHITECTURE.md` §4. Zmieniaj wyłącznie `agents/prompts/gui.md`:
* (1) **Kontrakty planów (§7.5):** dopisz zamkniętą tabelę reguł 5 planów analizy (dozwolone kontrolki, izolacja zakresów między planami, walidacje przed uruchomieniem).
* (2) **Kreator trzykolumnowy `Lab` – Wariant 2B (§7.5):** zastąp wymóg 4-kolumnowego wiersza układem 3 kolumn (`Nośnik | Profil i ładunek | Algorytmy + Ataki i kaskady w stosie pionowym`), z pełnoszerokościowymi siatkami kafelków (`Algorytmy`, a poniżej `Ataki i kaskady`) pod wierszem wyboru.
* (3) **Wybór skali barw obok `Pomocy` (§5, §7.6):** dopisz w górnym pasku obok `Pomocy` kompaktowy panel ustawień skali barw map ciepła (`inferno` jako wartość domyślna, spójna z mapami różnic; alternatywy percepcyjne `cividis`, `viridis`, `YlGnBu`) przekazywanej do `Analiza` i eksportu PDF.
* (4) **Standard publikacyjny wizualizacji i PDF (§7.6, §8):** usuń z wytycznych stosowanie LOESS na osiach kategorycznych i domyślne wygładzanie przekrojów; wpisz łamane punkt-do-punktu, empiryczną frontierę Pareto, wspólny wykres wieloalgorytmiczny `attack_param`, rozszerzony `Degradation` (`attack_psnr`/`attack_ssim`, `BER`/`NCC`/`TPR@0.1%FPR`), oznaczenie inwersji `BER > 0.5`, dwutematyczną paletę WCAG 3:1 (ciemne GUI + biały PDF) z redundantnymi markerami/stylami linii, przełącznik niepewności (`95% CI` / `IQR` / `min–max`), skalę log w `Timing` oraz podział podrodzin ataków.
Weryfikacja: `python agents/tool/check_docs.py` (kod 0); wpis w `logs/dev_journal.md`; **zatrzymanie i przegląd przez użytkownika**.

### G.2. Zakładka `Lab`: kreator trzykolumnowy (Wariant 2B) i naprawa mechanizmu parametrów oraz zakresów
Przeczytaj `gui.md` §6 i §7.5. Zmieniaj wyłącznie `gui/views/lab.py`, `gui/views/__init__.py` (oraz ewentualne dopasowanie wywołań w `gui/views/embedding.py` i `gui/views/attack.py`) i `tests/test_report.py` (lub `tests/test_core.py`, bez nowych plików):
* (1) **Kreator 3-kolumnowy (Wariant 2B) w `gui/views/lab.py`:** zmień `CONFIGURATION_COLUMNS` na `3`:
  * Kolumna 1: `Obraz nośny` (plan pojedynczy) albo `Zbiór obrazów` (plany zbiorcze).
  * Kolumna 2: `Profil i ładunek`.
  * Kolumna 3: sekcja `Algorytmy` (u góry) oraz sekcja `Ataki i kaskady` (bezpośrednio pod nią; w planie FPR bez `TPR@FPR` z krótkim komunikatem o nieużywaniu listy ataków).
  * Pod wierszem 3 kolumn czytelnie rozdzielone siatki kafelków z nagłówkami i licznikami: najpierw siatka algorytmów (`plugin_queue_tiles`), pod nią siatka ataków (`attack_grid`, ukryta przy wyłączonych atakach).
* (2) **Naprawa kontrolek parametrów stałych (`gui/views/__init__.py`):**
  * W `plugin_param_control()` i `attack_param_control()` dobieraj krok i format liczb `float` adaptacyjnie na podstawie rozpiętości `(max - min)` oraz precyzji wartości domyślnej (np. `0.001` dla `alpha ∈ [0.001, 0.9]`, `0.5` lub `1.0` dla szerokich zakresów `delta ∈ [8, 255]` / `[4, 512]`), eliminując suwaki o dziesiątkach tysięcy podziałek i artefakty zmiennoprzecinkowe.
* (3) **Naprawa mechanizmu zakresów parametrów wtyczek i ataków (`gui/views/__init__.py`):**
  * Nadaj pozycjom listy ataków stabilne identyfikatory (`cascade_id`, analogicznie do `entry_id` w kolejce algorytmów), tak aby usunięcie wcześniejszego ataku nie przesuwało zakresu na sąsiedni atak.
  * Przebuduj zakres parametru ataku z jednego globalnego przełącznika na **niezależny przełącznik per kafelek ataku jednoetapowego** (parytet z kafelkami wtyczek oraz silnikiem `core/engine.py`).
  * Wyklucz z `attack_range_targets()` parametry nienadające się do przekroju: `seed` w atakach losowych oraz nieaktywne pola `cropping` (`x, y, width, height` w trybie `fraction`; `fraction` w trybie `region`).
  * Popraw ergonomię pól `start`, `stop`, `step` (czytelny układ bez zgniatania w 1/9 szerokości ekranu), rozsądne wartości startowe (5–7 punktów wokół `default` zamiast całej dziedziny `min..max`) oraz walidację na żywo (`start < stop`, `step > 0`, parzysty krok i nieparzyste wartości dla `ODD_PARAMS`, podgląd liczby i listy wyliczonych wartości z `engine.range_values`).
Weryfikacja: `pytest tests/` zielony; `AppTest` w kopii izolowanej (3 kolumny, stabilność `cascade_id` po usunięciu ataku, niezależne zakresy na 2 atakach naraz, brak `seed` na liście celów zakresu, adaptacyjny krok `alpha`/`delta`, spójny odpowiednik CLI, brak zmian w `workspace/` bez kliknięcia); `pre-commit run --all-files` OK; wpis w `logs/dev_journal.md`; **przegląd wizualny i akceptacja użytkownika**.

### G.3. Dostosowanie możliwości wyboru do aktywnego planu (guardrails i izolacja stanu w `Lab`)
Przeczytaj `gui.md` §6 i §7.5. Zmieniaj wyłącznie `gui/views/lab.py`, `gui/views/__init__.py` i `tests/test_report.py`:
* (1) **Ścisła izolacja zakresów między planami (zero przecieków ze stanu `config-*`):**
  * `Plan 1 (Pojedyncza)`, `Plan 2 (Porównanie)`, `Plan 5 (FPR)`: przełączniki zakresów wtyczek i ataków są ukryte, a `_state_plugin_requests()` oraz `_state_attacks()` dla tych planów budują wyłącznie konfiguracje ze stałymi parametrami (wcześniej ustawiony zakres z innego planu nie uruchamia się po cichu).
  * `Plan 3 (Parametr ataku)`: widoczne i aktywne wyłącznie zakresy na atakach jednoetapowych; zakresy wtyczek ukryte i ignorowane.
  * `Plan 4 (Parametr wtyczki)`: widoczne i aktywne wyłącznie zakresy na kafelkach wtyczek; zakresy ataków ukryte i ignorowane.
* (2) **Twarde walidacje przed włączeniem przycisku akcji (`_missing_choices` i komunikaty gotowości):**
  * Zgodność `supported_profiles` każdej wybranej wtyczki z aktywnym profilem (np. blokada `HiDDeN` przy Profilu B z jasnym komunikatem przed uruchomieniem).
  * W `Plan 5 (FPR)`: twardy wymóg co najmniej 2 obrazów w folderze, gdy wybrana jest wtyczka nieślepa (`is_blind=False`); przycisk szybkiego przełączenia / sugestia `random (seed=42)` i wyraźne ostrzeżenie przy wyborze `logo` (niezbalansowany ładunek zaburza referencję $\mathrm{Bin}(K, \tfrac{1}{2})$).
  * W `Plan 3` i `Plan 4`: weryfikacja poprawności każdego aktywnego zakresu (`start < stop`, `step > 0`, `≥ 3` wartości, nieparzystość `kernel`), podgląd łącznego rozmiaru badania (`obrazy × warianty algorytmów × warianty ataków = wiersze`) oraz ostrzeżenie o nadmiernej gęstości zakresu (`> 15` wartości na wtyczkę/atak).
  * Ostrzeżenie informacyjne przy dodaniu wtyczki spoza klasy znakowania niewidocznego (np. widocznego `COCOA`) lub niezgodnej z bezstanowością do planów porównawczych (bez blokowania świadomej demonstracji modularności).
Weryfikacja: `pytest tests/` zielony (testy jednostkowe reguł gotowości dla wszystkich 5 planów, braku przecieku zakresów po przełączeniu planu, blokady `HiDDeN` w Profilu B i nieślepej wtyczki w FPR dla 1 obrazu); `AppTest` przełączania wszystkich 5 planów; `pre-commit run --all-files` OK; wpis w `logs/dev_journal.md`; **akceptacja użytkownika**.

### G.4. Poprawki panelu wizualizacji (`Analiza`, wybór skali obok `Pomocy` i agregaty `report_mgr`)
Przeczytaj `gui.md` §5, §7.6 i §8 oraz `02_ARCHITECTURE.md` §3. Zmieniaj wyłącznie `gui/app.py`, `gui/views/__init__.py`, `gui/views/analysis.py`, `core/report_mgr.py` (warstwa danych scenariuszowych i palet) i `tests/test_report.py`:
* (1) **Wybór skali barw obok przycisku `Pomoc` (`gui/app.py`, `gui/views/__init__.py`):**
  * Dodaj kompaktowy `st.popover` ustawień wizualizacji bezpośrednio obok `Pomocy` w prawym górnym rogu paska sesji.
  * Udostępnij wybór percepcyjnie jednorodnej skali barw macierzy BER (domyślnie **`inferno`**, opcje: `inferno`, `cividis`, `viridis`, `YlGnBu`), współdzielonej przez `Analiza` i przekazywanej do eksportu PDF.
* (2) **Usunięcie błędnych interpolacji LOESS (P0):**
  * Usuń `approximation_curve()` i linie łączące z osi kategorycznych nieuporządkowanych (`Jakość`, `Odporność po atakach`, `Porównanie sesji`) → wykresy punktowe z przedziałem (`dot-and-interval` / dumbbell).
  * Na przekrojach ciągłych (`attack_param`, `plugin_param`, `tradeoff`) rysuj dokładne **łamane punkt-do-punktu** w kolejności parametru; w `Tradeoff` zaznaczaj **empiryczną frontierę Pareto**.
  * Napraw `degradation_sweep` (usuń błędne sortowanie po zaszumionym `attack_psnr`; w sesji z przekrojem parametru wtyczki na stałych atakach nie generuj zniekształconego wykresu degradacji).
* (3) **Nowe i rozszerzone wykresy zgodne z WAVES i literaturą (P1):**
  * W `SCENARIO_ATTACK_PARAM` dodaj nadrzędny **wspólny wykres wieloalgorytmiczny** (`BER` oraz `NCC` wszystkich algorytmów na wspólnej osi liczbowej parametru dla każdego ataku z zakresem), zachowując kafelki per wtyczka (`BER` + `attack_psnr`) jako sekcję szczegółową.
  * W `SCENARIO_DEGRADATION` dodaj przełącznik osi X (`attack_psnr` / `attack_ssim`), przełącznik osi Y (`BER` / `NCC` / `TPR@0.1%FPR`, gdy obecny `fpr_results.csv`) oraz tabelę siły ataku (`PSNR@BER=0.15`).
  * W `SCENARIO_TRADEOFF` i podsumowaniu rozbij odporność na podrodziny: `Wszystkie klasyczne`, `Sygnałowe`, `Geometryczne`, `Kaskady`, `Ataki DL`.
  * W `SCENARIO_PLUGIN_PARAM` rysuj stałe wtyczki referencyjne (bez zakresu w sesji przekrojowej, np. `DCT-RDH` obok przekroju `DCT-STDM`) jako **poziome linie referencyjne** z bezpośrednią etykietą.
* (4) **Kolorystyka, niepewność i ergonomia wykresów (P0/P1):**
  * Macierz BER w wybranej percepcyjnej skali (`inferno` domyślnie) z automatycznym kontrastem tekstu w komórkach (jasny na ciemnym, ciemny na jasnym) oraz **jawnym wyróżnieniem inwersji bitów `BER > 0.5`** (osobny znacznik/obramowanie i dopisek w legendzie, bez cichego zrównywania z `0.50`).
  * Paleta WCAG 3:1 dla ciemnego GUI (`#1E293B`, 0/10 naruszeń kontrastu) + **redundantne pary `(marker, styl linii)`** (`solid`, `dash`, `dot`, `dashdot`).
  * Spójny przełącznik niepewności (`95% CI` domyślnie / `IQR [Q1–Q3]` / `min–max`), brak wąsów przy `n = 1` z adnotacją `n = 1`, opcjonalny widok rozkładu (box/strip) dla `n ≥ 10`.
  * Przełącznik skali liniowej / logarytmicznej (`log10`) w `Timing`.
  * Zmniejszenie `HOVER_FONT_SIZE` z `24` do `13–14 px`.
Weryfikacja: `pytest tests/test_report.py` zielony; `AppTest` zakładki `Analiza` na zapisanych sesjach (w tym `TEST_1_DCT_STDM`, sesja porównawcza i FPR) oraz test przełącznika skali obok `Pomocy`; `pre-commit run --all-files` OK; wpis w `logs/dev_journal.md`; **przegląd wizualny wykresów w przeglądarce i akceptacja użytkownika**.

### G.5. Poprawki generatora raportu PDF (`core/report_mgr.py`) i pełna weryfikacja regresyjna
Przeczytaj `gui.md` §8 i `02_ARCHITECTURE.md` §3. Zmieniaj wyłącznie `core/report_mgr.py`, `gui/views/__init__.py`, `cli/cli_app.py` (opcjonalnie przekazanie domyślnej skali `inferno` w `export_pdf`, bez łamania istniejących flag CLI) i `tests/test_report.py`:
* (1) **Pełna spójność wykresów PDF z `Analiza`:** usunięcie LOESS z osi kategorycznych i `degradation_sweep`, uczciwe łamane punkt-do-punktu + frontiera Pareto w `Tradeoff`, wspólny wieloalgorytmiczny wykres `attack_param`, podział podrodzin ataków, pozioma linia referencyjna dla stałej wtyczki w sesji przekrojowej oraz skala logarytmiczna w `Timing` przy rozpiętości ≥ 2 rzędów wielkości.
* (2) **Dostępność druku (WCAG 3:1 na `#FFFFFF`):** ciemna paleta Okabe-Ito/Tol (0/10 naruszeń kontrastu na białej kartce) z tymi samymi redundantnymi parami `(marker, styl linii)`; w porównaniu sesji kontrastowa para `#0072B2` vs `#D55E00`.
* (3) **Macierz BER w PDF:** zamiana czerwono-zielonej skali `RdYlGn_r` na wybraną percepcyjną skalę (`inferno` domyślnie, zgodną z panelem obok `Pomocy`), adaptacyjny kontrast liczb w komórkach oraz wyraźne oznaczenie `over`/obramowanie dla inwersji `BER > 0.5`.
* (4) **Higiena raportu końcowego:** usunięcie wewnętrznego odwołania `03_TOOLS_AND_ENV.md §3.2` z `_thresholds_pages()`; użycie `representative_series()` w `_draw_marks` zamiast naiwnego `series[:10]`.
Weryfikacja: `pytest tests/` zielony (testy regresyjne braku `.md`/`§` w PDF, obsługi `BER > 0.5`, generacji PDF dla wszystkich 5 planów + porównania sesji oraz skali `inferno`/`cividis`); wygenerowanie testowego PDF i przegląd wzrokowy (polskie znaki, brak ucięć, czytelność); `python agents/tool/check_docs.py` OK; `pre-commit run --all-files` OK; wpis w `logs/dev_journal.md`; **akceptacja użytkownika**.

### G.6. Zapis i wczytywanie presetów analizy jako plików w `workspace/presets/` (po dowiezieniu `G.1–G.5`)
Wykonaj **wyłącznie po pełnym zamknięciu i akceptacji etapów `G.1–G.5`**. Przeczytaj `02_ARCHITECTURE.md` §3–§4, `05_PROJECT_STRUCTURE.md` i `gui.md` §7.5, §7.7. Zmieniaj wyłącznie `core/storage_mgr.py`, `gui/views/lab.py`, `gui/views/__init__.py`, `cli/cli_app.py`, `tests/test_core.py`, `agents/project_rules/05_PROJECT_STRUCTURE.md`, `agents/project_rules/02_ARCHITECTURE.md` §3–§4 i `agents/prompts/gui.md` §7.5:
* (1) **Warstwa plików presetów (`core/storage_mgr.py`):** obsługa katalogu `workspace/presets/` (analogicznie do slotów sesji w `workspace/saved/<nazwa>/`, pliki `<nazwa>.json` z walidacją nazwy jak w `save_session()`): `list_presets()`, `load_preset(name)`, `save_preset(name, payload, overwrite=False)`, `delete_preset(name)`. Schemat JSON zawiera: `name`, `description`, `plan`, `source`, `profile`, `payload` (`mode`, `seed`, `logo`), `plugins` (z zakresami), `attacks` (z zakresami), `with_attacks`.
* (2) **Obsługa presetów w `Lab` (`gui/views/lab.py`, `gui/views/__init__.py`):** spójna z `Sesja` sekcja zapisu bieżącej konfiguracji jako presetu (`Zapisz preset`, opcja nadpisania), wczytania zapisanego presetu jednym kliknięciem oraz usunięcia presetu – z walidacją brakujących wtyczek/folderów i pełnym poszanowaniem guardrails planu z `G.3`.
* (3) **Zestaw gotowych presetów badawczych i równoważność CLI (`cli/cli_app.py`):** komendy CLI do listy, zapisu, usunięcia i uruchomienia presetu (równoważność GUI ↔ CLI z `02_ARCHITECTURE.md` §4) oraz komplet startowych presetów pokrywających plany analizy i benchmark `E.3` (w tym wariant szybki na `classic`, pełny benchmark Profilu A/B, przekrój ataków, kompromis siły wtyczek, osobny `HiDDeN`, plan FPR oraz ablację `oracle_resync`).
Weryfikacja: `pytest tests/` zielony (round-trip zapis/odczyt/nadpisanie/usunięcie presetu, bezpieczna obsługa brakującej wtyczki/folderu, walidacja nazwy pliku); `AppTest` zapisu i wczytania presetu w `Lab`; `python agents/tool/check_docs.py` OK; `pre-commit run --all-files` OK; wpis w `logs/dev_journal.md`; **finalna akceptacja użytkownika**.
