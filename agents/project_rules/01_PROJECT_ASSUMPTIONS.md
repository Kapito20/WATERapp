# Założenia Projektowe: WATERapp (Engineering Thesis)

Jedyne źródło celu projektu, protokołu badawczego, formatu obrazów, profili ładunku, zbioru testowego, zakresu funkcjonalnego oraz listy ataków. Sesja robocza i warstwy: `02_ARCHITECTURE.md`. Metryki: `03_TOOLS_AND_ENV.md` §3. Lista zadań: `instrukcje.md`.

## 1. Cel Główny
Lokalna, maksymalnie prosta aplikacja do powtarzalnego porównania algorytmów cyfrowego znakowania wodnego obrazów według jednego, stałego protokołu: osadzenie znaku, opcjonalny atak, ekstrakcja, pomiar niewidoczności, odporności i czasu. Użytkownik wybiera obraz lub folder obrazów, algorytm lub kolejkę algorytmów, opcjonalny atak i ogląda wynik dla pojedynczego obrazu albo statystykę (średnia ± odchylenie standardowe) dla zbioru. Wszystko jest dostępne równoważnie w GUI i w CLI.

Wynikiem badawczym są wyłącznie dane z silnika (`results.csv`). `test.py` to narzędzie deweloperskie do sprawdzania kontraktu wtyczki i nie jest źródłem wyników pracy.

## 2. Przestrzeń Wejściowa i Formaty (Obrazy)
- **Rozdzielczość:** Obrazy nośne są sztywno sprowadzane do `512 x 512` pikseli przez `ImageManager` przed przetwarzaniem: `cv2.resize(obraz, (512, 512), interpolation=cv2.INTER_AREA)`, bez kadrowania (obraz niekwadratowy zmienia proporcje). Tę samą metodę stosuje `test.py`. Zbiory testowe z §4.5 mają już rozmiar 512x512, więc skalowanie ich nie zmienia.
- **Pomost YCbCr:** Aplikacja przyjmuje obrazy w odcieniach szarości (1 kanał) oraz RGB (3 kanały). `ImageManager` konwertuje obraz kolorowy przez `cv2.COLOR_RGB2YCrCb` i `cv2.COLOR_YCrCb2RGB` (8 bitów, pełny zakres, BT.601). Wtyczki `"Grayscale"` (LSB, DCT, DWT, DWT-DCT, DWT-SVD) otrzymują wyłącznie kanał luminancji `Y` o kształcie `(512, 512)`; po osadzeniu rdzeń scala `Y'` z oryginalnymi `Cb` i `Cr` z powrotem do RGB.
- **Konwersja jako element protokołu:** Przejście RGB → YCbCr → RGB w `uint8` nie jest bezstratne: zmienia część próbek o 1 poziom (pomiar na `src/example.png`: 0,18% próbek Y po scaleniu). Wszystkie metody przechodzą przez tę samą ścieżkę, a ekstrakcja zawsze działa na obrazie RGB zapisanym po scaleniu. Skutek (np. BER ≈ 0,002 dla LSB bez ataku) jest własnością protokołu, raportowaną w wierszu `attack = none`, a nie błędem wtyczki. Obraz szary podany jako wejście przechodzi konwersję bez strat.
- **Zaokrąglenie:** Każde `embed()` kończy się kwantyzacją do `uint8` (`plugin.md` §3); jest to część protokołu.
- **Zapis:** Obrazy etapów zapisywane są wyłącznie bezstratnie (PNG), aby zapis nie działał jak niezamierzony atak.

## 3. Ładunek Znaku Wodnego
### 3.1. Profile
- **Profil A (bazowy, główny profil porównawczy):** `1024` bity (`0.0039 bpp`), logo binarne `32 x 32` px.
- **Profil B (bazowy, wariant wysokiej pojemności):** `4096` bitów (`0.0156 bpp`, 1 bit na blok 8x8), logo binarne `64 x 64` px. Raportowany osobno; nie jest standardem literaturowym, służy do pokazania kompromisu pojemność–odporność.
- **Profil C (Dodatek D1):** logo w odcieniach szarości `64 x 64` px, `32 768` bitów, lub ciąg tekstowy. Poza zakresem bazowym.

### 3.2. Źródło bitów
| Tryb (`payload`) | Zastosowanie | Definicja |
|---|---|---|
| `logo` | analiza pojedyncza, prezentacja wizualna | plik logo skalowany do boku profilu, binaryzacja Otsu, spłaszczenie wierszami |
| `random` | analiza statystyczna (domyślny w `benchmark`) | bity z `np.random.default_rng([seed, crc32(nazwa_obrazu)])`, `seed` domyślnie 42 |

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
- **Pojedyncza:** jeden obraz, jeden lub kilka algorytmów (kolejka), zero lub więcej ataków. Wynik: obrazy etapów obok siebie i tabela metryk.
- **Statystyczna:** folder obrazów × kolejka algorytmów × lista ataków. Wynik: `results.csv` oraz tabela średnia ± odchylenie standardowe i liczebność `n` dla każdej kombinacji wtyczka × parametry × atak × parametry ataku.

Oba tryby wykonuje ta sama funkcja silnika wywoływana w pętli. Wariant bez ataku (`none`) jest raportowany zawsze.

### 4.3. Zamknięta lista ataków
| Nazwa (`attack`) | Parametr | Domyślnie | Uwagi |
|---|---|---|---|
| `jpeg` | `quality` (1–100) | 75 | |
| `gaussian_noise` | `sigma`, `seed` | 5.0, 42 | |
| `salt_pepper` | `amount` (0–1), `seed` | 0.01, 42 | |
| `gaussian_blur` | `kernel` (nieparzysty) | 3 | |
| `median` | `kernel` (nieparzysty) | 3 | |
| `rotation` | `angle` (stopnie), `oracle_resync` | 5.0, `false` | jedyny atak rozsynchronizowujący, patrz niżej |
| `scaling` | `factor` (skalowanie i powrót do 512x512) | 0.5 | siatka zachowana, działa jak filtr |
| `cropping` | `fraction` (wyzerowany brzeg, 0–1) | 0.1 | rozmiar i położenie zachowane, działa jak zasłonięcie |

- Kaskada to lista ataków z tej tabeli wykonywana po kolei. Atak zawsze zwraca obraz `512 x 512` `uint8` i jest deterministyczny.
- Parametry każdego ataku zapisywane są w `manifest.json` i w kolumnie `attack_params` („manifest ataków”).
- **Synchronizacja geometryczna:** żadna metoda bazowa nie ma mechanizmu resynchronizacji. Wyniki `rotation` raportowane są jako test obciążeniowy bez synchronizacji. Z `oracle_resync = true` atak po obrocie wykonuje obrót odwrotny o znany kąt; różnica wyników obu wariantów oddziela straty z utraty synchronizacji od strat interpolacji i utraty narożników (geometria zwykle niszczy synchronizację, a nie sam znak: Macq, Dittmann, Delp, Proc. IEEE 2004).
- Dodanie ataku spoza tabeli wymaga zmiany tego pliku i zgody użytkownika.

### 4.4. Sprawiedliwość porównania
- Wszystkie metody korzystają z tego samego zbioru obrazów, profilu, trybu ładunku, listy ataków z parametrami i zestawu metryk.
- **Kalibracja siły:** domyślna siła osadzania każdej wtyczki (poza LSB, której siła jest stała) jest dobrana tak, by PSNR na `src/example.png` mieścił się w przedziale 40 ± 1 dB. Porównanie odporności odbywa się więc przy zbliżonej niewidoczności.
- Redundancja (powtórzenia, głosowanie) jest jawnym parametrem wtyczki (`plugin.md` §3) i widnieje w kolumnie `params`.

### 4.5. Zbiór testowy
- **Prezentacja jakościowa:** kilka klasycznych obrazów testowych (np. z bazy USC-SIPI) w `workspace/datasets/classic/`.
- **Analiza statystyczna:** co najmniej 100 obrazów z publicznego zbioru (zalecany BOSSbase 1.01: obrazy szare 512x512) w `workspace/datasets/<nazwa>/`. Lista plików trafia do `manifest.json`.
- Obrazu Lena nie używać w wynikach pracy: część wydawców (m.in. IEEE) nie przyjmuje go od 2024 roku. Pliki `src/lena_*.png` służą wyłącznie testom deweloperskim.

### 4.6. Zakres bazowy i dodatki
- **Zakres bazowy:** wtyczki LSB (punkt odniesienia), DCT, DWT, DWT-DCT, DWT-SVD; profile A i B; tryby ładunku `logo` i `random`; 8 ataków; GUI z 6 zakładkami; CLI.
- **Dodatki (opcjonalne, wyłącznie na wyraźne polecenie użytkownika):** D1 Profil C i tekst, D2 scrambling, D3 HiDDeN-64, D4 trening adwersarialny. Metoda DL i atak uczony są raportowane osobno od porównania metod klasycznych. Specyfikacja: `aplikacja.md` §2.

### 4.7. Ograniczenia opisywane w pracy
Poza zakresem: synchronizacja geometryczna, ataki kryptograficzne i protokołowe (copy attack, kolizja, niejednoznaczność), druk–skan i zrzut ekranu, subiektywna ocena jakości. Payload 1024 bitów jest znacznie większy niż typowe 64 bity w zastosowaniach DRM (Macq i in. 2004), co obniża odporność wszystkich metod w jednakowym stopniu.
