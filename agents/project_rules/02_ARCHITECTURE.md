# Architektura Systemu WATERapp

Jedyne źródło opisu warstw systemu, etapów silnika, sesji roboczej oraz równoważności GUI i CLI. Drzewo katalogów: `05_PROJECT_STRUCTURE.md`. Kontrakt wtyczek: `plugin.md` §1.

## 1. Warstwy
Aplikacja działa w jednym procesie, bez serwera i bez bazy danych.

* **Silnik (`core/`):** cała logika – obrazy, ładunek, ataki, metryki, sesja, potok. Nie importuje niczego z `gui/` ani `cli/`.
* **Wtyczki (`plugins/`):** algorytmy znakowania jako czarne skrzynki `embed()` / `extract()`, wyłącznie w RAM.
* **CLI (`cli/`, Typer):** cienkie komendy wywołujące funkcje `core.engine` i `core.storage_mgr`.
* **GUI (`gui/`, Streamlit):** 6 zakładek wywołujących te same funkcje `core.engine` i `core.storage_mgr`.

CLI i GUI nie zawierają logiki obliczeniowej: zbierają parametry, wywołują jedną funkcję silnika i prezentują wynik. Każda funkcja dostępna w GUI jest dostępna w CLI i odwrotnie (§4).

## 2. Etapy Silnika
`core/engine.py` udostępnia cztery etapy oraz dwie funkcje złożone wyłącznie z tych etapów.

| Funkcja | Wejście | Wyjście w sesji |
|---|---|---|
| `embed()` | obraz nośny, logo, profil, wtyczka, `params` | `1_embedded/`, nowy `manifest.json` |
| `attack()` | obraz z `1_embedded/` lub wskazany plik; lista ataków | `2_attacked/` |
| `extract()` | obraz z `2_attacked/`, a gdy go brak z `1_embedded/`, lub wskazany plik | `3_extracted/` (odzyskane logo) |
| `evaluate()` | dane z `manifest.json` i katalogów etapów | wiersz w `results.csv` |
| `run()` | jeden obraz, kolejka wtyczek, lista ataków | pełny potok dla każdej wtyczki |
| `benchmark()` | folder obrazów, kolejka wtyczek, lista ataków | pełny potok dla każdej kombinacji |

* `extract()` kończy się wywołaniem `evaluate()`, więc pełny potok to trzy komendy użytkownika: `embed`, `attack` (opcjonalnie), `extract`.
* `extract()` bierze wtyczkę, `params`, długość ładunku i obraz referencyjny (dla `is_blind=False`) z `manifest.json`. Dla wskazanego pliku spoza sesji użytkownik podaje wtyczkę i profil jawnie.
* Błąd wtyczki lub ataku trafia do `workspace/logs/app_errors.jsonl`; `benchmark()` kontynuuje od następnej kombinacji.

## 3. Sesja Robocza (`workspace/`)
Stan aplikacji to wyłącznie pliki w `workspace/`.

```text
workspace/
├── datasets/            # obrazy nośne użytkownika
├── payloads/            # pliki logo użytkownika
├── current/             # bieżąca sesja
│   ├── manifest.json
│   ├── 1_embedded/
│   ├── 2_attacked/
│   ├── 3_extracted/
│   └── results.csv
├── saved/<nazwa>/       # kopia current/ po zapisaniu sesji
└── logs/app_errors.jsonl
```

**Reguły:**
1. `embed()`, `run()` i `benchmark()` rozpoczynają nową analizę: przed wykonaniem czyszczą `current/`.
2. `attack()` i `extract()` kontynuują bieżącą sesję. Ponowne wykonanie etapu nadpisuje jego katalog i usuwa katalogi etapów następnych.
3. Zapis sesji kopiuje `current/` do `saved/<nazwa>/`. Niezapisana sesja przepada przy następnej nowej analizie.
4. Czyszczenie sesji usuwa zawartość `current/`. Usuwanie zapisanych sesji odbywa się osobno, po nazwie.
5. Nazwy plików w katalogach etapów: `<obraz>__<wtyczka>.png` oraz `<obraz>__<wtyczka>__<atak>.png`.

**`manifest.json`** (pamięć ostatnio wykonanych operacji):
```json
{
  "created": "2026-11-12T10:00:00",
  "mode": "single | benchmark",
  "cover": "workspace/datasets/lena.png",
  "logo": "workspace/payloads/logo.png",
  "profile": "A",
  "plugins": [{"path": "plugins/classic/dct_plugin.py", "params": {}}],
  "attacks": [{"name": "jpeg", "params": {"quality": 75}}],
  "stages_done": ["embed", "attack", "extract"]
}
```

**`results.csv`** – stałe kolumny, jeden wiersz na kombinację obraz × wtyczka × atak:
`image, plugin, params, profile, attack, attack_params, psnr, ssim, ber, ncc, embed_time_s, extract_time_s, passed`

Brak ataku zapisywany jest jako `attack = none`. Kaskada zapisywana jest jako nazwy połączone znakiem `+`. Kolumna `passed` to spełnienie progów z `03_TOOLS_AND_ENV.md` §3.

## 4. Równoważność GUI i CLI
| Zakładka GUI | Plik widoku | Komenda CLI | Funkcja silnika |
|---|---|---|---|
| Home | `home.py` | `session status`, `session save`, `session clear`, `session list`, `plugins` | stan, zapis i czyszczenie sesji; lista wtyczek |
| Embedding | `embedding.py` | `embed` | `engine.embed()` |
| Attacks | `attacks.py` | `attack` | `engine.attack()` |
| Extraction | `extraction.py` | `extract` | `engine.extract()` |
| Lab | `lab.py` | `run` | `engine.run()` – analiza pojedyncza z kolejką algorytmów |
| Dashboard | `dashboard.py` | `benchmark`, `report` | `engine.benchmark()` – analiza statystyczna; tabele i wykresy z `results.csv` |

Uruchomienie: `python -m cli.cli_app <komenda>` oraz `streamlit run gui/app.py`.

## 5. Schemat Blokowy
```text
+---------------------------+        +---------------------------+
|  GUI (Streamlit)          |        |  CLI (Typer)              |
|  6 zakladek               |        |  komendy z tabeli §4      |
+---------------------------+        +---------------------------+
              |                                    |
              +----------------+-------------------+
                               | (import, jeden proces)
                               v
+=================================================================+
|                      SILNIK (core/engine.py)                    |
|   embed()  ->  attack()  ->  extract()  ->  evaluate()          |
|   run()  /  benchmark()  =  petla po czterech etapach           |
|                                                                 |
|   image_mgr   payload_mgr   attack_mgr   metrics   storage_mgr  |
+=================================================================+
        | embed() / extract()                     | pliki
        v                                         v
+---------------------------+        +---------------------------+
|  WTYCZKI (plugins/)       |        |  WORKSPACE                |
|  LSB, DCT, DWT, DWT-DCT   |        |  current/  saved/  logs/  |
|  tylko RAM, zero I/O      |        |  datasets/  payloads/     |
+---------------------------+        +---------------------------+
```

## 6. Wzorzec "Core + Plugins"
Wszystkie algorytmy znakujące są bezstanowymi wtyczkami wywoływanymi przez `embed()` i `extract()`. Sygnatury, schemat `PLUGIN_CONFIG`, obsługa `reference_image`, hiperparametry `params` oraz zasady wykrywania wtyczek: `plugin.md` §1. Typy i kształty danych: `projekt.md` §2.
