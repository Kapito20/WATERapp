# Algorytm LSB (Bamatraf-LSB-2010)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `plugins/classic/lsb_plugin.py` (klucz: `lsb`) |
| **Źródło naukowe** | A. Bamatraf, R. Ibrahim, M. N. B. Mohd Salleh, *„Digital Watermarking Algorithm Using LSB”*, IEEE ICCAIE 2010, Kuala Lumpur, s. 155–159, ISBN 978-1-4244-9055-4 |
| **Domena** | Przestrzenna (`Spatial`) — płaszczyzny bitowe kanału luminancji $Y$ |
| **Typ ekstrakcji** | Ślepa (`Blind`, `is_blind = True`) |
| **Obsługiwane profile** | Profil A (1024 bity), Profil B (4096 bitów) |
| **Pojemność domyślna** | 12 978 bitów (siatka $63 \times 103$ piksele × 2 bity/piksel) |
| **Parametry domyślne** | `start_row = 199`, `start_col = 0`, `step = 5`, `lower_bit_plane = 2` (3. i 4. LSB) |

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Metoda **LSB (Least Significant Bit)** jest najstarszą i najprostszą klasą znakowania w **domenie przestrzennej**, czyli bezpośrednio na wartościach liczbowych pikseli obrazu, bez przechodzenia do dziedziny częstotliwości.

Każdy piksel obrazu w skali szarości (lub kanału jasności $Y$ w modelu barw $\text{YCbCr}$) jest liczbą całkowitą bez znaku z zakresu $[0, 255]$, czyli 8-bitowym zapisem binarnym:

$$p = \sum_{k=0}^{7} b_k \cdot 2^k, \qquad b_k \in \{0, 1\}$$

gdzie $b_0$ jest **najmniej znaczącym bitem** (1. LSB, waga $2^0 = 1$), a $b_7$ — najbardziej znaczącym bitem (MSB, waga $2^7 = 128$). Z punktu widzenia ludzkiego wzroku (HVS — *Human Visual System*) drobne zmiany najmniej znaczących bitów nie powodują dostrzegalnej różnicy jasności.

Autorzy publikacji (Bamatraf i in., 2010) zastosowali wariant pośredni: zamiast modyfikować wyłącznie 1. LSB (skrajnie wrażliwy na najmniejsze zaburzenie), zapisują **po dwa bity znaku w jednym pikselu** — na **4. LSB** ($b_3$, waga $8$) oraz **3. LSB** ($b_2$, waga $4$). Aby zmniejszyć widoczność tej silniejszej modyfikacji i utrudnić jej wykrycie, znaku nie wpisuje się w każdy piksel po kolei, lecz w **rzadką, regularną siatkę pikseli** rozpoczynającą się od ustalonego punktu startowego $(y_0, x_0)$ i przesuwającą się co `step = 5` pikseli w poziomie i w pionie.

**Wykorzystane przekształcenia:**
1. **Pomost kolorystyczny $\text{RGB} \leftrightarrow \text{YCbCr}$ (po stronie silnika):** rozdzielenie obrazu kolorowego na luminancję $Y$ (jasność) i chrominancję $C_b, C_r$; znakowanie odbywa się wyłącznie w $Y$.
2. **Operacje bitowe (maskowanie i przesunięcia bitowe):** wyzerowanie wybranego bitu $k$ piksela maską binarną oraz wstawienie nowego bitu ładunku $w \in \{0, 1\}$:
   $$p' = \big(p \;\text{AND}\; \neg(1 \ll k)\big) \;\text{OR}\; (w \ll k)$$
   Przy losowych bitach ładunku i zapisie w 3. oraz 4. LSB ($k \in \{2, 3\}$) maksymalna zmiana piksela nośnego wynosi $\pm 12$, a wartość oczekiwana błędu kwadratowego pojedynczego piksela nośnego to:
   $$\mathbb{E}[\Delta Y^2] = \frac{1}{2}\cdot 4^2 + \frac{1}{2}\cdot 8^2 = 40$$

---

## 2. Wady i zalety

### Zalety
* **Znakomita jakość obrazu (wysoka niedostrzegalność):** ze względu na rzadką siatkę (`step = 5`) modyfikowana jest niewielka część pikseli (w Profilu A tylko 512 z 262 144 pikseli, czyli niespełna 0,2% obrazu), co daje PSNR powyżej 50 dB i SSIM > 0,995.
* **Bardzo duża szybkość i prostota obliczeniowa:** złożoność liniowa $O(N)$ względem liczby bitów, wyłącznie elementarne operacje bitowe (czas wykonania rzędu ułamka milisekundy).
* **Wysoka i łatwo skalowalna pojemność:** dla domyślnej siatki 12 978 bitów, a po zmniejszeniu kroku do `step = 1` (gęsta siatka) znacznie więcej; bez trudu mieści Profil A i B.
* **Ekstrakcja w pełni ślepa (`Blind`):** do odczytu znaku nie potrzeba oryginalnego obrazu nośnego.
* **Idealny punkt odniesienia (baseline):** pozwala jasno zademonstrować w benchmarku przewagę metod transformacyjnych (DCT, DWT, SVD) nad prostą metodą przestrzenną.

### Wady
* **Skrajna kruchość wobec ataków sygnałowych:** kompresja stratna JPEG, rozmycie, filtr medianowy i szum Gaussa zmieniają wartości większości pikseli i niemal całkowicie niszczą płaszczyzny bitowe (na 100 obrazach BOWS2 w Profilu A BER 0,41–0,47). Wyjątkiem jest szum sól i pieprz 1%: dotyka tylko 1% pikseli, więc rzadka siatka traci pojedyncze bity (BER 0,002).
* **Brak odporności na ataki geometryczne:** obrót o kilka stopni lub przeskalowanie przesuwa i interpoluje piksele, natychmiast rozrywając synchronizację stałej siatki współrzędnych.
* **Wrażliwość na przeniesienia bitowe:** już zmiana jasności o $\pm 1$ potrafi wywołać przeniesienie (np. $7 = 00000111_2 \to 8 = 00001000_2$), które przekłamuje jednocześnie 3. i 4. LSB. Dlatego metoda działa bez ataku bezbłędnie tylko dzięki addytywnemu scalaniu luminancji w silniku ($\text{RGB} + \delta Y$), które zachowuje $Y'$ dokładnie; scalanie z ponowną kwantyzacją chrominancji dawało na obrazach `classic` BER do ok. 0,02 bez ataku.
* **Niska odporność na analizę statystyczną (steganalizę):** regularny wzór siatki z krokiem 5 i modyfikacja płaszczyzn bitowych bez tajnego klucza permutacji są łatwe do wykrycia.

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Wyobraź sobie obraz jako wielką kratkowaną kartkę o rozmiarze $512 \times 512$ kratek. W każdej kratce zapisana jest jasność od `0` (czarny) do `255` (biały), którą możemy zapisać jako ciąg 8 zer i jedynek (np. liczba `150` to `10010110`). Nie zmieniamy wszystkich kratek, tylko przeskakujemy co 5 kratek w prawo i co 5 w dół (zaczynając od wiersza 199). W każdej odwiedzonej kratce podmieniamy jej **czwartą i trzecią cyfrę od prawej** na kolejne dwa bity naszego tajnego znaku. Oko tego nie zauważy, bo zmieniliśmy jasność tylko o kilka punktów i tylko w co 25. kratce.

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Walidacja i przygotowanie danych:**
  1. Sprawdź, czy obraz wejściowy to macierz $512 \times 512$ typu `uint8` (kanał $Y$), a ładunek to wektor zer i jedynek.
  2. Jeśli ładunek jest dłuższy niż pojemność siatki, weź wyłącznie tyle pierwszych bitów, ile zmieści siatka (`effective_capacity_bits()`).
  3. Utwórz kopię obrazu, aby nie zmieniać oryginału.
* **Etap 2 — Wyznaczenie siatki pikseli nośnych:**
  1. Wygeneruj listę wierszy: `start_row`, `start_row + step`, `start_row + 2*step`, … dopóki numer wiersza jest mniejszy niż `512` (domyślnie: `199, 204, 209, ..., 509`).
  2. Wygeneruj listę kolumn: `start_col`, `start_col + step`, … dopóki numer kolumny jest mniejszy niż `512` (domyślnie: `0, 5, 10, ..., 510`).
  3. Złóż pary współrzędnych `(wiersz, kolumna)` czytane wiersz po wierszu (kolejność rastrowa).
* **Etap 3 — Zapis bitów w płaszczyznach bitowych:**
  1. Podziel wektor bitów ładunku na pary: bity o numerach parzystych ($0, 2, 4, \dots$) trafiają na wyższą płaszczyznę (`upper_bit_plane = lower_bit_plane + 1`, domyślnie bit nr 3 — czyli 4. od prawej), a bity nieparzyste ($1, 3, 5, \dots$) na niższą płaszczyznę (`lower_bit_plane`, domyślnie bit nr 2 — czyli 3. od prawej).
  2. Dla każdego kolejnego piksela `k` z siatki wyzeruj w jego zapisie binarnym odpowiednie bity i wpisz w ich miejsce parę bitów znaku.
* **Etap 4 — Finalizacja obrazu:**
  1. Upewnij się, że wszystkie wartości pikseli mieszczą się w `[0, 255]` typu `uint8`, i zwróć oznakowany kanał $Y'$.

```text
ALGORYTM ZNAKOWANIE_LSB(obraz_Y[512x512], bity[0..N-1], start_row=199, start_col=0, step=5, plane=2)
WEJŚCIE:  obraz_Y (liczby 0..255), wektor bitów bity ∈ {0, 1}
WYJŚCIE:  obraz_znakowany[512x512]

ETAP 1: Przygotowanie siatki
  1. siatka ← pusta lista współrzędnych (wiersz, kolumna)
  2. DLA wiersz = start_row, start_row + step, ... dopóki wiersz < 512:
       DLA kol = start_col, start_col + step, ... dopóki kol < 512:
           dodaj (wiersz, kol) do siatka
  3. pojemność ← 2 * długość(siatka)
  4. K ← min(N, pojemność)
  5. obraz_znakowany ← kopia(obraz_Y)

ETAP 2: Wpisywanie par bitów
  6. k ← 0
  7. DOPÓKI 2*k < K:
       (w, c) ← siatka[k]
       piksel ← obraz_znakowany[w, c]
       // Bit 2*k trafia do wyższej płaszczyzny (domyślnie 4. LSB = pozycja bitowa plane + 1)
       ustaw bit numer (plane + 1) w piksel na wartość bity[2*k]
       // Bit 2*k + 1 trafia do niższej płaszczyzny (domyślnie 3. LSB = pozycja bitowa plane)
       JEŻELI 2*k + 1 < K:
           ustaw bit numer (plane) w piksel na wartość bity[2*k + 1]
       obraz_znakowany[w, c] ← piksel
       k ← k + 1

ETAP 3: Zwrócenie wyniku
  8. ZWRÓĆ obraz_znakowany (uint8 w zakresie 0..255)
```

### 3.2. Ekstrakcja (odczyt — `extract`)

* **Etap 1 — Przygotowanie:**
  1. Sprawdź poprawność obrazu (macierz $512 \times 512$, `uint8`) oraz nieujemną oczekiwaną długość `expected_length`.
  2. Utwórz pusty wektor wynikowy wypełniony samymi zerami długości `expected_length` (gdyby zażądano więcej bitów niż pojemność siatki, brakujący ogon zostanie zerami).
* **Etap 2 — Odczyt tych samych pikseli siatki:**
  1. Wyznacz dokładnie tę samą siatkę `(wiersz, kolumna)` co przy znakowaniu (nie potrzeba oryginału obrazu).
  2. Dla każdego kolejnego piksela `k` odczytaj bit z pozycji `plane + 1` (zapisz na pozycji `2*k` wyniku) oraz bit z pozycji `plane` (zapisz na pozycji `2*k + 1` wyniku), wykonując przesunięcie bitowe w prawo i maskę `& 1`.
* **Etap 3 — Zwrócenie znaku:**
  1. Zwróć odczytany wektor bitów `{0, 1}`.

```text
ALGORYTM EKSTRAKCJA_LSB(obraz_Y[512x512], expected_length, start_row=199, start_col=0, step=5, plane=2)
WEJŚCIE:  obraz_Y (potencjalnie po ataku), expected_length (ile bitów odczytać)
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Inicjalizacja
  1. wyznacz listę współrzędnych siatka tak samo jak w ZNAKOWANIE_LSB
  2. odczytane ← tablica zer o długości expected_length
  3. M ← min(expected_length, 2 * długość(siatka))

ETAP 2: Odczyt par bitów
  4. k ← 0
  5. DOPÓKI 2*k < M:
       (w, c) ← siatka[k]
       piksel ← obraz_Y[w, c]
       odczytane[2*k] ← (piksel >> (plane + 1)) AND 1
       JEŻELI 2*k + 1 < M:
           odczytane[2*k + 1] ← (piksel >> plane) AND 1
       k ← k + 1

ETAP 3: Zwrócenie wyniku
  6. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Pominięcie 10-bitowego nagłówka długości z artykułu:** publikacja zapisywała długość napisu ASCII w pierwszych 5 pikselach siatki (limit 1023 znaki). W `WATERapp` długość przekazuje kontrakt (`expected_length`), a nagłówek uszkodzony atakiem uniemożliwiałby poprawny odczyt ustalonej liczby bitów.
2. **Naprawa błędu w pseudokodzie ekstrakcji artykułu (rys. 4):** oryginalny pseudokod ekstrakcji pomijał warunek `if x > m` zawijania do kolejnego wiersza (obecny w osadzaniu na rys. 3). Implementacja używa dokładnie tej samej dwuwymiarowej siatki współrzędnych w obu metodach.
3. **Przeliczenie indeksów MATLAB → NumPy:** punkt startowy `y = 200, x = 1` (indeksowanie od 1) przeliczono na `start_row = 199, start_col = 0` (indeksowanie od 0).
4. **Uparametryzowanie stałych artykułu i dynamiczna pojemność:** `step` oraz `lower_bit_plane` udostępniono jako parametry sterowalne (`tunable = True`), przy czym `lower_bit_plane = 0` odtwarza klasyczny 2-bitowy LSB. Nadpisano metodę `effective_capacity_bits()`, aby zmiana `step` (np. `step = 20` → 832 bity) poprawnie aktualizowała `capacity_bits`, `bpp`, `BER` i `NCC`.
5. **Brak kalibracji do PSNR 40 dB:** metoda LSB pełni rolę punktu odniesienia o stałej sile płaszczyzn bitowych i jest zwolniona z kalibracji. Na `src/example.png` uzyskuje PSNR (RGB) = **57,91 dB** i SSIM = 0,9991 dla Profilu A oraz **51,58 dB** i 0,9971 dla Profilu B; BER = 0 w obu profilach, także po przejściu $Y' \to \text{RGB} \to Y$. Model $\mathbb{E}[\Delta Y^2] = 40$ na piksel nośny przewiduje 59,2 dB na $Y$ w Profilu A (pomiar 59,16 dB).
6. **Praca na kanale luminancji $Y$:** zamiast obrazu wyłącznie szarego zastosowano wspólny pomost $\text{RGB} \leftrightarrow \text{YCbCr}$ (dla obrazu wejściowego w skali szarości wynik jest identyczny z oryginałem artykułu).

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2)

Źródło: sesje `bows100_A_compare_all7_logo` (Profil A), `bows100_B_compare_classic6_logo` (Profil B) i `bows100_A_fpr_all7_rand42` (FPR). W nawiasach kwadratowych 95% CI średniej.

| Metryka | Profil A (1024 bity) | Profil B (4096 bitów) |
|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 57,87 ± 0,47 [57,77; 57,96]; 55,85–59,62 | 51,74 ± 0,25 [51,69; 51,79]; 50,67–52,26 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9995 ± 0,0004 [0,9994; 0,9995] | 0,9981 ± 0,0014 [0,9978; 0,9983] |
| **BER bez ataku** (średnia) | 0,0000 (maks. 0,0000) | 0,0000 (maks. 0,0000) |
| **Obrazy spełniające progi bez ataku** | 100/100 | 100/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,351 [0,349; 0,353] | 0,352 [0,350; 0,353] |
| **Najmniejszy BER (3 ataki)** | sól i pieprz 1% – 0,002; wycięcie 10% – 0,016; szum σ = 5 – 0,408 | sól i pieprz 1% – 0,004; wycięcie 10% – 0,024; szum σ = 5 – 0,396 |
| **Największy BER (3 ataki)** | obrót 5° – 0,497; skala 0,5 – 0,490; JPEG 75 – 0,472 | obrót 5° – 0,499; skala 0,5 – 0,491; rozmycie 3 – 0,475 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,498 / 0,481 | 0,501 / 0,537 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,500 | — |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 0,3 / 0,1 | 0,3 / 0,0 |

### 5.2. Ocena i wnioski

* **Niedostrzegalność (jakość wizualna):** najwyższa w zestawie (57,87 dB i SSIM 0,9995 w Profilu A, 51,74 dB w Profilu B). Siła jest stała, więc rozrzut między obrazami jest mały, a przewaga nad metodami skalibrowanymi do 40 dB nie jest zyskiem konstrukcji, lecz skutkiem zmiany 0,2% pikseli.
* **Odporność na ataki sygnałowe, geometryczne i DL:** metoda krucha. JPEG, rozmycie, mediana, skalowanie i obrót dają BER 0,45–0,50, czyli odczyt losowy. Przetrwać może tylko to, co nie dotyka większości pikseli: szum sól i pieprz 1% (BER 0,002, najlepszy wynik zestawu) i wycięcie 10% brzegu (0,016). Oba ataki DL niszczą znak (0,498 i 0,481).
* **Przydatność praktyczna i rola w porównaniu:** ukrywanie danych w kanale bezstratnym oraz punkt odniesienia, który pokazuje koszt odporności w pozostałych metodach. Najszybsza wtyczka zestawu (poniżej 1 ms).
* **Werdykt:** bezbłędny odczyt bez ataku na wszystkich 100 obrazach, brak odporności; nie nadaje się do ochrony obrazów, które będą kompresowane lub przetwarzane.

---

## 6. Odwołania wewnętrzne repozytorium

Zwolnienie z kalibracji: `agents/project_rules/01_PROJECT_ASSUMPTIONS.md` §4.4; dynamiczna pojemność: etap `9.1`; scalanie luminancji: etap `19.0a` (`logs/dev_journal.md`, 2026-11-29); zestawienie: `docs/dokumentacja.md` §4.2 i §8.
