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
* **Zamknięty zakres:** wtyczki LSB, DCT, DWT, DWT-DCT, DWT-SVD; 8 ataków z `01_PROJECT_ASSUMPTIONS.md` §4.3. Algorytmy użytkownika wczytywane z pliku trafiają do `workspace/plugins/` wyłącznie po zaliczeniu `test_plugin.py` (`plugin.md` §7). Profil C, scrambling, HiDDeN i trening adwersarialny to dodatki D1–D4 (`aplikacja.md` §2), realizowane wyłącznie na wyraźne polecenie użytkownika.
* **Deep Learning (Dodatek D3):** Wagi `.pt` ładowane jednorazowo w `__init__()`, inferencja zawsze w bloku `with torch.no_grad():`.

## 2. Mapa Dokumentacji (`agents/project_rules/`) – Zasada Lazy Loading
Szczegółowa dokumentacja projektowa znajduje się w katalogu `agents/project_rules/` . **Nie wczytuj wszystkich plików naraz**, aby oszczędzać tokeny. Sięgaj po nie selektywnie – każde zadanie w `agents/prompts/instrukcje.md` wskazuje, co przeczytać. Każdy element specyfikacji jest opisany w dokładnie jednym pliku, a pozostałe pliki tylko się do niego odwołują (pełna mapa źródeł: `aplikacja.md` §1):
* `agents/prompts/instrukcje.md` – **OBOWIĄZKOWY** przed każdym zadaniem: cele wymierne i zamknięta lista zadań z promptami.
* `agents/project_rules/01_PROJECT_ASSUMPTIONS.md` – cel, obrazy 512x512, pomost YCbCr, profile ładunku, etapy, lista 8 ataków, zakres bazowy. Czytaj przy `image_mgr.py`, `payload_mgr.py` i `attack_mgr.py`.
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
* Po zakończeniu każdego zadania dopisz zwięzły wpis w pliku `logs/dev_journal.md` w formacie: `[Data] [Moduł] Zadanie | Problem (Root Cause) lub decyzja | Rozwiązanie lub uzasadnienie`. Osobny wpis należy się każdemu nieoczywistemu błędowi logicznemu lub matematycznemu oraz każdej decyzji, której nie rozstrzyga specyfikacja: wybór wariantu algorytmu, wartość parametru (np. kalibracja siły z wartościami odrzuconymi), odrzucona alternatywa. Dziennik jest źródłem uzasadnień dla dokumentacji końcowej (zadanie E.1).

## 5. Plan Realizacji (Task-Driven Development)
Jedynym źródłem celów i zadań jest `agents/prompts/instrukcje.md`. Wykonuj tylko jedno zadanie na raz, w kolejności numerów. Po weryfikacji w terminalu oznacz zadanie jako `[wykonane]`, zatrzymaj się i czekaj na potwierdzenie użytkownika.

**Blokada scope creep:** zadania, pliku, ataku, komendy ani zależności spoza `instrukcje.md` i `05_PROJECT_STRUCTURE.md` nie dodawaj. Jeśli polecenie wykracza poza listę, odmów i zapytaj, czy dopisać je do `instrukcje.md`.

- [x] **ETAP 0:** struktura projektu i `test.py`.
- [x] **CEL 1:** spójna dokumentacja i struktura repozytorium.
- [x] **CEL 2:** `plugins/base_plugin.py`, `core/image_mgr.py`, `core/payload_mgr.py`, `tests/test_core.py`.
- [x] **CEL 3:** `core/metrics.py`, `tests/test_metrics.py`, `plugins/classic/lsb_plugin.py`.
- [x] **CEL 4:** `plugins/classic/dct_plugin.py`, `dwt_plugin.py`, `dwt_dct_plugin.py`, `dwt_svd_plugin.py`.
- [x] **CEL 5:** `core/attack_mgr.py`, `core/storage_mgr.py`, `core/engine.py`.
- [x] **CEL 6:** `cli/cli_app.py`.
- [x] **CEL 7:** `gui/` (6 zakładek) i `README.md`.
- [ ] **CEL 8:** GUI v2 (7 zakładek), sesje `previous/`, pliki z Eksploratora Windows, raport PDF.
- [ ] **DODATKI D1–D4:** wyłącznie na wyraźne polecenie użytkownika.
- [ ] **CEL E:** `docs/dokumentacja.md` – na sam koniec projektu, po celu 8 i zleconych dodatkach.
