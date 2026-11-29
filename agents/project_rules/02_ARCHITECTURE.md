# Architektura Systemu WATERapp

Jedyne źródło opisu warstw systemu, etapów silnika, sesji roboczej, raportów oraz równoważności GUI i CLI. Drzewo katalogów: `05_PROJECT_STRUCTURE.md`. Kontrakt wtyczek: `plugin.md` §1. Protokół badawczy: `01_PROJECT_ASSUMPTIONS.md`. Wygląd i układ GUI: `gui.md`.

## 1. Warstwy
Aplikacja działa w jednym procesie, bez serwera i bez bazy danych.

* **Silnik (`core/`):** cała logika – obrazy, ładunek, ataki, metryki, sesja, raporty, potok. Nie importuje niczego z `gui/` ani `cli/`.
* **Wtyczki (`plugins/`):** algorytmy znakowania jako czarne skrzynki `embed()` / `extract()`, wyłącznie w RAM.
* **CLI (`cli/`, Typer):** cienkie komendy wywołujące funkcje `core.engine`, `core.storage_mgr` i `core.report_mgr`.
* **GUI (`gui/`, Streamlit):** 7 zakładek (§4) wywołujących te same funkcje `core`; pliki z dysku wybiera w oknach Eksploratora Windows (`gui.md` §6).

CLI i GUI nie zawierają logiki obliczeniowej: zbierają parametry, wywołują jedną funkcję silnika i prezentują wynik. Każda funkcja dostępna w GUI jest dostępna w CLI i odwrotnie (§4).

## 2. Etapy Silnika
`core/engine.py` udostępnia cztery etapy, dwie funkcje złożone wyłącznie z tych etapów, opcjonalną funkcję oceny fałszywych alarmów (`evaluate_fpr`) oraz dwie funkcje na pliku własnym, które nie zmieniają sesji.

| Funkcja | Wejście | Wyjście |
|---|---|---|
| `embed()` | obraz lub folder, profil, tryb ładunku (`logo`, `random`, `signature` z `text` i `signature_bits`), lista algorytmów (wtyczek) z `params` | przeniesienie sesji (§3), `0_cover/`, `1_embedded/`, nowy `manifest.json` |
| `attack()` | wszystkie pliki z `1_embedded/` bieżącej sesji; lista ataków | `2_attacked/` |
| `extract()` | wszystkie pliki z `1_embedded/` (jako `none`) i `2_attacked/` | `3_extracted/` (odzyskane logo) |
| `evaluate()` | `manifest.json` i katalogi etapów | wiersze w `results.csv`; w trybie `signature` także wiersze `marked = True` w `signature_results.csv` |
| `run()` | jeden obraz, lista algorytmów, lista ataków | pełny potok (po przeniesieniu sesji) |
| `benchmark()` | folder obrazów, lista algorytmów, lista ataków; opcja `fpr=True` | pełny potok dla każdej kombinacji (po przeniesieniu sesji); z `fpr=True` na końcu plan analizy FPR na nośnikach `0_cover/` tej samej sesji (`fpr_results.csv` obok `results.csv` – zestawienie `TPR@FPR`) |
| `evaluate_fpr()` | folder nieznakowanych obrazów, profil, tryb ładunku, lista algorytmów z `params` | plan analizy FPR (Cel 9, `03_TOOLS_AND_ENV.md` §3.1) jako nowa analiza (po przeniesieniu sesji): `0_cover/`, `manifest.json` w trybie `fpr`, ekstrakcja na czystych obrazach z `0_cover/` i zapis `fpr_results.csv`; bez `1_embedded/` i `results.csv` (18 kolumn `results.csv` bez zmian) |
| `attack_file()` | plik własny, lista ataków, folder wyjściowy | pliki `<plik>__<atak>-<ha>.png` w folderze wyjściowym; `current/` bez zmian |
| `extract_file()` | plik własny, wtyczka z `params`, profil, nośnik (dla `is_blind=False`), opcjonalne logo wzorcowe albo tekst podpisu (`text`, `signature_bits`), folder wyjściowy | odzyskany znak `<plik>__<wtyczka>-<hp>.png` w folderze wyjściowym, BER i NCC (puste bez logo wzorcowego i tekstu); z tekstem weryfikacja podpisu (`FileExtraction.signature`: skrót oczekiwany i odczytany, `hamming`, `tau_bits`, `verified`, `exact`, `ties`); `current/` bez zmian |

* Etap przetwarza zawsze cały katalog etapu poprzedniego, więc po `benchmark()` można osobno uruchomić `attack` z nowym atakiem i `extract`.
* `extract()` kończy się wywołaniem `evaluate()`, więc pełny potok to trzy komendy użytkownika: `embed`, `attack` (opcjonalnie), `extract`.
* `extract()` bierze wtyczkę, `params`, ładunek odniesienia i obraz referencyjny (dla `is_blind=False`, z `0_cover/`) z `manifest.json`.
* **Gałęzie wtyczek:** algorytmy dodane do analizy to niezależne gałęzie jednego nośnika. Każda wtyczka (każdy wariant `params`) osadza znak w tym samym obrazie z `0_cover/`, nigdy w wyniku poprzedniej wtyczki – bez łączenia szeregowego. Gałąź to plik `<obraz>__<wtyczka>-<hp>.png` w `1_embedded/`.
* **Lista ataków:** każdy element to pojedynczy atak albo kaskada. Składnia CLI: `--attack jpeg:quality=50`, kaskada `--attack jpeg:quality=50+gaussian_noise:sigma=5`; opcja powtarzalna. Ataki, parametry i zakresy: `01_PROJECT_ASSUMPTIONS.md` §4.3.
* **Zakres parametru `start..stop..step`:** wartość parametru liczbowego wtyczki lub ataku może być zakresem, np. `--attack jpeg:quality=30..90..20` (30, 50, 70, 90), `--attack rotation:angle=-10..10..5`, `--plugin dct:quant_scale=0.5..1.5..0.25`.
  * Wartości `start + k·step` dla `k = 0, 1, …`, dopóki nie przekraczają `stop`; `stop` należy do zakresu, gdy jest osiągalny (wartości włącznie). Wymagane `step > 0` i `start ≤ stop`.
  * Typ według parametru: dla parametru `int` wszystkie trzy liczby są całkowite; dla `float` wartości zaokrąglane do największej liczby miejsc po przecinku spośród trzech literałów. Każda wartość przechodzi zwykłą walidację (`attack_mgr.PARAM_RANGES`, `PLUGIN_CONFIG["params"]`).
  * Jeden zakres na żądanie wtyczki (`--plugin`) lub na kaskadę (`--attack`, wszystkie kroki razem); drugi zakres w tym samym żądaniu albo zakres dla parametru nieliczbowego → `ValueError`.
  * Limit: `MAX_RANGE_VALUES = 50` wartości na zakres; więcej → `ValueError`.
  * Rozwinięcie wykonuje silnik (`resolve_plugins`, `resolve_cascades`) przed etapem: zakres wtyczki daje jedną gałąź na wartość, zakres ataku – jedną kaskadę na wartość. `manifest.json` i `results.csv` zawierają wyłącznie konkretne wartości. GUI buduje ten sam tekst (`gui.md` §6).
* **Plik własny (`attack --file`, `extract --file`):** funkcja, nie analiza – bez PSNR i SSIM, bez `results.csv` i bez zmiany `current/`; wynik trafia do folderu `--output`. `attack_file()` wykonuje listę ataków na wskazanym pliku. `extract_file()` odczytuje znak przy jawnie podanej wtyczce z `params` i profilu, dla wtyczki nieślepej także z nośnikiem (`--cover`); logo wzorcowe (`--logo`) jest opcjonalne i służy wyłącznie do BER i NCC. Plik własny jest wczytywany regułą 512x512 z `01_PROJECT_ASSUMPTIONS.md` §2.
* `embed()`, `attack()`, `extract()` i `benchmark()` przyjmują opcjonalną funkcję zwrotną postępu `on_progress(done: int, total: int)` dla paska postępu w GUI.
* **Tryb ładunku `signature`** (`aplikacja.md` §D1): `embed()`, `run()`, `benchmark()` i `evaluate_fpr()` przyjmują `text` i `signature_bits` (`L ∈ {32, 64, 128, 256}`, domyślnie 64). Przed przeniesieniem sesji silnik sprawdza, że `L` dzieli długość profilu, a `capacity_bits // L ≥ 1` dla każdej wtyczki (inaczej `ValueError` z nazwą wtyczki). Każdy obraz dostaje ten sam nośnik: podpis powtórzony `r = N/L` razy (`PayloadSpec.bits()`). Plik własny: `text` i logo wzorcowe wykluczają się (`ValueError`).
* Błąd wtyczki lub ataku trafia do `workspace/logs/app_errors.jsonl`; `benchmark()` kontynuuje od następnej kombinacji.

## 3. Sesja Robocza (`workspace/`)
Stan aplikacji to wyłącznie pliki w `workspace/`.

```text
workspace/
├── datasets/            # zbiory obrazów nośnych (classic/, <nazwa>/)
├── payloads/            # pliki logo użytkownika (także wczytane z dysku, bez zmiany rozmiaru)
├── uploads/             # obrazy wczytane z dysku po sprowadzeniu do 512x512 (PNG); foldery jako uploads/<nazwa>/
├── plugins/             # wtyczki użytkownika <klucz>_plugin.py przyjęte po test_plugin.py (plugin.md §7)
├── current/             # bieżąca sesja
│   ├── manifest.json
│   ├── 0_cover/         # obrazy nośne po sprowadzeniu do 512x512 (RGB, PNG)
│   ├── 1_embedded/
│   ├── 2_attacked/
│   ├── 3_extracted/
│   ├── results.csv
│   ├── fpr_results.csv  # opcjonalny: wyniki planu analizy FPR na nieznakowanych obrazach (cel 9)
│   └── signature_results.csv  # tryb ładunku signature: weryfikacja podpisu po głosowaniu (dodatek D1)
├── previous/            # jedna poprzednia sesja (przeniesiona automatycznie)
├── saved/<nazwa>/       # kopia sesji zapisanej pod nazwą (samodzielna)
├── presets/<nazwa>.json # zapisane presety analizy (konfiguracje planów Lab i CLI)
└── logs/app_errors.jsonl
```

**Sloty sesji:** `current` (bieżąca), `previous` (jedna poprzednia) i `saved/<nazwa>` (zapisane). Nazwy `current` i `previous` są zastrzeżone i nie mogą być nazwą sesji zapisanej.

**Reguły:**
1. **Nowa analiza** (`embed()`, `run()`, `benchmark()`, także na obrazach z `uploads/`) przenosi `current/` do `previous/` (wcześniejsza `previous/` jest usuwana), a następnie tworzy nową sesję w pustym `current/`. Przeniesienie następuje tylko wtedy, gdy `current/` zawiera `manifest.json`; pusty `current/` nie nadpisuje `previous/`.
2. `attack()` i `extract()` kontynuują bieżącą sesję. Ponowne wykonanie etapu nadpisuje jego katalog i usuwa katalogi etapów następnych.
3. **Zapis** kopiuje `current/` do `saved/<nazwa>/`. Dzięki `0_cover/` zapisana sesja nie zależy od plików w `datasets/` ani `uploads/`.
4. **Przywrócenie** do `current/`: `previous` – zamiana miejscami `current/` i `previous/` (przywrócenie jest odwracalne); `saved/<nazwa>` – przeniesienie `current/` do `previous/` (reguła 1), potem kopia `saved/<nazwa>/` do `current/`; sesja zapisana pozostaje bez zmian.
5. **Eksport** kopiuje slot (`current`, `previous` albo nazwa sesji zapisanej) do wskazanego folderu jako katalog `<slot>/` albo archiwum `<slot>.zip`; istniejący cel → błąd, bez nadpisywania.
6. **Czyszczenie** (`storage_mgr.clear_session()`) przenosi `current/` do `previous/` jak nowa analiza (reguła 1) i zostawia pusty `current/`; przywrócenie `previous` cofa czyszczenie, a `saved/` pozostaje bez zmian (decyzja użytkownika 2026-11-23). Usuwanie sesji zapisanej odbywa się osobno, po nazwie.
7. **Import plików z dysku** (`import`, okna Eksploratora w GUI): plik jest weryfikowany (rozszerzenie z listy obsługiwanych formatów `IMAGE_EXTENSIONS`, poprawne dekodowanie; inaczej `ValueError` i brak zapisu). Plik zastępczy dostawcy chmury, którego zawartość nie została pobrana (np. zdjęcie z telefonu przez Phone Link), daje `ValueError` z osobnym komunikatem „zawartość nie jest dostępna lokalnie” (atrybuty Windows OFFLINE / RECALL albo same zera po odczycie). Obraz jest sprowadzany do 512x512 regułą z `01_PROJECT_ASSUMPTIONS.md` §2 – dla całego obrazu albo dla wskazanego obszaru (`storage_mgr.import_files(…, regions=…)`, jeden obszar na plik) – i zapisywany jako `uploads/<nazwa>.png`; logo (`import --logo`) trafia do `payloads/<nazwa>.png` bez zmiany rozmiaru (dopasowanie do profilu wykonuje `payload_mgr`). Plik o tej samej nazwie jest nadpisywany. **Folder** (`import <folder>`, przycisk „Wczytaj folder…” w GUI) jest zbiorem do analizy zbiorczej: `storage_mgr.import_folder()` sprowadza każdy obraz leżący bezpośrednio w folderze do 512x512 (cały obraz, bez obszaru) i zapisuje go w `uploads/<nazwa_folderu>/`; podfoldery i pliki o rozszerzeniach spoza `IMAGE_EXTENSIONS` są pomijane i wymienione w wyniku. Obrazy trafiają najpierw do katalogu tymczasowego w `uploads/`, a `uploads/<nazwa_folderu>/` jest zastępowany w całości dopiero po weryfikacji wszystkich obrazów, więc obraz, którego nie da się odczytać, przerywa import bez zapisu i bez zmiany wcześniej wczytanego folderu o tej samej nazwie. Folder bez obrazów → `ValueError`. `uploads/` nie jest sesją i nie jest czyszczony automatycznie.
8. **Nazwy plików:** `<obraz>__<wtyczka>-<hp>.png` w `1_embedded/` oraz `<obraz>__<wtyczka>-<hp>__<atak>-<ha>.png` w `2_attacked/` i `3_extracted/`, gdzie `<hp>` i `<ha>` to pierwsze 6 znaków SHA-1 z JSON parametrów (klucze posortowane), a `<atak>` to nazwy połączone znakiem `+`. Ta sama wtyczka z różną siłą i ten sam atak z różnymi parametrami nie kolidują.
9. **Wtyczki użytkownika** (`import --plugin`, przycisk „Załaduj swój algorytm” w `Menu`): `engine.install_plugin()` uruchamia `test_plugin.py` w osobnym procesie z limitem czasu (`plugin.md` §7); wtyczka zaliczona jest kopiowana do `workspace/plugins/<klucz_docelowy>_plugin.py` (konflikt z kluczem wtyczki bazowej jest rozwiązywany automatycznie sufiksem `_2`, `_3`, …, a powtórzone `name` – etykietą `<name> (<klucz>)`), niezaliczona nie jest zapisywana. Silnik wykrywa ją obok wtyczek bazowych; przy ręcznie skopiowanym duplikacie klucza zarówno `discover_plugins()`, jak i `get_plugin()` przyznają pierwszeństwo wtyczce bazowej (duplikat trafia do `app_errors.jsonl`), a `manifest.json` zapisuje ścieżkę `workspace/plugins/…`. Ponowne wczytanie pliku o kluczu wtyczki użytkownika zastępuje tę wtyczkę; `engine.remove_plugin()` usuwa kopię. `plugins/` nie jest sesją: przeniesienie `current/` do `previous/` i zapis sesji go nie dotyczą, więc sesja zapisana z wtyczką użytkownika zachowuje wyniki, ale jej etapy można wykonać ponownie tylko póki wtyczka jest wczytana.
10. **Presety analizy** (`workspace/presets/<nazwa>.json`, obsługa `storage_mgr.list_presets()`, `load_preset()`, `save_preset()`, `delete_preset()`, komendy CLI `preset` i sekcja „Presety analizy” w `Lab`): trwałe definicje konfiguracji planów analizy (`name`, `description`, `plan`, `source`, `profile`, `payload` – `mode` z `PRESET_PAYLOAD_MODES` (`logo`, `random`, `signature`), `seed`, `logo`, a w trybie `signature` także `text` (niepusty, zapisywany po obcięciu białych znaków na brzegach) i `signature_bits` (`L ∈ {32, 64, 128, 256}`); `text` przy innym trybie jest błędem walidacji –, `plugins` z opcjonalnymi zakresami, `attacks` z opcjonalnymi zakresami, `with_attacks`) z walidacją nazwy jak dla `saved/<nazwa>/` (nazwy zastrzeżone `current`, `previous` zabronione). `presets/` nie jest slotem sesji: przenoszenie, czyszczenie i przywracanie sesji nie modyfikują presetów, a startowe presety badawcze są śledzone w repozytorium.

**`manifest.json`** (pamięć ostatnio wykonanych operacji i manifest eksperymentu):
```json
{
  "created": "2026-11-17T10:00:00",
  "mode": "single | benchmark | fpr",
  "images": ["workspace/datasets/boss/1.pgm", "..."],
  "profile": "A",
  "payload": {"mode": "random", "seed": 42, "logo": null},
  "plugins": [{"path": "plugins/classic/dct_plugin.py", "params": {"strength": 12.0}}],
  "attacks": [[{"name": "jpeg", "params": {"quality": 75}}]],
  "environment": {"python": "3.12.x", "os": "...", "cpu": "...", "numpy": "...", "opencv": "...", "pywavelets": "...", "scikit-image": "...", "dl_attack_device": "cpu | cuda (<nazwa GPU>)"},
  "stages_done": ["embed", "attack", "extract"]
}
```
* `payload` w trybie `signature` (`aplikacja.md` §D1): `{"mode": "signature", "text": "WATERapp 2026", "hash": "sha3-256", "signature_bits": 64, "digest": "1a656b630b18dacd", "seed": null, "logo": null}`, gdzie `text` – treść podpisu, `hash` – `sha3-256`, `signature_bits` – `L`, `digest` – podpis szesnastkowo (`L/4` cyfr); `seed` i `logo` puste. Kolumna `payload` w `results.csv` ma postać `signature:sha3-256:L=<L>:<8 pierwszych cyfr skrótu>`. Manifesty `logo` i `random` (także starszych sesji) nie mają tych pól.
* `environment.dl_attack_device` – urządzenie ataków DL (`01_PROJECT_ASSUMPTIONS.md` §4.3), zapisywane przez etap `attack`, gdy któraś kaskada ma krok DL (bez kroku DL klucza brak); późniejsze etapy go nie zmieniają, bo wynik `uint8` ataku DL na CPU i GPU może się różnić o pojedyncze poziomy jasności.

**`results.csv`** – stałe kolumny, jeden wiersz na kombinację obraz × wtyczka × atak:
`image, plugin, params, profile, payload, attack, attack_params, capacity_bits, bpp, psnr, ssim, attack_psnr, attack_ssim, ber, ncc, embed_time_s, extract_time_s, passed`

* `psnr`, `ssim` – obraz nośny z `0_cover/` względem obrazu ze znakiem (RGB), identyczne dla wszystkich ataków danej kombinacji.
* `attack_psnr`, `attack_ssim` – jakość obrazu po ataku: obraz ze znakiem z `1_embedded/` względem obrazu z `2_attacked/` (RGB; dla kaskady obraz końcowy), puste (`NaN`) dla `none`; definicje i zastrzeżenie dla ataków geometrycznych: `03_TOOLS_AND_ENV.md` §3.1. `storage_mgr.read_results` uzupełnia kolumny brakujące w sesjach zapisanych przed ich dodaniem (zadanie 8.8c) wartością `NaN`, bez zmiany pliku sesji.
* `capacity_bits` = `min(długość profilu, plugin.effective_capacity_bits())` dla rzeczywistej instancji wtyczki i jej `params` (domyślnie `PLUGIN_CONFIG["max_capacity_bits"]`, `plugin.md` §1.2); `ber` i `ncc` liczone na tych bitach; `bpp` = `capacity_bits / (512·512)`.
* Brak ataku: `attack = none`. Kaskada: nazwy połączone `+`. `passed` – spełnienie progów z `03_TOOLS_AND_ENV.md` §3.2 (z warunkiem spójności bazowej wiersza `none`).
* Czasy mierzone `time.perf_counter()` dla pojedynczego wywołania `embed()` i `extract()`.
* **`fpr_results.csv`** (opcjonalny, generowany przez plan analizy FPR z celu 9): jeden wiersz na kombinację nieznakowany obraz z `0_cover/` × wtyczka × `params`; kolumny `image, plugin, params, profile, payload, reference_image, capacity_bits, ber, ncc, false_positive, extract_time_s` (`reference_image` – sąsiedni nośnik referencyjny wtyczki nieślepej, pusty dla ślepej; `false_positive` – `BER ≤ τ`, `03_TOOLS_AND_ENV.md` §3.1). Brak pliku w starszych sesjach nie powoduje błędu odczytu.
* **`signature_results.csv`** (tryb ładunku `signature`, `aplikacja.md` §D1): kolumny `image, plugin, params, profile, payload, attack, attack_params, marked, capacity_bits, signature_bits, copies, ties, raw_ber, signature_ber, hamming, tau_bits, verified, exact`. `evaluate()` dopisuje wiersz `marked = True` do każdego wiersza `results.csv` (`raw_ber` = `ber` wiersza, czyli BER kanału przed głosowaniem; `copies` – pełne kopie podpisu w `capacity_bits`; `ties` – remisy głosowania), a plan FPR – wiersz `marked = False` (`attack = none`) dla każdej pary obraz nieznakowany × wtyczka (fałszywa weryfikacja). `storage_mgr.write_signature_results(rows, marked)` zastępuje wyłącznie wiersze o tej samej wartości `marked` (w pliku wiersze `marked = True` poprzedzają `marked = False`), a `read_signature_results()` dla sesji bez pliku zwraca pustą ramkę. Cykl życia jak `fpr_results.csv`: nowy `0_cover/` usuwa plik, a ponowne `attack` lub `extract` usuwa i przepisuje tylko wiersze `marked = True`. 18 kolumn `results.csv` pozostaje bez zmian.
* **Plan FPR w sesji:** sesja z samym planem FPR ma `mode = fpr` i `stages_done = ["fpr"]`; `benchmark --fpr` dopisuje `fpr` po `evaluate`. Etap `fpr` czyta wyłącznie `0_cover/` i listę algorytmów manifestu, więc nie należy do łańcucha `embed → attack → extract → evaluate`: ponowne wykonanie `attack` lub `extract` zachowuje `fpr_results.csv` i wpis `fpr`, a nowy `0_cover/` (nowa analiza) usuwa plik.

**Raport zbiorczy** (`report`, Analiza): grupowanie po `plugin, params, profile, payload, attack, attack_params`; dla każdej metryki (`psnr`, `ssim`, `attack_psnr`, `attack_ssim`, `ber`, `ncc`) i czasu średnia, odchylenie standardowe próbkowe (`ddof = 1`), 95% przedział ufności (CI) oraz liczebność `n`. Rozrzut w grupie to rozrzut po obrazach przy stałym wariancie ataku.
* **95% CI** (`metrics.confidence_bounds`, decyzja użytkownika 2026-11-25): przedział średniej z rozkładu t-Studenta `średnia ± t(0,975; n − 1) · s / √n`, gdzie `n` – liczba niepustych wartości metryki w grupie; granice przycięte do dziedziny metryki (`metrics.METRIC_DOMAINS`: BER `[0, 1]`, SSIM i NCC `[−1, 1]`, PSNR i czasy `≥ 0`), bo przy małym `n` i BER bliskim 0 wzór daje ujemną dolną granicę. Brak przedziału dla `n < 2` oraz nieskończonej średniej (PSNR = `inf` przy `MSE = 0`). Kolumny `<metryka>_ci_low`, `<metryka>_ci_high`.
* **Format komórki** (`report_mgr.format_summary`, CLI, PDF, GUI): „średnia ± odchylenie”, a w drugiej linii „[dolna; górna]” (w GUI w tej samej linii); bez przedziału – sama pierwsza linia.
* **Tabele scenariuszy** analizy (`gui.md` §8) stosują tę samą regułę grupowania i dodają minimum i maksimum (wąsy min–max wykresów).
* **Kompromis niewidoczność–odporność** (`report_mgr` – tabela scenariusza `tradeoff`): wiersz na wariant wtyczki; PSNR osadzenia ze statystyk wierszy `none`; średni `BER` po atakach z **równym ważeniem kategorii ataków** (kategoria = nazwa ataku, kaskada to jedna nazwa): `ber_mean` = średnia po kategoriach średnich kategorii `m_c` (po obrazach i wariantach w obrębie nazwy ataku), więc przeszukiwanie wielu wariantów jednego ataku nie dominuje wyniku. Dyspersja **międzyobrazowa** dotyczy wyniku obrazu `B_i` (średnia po kategoriach średnich obrazu w obrębie kategorii): `ber_std`, 95% CI, `ber_min`, `ber_max`, `n` – liczba obrazów (przy komplecie wariantów dla każdego obrazu średnia `B_i` równa się `ber_mean`); dyspersja **międzyatakowa** dotyczy średnich `m_c`: `ber_attack_std`, `ber_attack_min`, `ber_attack_max`, `n_attacks` – liczba kategorii. Wąsy obu osi wykresu kompromisu to 95% CI po obrazach (decyzja użytkownika 2026-11-25).
  * **Rodziny ataków (etap 14.2):** agregat równo ważony liczony jest osobno w obrębie rodziny (`attack_mgr.attack_family`; kaskada z krokiem DL należy do rodziny DL). Kolumny bez przedrostka (`ber_mean`, …, `n`, `n_attacks`) obejmują wyłącznie ataki klasyczne – definicja bez zmian, więc wynik jest równy wynikowi tej samej sesji bez wierszy DL i porównywalny z sesjami bez ataków DL. Rodzina DL ma te same kolumny z przedrostkiem `dl_` (`dl_ber_mean`, `dl_ber_std`, 95% CI, `dl_ber_min`, `dl_ber_max`, `dl_ber_attack_std`, `dl_ber_attack_min`, `dl_ber_attack_max`, `dl_n`, `dl_n_attacks`); rodzina nieobecna w wariancie ma statystyki puste i liczebności 0, a wykres kompromisu rysuje osobną serię każdej obecnej rodziny (`report_mgr.tradeoff_families`). Nazwa ataku spoza rejestru `attack_mgr` (sesja z innym zestawem ataków) nie należy do żadnej rodziny: zostaje w scenariuszach pojedynczych ataków, ale nie wchodzi do agregatów. Uzasadnienie: WAVES (An i in., 2024) raportuje rodziny ataków oddzielnie, a dołączenie silnych ataków DL do jednej średniej zmieniałoby ranking metod zależnie od składu sesji. Scenariusze pojedynczych ataków, przebiegi parametru, degradacja obrazu po ataku i macierze algorytm × atak pozostają bez podziału (ataki DL jako kolejne kategorie po klasycznych).

**Zestawienie dwóch sesji** (`report --session <slot 1> --compare <slot 2>`, zestawienie z drugą sesją w zakładce Analiza; `report_mgr.compare_sessions`): porównanie np. Profilu A i Profilu B tych samych algorytmów na tym samym zbiorze obrazów, bez uruchamiania silnika. Sesje muszą mieć ten sam zbiór obrazów w `results.csv` (inaczej `ValueError`); warianty łączone po `plugin, params` (profil i ładunek należą do sesji), wariant obecny w jednej sesji ma puste wartości drugiej. Tabela algorytmów: `capacity_bits`, `bpp`, `psnr_mean` osadzenia (`none`), `ber_mean` kompromisu (ataki klasyczne, równe ważenie kategorii) i `dl_ber_mean` (ataki DL; kolumna tekstowa pomijana, gdy żadna sesja nie ma ataków DL) z 95% CI obu sesji, `n`; tabela wariantów ataku (z `none`): średni `ber` i `ncc`, `n`. Kolumny `<miara>_1`, `<miara>_2` i `<miara>_delta` = sesja 2 − sesja 1; komórka tekstowa „sesja 1 → sesja 2” i w drugiej linii „Δ ±…”.

**Raport PDF** (`report --pdf`, przycisk „Eksport PDF” w Ekstrakcja i Analiza): `core/report_mgr.py`, funkcja `export_pdf(session)` zwraca bajty PDF sesji (dowolny slot); raport nie zmienia sesji. Biblioteka `matplotlib` bez `pyplot` (`matplotlib.figure.Figure`, `PdfPages`, wbudowana czcionka DejaVu Sans z polskimi znakami), strony A4 (z automatyczną wielostronicową paginacją długich list tekstowych, np. 100 obrazów manifestu, oraz przekazywaniem `workspace` do ustalania kolejności i kolorów wtyczek):
1. metadane `manifest.json` (data, tryb, profil, ładunek, obrazy, wtyczki z `params`, ataki, etapy) i środowisko (`environment`);
2. progi `passed` ze stałych `core.metrics`;
3. obrazy etapów pierwszego obrazu sesji (kolejność nazw): dla każdej gałęzi wtyczki nośnik | obraz ze znakiem | mapa osadzenia | znak odzyskany bez ataku, do 4 gałęzi na stronę; w sesji `signature` czwarty panel to panel tekstowy podpisu (`report_mgr.signature_readout`: skrót oczekiwany i odczytany z oznaczeniem różnych cyfr, `HD/L`, `τ_L`, werdykty, BER kanału i remisy) zamiast obrazu znaku;
4. raport zbiorczy (tabela jak `report`, dzielona na strony);
5. wykres każdego scenariusza analizy z `gui.md` §8 (te same scenariusze co w zakładce Analiza, w tym opcjonalna sekcja FPR, gdy sesja zawiera `fpr_results.csv`); sesja `signature` nie ma strony „Znaki odzyskane” (`report_mgr.is_signature_results`), a przed sekcją FPR dostaje strony scenariuszy podpisu (`report_mgr.detect_signature_scenarios`, `gui.md` §8) i tabelę `report_mgr.signature_summary` (udziały `verified` i `exact` z 95% CI Wilsona, średnie `raw_ber`, `signature_ber`, `hamming`, `ties`; ta sama tabela pod raportem zbiorczym komendy `report`).

Bez eksportu wykresów Plotly do obrazów (wymaga przeglądarki Chrome).

## 4. Równoważność GUI i CLI
| Zakładka GUI | Plik widoku | Komenda CLI | Funkcja `core` |
|---|---|---|---|
| Menu | `home.py` | `plugins`, `import --plugin`, `plugins --remove` | `engine.discover_plugins()` – opis protokołu, kafelki algorytmów, metryk i testu FPR; `engine.install_plugin()`, `engine.remove_plugin()` – wtyczki użytkownika (`plugin.md` §7) |
| Osadzanie | `embedding.py` | `embed`, `import`, `logo` | `engine.embed()`; `storage_mgr.import_files()`; `storage_mgr.prepare_logo()` |
| Atak | `attack.py` | `attack`, `attack --file … --output …` | `engine.attack()`; `engine.attack_file()` |
| Ekstrakcja | `extraction.py` | `extract`, `extract --file … --output …`, `report --pdf` | `engine.extract()`; `engine.extract_file()`; `report_mgr.export_pdf()` |
| Lab | `lab.py` | `run`, `benchmark`, `benchmark --fpr`, `fpr`, `preset list`, `preset run` | planer analiz (plan analizy + opcja „Wczytaj preset”): `engine.run()` – analiza pojedyncza z listą algorytmów; `engine.benchmark()` – analiza statystyczna (z `fpr=True` także plan FPR); `engine.evaluate_fpr()` – opcjonalny plan analizy FPR; `storage_mgr.list_presets()`, `load_preset()` – wczytywanie presetu do docelowego planu |
| Analiza | `analysis.py` | `report`, `report --pdf`, `report --compare` | podgląd wyników sesji bez wywołań silnika: raport zbiorczy, scenariusze i wykresy z `results.csv`/`fpr_results.csv`; `report_mgr.compare_sessions()` – zestawienie dwóch sesji; `report_mgr.export_pdf()` |
| Sesja | `session.py` | `session status`, `session save`, `session restore`, `session export`, `session delete`, `session clear`, `session list`, `preset save`, `preset delete` | `storage_mgr.session_slots()` (stan slotów), `save_session()`, `restore_session()`, `export_session()`, `delete_saved_session()`, `clear_session()`; `storage_mgr.save_preset()`, `delete_preset()` – zapis i usuwanie presetów analizy |

**Komendy CLI celów 8–10** (pozostałe bez zmian):
* `session restore <previous|nazwa>`, `session export <slot> --output <folder> [--zip]`, `session delete <nazwa>`; `session status` pokazuje także sloty `previous` i liczbę sesji zapisanych;
* `import <plik>... [--logo]` – import plików z dysku (§3, reguła 7), wypisuje rozmiar pierwotny i wykonaną operację; w GUI odpowiada mu przycisk „Wczytaj z dysku…” w każdej zakładce z wyborem pliku; `import <plik> --region x,y,width,height` – obszar obrazu pierwotnego dla jednego pliku obrazu (bez `--logo`), w GUI zaznaczany myszą w podglądzie wczytania;
* `import <plik>_plugin.py... --plugin` – wczytanie wtyczki użytkownika (§3, reguła 9): tabela kontroli `test_plugin.py`, kod wyjścia 1 przy odrzuceniu; w GUI przycisk „Załaduj swój algorytm” w `Menu`; `plugins --remove <klucz>` – usunięcie wtyczki użytkownika (w GUI przycisk „Usuń” na jej kafelku); `plugins` pokazuje kolumnę „źródło” (`bazowa` / `użytkownika`);
* `logo <plik> [--profile A|B] [--threshold 0..254] [--invert]` – logo czarno-białe w rozmiarze profilu (`01_PROJECT_ASSUMPTIONS.md` §3.2) zapisane jako `workspace/payloads/<nazwa>_<profil>.png`, z podglądem znakowym w terminalu; bez `--threshold` próg Otsu;
* `report [--session <slot>] --pdf <plik>` – raport PDF; `--session` przyjmuje `previous` albo nazwę sesji zapisanej, domyślnie `current`;
* `report --session <slot 1> --compare <slot 2>` – zestawienie dwóch sesji (§3, cel 9) zamiast raportu zbiorczego: tabela algorytmów i tabela wariantów ataku z komórkami „sesja 1 → sesja 2” i różnicą Δ; odpowiednik zestawienia z drugą sesją w zakładce `Analiza`; ta sama sesja dwa razy albo różne zbiory obrazów → błąd danych wejściowych;
* `attack --file <plik> --attack … --output <folder>` i `extract --file <plik> --plugin … --profile … [--cover …] [--logo …] --output <folder>` – funkcje na pliku własnym (§2);
* `--payload signature --text "<tekst>" [--signature-bits 32|64|128|256]` w `embed`, `run`, `benchmark` i `fpr` – podpis tekstowy SHA3 (`aplikacja.md` §D1, `signature_results.csv`); `--payload signature` bez `--text` albo `--text` przy innym trybie → błąd parametru; `extract --file <plik> --plugin … --profile … --text "<tekst>" [--signature-bits L] --output <folder>` – weryfikacja podpisu pliku własnego (skrót oczekiwany i odczytany, `HD/L`, `τ_L`, remisy, werdykt i odczyt dokładny; `--text` wyklucza `--logo`); `session status` pokazuje etykietę ładunku (`payload_label`) i liczbę wierszy `signature_results.csv`, a `report` – etykietę ładunku w nagłówku; presety (`preset save`) obsługują tryby `logo`, `random` i `signature` (reguła 10 w §3); białe znaki na brzegach `--text` są obcinane w `core` (ten sam podpis co w GUI);
* `fpr <folder> --plugin … [--profile] [--payload] [--logo] [--seed]` – opcjonalny plan analizy FPR jako nowa analiza na nieznakowanych obrazach (cel 9, `engine.evaluate_fpr()`, zapis `fpr_results.csv`; odpowiednik planu „Analiza FPR” zakładki `Lab` z wyłączonym przełącznikiem „Dołącz benchmark z listą ataków”); `benchmark <folder> … --fpr` – benchmark i plan FPR na tych samych nośnikach (zestawienie `TPR@FPR`; plan „Analiza FPR” z włączonym przełącznikiem); `report` pokazuje tabele FPR (i `TPR@FPR`), gdy sesja zawiera `fpr_results.csv`, a dla sesji z samym planem FPR – wyłącznie je;
* zakres `start..stop..step` w `--plugin` i `--attack` komend `embed`, `attack`, `run`, `benchmark` (§2), w tym ataki DL (`dl_regen`, `dl_adv` z `01_PROJECT_ASSUMPTIONS.md` §4.3);
* `preset list`, `preset save <nazwa> --plan <single|compare|attack_sweep|plugin_sweep|fpr> --source <ścieżka> -p … [-a …] [--profile] [--payload logo|random|signature] [--logo] [--seed] [--text "<tekst>"] [--signature-bits L] [--description] [--with-attacks|--no-attacks] [--overwrite]` (`--payload signature` bez `--text` albo `--text` przy innym trybie → błąd parametru), `preset delete <nazwa>`, `preset run <nazwa>` (przekazuje `text` i `signature_bits` presetu do `run`, `benchmark` albo `fpr`) – trwały zapis, lista, usuwanie i uruchamianie presetów analizy z `workspace/presets/<nazwa>.json` (§3, reguła 10; wczytywanie – opcja „Wczytaj preset” w `Lab`, zapis i usuwanie – sekcja „Presety analizy” w `Sesja`).

Podglądy GUI (mapa różnic, podgląd kroku ataku, łańcuch kaskady, podgląd sprowadzenia do 512x512) i okna Eksploratora nie mają odpowiednika w CLI: CLI przyjmuje ścieżki plików.

Uruchomienie z korzenia repozytorium: `python -m cli.cli_app <komenda>` oraz `python -m streamlit run gui/app.py` (forma `python -m` zapewnia import pakietu `core`).

## 5. Schemat Blokowy
```text
+---------------------------+        +---------------------------+
|  GUI (Streamlit)          |        |  CLI (Typer)              |
|  7 zakladek               |        |  komendy z tabeli §4      |
+---------------------------+        +---------------------------+
              |                                    |
              +----------------+-------------------+
                               | (import, jeden proces)
                               v
+=================================================================+
|                      SILNIK (core/engine.py)                    |
|   embed()  ->  attack()  ->  extract()  ->  evaluate()          |
|   run()  /  benchmark()  =  petla po czterech etapach           |
|   attack_file()  /  extract_file()  =  plik wlasny, bez sesji   |
|                                                                 |
|   image_mgr  payload_mgr  attack_mgr  metrics  storage_mgr      |
|   report_mgr (scenariusze, PDF)                                 |
+=================================================================+
        | embed() / extract()                     | pliki
        v                                         v
+---------------------------+        +---------------------------+
|  WTYCZKI (plugins/)       |        |  WORKSPACE                |
|  LSB, DCT, DWT,           |        |  current/  previous/      |
|  DWT-DCT, DWT-SVD         |        |  saved/  uploads/  logs/  |
|  tylko RAM, zero I/O      |        |  datasets/  payloads/     |
+---------------------------+        +---------------------------+
```

## 6. Wzorzec "Core + Plugins"
Wszystkie algorytmy znakujące są bezstanowymi wtyczkami wywoływanymi przez `embed()` i `extract()`. Sygnatury, schemat `PLUGIN_CONFIG`, obsługa `reference_image`, hiperparametry `params` oraz zasady wykrywania wtyczek: `plugin.md` §1. Typy i kształty danych: `projekt.md` §2.
