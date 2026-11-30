# Algorytm DCT (Chang-DCT-2007)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `plugins/classic/dct_plugin.py` (klucz: `dct`) |
| **Źródło naukowe** | C.-C. Chang, C.-C. Lin, C.-S. Tseng, W.-L. Tai, *„Reversible hiding in DCT-based compressed images”*, Information Sciences 177 (2007), s. 2768–2786, DOI: 10.1016/j.ins.2007.02.019 |
| **Domena** | Częstotliwościowa (`DCT`) — blokowa $8 \times 8$ kanału luminancji $Y$ |
| **Typ ekstrakcji** | Ślepa (`Blind`, `is_blind = True`) |
| **Obsługiwane profile** | Profil A (1024 bity), Profil B (4096 bitów) |
| **Pojemność domyślna** | Maks. 8192 bity ($4096 \text{ bloków} \times L = 2$ zbiory, zależna od obrazu) |
| **Parametry domyślne** | `seed = 42`, `quant_scale = 0.7`, `num_sets = 2` ($L = 2$) |

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Metoda Chang i in. (2007) należy do klasy **odwracalnego ukrywania danych (RDH — *Reversible Data Hiding*)** w dziedzinie **dwuwymiarowej dyskretnej transformaty kosinusowej (2D DCT-II)** stosowanej w standardzie JPEG. W odróżnieniu od klasycznych, odpornych metod średniopasmowych DCT, metoda ta wykorzystuje statystyczną własność naturalnych obrazów: po podziale na bloki $8 \times 8$ i skwantowaniu współczynników częstotliwościowych, większość współczynników wysokich częstotliwości (prawy dolny róg bloku) przyjmuje wartość **zero**.

**Wykorzystane przekształcenia:**
1. **Blokowa 2D DCT-II ($8 \times 8$):** przekształca blok pikseli $f(x, y)$ w macierz 64 współczynników częstotliwościowych $F(u, v)$:
   $$F(u, v) = \frac{1}{4}\alpha(u)\alpha(v) \sum_{x=0}^{7} \sum_{y=0}^{7} f(x, y) \cos\!\left(\frac{(2x+1)u\pi}{16}\right) \cos\!\left(\frac{(2y+1)v\pi}{16}\right)$$
   gdzie $\alpha(0) = 1/\sqrt{2}$, a $\alpha(k) = 1$ dla $k > 0$. Współczynnik $F(0,0)$ to składowa stała **DC** (średnia jasność bloku), a pozostałe 63 to składowe zmienne **AC** (detale od niskich do najwyższych częstotliwości).
2. **Kwantyzacja tablicą luminancji JPEG:** współczynniki dzielone są przez skalowane kroki standardowej tablicy luminancji $Q(u, v)$ i zaokrąglane do liczb całkowitych:
   $$q(u, v) = \operatorname{round}\!\left(\frac{F(u, v)}{\text{quant\_scale} \cdot Q(u, v)}\right)$$
3. **Przekątne zbiory współczynników $R_1, R_2, \dots, R_L$ (bez DC):** współczynniki bloku grupuje się w przekątne równoległe do głównej (od prawego dolnego rogu — najwyższych częstotliwości — w stronę niskich częstotliwości). Np. $R_1 = [(7,7), (6,6), \dots, (1,1)]$, $R_2 = [(7,6), (6,5), \dots, (1,0)]$.
4. **Kodowanie w ciągach wiodących zer:** jeśli zbiór $R_i$ zaczyna się od co najmniej dwóch zer ($b_i \ge 2$), to **przedostatnie zero** tego ciągu ($z_{i,2}$) służy do zapisu jednego bitu:
   * bit `0` $\to$ pozostawia $z_{i,2} = 0$,
   * bit `1` $\to$ zmienia $z_{i,2}$ na losowe $+1$ lub $-1$.
   Aby dekoder nie pomylił naturalnego współczynnika $\pm 1$ z osadzonym bitem `1`, przed osadzaniem eliminuje się trzy **warunki niejednoznaczne (A, B, C)** — zwiększając moduł pierwszego niezerowego współczynnika o $1$ zawsze wtedy, gdy bezpośrednio za nim stoi zero.
5. **Dekwantyzacja i odwrotna 2D IDCT:** powrót do wartości pikseli $f'(x, y)$ z zachowaniem zakresu $[0, 255]$.

---

## 2. Wady i zalety

### Zalety
* **Bezstratny odczyt bez ataku (BER = 0):** po wprowadzeniu kompensacji obcinania odczyt bez ataku dla Profilu A i B jest bezbłędny.
* **Ekstrakcja ślepa (`Blind`) i wysoka pojemność:** nie wymaga oryginalnego nośnika, a przy $L = 2$ oferuje do 8192 bitów (i aż do $4096 \cdot 9 = 36\,864$ bitów dla $L = 9$).
* **Teoretyczna odwracalność (RDH):** w pełnym protokole JPEG metoda pozwala po ekstrakcji odzyskać oryginalne skwantowane współczynniki nośnika.
* **Wykorzystanie standardowych bloków $8 \times 8$ DCT:** naturalna zgodność ze strukturą kompresji JPEG (przy tej samej tablicy kwantyzacji i braku ponownej silnej kompresji).

### Wady
* **Wysoka kruchość i efekt domina (desynchronizacja):** bity są osadzane **sekwencyjnie** wyłącznie w zbiorach spełniających warunek $b_i \ge 2$. Jeśli atak (szum, filtr medianowy, silniejszy JPEG, blur) sprawi, że w jednym bloku zbiór przestanie być osadzalny lub pojawi się nowy fałszywy zbiór, **wszystkie kolejne bity przesuwają się o jedną pozycję** i BER skacze w okolice $0{,}5$ (a dla niezbalansowanego logo nawet $0{,}62$).
* **Wrażliwość na ataki geometryczne:** brak mechanizmu synchronizacji siatki bloków $8 \times 8$ przy obrocie, skalowaniu i kadrowaniu.
* **Pojemność zależna od treści obrazu:** obrazy bardzo silnie teksturowane (mało zer w wysokich częstotliwościach) mają mniejszą rzeczywistą pojemność niż górny limit $4096 \cdot L$.
* **Obciążenie ekstrakcji ku zerom na czystych obrazach (FPR):** w obrazach nieznakowanych większość wysokoczęstotliwościowych przekątnych składa się z samych zer, więc reguły ekstrakcji zwracają głównie zera (dla logo o udziale jedynek $p$ BER obrazu nieznakowanego wynosi $\approx p$, np. ok. $0{,}61$ dla logo z 62% jedynek, a dla ładunku `random` poprawne $\approx 0{,}50$).

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Podziel obraz na 4096 małych kafelków $8 \times 8$ pikseli i zamień każdy kafelek z jasności pikseli na „przepis z fal” (DCT) — od spokojnych zmian jasności w lewym górnym rogu do najdrobniejszych szumów w prawym dolnym rogu. Drobne szumy po zaokrągleniu (kwantyzacji) prawie zawsze wychodzą równe `0`. Czytamy więc przekątną od prawego dolnego rogu jak ciąg liczb, np. `[0, 0, 0, 5, -2, ...]`. Jeśli na początku stoją co najmniej dwa zera, to w **przedostatnim zerze** (tu na pozycji 2.) ukrywamy jeden bit: dla `0` nic nie zmieniamy, a dla `1` wstawiamy `+1` albo `-1`. Żeby przy odczycie nie pomylić naszego `±1` z liczbą, która już tam była, najpierw lekko „odsuwamy” podejrzane jedynki od zera (zamieniając `1` na `2`, a `-1` na `-2`).

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Podział na bloki i tajna kolejność:**
  1. Podziel kanał $Y$ ($512 \times 512$) na 4096 bloków $8 \times 8$ pikseli.
  2. Użyj generatora losowego z kluczem `seed`, aby wyznaczyć losową kolejność odwiedzania bloków (dzięki temu krótszy znak rozkłada się równomiernie po całym obrazie).
* **Etap 2 — Transformata DCT i kwantyzacja wybranych przekątnych:**
  1. Dla kolejnego bloku policz 2D DCT.
  2. Z bloku wybierz $L$ (`num_sets`) przekątnych $R_1, \dots, R_L$ czytanych od najwyższych częstotliwości do najniższych (bez DC).
  3. Podziel wartości na przekątnej przez krok `quant_scale * Q(u, v)` i zaokrąglij do najbliższej liczby całkowitej.
* **Etap 3 — Usunięcie niejednoznaczności (warunki A, B, C):**
  1. Policz długość ciągu wiodących zer `b` na początku przekątnej.
  2. Jeśli po pierwszym niezerowym współczynniku `x` stoi bezpośrednio `0` (i zachodzi jeden z trzech przypadków: `b >= 2`, `b == 0` lub `b == 1`), zwiększ wartość bezwzględną `x` o 1 (dodatnią o `+1`, ujemną o `-1`), aby nigdy nie wynosiła `±1`.
* **Etap 4 — Osadzenie bitu w ciągu zer:**
  1. Jeśli długość ciągu wiodących zer `b >= 2`:
     * dla bitu `0`: pozostaw przedostatnie zero (indeks `b - 2`) równe `0`,
     * dla bitu `1`: wpisz w indeks `b - 2` losowo `+1` lub `-1` (z generatora `seed`).
     * przejdź do kolejnego bitu ładunku.
  2. Jeśli `b < 2`, zbiór pomijamy (nie niesie bitu — dekoder też go rozpozna i pominie).
* **Etap 5 — Rekonstrukcja bloku i kompensacja obcinania:**
  1. Pomnóż zmodyfikowane przekątne z powrotem przez krok kwantyzacji i policz odwrotną 2D IDCT.
  2. Jeśli piksele bloku wyszły poza `[0, 255]`, przesuń cały blok o jedną stałą wartość tak, aby zmieścił się w `[0, 255]` (stała zmienia tylko składową DC, więc nie psuje przekątnych AC!).
  3. Po zakończeniu wszystkich bitów złóż bloki w obraz $512 \times 512$ i zaokrąglij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_DCT_CHANG(obraz_Y[512x512], bity[0..N-1], seed=42, quant_scale=0.7, L=2)
WEJŚCIE:  obraz_Y, wektor bitów bity ∈ {0, 1}
WYJŚCIE:  obraz_znakowany[512x512]

ETAP 1: Podział na bloki i kolejność
  1. bloki[0..4095] ← podziel obraz_Y na bloki 8x8
  2. kolejność ← losowa permutacja liczb 0..4095 wygenerowana z seed
  3. nr_bitu ← 0

ETAP 2: Przetwarzanie bloków i przekątnych
  4. DLA KAŻDEGO idx z kolejność:
       JEŻELI nr_bitu >= N: PRZERWIJ
       F ← DCT_2D(bloki[idx])
       DLA s = 1 .. L:
           JEŻELI nr_bitu >= N: PRZERWIJ
           kroki ← quant_scale * tablica_JPEG[pozycje_przekątnej(s)]
           poziomy ← ZAOKRĄGLIJ(F[pozycje_przekątnej(s)] / kroki)

           // Etap 3: Eliminacja niejednoznaczności (warunki A, B, C)
           b ← liczba zer na początku tablicy poziomy
           JEŻELI (b < długość(poziomy) - 1) ORAZ (poziomy[b + 1] == 0):
               JEŻELI b >= 2 LUB b == 0 LUB b == 1:
                   poziomy[b] ← poziomy[b] + ZNAK(poziomy[b])

           // Etap 4: Osadzanie jednego bitu
           JEŻELI b >= 2:
               JEŻELI bity[nr_bitu] == 1:
                   poziomy[b - 2] ← losowo {-1 lub +1} (z generatora seed)
               INACZEJ:
                   poziomy[b - 2] ← 0
               nr_bitu ← nr_bitu + 1

           F[pozycje_przekątnej(s)] ← poziomy * kroki

       // Etap 5: Odwrotna DCT i kompensacja obcinania DC
       blok_nowy ← IDCT_2D(F)
       blok_nowy ← przesuń o stałą, by mieścił się w [0, 255]
       bloki[idx] ← blok_nowy

  5. obraz_znakowany ← złóż bloki w macierz 512x512, przytnij do [0, 255], zaokrąglij do uint8
  6. ZWRÓĆ obraz_znakowany
```

### 3.2. Ekstrakcja (odczyt — `extract`)

* **Etap 1 — Identyczny podział i kolejność:**
  1. Podziel badany obraz $Y'$ na 4096 bloków $8 \times 8$ i wygeneruj tę samą permutację bloków z `seed`.
  2. Utwórz tablicę `odczytane` o długości `expected_length` wypełnioną zerami.
* **Etap 2 — Odczyt regułami 1–6 z każdej przekątnej:**
  1. Dla kolejnego bloku policz 2D DCT i skwantuj przekątne $R_1, \dots, R_L$ tym samym krokiem `quant_scale * Q`.
  2. Znajdź pierwszy niezerowy element na przekątnej (indeks `first`):
     * **Same zera** (brak niezerowego elementu): odczytaj bit **`0`**.
     * **Pierwszy niezerowy ma wartość `±1` i bezpośrednio za nim stoi `0`**: odczytaj bit **`1`** (to właśnie wstawione wcześniej `±1` przed pozostałym zerem!).
     * **Przed pierwszym niezerowym stoją co najmniej dwa zera (`first >= 2`)**: odczytaj bit **`0`**.
     * **W każdym innym przypadku**: przekątna nie niesie bitu (zwróć `brak` i przejdź dalej).
* **Etap 3 — Zakończenie:**
  1. Zatrzymaj pętlę po odczytaniu `expected_length` bitów (jeśli w obrazie było mniej zbiorów osadzalnych, reszta zostaje zerami) i zwróć wynik.

```text
ALGORYTM EKSTRAKCJA_DCT_CHANG(obraz_Y[512x512], expected_length, seed=42, quant_scale=0.7, L=2)
WEJŚCIE:  obraz_Y (potencjalnie po ataku), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Inicjalizacja
  1. bloki[0..4095] ← podziel obraz_Y na bloki 8x8
  2. kolejność ← ta sama permutacja liczb 0..4095 z seed
  3. odczytane ← tablica zer o długości expected_length
  4. nr_bitu ← 0

ETAP 2: Odczyt z przekątnych (reguły 1–6)
  5. DLA KAŻDEGO idx z kolejność:
       JEŻELI nr_bitu >= expected_length: PRZERWIJ
       F ← DCT_2D(bloki[idx])
       DLA s = 1 .. L:
           JEŻELI nr_bitu >= expected_length: PRZERWIJ
           kroki ← quant_scale * tablica_JPEG[pozycje_przekątnej(s)]
           poziomy ← ZAOKRĄGLIJ(F[pozycje_przekątnej(s)] / kroki)

           JEŻELI wszystkie elementy w poziomy są równe 0:
               bit ← 0
           INACZEJ:
               first ← indeks pierwszego niezerowego elementu w poziomy
               następnik_zero ← (first + 1 < długość(poziomy)) ORAZ (poziomy[first + 1] == 0)
               JEŻELI |poziomy[first]| == 1 ORAZ następnik_zero:
                   bit ← 1
               INACZEJ JEŻELI first >= 2:
                   bit ← 0
               INACZEJ:
                   bit ← BRAK   // zbiór bez bitu, pomiń

           JEŻELI bit != BRAK:
               odczytane[nr_bitu] ← bit
               nr_bitu ← nr_bitu + 1

ETAP 3: Zwrócenie wyniku
  6. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Wybór artykułu źródłowego:** spośród publikacji DCT w literaturze wybrano Chang i in. (2007), gdyż druga rozważana praca (Barni i in., 1998) jest metodą zero-bitową (sama detekcja obecności znaku) i nie osiągała BER $\le 0{,}01$ przy 1024 bitach i 40 dB. Rolę odpornej metody średniopasmowej DCT pełni osobna wtyczka DCT-STDM (Chen i Wornell 2001), a `dct_plugin.py` pozostaje reprezentantem klasy RDH (nazwa w aplikacji: `DCT-RDH`).
2. **Kwantyzacja wyłącznie wybranych przekątnych w blokach niosących bity:** w oryginalnej pracy nośnikiem był już skompresowany strumień JPEG. Na nieskompresowanym obrazie PNG kwantyzacja całego bloku $8 \times 8$ sama obniżyłaby PSNR poniżej 40 dB (z tego samego powodu pominięto bezstratne kodowanie RLE i Huffmana).
3. **Kompensacja obcinania DC (`_compensate_clipping`):** w płaskich, nasyconych blokach ($Y = 0$ lub $255$) dodanie oscylacji $\pm 1 \cdot \Delta$ po IDCT było ucinane przez `np.clip`, co obcinało połowę amplitudy i dawało BER = $0{,}02\text{--}0{,}04$ bez ataku. Przesunięcie całego bloku o stałą modyfikuje wyłącznie składową DC (nienależącą do $R_i$), redukując BER bez ataku do dokładnie `0,0000` kosztem ok. 2 dB PSNR.
4. **Kalibracja parametrów domyślnych:** przyjęto `num_sets = 2` (zamiast $L = 9$, które w artykule daje PSNR $< 30$ dB) oraz `quant_scale = 0.7` (mnożnik z rys. 9 artykułu). Na `src/example.png` dla Profilu A daje to **PSNR = 40,95 dB**, SSIM = 0,9838, BER = 0. Wartości z kalibracji, wykonanej przed wprowadzeniem addytywnego scalania luminancji: `0.46` → 42,31 dB, `0.65` → 40,28 dB, `0.70` → 39,97 dB, `0.75` → 39,65 dB, `1.00` → 37,72 dB. Dla Profilu B przy tej samej sile PSNR spada do 35,58 dB, a SSIM do 0,9425 (4× więcej bitów).
5. **Warunki brzegowe i dynamiczna pojemność:** brakujący element $r_{i,j+1}$ na końcu przekątnej traktowany jest jako niezerowy (zgodnie z równaniem 4), a korekty A/B/C obejmują każde $x \ne 0$. Metoda `effective_capacity_bits()` zwraca `4096 * self.num_sets`. Procedurę odtwarzania nośnika (równ. 7–9) pominięto, ponieważ kontrakt benchmarku ocenia wyłącznie ekstrakcję znaku.
6. **Obserwacja metodologiczna FPR:** udokumentowano naturalną przewagę zer przy ekstrakcji z czystych obrazów oraz wynikającą stąd konieczność stosowania zbalansowanego ładunku `random` w pomiarach FPR.

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2)

Źródło: sesje `bows100_A_compare_all7_logo` (Profil A), `bows100_B_compare_classic6_logo` (Profil B) i `bows100_A_fpr_all7_rand42` (FPR). W nawiasach kwadratowych 95% CI średniej.

| Metryka | Profil A (1024 bity) | Profil B (4096 bitów) |
|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 39,27 ± 3,32 [38,62; 39,93]; 32,94–51,61 | 33,38 ± 3,30 [32,73; 34,04]; 26,90–45,64 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9869 ± 0,0030 [0,9863; 0,9875] | 0,9505 ± 0,0108 [0,9484; 0,9527] |
| **BER bez ataku** (średnia) | 0,0000 (maks. 0,0000) | 0,0000 (maks. 0,0000) |
| **Obrazy spełniające progi bez ataku** | 59/100 | 4/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,290 [0,287; 0,293] | 0,287 [0,283; 0,290] |
| **Najmniejszy BER (3 ataki)** | JPEG 75 – 0,000; szum σ = 5 – 0,057; wycięcie 10% – 0,080 | JPEG 75 – 0,000; szum σ = 5 – 0,059; wycięcie 10% – 0,071 |
| **Największy BER (3 ataki)** | obrót 5° – 0,480; mediana 3 – 0,459; skala 0,5 – 0,445 | obrót 5° – 0,468; mediana 3 – 0,445; skala 0,5 – 0,436 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,477 / 0,017 | 0,463 / 0,016 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,502 | — |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 21,1 / 8,6 | 53,6 / 17,7 |

### 5.2. Ocena i wnioski

* **Niedostrzegalność (jakość wizualna):** średnio 39,27 dB w Profilu A, ale z rozrzutem 32,94–51,61 dB: kwantyzacja usuwa tym więcej energii, im bogatsza jest tekstura (korelacja rang PSNR z gradientem nośnika −0,93). Próg PSNR ≥ 38 dB spełnia 59 ze 100 obrazów, a w Profilu B (33,38 dB) tylko 4.
* **Odporność na ataki sygnałowe, geometryczne i DL (kontekst RDH):** znak przechodzi JPEG 75 (BER 0,0002), bo kwantyzacja JPEG jest zgodna ze strukturą znaku, i słabą perturbację `dl_adv` (0,017). Szum sól i pieprz (0,408), filtry (0,393 i 0,459), skalowanie, obrót i `dl_regen` przesuwają sekwencję bitów i dają odczyt bliski losowemu.
* **Porównanie z odporną metodą DCT (DCT-STDM):** przy zbliżonym PSNR i tej samej dziedzinie DCT-STDM ma niższy średni BER po atakach klasycznych (0,217 wobec 0,290), bo każdy bit ma własny blok i błąd nie przenosi się na kolejne.
* **Werdykt:** metoda odwracalnego ukrywania danych o dużej pojemności, odporna tylko na JPEG o wysokiej i średniej jakości. W zestawie pełni rolę kruchego punktu odniesienia w dziedzinie DCT.

---

## 6. Odwołania wewnętrzne repozytorium

Wybór artykułu: `logs/dev_journal.md` wpis 20; kompensacja obcinania: wpis 21; pojemność: etap `9.1`; notatka o FPR: etap `9.3`; rola wobec DCT-STDM: cel 13 (decyzja z 2026-11-26); zestawienie: `docs/dokumentacja.md` §4.3 i §8.
