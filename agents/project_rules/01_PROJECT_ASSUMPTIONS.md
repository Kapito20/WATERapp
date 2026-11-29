# Założenia Projektowe: WATERapp (Engineering Thesis)

Jedyne źródło celu projektu, protokołu badawczego, formatu obrazów, profili ładunku, zbioru testowego, zakresu funkcjonalnego oraz listy ataków. Sesja robocza i warstwy: `02_ARCHITECTURE.md`. Metryki: `03_TOOLS_AND_ENV.md` §3. Lista zadań: `instrukcje.md`.

## 1. Cel Główny
Lokalna, aplikacja do powtarzalnego porównania algorytmów cyfrowego znakowania wodnego obrazów według jednego, stałego protokołu: osadzenie znaku, opcjonalny atak, ekstrakcja, pomiar niewidoczności, odporności i czasu. Użytkownik wybiera obraz lub folder obrazów, algorytm lub kilka algorytmów, opcjonalny atak i ogląda wynik dla pojedynczego obrazu albo statystykę (średnia ± odchylenie standardowe) dla zbioru. Wszystko jest dostępne równoważnie w GUI i w CLI.

Wynikiem badawczym są wyłącznie dane z silnika (`results.csv`). `test.py` to narzędzie deweloperskie do sprawdzania kontraktu wtyczki i nie jest źródłem wyników pracy.

## 2. Przestrzeń Wejściowa i Formaty (Obrazy)
- **Rozdzielczość (reguła 512x512):** Obrazy nośne są sztywno sprowadzane do `512 x 512` pikseli przez `ImageManager` (`image_mgr.to_cover`) przed przetwarzaniem, bez zmiany proporcji treści:
  - obraz o obu bokach ≥ 512 jest kadrowany do środkowego fragmentu 512x512 bez skalowania;
  - obraz o krótszym boku `S` < 512 jest powiększany (`cv2.INTER_LINEAR`, jak powiększanie w ataku `scaling`) tak, by krótszy bok miał 512 px (dłuższy bok `L` → `round(L · 512 / S)`), a nadmiar dłuższego boku jest kadrowany centralnie;
  - obraz 512x512 pozostaje bez zmian.

  Przesunięcie kadru wynosi `(bok − 512) // 2`. Tę samą regułę stosują `test.py` (przez `image_mgr`), import plików z dysku do `workspace/uploads/` (`02_ARCHITECTURE.md` §3) i atak `cropping` z obszarem (§4.3). Obrazy `workspace/datasets/classic/` i obrazy nośne `src/` mają już rozmiar 512x512, więc reguła ich nie zmienia. Kopia `BOWS2` w projekcie (`workspace/datasets/BOWS2/cover/` i podzbiór `bows2_100/`) ma 256x256 w skali szarości i jest powiększana ×2 (`cv2.INTER_LINEAR`), dlatego zawiera mało wysokich częstotliwości.

  **Obszar przy wczytywaniu z dysku:** użytkownik może wskazać obszar `x`, `y`, `width`, `height` obrazu pierwotnego (piksele obrazu pierwotnego; w GUI zaznaczany myszą, w CLI `import --region`). Reguła działa wtedy na fragmencie `obraz[y : y + height, x : x + width]`, tak jak na fragmencie w ataku `cropping` (§4.3): fragment o krótszym boku ≥ 512 – środkowy kadr 512x512 fragmentu bez skalowania, < 512 – powiększenie i kadr. Bez obszaru reguła działa na całym obrazie. Obszar ma dodatnie wymiary i mieści się w obrazie; inaczej `ValueError` (`image_mgr.to_cover(obraz, region)`).
- **Pomost YCbCr:** Aplikacja przyjmuje obrazy w odcieniach szarości (1 kanał) oraz RGB (3 kanały). `ImageManager` konwertuje obraz kolorowy przez `cv2.COLOR_RGB2YCrCb` i `cv2.COLOR_YCrCb2RGB` (8 bitów, pełny zakres, BT.601). Wtyczki `"Grayscale"` (LSB, DCT, DWT, DWT-DCT, DWT-SVD) otrzymują wyłącznie kanał luminancji `Y` o kształcie `(512, 512)`; po osadzeniu rdzeń scala `Y'` z oryginalnymi `Cb` i `Cr` z powrotem do RGB (`image_mgr.replace_luminance`).
- **Scalanie addytywne (etap `19.0a`):** odwrotna transformacja BT.601 ma przy `Y` współczynnik 1 dla R, G i B, więc scalenie `Y'` z chrominancją nośnika to `RGB + δY`, `δY = Y' − Y` – bez ponownej kwantyzacji `Cb` i `Cr` (tak samo działa atak `dl_adv`). Piksele z `δY = 0` pozostają bez zmian, a w pikselach mieszczących się w gamie `Cb` i `Cr` są zachowane dokładnie (stałopozycyjne wagi `Y` w OpenCV sumują się do 2¹⁴). Piksel, którego `RGB + δY` wychodzi poza `[0, 255]`, ma niedobór `Y` po obcięciu przenoszony na kanały nienasycone (rzutowanie POCS, Youla i Webb 1982; problem gamy przy zmianie luminancji – Naik i Murthy 2003), a w ostateczności przyjmuje szarość `(Y', Y', Y')`; scalony obraz ma zawsze `Y = Y'`. Pomiar (7 obrazów × 6 wtyczek × profile A i B): korekta zbiega się w ≤ 3 przebiegach, szarość awaryjna nie wystąpiła, chrominancja zmienia się w 1,5% zmienionych pikseli.
- **Konwersja jako element protokołu:** ekstrakcja zawsze działa na obrazie RGB zapisanym po scaleniu i ponownie rozdzielonym do `Y`; scalenie addytywne odtwarza `Y'` dokładnie, więc pomost nie wnosi błędów bitów. Poprzednie scalenie przez `cv2.COLOR_YCrCb2RGB` (do etapu `19.0a`) ponownie kwantowało chrominancję (samo przejście RGB → YCbCr → RGB: PSNR 52,1–52,9 dB, 33–40% próbek RGB zmienionych – pułap PSNR LSB ok. 52 dB zamiast 59 dB) i obcinało piksele poza gamą (BER bez ataku LSB do 0,0234 na obrazach o nasyconych barwach); sesje zapisane przed `19.0a` mają ten protokół. Obraz szary podany jako wejście przechodzi konwersję bez strat.
- **Zaokrąglenie:** Każde `embed()` kończy się kwantyzacją do `uint8` (`plugin.md` §3); jest to część protokołu.
- **Zapis:** Obrazy etapów zapisywane są wyłącznie bezstratnie (PNG), aby zapis nie działał jak niezamierzony atak.

## 3. Ładunek Znaku Wodnego
### 3.1. Profile
- **Profil A (bazowy, główny profil porównawczy):** `1024` bity (`0.0039 bpp`), logo binarne `32 x 32` px.
- **Profil B (bazowy, wariant wysokiej pojemności):** `4096` bitów (`0.0156 bpp`, 1 bit na blok 8x8), logo binarne `64 x 64` px. Raportowany osobno; nie jest standardem literaturowym, służy do pokazania kompromisu pojemność–odporność.
- **Podpis tekstowy (Dodatek D1, tryb ładunku `signature`):** nie jest osobnym profilem – skrót SHA3 tekstu powtórzony na nośniku profilu A lub B i dekodowany głosowaniem większościowym (`aplikacja.md` §D1). Zastępuje dawny Profil C (zlecenie D1 z 2026-11-28).

### 3.2. Źródło bitów
| Tryb (`payload`) | Zastosowanie | Definicja |
|---|---|---|
| `logo` | analiza pojedyncza, prezentacja wizualna | plik logo binaryzowany progiem Otsu w pełnej rozdzielczości, dopełniony do kwadratu kolorem tła (bez zmiany proporcji), skalowany do boku profilu (udział bieli ≥ 0,5 → bit `1`), spłaszczony wierszami |
| `random` | analiza statystyczna (domyślny w `benchmark`) | bity z `np.random.default_rng([seed, crc32(nazwa_obrazu)])`, `seed` domyślnie 42 |
| `signature` | podpis tekstowy z weryfikacją (Dodatek D1, `aplikacja.md` §D1) | pierwsze `L ∈ {32, 64, 128, 256}` bitów SHA3-256 tekstu po normalizacji Unicode NFC (MSB-first), powtórzone `r = N / L` razy na nośniku profilu A lub B i dekodowane głosowaniem większościowym |

Logo wielotonowe, którego próg Otsu nie oddziela rysunku, przygotowuje się wcześniej jako plik czarno-biały w rozmiarze profilu ze stałym progiem i opcjonalnym odwróceniem (komenda `logo`, `02_ARCHITECTURE.md` §4); taki plik daje te same bity bez strat. Plik logo z kanałem przezroczystości (RGBA) jest przed konwersją do skali szarości kompozytowany na białym tle, aby przezroczyste tło nie stawało się czarne; uszkodzony lub nieczytelny plik logo zgłasza `ValueError`.

W trybie `random` każdy obraz ma inny ładunek, ale ten sam dla wszystkich algorytmów, więc porównanie metod pozostaje sprawiedliwe, a wynik nie zależy od struktury jednego logo. Tryb i ziarno trafiają do `manifest.json` i do kolumny `payload` w `results.csv`. Scrambling ładunku (Arnold / PRNG) to Dodatek D2.

## 4. Zakres Funkcjonalny (Workflow)

### 4.1. Etapy
Potok składa się z czterech etapów, z których każdy można uruchomić samodzielnie w GUI i w CLI:

1. **Osadzenie (`embed`)** – obraz nośny + ładunek + wtyczka → obraz ze znakiem.
2. **Atak (`attack`, opcjonalny)** – obraz ze znakiem + atak lub kaskada ataków → obraz zaatakowany.
3. **Ekstrakcja (`extract`)** – obraz ze znakiem i obrazy zaatakowane → odzyskane bity i logo.
4. **Ocena (`evaluate`)** – PSNR, SSIM, BER, NCC, czasy; wiersze w `results.csv`.

Reguły wejścia i wyjścia etapów oraz sesji roboczej: `02_ARCHITECTURE.md` §2–3.

### 4.2. Tryby analizy
- **Pojedyncza:** jeden obraz, jeden lub kilka algorytmów, zero lub więcej ataków. Wynik: obrazy etapów obok siebie i tabela metryk.
- **Statystyczna:** folder obrazów × lista algorytmów × lista ataków. Wynik: `results.csv` oraz tabela średnia ± odchylenie standardowe, 95% przedział ufności i liczebność `n` dla każdej kombinacji wtyczka × parametry × atak × parametry ataku.
- **Analiza FPR (opcjonalny plan oceny fałszywych alarmów, cel 9):** folder nieznakowanych obrazów (`0_cover/`) × lista algorytmów; wywołuje `extract()` bez osadzania znaku i zapisuje `fpr_results.csv` (empiryczny wskaźnik `FPR(τ)` oraz opcjonalnie `TPR@FPR`, `03_TOOLS_AND_ENV.md` §3.1) bez modyfikowania schematu `results.csv`.

Oba główne tryby wykonuje ta sama funkcja silnika wywoływana w pętli. Wariant bez ataku (`none`) jest raportowany zawsze.

### 4.3. Lista ataków (klasyczne i DL)
| Nazwa (`attack`) | Parametry: typ i zakres (`PARAM_RANGES`) | Domyślnie | Uwagi |
|---|---|---|---|
| `jpeg` | `quality`: int 1–100 | 75 | |
| `gaussian_noise` | `sigma`: float 0–50; `seed`: int 0–2147483647 | 5.0, 42 | |
| `salt_pepper` | `amount`: float 0–1; `seed`: int 0–2147483647 | 0.01, 42 | |
| `gaussian_blur` | `kernel`: int nieparzysty 1–31 | 3 | |
| `median` | `kernel`: int nieparzysty 1–31 | 3 | |
| `rotation` | `angle`: float −180–180 (stopnie); `oracle_resync`: bool | 5.0, `false` | rozsynchronizowujący, patrz niżej |
| `scaling` | `factor`: float 0.1–2.0 (skalowanie i powrót do 512x512) | 0.5 | siatka zachowana, działa jak filtr |
| `cropping` | `x`, `y`: int 0–511; `width`, `height`: int 0–512; `oracle_resync`: bool; `fraction`: float 0–1 | 0, 0, 0, 0, `false`, 0.1 | fragment jako obiekt analizy, patrz niżej |
| `dl_regen` | `quality`: int 1–8 | 3 | atak DL (Regen-VAE), patrz niżej |
| `dl_adv` | `epsilon`: float 0–8 (poziomy jasności) | 4.0 | atak DL (generator adwersarialny, D4), patrz niżej |

- Kolumna zakresów jest jedynym źródłem stałej `attack_mgr.PARAM_RANGES`: domknięty przedział `(min, max)` każdego parametru liczbowego. Walidacja w `resolve_params` (wartość spoza zakresu → `ValueError`) oraz granice kontrolek GUI (`gui.md` §6). `kernel` musi być dodatkowo nieparzysty; zakres `seed` jest taki sam jak `seed` wtyczek. Typ wartości (int, float) jest zgodny z wartością domyślną.
- Tabela niżej jest jedynym źródłem stałej `attack_mgr.PARAM_INFO`: etykieta (z jednostką, jeśli parametr ją ma) i jednozdaniowy opis każdego parametru każdego ataku. GUI buduje z niej etykietę kontrolki `<etykieta> (nazwa)` i dymek z opisem (`gui.md` §6); nazwy parametrów w CLI, `manifest.json` i `attack_params` pozostają bez zmian.

| Atak | Parametr | Etykieta | Opis |
|---|---|---|---|
| `jpeg` | `quality` | Jakość kompresji | Współczynnik jakości kodera JPEG; mniejsza wartość to silniejsza kompresja i większe zniekształcenie. |
| `gaussian_noise` | `sigma` | Odchylenie szumu [poziomy jasności] | Odchylenie standardowe addytywnego szumu N(0, σ²) dodawanego niezależnie do każdego kanału. |
| `gaussian_noise` | `seed` | Ziarno generatora | Ziarno generatora szumu; ta sama wartość daje identyczny atak. |
| `salt_pepper` | `amount` | Udział zakłóconych pikseli | Ułamek pikseli ustawianych na 0 albo 255 z równym prawdopodobieństwem. |
| `salt_pepper` | `seed` | Ziarno generatora | Ziarno generatora wyboru pikseli; ta sama wartość daje identyczny atak. |
| `gaussian_blur` | `kernel` | Rozmiar jądra [px] | Bok kwadratowego jądra rozmycia (wartość nieparzysta); odchylenie gaussianu wynika z rozmiaru jądra. |
| `median` | `kernel` | Rozmiar okna [px] | Bok kwadratowego okna filtru medianowego (wartość nieparzysta). |
| `rotation` | `angle` | Kąt obrotu [°] | Kąt obrotu wokół środka obrazu; narożniki spoza obrazu wypełnia czerń. |
| `rotation` | `oracle_resync` | Obrót odwrotny o znany kąt | Po obrocie wykonuje obrót odwrotny, co oddziela utratę synchronizacji od strat interpolacji. |
| `scaling` | `factor` | Współczynnik skali | Krotność skalowania przed powrotem do 512x512; wartość poniżej 1 usuwa wysokie częstotliwości. |
| `cropping` | `x` | Lewa krawędź fragmentu [px] | Kolumna lewego górnego narożnika fragmentu na siatce 512x512. |
| `cropping` | `y` | Górna krawędź fragmentu [px] | Wiersz lewego górnego narożnika fragmentu na siatce 512x512. |
| `cropping` | `width` | Szerokość fragmentu [px] | Szerokość fragmentu; 0 razem z wysokością 0 oznacza wariant `fraction`. |
| `cropping` | `height` | Wysokość fragmentu [px] | Wysokość fragmentu; 0 razem z szerokością 0 oznacza wariant `fraction`. |
| `cropping` | `oracle_resync` | Fragment w pierwotnym położeniu | Zostawia fragment w pierwotnym położeniu na wyzerowanym tle zamiast sprowadzać go do 512x512. |
| `cropping` | `fraction` | Udział wyzerowanego brzegu | Ułamek powierzchni obrazu wyzerowany na brzegu w wariancie bez obszaru. |
| `dl_regen` | `quality` | Poziom jakości kodeka | Poziom wyuczonego kodeka `bmshj2018-factorized`; 1 to najsilniejsza kompresja i regeneracja, 8 najsłabsza. |
| `dl_adv` | `epsilon` | Budżet perturbacji ε [poziomy jasności] | Największa zmiana luminancji piksela (norma L∞) wnoszona przez generator; 0 pozostawia obraz bez zmian, 8 to górna granica treningu. |

- Kaskada to lista ataków z niniejszej sekcji wykonywana po kolei. Atak zawsze zwraca obraz `512 x 512` `uint8` i jest deterministyczny w obrębie urządzenia (ataki DL działają na GPU, jeśli dostępne, inaczej na CPU; urządzenie zapisywane w `manifest.json`, wynik CPU i GPU może różnić się o pojedyncze poziomy jasności).
- Walidacja parametrów (`PARAM_RANGES`, nieparzystość `kernel`, skończoność liczb zmiennoprzecinkowych `math.isfinite` – odrzucenie `NaN`/`inf` przez `ValueError`) obowiązuje zarówno w `resolve_params`, jak i przy bezpośrednim wywołaniu funkcji ataku w `core/attack_mgr.py`.
- Parametry każdego ataku zapisywane są w `manifest.json` i w kolumnie `attack_params` („manifest ataków”).
- **`cropping` – fragment jako obiekt analizy:** atak naśladuje kradzież podpisanego obrazu przez zrzut ekranu jego fragmentu. Obszar `x`, `y`, `width`, `height` (piksele siatki 512, w GUI zaznaczany myszą) staje się nowym obrazem: fragment `obraz[y : y + height, x : x + width]` jest sprowadzany do 512x512 regułą z §2, jak zrzut ekranu wczytany do aplikacji.
  - `oracle_resync = true` zostawia fragment w pierwotnym położeniu na wyzerowanym tle (bez powiększenia), co oddziela utratę treści od utraty synchronizacji – ta sama metodologia co w `rotation`.
  - Obszar pusty (`width = height = 0`, domyślnie) oznacza dotychczasowy wariant `fraction`: wyzerowany brzeg obejmujący ułamek `fraction` powierzchni, rozmiar i położenie treści zachowane (zgodność z zapisanymi wynikami). Przy niepustym obszarze `fraction` jest pomijany, a przy pustym – `oracle_resync`.
  - `width` i `height` są oba zerowe albo oba dodatnie, a obszar mieści się w obrazie (`x + width ≤ 512`, `y + height ≤ 512`); w przeciwnym razie `ValueError`.
- **Synchronizacja geometryczna:** żadna metoda bazowa nie ma mechanizmu resynchronizacji. Synchronizację niszczą `rotation` oraz `cropping` z obszarem (fragment przesunięty i powiększony); ich wyniki raportowane są jako test obciążeniowy bez synchronizacji. Z `oracle_resync = true` `rotation` wykonuje po obrocie obrót odwrotny o znany kąt, a `cropping` zostawia fragment w pierwotnym położeniu; różnica wyników obu wariantów oddziela straty z utraty synchronizacji od strat interpolacji i utraty treści (geometria zwykle niszczy synchronizację, a nie sam znak: Macq, Dittmann, Delp, Proc. IEEE 2004).
- **Ataki oparte na uczeniu głębokim (DL – cel 14 / D4, wg taksonomii WAVES, An i in. 2024):**
  Oprócz 8 ataków klasycznych (domyślny zestaw startowy niewymagający `torch`) rejestr `core/attack_mgr.py` udostępnia rodzinę ataków DL (`dl_attack_names()`; kaskada z krokiem DL należy do rodziny DL) z leniwym importem `torch` i inferencją w `torch.no_grad()`. Atak DL nie zna wtyczki ani klucza (jeden przebieg sieci w przód, bez odpytywania ekstraktora), działa na GPU, jeśli dostępne (inaczej na CPU; wybór automatyczny), bez parametrów `device` i `seed`, a jego architektura jest przepisana w PyTorch w `core/dl_attacks.py` (bez bibliotek spoza `requirements.txt`):
  - **`dl_regen` (atak regeneracyjny DL, etap 14.1):** Regen-VAE wg WAVES – kompresja i rekonstrukcja wyuczonym kodekiem `bmshj2018-factorized` (Ballé i in. 2018; wagi model zoo CompressAI, strata MSE), `x̂ = g_s(round(g_a(x) − m) + m)`; parametr `quality` (int 1–8, domyślnie 3; mniejsza wartość – silniejsza regeneracja). Obraz 2-D: wynik sprowadzony do luminancji Y.
  - **`dl_adv` (atak adwersarialny DL, podpunkty 14.3–14.7):** generator perturbacji luminancji wyuczony w `training/adversarial_env.py` przeciw różniczkowalnym odpowiednikom ekstraktorów (`aplikacja.md` §D4); parametr `epsilon` – budżet $L_\infty$ w poziomach jasności (float 0–8 – zakres treningu, domyślnie 4). Generator dostaje kanał Y (obraz RGB: pomost `image_mgr.split_luminance`), a wynik `clip(round(I + δ_Y))` ma tę samą `δ_Y` w R, G i B (obraz 2-D: w Y), więc `max |I_a − I_w| ≤ ⌈ε⌉`, a budżet ε < 0,5 w praktyce nie zmienia obrazu (`|δ_Y| < 0,5` znika po zaokrągleniu).
  - Wagi ataków DL leżą w `core/checkpoints/`, a ich pełne sumy SHA-256 w `core/dl_attacks.py`: `dl_regen` – pobierane pliki poza Gitem `bmshj2018-factorized-prior-<quality>-<prefiks SHA-256>.pth.tar` z `https://compressai.s3.amazonaws.com/models/v1/`; `dl_adv` – własne wagi `dl_adv_generator.pt` z treningu 14.6 w repozytorium (wyjątek w `.gitignore`), ładowane z `weights_only=True` z kontrolą metadanych (architektura, wersja, `ε_max`, zakres `ε_train` sięgający górnej granicy `epsilon`). Brak wag zgłasza czytelny `FileNotFoundError` dopiero przy wywołaniu ataku DL i nie blokuje działania 8 ataków klasycznych; niezgodna suma SHA-256 lub metadane wag → `ValueError`.
  - Agregaty raportu równo ważone po kategoriach ataków liczone są osobno dla rodziny klasycznej i DL (etap 14.2, `02_ARCHITECTURE.md` §3).
- Dodanie ataku spoza listy klasycznej i DL z niniejszej sekcji wymaga zmiany tego pliku i zgody użytkownika.

### 4.4. Sprawiedliwość porównania
- Wszystkie metody korzystają z tego samego zbioru obrazów, profilu, trybu ładunku, listy ataków z parametrami i zestawu metryk.
- **Kalibracja siły:** domyślna siła osadzania każdej wtyczki (poza LSB, której siła jest stała) jest dobrana tak, by PSNR na `src/example.png` mieścił się w przedziale 40 ± 1 dB. Porównanie odporności odbywa się więc przy zbliżonej niewidoczności.
- Redundancja (powtórzenia, głosowanie) jest jawnym parametrem wtyczki (`plugin.md` §3) i widnieje w kolumnie `params`.

### 4.5. Zbiór testowy
- **Prezentacja jakościowa:** kilka klasycznych obrazów testowych (np. z bazy USC-SIPI) w `workspace/datasets/classic/`.
- **Analiza statystyczna:** deterministyczny podzbiór co najmniej **100 obrazów** z publicznego zbioru (np. pierwsze 100 obrazów `BOWS2` lub `BOSSbase 1.01`; kopia `BOWS2` w projekcie ma 256x256 i jest sprowadzana do 512x512 regułą z §2) w `workspace/datasets/<nazwa>/`. Dokładna lista plików trafia do `manifest.json`.
- **Rozłączność treningu i testu (brak przecieku danych):** przy trenowaniu modeli DL (D3, atak adwersarialny D4) zbiór treningowy i walidacyjny (np. `coco9k` albo wydzielona część `BOWS2` spoza zbioru testowego) musi być ściśle rozłączny ze 100-obrazowym zbiorem benchmarkowym (`19.1`; domyślnie pierwsze 100 nazw w kolejności `sorted()` z `workspace/datasets/BOWS2/cover/`). Trening D4 korzysta wyłącznie z pozostałych plików `BOWS2` (opcjonalnie z domieszką `coco9k`), bez `workspace/datasets/classic/` i `src/`; listy plików z SHA-256 trafiają do metadanych checkpointu, a skrypt treningowy sprawdza rozłączność. Klucze wtyczek (`seed`) w treningu są różne od klucza benchmarku 42.
- Obrazu Lena nie używać w wynikach pracy: część wydawców (m.in. IEEE) nie przyjmuje go od 2024 roku. Pliki `src/lena_*.png` służą wyłącznie testom deweloperskim.

### 4.6. Zakres projektu i dodatki
- **Zakres zasadniczy (cele 1–14, E):** wtyczki klasyczne LSB (punkt odniesienia), DCT (RDH Chang 2007), DWT, DWT-DCT, DWT-SVD oraz nowa odporna wtyczka z celu 13 (implementacja na bazie `plugin.md`); wtyczki użytkownika (`workspace/plugins/`); profile A i B; tryby ładunku `logo` i `random`; 8 ataków klasycznych + 2 ataki DL (cel 14: `dl_regen` i `dl_adv` z D4); opcjonalny plan analizy FPR (cel 9); GUI (7 zakładek: `02_ARCHITECTURE.md` §4); CLI; raporty PDF i pełny benchmark statystyczny na 100 obrazach (`19.1`).
- **Dodatki:** D1 (podpis tekstowy SHA3 z głosowaniem większościowym) został zlecony 2026-11-28 (`audyt_poprawki.md` §17); D2 (scrambling) pozostaje opcjonalny (wyłącznie na wyraźne polecenie użytkownika); D3 (`HiDDeN`) został zrealizowany i jest raportowany osobno od metod klasycznych; D4 (atak adwersarialny) został włączony do celu 14. Specyfikacja: `aplikacja.md` §2.

### 4.7. Ograniczenia opisywane w pracy
Poza zakresem: **znakowanie widoczne** (literatura z katalogu `Visible/`, np. Huang i Wu 2004, Braudaway 1997 – wykluczone z implementacji, ponieważ cel pracy i progi PSNR ≥ 38 dB / SSIM ≥ 0,95 dotyczą wyłącznie znakowania niewidocznego; prace te służą wyłącznie jako kontekst taksonomiczny w dokumentacji), synchronizacja geometryczna, ataki kryptograficzne i protokołowe (copy attack, kolizja, niejednoznaczność), druk–skan, pełny kanał zrzutu ekranu (skalowanie ekranu, profil barw, kompresja – `cropping` z obszarem modeluje wyłącznie wycięcie fragmentu i jego sprowadzenie do 512x512), subiektywna ocena jakości, ciężkie ataki DL – regeneracja dyfuzyjna i KL-VAE Stable Diffusion (Regen-Diff, Rinse, Regen-KLVAE w WAVES; modele rzędu gigabajtów), ataki adwersarialne optymalizowane osobno dla każdego obrazu (WAVES AdvEmb: PGD 200 iteracji, ok. 19 s na obraz na CPU) i zapytaniowe (WEvade-B-Q), zastąpione w celu 14 lekkim Regen-VAE i zamortyzowanym generatorem. Payload 1024 bitów jest znacznie większy niż typowe 64 bity w zastosowaniach DRM (Macq i in. 2004), co obniża odporność wszystkich metod w jednakowym stopniu.
