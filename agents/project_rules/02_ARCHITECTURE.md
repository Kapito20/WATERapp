# Architektura Systemu WATERapp

Jedyne źródło opisu warstw systemu, etapów silnika, sesji roboczej oraz równoważności GUI i CLI. Drzewo katalogów: `05_PROJECT_STRUCTURE.md`. Kontrakt wtyczek: `plugin.md` §1. Protokół badawczy: `01_PROJECT_ASSUMPTIONS.md`.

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
| `embed()` | obraz lub folder, profil, tryb ładunku, kolejka wtyczek z `params` | `0_cover/`, `1_embedded/`, nowy `manifest.json` |
| `attack()` | wszystkie pliki z `1_embedded/` lub wskazany plik; lista ataków | `2_attacked/` |
| `extract()` | wszystkie pliki z `1_embedded/` (jako `none`) i `2_attacked/` lub wskazany plik | `3_extracted/` (odzyskane logo) |
| `evaluate()` | `manifest.json` i katalogi etapów | wiersze w `results.csv` |
| `run()` | jeden obraz, kolejka wtyczek, lista ataków | pełny potok |
| `benchmark()` | folder obrazów, kolejka wtyczek, lista ataków | pełny potok dla każdej kombinacji |

* Etap przetwarza zawsze cały katalog etapu poprzedniego, więc po `benchmark()` można osobno uruchomić `attack` z nowym atakiem i `extract`.
* `extract()` kończy się wywołaniem `evaluate()`, więc pełny potok to trzy komendy użytkownika: `embed`, `attack` (opcjonalnie), `extract`.
* `extract()` bierze wtyczkę, `params`, ładunek odniesienia i obraz referencyjny (dla `is_blind=False`, z `0_cover/`) z `manifest.json`. Dla wskazanego pliku spoza sesji użytkownik podaje jawnie wtyczkę, profil i plik logo (tryb `logo`).
* Lista ataków: każdy element to pojedynczy atak albo kaskada. Składnia CLI: `--attack jpeg:quality=50`, kaskada `--attack jpeg:quality=50+gaussian_noise:sigma=5`; opcja powtarzalna.
* `benchmark()` przyjmuje opcjonalną funkcję zwrotną postępu `on_progress(done: int, total: int)` dla paska postępu w GUI.
* Błąd wtyczki lub ataku trafia do `workspace/logs/app_errors.jsonl`; `benchmark()` kontynuuje od następnej kombinacji.

## 3. Sesja Robocza (`workspace/`)
Stan aplikacji to wyłącznie pliki w `workspace/`.

```text
workspace/
├── datasets/            # zbiory obrazów nośnych (classic/, <nazwa>/)
├── payloads/            # pliki logo użytkownika
├── current/             # bieżąca sesja
│   ├── manifest.json
│   ├── 0_cover/         # obrazy nośne po sprowadzeniu do 512x512 (RGB, PNG)
│   ├── 1_embedded/
│   ├── 2_attacked/
│   ├── 3_extracted/
│   └── results.csv
├── saved/<nazwa>/       # kopia current/ po zapisaniu sesji (samodzielna)
└── logs/app_errors.jsonl
```

**Reguły:**
1. `embed()`, `run()` i `benchmark()` rozpoczynają nową analizę: przed wykonaniem czyszczą `current/`.
2. `attack()` i `extract()` kontynuują bieżącą sesję. Ponowne wykonanie etapu nadpisuje jego katalog i usuwa katalogi etapów następnych.
3. Zapis sesji kopiuje `current/` do `saved/<nazwa>/`. Dzięki `0_cover/` zapisana sesja nie zależy od plików w `datasets/`. Niezapisana sesja przepada przy następnej nowej analizie.
4. Czyszczenie sesji usuwa zawartość `current/`. Usuwanie zapisanych sesji odbywa się osobno, po nazwie.
5. **Nazwy plików:** `<obraz>__<wtyczka>-<hp>.png` w `1_embedded/` oraz `<obraz>__<wtyczka>-<hp>__<atak>-<ha>.png` w `2_attacked/` i `3_extracted/`, gdzie `<hp>` i `<ha>` to pierwsze 6 znaków SHA-1 z JSON parametrów (klucze posortowane), a `<atak>` to nazwy połączone znakiem `+`. Ta sama wtyczka z różną siłą i ten sam atak z różnymi parametrami nie kolidują.

**`manifest.json`** (pamięć ostatnio wykonanych operacji i manifest eksperymentu):
```json
{
  "created": "2026-11-17T10:00:00",
  "mode": "single | benchmark",
  "images": ["workspace/datasets/boss/1.pgm", "..."],
  "profile": "A",
  "payload": {"mode": "random", "seed": 42, "logo": null},
  "plugins": [{"path": "plugins/classic/dct_plugin.py", "params": {"strength": 12.0}}],
  "attacks": [[{"name": "jpeg", "params": {"quality": 75}}]],
  "environment": {"python": "3.12.x", "os": "...", "cpu": "...", "numpy": "...", "opencv": "...", "pywavelets": "...", "scikit-image": "..."},
  "stages_done": ["embed", "attack", "extract"]
}
```

**`results.csv`** – stałe kolumny, jeden wiersz na kombinację obraz × wtyczka × atak:
`image, plugin, params, profile, payload, attack, attack_params, capacity_bits, bpp, psnr, ssim, ber, ncc, embed_time_s, extract_time_s, passed`

* `psnr`, `ssim` – obraz nośny z `0_cover/` względem obrazu ze znakiem (RGB), identyczne dla wszystkich ataków danej kombinacji.
* `capacity_bits` = `min(długość profilu, max_capacity_bits)`; `ber` i `ncc` liczone na tych bitach; `bpp` = `capacity_bits / (512·512)`.
* Brak ataku: `attack = none`. Kaskada: nazwy połączone `+`. `passed` – spełnienie progów z `03_TOOLS_AND_ENV.md` §3.
* Czasy mierzone `time.perf_counter()` dla pojedynczego wywołania `embed()` i `extract()`.

**Raport zbiorczy** (`report`, Dashboard): grupowanie po `plugin, params, profile, payload, attack, attack_params`; dla każdej metryki i czasu średnia, odchylenie standardowe oraz liczebność `n`.

## 4. Równoważność GUI i CLI
| Zakładka GUI | Plik widoku | Komenda CLI | Funkcja silnika |
|---|---|---|---|
| Home | `home.py` | `session status`, `session save`, `session clear`, `session list`, `plugins` | stan, zapis i czyszczenie sesji; lista wtyczek |
| Embedding | `embedding.py` | `embed` | `engine.embed()` |
| Attacks | `attacks.py` | `attack` | `engine.attack()` |
| Extraction | `extraction.py` | `extract` | `engine.extract()` |
| Lab | `lab.py` | `run` | `engine.run()` – analiza pojedyncza z kolejką algorytmów |
| Dashboard | `dashboard.py` | `benchmark`, `report` | `engine.benchmark()` – analiza statystyczna; raport zbiorczy i wykresy z `results.csv` |

Uruchomienie z korzenia repozytorium: `python -m cli.cli_app <komenda>` oraz `python -m streamlit run gui/app.py` (forma `python -m` zapewnia import pakietu `core`).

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
|  LSB, DCT, DWT,           |        |  current/  saved/  logs/  |
|  DWT-DCT, DWT-SVD         |        |  datasets/  payloads/     |
|  tylko RAM, zero I/O      |        |                           |
+---------------------------+        +---------------------------+
```

## 6. Wzorzec "Core + Plugins"
Wszystkie algorytmy znakujące są bezstanowymi wtyczkami wywoływanymi przez `embed()` i `extract()`. Sygnatury, schemat `PLUGIN_CONFIG`, obsługa `reference_image`, hiperparametry `params` oraz zasady wykrywania wtyczek: `plugin.md` §1. Typy i kształty danych: `projekt.md` §2.
