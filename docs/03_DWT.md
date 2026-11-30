# Algorytm DWT (Kundur-DWT-1998)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `plugins/classic/dwt_plugin.py` (klucz: `dwt`) |
| **Źródło naukowe** | D. Kundur, D. Hatzinakos, *„Digital watermarking using multiresolution wavelet decomposition”*, Proc. IEEE ICASSP 1998, vol. 5, s. 2969–2972, DOI: 10.1109/ICASSP.1998.678149 |
| **Domena** | Falkowa (`DWT`) — wielopoziomowa dekompozycja podpasm szczegółów kanału $Y$ |
| **Typ ekstrakcji** | Ślepa (`Blind`, `is_blind = True`) |
| **Obsługiwane profile** | Profil A (1024 bity), Profil B (4096 bitów) |
| **Pojemność domyślna** | 4096 bitów przy $L = 3$ (zależna od `level`: $(512 / 2^L)^2$) |
| **Parametry domyślne** | `seed = 42`, `wavelet = "db5"`, `level = 3`, `q = 3`, `extraction_levels = "all"` |

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Metoda Kundur i Hatzinakosa (1998) to jedna z klasycznych, ślepych metod znakowania w **dziedzinie wielorozdzielczej dyskretnej transformaty falkowej (2D DWT)**. W przeciwieństwie do blokowej transformaty DCT, transformata falkowa analizuje cały obraz jednocześnie w wielu skalach (rozdzielczościach), co dobrze odpowiada sposobowi, w jaki ludzki układ wzrokowy przetwarza krawędzie i tekstury.

**Wykorzystane przekształcenia:**
1. **Wielopoziomowa 2D DWT (falka Daubechies 10-punktowa, `db5`):**
   Na każdym poziomie rozkładu $l = 1, \dots, L$ obraz (a na kolejnych poziomach jego przybliżenie $cA_{l-1}$) dzielony jest na cztery podpasma o dwukrotnie mniejszym boku:
   * $cA_l$ (LL) — **aproksymacja** (rozmyta miniaturka obrazu, najwięcej energii — w tym algorytmie pozostaje **nietknięta**, aby chronić jakość wizualną),
   * $cH_l$ (LH) — **szczegóły poziome**,
   * $cV_l$ (HL) — **szczegóły pionowe**,
   * $cD_l$ (HH) — **szczegóły diagonalne**.
   W trybie `periodization` obraz $512 \times 512$ daje dokładnie rozmiary potęg dwójki: $256 \times 256$ ($l=1$), $128 \times 128$ ($l=2$) oraz $64 \times 64$ ($l=3$).
2. **Kwantyzacja adaptacyjna środkowego współczynnika trójki $(h, v, d)$:**
   Dla każdego punktu $(m, n)$ na poziomie $l$ bierzemy trójkę odpowiadających sobie współczynników szczegółów $(cH_l(m,n),\, cV_l(m,n),\, cD_l(m,n))$ i sortujemy je rosnąco:
   $$f_{k_1} \le f_{k_2} \le f_{k_3}$$
   Odcinek $[f_{k_1}, f_{k_3}]$ dzielimy na $2Q - 1$ równych przedziałów o szerokości zależnej od lokalnego kontrastu obrazu:
   $$\Delta = \frac{f_{k_3} - f_{k_1}}{2Q - 1}$$
   Węzły siatki $f_{k_1} + k\cdot\Delta$ oznaczane są naprzemiennie jako reprezentujące bit `0` (parzyste $k$) oraz bit `1` (nieparzyste $k$). Wartość **środkowego** współczynnika $f_{k_2}$ przesuwa się na najbliższy węzeł odpowiadający osadzanemu bitowi (przy zachowaniu $f_{k_1} \le f'_{k_2} \le f_{k_3}$, dzięki czemu kolejność i skrajne końce siatki się nie zmieniają!).
3. **Redundancja wielopoziomowa i głosowanie większościowe:**
   Każdy bit znaku jest zapisywany wielokrotnie w różnych miejscach i na wszystkich $L$ poziomach dekompozycji (dla Profilu A i $L=3$: aż $64 + 16 + 4 = 84$ kopie każdego bitu!). Podczas ekstrakcji wszystkie kopie „głosują” za `0` lub `1`, a wygrywa większość.
4. **Odwrotna 2D IDWT:** złożenie zmodyfikowanych podpasm szczegółów z nietkniętą aproksymacją $cA_L$ z powrotem w kanał luminancji $Y'$.

---

## 2. Wady i zalety

### Zalety
* **Ślepa ekstrakcja (`Blind`) bez sztucznych krawędzi blokowych:** transformata falkowa obejmuje cały obraz, więc nie powstaje „kratka” $8 \times 8$.
* **Naturalne maskowanie percepcyjne:** szerokość przedziału $\Delta$ jest proporcjonalna do $f_{k_3} - f_{k_1}$ — w obszarach z silnymi krawędziami i teksturą znak jest osadzany silniej (tam oko mniej widzi zmiany), a na gładkich powierzchniach delikatniej.
* **Duża odporność na przycinanie (`cropping`) i szum sól i pieprz dzięki powielaniu bitów:** ponieważ kopie każdego bitu są rozproszone losowo po całym obrazie i wszystkich poziomach (w Profilu A 84 głosy na bit), zniszczenie fragmentu obrazu nie usuwa znaku (na 100 obrazach BOWS2: BER 0,006 po wycięciu 10% i 0,048 po szumie sól i pieprz 1%).
* **Sterowalny tryb ekstrakcji `extraction_levels = "coarsest"`:** pozwala odrzucić najdrobniejsze, najbardziej zaszumione poziomy falkowe przy odczycie, co skokowo poprawia odporność na JPEG, rozmycie gaussowskie, filtr medianowy i skalowanie.
* **Stały PSNR niezależny od profilu:** oznaczane są wszystkie pozycje szczegółów, więc Profil A i Profil B mają niemal identyczną jakość wizualną ($\approx 39{,}9$ dB na `src/example.png`).

### Wady
* **Gęsta siatka w gładkich obszarach:** tam, gdzie $f_{k_3} \approx f_{k_1}$, krok $\Delta$ jest bardzo mały (często $< 1$), przez co już zwykły błąd zaokrąglenia do `uint8` albo lekki szum przestawia $f_{k_2}$ na sąsiedni węzeł — na poziomie 1 aż ponad 60% pozycji ma $\Delta < 1$.
* **Słabsza domyślna odporność na JPEG i blur w trybie `"all"`:** ponieważ na najdrobniejszym poziomie 1 jest najwięcej pozycji (64 głosy z 84), a to właśnie ten poziom jest najsilniej niszczony przez kompresję JPEG i rozmycie, jego błędne głosy mogą przegłosować dobrze zachowany poziom najgrubszy (rozwiązuje to tryb `"coarsest"`).
* **Brak odporności na obrót bez resynchronizacji:** obrót przesuwa strukturę współrzędnych podpasm, uniemożliwiając odnalezienie właściwych trójek.
* **Spadek pojemności przy wyższym poziomie $L$:** przy $L = 4$ pojemność spada do 1024 bitów (nie mieści Profilu B).

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Wyobraź sobie, że dla każdego punktu na obrazie falki dają nam trzy liczby opisujące, jak bardzo obraz zmienia się w poziomie, w pionie i po skosie — np. `(-10, 4, 20)`. Ustawiamy te trzy liczby od najmniejszej do największej: najmniejsza (`-10`) i największa (`20`) wyznaczają końce linijki. Dzielimy tę linijkę na równe działki z numerami `0, 1, 2, 3, 4, 5` (dla `Q = 3` mamy 5 odcinków i 6 kresek). Kreski **parzyste** oznaczają bit `0`, a **nieparzyste** — bit `1`. Teraz bierzemy **środkową** liczbę (`4`) i przesuwamy ją na najbliższą kreskę o właściwej parzystości! Ponieważ końce linijki (`-10` i `20`) w ogóle się nie ruszyły, odbiorca bez oryginalnego zdjęcia zbuduje dokładnie tę samą linijkę, sprawdzi, do której kreski najbliżej stoi środkowa liczba, i odczyta bit. A ponieważ robimy to dla każdego bitu kilkadziesiąt razy w różnych miejscach obrazu, na końcu urządzamy głosowanie!

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Dekompozycja falkowa:**
  1. Rozłóż kanał $Y$ ($512 \times 512$) na $L$ poziomów transformaty falkowej (`db5`, tryb `periodization`).
  2. Podpasmo aproksymacji $cA_L$ zostaw bez zmian; pracuj wyłącznie na parach trójek szczegółów $(cH_l, cV_l, cD_l)$ dla poziomów $l = L, \dots, 1$.
* **Etap 2 — Przypisanie bitów do wszystkich pozycji:**
  1. Przytnij ładunek do maksymalnej pojemności najgrubszego poziomu $K = (512 / 2^L)^2$.
  2. Na każdym poziomie $l$ wylosuj (z klucza `seed`) permutację wszystkich pozycji i przypisz pozycji o numerze `i` bit o indeksie `i mod N` (dzięki temu każdy poziom zawiera kompletny zestaw wszystkich bitów znaku).
* **Etap 3 — Kwantyzacja środkowego elementu każdej trójki:**
  1. Dla każdej pozycji pobierz 3 liczby $(h, v, d)$ i posortuj je rosnąco: `low <= mid <= high`.
  2. Oblicz szerokość kroku siatki: `delta = (high - low) / (2 * Q - 1)`. Jeśli `delta` jest prawie zerowa (trzy równe liczby), pomiń tę pozycję.
  3. Policz numer najbliższego węzła o parzystości równej osadzanemu bitowi `b` (`parzysty` dla `b = 0`, `nieparzysty` dla `b = 1`), pilnując, aby węzeł pozostał w przedziale `[low, high]`.
  4. Podmień wyłącznie ten środkowy współczynnik na wartość `low + k * delta`.
* **Etap 4 — Rekonstrukcja:**
  1. Złóż zmodyfikowane podpasma szczegółów razem z oryginalnym $cA_L$ przez odwrotną transformatę falkową (`waverec2`).
  2. Przytnij piksele do `[0, 255]` i zaokrąglij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_DWT_KUNDUR(obraz_Y[512x512], bity[0..N-1], seed=42, falka="db5", L=3, Q=3)
WEJŚCIE:  obraz_Y, wektor bitów bity ∈ {0, 1}
WYJŚCIE:  obraz_znakowany[512x512]

ETAP 1: Wielopoziomowa DWT
  1. [cA_L, (cH_L, cV_L, cD_L), ..., (cH_1, cV_1, cD_1)] ← DWT_2D(obraz_Y, falka, poziom=L)
  2. K ← (512 / 2^L)^2
  3. bity ← pierwsze min(N, K) bitów z bity
  4. rng ← generator_losowy(seed)

ETAP 2 i 3: Kwantyzacja trójek na każdym poziomie (od najgrubszego L do 1)
  5. DLA KAŻDEGO poziomu l od L w dół do 1:
       P ← liczba pozycji w podpasmie cH_l
       permutacja ← losowa permutacja liczb 0..P-1 z rng
       DLA i = 0 .. P - 1:
           pos ← permutacja[i]
           bit ← bity[i mod długość(bity)]
           trójka ← (cH_l[pos], cV_l[pos], cD_l[pos])
           posortuj trójka: low <= mid <= high  (zapamiętaj, które podpasmo ma mid)
           delta ← (high - low) / (2 * Q - 1)
           JEŻELI delta <= 1e-9: KONTYNUUJ   // brak kontrastu, pomiń

           pozycja ← (mid - low) / delta
           k ← bit + 2 * ZAOKRĄGLIJ((pozycja - bit) / 2)
           k ← przytnij k do przedziału [bit, 2*Q - 2 + bit]   // mid zostaje między low i high
           zastąp środkowy współczynnik w (cH_l, cV_l, cD_l)[pos] wartością (low + k * delta)

ETAP 4: Odwrotna DWT
  6. obraz_znakowany ← IDWT_2D([cA_L, zmodyfikowane_szczegóły], falka)
  7. ZWRÓĆ przytnij_i_zaokrąglij_uint8(obraz_znakowany, 0, 255)
```

### 3.2. Ekstrakcja (odczyt — `extract`)

* **Etap 1 — Dekompozycja i odtworzenie przypisań:**
  1. Rozłóż badany obraz $Y'$ tą samą transformatą DWT (`falka`, `L`).
  2. Odtwórz z `seed` dokładnie te same permutacje wszystkich poziomów (zawsze w tej samej kolejności, aby stan generatora do rozstrzygania remisów był identyczny).
* **Etap 2 — Odczyt głosów z wybranych poziomów:**
  1. Jeśli `extraction_levels == "coarsest"`, bierz pod uwagę wyłącznie najgrubszy poziom $L$; dla `"all"` — wszystkie poziomy $L \dots 1$.
  2. Dla każdej pozycji posortuj odebraną trójkę `low <= mid <= high`, wylicz `delta = (high - low) / (2 * Q - 1)`. Jeśli `delta <= 1e-9`, pozycja nie głosuje.
  3. Wyznacz numer najbliższego węzła `k = round((mid - low) / delta)`: parzysty `k` to głos `-1` (za bitem `0`), nieparzysty `k` to głos `+1` (za bitem `1`).
  4. Dodaj głos do sumy przypisanego bitu.
* **Etap 3 — Głosowanie większościowe:**
  1. Dla każdego bitu: suma $> 0 \to$ bit `1`, suma $< 0 \to$ bit `0`, a idealny remis ($= 0$) rozstrzygnij deterministycznie z generatora `seed`.
  2. Jeśli `expected_length > K`, resztę dopełnij zerami.

```text
ALGORYTM EKSTRAKCJA_DWT_KUNDUR(obraz_Y[512x512], expected_length, seed=42, falka="db5", L=3, Q=3, tryb="all")
WEJŚCIE:  obraz_Y (potencjalnie po ataku), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Dekompozycja i przygotowanie głosowania
  1. [_, szczegóły_L, ..., szczegóły_1] ← DWT_2D(obraz_Y, falka, poziom=L)
  2. M ← min(expected_length, (512 / 2^L)^2)
  3. odczytane ← tablica zer o długości expected_length
  4. głosy ← tablica zer o długości M
  5. rng ← generator_losowy(seed)
  6. wyznacz permutacje przypisania bitów dla wszystkich L poziomów (z rng)

ETAP 2: Zbieranie głosów
  7. poziomy_aktywne ← [poziom L] JEŻELI tryb == "coarsest" INACZEJ [L, ..., 1]
  8. DLA KAŻDEGO poziomu l z poziomy_aktywne:
       DLA KAŻDEJ pozycji pos na poziomie l (z przypisanym bitem nr_bitu):
           posortuj (cH_l[pos], cV_l[pos], cD_l[pos]) na low <= mid <= high
           delta ← (high - low) / (2 * Q - 1)
           JEŻELI delta <= 1e-9: KONTYNUUJ
           k ← ZAOKRĄGLIJ((mid - low) / delta)
           JEŻELI k mod 2 == 1:
               głosy[nr_bitu] ← głosy[nr_bitu] + 1
           INACZEJ:
               głosy[nr_bitu] ← głosy[nr_bitu] - 1

ETAP 3: Decyzja większościowa
  9. DLA j = 0 .. M - 1:
       JEŻELI głosy[j] > 0:      odczytane[j] ← 1
       INACZEJ JEŻELI głosy[j] < 0: odczytane[j] ← 0
       INACZEJ:                  odczytane[j] ← losowo {0 lub 1} z rng
 10. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Klucz jako osobna permutacja każdego poziomu (zamiast maski binarnej):** w artykule klucz wybierał podzbiór pozycji. Oznaczanie wszystkich pozycji z osobną cykliczną permutacją na każdym poziomie gwarantuje, że każdy poziom niesie komplet bitów i poprawnie działa tryb `"coarsest"` z Rys. 3 artykułu.
2. **Kalibracja parametru `q`:** wartość $Q = 4$ z artykułu dawała na `src/example.png` PSNR = 42,84 dB (powyżej okna kalibracji 40 ± 1 dB), natomiast $Q = 2$ dawało 35,32 dB (SSIM = 0,919). Wybrano domyślnie **`q = 3`**, uzyskując **PSNR = 39,86 dB**, SSIM = 0,9626 i BER = 0 bez ataku dla Profilu A (Profil B: 39,85 dB, SSIM = 0,9628, BER = 0,0078).
3. **Udostępnienie `extraction_levels` jako parametru sterowalnego:** pomiary na 6 obrazach (`src/example.png` i `classic`, ładunek `random`) potwierdziły kluczową obserwację z Rys. 3 publikacji — przełączenie z `"all"` na `"coarsest"` drastycznie obniża średni BER po atakach (JPEG: 0,288 → 0,100; `gaussian_blur`: 0,287 → 0,066; `median`: 0,367 → 0,181; `scaling`: 0,413 → 0,227) kosztem niewielkiego BER bez ataku (0 → 0,0046). Pomiar na 100 obrazach (§5) ujawnił jednak duży koszt po szumie sól i pieprz, po wycięciu i bez ataku, dlatego domyślnie pozostawiono `"all"`.
4. **Dynamiczna pojemność (`effective_capacity_bits`):** pojemność powiązano z parametrem `level` (`(512 >> self.level) ** 2`), co naprawiło błąd zaniżonego/zawyżonego liczenia BER przy `level = 4` w Profilu B.
5. **Obsługa przypadków brzegowych:** pozycje z $\Delta \le 10^{-9}$ nie przenoszą bitu i nie głosują; węzeł docelowy ograniczono do $[f_{k_1}, f_{k_3}]$ (zachowanie kolejności trójki); remisy w głosowaniu rozstrzyga deterministyczny `default_rng(seed)`.
6. **Równe wagi głosów (bez ważenia przez $\Delta$):** mimo zaobserwowanego błędu zaokrąglenia na poziomie 1 w Profilu B (na `src/example.png` BER = 0,0078, a na 100 obrazach BOWS2 średnio 0,0128 i powyżej 0,01 na 20 obrazach), pozostawiono równe wagi głosów wierne oryginalnemu równaniu artykułu.

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2)

Źródło: sesje `bows100_A_compare_all7_logo` (Profil A), `bows100_B_compare_classic6_logo` (Profil B) i `bows100_A_fpr_all7_rand42` (FPR). W nawiasach kwadratowych 95% CI średniej. Kolumny oznaczone gwiazdką to pomiar uzupełniający tym samym silnikiem, zbiorem, logo i atakami; FPR z ładunkiem `random` (seed 42).

| Metryka | Profil A (`all`) | Profil A (`coarsest`)* | Profil B (`all`) |
|---|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 40,55 ± 4,18 [39,73; 41,38]; 34,43–53,21 | 40,55 ± 4,18 [39,73; 41,38]; 34,43–53,21 | 40,57 ± 4,18 [39,74; 41,40]; 34,51–53,35 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9855 ± 0,0050 [0,9845; 0,9865] | 0,9855 ± 0,0050 [0,9845; 0,9865] | 0,9855 ± 0,0050 [0,9845; 0,9865] |
| **BER bez ataku** (średnia) | 0,0036 (maks. 0,2275) | 0,0327 (maks. 0,2822) | 0,0128 (maks. 0,3545) |
| **Obrazy spełniające progi bez ataku** | 59/100 | 23/100 | 41/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,272 [0,262; 0,281] | 0,244 [0,233; 0,256] | 0,330 [0,322; 0,339] |
| **Najmniejszy BER (3 ataki)** | wycięcie 10% – 0,006; sól i pieprz 1% – 0,048; szum σ = 5 – 0,158 | wycięcie 10% – 0,101; rozmycie 3 – 0,105; JPEG 75 – 0,109 | wycięcie 10% – 0,021; sól i pieprz 1% – 0,145; szum σ = 5 – 0,265 |
| **Największy BER (3 ataki)** | obrót 5° – 0,501; skala 0,5 – 0,448; mediana 3 – 0,428 | obrót 5° – 0,505; sól i pieprz 1% – 0,405; skala 0,5 – 0,286 | obrót 5° – 0,498; skala 0,5 – 0,473; mediana 3 – 0,464 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,482 / 0,476 | 0,431 / 0,236 | 0,492 / 0,485 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,502 | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,501 | — |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 25,1 / 17,5 | 24,7 / 9,1 | 22,0 / 12,0 |

Średni BER w Profilu A dla poszczególnych ataków w obu trybach ekstrakcji (te same obrazy ze znakiem):

| Tryb | JPEG 75 | szum σ = 5 | sól i pieprz 1% | rozmycie 3 | mediana 3 | obrót 5° | skala 0,5 | wycięcie 10% | `dl_regen` | `dl_adv` |
|---|---|---|---|---|---|---|---|---|---|---|
| `all` | 0,257 | 0,158 | 0,048 | 0,328 | 0,428 | 0,501 | 0,448 | 0,006 | 0,482 | 0,476 |
| `coarsest`* | 0,109 | 0,159 | 0,405 | 0,105 | 0,285 | 0,505 | 0,286 | 0,101 | 0,431 | 0,236 |

### 5.2. Ocena i wnioski

* **Niedostrzegalność (jakość wizualna):** średnio 40,55 dB, ale z rozrzutem 34,43–53,21 dB, bo szerokość przedziału $\Delta$ rośnie z lokalnym kontrastem (korelacja rang PSNR z gradientem −0,96). Próg PSNR ≥ 38 dB spełnia 61 obrazów. Jakość nie zależy od profilu (40,57 dB w Profilu B).
* **Odporność na ataki sygnałowe, geometryczne i DL (w tym porównanie `all` vs `coarsest`):** w trybie domyślnym metoda dobrze znosi wycięcie (0,006) i szum sól i pieprz (0,048), a JPEG 75, rozmycie i mediana dają 0,26–0,43. Tryb `coarsest` zmniejsza BER po JPEG (0,257 → 0,109), rozmyciu (0,328 → 0,105), medianie (0,428 → 0,285), skalowaniu (0,448 → 0,286) i `dl_adv` (0,476 → 0,236), ale zwiększa go po szumie sól i pieprz (0,048 → 0,405), wycięciu (0,006 → 0,101) i bez ataku (0,0036 → 0,0327), bo głosują 4 kopie bitu zamiast 84. Jest to wymiana jednych odporności na inne, a nie poprawa bez kosztu: średni BER spada z 0,272 do 0,244, lecz progu bazowego BER ≤ 0,01 nie spełniają 44 obrazy zamiast 2.
* **Przydatność praktyczna i rola w porównaniu:** czytelny przykład redundancji i głosowania. Jedyna metoda poza kruchą LSB, wobec której atak adwersarialny `dl_adv` jest skuteczny (BER 0,476 przy degradacji 39,49 dB), bo gęsta siatka węzłów w gładkich obszarach jest wrażliwa na bardzo małe zmiany.
* **Werdykt:** metoda o stałej jakości względem długości ładunku, odporna na lokalne uszkodzenia; przed filtracją i kompresją chroni tylko tryb `coarsest`, którego nie ustawiono domyślnie z powodu niezerowego BER bez ataku (w Profilu B do 0,070 na obrazach deweloperskich).

---

## 6. Odwołania wewnętrzne repozytorium

Klucz i permutacje: `logs/dev_journal.md` wpisy 7 i 25; kalibracja: wpisy 26 i 226; równe wagi głosów: wpis 27; `extraction_levels`: etap `11.2`, wpis 283; pojemność: etap `9.1`; pomiar `coarsest` na 100 obrazach: wpis z 2026-11-30; zestawienie: `docs/dokumentacja.md` §4.4 i §8; tło zmian: `docs/Opracowanie_autorskiego_algorytmu.md` §2.
