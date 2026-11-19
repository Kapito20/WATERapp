# WATERapp (WMBench-ET)

Środowisko do porównywania klasycznych metod cyfrowego znakowania wodnego obrazów. Wykonuje osadzanie, ataki, ekstrakcję i ocenę (PSNR, SSIM, BER, NCC, czasy) na obrazach 512x512. Wyniki trafiają do `results.csv`. Ten sam silnik (`core/engine.py`) obsługują CLI (Typer) i GUI (Streamlit).

| Klucz | Metoda | Źródło |
|---|---|---|
| `lsb` | LSB w 3. i 4. bicie (punkt odniesienia) | Bamatraf i in., ICCAIE 2010 |
| `dct` | ciągi zer skwantowanych współczynników DCT | Chang i in., Information Sciences 2007 |
| `dwt` | kwantyzacja środkowego współczynnika trójki DWT | Kundur, Hatzinakos, ICASSP 1998 |
| `dwt_dct` | modulacja współczynników DCT aproksymacji DWT (nieślepa) | Singh, Multimedia Tools and Applications 2017 |
| `dwt_svd` | QIM największej wartości osobliwej bloków LH/HL | Lai, Tsai, IEEE TIM 2010 |

Odstępstwa od artykułów opisuje docstring każdej wtyczki w `plugins/classic/`.

## Instalacja

Wymagany jest Python 3.12. Polecenia uruchamiaj z katalogu głównego repozytorium.

```bash
python3.12 -m venv .venv              # Windows: py -3.12 -m venv .venv
source .venv/bin/activate             # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

Obrazy nośne umieść w `workspace/datasets/<nazwa>/` (katalog nie trafia do repozytorium), np. obrazy testowe USC-SIPI w `workspace/datasets/classic/`. Domyślne logo to `src/logo.png`. Obrazu Lena nie używaj w wynikach: pliki `src/lena_*.png` służą wyłącznie testom.

## CLI

```bash
python -m cli.cli_app --help
python -m cli.cli_app plugins          # wtyczki i ich parametry
```

Komendy: `plugins`, `embed`, `attack`, `extract`, `run`, `benchmark`, `report`, `session status|save|clear|list`. Parametry wtyczki i ataku podaje się po dwukropku (`dct:quant_scale=1.0`, `jpeg:quality=50`), a kaskadę ataków łączy się znakiem `+`. Opcje `--plugin` i `--attack` można powtarzać. Dostępne ataki: `jpeg`, `gaussian_noise`, `salt_pepper`, `gaussian_blur`, `median`, `rotation`, `scaling`, `cropping`.

Jeśli konsola Windows zgłasza `UnicodeEncodeError` (np. Git Bash ze stroną kodową cp1252), ustaw `PYTHONUTF8=1`.

## GUI

```bash
python -m streamlit run gui/app.py     # http://localhost:8501
```

| Zakładka | Odpowiednik w CLI |
|---|---|
| Home | `session status`, `session save`, `session clear`, `session list`, `plugins` |
| Embedding | `embed` |
| Attacks | `attack` |
| Extraction | `extract` |
| Lab | `run` |
| Dashboard | `benchmark`, `report` |

## Przykład pełnego potoku

Każdy etap to osobna komenda. Każda komenda przetwarza cały katalog etapu poprzedniego w `workspace/current/`.

```bash
# 1. Osadzenie logo 32x32 (profil A, 1024 bity) dwiema wtyczkami; czyści workspace/current/
python -m cli.cli_app embed src/example.png -p dct -p dwt_dct:alpha=0.3 --logo src/logo.png

# 2. Ataki: JPEG Q=50 oraz kaskada szum gaussowski + mediana
python -m cli.cli_app attack -a jpeg:quality=50 -a "gaussian_noise:sigma=5+median"

# 3. Ekstrakcja z oceną: obrazy ze znakiem (wariant none) i zaatakowane -> results.csv
python -m cli.cli_app extract

# 4. Podgląd, raport i zapis sesji w workspace/saved/przyklad/
python -m cli.cli_app session status
python -m cli.cli_app report
python -m cli.cli_app session save przyklad
```

Te same metryki (poza czasami) da jedna komenda:

```bash
python -m cli.cli_app run src/example.png -p dct -p dwt_dct:alpha=0.3 --logo src/logo.png -a jpeg:quality=50 -a "gaussian_noise:sigma=5+median"
```

Analiza statystyczna folderu (domyślnie ładunek `random`, ziarno 42) z raportem średnia ± odchylenie standardowe (n):

```bash
python -m cli.cli_app benchmark workspace/datasets/classic -p lsb -p dct -p dwt -p dwt_dct -p dwt_svd -a jpeg -a gaussian_noise -a salt_pepper -a gaussian_blur -a median -a rotation -a scaling -a cropping
```

Sesja robocza `workspace/current/` zawiera katalogi `0_cover/`, `1_embedded/`, `2_attacked/` i `3_extracted/` oraz pliki `manifest.json` (parametry, środowisko) i `results.csv` (16 kolumn).

## Dodatek D3: HiDDeN-64

Wtyczka `hidden` (`plugins/deep_learning/hidden_plugin.py`) to sieć HiDDeN (Zhu i in., ECCV 2018) w wariancie 64 bity na kafel 128x128. Obraz 512x512 to 16 kafli, czyli 1024 bity (wyłącznie profil A). Domyślne wagi `plugins/deep_learning/checkpoints/hidden64.pt` są w repozytorium, a inferencja działa na CPU. Wyniki raportuj w osobnej sesji, niezależnie od metod klasycznych.

Trening od nowa wymaga folderu kolorowych obrazów (projekt: 9000 obrazów COCO train2017 w `workspace/datasets/coco9k/`). Na GPU NVIDIA zainstaluj torch z CUDA, np. `pip install --force-reinstall --no-deps torch==2.15.0+cu132 torchvision==0.29.2+cu132 --index-url https://download.pytorch.org/whl/cu132`.

```bash
python -m training.train_hidden --data workspace/datasets/coco9k            # 400 epok, checkpoint i stan po każdej epoce
python -m training.train_hidden --data workspace/datasets/coco9k --resume   # kontynuacja po przerwaniu (Ctrl+C)
python test.py --plugin plugins/deep_learning/hidden_plugin.py --profile A --psnr-range 39 41
python -m cli.cli_app benchmark workspace/datasets/classic -p hidden -a jpeg -a gaussian_noise -a salt_pepper -a gaussian_blur -a median -a rotation -a scaling -a cropping
```

## Testy

```bash
pytest tests/
python test.py --plugin plugins/classic/dct_plugin.py --psnr-range 39 41
python agents/tool/check_plugins.py --calibration      # test.py dla wszystkich wtyczek, profile A i B
```

## Licencja

MIT (`LICENSE`).
