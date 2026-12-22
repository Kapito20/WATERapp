# WATERapp (WMBench-ET)

Lokalne środowisko do powtarzalnego porównywania metod cyfrowego znakowania wodnego obrazów według jednego protokołu: osadzenie znaku, opcjonalny atak (lub kaskada ataków), ekstrakcja i ocena. Mierzy niewidoczność (PSNR, SSIM), odporność (BER, NCC), jakość obrazu po ataku, czasy `embed()` i `extract()` oraz – w osobnym planie – odsetek fałszywych alarmów (FPR) na obrazach bez znaku. Wynik dotyczy pojedynczego obrazu albo folderu obrazów (średnia ± odchylenie standardowe, 95% przedział ufności, `n`).

Ten sam silnik (`core/engine.py`) obsługują GUI (Streamlit, 7 zakładek) i CLI (Typer). Każdy etap (`embed`, `attack`, `extract`) można uruchomić osobno w obu interfejsach. Aplikacja działa w jednym procesie, bez serwera HTTP i bazy danych: stan to wyłącznie pliki w `workspace/`.

## Spis treści

1. [Algorytmy](#algorytmy)
2. [Instalacja](#instalacja)
3. [Dane wejściowe](#dane-wejściowe)
4. [Wagi modeli DL](#wagi-modeli-dl)
5. [GUI](#gui)
6. [CLI](#cli)
7. [Ataki](#ataki)
8. [Sesja robocza i pliki wyników](#sesja-robocza-i-pliki-wyników)
9. [Metryki i progi](#metryki-i-progi)
10. [Raport PDF](#raport-pdf)
11. [Własne wtyczki](#własne-wtyczki)
12. [Odtworzenie benchmarku na 100 obrazach](#odtworzenie-benchmarku-na-100-obrazach)
13. [HiDDeN](#hidden)
14. [Testy i narzędzia deweloperskie](#testy-i-narzędzia-deweloperskie)
15. [Licencja](#licencja)

## Algorytmy

| Klucz | Nazwa | Domena | Ślepa | Profile | Źródło |
|---|---|---|---|---|---|
| `lsb` | LSB (punkt odniesienia, kruchy) | przestrzenna | tak | A, B | Bamatraf i in., ICCAIE 2010 |
| `dct` | DCT-RDH (kruchy, odwracalny) | DCT | tak | A, B | Chang i in., Information Sciences 2007 |
| `dwt` | DWT | DWT | tak | A, B | Kundur, Hatzinakos, ICASSP 1998 |
| `dwt_dct` | DWT-DCT | DWT-DCT | nie | A, B | Singh, Multimedia Tools and Applications 2017 |
| `dwt_svd` | CCQ-SVD | DWT-SVD | tak | A, B | Lai, Tsai, IEEE TIM 2010 |
| `dct_stdm` | DCT-STDM (wtyczka użytkownika) | DCT | tak | A, B | Chen, Wornell, IEEE Trans. Inf. Theory 2001 |
| `nblind_dwt_svd` | nBLIND-DWT-SVD (wtyczka użytkownika, wariant najbliższy artykułowi) | DWT-SVD | nie | A, B | Jane, Elbaşı, İlk, JART 2014 |
| `cocoa` | COCOA (wtyczka użytkownika, znak widoczny) | DWT | nie | A, B | Tsai, J. Vis. Commun. Image Represent. 2009 |
| `hidden` | HiDDeN (sieć neuronowa) | DL | tak | A | Zhu i in., ECCV 2018 |

Wtyczki bazowe leżą w `plugins/classic/` i `plugins/deep_learning/`, wtyczki użytkownika (DCT-STDM, nBLIND-DWT-SVD, COCOA) w `workspace/plugins/` (katalog spoza Gita; DCT-STDM opracował zewnętrzny autor wyłącznie na podstawie kontraktu wtyczki i jest dołączana do wydania WMBench). COCOA osadza znak widoczny i pokazuje modularność aplikacji: tabele i wykresy oznaczają ją dopiskiem „(znak widoczny)”, a frontiera Pareto jej nie obejmuje. Docstring każdej wtyczki opisuje mapowanie równań artykułu na metody, kalibrację siły i odstępstwa od artykułu. Wtyczki nieślepe (`is_blind=False`) odczytują znak z udziałem oryginalnego nośnika.

Domyślna siła wtyczek daje PSNR 40 ± 1 dB na `src/example.png`, więc odporność porównuje się przy zbliżonej niewidoczności. Wyjątki to LSB (stała siła, ok. 58 dB) i COCOA (znak widoczny, ok. 31 dB). Lista wtyczek z parametrami i źródłem (`bazowa` / `użytkownika`): `python -m cli.cli_app plugins`.

## Instalacja

Wymagany jest Python 3.12. Polecenia uruchamiaj z katalogu głównego repozytorium.

```bash
python3.12 -m venv .venv              # Windows: py -3.12 -m venv .venv
source .venv/bin/activate             # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

Na Ubuntu moduły `venv` i `tkinter` (okna wyboru plików w GUI) są osobnymi pakietami systemowymi, więc przed utworzeniem `.venv` uruchom `sudo apt install python3.12-venv python3-tk`. GUI nie instaluje pakietów systemowych: bez `python3-tk` okno wyboru pliku wyświetla to polecenie (zob. [GUI](#gui)).

`requirements.txt` jest jedynym źródłem listy i wersji zależności. Osiem ataków klasycznych i pięć wtyczek klasycznych działa bez `torch` (import leniwy tylko w modułach DL). Ataki DL i HiDDeN działają na CPU; ataki DL korzystają z GPU automatycznie, gdy `torch.cuda.is_available()`. Na GPU NVIDIA zainstaluj `torch` z CUDA, np.:

```bash
pip install --force-reinstall --no-deps torch==2.15.0+cu132 torchvision==0.29.2+cu132 --index-url https://download.pytorch.org/whl/cu132
```

Jeśli konsola Windows zgłasza `UnicodeEncodeError` (np. Git Bash ze stroną kodową cp1252), ustaw `PYTHONUTF8=1`.

## Dane wejściowe

**Reguła 512×512.** Każdy obraz nośny jest sprowadzany do `512 x 512` bez zmiany proporcji treści: obraz o obu bokach ≥ 512 – środkowy kadr bez skalowania; krótszy bok < 512 – powiększenie (`cv2.INTER_LINEAR`) do krótszego boku 512 i kadr środkowy; obraz 512×512 bez zmian. Tę samą regułę stosuje import plików z dysku (opcjonalnie dla obszaru `x,y,width,height` obrazu pierwotnego) i atak `cropping` z obszarem.

**Pomost YCbCr.** Wtyczki w skali szarości (wszystkie poza HiDDeN) dostają kanał luminancji `Y` (BT.601, 8 bitów) o kształcie `(512, 512)`. Obraz ze znakiem powstaje addytywnie: `RGB + δY`, `δY = Y' − Y` (bez ponownej kwantyzacji `Cb`, `Cr`), z korektą pikseli poza gamą RGB, więc scalony obraz ma dokładnie `Y = Y'`. HiDDeN pracuje na RGB. Obrazy etapów są zapisywane wyłącznie jako PNG.

**Profile ładunku.**

| Profil | Bity | Logo | bpp |
|---|---|---|---|
| A (główny profil porównawczy) | 1024 | 32×32 | 0,0039 |
| B (wysoka pojemność) | 4096 | 64×64 | 0,0156 |

**Źródło bitów** (`--payload`):

| Tryb | Zastosowanie | Definicja |
|---|---|---|
| `logo` | analiza pojedyncza, prezentacja wizualna (domyślny w `embed` i `run`) | plik `--logo` (domyślnie `src/logo.png`) binaryzowany progiem Otsu, dopełniony do kwadratu, skalowany do boku profilu |
| `random` | analiza statystyczna, plan FPR (domyślny w `benchmark` i `fpr`) | bity z `np.random.default_rng([seed, crc32(nazwa_obrazu)])`, `--seed` domyślnie 42 |
| `signature` | podpis tekstowy z weryfikacją | pierwsze `L ∈ {32, 64, 128, 256}` bitów SHA3-256 tekstu `--text` (Unicode NFC), powtórzone `r = N / L` razy na nośniku profilu A lub B i dekodowane głosowaniem większościowym |

W trybie `random` każdy obraz ma inny ładunek, ale ten sam dla wszystkich algorytmów. Logo wielotonowe, którego próg Otsu nie oddziela rysunku, przygotowuje komenda `logo` (stały próg, odwrócenie).

**Zbiory obrazów** (`workspace/datasets/`, poza Gitem; dołączone do wydania WMBench):

| Folder | Zawartość |
|---|---|
| `classic/` | 5 kolorowych obrazów testowych USC-SIPI 512×512 (4.2.01 splash, 4.2.03 mandrill, 4.2.05 airplane, 4.2.06 sailboat, 4.2.07 peppers) – prezentacja jakościowa |
| `BOWS2/cover/` | 10 000 obrazów BOWS2 512×512 (9998 plików RGB `.ppm` i 2 szare `.pgm`); reguła 512×512 ich nie zmienia; źródło: [Reproducible Signal Processing, TU Dresden](https://dud.inf.tu-dresden.de/~westfeld/rsp/rsp.html), archiwa barwne `bows2-1c`, `bows2-2c` i `bows2-3c` (tam z rozszerzeniem `.pnm`) |
| `bows2_100/` | zbiór testowy badań statystycznych: pierwsze 100 nazw `BOWS2/cover/` w kolejności `sorted()`, wszystkie barwne (`.ppm`) |
| `coco9k/` | 9000 obrazów COCO train2017 – wyłącznie trening modeli DL |

Zbiór `bows2_100/` jest rozłączny z danymi ataku `dl_adv`: walidacja i trening generatora używały wyłącznie pozostałych 9900 obrazów BOWS2 i `coco9k` (rozłączność sprawdzana po nazwach i SHA-256). Odtworzenie podzbioru z pełnej kopii BOWS2:

```bash
python -c "import os, shutil; src = 'workspace/datasets/BOWS2/cover'; dst = 'workspace/datasets/bows2_100'; os.makedirs(dst, exist_ok=True); [shutil.copy2(os.path.join(src, n), dst) for n in sorted(os.listdir(src))[:100]]"
```

Obrazu Lena nie używaj w wynikach: pliki `src/lena_*.png` służą wyłącznie testom.

## Wagi modeli DL

Wagi ataków DL są sprawdzane sumą SHA-256 przy pierwszym ładowaniu (niezgodna suma → `ValueError`). Wtyczka HiDDeN sprawdza pełną sumę SHA-256 pliku `hidden_replicate.pth` przed `torch.load` (niezgodna suma → `ValueError` z sumą oczekiwaną, otrzymaną i adresem pobrania), a następnie zgodność parametrów checkpointu z architekturą; `hidden64.pt` powstaje z treningu lokalnego i nie ma stałej sumy. Brak pliku wag zgłasza czytelny błąd dopiero przy wywołaniu ataku DL lub wtyczki HiDDeN i nie blokuje metod klasycznych.

| Plik | Użycie | W repozytorium | Źródło i licencja |
|---|---|---|---|
| `plugins/deep_learning/checkpoints/hidden_replicate.pth` | wtyczka `hidden` (domyślne wagi) | nie | Meta, [facebookresearch/stable_signature](https://github.com/facebookresearch/stable_signature/tree/main/hidden), CC-BY-NC 4.0 |
| `plugins/deep_learning/checkpoints/hidden64.pt` | wtyczka `hidden`, wagi własne (`checkpoint=hidden64.pt`) | tak | trening `training/train_hidden.py` |
| `core/checkpoints/bmshj2018-factorized-prior-<q>-<prefiks>.pth.tar` | atak `dl_regen` (`quality = q`, 1–8) | nie | model zoo CompressAI (Ballé i in. 2018), licencja źródła |
| `core/checkpoints/dl_adv_generator.pt` | atak `dl_adv` | tak | trening `training/adversarial_env.py` |

Sumy SHA-256:

| Plik | SHA-256 |
|---|---|
| `hidden_replicate.pth` | `5a83d4d5c85f6d58abef7d1083d559dae1eb9171bf63ca0e0c13016fd4741443` |
| `bmshj2018-factorized-prior-1-446d5c7f.pth.tar` | `446d5c7f56d4d5108dc7fb2532cbe45bbf2e78f1778384b04526a8fcd641f5c5` |
| `bmshj2018-factorized-prior-2-87279a02.pth.tar` | `87279a02c94e25e4f20ed6ac4b451f729d84cffe4966090b2076cf6989fb0d08` |
| `bmshj2018-factorized-prior-3-5c6f152b.pth.tar` | `5c6f152b2597de5e0f9143e8173d8c0529310aec523d07e9e9ced96825621d82` |
| `bmshj2018-factorized-prior-4-1ed4405a.pth.tar` | `1ed4405a126e2b9eec3ee82cbc443738c0547c7ea1389204d607273257cf769d` |
| `bmshj2018-factorized-prior-5-866ba797.pth.tar` | `866ba797185ecdc85f8999f1476f99ef427f98faffb2da94a66c9b92a0a95d89` |
| `bmshj2018-factorized-prior-6-9b02ea3a.pth.tar` | `9b02ea3a9a85544d07ba82777dfedc9c36d6f12fba91603004c207b673d826ff` |
| `bmshj2018-factorized-prior-7-6dfd6734.pth.tar` | `6dfd6734f875c4334079fa9511f795f5dc097e9c3d81cb2f06527068da5ed6f0` |
| `bmshj2018-factorized-prior-8-5232faa3.pth.tar` | `5232faa3d90d29dc8dfe49fef3efca12ca1013adc127a7f473fd6156c758f58a` |
| `dl_adv_generator.pt` | `901a3258d9b7425c631310684b3c25c77304b1a2a6f56885a7cec14c62d0082f` |

Pobranie i weryfikacja (wystarczy poziom `quality` używany w badaniu; benchmark używa `dl_regen` 3):

```bash
curl -L -o plugins/deep_learning/checkpoints/hidden_replicate.pth https://dl.fbaipublicfiles.com/ssl_watermarking/hidden_replicate.pth
for f in 1-446d5c7f 2-87279a02 3-5c6f152b 4-1ed4405a 5-866ba797 6-9b02ea3a 7-6dfd6734 8-5232faa3; do
  curl -L -o core/checkpoints/bmshj2018-factorized-prior-$f.pth.tar https://compressai.s3.amazonaws.com/models/v1/bmshj2018-factorized-prior-$f.pth.tar
done
sha256sum plugins/deep_learning/checkpoints/*.pth core/checkpoints/*.pth.tar core/checkpoints/*.pt
```

W PowerShell sumę pokazuje `Get-FileHash -Algorithm SHA256 <plik>`. Pełne sumy są też stałymi w kodzie: `core/dl_attacks.py` (`REGEN_CHECKPOINTS`, `ADV_GENERATOR_SHA256`) i `plugins/deep_learning/hidden_plugin.py` (`CHECKPOINT_SHA256`).

## GUI

```bash
python -m streamlit run gui/app.py     # http://localhost:8501
```

Serwer nasłuchuje wyłącznie na `localhost`. Konfiguracja `gui/.streamlit/config.toml` (czytana obok skryptu niezależnie od katalogu roboczego) ustawia ciemny motyw i wyłącza monit o e-mail, zbieranie statystyk oraz komunikat powitalny, więc aplikacja startuje bez pytań; wyłącza też „magic” Streamlit, więc samodzielne wyrażenie w skrypcie strony nie pojawia się na stronie jako tekst. Okna wyboru plików (wczytanie pliku, „Zapisz jako”, wybór folderu) korzystają z `tkinter` z biblioteki standardowej Pythona: na Windows to okna Eksploratora, na Ubuntu okna Tk. Naraz otwarte jest jedno okno: kliknięcie przy otwartym oknie (także z innej karty przeglądarki) wyświetla ostrzeżenie, a wybór pliku albo zamknięcie okna zwalnia przycisk. GUI nie instaluje pakietów systemowych ani nie podnosi uprawnień (bez `sudo`, `pkexec`, `apt-get`): gdy brakuje `tkinter`, kliknięcie przycisku okna wyświetla polecenie instalacji do wykonania samodzielnie, na Ubuntu `sudo apt install python3-tk`, a na Windows instalator python.org z opcją „tcl/tk and IDLE”. Każde kliknięcie ponawia import `tkinter`, więc po ręcznej instalacji nie trzeba restartować GUI. Każda zakładka pokazuje odpowiadające jej komendy CLI.

| Zakładka | Rola | Odpowiednik w CLI |
|---|---|---|
| Menu | opis protokołu, kafelki algorytmów, metryk i testu FPR; wczytanie i usunięcie własnego algorytmu | `plugins`, `import --plugin`, `plugins --remove` |
| Osadzanie | nowa analiza: wybór nośnika (także z dysku, z zaznaczeniem obszaru), ładunku i wtyczek; obrazy ze znakiem, mapa różnic | `embed`, `import`, `import --region`, `logo` |
| Atak | ataki i kaskady na obrazach ze znakiem sesji albo na pliku własnym; podgląd kroków kaskady | `attack`, `attack --file … --output …` |
| Ekstrakcja | odczyt znaku z oceną (`results.csv`), odczyt z pliku własnego, eksport PDF | `extract`, `extract --file … --output …`, `report --pdf` |
| Lab | planer analiz: analiza pojedyncza, porównanie algorytmów, przebieg parametru ataku, przebieg parametru wtyczki, analiza FPR; wczytanie presetu | `run`, `benchmark`, `benchmark --fpr`, `fpr`, `preset list`, `preset run` |
| Analiza | podgląd wyników sesji bez wywołań silnika: raport zbiorczy, scenariusze i wykresy, zestawienie z drugą sesją, eksport PDF | `report`, `report --pdf`, `report --compare` |
| Sesja | stan slotów, zapis, przywracanie, eksport (katalog lub ZIP), usuwanie i czyszczenie sesji; zapis i usuwanie presetów | `session status`, `save`, `restore`, `export`, `delete`, `clear`, `list`, `preset save`, `preset delete` |

Podglądy GUI (mapa różnic, kroki kaskady, podgląd sprowadzenia do 512×512) i okna Eksploratora nie mają odpowiednika w CLI: CLI przyjmuje ścieżki plików.

## CLI

```bash
python -m cli.cli_app --help
python -m cli.cli_app <komenda> --help
```

| Komenda | Działanie |
|---|---|
| `plugins [--remove <klucz>]` | lista wtyczek z `PLUGIN_CONFIG` i źródłem; `--remove` usuwa wtyczkę użytkownika |
| `embed <obraz\|folder> -p … [--profile] [--payload] [--logo] [--seed] [--text] [--signature-bits]` | etap `embed` – nowa analiza w `workspace/current/` |
| `attack -a … [--file <plik> --output <folder>]` | etap `attack` na obrazach z `1_embedded/`; z `--file` atak na pliku własnym bez zmiany sesji |
| `extract [--file <plik> -p … --profile … [--cover] [--logo \| --text] [--signature-bits] --output <folder>]` | etap `extract` z oceną → `results.csv`; z `--file` odczyt znaku z pliku własnego |
| `run <obraz> -p … [-a …] [opcje ładunku]` | analiza pojedyncza: `embed → attack → extract` jedną komendą |
| `benchmark <folder> -p … [-a …] [opcje ładunku] [--fpr]` | analiza statystyczna folderu z raportem zbiorczym; `--fpr` dołącza plan FPR na tych samych nośnikach (`TPR@FPR`) |
| `fpr <folder> -p … [opcje ładunku]` | plan FPR jako nowa analiza na nieznakowanych obrazach → `fpr_results.csv` |
| `report [--session <slot>] [--pdf <plik>] [--compare <slot 2>]` | raport zbiorczy (i tabele FPR), raport PDF albo zestawienie dwóch sesji |
| `import <plik>... [--logo]` | obrazy do `workspace/uploads/` (reguła 512×512), logo do `workspace/payloads/` bez zmiany rozmiaru |
| `import <folder>` | folder obrazów do `workspace/uploads/<nazwa>/` jako zbiór analizy zbiorczej (podfoldery pomijane) |
| `import <plik> --region x,y,width,height` | obszar obrazu pierwotnego sprowadzany do 512×512 (jeden plik obrazu) |
| `import <plik>_plugin.py... --plugin` | wtyczki użytkownika po zaliczeniu `test_plugin.py` → `workspace/plugins/` |
| `logo <plik> [--profile A\|B] [--threshold 0..254] [--invert]` | logo czarno-białe w rozmiarze profilu → `workspace/payloads/<nazwa>_<profil>.png` z podglądem w terminalu |
| `session status\|list\|save <nazwa> [--overwrite]\|restore <previous\|nazwa>\|export <slot> --output <folder> [--zip]\|delete <nazwa>\|clear` | sesje robocze |
| `preset list\|save <nazwa> …\|delete <nazwa>\|run <nazwa>` | presety analizy w `workspace/presets/` |

Opcje ładunku: `--profile A|B` (domyślnie A), `--payload logo|random|signature` (domyślnie `logo` w `embed` i `run`, `random` w `benchmark` i `fpr`), `--logo <plik>`, `--seed <int>` (domyślnie 42), `--text "<tekst>"` i `--signature-bits 32|64|128|256` (domyślnie 64). `--payload signature` bez `--text` albo `--text` przy innym trybie to błąd parametru.

**Składnia wtyczek i ataków.** Opcje `--plugin`/`-p` i `--attack`/`-a` są powtarzalne. Parametry podaje się po dwukropku, rozdzielone przecinkami (`dwt_dct:alpha=0.3`, `cropping:x=100,y=50,width=300,height=300`). Wtyczkę wskazuje klucz albo ścieżka pliku. Kaskadę ataków łączy znak `+` (`jpeg:quality=50+gaussian_noise:sigma=5`). Zakres `start..stop..step` (z końcem włącznie) daje osobną gałąź wtyczki albo osobny wariant ataku na każdą wartość: `dct_stdm:delta=72..192..30` → 72, 102, 132, 162, 192; `jpeg:quality=10..90..20` → 10, 30, 50, 70, 90; zakres działa także dla ataków DL (`dl_adv:epsilon=1..8..1`).

### Przykłady

Potok etap po etapie (każda komenda przetwarza cały katalog etapu poprzedniego w `workspace/current/`):

```bash
# 1. Osadzenie logo 32x32 (profil A, 1024 bity) dwiema wtyczkami; current/ trafia do previous/
python -m cli.cli_app embed src/example.png -p dwt_svd -p dwt_dct:alpha=0.3 --logo src/logo.png

# 2. Ataki: JPEG Q=50, kaskada szum gaussowski + mediana oraz atak regeneracyjny DL
python -m cli.cli_app attack -a jpeg:quality=50 -a "gaussian_noise:sigma=5+median" -a dl_regen:quality=3

# 3. Ekstrakcja z oceną: wiersze none (bez ataku) i wiersze każdego ataku -> results.csv
python -m cli.cli_app extract

# 4. Podgląd, raport i zapis sesji w workspace/saved/przyklad/
python -m cli.cli_app session status
python -m cli.cli_app report
python -m cli.cli_app session save przyklad
```

Te same etapy jedną komendą:

```bash
python -m cli.cli_app run src/example.png -p dwt_svd -p dwt_dct:alpha=0.3 --logo src/logo.png -a jpeg:quality=50 -a "gaussian_noise:sigma=5+median"
```

Analiza statystyczna folderu (ładunek `random`, ziarno 42) z planem FPR i raportem PDF:

```bash
python -m cli.cli_app benchmark workspace/datasets/classic -p lsb -p dct -p dwt -p dwt_dct -p dwt_svd -a jpeg -a gaussian_noise -a salt_pepper -a gaussian_blur -a median -a rotation -a scaling -a cropping --fpr
python -m cli.cli_app report --pdf raport.pdf
```

Przebieg parametru ataku i kompromis siły osadzania:

```bash
python -m cli.cli_app benchmark workspace/datasets/classic -p dwt -p dwt_svd -a jpeg:quality=10..90..20 -a rotation:angle=1..13..4
python -m cli.cli_app benchmark workspace/datasets/classic -p dwt_svd:delta=22..82..15 -a jpeg -a gaussian_noise
```

Plan FPR bez osadzania (odczyt z obrazów bez znaku) i zestawienie dwóch sesji (np. Profil A wobec B na tym samym zbiorze):

```bash
python -m cli.cli_app fpr workspace/datasets/classic -p dwt -p dwt_svd -p dwt_dct
python -m cli.cli_app report --session sesja_A --compare sesja_B
```

Podpis tekstowy SHA3 (64 bity, 16 kopii na nośniku profilu A) i jego weryfikacja w pliku własnym:

```bash
python -m cli.cli_app run src/example.png -p dwt_svd --payload signature --text "WATERapp 2026" -a jpeg
python -m cli.cli_app extract --file obraz.png -p dwt_svd --profile A --text "WATERapp 2026" --output wynik/
```

Atak i odczyt na pliku własnym jako funkcje (wynik w folderze `--output` jako `<plik>__<atak>-<hash>.png` albo `<plik>__<wtyczka>-<hash>.png`, bez `results.csv` i bez zmiany sesji; BER i NCC tylko z `--logo`, wtyczka nieślepa wymaga `--cover`):

```bash
python -m cli.cli_app attack --file obraz_ze_znakiem.png -a jpeg:quality=60 --output wynik/
python -m cli.cli_app extract --file obraz_ze_znakiem.png -p dwt_dct --profile A --cover nosnik.png --logo src/logo.png --output wynik/
```

Pliki z dysku, logo i sesje:

```bash
python -m cli.cli_app import zdjecie.jpg --region 100,50,600,500   # obszar -> workspace/uploads/zdjecie.png
python -m cli.cli_app import moje_obrazy/                           # -> workspace/uploads/moje_obrazy/
python -m cli.cli_app logo znak.png --profile B --threshold 128 --invert
python -m cli.cli_app session restore previous
python -m cli.cli_app session export przyklad --output D:/eksport --zip
```

## Ataki

| Atak | Parametry (domyślnie) | Rodzina |
|---|---|---|
| `jpeg` | `quality` 1–100 (75) | klasyczny, sygnałowy |
| `gaussian_noise` | `sigma` 0–50 (5), `seed` (42) | klasyczny, sygnałowy |
| `salt_pepper` | `amount` 0–1 (0,01), `seed` (42) | klasyczny, sygnałowy |
| `gaussian_blur` | `kernel` nieparzysty 1–31 (3) | klasyczny, sygnałowy |
| `median` | `kernel` nieparzysty 1–31 (3) | klasyczny, sygnałowy |
| `rotation` | `angle` −180–180° (5), `oracle_resync` (`false`) | klasyczny, geometryczny |
| `scaling` | `factor` 0,1–2 (0,5) – skalowanie i powrót do 512×512 | klasyczny, geometryczny |
| `cropping` | `fraction` 0–1 (0,1) albo obszar `x`, `y`, `width`, `height`; `oracle_resync` (`false`) | klasyczny, geometryczny |
| `dl_regen` | `quality` 1–8 (3) – regeneracja kodekiem `bmshj2018-factorized` (Regen-VAE wg WAVES) | DL |
| `dl_adv` | `epsilon` 0–8 (4) – perturbacja luminancji z budżetem L∞ z wyuczonego generatora | DL |

* Wartość spoza zakresu, parzysty `kernel` i `NaN`/`inf` dają `ValueError`. Parametry każdego ataku trafiają do `manifest.json` i kolumny `attack_params`.
* `cropping` z obszarem traktuje fragment jak zrzut ekranu: wycina go i sprowadza do 512×512; bez obszaru zeruje brzeg obejmujący ułamek `fraction` powierzchni. Metody bazowe nie mają resynchronizacji geometrycznej, więc `rotation` i `cropping` z obszarem są testem obciążeniowym. `oracle_resync=true` (obrót odwrotny o znany kąt albo fragment w pierwotnym położeniu) oddziela utratę synchronizacji od strat interpolacji i treści.
* Ataki DL nie znają wtyczki ani klucza (jeden przebieg sieci w przód, bez odpytywania ekstraktora). Urządzenie (`cpu` albo `cuda`) trafia do `manifest.json` (`environment.dl_attack_device`), bo wynik na CPU i GPU może się różnić o pojedyncze poziomy jasności. Raport liczy agregaty ataków klasycznych i DL osobno.

## Sesja robocza i pliki wyników

```text
workspace/
├── datasets/            # zbiory obrazów nośnych
├── payloads/            # pliki logo (także wczytane z dysku)
├── uploads/             # obrazy wczytane z dysku po sprowadzeniu do 512x512; foldery jako uploads/<nazwa>/
├── plugins/             # wtyczki użytkownika przyjęte po test_plugin.py
├── current/             # bieżąca sesja
│   ├── manifest.json
│   ├── 0_cover/  1_embedded/  2_attacked/  3_extracted/
│   ├── results.csv
│   ├── fpr_results.csv        # po planie FPR
│   └── signature_results.csv  # w trybie ładunku signature
├── previous/            # jedna poprzednia sesja
├── saved/<nazwa>/       # sesje zapisane (samodzielne kopie)
├── presets/<nazwa>.json # presety analizy
└── logs/app_errors.jsonl
```

**Sloty.** Nowa analiza (`embed`, `run`, `benchmark`, `fpr`) przenosi `current/` do `previous/` (starsza `previous/` jest usuwana). `attack` i `extract` kontynuują bieżącą sesję; ponowne wykonanie etapu nadpisuje jego katalog i usuwa katalogi etapów następnych. `session save` kopiuje `current/` do `saved/<nazwa>/` (dzięki `0_cover/` kopia nie zależy od `datasets/` ani `uploads/`); `session restore previous` zamienia miejscami `current/` i `previous/`, a przywrócenie sesji zapisanej kopiuje ją najpierw do katalogu tymczasowego i dopiero gotową kopię przenosi do `current/`. `session clear` przenosi `current/` do `previous/`. Operacje zmieniające sloty wykonują się pojedynczo: druga, uruchomiona w tym czasie z innej karty GUI albo z CLI, kończy się błędem `WorkspaceBusyError` bez zmiany plików. Nazwy `current` i `previous` są zastrzeżone. Błędy pojedynczych kombinacji obraz × wtyczka × atak trafiają do `workspace/logs/app_errors.jsonl` i nie przerywają analizy.

Nazwy plików etapów: `<obraz>__<wtyczka>-<hp>.png` w `1_embedded/` oraz `<obraz>__<wtyczka>-<hp>__<atak>-<ha>.png` w `2_attacked/` i `3_extracted/` (`<hp>`, `<ha>` – 6 znaków SHA-1 z parametrów), więc warianty siły i parametrów ataku nie kolidują.

**`manifest.json`** zapisuje tryb (`single`, `benchmark`, `fpr`), listę obrazów, profil, ładunek, wtyczki z `params`, ataki z parametrami, wykonane etapy i środowisko (wersje Pythona i bibliotek, CPU, urządzenie ataków DL).

**`results.csv`** – 18 stałych kolumn, jeden wiersz na kombinację obraz × wariant wtyczki × wariant ataku (zawsze także `none`):

| Kolumna | Znaczenie |
|---|---|
| `image` | nazwa obrazu nośnego |
| `plugin`, `params` | klucz wtyczki i jej parametry (JSON) |
| `profile` | `A` albo `B` |
| `payload` | źródło ładunku, np. `logo:verified_badge_32.png`, `random:seed=42`, `signature:sha3-256:L=64:<8 cyfr skrótu>` |
| `attack`, `attack_params` | nazwa ataku (`none`, kaskada połączona `+`) i lista parametrów kroków (JSON) |
| `capacity_bits`, `bpp` | liczba ocenianych bitów `min(długość profilu, pojemność wtyczki)` i bity na piksel |
| `psnr`, `ssim` | nośnik względem obrazu ze znakiem (RGB) |
| `attack_psnr`, `attack_ssim` | obraz ze znakiem względem obrazu po ataku; puste dla `none` |
| `ber`, `ncc` | błąd bitowy i wycentrowana korelacja odczytu z ładunkiem |
| `embed_time_s`, `extract_time_s` | czas pojedynczego `embed()` i `extract()` (`time.perf_counter`) |
| `passed` | spełnienie progów roboczych z warunkiem spójności bazowej |

**`fpr_results.csv`** (plan FPR): jeden wiersz na nieznakowany obraz z `0_cover/` × wariant wtyczki; kolumny `image, plugin, params, profile, payload, reference_image, capacity_bits, ber, ncc, false_positive, extract_time_s`. `reference_image` to sąsiedni nośnik podawany wtyczce nieślepej (pusty dla ślepej), `false_positive` = `BER ≤ τ`. `results.csv` się nie zmienia.

**`signature_results.csv`** (tryb `signature`): kolumny `image, plugin, params, profile, payload, attack, attack_params, marked, capacity_bits, signature_bits, copies, ties, raw_ber, signature_ber, hamming, tau_bits, verified, exact` – wiersz `marked = True` dla każdego wiersza `results.csv` i `marked = False` dla każdej pary obraz nieznakowany × wtyczka z planu FPR (fałszywa weryfikacja).

**Presety** (`workspace/presets/<nazwa>.json`) zapisują pełny plan analizy: `plan` (`single`, `compare`, `attack_sweep`, `plugin_sweep`, `fpr`), źródło, profil, ładunek, wtyczki i ataki z zakresami. Tworzy je `preset save` albo sekcja „Presety analizy” w zakładce Sesja, a uruchamia `preset run` albo opcja „Wczytaj preset” w zakładce Lab. Presety startowe są śledzone w repozytorium.

## Metryki i progi

| Metryka | Definicja |
|---|---|
| PSNR | `10·log10(255² / MSE)` na RGB (`skimage.metrics.peak_signal_noise_ratio`) |
| SSIM | SSIM na RGB, kanały uśrednione (`skimage`, okno jednorodne 7×7 – wartości nie są wprost porównywalne z wariantem Gaussa 11×11 Wanga i in. 2004) |
| BER | udział błędnie odczytanych bitów; odczyt losowy daje BER ≈ 0,5 |
| NCC | korelacja Pearsona bitów wycentrowanych; 1 – odczyt idealny, 0 – odczyt losowy lub wektor stały; `NCC ≈ 1 − 2·BER` |
| FPR | udział obrazów bez znaku z `BER ≤ τ` (domyślnie `τ = 0,15`), z krzywą `FPR(τ)`, górną granicą 95% przedziału Wilsona, referencją dwumianową `Bin(K, 1/2)` i zestawieniem `TPR@FPR` dla docelowego `α = 0,1%` |
| Podpis | odległość Hamminga `HD` podpisu po głosowaniu, `verified = (HD ≤ τ_L)` z progiem dwumianowym (`τ_L` = 6/19/46/102 bity dla `L` = 32/64/128/256), `exact = (HD = 0)` |

Progi robocze kolumny `passed`: PSNR ≥ 38 dB, SSIM ≥ 0,95, BER ≤ 0,01 bez ataku albo BER ≤ 0,15 po ataku, NCC ≥ 0,70 (`1 − 2·0,15`). Wiersz z atakiem może przejść wyłącznie wtedy, gdy przeszedł wiersz `none` tej samej kombinacji (warunek spójności bazowej). Progi są roboczymi progami projektu, nie standardem literaturowym; do porównań służą metryki ciągłe.

Raport zbiorczy grupuje wiersze po `plugin, params, profile, payload, attack, attack_params` i podaje średnią, odchylenie standardowe próbkowe, 95% przedział ufności t-Studenta (przycięty do dziedziny metryki) i `n`. Kompromis niewidoczność–odporność uśrednia BER z równą wagą kategorii ataków, osobno dla rodziny klasycznej i DL.

## Raport PDF

`report --pdf <plik>` (albo przycisk „Eksport PDF” w zakładkach Ekstrakcja i Analiza) zapisuje raport dowolnego slotu bez zmiany sesji: metadane `manifest.json` i środowisko, progi `passed`, obrazy etapów pierwszego obrazu (nośnik | obraz ze znakiem | mapa osadzenia | znak odzyskany), raport zbiorczy oraz wykresy scenariuszy z zakładki Analiza (porównanie algorytmów, przebiegi parametrów, kompromis z frontierą Pareto, degradacja obrazu po ataku, macierze algorytm × atak, FPR, weryfikacja podpisu). Raport korzysta z `matplotlib` (czcionka DejaVu Sans z polskimi znakami), bez przeglądarki.

## Własne wtyczki

1. Skopiuj `plugins/plugin_template.py` jako `<klucz>_plugin.py` (klucz: małe litery ASCII, cyfry i `_`). Szablon jest działającym przykładem (QIM średniej bloku 8×8), który przechodzi wszystkie testy.
2. Zaimplementuj kontrakt z `plugins/base_plugin.py`: `embed(image, payload_bits) -> np.ndarray` i `extract(watermarked_image, expected_length=1024, reference_image=None) -> np.ndarray`, deklaracje w `PLUGIN_CONFIG` (m.in. `params` z wartościami domyślnymi równymi `__init__()`, `max_capacity_bits`, `supported_profiles`, `is_blind`). Wtyczka działa wyłącznie w pamięci: bez operacji dyskowych, `print` i importów GUI; losowość wyłącznie z `np.random.default_rng(self.seed)`; wyjście `embed()` kończy się `np.clip(np.round(img), 0, 255).astype(np.uint8)`.
3. Skalibruj siłę do PSNR 40 ± 1 dB: `python test.py --plugin <klucz>_plugin.py --psnr-range 39 41`.
4. Sprawdź pełny zestaw kontroli: `python test_plugin.py --plugin <klucz>_plugin.py` (kod 0 i „WYNIK: PRZYJĘTO” oznaczają, że aplikacja przyjmie plik).
5. Wczytaj plik w zakładce Menu („Załaduj swój algorytm”) albo komendą `python -m cli.cli_app import --plugin <klucz>_plugin.py`.

Przy wczytaniu `test_plugin.py` działa w osobnym procesie (limit 600 s): skan statyczny (dozwolone importy: `numpy`, `cv2`, `pywt`, `scipy`, `skimage`, `torch`, `torchvision`, `plugins.base_plugin` i wybrane moduły biblioteki standardowej; brak I/O), kontrakt dla każdego profilu, bezpieczna ekstrakcja z obrazu bez znaku oraz pełny potok silnika z 8 atakami klasycznymi. Wtyczka zaliczona trafia do `workspace/plugins/`, a konflikt klucza z wtyczką bazową rozwiązuje sufiks `_2`, `_3`, …. Skan statyczny nie jest piaskownicą: wczytuj wyłącznie pliki, którym ufasz. Usunięcie: przycisk „Usuń” na kafelku albo `plugins --remove <klucz>`.

## Odtworzenie benchmarku na 100 obrazach

Badanie statystyczne pracy to 7 sesji zapisanych w `workspace/saved/`, każda odtwarzana presetem o tej samej nazwie z `workspace/presets/`. Parametry wtyczek są równe domyślnym z `PLUGIN_CONFIG`, HiDDeN działa z `strength=1.0` na CPU.

| Sesja (preset) | Zakres | Wiersze | Czas | Rozmiar |
|---|---|---|---|---|
| `bows100_A_compare_all7_logo` | 7 algorytmów × (8 ataków klasycznych + `dl_regen` 3 + `dl_adv` ε = 4 + `none`), Profil A | 7700 | 23 min | 3,5 GB |
| `bows100_B_compare_classic6_logo` | 6 algorytmów klasycznych (bez HiDDeN), te same ataki, Profil B | 6600 | 14 min | 3,1 GB |
| `bows100_A_attack-sweep_robust4_logo` | DCT-STDM, CCQ-SVD, DWT-DCT, DWT × `jpeg` 10..90..20, `gaussian_noise` 2..20..6, `rotation` 1..13..4, `scaling` 0,25..0,85..0,2 | 7200 | 14 min | 3,4 GB |
| `bows100_A_plugin-sweep_stdm-svd-dwtdct_logo` | DCT-STDM `delta` 72..192..30, CCQ-SVD `delta` 22..82..15, DWT-DCT `alpha` 0,07..0,35..0,07 × `jpeg` 75, `gaussian_noise` 5, `gaussian_blur` 3, `dl_regen` 3 | 7500 | 15 min | 3,5 GB |
| `bows100_A_fpr_all7_rand42` | plan FPR, 7 algorytmów, ładunek `random` (ziarno 42) | 700 (`fpr_results.csv`) | 1 min | 50 MB |
| `bows100_A_fpr_all7_sha3L64` | fałszywa weryfikacja podpisu SHA3-256 (`L = 64`, `r = 16`, tekst „WATERapp – podpis testowy 2026”), 7 algorytmów | 700 + 700 (`signature_results.csv`) | 1 min | 50 MB |
| `classic5_A_compare_all7_logo` | sesja pokazowa: jak pierwsza, 5 obrazów `classic/` | 385 | 1 min | 180 MB |

Czasy zmierzono z atakami DL na GPU RTX 3050; razem ok. 67 min i 14 GB. Ładunek sesji ze znakiem to logo rozpoznawalne wzrokowo: `workspace/payloads/verified_badge_32.png` w Profilu A i `src/logo.png` w Profilu B. Plan FPR używa ładunku `random`, bo referencja `Bin(K, 1/2)` wymaga bitów równomiernych.

Oprócz nich `workspace/saved/` i `workspace/presets/` zawierają 6 sesji zestawu projektowego `proj_a_*` (7 algorytmów z literatury) i `proj_b_*` (DWT-DCT, CCQ-SVD, nBLIND-DWT-SVD): Profil A, Profil B i FPR. Wydanie WMBench ma tylko te sesje i 8 algorytmów (bez HiDDeN).

**Wymagania:** `workspace/datasets/bows2_100/` i `workspace/datasets/classic/` ([Dane wejściowe](#dane-wejściowe)), wagi `hidden_replicate.pth` i `bmshj2018-factorized-prior-3-5c6f152b.pth.tar` ([Wagi modeli DL](#wagi-modeli-dl)), logo `workspace/payloads/verified_badge_32.png` oraz wczytana wtyczka DCT-STDM (pliki z wydania WMBench; poza Gitem):

```bash
python -m cli.cli_app import --plugin <ścieżka>/dct_stdm_plugin.py
```

**Przebieg** (każda sesja: analiza, zapis w `workspace/saved/`, raport PDF):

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

Każda nowa analiza przenosi `current/` do `previous/`, więc wcześniejszą sesję warto najpierw zapisać (`session save`). Wyniki przegląda się w zakładce Analiza (wybór sesji zapisanej), komendą `report --session <nazwa>` albo w raporcie PDF; zestawienie Profilu A i B: `report --session bows100_A_compare_all7_logo --compare bows100_B_compare_classic6_logo`.

## HiDDeN

Wtyczka `hidden` (`plugins/deep_learning/hidden_plugin.py`) to sieć HiDDeN (Zhu i in., ECCV 2018) z wagami replikacji Meta (`hidden_replicate.pth`), tylko dla Profilu A. Model niesie 48 bitów, więc obraz dzielony jest na 64 kafle 64×64, a każdy bit zapisywany jest 3 razy z głosowaniem większościowym. Domyślne `strength=1.0` daje PSNR ok. 40 dB przy niezerowym BER bez ataku (na `bows2_100` z logo: 40,3 dB, BER 0,086), więc wiersze z atakiem nie przechodzą warunku spójności bazowej – HiDDeN porównuje się metrykami ciągłymi i raportuje osobno od metod klasycznych. `strength=2.0` daje BER ≤ 0,01 przy ok. 34 dB. Wagi własne `hidden64.pt` (wynik negatywny, BER ok. 0,29) wybiera `-p hidden:checkpoint=hidden64.pt`.

```bash
python test.py --plugin plugins/deep_learning/hidden_plugin.py --profile A --max-ber 0.05   # BER bez ataku 0,037 przy 40,1 dB
python -m training.train_hidden --data workspace/datasets/coco9k            # wagi własne: checkpoint i stan po każdej epoce
python -m training.train_hidden --data workspace/datasets/coco9k --resume   # kontynuacja po przerwaniu
```

## Testy i narzędzia deweloperskie

```bash
pytest tests/                                                                  # bez zbiorów, wag i wtyczek spoza Gita część testów jest pomijana
python test.py --plugin plugins/classic/dwt_svd_plugin.py --psnr-range 39 41   # szybka kontrola kontraktu jednej wtyczki
python test_plugin.py --plugin plugins/classic/dwt_svd_plugin.py               # pełny zestaw kontroli jak przy wczytaniu
pre-commit run --all-files                                                     # zakaz I/O, print i importów GUI we wtyczkach
```

`test.py` jest narzędziem deweloperskim i nie jest źródłem wyników pracy; wyniki pochodzą wyłącznie z silnika (`results.csv`).

## Licencja

MIT (`LICENSE`). Zbiory obrazów i wagi zewnętrzne (Meta HiDDeN – CC-BY-NC 4.0, CompressAI) podlegają licencjom ich źródeł.
