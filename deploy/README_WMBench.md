# WMBench

Środowisko do porównywania metod cyfrowego znakowania wodnego obrazów. Wykonuje osadzanie, ataki, ekstrakcję i ocenę (PSNR, SSIM, BER, NCC, FPR, weryfikacja podpisu tekstowego, czasy) na obrazach 512x512. Wyniki trafiają do `results.csv` sesji i do raportu PDF. Ten sam silnik (`core/engine.py`) obsługują GUI (Streamlit) i CLI (Typer); każdy etap (`embed`, `attack`, `extract`) można uruchomić osobno w obu interfejsach.

## Instalacja

Wymagany jest Python 3.12. Polecenia uruchamiaj z katalogu głównego wydania.

```bash
python3.12 -m venv .venv              # Windows: py -3.12 -m venv .venv
source .venv/bin/activate             # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

Ataki DL i wtyczka HiDDeN działają na CPU; na GPU NVIDIA zainstaluj `torch` z obsługą CUDA zgodnie z instrukcją pytorch.org. Jeśli konsola Windows zgłasza `UnicodeEncodeError`, ustaw `PYTHONUTF8=1`.

## Zawartość

```text
WMBench/
├── core/            silnik: etapy potoku, obrazy 512x512, ładunek, ataki, metryki, sesje, raport PDF
│   └── checkpoints/ wagi ataków DL (dl_regen, dl_adv)
├── plugins/         kontrakt base_plugin.py, szablon plugin_template.py, wtyczki bazowe
├── gui/             interfejs graficzny (7 zakładek, wyłącznie localhost)
├── cli/             interfejs wiersza poleceń
├── src/             domyślny obraz nośny example.png i logo logo.png
├── docs/            opisy 9 algorytmów: teoria, pseudokod, decyzje, ocena na 100 obrazach (spis: docs/README.md)
├── workspace/       stan aplikacji: datasets/, payloads/, plugins/, presets/, uploads/, current/, previous/, saved/, logs/
├── test.py          szybka kontrola kontraktu jednej wtyczki
└── test_plugin.py   pełna weryfikacja wtyczki przed wczytaniem do workspace/plugins/
```

## Algorytmy

| Klucz | Nazwa | Domena | Ślepa | Źródło |
|---|---|---|---|---|
| `lsb` | LSB (punkt odniesienia, kruchy) | przestrzenna | tak | Bamatraf i in., ICCAIE 2010 |
| `dct` | DCT-RDH | DCT | tak | Chang i in., Information Sciences 2007 |
| `dwt` | DWT | DWT | tak | Kundur, Hatzinakos, ICASSP 1998 |
| `dwt_dct` | DWT-DCT | DWT-DCT | nie | Singh, Multimedia Tools and Applications 2017 |
| `dwt_svd` | DWT-SVD | DWT-SVD | tak | Lai, Tsai, IEEE TIM 2010 |
| `hidden` | HiDDeN (tylko profil A) | DL | tak | Zhu i in., ECCV 2018 |
| `dct_stdm` | DCT-STDM (wtyczka użytkownika) | DCT | tak | Chen, Wornell, IEEE Trans. Inf. Theory 2001 |
| `dwthaar_svd` | DWT-Haar-SVD (wtyczka użytkownika, demonstracja: `extract` zgłasza błąd) | DWT-SVD | nie | Lai, Tsai, IEEE TIM 2010 |
| `cocoa` | COCOA (wtyczka użytkownika, znak widoczny) | DWT | nie | Tsai, JVCIR 2009 |

Wtyczki bazowe leżą w `plugins/`, wtyczki użytkownika w `workspace/plugins/`. Docstring każdej wtyczki opisuje mapowanie pseudokodu artykułu na metody, kalibrację siły i odstępstwa od artykułu, a pełny opis z pseudokodem i wynikami zawiera katalog `docs/` (plik na algorytm). Wtyczka DWT-Haar-SVD osadza znak, ale jej ekstrakcja wymaga kluczy zależnych od ładunku i w silniku zawsze zgłasza błąd (`docs/09_DWT_Haar_SVD.md`), więc nie należy jej dodawać do badań. Wtyczki nieślepe odczytują znak z udziałem oryginalnego nośnika.

Profile ładunku: **A** – 1024 bity (logo binarne 32x32), **B** – 4096 bitów (logo binarne 64x64). Ładunek pochodzi z logo (`--payload logo`), z generatora bitów z ziarnem (`--payload random --seed 42`) albo z podpisu tekstowego (`--payload signature --text "<tekst>"`): pierwsze `L ∈ {32, 64, 128, 256}` bitów SHA3-256 tekstu (Unicode NFC, `--signature-bits`, domyślnie 64) powtórzone `r = N / L` razy na nośniku profilu i dekodowane głosowaniem większościowym. Podpis jest potwierdzony, gdy odległość Hamminga po głosowaniu nie przekracza progu dwumianowego `τ_L` (6/19/46/102 bity dla `L` = 32/64/128/256), a odczytany dokładnie przy odległości 0. Wtyczki w skali szarości dostają kanał Y obrazu (pomost YCbCr), a obraz ze znakiem powstaje po scaleniu Y' z kanałami Cb i Cr.

## Ataki

| Atak | Parametry (domyślnie) |
|---|---|
| `jpeg` | `quality` 1–100 (75) |
| `gaussian_noise` | `sigma` 0–50 (5), `seed` |
| `salt_pepper` | `amount` 0–1 (0,01), `seed` |
| `gaussian_blur` | `kernel` nieparzysty 1–31 (3) |
| `median` | `kernel` nieparzysty 1–31 (3) |
| `rotation` | `angle` −180…180 (5), `oracle_resync` |
| `scaling` | `factor` 0,1–2 (0,5) |
| `cropping` | `fraction` 0–1 (0,1) albo obszar `x`, `y`, `width`, `height`; `oracle_resync` |
| `dl_regen` | `quality` 1–8 (3) – regeneracja kodekiem bmshj2018-factorized |
| `dl_adv` | `epsilon` 0–8 (4) – perturbacja luminancji wyuczonego generatora z budżetem L∞ |

Parametry podaje się po dwukropku (`jpeg:quality=50`), kaskadę łączy się znakiem `+` (`gaussian_noise:sigma=5+median`), a zakres wartości zapisuje jako `start..stop..step` (`jpeg:quality=10..90..10`). Ataki DL wymagają `torch`; osiem ataków klasycznych działa bez niego.

## GUI

```bash
python -m streamlit run gui/app.py     # http://localhost:8501
```

| Zakładka | Rola | Odpowiednik w CLI |
|---|---|---|
| Menu | założenia protokołu, wtyczki, metryki, wczytanie własnego algorytmu | `plugins`, `import --plugin`, `plugins --remove` |
| Osadzanie | nowa analiza: nośniki, ładunek (logo, bity losowe, podpis tekstowy) i obrazy ze znakiem | `embed`, `import`, `logo` |
| Atak | ataki i kaskady na obrazach ze znakiem albo na pliku własnym | `attack`, `attack --file … --output …` |
| Ekstrakcja | odczyt znaku z oceną, weryfikacja podpisu w pliku własnym i raport PDF | `extract`, `extract --file … --output …`, `report --pdf` |
| Lab | planer analiz: analiza pojedyncza, porównanie algorytmów, przebiegi parametru ataku i wtyczki, plan FPR; wczytanie presetu | `run`, `benchmark`, `benchmark --fpr`, `fpr`, `preset list`, `preset run` |
| Analiza | scenariusze wyników, weryfikacja podpisu, raport zbiorczy, zestawienie dwóch sesji | `report`, `report --pdf`, `report --compare` |
| Sesja | stan, zapis, przywracanie, eksport i usuwanie sesji; zapis i usuwanie presetów | `session status`, `save`, `restore`, `export`, `delete`, `clear`, `list`, `preset save`, `preset delete` |

## CLI

```bash
python -m cli.cli_app --help
python -m cli.cli_app plugins          # wtyczki i ich parametry
```

Przykład potoku etap po etapie (każda komenda przetwarza cały katalog etapu poprzedniego w `workspace/current/`):

```bash
python -m cli.cli_app embed src/example.png -p dct -p dwt_dct:alpha=0.3 --logo src/logo.png
python -m cli.cli_app attack -a jpeg:quality=50 -a "gaussian_noise:sigma=5+median"
python -m cli.cli_app extract
python -m cli.cli_app report
python -m cli.cli_app session save przyklad
```

Te same etapy jedną komendą oraz badanie statystyczne folderu z planem FPR:

```bash
python -m cli.cli_app run src/example.png -p dct -p dwt_dct:alpha=0.3 --logo src/logo.png -a jpeg:quality=50
python -m cli.cli_app benchmark workspace/datasets/bows2_100 -p lsb -p dct -p dwt -p dwt_dct -p dwt_svd -a jpeg -a gaussian_noise -a median --payload random --seed 42 --fpr
python -m cli.cli_app report --pdf raport.pdf
```

Podpis tekstowy SHA3 (64 bity, 16 kopii na nośniku profilu A) i jego weryfikacja w pliku własnym:

```bash
python -m cli.cli_app run src/example.png -p dwt_svd --payload signature --text "WMBench 2026" -a jpeg
python -m cli.cli_app extract --file obraz.png -p dwt_svd --profile A --text "WMBench 2026" --output wynik/
```

Presety analizy (`workspace/presets/<nazwa>.json`) zapisują pełny plan: źródło, profil, ładunek, wtyczki i ataki z zakresami:

```bash
python -m cli.cli_app preset list
python -m cli.cli_app preset run classic_A_compare
```

## Badanie statystyczne na 100 obrazach

Wydanie zawiera presety badania statystycznego na zbiorze `bows2_100` oraz sesji pokazowej na 5 obrazach `classic`; wtyczka DCT-STDM, logo `verified_badge_32.png` i wagi DL są już na miejscu. Każda sesja powstaje presetem o tej samej nazwie, trafia do `workspace/saved/` i do raportu PDF:

```bash
mkdir -p raporty
for name in bows100_A_compare_all7_logo bows100_B_compare_classic6_logo bows100_A_attack-sweep_robust4_logo \
            bows100_A_plugin-sweep_stdm-svd-dwtdct_logo bows100_A_fpr_all7_rand42 bows100_A_fpr_all7_sha3L64 \
            classic5_A_compare_all7_logo; do
  python -m cli.cli_app preset run "$name"
  python -m cli.cli_app session save "$name" --overwrite
  python -m cli.cli_app report --session "$name" --pdf "raporty/$name.pdf"
done
```

Siedem sesji zajmuje ok. 14 GB; z atakami DL na GPU RTX 3050 przebieg trwa ok. 67 min (na CPU dłużej). Zestawienie Profilu A i B: `python -m cli.cli_app report --session bows100_A_compare_all7_logo --compare bows100_B_compare_classic6_logo`.

## Sesja robocza

Nowa analiza przenosi bieżącą sesję z `workspace/current/` do `workspace/previous/`. Sesja zawiera katalogi `0_cover/`, `1_embedded/`, `2_attacked/` i `3_extracted/`, plik `manifest.json` (parametry i środowisko), `results.csv` (wiersz na obraz × wtyczka × atak), po planie FPR – `fpr_results.csv`, a w trybie ładunku `signature` – `signature_results.csv` (weryfikacja podpisu na obrazach ze znakiem i fałszywa weryfikacja na obrazach bez znaku). Sesje zapisane trafiają do `workspace/saved/<nazwa>/`, presety analizy do `workspace/presets/`, obrazy wczytane z dysku do `workspace/uploads/` (sprowadzone do 512x512), logo do `workspace/payloads/`, a błędy silnika i wtyczek do `workspace/logs/app_errors.jsonl`.

Wydanie zawiera sesje niezapisane z chwili budowy: `current/` i `previous/` (podgląd w zakładkach Analiza i Sesja, `python -m cli.cli_app session status`, `python -m cli.cli_app report --session previous`). Sesję warto zapisać (`session save <nazwa>`) przed pierwszą nową analizą, bo ta przenosi `current/` do `previous/` i usuwa starszą sesję z `previous/`.

## Zbiory danych

| Folder | Zawartość |
|---|---|
| `workspace/datasets/classic/` | 5 obrazów testowych USC-SIPI (splash, mandrill, airplane, sailboat, peppers) |
| `workspace/datasets/bows2_100/` | 100 obrazów BOWS2 – zbiór testowy badań statystycznych |
| `workspace/datasets/BOWS2/cover/` | 10 000 obrazów BOWS2 (PPM) |
| `workspace/datasets/coco9k/` | 9000 obrazów COCO train2017 – dane treningowe modeli DL |

Obrazy, wagi Meta HiDDeN (`hidden_replicate.pth`, licencja CC-BY-NC 4.0) i wagi kodeka CompressAI (`core/checkpoints/bmshj2018-factorized-prior-*.pth.tar`) podlegają licencjom ich źródeł. Wagi są sprawdzane sumą SHA-256 przy pierwszym ładowaniu.

## Własny algorytm

1. Skopiuj `plugins/plugin_template.py` jako `<klucz>_plugin.py` i zastąp kroki algorytmu; kontrakt opisuje `plugins/base_plugin.py`.
2. Skalibruj siłę: `python test.py --plugin <klucz>_plugin.py --psnr-range 39 41`.
3. Wczytaj plik w zakładce Menu („Załaduj swój algorytm”) albo komendą `python -m cli.cli_app import --plugin <klucz>_plugin.py`. Przed przyjęciem do `workspace/plugins/` plik przechodzi `test_plugin.py` (skan statyczny, kontrakt, pełny potok silnika z 8 atakami klasycznymi).

## Licencja

MIT (`LICENSE`).
