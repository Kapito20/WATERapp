# Struktura Katalogów Projektu WATERapp

Jedyne źródło drzewa katalogów projektu. Pozostałe dokumenty odwołują się do tego pliku.
Katalog `agents/` oraz dane robocze w `workspace/` i `logs/` są wykluczone z repozytorium Git.

```text
WATERapp/
├── .git/                        # Repozytorium Git (ignoruje folder agents/ i dane)
├── .gitignore                   # Konfiguracja ignorowanych plików (.venv, artefakty, wagi .pt)
├── .pre-commit-config.yaml      # Strażnik czystości kodu przed artefaktami AI
├── requirements.txt             # Zależności środowiska dla Python 3.12 (bez Dockera)
├── test.py                      # Skrypt szybkiej weryfikacji pojedynczej wtyczki (src/example.png, src/logo.png)
├── README.md                    # Główny opis projektu i instrukcja uruchomienia
│
├── src/                         # Domyślne pliki testowe dla test.py
│   ├── example.png              # Domyślny obraz nośny
│   └── logo.png                 # Domyślny obraz znaku wodnego
│
├── agents/                      # ŚRODOWISKO AGENTÓW AI (Ignorowane przez Git)
│   ├── project_rules/           # Pliki dokumentacji: 01..05, projekt.md, plugin.md, aplikacja.md
│   ├── prompts/                 # Szablony poleceń dla AI
│   └── scratchpad/              # Brudnopis do weryfikacji kodu przed wdrożeniem
│
├── api/                     # LOKALNY SERWER (FastAPI)
│   ├── main.py              # Punkt wejścia dla serwera uvicorn (REST API)
│   ├── endpoints.py         # Końcówki HTTP (/embed, /extract, /attack, /start_benchmark, /status)
│   └── schemas.py           # Modele danych Pydantic (walidacja zapytań z GUI)
│
├── cli/                     # INTERFEJS WIERSZA POLECEŃ (Typer)
│   └── cli_app.py           # Skrypt pozwalający na odpalanie testów w konsoli
│
├── core/                    # GŁÓWNY SILNIK (Logika biznesowa)
│   ├── engine.py            # Potok testowy (Pipeline): łączy wtyczki, ataki, pomiar czasu i metryki
│   ├── payload_mgr.py       # Pre-processing: konwersja profili na 1D bit array + scrambling
│   ├── image_mgr.py         # Pre-processing: wymuszanie 512x512 px, transformacja RGB <-> YCbCr
│   ├── attack_mgr.py        # Logika nakładania ataków (signal-only, geometry-only, kaskadowe)
│   ├── metrics.py           # Kalkulacja PSNR, SSIM, BER, NCC
│   └── storage_mgr.py       # Menedżer zapisu i odczytu statusów sesji i wyników (.csv, .json)
│
├── plugins/                 # WTYCZKI ALGORYTMÓW ZNAKOWANIA
│   ├── base_plugin.py       # Kontrakt abstrakcyjny (wymusza metody embed() i extract())
│   ├── classic/             # Metody klasyczne
│   │   ├── lsb_plugin.py
│   │   ├── dct_plugin.py
│   │   ├── dwt_plugin.py
│   │   └── dwt_dct_plugin.py # Hybrydowy baseline SOTA
│   └── deep_learning/       # Modele neuronowe
│       ├── hidden_plugin.py # Wtyczka HiDDeN-64 (architektura nn.Module + inferencja z cachowaniem wag)
│       └── checkpoints/     # Zapisane wagi modeli (.pt)
│
├── training/                # TRENING MODELI DL (poza plugins/, dozwolone I/O)
│   └── train_hidden.py      # Trening HiDDeN-64 (128x128, L=64), zapis checkpointu z meta
│
├── gui/                     # FRONTEND (Czysty klient HTTP w Streamlit - 6 zakładek)
│   ├── app.py               # Główny widok nawigacyjny, polling statusu i powiadomienia Toast
│   └── views/               # Widoki zakładek (Home, Embedding, Attacks, Extraction, Lab, Dashboard)
│
├── workspace/               # SYSTEM PLIKÓW JAKO BAZA DANYCH (Ignorowane przez Git)
│   ├── datasets/            # Oryginalne obrazy nośne
│   ├── payloads/            # Wzorcowe pliki logo (Profil A: 32x32, B: 64x64, C: 64x64 grayscale)
│   ├── temp/                # Pliki tymczasowe w trakcie działania pipeline'u
│   ├── evidence/            # Obrazy zniszczone po ataku ("folder dowodowy")
│   ├── results/             # Raporty końcowe (CSV) i statusy zadań (task_ID/status.json)
│   └── logs/                # Rejestr błędów aplikacji
│       └── app_errors.jsonl # Błędy silnika i wtyczek (jeden obiekt JSON na linię)
│
├── logs/                    # DZIENNIK DYDAKTYCZNY (Ignorowany przez Git)
│   └── dev_journal.md       # Wpisy: [Data] [Moduł] Zadanie | Root Cause | Rozwiązanie
│
└── tests/                   # TESTY AUTOMATYCZNE (Pytest)
    ├── test_core.py         # Testy konwersji YCbCr, payloadu i wymiarów macierzy
    ├── test_metrics.py      # Testy poprawności wzorów (PSNR, SSIM, BER, NCC)
    └── test_api.py          # Testy komunikacji z lokalnym serwerem FastAPI
```
