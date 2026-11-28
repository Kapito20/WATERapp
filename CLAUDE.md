# WATERapp (WMBench-ET): Konstytucja Projektu dla Agenta (Claude Code)

## 1. Architektura i Twarde Ograniczenia (Zero Scope Creep)
* **Środowisko:** Python 3.12 (`.venv`, bez Dockera), zależności wyłącznie z `requirements.txt`.
* **Katalog roboczy:** CWD terminala to główny katalog repozytorium (`WATERapp/`). Wszystkie ścieżki i importy w kodzie są względem niego relatywne (np. `plugins/base_plugin.py` → `from plugins.base_plugin import BasePlugin`, `core/image_mgr.py`, `workspace/logs/app_errors.jsonl`). Prefiks `WATERapp/` w tym dokumencie oznacza korzeń repozytorium, a nie podkatalog.
* **Izolacja Wtyczek (Zero I/O):** Pliki w `WATERapp/plugins/` operują wyłącznie w pamięci RAM/VRAM na tablicach `np.ndarray`. Całkowity zakaz operacji dyskowych (`open`, `cv2.imwrite`), logowania (`print`) oraz importów GUI.
* **Kontrakt Wtyczek:**
  * `embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray`
  * `extract(self, watermarked_image: np.ndarray, expected_length: int = 1024, reference_image: np.ndarray | None = None) -> np.ndarray`
  * `reference_image` (oryginalny nośnik w przestrzeni wtyczki) silnik przekazuje wyłącznie wtyczkom z `is_blind=False`. Zakaz danych pomocniczych wyprowadzonych z ładunku.
  * Hiperparametry deklarowane w `PLUGIN_CONFIG["params"]`, przekazywane jako jawne argumenty nazwane `__init__()`.
  * Wyjście `embed()` musi kończyć się `np.clip(np.round(img), 0, 255).astype(np.uint8)`.
* **Pomost YCbCr:** `ImageManager` wymusza rozmiar `512x512`. Dla wtyczek `"Grayscale"` (LSB, DCT, DWT, DWT-DCT, DWT-SVD) konwertuje obraz RGB do `YCbCr`, przekazuje macierz 2D kanału `Y` `(512, 512)`, a po osadzeniu scala `Y'` z `CbCr`.
* **Profile ładunku:** Profil A = 1024 bity (logo binarne 32x32). Profil B = 4096 bity (logo binarne 64x64).
* **Jeden proces, bez serwera:** GUI (Streamlit, 7 zakładek z `02_ARCHITECTURE.md` §4, wyłącznie `localhost`) i CLI (Typer) wywołują bezpośrednio `core.engine` i nie zawierają logiki obliczeniowej. Każdy etap (`embed`, `attack`, `extract`) jest uruchamialny samodzielnie w GUI i w CLI. Zakaz serwerów HTTP i baz danych.
* **Sesja robocza:** stan to wyłącznie pliki w slotach `workspace/current/` (z `manifest.json`), `workspace/previous/` (jedna poprzednia sesja, przenoszona automatycznie przy nowej analizie) i `workspace/saved/<nazwa>/`; reguły slotów i katalogu `workspace/uploads/`: `02_ARCHITECTURE.md` §3.
* **Zakres projektu:** wtyczki bazowe LSB, DCT, DWT, DWT-DCT, DWT-SVD oraz planowana odporna wtyczka z celu 12; 8 ataków klasycznych i 2 ataki DL (regeneracyjny oraz adwersarialny z D4) z `01_PROJECT_ASSUMPTIONS.md` §4.3; opcjonalny plan analizy FPR (`03_TOOLS_AND_ENV.md` §3.1). Algorytmy użytkownika wczytywane z pliku trafiają do `workspace/plugins/` wyłącznie po zaliczeniu `test_plugin.py` (`plugin.md` §7). D1 (podpis tekstowy SHA3 z głosowaniem większościowym, tryb ładunku `signature` na nośniku profilu A/B) jest zlecony (2026-11-28, `audyt_poprawki.md` §D1); scrambling (D2) pozostaje dodatkiem opcjonalnym (`aplikacja.md` §2), realizowanym wyłącznie na wyraźne polecenie użytkownika; D3 (HiDDeN) jest zrealizowany, a D4 (atak adwersarialny) wchodzi w skład celu 10.
* **Deep Learning (Dodatek D3 oraz ataki DL z celu 10 / D4):** Import `torch` wyłącznie leniwy w modułach DL (zakres klasyczny nie wymaga `torch`); wagi `.pt`/`.pth` ładowane jednorazowo w `__init__()` (wtyczki) lub buforowane przy pierwszym wywołaniu (ataki DL), inferencja zawsze w bloku `with torch.no_grad():`.

## 2. Mapa Dokumentacji (`agents/project_rules/`) – Zasada Lazy Loading
Szczegółowa dokumentacja projektowa znajduje się w katalogu `agents/project_rules/` . **Nie wczytuj wszystkich plików naraz**, aby oszczędzać tokeny. Sięgaj po nie selektywnie – każde zadanie w `agents/prompts/instrukcje.md` oraz `agents/prompts/audyt_poprawki.md` wskazuje, co przeczytać. Każdy element specyfikacji jest opisany w dokładnie jednym pliku, a pozostałe pliki tylko się do niego odwołują (pełna mapa źródeł: `aplikacja.md` §1):
* `agents/prompts/instrukcje.md` – **OBOWIĄZKOWY** przed każdym zadaniem: cele wymierne i nadrzędna lista zadań.
* `agents/prompts/audyt_poprawki.md` – **OBOWIĄZKOWY** przy celach 9–14, dodatkach D1 i D4 oraz celu E: szczegółowy podział na krótkie etapy z podwójnym oznaczaniem `[wykonane]` (w obu plikach).
* `agents/project_rules/01_PROJECT_ASSUMPTIONS.md` – cel, obrazy 512x512, pomost YCbCr, profile ładunku, etapy, lista ataków klasycznych i DL, zakres i ograniczenia. Czytaj przy `image_mgr.py`, `payload_mgr.py` i `attack_mgr.py`.
* `agents/project_rules/02_ARCHITECTURE.md` – warstwy, etapy silnika, sesja robocza, `manifest.json`, `results.csv`, równoważność GUI i CLI. Czytaj przy celach 5–7.
* `agents/project_rules/03_TOOLS_AND_ENV.md` – biblioteki, inicjalizacja `.venv`, metryki i progi sukcesu.
* `agents/project_rules/05_PROJECT_STRUCTURE.md` – jedyne drzewo katalogów projektu.
* `agents/project_rules/projekt.md` – **OBOWIĄZKOWY** przy każdej wtyczce: typy i kształty danych `embed()`/`extract()` oraz szablon kodu pliku.
* `agents/project_rules/plugin.md` – **OBOWIĄZKOWY** razem z `projekt.md`: kontrakt plug and play, `PLUGIN_CONFIG`, metodologia przenoszenia algorytmu z artykułu oraz reguły rodzin DCT, DWT, DWT-DCT, DWT-SVD i DL (HiDDeN, Dodatek D3).
* `agents/project_rules/aplikacja.md` – mapa źródeł oraz specyfikacja dodatków D1–D4. Czytaj wyłącznie przy zleconym dodatku.

**Narzędzia agenta (`agents/tool/`) – używaj zamiast czytania całych plików:**
* `python agents/tool/doc_section.py plugin.md 1.4 4.5` – tylko wskazane sekcje (`--list` – spis nagłówków z długością). Odwołanie `plik.md §n` w zadaniu czytaj tym narzędziem.
* `python agents/tool/check_plugins.py [--calibration]` – `test.py` dla wszystkich wtyczek, jeden wiersz na przebieg; pełny raport tylko dla przebiegu z FAIL.
* `python agents/tool/check_docs.py` – martwe odsyłacze §, usunięte pojęcia, pliki spoza drzewa `05_PROJECT_STRUCTURE.md`. Uruchom po każdej zmianie dokumentacji lub struktury.
* `python agents/tool/pdf2txt.py <plik.pdf> [--toc] [--pages 3-7]` – artykuł PDF jako oczyszczony tekst w `agents/scratchpad/`. Nie czytaj PDF bezpośrednio: najpierw `--toc`, potem tylko potrzebne strony.

## 3. Styl Kodu (Self-Documenting Code)
* **Brak śladów AI:** Zakaz komentarzy konwersacyjnych.
* **Czytelność:** Kod ma być samowyjaśniający poprzez precyzyjne nazewnictwo i podział na małe metody pomocnicze. Zakaz trywialnych komentarzy *inline* opisujących składnię.
* **Komentarze "Dlaczego":** Komentarze w kodzie stosuj tylko do wyjaśnienia równań z artykułów naukowych lub nietypowych warunków brzegowych.
* **Dokumentacja:** Zwięzłe docstringi PEP 257 oraz pełne typowanie PEP 484.

## 4. Weryfikacja i Dziennik Dydaktyczny (`logs/`)
* Domyślne obrazy testowe znajdują się w `src/example.png` oraz `src/logo.png`.
* Po stworzeniu każdej wtyczki zweryfikuj ją komendą: `python test.py --plugin <ścieżka_do_wtyczki>`, a pełny zestaw kontroli (jak przy wczytaniu z GUI): `python test_plugin.py --plugin <ścieżka_do_wtyczki>`. `test.py` to narzędzie deweloperskie (kontrakt wtyczki); wyniki pracy pochodzą wyłącznie z silnika.
* Po zakończeniu każdego zadania dopisz zwięzły wpis w pliku `logs/dev_journal.md` w formacie: `[Data] [Moduł] Zadanie | Problem (Root Cause) lub decyzja | Rozwiązanie lub uzasadnienie`. Osobny wpis należy się każdemu nieoczywistemu błędowi logicznemu lub matematycznemu oraz każdej decyzji, której nie rozstrzyga specyfikacja: wybór wariantu algorytmu, wartość parametru (np. kalibracja siły z wartościami odrzuconymi), odrzucona alternatywa. Dziennik jest źródłem uzasadnień dla dokumentacji końcowej (zadanie E.2).

## 5. Plan Realizacji (Task-Driven Development)
Nadrzędnym źródłem celów i zadań jest `agents/prompts/instrukcje.md`, a szczegółowe, krótkie etapy realizacji celów 9–14, D1, D4 oraz E opisuje `agents/prompts/audyt_poprawki.md`. Wykonuj tylko jedno zadanie/etap na raz, w zalecanej kolejności (`audyt_poprawki.md` – Reguły pracy). Po weryfikacji w terminalu oznacz wykonanie `[wykonane]` **w obu plikach** (`audyt_poprawki.md` i `instrukcje.md`), zatrzymaj się i czekaj na potwierdzenie użytkownika.

**Blokada scope creep:** zadania, pliku, ataku, komendy ani zależności spoza `instrukcje.md`, `audyt_poprawki.md` i `05_PROJECT_STRUCTURE.md` nie dodawaj. Jeśli polecenie wykracza poza listę, odmów i zapytaj, czy dopisać je do planu.

- [x] **ETAP 0:** struktura projektu i `test.py`.
- [x] **CEL 1:** spójna dokumentacja i struktura repozytorium.
- [x] **CEL 2:** `plugins/base_plugin.py`, `core/image_mgr.py`, `core/payload_mgr.py`, `tests/test_core.py`.
- [x] **CEL 3:** `core/metrics.py`, `tests/test_metrics.py`, `plugins/classic/lsb_plugin.py`.
- [x] **CEL 4:** `plugins/classic/dct_plugin.py`, `dwt_plugin.py`, `dwt_dct_plugin.py`, `dwt_svd_plugin.py`.
- [x] **CEL 5:** `core/attack_mgr.py`, `core/storage_mgr.py`, `core/engine.py`.
- [x] **CEL 6:** `cli/cli_app.py`.
- [x] **CEL 7:** `gui/` (6 zakładek) i `README.md`.
- [ ] **CEL 8:** GUI v2 (7 zakładek), sesje `previous/`, pliki z Eksploratora Windows, raport PDF (pozostał przegląd `8.9`).
- [x] **CEL 9:** poprawki krytyczne silnika i metryk, FPR, rozwiązanie paradoksu `passed`, plany analizy (`audyt_poprawki.md` §9).
- [x] **CEL 10:** ataki DL – atak regeneracyjny (`dl_regen`) oraz atak adwersarialny (`dl_adv`, podpunkty `D4`) (`audyt_poprawki.md` §10, §D4).
- [x] **CEL 11:** dopracowanie zasad tworzenia pluginów (`plugin.md`, `test_plugin.py`) i poprawki istniejących wtyczek (`audyt_poprawki.md` §11).
- [x] **CEL 12:** nowy odporny algorytm DCT lub lepiej dopasowana metoda z literatury (handoff z `plugin.md`) (`audyt_poprawki.md` §12).
- [ ] **CEL 13:** poprawki rozjazdów specyfikacji interfejsów GUI/CLI, logiki `report_mgr.py` oraz ergonomii, symetrii przycisków i deduplikacji GUI (`13.4–13.6`), planer badania w `Lab` (`13.7`) – weryfikacja (`audyt_poprawki.md` §13).
- [ ] **DODATKI D1–D4:** D1 (podpis tekstowy SHA3 z głosowaniem, `audyt_poprawki.md` §D1) zlecony – po `10.3`, przed `13.3` przebieg 2; D2 opcjonalny; D3 (`HiDDeN`) wykonany; D4 (atak adwersarialny) włączony w cel 10.
- [ ] **CEL E:** pełny benchmark statystyczny na 100 obrazach (`E.3`), aktualizacja `README.md` (`E.1`) i `docs/dokumentacja.md` (`E.2`) (`audyt_poprawki.md` §E).
- [ ] **CEL 14:** audyt końcowy przed oddaniem pracy promotorowi (wykonać po celach 9–13, D4 i E) (`audyt_poprawki.md` §14).
