# Założenia Projektowe: WATERapp (Engineering Thesis)

Jedyne źródło celu projektu, formatu obrazów, profili ładunku, zakresu funkcjonalnego oraz listy ataków. Sesja robocza i warstwy: `02_ARCHITECTURE.md`. Lista zadań: `instrukcje.md`.

## 1. Cel Główny
Lokalna, maksymalnie prosta aplikacja do oceny skuteczności i odporności algorytmów cyfrowego znakowania wodnego obrazów. Użytkownik wybiera obraz lub folder obrazów, algorytm lub kolejkę algorytmów, opcjonalny atak, odzyskuje znak i ogląda metryki dla pojedynczego obrazu albo statystykę dla zbioru. Wszystko jest dostępne równoważnie w GUI i w CLI.

## 2. Przestrzeń Wejściowa i Formaty (Obrazy)
- **Rozdzielczość:** Obrazy nośne są sztywno sprowadzane do `512 x 512` pikseli przez `ImageManager` przed przetwarzaniem.
- **Pomost YCbCr:** Aplikacja przyjmuje obrazy w odcieniach szarości (1 kanał) oraz RGB (3 kanały). `ImageManager` konwertuje obraz kolorowy przez `cv2.COLOR_RGB2YCrCb` i `cv2.COLOR_YCrCb2RGB`. Wtyczki `"Grayscale"` (LSB, DCT, DWT, DWT-DCT) otrzymują wyłącznie kanał luminancji `Y` o kształcie `(512, 512)`; po osadzeniu rdzeń scala `Y'` z oryginalnymi `Cb` i `Cr` z powrotem do RGB. Metryki niewidoczności liczone są na obrazie zrekonstruowanym do RGB (`03_TOOLS_AND_ENV.md` §3).
- **Zapis:** Obrazy etapów zapisywane są wyłącznie bezstratnie (PNG), aby zapis nie działał jak niezamierzony atak.

## 3. Ładunek Znaku Wodnego (Payload Profiles)
- **Profil A (bazowy, odpornościowy):** binarne logo `32 x 32` px, `1024` bity, `0.0039 bpp`. Domyślny profil.
- **Profil B (bazowy, pojemnościowy):** binarne logo `64 x 64` px, `4096` bitów, `0.0156 bpp` (1 bit na blok 8x8).
- **Profil C (Dodatek D1):** logo w odcieniach szarości `64 x 64` px, `32 768` bitów, lub ciąg tekstowy. Poza zakresem bazowym.

`PayloadManager` rzutuje logo do jednowymiarowej tablicy bitów `[0, 1, 1, 0...]` i odtwarza logo z bitów po ekstrakcji. Binaryzacja logo metodą Otsu. Scrambling ładunku (Arnold / PRNG) to Dodatek D2 i nie występuje w zakresie bazowym.

## 4. Zakres Funkcjonalny (Workflow)

### 4.1. Etapy
Potok składa się z czterech etapów, z których każdy można uruchomić samodzielnie w GUI i w CLI:

1. **Osadzenie (`embed`)** – obraz nośny + logo + wtyczka → obraz ze znakiem.
2. **Atak (`attack`, opcjonalny)** – obraz ze znakiem + atak lub kaskada ataków → obraz zaatakowany.
3. **Ekstrakcja (`extract`)** – obraz ze znakiem lub zaatakowany → odzyskane bity i logo.
4. **Ocena (`evaluate`)** – PSNR, SSIM, BER, NCC, czasy; wiersz w `results.csv`.

Reguły wejścia i wyjścia etapów oraz sesji roboczej: `02_ARCHITECTURE.md` §2–3.

### 4.2. Tryby analizy
- **Pojedyncza:** jeden obraz, jeden lub kilka algorytmów (kolejka), zero lub więcej ataków. Wynik: obrazy etapów obok siebie i tabela metryk.
- **Statystyczna:** folder obrazów × kolejka algorytmów × lista ataków. Wynik: `results.csv` oraz średnia i odchylenie standardowe metryk.

Oba tryby wykonuje ta sama funkcja silnika wywoływana w pętli.

### 4.3. Zamknięta lista ataków
| Nazwa (`attack`) | Parametr | Domyślnie |
|---|---|---|
| `jpeg` | `quality` (1–100) | 75 |
| `gaussian_noise` | `sigma` | 5.0 |
| `salt_pepper` | `amount` (0–1) | 0.01 |
| `gaussian_blur` | `kernel` (nieparzysty) | 3 |
| `median` | `kernel` (nieparzysty) | 3 |
| `rotation` | `angle` (stopnie) | 5.0 |
| `scaling` | `factor` (skalowanie i powrót do 512x512) | 0.5 |
| `cropping` | `fraction` (wyzerowany brzeg, 0–1) | 0.1 |

Kaskada to lista ataków z tej tabeli wykonywana po kolei. Atak zawsze zwraca obraz `512 x 512` `uint8`. Dodanie ataku spoza tabeli wymaga zmiany tego pliku i zgody użytkownika.

### 4.4. Zakres bazowy i dodatki
- **Zakres bazowy:** wtyczki LSB, DCT, DWT, DWT-DCT; profile A i B; 8 ataków; GUI z 6 zakładkami; CLI.
- **Dodatki (opcjonalne, wyłącznie na wyraźne polecenie użytkownika):** D1 Profil C i tekst, D2 scrambling, D3 HiDDeN-64, D4 trening adwersarialny. Specyfikacja: `aplikacja.md` §2.
