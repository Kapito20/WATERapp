# Założenia Projektowe: WATERapp (Engineering Thesis)

## 1. Cel Główny
Stworzenie lokalnego, zautomatyzowanego środowiska (benchmarku) do oceny skuteczności i odporności algorytmów cyfrowego znakowania wodnego obrazów (od klasycznych metod w domenie transformat po inferencję modeli Deep Learning). Projekt ułatwia analizę i porównywanie algorytmów w ustandaryzowanych warunkach.

## 2. Przestrzeń Wejściowa i Formaty (Obrazy)
- **Rozdzielczość:** Obrazy nośne (Cover Images) są sztywno sprowadzane do rozdzielczości `512 x 512` pikseli (wymuszony resize/crop przez rdzeń przed procesowaniem).
- **Skala kolorystyczna i pomost YCbCr:** Aplikacja przyjmuje obrazy w odcieniach szarości (1 kanał) oraz kolorowe w formacie **RGB** (3 kanały). Wewnętrznym standardem tablicy obrazu kolorowego w `ImageManager` jest konwersja do/z przestrzeni `YCbCr` przy użyciu `cv2.COLOR_RGB2YCrCb` oraz `cv2.COLOR_YCrCb2RGB`. Dla algorytmów transformatowych operujących na macierzy 2D (DCT, DWT), rdzeń wyodrębnia wyłącznie kanał luminancji `Y` o wymiarach `(512, 512)` do osadzenia znaku, a po zakończeniu operacji scala zmodyfikowany kanał `Y'` z oryginalnymi kanałami `Cb` i `Cr` z powrotem do przestrzeni RGB. Metryki niewidoczności liczone są na obrazie zrekonstruowanym do RGB (`03_TOOLS_AND_ENV.md` §3). Modele wielokanałowe (Deep Learning) otrzymują bezpośrednio tensor 3-kanałowy RGB.
- **Zapis pośredni:** Aby uniknąć przypadkowych zniekształceń traktowanych jako ataki, obrazy ze znakiem wodnym zapisywane są wyłącznie w formatach bezstratnych (PNG, BMP, TIFF).

## 3. Ładunek Znaku Wodnego (Payload Profiles)
Aby zapewnić uczciwe i zgodne z literaturą naukową porównanie między metodami klasycznymi a modelami Deep Learning, aplikacja definiuje trzy profile testowe dla ładunku:

- **Profil A (Odpornościowy / Cross-Paradigm Baseline):** Małe binarne logo (1 bit/piksel) o rozmiarze `32 x 32` px (`1024` bity, `0.0039 bpp`). Domyślny punkt odniesienia do badania przetrwania znaku poddanego silnym atakom sygnałowym i geometrycznym. Dla sieci neuronowych o ograniczonym wejściu realizowany przez kafelkowanie (tiling).
- **Profil B (Pojemnościowy / Standard Logo):** Binarne logo (1 bit/piksel) o rozmiarze `64 x 64` px (`4096` bitów, `0.0156 bpp` – dokładnie 1 bit na blok 8x8). Stanowi główny profil pojemnościowy dla transformat blokowych i falkowych, zgodny z wytycznymi raportów LeapSpace.
- **Profil C (Stres-test / Grayscale & Tekst):** Logo w odcieniach szarości (8 bitów/piksel) `64 x 64` px (`32 768` bitów, `0.125 bpp`) lub ciąg tekstowy. Służy jako test graniczny dla metod wysokopojemnościowych (np. LSB, wielobitowe DCT) oraz do oceny zachowania semantyki tekstu po atakach.

**Pre-processing i Scrambling:** `PayloadManager` automatycznie rzutuje ładunek do ustandaryzowanej, jednowymiarowej tablicy bitów `[0, 1, 1, 0...]` oraz opcjonalnie wykonuje deterministyczną permutację bitów (np. transformatą Arnolda lub PRNG ze stałym ziarnem `seed=42`), co chroni przed utratą spójnego obszaru graficznego przy atakach typu cropping.

## 4. Tryb Benchmarku i Pływ Danych (Workflow)
- **Zasilanie danymi:** Użytkownik wskazuje pojedynczy plik lub cały folder z obrazami, które należy przetworzyć.
- **Konfiguracja kaskadowa:** System umożliwia zdefiniowanie potoku pojedynczych operacji lub kaskady ataków (np. Oryginał -> Osadzenie znaku -> Rotacja -> Szum -> Kompresja -> Ekstrakcja).
- **Pliki tymczasowe i ponowne przetwarzanie:** Przetworzone pliki (zarówno obrazy ze znakiem, jak i po zaaplikowaniu ataków) są zapisywane w dedykowanym folderze tymczasowym. Umożliwia to ponowne przetwarzanie tego samego obrazu na kolejnych etapach analizy.
- **Gromadzenie dowodów:** Obrazy zniszczone w procesie ataków są zapisywane w dedykowanym folderze dowodowym (do wykorzystania w pracy inżynierskiej).
- **Raportowanie:** Wyniki metryk testowych zapisywane są do plików `.csv`, na podstawie których GUI renderuje interaktywne wykresy i tabele.
