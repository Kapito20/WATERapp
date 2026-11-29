# Instrukcje Realizacji WATERapp

Jedyne źródło celów i zadań projektu.
## Wykonano

1. Spójna dokumentacja i struktura repozytorium (`1.1`–`1.3`).
2. Fundament: `base_plugin.py`, `image_mgr.py`, `payload_mgr.py`, testy (`2.1`–`2.4`).
3. Metryki i wtyczka LSB (`3.1`–`3.2`).
4. Wtyczki DCT, DWT, DWT-DCT, DWT-SVD (`4.1`–`4.4`).
5. Silnik, ataki i sesja (`5.1`–`5.4`).
6. CLI (`6.1`).
7. GUI (`7.1`–`7.3`).
8. GUI v2, sesje i pliki (`8.1`–`8.8c`; przegląd `8.9` pozostaje otwarty).
9. Poprawki krytyczne silnika i metryk, FPR, plany analizy (`9.1`–`9.4`).
10. Rozjazdy specyfikacji GUI, CLI i PDF, pierwsza regresja (`10.1`–`10.3`).
11. Zasady tworzenia pluginów i poprawki wtyczek (`11.1`–`11.2`).
12. Ergonomia i deduplikacja GUI (`12.1`–`12.5`).
13. Odporny algorytm DCT-STDM (`13.1`–`13.3`).
14. Ataki DL `dl_regen` i `dl_adv` (`14.1`–`14.8`, w tym dodatek D4).
15. Wizualizacje, raport PDF i presety analizy (`15.1`–`15.6`).
16. Wydania `WMBench` i `WATERapp_SDK` (`16.1`; przebudowa po `19.3`).
17. Dodatek D1 – podpis tekstowy SHA3 z głosowaniem większościowym (`17.1`–`17.5`).
19. Poprawki poaudytowe, benchmark na 100 obrazach, `README.md` i dokumentacja końcowa (`19.0a`–`19.3`).
20. Audyt końcowy (`20.1`–`20.2`); zamknięcie celu po `18.1`.

Poza numeracją wykonano dodatek D3 (HiDDeN).

## Numeracja

Numery odpowiadają kolejności realizacji (przenumerowanie 2026-11-28). `logs/dev_journal.md` i historia Git używają dawnych numerów.

| Dawny numer | Nowy numer | Zakres | Szczegóły |
|---|---|---|---|
| cele 1–9 | 1–9 | bez zmian | `instrukcje.md`, `audyt_poprawki.md` §9 |
| 13.1, 13.2, 13.3 (przebieg 1) | 10.1, 10.2, 10.3 | rozjazdy specyfikacji GUI/CLI/PDF | `poprawki_gui.md` §10 |
| cel 11 | 11 | bez zmian | `audyt_poprawki.md` §11 |
| 13.4–13.8 | 12.1–12.5 | ergonomia, deduplikacja, planer w `Lab` | `poprawki_gui.md` §12 |
| 12.1–12.3 | 13.1–13.3 | odporny algorytm DCT | `audyt_poprawki.md` §13 |
| 10.1, 10.2 | 14.1, 14.2 | ataki DL | `audyt_poprawki.md` §14 |
| D4.1–D4.5 | 14.3–14.7 | atak adwersarialny (dodatek D4) | `audyt_poprawki.md` §14 |
| 10.3 | 14.8 | weryfikacja zbiorcza ataków DL | `audyt_poprawki.md` §14 |
| G.1–G.6 | 15.1–15.6 | wizualizacje, PDF, presety | `poprawki_gui.md` §15 |
| E.4 | 16.1 | wydania aplikacji | `audyt_poprawki.md` §16 |
| D1.1–D1.5 | 17.1–17.5 | podpis tekstowy (dodatek D1) | `audyt_poprawki.md` §17 |
| 13.3 (przebieg 2) | 18.1 | końcowa regresja GUI ↔ CLI | `poprawki_gui.md` §18 |
| – (audyt 2026-11-29) | 19.0a, 19.0b, 19.0c | poprawki poaudytowe protokołu | `audyt_poprawki.md` §19.0 |
| E.3, E.1, E.2 | 19.1, 19.2, 19.3 | benchmark, `README.md`, dokumentacja | `audyt_poprawki.md` §19 |
| 14.1, 14.2 | 20.1, 20.2 | audyt końcowy | `audyt_poprawki.md` §20 |

Do wykonania: `18.1` (część `signature` przebiegu 2; po niej zamknięcie celów 18 i 20) oraz `8.9` (przegląd celu 8, otwarty). Wykonano w kolejności: `17.1 → 17.2 → 17.3 → 17.4 → 17.5 → 19.0a → 19.0b → 19.0c → 19.1 → 19.2 → 19.3 → przebudowa wydań (16.1) → 20.1 → 20.2`.

**Reguły pracy:**
1. Wykonywane jest jedno zadanie na raz, w kolejności numerów. Po weryfikacji agent zatrzymuje się i czeka na potwierdzenie.
2. Zadanie spoza tej listy nie jest wykonywane: agent odmawia i pyta użytkownika, czy dopisać je do listy.
3. Agent tworzy i zmienia wyłącznie pliki wymienione w zadaniu. Plik spoza `05_PROJECT_STRUCTURE.md` nie powstaje.
4. Po zadaniu agent oznacza je `[wykonane]` i dopisuje wpis do `logs/dev_journal.md`, także dla każdej decyzji nierozstrzygniętej przez specyfikację (format: `CLAUDE.md` §4).
5. Ścieżki dokumentów w promptach są względne wobec `agents/project_rules/`. Sekcje `plik.md §n` czytaj przez `agents/tool/doc_section.py`, wtyczki weryfikuj zbiorczo przez `agents/tool/check_plugins.py`, a po zmianie dokumentacji uruchom `agents/tool/check_docs.py` (`CLAUDE.md` §2).
6. `test.py` jest narzędziem deweloperskim; wyniki pracy pochodzą wyłącznie z silnika (`results.csv`).
7. Szczegółowe etapy celów 9, 11, 13, 14, 16, 17, 19 i 20 opisuje `agents/prompts/audyt_poprawki.md`, a celów GUI (7, 8, 10, 12, 15, 18) – `agents/prompts/poprawki_gui.md`. Wykonanie zadań oznacza się `[wykonane]` **w obu plikach**: w `audyt_poprawki.md` (każdy krótki etap) oraz w `instrukcje.md` (odpowiadający punkt główny / podpunkt D1 / D4 / E).

## Cele (wymierne)

1. **Spójność:** zero odwołań do FastAPI, `api/`, `status.json`, `temp/`, `evidence/` w repozytorium; drzewo katalogów równe `05_PROJECT_STRUCTURE.md`; `test.py` wykonuje wszystkie kontrole z `plugin.md` §5, a kod wyjścia 0 z `--psnr-range 39 41` jest pełnym dowodem progów celu 4.
2. **Fundament:** `pytest tests/test_core.py` zielony; obraz zawsze `512x512`; round-trip RGB→YCbCr→RGB z błędem ≤ 1 poziom; ładunek A = 1024, B = 4096 bitów; ładunek `random` deterministyczny dla tej samej nazwy obrazu i ziarna.
3. **Metryki i LSB:** `pytest tests/test_metrics.py` zielony (w tym NCC dla mianownika 0); `python test.py --plugin plugins/classic/lsb_plugin.py` kończy się kodem 0 dla profili A i B przy BER = 0.
4. **Wtyczki DCT, DWT, DWT-DCT, DWT-SVD:** `python test.py --plugin <wtyczka> --psnr-range 39 41` kończy się kodem 0 dla każdej, czyli przy domyślnych `params` na `src/example.png`: PSNR 40 ± 1 dB, SSIM ≥ 0.95, BER ≤ 0.01 (profil A).
5. **Silnik:** etapy `embed`, `attack`, `extract`, `evaluate` wywoływalne osobno i przetwarzające cały katalog poprzedniego etapu; dokładnie 8 deterministycznych ataków; sesja w `workspace/current/` z `0_cover/` i `manifest.json`; zapis i czyszczenie sesji; `results.csv` o 16 stałych kolumnach z wierszem `none` dla każdej kombinacji.
6. **CLI:** komendy `plugins`, `embed`, `attack`, `extract`, `run`, `benchmark`, `report`, `session status|save|clear|list`; potok w trzech osobnych komendach daje te same metryki co `run`.
7. **GUI:** interfejs Streamlit równoważny CLI, bez logiki poza wywołaniami `core` (`poprawki_gui.md` §7).
8. **GUI v2, sesje i pliki:** 7 zakładek, sloty sesji, pliki z Eksploratora Windows i raport PDF, wymagania W1–W24 (`poprawki_gui.md` §8).
9. **Realizacja poprawek:** usunięte krytyczne defekty rdzenia, rozwiązany paradoks logiczny `passed`, zrewidowana metryka NCC, dodana opcjonalna metryka i plan analizy **FPR** oraz opracowane typowe plany analizy benchmarkowej ze statystyką bez zniekształcenia ważenia (`audyt_poprawki.md` §9).
10. **Rozjazdy specyfikacji GUI, CLI i PDF:** usunięte rozjazdy i duplikacje, poprawiony raport PDF, pierwsza weryfikacja regresyjna (`poprawki_gui.md` §10).
11. **Dopracowanie zasad tworzenia pluginów:** zaktualizowany kontrakt dynamicznej pojemności, utwardzony skan AST w `test_plugin.py`, dopracowana dokumentacja wdrożeniowa `plugin.md` oraz poprawki istniejących wtyczek klasycznych (`audyt_poprawki.md` §11).
12. **Ergonomia i deduplikacja GUI:** symetria paneli i przycisków, planer badania w `Lab`, `Analiza` jako podgląd sesji (`poprawki_gui.md` §12).
13. **Nowy odporny algorytm DCT (lub lepiej dopasowana metoda z literatury):** klasyczny odporny algorytm średniopasmowy DCT (lub lepiej dopasowana do projektu metoda niewidocznego znakowania z literatury) opracowany przez zewnętrznego inżyniera na podstawie `plugin.md`, zweryfikowany i włączony do zestawu porównawczego (`audyt_poprawki.md` §13).
14. **Ataki DL (adwersarialny i regeneracyjny):** opracowany i zintegrowany z `core/attack_mgr.py` jeden atak regeneracyjny DL (`dl_regen`, Regen-VAE wg WAVES) oraz jeden atak adwersarialny DL (`dl_adv`) zrealizowany w podpunktach D4 (`14.3`–`14.7`); oba niezależne od wtyczki, wykonywane na GPU, jeśli dostępne (inaczej na CPU) i raportowane jako osobna rodzina ataków (`audyt_poprawki.md` §14).
15. **Wizualizacje, PDF i presety:** kontrakty planów analizy, wiarygodne wykresy w `Analiza` i PDF, presety analizy (`poprawki_gui.md` §15).
16. **Wydania aplikacji:** `WMBench` i `WATERapp_SDK` budowane skryptem `deployment.py` (`audyt_poprawki.md` §16).
17. **Dodatek D1 – podpis tekstowy SHA3** z redundancją i głosowaniem większościowym, zlecony przez użytkownika 2026-11-28 (`audyt_poprawki.md` §17).
18. **Końcowa regresja GUI ↔ CLI:** drugi przebieg weryfikacji z atakami DL, nową wtyczką i trybem `signature` (`poprawki_gui.md` §18).
19. **Finalizacja, dokumentacja i benchmark 100 obrazów:** przeprowadzony i zapisany pełny benchmark statystyczny na 100 obrazach dla każdego z dostępnych trybów analizy (`19.1`), aktualny `README.md` (`19.2`) i kompletna dokumentacja końcowa `docs/dokumentacja.md` ze źródłami dla każdej liczby (`19.3`). Szczegóły: `audyt_poprawki.md` §19.
20. **Audyt końcowy:** pełna weryfikacja automatyczna, czystość repozytorium i środowiska oraz potwierdzenie zgodności wszystkich wymagań celu pracy przed oddaniem promotorowi (`audyt_poprawki.md` §20).

**Dodatki** (nazwy specyfikacji z `aplikacja.md` §2): D1 podpis tekstowy SHA3 – cel 17; D2 scrambling – wyłącznie na wyraźne polecenie użytkownika; D3 HiDDeN – zrealizowany; D4 opracowanie ataku adwersarialnego – etapy `14.3`–`14.7`.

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
cel7 (GUI – szczegóły: `poprawki_gui.md` §7)
7. Zakładki GUI i `README.md` (`7.1`–`7.3`). [wykonane]

cel8 (GUI v2 – szczegóły: `poprawki_gui.md` §8)
8. GUI v2, sesje, pliki z Eksploratora Windows, raport PDF (`8.1`–`8.8c` [wykonane]; otwarty przegląd `8.9`).

cel9 (realizacja poprawek krytycznych, FPR i plany analizy – szczegóły: `audyt_poprawki.md` §9)
9. Realizacja poprawek silnika, metryk (w tym FPR i rozwiązanie paradoksu `passed`) oraz planów analizy benchmarkowej. [wykonane]
 Przeczytaj `audyt_poprawki.md` §9 i realizuj po kolei etapy `9.1`–`9.4`: (9.1) krytyczne poprawki rdzenia silnika i walidacji wejścia; (9.2) rozwiązanie paradoksu logicznego `passed`, rewizja metryki NCC i ujednolicenie `test.py`; (9.3) dodanie opcjonalnej metryki i planu analizy FPR na obrazach nieznakowanych; (9.4) opracowanie typowych planów analizy benchmarkowej oraz poprawka ważenia i statystyki (95% CI). Każdy ukończony etap oznacz `[wykonane]` w `audyt_poprawki.md`, a po zamknięciu wszystkich czterech – również tutaj.

cel10 (rozjazdy specyfikacji – szczegóły: `poprawki_gui.md` §10)
10. Usunięcie rozjazdów i duplikacji GUI/CLI, poprawki PDF i pierwsza regresja (`10.1`–`10.3`). [wykonane]

cel11 (dopracowanie zasad tworzenia pluginów – szczegóły: `audyt_poprawki.md` §11)
11. Dopracowanie zasad tworzenia pluginów, bramki weryfikacji i istniejących wtyczek. [wykonane]
 Przeczytaj `audyt_poprawki.md` §11, `plugin.md` i `projekt.md`. Realizuj po kolei: (11.1) kontrakt dynamicznej pojemności `effective_capacity_bits()`, utwardzenie skanu AST w `test_plugin.py` oraz przegląd samowystarczalności `plugin.md` i `plugins/plugin_template.py` dla zewnętrznego inżyniera; (11.2) poprawki merytoryczne istniejących wtyczek (`dwt_plugin.py`, `dwt_svd_plugin.py`, `dwt_dct_plugin.py`). Wykonanie oznacz `[wykonane]` w `audyt_poprawki.md` i w `instrukcje.md`.

cel12 (ergonomia i deduplikacja GUI – szczegóły: `poprawki_gui.md` §12)
12. Ergonomia, deduplikacja, planer w `Lab` i filtr macierzy etapów (`12.1`–`12.5`). [wykonane]

cel13 (nowy odporny algorytm DCT lub metoda z literatury – szczegóły: `audyt_poprawki.md` §13)
13. Opracowanie i włączenie odpornego algorytmu średniopasmowego DCT lub lepiej dopasowanej metody niewidocznego znakowania z literatury. [wykonane]
 Przeczytaj `audyt_poprawki.md` §13 oraz `plugin.md` §4.2 i §7. Algorytm zaimplementował inny inżynier wyłącznie na podstawie `plugin.md`, `projekt.md` i `plugins/plugin_template.py`; dostarczony plik to `workspace/plugins/dct_stdm_plugin.py` (DCT-STDM, Chen i Wornell 2001). Realizuj po kolei: (13.1) wybór publikacji i przekazanie pakietu handoff [wykonane]; (13.2) odbiór i pełną weryfikację `workspace/plugins/dct_stdm_plugin.py` przez `test_plugin.py`, `test.py --psnr-range 39 41` i przegląd kodu [wykonane]; (13.3) włączenie wtyczki z `workspace/plugins/` (bez przenoszenia) do zestawu porównawczego i weryfikację w potoku silnika [wykonane]; `dct_plugin.py` – kruchy punkt odniesienia RDH o nazwie `DCT-RDH` (decyzja użytkownika 2026-11-26). Wykonanie oznacz `[wykonane]` w `audyt_poprawki.md` i w `instrukcje.md`.

cel14 (ataki oparte na uczeniu głębokim – szczegóły: `audyt_poprawki.md` §14)
14. Opracowanie ataków klasy DL: jednego ataku regeneracyjnego oraz ataku adwersarialnego (D4). [wykonane]
 Przeczytaj `audyt_poprawki.md` §14 oraz `01_PROJECT_ASSUMPTIONS.md` §4.3. Realizuj po kolei: (14.1) atak regeneracyjny `dl_regen` (Regen-VAE wg taksonomii WAVES: kodek `bmshj2018-factorized` przepisany w PyTorch, parametr `quality`, inferencja na GPU, jeśli dostępne (inaczej na CPU)) z leniwą integracją i podziałem rodzin ataków w `core/attack_mgr.py`; (14.2) osobne agregaty rodzin ataków klasycznych i DL w raportach; etapy `14.3`–`14.7` niżej (atak adwersarialny `dl_adv`, dodatek D4); (14.8) zbiorczą weryfikację obu ataków DL w potoku CLI i GUI na metodach klasycznych, DCT-STDM i `HiDDeN`. Wykonanie oznacz `[wykonane]` w `audyt_poprawki.md` i w `instrukcje.md`.
D4. Opracowanie ataku adwersarialnego (szczegóły: `audyt_poprawki.md` §14 oraz `aplikacja.md` §D4). [wykonane]
 1) `14.3` – Zatwierdzenie ścieżki optymalizacji (rekomendowane różniczkowalne odpowiedniki ekstraktorów), składu wyroczni, kluczy treningowych, architektury generatora, funkcji straty oraz rozłącznego podziału zbioru danych trening vs test (`audyt_poprawki.md` §14 – etap `14.3`). [wykonane]
 2) `14.4` – Różniczkowalne odpowiedniki ekstraktorów wtyczek wyroczni z testem zgodności bitów ≥ 99% względem `plugin.extract()` (`audyt_poprawki.md` §14 – etap `14.4`). [wykonane]
 3) `14.5` – Implementacja środowiska treningowego `training/adversarial_env.py` w RAM z ewaluacją prawdziwymi wtyczkami (`audyt_poprawki.md` §14 – etap `14.5`). [wykonane]
 4) `14.6` – Trening, kalibracja wag straty i budżetu perturbacji na zbiorze rozłącznym ze zbiorem testowym `19.1`, ocena przewagi nad szumem o równym PSNR i transferu oraz zapis wag z SHA-256 (`audyt_poprawki.md` §14 – etap `14.6`). [wykonane]
 5) `14.7` – Integracja wyuczonego modelu jako ataku `dl_adv` w `core/attack_mgr.py` z leniwym importem `torch`, inferencją na GPU, jeśli dostępne (inaczej na CPU) w `torch.no_grad()` i testami (`audyt_poprawki.md` §14 – etap `14.7`). [wykonane]
 Wykonanie każdego podpunktu oznacz `[wykonane]` w `audyt_poprawki.md` oraz w `instrukcje.md`.

cel15 (wizualizacje, PDF i presety – szczegóły: `poprawki_gui.md` §15)
15. Kontrakty planów, 3-kolumnowy `Lab`, wykresy, PDF i presety (`15.1`–`15.6`). [wykonane]

15.7. Czytelność `Analiza`: jasne tło wykresów, leniwe expandery, fragmenty, `segmented_control`, `alt=`, braki w mapach ciepła i etykiety linii referencyjnych (`poprawki_gui.md` §15). [wykonane]
15.8. Układ i symetria kafelków (przyciski przypięte do dołu), kreator `Atak` 1:2 i stronicowanie siatek z obrazami `Lab` i `Atak` (`poprawki_gui.md` §15). [wykonane]
15.9. Filtry siatek jak w `Lab` (`Osadzanie`, `Atak`, `Ekstrakcja`), nazwa algorytmu w tytule gałęzi i okno „Styl” z wielkością czcionki (`poprawki_gui.md` §15). [wykonane]
15.10. Pasek stron pod siatką, „Wszystkie” w wyborze obrazu i limit wielkości obrazów w oknie „Styl” (`poprawki_gui.md` §15). [wykonane]
15.11. Znaki odzyskane w `Analiza`: jeden wiersz na algorytm, kolumna na atak, wspólny suwak (`poprawki_gui.md` §15; przed `18.1`).

cel16 (wydania aplikacji – szczegóły: `audyt_poprawki.md` §16)
16.1. Wydania aplikacji `WMBench` i `WATERapp_SDK` (`deployment.py`). [wykonane]
 Zlecone przez użytkownika 2026-11-28. Opisy w plikach `.py` bez odwołań do dokumentacji projektowej i planu; `deployment.py` buduje w katalogu nadrzędnym wersję czystą `WMBench` (silnik, GUI, CLI, wtyczki, `workspace/` z datasetami, presetami analizy i niezapisanymi sesjami `current/`, `previous/`) i minimalny zestaw `WATERapp_SDK` (kontrakt, szablon, wtyczki wzorcowe, `test.py`, `test_plugin.py`) z kontrolą śladów pracy. Po `19.2`–`19.3` przebuduj wydania (`python deployment.py --force`; przebudowa po `19.3`: [wykonane] 2026-11-29). Szczegóły i weryfikacja: `audyt_poprawki.md` §16. Oznacz `[wykonane]` w obu plikach.

cel17 (dodatek D1 – wykonać po celu 14, przed `18.1`; szczegóły: `audyt_poprawki.md` §17 oraz `aplikacja.md` §D1)
17. Dodatek D1 – ładunek tekstowy: podpis SHA3 z redundancją i głosowaniem większościowym (szczegóły: `audyt_poprawki.md` §17 oraz `aplikacja.md` §D1). [wykonane]
 Tryb ładunku `signature`: SHA3-256 tekstu po normalizacji NFC obcięty do `L` bitów, powtórzony na nośniku profilu A lub B i dekodowany głosowaniem większościowym; wtyczki i 18 kolumn `results.csv` bez zmian. Przed `17.1` zatwierdzenie otwartych decyzji projektu (domyślne `L`, podpis bez klucza, rezygnacja z dawnego Profilu C).
 1) Rdzeń podpisu: skrót SHA3, kod powtórzeniowy, głosowanie większościowe i miary weryfikacji (`audyt_poprawki.md` §17 – etap `17.1`). [wykonane]
 2) Tryb `signature` w silniku, zapis `signature_results.csv` i opcje CLI (`audyt_poprawki.md` §17 – etap `17.2`). [wykonane]
 3) Profil analizy podpisu w `core/report_mgr.py` i raporcie PDF bez obrazów znaku (`audyt_poprawki.md` §17 – etap `17.3`). [wykonane]
 4) GUI: tryb „Podpis tekstowy (SHA3)” i widok „Weryfikacja podpisu” (`audyt_poprawki.md` §17 – etap `17.4`). [wykonane]
 5) Przebieg kontrolny, porównanie z teorią i zamknięcie dodatku (`audyt_poprawki.md` §17 – etap `17.5`). [wykonane]
 Wykonanie każdego podpunktu oznacz `[wykonane]` w `audyt_poprawki.md` oraz w `instrukcje.md`.

cel18 (końcowa regresja – wykonać po celu 17; szczegóły: `poprawki_gui.md` §18)
18.1. Drugi przebieg weryfikacji regresyjnej i równoważności GUI ↔ CLI.

cel19 (finalizacja, dokumentacja i pełny benchmark na 100 obrazach – kolejność: `19.0a → 19.0b → 19.0c → 19.1 → 19.2 → 19.3`, przebudowa wydań `16.1`, następnie cel 20; szczegóły: `audyt_poprawki.md` §19)
19.0. Poprawki poaudytowe protokołu (audyt backendu 2026-11-29; zmieniają liczby benchmarku, więc poprzedzają `19.1`). [wykonane]
 a) Scalanie luminancji addytywne z korektą gamy: `RGB + δY` (odwrotna macierz BT.601) z rzutowaniem pikseli poza gamą (`audyt_poprawki.md` §19.0 – etap `19.0a`). [wykonane]
 b) Spójny próg `NCC_MIN = 1 − 2·BER_MAX_ATTACKED = 0,70` (Kundur i Hatzinakos 1998) i opis różnicy SSIM względem Wanga i in. 2004 (`audyt_poprawki.md` §19.0 – etap `19.0b`). [wykonane]
 c) Górna granica Wilsona dla empirycznego FPR i notka o regule trzech (`audyt_poprawki.md` §19.0 – etap `19.0c`). [wykonane]
 Wykonanie każdego podpunktu oznacz `[wykonane]` w `audyt_poprawki.md` oraz w `instrukcje.md`.
19.1. Przeprowadzenie i zapis pełnego benchmarku statystycznego na 100 obrazach.
 Zaplanuj, przeprowadź i zapisz w `workspace/saved/` (format 18 kolumn + raporty PDF) benchmark w wersji pośredniej (decyzja użytkownika 2026-11-29, ok. 12 GB) na deterministycznym zbiorze 100 obrazów (rozłącznym z treningiem D4): porównanie 7 algorytmów (z HiDDeN) i Profilu B, wpływ parametru ataku, kompromis parametru siły algorytmu, analiza FPR (`random`) i fałszywa weryfikacja podpisu SHA3 oraz sesja pokazowa na 5 obrazach `classic`; ładunek logo w sesjach ze znakiem. Szczegóły i weryfikacja: `audyt_poprawki.md` §19.1. Oznacz `[wykonane]` w obu plikach. [wykonane]
19.2. Aktualizacja `README.md`.
 Zaktualizuj `README.md` po zakończeniu celów 9–18 (7 zakładek GUI, pełna lista komend CLI, schemat `results.csv` i `fpr_results.csv`, ataki klasyczne i DL, wtyczki użytkownika, pobranie wag i odtworzenie benchmarku `19.1`). Szczegóły i weryfikacja: `audyt_poprawki.md` §19.2. Oznacz `[wykonane]` w obu plikach. [wykonane]
19.3. Sporządzenie dokumentacji końcowej (`docs/dokumentacja.md`).
 Wykonać po `19.1`. Opracuj kompletny opis pracy (cel, architektura, protokół badawczy, algorytmy z nową wtyczką z celu 13, decyzje i poprawki poaudytowe z dziennika, ograniczenia w tym wykluczenie `Visible/`, instrukcja odtworzenia, wyniki 100-obrazowych sesji `19.1` z osobnym raportowaniem HiDDeN, ataków DL i FPR; każda liczba ze źródłem). Szczegóły i weryfikacja: `audyt_poprawki.md` §19.3. Oznacz `[wykonane]` w obu plikach. [wykonane]

cel20 (audyt końcowy – wykonać po celach 9–19; szczegóły: `audyt_poprawki.md` §20)
20. Audyt końcowy przed oddaniem pracy promotorowi (`20.1`–`20.2` wykonane; cel zamykany po `18.1`).
 Przeczytaj `audyt_poprawki.md` §20. Realizuj po kolei: (20.1) pełną weryfikację automatyczną (`pytest`, `check_plugins.py --calibration`, `check_docs.py`, `pre-commit`), kontrolę `.venv`/`requirements.txt`, czystość `agents/scratchpad/` i Git oraz przygotowanie eksportu `logs/dev_journal.md` [wykonane]; (20.2) końcowy przegląd zgodności z 5 wymaganiami celu pracy, kontrolę raportów PDF z `19.1` i zamknięcie statusów w obu plikach planistycznych [wykonane]. Wykonanie oznacz `[wykonane]` w `audyt_poprawki.md` i w `instrukcje.md`.

dodatki opcjonalne i poza numeracją (D2 wyłącznie na wyraźne polecenie użytkownika; D3 wykonany)
D2. Scrambling ładunku.
 Przeczytaj aplikacja.md §2 D2. Dodaj do core/payload_mgr.py permutację PRNG seed=42 i jej odwrotność, flagę scramble w embed i extract (CLI i GUI) oraz pole scramble w manifest.json. Weryfikacja: test round-trip w tests/test_core.py.
D3. HiDDeN. [wykonane]
 Przeczytaj plugin.md §4.6 i aplikacja.md §2 D3. Utwórz plugins/deep_learning/hidden_plugin.py (domyślne wagi Meta hidden_replicate.pth, wariant własny hidden64.pt) oraz minimalny training/train_hidden.py. Weryfikacja: test.py --profile A dla wtyczki z oboma checkpointami. Wyniki raportuj osobno od metod klasycznych.
