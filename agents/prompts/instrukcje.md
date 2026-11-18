# Instrukcje Realizacji WATERapp

Jedyne źródło celów i zadań projektu.

**Reguły pracy:**
1. Wykonywane jest jedno zadanie na raz, w kolejności numerów. Po weryfikacji agent zatrzymuje się i czeka na potwierdzenie.
2. Zadanie spoza tej listy nie jest wykonywane: agent odmawia i pyta użytkownika, czy dopisać je do listy.
3. Agent tworzy i zmienia wyłącznie pliki wymienione w zadaniu. Plik spoza `05_PROJECT_STRUCTURE.md` nie powstaje.
4. Po zadaniu agent oznacza je `[wykonane]` i dopisuje wpis do `logs/dev_journal.md`, także dla każdej decyzji nierozstrzygniętej przez specyfikację (format: `CLAUDE.md` §4).
5. Ścieżki dokumentów w promptach są względne wobec `agents/project_rules/`. Sekcje `plik.md §n` czytaj przez `agents/tool/doc_section.py`, wtyczki weryfikuj zbiorczo przez `agents/tool/check_plugins.py`, a po zmianie dokumentacji uruchom `agents/tool/check_docs.py` (`CLAUDE.md` §2).
6. `test.py` jest narzędziem deweloperskim; wyniki pracy pochodzą wyłącznie z silnika (`results.csv`).

## Cele (wymierne)

1. **Spójność:** zero odwołań do FastAPI, `api/`, `status.json`, `temp/`, `evidence/` w repozytorium; drzewo katalogów równe `05_PROJECT_STRUCTURE.md`; `test.py` wykonuje wszystkie kontrole z `plugin.md` §5, a kod wyjścia 0 z `--psnr-range 39 41` jest pełnym dowodem progów celu 4.
2. **Fundament:** `pytest tests/test_core.py` zielony; obraz zawsze `512x512`; round-trip RGB→YCbCr→RGB z błędem ≤ 1 poziom; ładunek A = 1024, B = 4096 bitów; ładunek `random` deterministyczny dla tej samej nazwy obrazu i ziarna.
3. **Metryki i LSB:** `pytest tests/test_metrics.py` zielony (w tym NCC dla mianownika 0); `python test.py --plugin plugins/classic/lsb_plugin.py` kończy się kodem 0 dla profili A i B przy BER = 0.
4. **Wtyczki DCT, DWT, DWT-DCT, DWT-SVD:** `python test.py --plugin <wtyczka> --psnr-range 39 41` kończy się kodem 0 dla każdej, czyli przy domyślnych `params` na `src/example.png`: PSNR 40 ± 1 dB, SSIM ≥ 0.95, BER ≤ 0.01 (profil A).
5. **Silnik:** etapy `embed`, `attack`, `extract`, `evaluate` wywoływalne osobno i przetwarzające cały katalog poprzedniego etapu; dokładnie 8 deterministycznych ataków; sesja w `workspace/current/` z `0_cover/` i `manifest.json`; zapis i czyszczenie sesji; `results.csv` o 16 stałych kolumnach z wierszem `none` dla każdej kombinacji.
6. **CLI:** komendy `plugins`, `embed`, `attack`, `extract`, `run`, `benchmark`, `report`, `session status|save|clear|list`; potok w trzech osobnych komendach daje te same metryki co `run`.
7. **GUI i dokumentacja:** 6 zakładek (Home, Embedding, Attacks, Extraction, Lab, Dashboard); każda wykonuje to samo co jej komenda CLI; GUI nie zawiera logiki poza wywołaniami `core`; `docs/dokumentacja.md` zawiera wszystkie sekcje z zadania 7.4, a każda liczba w niej ma wskazane źródło.

**Dodatki** (poza celami, wyłącznie na wyraźne polecenie): D1 Profil C i tekst, D2 scrambling, D3 HiDDeN-64, D4 trening adwersarialny. Specyfikacja: `aplikacja.md` §2.

## Zadania

cel1
1.1. Ujednolicić dokumentację. [wykonane]
 —
1.2. Dostosować repozytorium do `05_PROJECT_STRUCTURE.md`. [wykonane]
 Przeczytaj 05_PROJECT_STRUCTURE.md. Usuń api/, tests/test_api.py i agents/project_rules/04_AI_AGENT_RULES.md. Zmień w Git nazwę claude.md na CLAUDE.md (git mv przez nazwę pośrednią). W workspace/ zastąp temp/, evidence/, results/ katalogami current/ i saved/ z plikiem .gitkeep i popraw wpisy w .gitignore. Z requirements.txt usuń fastapi, uvicorn, pydantic, python-multipart, requests, httpx oraz popraw komentarze. Nie twórz żadnego kodu. Weryfikacja: wyszukiwanie "fastapi|status.json|evidence|workspace/temp" w repozytorium zwraca trafienia wyłącznie w logs/ i instrukcje.md.
1.3. Uzupełnić kontrole w `test.py`. [wykonane]
 Przeczytaj plugin.md §1.3, §1.4 i §5 oraz 03_TOOLS_AND_ENV.md §3.1. Zmieniaj tylko test.py; nie czytaj go w całości, tylko funkcje, które zmieniasz (check_declarations, verify_plugin, parse_args). Dodaj: (1) opcję --psnr-range MIN MAX, która zamienia PSNR (RGB) w kontrolę, oraz kontrolę SSIM ≥ 0.95; (2) kontrolę ValueError dla wtyczki nieślepej wywołanej z reference_image=None; (3) metrykę NCC według wzoru z §3.1; (4) metrykę informacyjną "BER po RGB": scalenie Y' do RGB, ponowne rozdzielenie Y i ekstrakcja; (5) kontrolę dozwolonych wartości domain, supported_colorspaces, is_blind i requires_gpu. Bez trybu ładunku random. Weryfikacja: uruchom test.py na tymczasowej sondzie LSB i sondzie nieślepej w katalogu poza repozytorium (nie zapisuj ich w projekcie); sonda nieślepa bez ValueError ma dać FAIL, a --psnr-range 39 41 dla LSB ma dać FAIL (PSNR ≈ 53 dB).

cel2
2.1. Utworzyć `plugins/base_plugin.py`. [wykonane]
 Przeczytaj plugin.md §1 i projekt.md. Utwórz klasę abstrakcyjną BasePlugin z metodami embed() i extract() dokładnie według kontraktu. Zmieniaj tylko ten plik.
2.2. Utworzyć `core/image_mgr.py`. [wykonane]
 Przeczytaj 01_PROJECT_ASSUMPTIONS.md §2. Zaimplementuj wczytanie obrazu, wymuszenie 512x512, rozdzielenie i scalenie kanału Y, zapis PNG. Zmieniaj tylko ten plik.
2.3. Utworzyć `core/payload_mgr.py`. [wykonane]
 Przeczytaj 01_PROJECT_ASSUMPTIONS.md §3. Zaimplementuj dla profili A i B: tryb logo (logo → bity z binaryzacją Otsu, bity → obraz logo) oraz tryb random (bity z np.random.default_rng([seed, zlib.crc32(nazwa_obrazu)])). Bez Profilu C, bez tekstu, bez scramblingu. Zmieniaj tylko ten plik.
2.4. Napisać `tests/test_core.py`. [wykonane]
 Napisz testy: rozmiar 512x512 dla wejścia szarego i RGB, round-trip YCbCr z błędem ≤ 1 poziom, bezstratny round-trip obrazu szarego, długości ładunku 1024 i 4096, round-trip logo↔bity, determinizm i różnica ładunku random dla dwóch nazw obrazów. Uruchom pytest tests/test_core.py i pokaż wynik.

cel3
3.1. Utworzyć `core/metrics.py` i `tests/test_metrics.py`. [wykonane]
 Przeczytaj 03_TOOLS_AND_ENV.md §3. Zaimplementuj PSNR i SSIM na RGB (scikit-image), BER, NCC według wzoru z §3.1 (NCC = 0 przy mianowniku 0), ocenę progów z §3.2 oraz raport zbiorczy (średnia, odchylenie standardowe, n) według 02_ARCHITECTURE.md §3. Testy na przypadkach o znanym wyniku: identyczne obrazy, odwrócone bity, same zera, losowe bity. Uruchom pytest tests/test_metrics.py i pokaż wynik.
3.2. Utworzyć `plugins/classic/lsb_plugin.py`. [wykonane]
 Przeczytaj plugin.md i projekt.md. Zaimplementuj LSB według szablonu z projekt.md §4 jako punkt odniesienia. Weryfikacja: python test.py --plugin plugins/classic/lsb_plugin.py dla --profile A oraz --profile B, kod wyjścia 0.

cel4
4.1. Utworzyć `plugins/classic/dct_plugin.py`. [wykonane]
 Przeczytaj plugin.md §2, §3, §4.2 i projekt.md. Zaimplementuj algorytm ze wskazanego przez użytkownika artykułu, z sekcją "Odstępstwa od artykułu" w docstringu. Skalibruj domyślną siłę do PSNR 40 ± 1 dB na src/example.png. Weryfikacja: test.py kod 0 oraz progi z celu 4.
4.1a. Ograniczyć progi jakości w `test.py` do profilu kalibracji. [wykonane]
 Przeczytaj plugin.md §5 i 01_PROJECT_ASSUMPTIONS.md §4.4. Siła skalibrowana do PSNR 40 dB dla profilu A daje dla profilu B ok. 6 dB mniej (DCT: PSNR 34,37 dB, SSIM 0,930), więc stała kontrola SSIM ≥ 0.95 odrzuca profil B każdej skalibrowanej wtyczki. W test.py kontrola SSIM ≥ 0.95 obowiązuje tylko razem z --psnr-range; bez tej opcji SSIM jest metryką informacyjną. W agents/tool/check_plugins.py opcja --calibration dodaje --psnr-range wyłącznie dla profilu A. Popraw plugin.md §5 (ZALICZONO dla każdego profilu, progi jakości tylko dla profilu A). Zmieniaj tylko test.py, check_plugins.py i plugin.md. Weryfikacja: check_plugins.py --calibration dla lsb_plugin.py i dct_plugin.py (A i B) kod 0, check_docs.py bez błędów.
4.2. Utworzyć `plugins/classic/dwt_plugin.py`. [wykonane]
 Przeczytaj plugin.md §2, §3, §4.3 i projekt.md. Punkt wyjścia: example/DWT.py i example/DWT.md (Kundur, Hatzinakos 1998). Skalibruj domyślną siłę do PSNR 40 ± 1 dB. Weryfikacja: test.py kod 0 oraz progi z celu 4.
4.3. Utworzyć `plugins/classic/dwt_dct_plugin.py`. [wykonane]
 Przeczytaj plugin.md §2, §3, §4.4 i projekt.md. Zaimplementuj hybrydę według wskazanego przez użytkownika artykułu. Skalibruj domyślną siłę do PSNR 40 ± 1 dB. Weryfikacja: test.py kod 0 oraz progi z celu 4.
4.4. Utworzyć `plugins/classic/dwt_svd_plugin.py`. [wykonane]
 Przeczytaj plugin.md §1.4, §2, §3, §4.5 i projekt.md. Źródło wskazuje użytkownik (kandydat: Begum i in., Algorithms 2024). Jeśli artykuł wymaga danych pomocniczych z ładunku (U_w, V_w, S_w), zaimplementuj wariant ślepy QIM z §4.5 i opisz to w "Odstępstwach od artykułu". Skalibruj domyślną siłę do PSNR 40 ± 1 dB. Weryfikacja: test.py kod 0 oraz progi z celu 4.

cel5
5.1. Utworzyć `core/attack_mgr.py`. [wykonane]
 Przeczytaj 01_PROJECT_ASSUMPTIONS.md §4.3. Zaimplementuj dokładnie 8 ataków z tabeli jako deterministyczne funkcje ndarray → ndarray działające w RAM (ataki losowe z parametrem seed, rotation z parametrem oracle_resync), rejestr nazwa → funkcja z parametrami domyślnymi oraz kaskadę jako listę. Żadnych innych ataków. Dopisz do tests/test_core.py test determinizmu i rozmiaru wyjścia każdego ataku.
5.2. Utworzyć `core/storage_mgr.py`. [wykonane]
 Przeczytaj 02_ARCHITECTURE.md §3. Zaimplementuj zwykłe funkcje: czyszczenie current/, zapis i odczyt manifest.json (z sekcją environment), zapis obrazów etapów według konwencji nazw z hashem parametrów, dopisanie wiersza results.csv (16 kolumn), zapis, lista i usuwanie zapisanych sesji, wpis do app_errors.jsonl. Bez klas abstrakcyjnych. Zmieniaj tylko ten plik.
5.3. Utworzyć `core/engine.py`. [wykonane]
 Przeczytaj 02_ARCHITECTURE.md §2 i §3 oraz plugin.md §1. Zaimplementuj wykrywanie wtyczek oraz funkcje embed(), attack(), extract(), evaluate(), run() i benchmark() zgodnie z regułami sesji: etap przetwarza cały katalog poprzedniego etapu, wariant none jest oceniany zawsze, obraz referencyjny pochodzi z 0_cover/, benchmark() przyjmuje on_progress. run() i benchmark() składają się wyłącznie z wywołań czterech etapów. Błędy wtyczek zapisuj do app_errors.jsonl, benchmark() kontynuuje. Zmieniaj tylko ten plik.
5.4. Dopisać testy integracyjne silnika w `tests/test_core.py`. [wykonane]
 Dopisz testy: embed(), attack(jpeg), extract() jako trzy osobne wywołania dają te same metryki co run(); nowy embed() czyści current/; zapis sesji tworzy saved/<nazwa>/ z 0_cover/; dwie siły tej samej wtyczki nie kolidują nazwami plików; results.csv ma 16 kolumn i wiersz none. Uruchom pytest i pokaż wynik.

cel6
6.1. Utworzyć `cli/cli_app.py`. [wykonane]
 Przeczytaj 02_ARCHITECTURE.md §2 i §4. Zaimplementuj w Typer dokładnie komendy z celu 6 jako cienkie wywołania core.engine i core.storage_mgr, ze składnią --attack z §2 i opcjami --plugin, --profile, --logo dla pliku spoza sesji; wyniki w tabelach Rich. Zero logiki obliczeniowej w CLI. Weryfikacja: wykonaj potok trzema komendami (embed, attack, extract) oraz komendą run na src/example.png i src/logo.png i porównaj metryki w results.csv.

cel7
7.1. Utworzyć `gui/app.py` oraz widoki `home.py`, `embedding.py`, `attacks.py`, `extraction.py`. [wykonane]
 Przeczytaj 02_ARCHITECTURE.md §4 oraz agents/prompts/gui.md. Streamlit, jeden plik na zakładkę w gui/views/. Każdy widok: formularz, jedno wywołanie core.engine lub core.storage_mgr, podgląd obrazów i metryk. Zero logiki obliczeniowej w GUI. Wpisy gui.md są wymaganiami wyglądu i układu; pole [DO UZUPEŁNIENIA] rozstrzygnij wariantem najprostszym i zapisz decyzję w dzienniku. Parametry wtyczek i ataków są sterowane kontrolkami (suwaki, pola liczbowe) według gui.md §6, wewnątrz st.form: wartości trafiają do silnika wyłącznie po kliknięciu przycisku akcji, nigdy przy przesunięciu suwaka (gui.md §3). Poza gui/ zmień tylko to, czego wymaga gui.md: core/metrics.py (funkcja difference_map oraz stała METRIC_DECIMALS przeniesiona z cli/cli_app.py, który ją importuje), core/attack_mgr.py (stała PARAM_RANGES z zakresami z 01_PROJECT_ASSUMPTIONS.md §4.3, używana przez walidację ataków) i tests/test_metrics.py (testy difference_map); zachowanie CLI bez zmian. Jeśli gui.md §2 określa motyw albo GUI wymaga innych ustawień Streamlit, utwórz gui/.streamlit/config.toml (Streamlit wczytuje go z katalogu skryptu gui/app.py) i dopisz go do drzewa 05_PROJECT_STRUCTURE.md; bez takiej potrzeby pliku nie twórz. Weryfikacja: python -m streamlit run gui/app.py uruchamia się bez błędów, a potok wykonany w trzech zakładkach daje te same metryki co CLI; spełnione kryteria gui.md §10 dla tych widoków, w tym test AppTest: zmiana suwaka bez kliknięcia nie zmienia workspace/current/; pytest tests/ bez błędów; check_docs.py bez błędów.
7.2. Utworzyć widoki `lab.py` i `dashboard.py`. [wykonane]
 Przeczytaj 02_ARCHITECTURE.md §3 i §4 oraz agents/prompts/gui.md (§1, §3–§10). Lab: wybór obrazu, kolejki algorytmów i ataków, wywołanie run(), obrazy obok siebie i tabela metryk. Dashboard: wybór folderu, wywołanie benchmark() z paskiem postępu (on_progress), raport zbiorczy (średnia ± odchylenie, n) i wykres Plotly z results.csv bieżącej lub zapisanej sesji. Zero logiki obliczeniowej w GUI. Wygląd i układ według gui.md, z tymi samymi komponentami co widoki z 7.1. Parametry kolejki wtyczek i ataków w Lab oraz w formularzu benchmarku w Dashboard są sterowane kontrolkami wewnątrz st.form; run() i benchmark() wywoływane wyłącznie po kliknięciu przycisku akcji, nigdy przy przesunięciu suwaka (gui.md §3, §6). Ustawienia Streamlit dopisuj wyłącznie do gui/.streamlit/config.toml; jeśli plik nie powstał w 7.1, a jest niezbędny, utwórz go i dopisz do drzewa 05_PROJECT_STRUCTURE.md. Weryfikacja: python -m streamlit run gui/app.py bez błędów, spełnione kryteria gui.md §10 (w tym test AppTest dla Lab i Dashboard: zmiana suwaka bez kliknięcia nie zmienia workspace/current/), check_docs.py bez błędów.
7.3. Uzupełnić minimalistyczne `README.md` i wykonać przegląd końcowy. [wykonane]
 Zweryfikuj implementacje zgodnie z artykułami naukowymi z folderu D:\Karol\Studia\cyber7\Steganografia\SteganoProjekt\Literatura. Opisz instalację, uruchomienie CLI i GUI oraz przykład pełnego potoku. Uruchom pytest, test.py dla 5 wtyczek oraz benchmark na workspace/datasets/classic/ ze wszystkimi wtyczkami i 8 atakami. Sprawdź cele 1–6 i część GUI celu 7, wypisz ich status z dowodem (komenda i wynik). Nie dodawaj funkcji.
7.4. Sporządzić `docs/dokumentacja.md`.
 Przeczytaj 01_PROJECT_ASSUMPTIONS.md, 02_ARCHITECTURE.md, 03_TOOLS_AND_ENV.md §3, logs/dev_journal.md, docstringi modułów wtyczek (tylko docstring, nie cały kod) oraz manifest.json i results.csv sesji z workspace/saved/ wskazanych przez użytkownika. Napisz dokument z sekcjami: (1) cel i zakres; (2) architektura i przepływ danych; (3) protokół badawczy: obrazy, pomost YCbCr, ładunek, ataki, metryki, progi, sprawiedliwość porównania; (4) algorytmy: źródło, odwzorowanie równań na metody, odstępstwa od artykułu, skalibrowane parametry; (5) decyzje projektowe z uzasadnieniem z dziennika; (6) ograniczenia; (7) odtworzenie eksperymentu krok po kroku komendami CLI. Nie wymyślaj liczb ani uzasadnień: każda wartość ma odwołanie do pliku źródłowego (dziennik, docstring albo sesja i jej results.csv), a brak źródła oznacz jako [BRAK ŹRÓDŁA]. Nie zmieniaj innych plików. Weryfikacja: wypisz listę sekcji i liczbę oznaczeń [BRAK ŹRÓDŁA].

dodatki (wyłącznie na wyraźne polecenie użytkownika, po celu 7)
D1. Profil C i ładunek tekstowy.
 Przeczytaj aplikacja.md §2 D1 i plugin.md §4.1. Rozszerz core/payload_mgr.py oraz zadeklaruj Profile_C we wtyczkach o wystarczającej pojemności. Bez zmian w core/engine.py. Weryfikacja: test.py --profile C dla tych wtyczek.
D2. Scrambling ładunku.
 Przeczytaj aplikacja.md §2 D2. Dodaj do core/payload_mgr.py permutację PRNG seed=42 i jej odwrotność, flagę scramble w embed i extract (CLI i GUI) oraz pole scramble w manifest.json. Weryfikacja: test round-trip w tests/test_core.py.
D3. HiDDeN-64.
 Przeczytaj plugin.md §4.6 i aplikacja.md §2 D3. Utwórz plugins/deep_learning/hidden_plugin.py oraz minimalny training/train_hidden.py. Weryfikacja: test.py --profile A dla wtyczki z wytrenowanym checkpointem. Wyniki raportuj osobno od metod klasycznych.
D4. Trening adwersarialny.
 Przeczytaj aplikacja.md §2 D4. Zapytaj użytkownika o ścieżkę (model zastępczy albo optymalizacja bezgradientowa). Utwórz training/adversarial_env.py wołający wtyczki i core.metrics bezpośrednio w RAM. Bez zmian w core/.
