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
* **Pomost YCbCr:** `ImageManager` wymusza rozmiar `512x512`. Dla wtyczek `"Grayscale"` (DCT, DWT, LSB) konwertuje obraz RGB do `YCbCr`, przekazuje macierz 2D kanału `Y` `(512, 512)`, a po osadzeniu scala `Y'` z `CbCr`.
* **Profile ładunku:** Profil A = 1024 bity (logo binarne 32x32). Profil B = 4096 bity (logo binarne 64x64). Profil C = 32768 bitów (logo grayscale 64x64 – stres-test).
* **Deep Learning:** Wagi `.pt` ładowane jednorazowo w `__init__()`, inferencja zawsze w bloku `with torch.no_grad():`.

## 2. Mapa Dokumentacji (`agents/project_rules/`) – Zasada Lazy Loading
Szczegółowa dokumentacja projektowa znajduje się w katalogu `agents/project_rules/` (katalog jest ignorowany przez Git – odczytuj go bezpośrednio po ścieżce). **Nie wczytuj wszystkich plików naraz**, aby oszczędzać tokeny. Sięgaj po nie selektywnie. Każdy element specyfikacji jest opisany w dokładnie jednym pliku, a pozostałe pliki tylko się do niego odwołują (pełna mapa źródeł: `aplikacja.md` §1):
* `agents/project_rules/01_PROJECT_ASSUMPTIONS.md` – cel, obrazy 512x512, pomost YCbCr, profile ładunku A/B/C, przepływ danych. Czytaj przy `image_mgr.py`, `payload_mgr.py` i `engine.py`.
* `agents/project_rules/02_ARCHITECTURE.md` – warstwy systemu (FastAPI, CLI, GUI), File-system as DB, schemat blokowy. Czytaj w Etapach 4–5.
* `agents/project_rules/03_TOOLS_AND_ENV.md` – biblioteki, inicjalizacja `.venv`, metryki i progi sukcesu.
* `agents/project_rules/05_PROJECT_STRUCTURE.md` – jedyne drzewo katalogów projektu.
* `agents/project_rules/projekt.md` – **OBOWIĄZKOWY** przy każdej wtyczce: typy i kształty danych `embed()`/`extract()` oraz szablon kodu pliku.
* `agents/project_rules/plugin.md` – **OBOWIĄZKOWY** razem z `projekt.md`: kontrakt plug and play, `PLUGIN_CONFIG`, metodologia przenoszenia algorytmu z artykułu oraz reguły rodzin DCT, DWT, DWT-DCT, DWT-SVD i DL (HiDDeN).
* `agents/project_rules/aplikacja.md` – mapa źródeł oraz integracja z treningiem adwersarialnym ML. Czytaj w Etapie 6.

## 3. Styl Kodu (Self-Documenting Code)
* **Brak śladów AI:** Zakaz komentarzy konwersacyjnych.
* **Czytelność:** Kod ma być samowyjaśniający poprzez precyzyjne nazewnictwo i podział na małe metody pomocnicze. Zakaz trywialnych komentarzy *inline* opisujących składnię.
* **Komentarze "Dlaczego":** Komentarze w kodzie stosuj tylko do wyjaśnienia równań z artykułów naukowych lub nietypowych warunków brzegowych.
* **Dokumentacja:** Zwięzłe docstringi PEP 257 oraz pełne typowanie PEP 484.

## 4. Weryfikacja i Dziennik Dydaktyczny (`logs/`)
* Domyślne obrazy testowe znajdują się w `src/example.png` oraz `src/logo.png`.
* Po stworzeniu każdej wtyczki zweryfikuj ją komendą: `python test.py --plugin <ścieżka_do_wtyczki>`.
* Po zakończeniu każdego etapu (lub napotkaniu i rozwiązaniu nieoczywistego błędu logicznego/matematycznego w trakcie testów) dopisz zwięzły wpis w pliku `logs/dev_journal.md` w formacie: `[Data] [Moduł] Zadanie | Napotkany problem/błąd (Root Cause) | Rozwiązanie`.

## 5. Plan Realizacji (Task-Driven Development)
Wykonuj tylko jedno zadanie na raz. Po weryfikacji w terminalu zatrzymaj się i czekaj na potwierdzenie użytkownika:
- [x] **ETAP 0:** `Zweryfikuj strukture Projektu i utwórz brtakujące pliki w tym te wymagane do realizacji testów`
- [ ] **ETAP 1:** `WATERapp/plugins/base_plugin.py`, `WATERapp/core/image_mgr.py`, `WATERapp/core/payload_mgr.py`.
- [ ] **ETAP 2:** `WATERapp/core/metrics.py` oraz `WATERapp/plugins/classic/lsb_plugin.py` (weryfikacja przez `test.py`).
- [ ] **ETAP 3:** `WATERapp/plugins/classic/dct_plugin.py`, `dwt_plugin.py` oraz hybryda `dwt_dct_plugin.py` na bazie wskazanych sekcji PDF i `agents/project_rules/projekt.md` (weryfikacja przez `test.py`).
- [ ] **ETAP 4:** `WATERapp/core/attack_mgr.py`, `WATERapp/core/storage_mgr.py` oraz `WATERapp/core/engine.py` (z obsługą rejestru błędów `WATERapp/workspace/logs/app_errors.jsonl`).
- [ ] **ETAP 5:** Warstwa `WATERapp/cli/`, `WATERapp/api/` (FastAPI) oraz `WATERapp/gui/` (Streamlit).
- [ ] **ETAP 6:** Wtyczka `WATERapp/plugins/deep_learning/hidden_plugin.py` (HiDDeN-64), skrypt treningowy `WATERapp/training/train_hidden.py` oraz testy `pytest` w `WATERapp/tests/`.