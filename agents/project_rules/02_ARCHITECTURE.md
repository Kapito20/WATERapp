# Architektura Systemu WATERapp

Jedyne źródło opisu warstw systemu, przepływu danych między nimi oraz modelu przechowywania stanu. Drzewo katalogów: `05_PROJECT_STRUCTURE.md`. Kontrakt wtyczek: `plugin.md` §1.

## 1. Separacja Warstw (API-First / Decoupled Architecture)
System WATERapp odrzuca architekturę monolityczną na rzecz czystej separacji warstw (*Separation of Concerns*). Logika przetwarzania sygnałów, inferencji modeli i ewaluacji metryk jest całkowicie odizolowana od warstwy prezentacji:

* **Backend (Lokalny Serwer REST API):** Zbudowany w oparciu o `FastAPI` oraz serwer ASGI `Uvicorn`. Zarządza cyklem życia wtyczek, alokacją pamięci dla modeli Deep Learning oraz asynchronicznym wykonywaniem zadań benchmarkowych w tle (*Background Tasks*). Automatycznie wystawia interaktywną dokumentację OpenAPI (Swagger) pod adresem `localhost:8000/docs`.
* **Interfejs Wiersza Poleceń (CLI):** Zbudowany na bazie biblioteki `Typer`. Zapewnia bezpośredni dostęp do silnika obliczeniowego z poziomu terminala, umożliwiając pełną automatyzację badań za pomocą skryptów powłoki (Bash/PowerShell) bez konieczności uruchamiania przeglądarki.
* **Frontend (Web GUI Client):** Zbudowany w technologii `Streamlit`, pełniący wyłącznie rolę cienkiego klienta HTTP ("głupiego klienta"). Nie importuje bibliotek algorytmicznych ani modeli PyTorch – komunikuje się z lokalnym serwerem FastAPI za pomocą pakietu `requests`, wysyła zlecenia w formacie JSON, odpytuje o statusy zadań i wizualizuje zwrócone pliki `.csv`.

Logika biznesowa (`core/`, `plugins/`) nigdy nie importuje elementów warstwy prezentacji (`gui/`).

## 2. System Plików jako Baza Danych (File-system as DB)
Aplikacja jest bezstanowa (*stateless*) i celowo nie wykorzystuje relacyjnych ani nierelacyjnych silników bazodanowych (brak SQL/Redis). Cały stan sesji, kolejki zadań, pliki tymczasowe, obrazy dowodowe oraz wyniki pomiarowe są zarządzane poprzez ustrukturyzowany zapis i odczyt w lokalnym systemie plików (`workspace/`). Odpytywanie o postęp długotrwałych zadań realizowane jest w modelu *Polling* poprzez odczyt plików `status.json`. Struktura podkatalogów `workspace/`: `05_PROJECT_STRUCTURE.md`.

## 3. Schemat Blokowy Architektury
```text
       WARSTWA PREZENTACJI (Frontend)                WARSTWA KONSOLI
+----------------------------------------+      +-----------------------+
|  Web GUI (Streamlit Thin Client)       |      |  CLI (Typer)          |
|  - Konfiguracja testow i wizualizacja  |      |  - Skrypty wsadowe    |
|  - Polling statusu i powiadomienia     |      |  - Automatyzacja      |
+----------------------------------------+      +-----------------------+
                       ^                                    |
                       | (Zadania HTTP / JSON)              | (Bezposrednio)
                       v                                    v
+=======================================================================+
|                     LOKALNY SERWER API (FastAPI)                      |
+=======================================================================+
                               |
+=======================================================================+
|                        SILNIK GLOWNY (Core)                           |
|                                                                       |
|  +----------------+   +-----------------+   +----------------------+  |
|  | Image Manager  |   | Payload Manager |   | Attack Manager       |  |
|  | (Resize 512px, |   | (Logo/Tekst ->  |   | (Pojedyncze i        |  |
|  |  RGB <-> YCbCr)|   |  1D Bit Array)  |   |  kaskadowe ataki)    |  |
|  +----------------+   +-----------------+   +----------------------+  |
|                                |                                      |
|                       +-----------------+                             |
|                       | Metrics Engine  |                             |
|                       | (PSNR,SSIM,BER, |                             |
|                       |  NCC, ExecTime) |                             |
|                       +-----------------+                             |
+=======================================================================+
          | (Kontrakt API Wtyczek: metody embed() / extract()) |
          v                                                    v
+-------------------+                                +-------------------+
|  WTYCZKI          |                                |  WTYCZKI          |
|  KLASYCZNE        |                                |  DEEP LEARNING    |
|  - LSB, DWT, DCT  |                                |  - PyTorch (.pt)  |
+-------------------+                                +-------------------+
          |                                                    |
          v                                                    v
+=======================================================================+
|           WORKSPACE (System plikow jako Baza Danych)                  |
|  [ /datasets ]  [ /payloads ]  [ /temp ]  [ /evidence ]  [ /results ] |
+=======================================================================+
```

## 4. Wzorzec "Core + Plugins"
Wszystkie algorytmy znakujące są bezstanowymi wtyczkami, które silnik traktuje jak "czarne skrzynki" wywoływane przez metody `embed()` i `extract()`. Sygnatury, schemat `PLUGIN_CONFIG`, obsługa `reference_image`, hiperparametry `params` oraz zasady wykrywania wtyczek: `plugin.md` §1. Typy i kształty danych wejściowych i wyjściowych: `projekt.md` §2.
