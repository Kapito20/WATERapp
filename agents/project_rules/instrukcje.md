# Instrukcje Realizacji WATERapp

Jedyne źródło celów i zadań projektu.

**Reguły pracy:**
1. Wykonywane jest jedno zadanie na raz, w kolejności numerów. Po weryfikacji agent zatrzymuje się i czeka na potwierdzenie.
2. Zadanie spoza tej listy nie jest wykonywane: agent odmawia i pyta użytkownika, czy dopisać je do listy.
3. Agent tworzy i zmienia wyłącznie pliki wymienione w zadaniu. Plik spoza `05_PROJECT_STRUCTURE.md` nie powstaje.
4. Po zadaniu agent oznacza je `[wykonane]` i dopisuje wpis do `logs/dev_journal.md`.
5. Ścieżki dokumentów w promptach są względne wobec `agents/project_rules/`.

## Cele (wymierne)

1. **Spójność:** zero odwołań do FastAPI, `api/`, `status.json`, `temp/`, `evidence/` w repozytorium; drzewo katalogów równe `05_PROJECT_STRUCTURE.md`.
2. **Fundament:** `pytest tests/test_core.py` zielony; obraz zawsze `512x512`; round-trip RGB→YCbCr→RGB z błędem ≤ 1 poziom; ładunek A = 1024, B = 4096 bitów.
3. **Metryki i LSB:** `pytest tests/test_metrics.py` zielony; `python test.py --plugin plugins/classic/lsb_plugin.py` kończy się kodem 0 dla profili A i B przy BER = 0.
4. **Wtyczki DCT, DWT, DWT-DCT:** `test.py` kończy się kodem 0 dla każdej; bez ataku PSNR ≥ 38 dB, SSIM ≥ 0.95, BER ≤ 0.01 (profil A).
5. **Silnik:** etapy `embed`, `attack`, `extract`, `evaluate` wywoływalne osobno; dokładnie 8 ataków; sesja w `workspace/current/` z `manifest.json`; zapis i czyszczenie sesji; `results.csv` o 13 stałych kolumnach.
6. **CLI:** komendy `plugins`, `embed`, `attack`, `extract`, `run`, `benchmark`, `report`, `session status|save|clear|list`; potok w trzech osobnych komendach daje te same metryki co `run`.
7. **GUI:** 6 zakładek (Home, Embedding, Attacks, Extraction, Lab, Dashboard); każda wykonuje to samo co jej komenda CLI; GUI nie zawiera logiki poza wywołaniami `core`.

**Dodatki** (poza celami, wyłącznie na wyraźne polecenie): D1 Profil C i tekst, D2 scrambling, D3 HiDDeN-64, D4 trening adwersarialny. Specyfikacja: `aplikacja.md` §2.

## Zadania

cel1
1.1. Ujednolicić dokumentację. [wykonane]
 —
1.2. Dostosować repozytorium do `05_PROJECT_STRUCTURE.md`.
 Przeczytaj 05_PROJECT_STRUCTURE.md. Usuń api/ i tests/test_api.py. W workspace/ zastąp temp/, evidence/, results/ katalogami current/ i saved/ z plikiem .gitkeep i popraw wpisy w .gitignore. Z requirements.txt usuń fastapi, uvicorn, pydantic, python-multipart, requests, httpx oraz popraw komentarze. Nie twórz żadnego kodu. Weryfikacja: wyszukiwanie "fastapi|status.json|evidence|workspace/temp" w repozytorium zwraca trafienia wyłącznie w logs/ i instrukcje.md.

cel2
2.1. Utworzyć `plugins/base_plugin.py`.
 Przeczytaj plugin.md §1 i projekt.md. Utwórz klasę abstrakcyjną BasePlugin z metodami embed() i extract() dokładnie według kontraktu. Zmieniaj tylko ten plik.
2.2. Utworzyć `core/image_mgr.py`.
 Przeczytaj 01_PROJECT_ASSUMPTIONS.md §2. Zaimplementuj wczytanie obrazu, wymuszenie 512x512, rozdzielenie i scalenie kanału Y, zapis PNG. Zmieniaj tylko ten plik.
2.3. Utworzyć `core/payload_mgr.py`.
 Przeczytaj 01_PROJECT_ASSUMPTIONS.md §3. Zaimplementuj konwersję logo na bity i bitów na logo dla profili A i B, binaryzacja Otsu. Bez Profilu C, bez tekstu, bez scramblingu. Zmieniaj tylko ten plik.
2.4. Napisać `tests/test_core.py`.
 Napisz testy: rozmiar 512x512 dla wejścia szarego i RGB, round-trip YCbCr z błędem ≤ 1 poziom, długości ładunku 1024 i 4096, round-trip logo↔bity. Uruchom pytest tests/test_core.py i pokaż wynik.

cel3
3.1. Utworzyć `core/metrics.py` i `tests/test_metrics.py`.
 Przeczytaj 03_TOOLS_AND_ENV.md §3. Zaimplementuj PSNR i SSIM (scikit-image), BER, NCC oraz funkcję oceny progów. Testy na przypadkach o znanym wyniku: identyczne obrazy, odwrócone bity, losowe bity. Uruchom pytest tests/test_metrics.py i pokaż wynik.
3.2. Utworzyć `plugins/classic/lsb_plugin.py`.
 Przeczytaj plugin.md i projekt.md. Zaimplementuj LSB według szablonu z projekt.md §4. Weryfikacja: python test.py --plugin plugins/classic/lsb_plugin.py dla --profile A oraz --profile B, kod wyjścia 0.

cel4
4.1. Utworzyć `plugins/classic/dct_plugin.py`.
 Przeczytaj plugin.md §2, §3, §4.2 i projekt.md. Zaimplementuj algorytm ze wskazanego przez użytkownika artykułu, z sekcją "Odstępstwa od artykułu" w docstringu. Weryfikacja: test.py kod 0 oraz progi z celu 4.
4.2. Utworzyć `plugins/classic/dwt_plugin.py`.
 Przeczytaj plugin.md §2, §3, §4.3 i projekt.md. Punkt wyjścia: example/DWT.py i example/DWT.md. Weryfikacja: test.py kod 0 oraz progi z celu 4.
4.3. Utworzyć `plugins/classic/dwt_dct_plugin.py`.
 Przeczytaj plugin.md §2, §3, §4.4 i projekt.md. Zaimplementuj hybrydę według wskazanego przez użytkownika artykułu. Weryfikacja: test.py kod 0 oraz progi z celu 4.

cel5
5.1. Utworzyć `core/attack_mgr.py`.
 Przeczytaj 01_PROJECT_ASSUMPTIONS.md §4.3. Zaimplementuj dokładnie 8 ataków z tabeli jako funkcje ndarray → ndarray działające w RAM, rejestr nazwa → funkcja z parametrami domyślnymi oraz kaskadę jako listę. Żadnych innych ataków. Zmieniaj tylko ten plik.
5.2. Utworzyć `core/storage_mgr.py`.
 Przeczytaj 02_ARCHITECTURE.md §3. Zaimplementuj zwykłe funkcje: czyszczenie current/, zapis i odczyt manifest.json, zapis obrazów etapów według konwencji nazw, dopisanie wiersza results.csv (13 kolumn), zapis, lista i usuwanie zapisanych sesji, wpis do app_errors.jsonl. Bez klas abstrakcyjnych. Zmieniaj tylko ten plik.
5.3. Utworzyć `core/engine.py`.
 Przeczytaj 02_ARCHITECTURE.md §2 i §3 oraz plugin.md §1. Zaimplementuj wykrywanie wtyczek oraz funkcje embed(), attack(), extract(), evaluate(), run() i benchmark() zgodnie z regułami sesji. run() i benchmark() składają się wyłącznie z wywołań czterech etapów. Błędy wtyczek zapisuj do app_errors.jsonl, benchmark() kontynuuje. Zmieniaj tylko ten plik.
5.4. Dopisać test integracyjny silnika w `tests/test_core.py`.
 Dopisz test: embed(), attack(jpeg), extract() jako trzy osobne wywołania dają te same metryki co run() dla tego samego obrazu, wtyczki LSB i ataku. Dopisz test reguł sesji: nowy embed() czyści current/, zapis sesji tworzy saved/<nazwa>/. Uruchom pytest i pokaż wynik.

cel6
6.1. Utworzyć `cli/cli_app.py`.
 Przeczytaj 02_ARCHITECTURE.md §4. Zaimplementuj w Typer dokładnie komendy z celu 6 jako cienkie wywołania core.engine i core.storage_mgr, wyniki w tabelach Rich. Zero logiki obliczeniowej w CLI. Weryfikacja: wykonaj potok trzema komendami (embed, attack, extract) oraz komendą run na src/example.png i src/logo.png i porównaj metryki w results.csv.

cel7
7.1. Utworzyć `gui/app.py` oraz widoki `home.py`, `embedding.py`, `attacks.py`, `extraction.py`.
 Przeczytaj 02_ARCHITECTURE.md §4. Streamlit, jeden plik na zakładkę w gui/views/. Każdy widok: formularz, jedno wywołanie core.engine lub core.storage_mgr, podgląd obrazów i metryk. Zero logiki obliczeniowej w GUI. Weryfikacja: streamlit run gui/app.py uruchamia się bez błędów, a potok wykonany w trzech zakładkach daje te same metryki co CLI.
7.2. Utworzyć widoki `lab.py` i `dashboard.py`.
 Przeczytaj 02_ARCHITECTURE.md §4. Lab: wybór obrazu, kolejki algorytmów i ataków, wywołanie run(), obrazy obok siebie i tabela metryk. Dashboard: wybór folderu, wywołanie benchmark() z paskiem postępu, tabela średniej i odchylenia standardowego oraz wykres Plotly z results.csv bieżącej lub zapisanej sesji. Zero logiki obliczeniowej w GUI.
7.3. Uzupełnić `README.md` i wykonać przegląd końcowy.
 Opisz instalację, uruchomienie CLI i GUI oraz przykład pełnego potoku. Uruchom pytest oraz test.py dla 4 wtyczek. Sprawdź każdy cel 1–7 i wypisz jego status z dowodem (komenda i wynik). Nie dodawaj funkcji.

dodatki (wyłącznie na wyraźne polecenie użytkownika, po celu 7)
D1. Profil C i ładunek tekstowy.
 Przeczytaj aplikacja.md §2 D1 i plugin.md §4.1. Rozszerz core/payload_mgr.py oraz zadeklaruj Profile_C we wtyczkach o wystarczającej pojemności. Bez zmian w core/engine.py. Weryfikacja: test.py --profile C dla tych wtyczek.
D2. Scrambling ładunku.
 Przeczytaj aplikacja.md §2 D2. Dodaj do core/payload_mgr.py permutację PRNG seed=42 i jej odwrotność, flagę scramble w embed i extract (CLI i GUI) oraz pole scramble w manifest.json. Weryfikacja: test round-trip w tests/test_core.py.
D3. HiDDeN-64.
 Przeczytaj plugin.md §4.6 i aplikacja.md §2 D3. Utwórz plugins/deep_learning/hidden_plugin.py oraz minimalny training/train_hidden.py. Weryfikacja: test.py --profile A dla wtyczki z wytrenowanym checkpointem.
D4. Trening adwersarialny.
 Przeczytaj aplikacja.md §2 D4. Zapytaj użytkownika o ścieżkę (model zastępczy albo optymalizacja bezgradientowa). Utwórz training/adversarial_env.py wołający wtyczki i core.metrics bezpośrednio w RAM. Bez zmian w core/.
