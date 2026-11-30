# Algorytm DWT-SVD (LaiTsai-DWT-SVD-2010, wariant ślepy QIM)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `plugins/classic/dwt_svd_plugin.py` (klucz: `dwt_svd`) |
| **Źródło naukowe** | C.-C. Lai, C.-C. Tsai, *„Digital Image Watermarking Using Discrete Wavelet Transform and Singular Value Decomposition”*, IEEE Trans. Instrumentation and Measurement 59(11) (2010), s. 3060–3063, DOI: 10.1109/TIM.2010.2066770 |
| **Domena** | Hybrydowa (`DWT-SVD`) — 1. poziom DWT Haar (`LH`/`HL`) + SVD bloków $4 \times 4$ kanału $Y$ |
| **Typ ekstrakcji** | Ślepa (`Blind`, `is_blind = True`) — wariant QIM |
| **Obsługiwane profile** | Profil A (1024 bity), Profil B (4096 bitów) |
| **Pojemność domyślna** | 8192 bity (2 podpasma × 4096 bloków $4 \times 4$ × 1 bit/blok) |
| **Parametry domyślne** | `seed = 42`, `delta = 52.0` (falka stała: `haar`) |

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Metoda hybrydowa **DWT-SVD** (Lai i Tsai, 2010) łączy wielorozdzielczą dekompozycję falkową z **rozkładem według wartości osobliwych (SVD — *Singular Value Decomposition*)**. W teorii znakowania SVD jest cenione z dwóch powodów:
1. Największa wartość osobliwa $S_1$ reprezentuje główną „energię” (luminancję / siłę kontrastu) bloku — niewielkie jej zmiany słabo zaburzają wygląd obrazu.
2. Wartości osobliwe wykazują dużą stabilność numeryczną wobec drobnego szumu addytywnego (twierdzenie Weyla o zaburzeniach wartości osobliwych).

**Wykorzystane przekształcenia:**
1. **Jednopoziomowa 2D DWT (falka Haara):** rozkłada kanał $Y$ ($512 \times 512$) na cztery podpasma $256 \times 256$: $LL$ (`cA`), $LH$ (`cH` — szczegóły poziome), $HL$ (`cV` — szczegóły pionowe) oraz $HH$ (`cD`). Zgodnie z publikacją znak dzielony jest na dwie połowy ($W = W^1 + W^2$) i osadzany w podpasmach pośrednich **$LH$ i $HL$** (pomijając wrażliwe wizualnie $LL$ i nietrwałe $HH$).
2. **Blokowy rozkład SVD ($4 \times 4$):** każde z podpasm $LH$ i $HL$ dzieli się na $64 \times 64 = 4096$ bloków $4 \times 4$. Dla każdego bloku $A$ wyznacza się rozkład:
   $$A = U \cdot \operatorname{diag}(S_1, S_2, S_3, S_4) \cdot V^T$$
   gdzie $U, V$ są macierzami ortogonalnymi, a $S_1 \ge S_2 \ge S_3 \ge S_4 \ge 0$ to nieujemne wartości osobliwe posortowane malejąco.
3. **Ślepa kwantyzacja indeksowa QIM (*Quantization Index Modulation*) wartości $S_1$:**
   Aby zapewnić rzetelną, ślepą ekstrakcję bez użycia zakazanych macierzy znaku $U_w, V_w$, największą wartość osobliwą $S_1$ kwantuje się na jednej z dwóch przeplatanych krat o kroku $\Delta$ (`delta`):
   * dla bitu `0`: wielokrotności $m \cdot \Delta$ (czyli $0,\, \Delta,\, 2\Delta,\, \dots$),
   * dla bitu `1`: przesunięte o pół kroku $(m + \tfrac{1}{2})\cdot \Delta$ (czyli $\tfrac{\Delta}{2},\, \tfrac{3\Delta}{2},\, \tfrac{5\Delta}{2},\, \dots$).
   Dodatkowo pilnuje się warunku $S'_1 \ge S_2$ (gdy wybrany węzeł spadnie poniżej $S_2$, podnosi się go o $\Delta$, co zachowuje ten sam bit i nie zamienia kolejności $S_1$ z $S_2$).
4. **Rekonstrukcja bloku, IDWT i kompensacja obcinania:** $A^* = U \cdot \operatorname{diag}(S'_1, S_2, S_3, S_4) \cdot V^T$, złożenie podpasm, odwrotna DWT Haara oraz przesunięcie każdego bloku $8 \times 8$ pikseli o stałą do przedziału $[0, 255]$.
5. **Ślepa ekstrakcja:** z odebranego bloku liczy się ponownie $S^*_1$ i wyznacza parzystość najbliższego półkroku kraty:
   $$\hat{b} = \operatorname{round}\!\left(\frac{2 S^*_1}{\Delta}\right) \bmod 2$$

---

## 2. Wady i zalety

### Zalety
* **Ślepa ekstrakcja (`Blind`) i odporność na atak niejednoznaczności:** zastąpienie schematu $S + \alpha W$ z macierzami $U_w, V_w$ przez QIM eliminuje lukę bezpieczeństwa (Zhang i Li, 2005) oraz nie wymaga oryginalnego obrazu przy odczycie.
* **Dobra odporność na szum addytywny (`gaussian_noise`):** duży margines kraty $\Delta/4 = 13$ jednostek dobrze chroni największą wartość osobliwą $S_1$ przed nieskorelowanym szumem losowym.
* **Wysoka pojemność (8192 bity) i podział na dwa podpasma:** swobodnie obsługuje Profil A i Profil B, a permutacja bloków równomiernie rozprasza zniekształcenie po obrazie.
* **Bezbłędny odczyt bez ataku (BER = 0 w kanale $Y$):** dzięki kompensacji obcinania na blokach $8 \times 8$ Haara (zmieniającej wyłącznie $LL$).

### Wady
* **Wrażliwość QIM na skalowanie amplitudy — anomalia przy rozmyciu (`gaussian_blur`):** krata o stałym kroku $\Delta$ nie jest niezmiennicza względem tłumienia energii sygnału. Filtr dolnoprzepustowy $3 \times 3$ tłumi wartości $S_1$ w podpasmach $LH/HL$ o czynnik $\gamma \approx 0{,}31\text{--}0{,}44$, co systematycznie **zamienia węzły** ($\Delta \to \Delta/2$, czyli bit `0` odczytuje się jako `1`, a $\Delta/2 \to 0$, czyli `1` jako `0`) — w efekcie BER przekracza $0{,}5$ (nawet $0{,}75$ na gładkich obrazach!).
* **Wysoki koszt PSNR kompensacji obcinania i Profilu B:** kompensacja na `src/example.png` obniża PSNR o ok. 4 dB (44,5 → 40,4 dB w kanale $Y$), a w Profilu B (4× więcej bloków) PSNR spada do 33,52 dB (SSIM = 0,8525).
* **Brak odporności na ataki geometryczne:** przesunięcie siatki bloków $4 \times 4$ przy obrocie lub skalowaniu niszczy wartości osobliwe bloków.
* **Falka ograniczona na stałe do Haara:** zastosowana kompensacja obcinania bez ingerencji w $LH/HL$ działa dokładnie wyłącznie dla falki Haara (nośnik $8 \times 8$ pikseli odpowiada dokładnie blokom $4 \times 4$ w podpasmach).

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Rozkładamy obraz falką Haara na cztery ćwiartki i wybieramy dwie średnie: krawędzie poziome ($LH$) oraz pionowe ($HL$). Każdą z nich kroimy na 4096 małych kafelków $4 \times 4$. Z każdego kafelka wyliczamy za pomocą SVD jedną główną liczbę $S_1$ mówiącą, jak „silny” jest ten kafelek. Wyobraź sobie drabinę ze szczeblami co pół kroku ($\Delta/2 = 26$): **szczebelki parzyste** (`0, 52, 104, 156...`) oznaczają bit `0`, a **nieparzyste** (`26, 78, 130, 182...`) — bit `1`. Podczas znakowania „przyciągamy” siłę kafelka $S_1$ do najbliższego szczebla o właściwej parzystości (pilnując tylko, żeby nie spadła poniżej drugiej wartości $S_2$). Odbiorca po prostu mierzy siłę $S^*_1$ kafelka i patrzy, czy jest bliżej parzystego, czy nieparzystego szczebla drabiny!

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Dekompozycja falkowa i podział ładunku:**
  1. Rozłóż kanał $Y$ ($512 \times 512$) na 1. poziom DWT Haara: `(cA, (cH, cV, cD))`.
  2. Podziel bity ładunku (przycięte do 8192) na dwie połowy: pierwsza połowa ($W^1$) trafi do `cH` ($LH$), druga ($W^2$) do `cV` ($HL$).
  3. Z klucza `seed` wylosuj niezależną permutację 4096 bloków dla `cH` i dla `cV`.
* **Etap 2 — Blokowe SVD i kwantyzacja QIM w `cH` i `cV`:**
  1. Podziel podpasmo ($256 \times 256$) na 4096 bloków $4 \times 4$.
  2. Dla każdego bloku wybranego przez permutację (tylu bloków, ile bitów ma dana połowa ładunku):
     * oblicz rozkład SVD bloku: $U, S, V^T$ (gdzie $S[0] \ge S[1] \ge S[2] \ge S[3]$),
     * wyznacz przesunięcie kraty: `offset = 0` dla bitu `0`, `offset = delta / 2` dla bitu `1`,
     * przyciągnij największą wartość osobliwą do najbliższego węzła: `q = round((S[0] - offset) / delta) * delta + offset`,
     * jeśli `q < S[1]`, dodaj `delta` (`q = q + delta`), aby $S[0]$ pozostało największą wartością osobliwą,
     * podmień `S[0] = q` i złóż blok z powrotem: $A^* = U \cdot \operatorname{diag}(S) \cdot V^T$.
  3. Złóż bloki z powrotem w podpasmo $256 \times 256$.
* **Etap 3 — Odwrotna DWT i kompensacja obcinania:**
  1. Wykonaj odwrotną DWT Haara z nietkniętymi `cA`, `cD` oraz zmodyfikowanymi `cH*`, `cV*`.
  2. Podziel wynikowy obraz na bloki $8 \times 8$ pikseli; jeśli któryś blok wystaje poza `[0, 255]`, przesuń wszystkie jego piksele o jedną stałą tak, by się zmieścił (stała trafia wyłącznie do `cA`, nie ruszając naszych `cH*` i `cV*`!).
  3. Przytnij do `[0, 255]` i zaokrąglij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_DWT_SVD(obraz_Y[512x512], bity[0..N-1], seed=42, delta=52.0)
WEJŚCIE:  obraz_Y, wektor bitów bity ∈ {0, 1}
WYJŚCIE:  obraz_znakowany[512x512]

ETAP 1: DWT Haar i podział bitów
  1. (cA, (cH, cV, cD)) ← DWT_2D(obraz_Y, falka="haar", poziom=1)
  2. bity ← pierwsze min(N, 8192) bitów
  3. (bity_LH, bity_HL) ← podziel bity na dwie połowy
  4. rng ← generator_losowy(seed)
  5. perm_LH ← losowa permutacja 0..4095 z rng
  6. perm_HL ← losowa permutacja 0..4095 z rng

ETAP 2: Blokowe SVD + QIM dla obu podpasm
  7. DLA KAŻDEJ pary (podpasmo, połówka_bitów, perm) z [(cH, bity_LH, perm_LH), (cV, bity_HL, perm_HL)]:
       bloki[0..4095] ← podziel podpasmo (256x256) na bloki 4x4
       DLA i = 0 .. długość(połówka_bitów) - 1:
           idx ← perm[i]
           (U, S, Vt) ← SVD(bloki[idx])              // S[0] >= S[1] >= S[2] >= S[3]
           offset ← 0 JEŻELI połówka_bitów[i] == 0 INACZEJ (delta / 2)
           q ← ZAOKRĄGLIJ((S[0] - offset) / delta) * delta + offset
           JEŻELI q < S[1]:
               q ← q + delta                         // zachowaj S'[0] >= S[1] oraz ten sam bit
           S[0] ← q
           bloki[idx] ← U * diag(S) * Vt
       złóż bloki z powrotem w zmodyfikowane podpasmo (cH* lub cV*)

ETAP 3: IDWT i kompensacja obcinania na blokach 8x8
  8. obraz_tymcz ← IDWT_2D((cA, (cH*, cV*, cD)), falka="haar")
  9. DLA KAŻDEGO bloku 8x8 w obraz_tymcz:
       przesuń blok o stałą, aby jego minimum >= 0 i maksimum <= 255
 10. ZWRÓĆ przytnij_i_zaokrąglij_uint8(obraz_tymcz, 0, 255)
```

### 3.2. Ekstrakcja (odczyt — `extract`)

* **Etap 1 — Dekompozycja i kolejność bloków:**
  1. Rozłóż badany obraz $Y'$ przez 1. poziom DWT Haara i weź podpasma `cH` oraz `cV`.
  2. Policz długości obu połówek dla `M = min(expected_length, 8192)` oraz wygeneruj z `seed` dokładnie te same permutacje `perm_LH` i `perm_HL`.
* **Etap 2 — Odczyt parzystości węzła $S^*[0]$:**
  1. Podziel `cH` i `cV` na bloki $4 \times 4$.
  2. Dla każdego bloku wskazanego przez permutację policz SVD i weź największą wartość osobliwą `S[0]`.
  3. Odczytaj bit: `round(2 * S[0] / delta) mod 2` (parzysty szczebel $\to$ `0`, nieparzysty $\to$ `1`).
* **Etap 3 — Złożenie wyniku:**
  1. Połącz odczytane bity z `cH` i `cV`, a ewentualny nadmiar ponad 8192 dopełnij zerami.

```text
ALGORYTM EKSTRAKCJA_DWT_SVD(obraz_Y[512x512], expected_length, seed=42, delta=52.0)
WEJŚCIE:  obraz_Y (potencjalnie po ataku), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Inicjalizacja i DWT
  1. (_, (cH, cV, _)) ← DWT_2D(obraz_Y, falka="haar", poziom=1)
  2. M ← min(expected_length, 8192)
  3. odczytane ← tablica zer o długości expected_length
  4. m1 ← (M + 1) // 2;  m2 ← M - m1
  5. wyznacz te same permutacje perm_LH i perm_HL z seed

ETAP 2: Dekodowanie QIM z największej wartości osobliwej
  6. bity_LH ← pusta lista;  bity_HL ← pusta lista
  7. DLA KAŻDEJ trójki (podpasmo, ile, perm, cel) z [(cH, m1, perm_LH, bity_LH), (cV, m2, perm_HL, bity_HL)]:
       bloki[0..4095] ← podziel podpasmo na bloki 4x4
       DLA i = 0 .. ile - 1:
           (_, S, _) ← SVD(bloki[perm[i]])
           węzeł ← ZAOKRĄGLIJ(2.0 * S[0] / delta)
           dodaj (węzeł mod 2) do cel

ETAP 3: Złożenie wyniku
  8. odczytane[0 .. M-1] ← połączenie(bity_LH, bity_HL)
  9. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Wariant ślepy QIM zamiast addytywnego $S + \alpha W$ z artykułu:** oryginalna metoda Lai i Tsai (2010) oraz pokrewne (Jane i in., 2014) wymagają przy ekstrakcji macierzy $U_w, V_w$ wyliczonych z ładunku, co jest zakazane przez kontrakt wtyczki (atak niejednoznaczności). Zastosowano więc ślepy wariant QIM na blokach $4 \times 4$ (SVD całego podpasma $256 \times 256$ dałoby tylko 512 wartości osobliwych dla dwóch podpasm — mniej niż 1024 bity Profilu A). Wierną implementację artykułu z macierzami $U_w, V_w$ i pomiar ataku niejednoznaczności zawiera opis wtyczki DWT-Haar-SVD.
2. **Kompensacja obcinania na blokach $8 \times 8$ i stała falka Haar:** bez kompensacji obcięcie pikseli poza `[0, 255]` dawało na `src/example.png` BER = 0,0098 bez ataku. Przesunięcie bloku $8 \times 8$ o stałą zmienia wyłącznie `cA` przy falce Haara, zerując BER bez ataku kosztem 3,7 dB PSNR.
3. **Kalibracja kroku `delta`:** testowano $\Delta \in \{40, 44, 48, 52, 56, 64, 96\}$; wybrano **`delta = 52.0`**, uzyskując na `src/example.png` (Profil A) **PSNR = 40,14 dB**, SSIM = 0,9540 i BER = 0. Wartości kalibracji: 40 → 42,83 dB, 44 → 41,83 dB, 48 → 40,96 dB, 52 → 40,14 dB, 56 → 39,36 dB, 64 → 37,97 dB, 96 → 33,70 dB.
4. **Celowe zachowanie nierówności nieostrej `quantized < second`:** sprawdzono zaostrzenie na `<=`, jednak równość $S'_1 = S_2$ zachodzi praktycznie wyłącznie w blokach całkowicie zerowych ($S = 0$, np. czarne tło). Zaostrzenie wymuszało podniesienie $S'_1$ do $\Delta$ i przesunięcie czarnych bloków o +26 poziomów jasności, obniżając PSNR Profilu A na `src/example.png` z 40,14 dB do **36,54 dB** bez zysku odporności (BER po rozmyciu 0,595 → 0,618). Pozostawiono warunek `<`.
5. **Wyjaśnienie anomalii `gaussian_blur` (BER do 0,758 na gładkim `4.2.01_splash`, średnio 0,641 na 100 obrazach BOWS2):** wykazano ilościowo, że nie jest to błąd kodu, lecz fundamentalna własność kwantyzacji QIM (brak niezmienniczości na skalowanie amplitudy $\gamma \in [1/4, 1/2)$ powodujący inwersję bitów z węzłów $\Delta$ i $\Delta/2$).

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2)

Źródło: sesje `bows100_A_compare_all7_logo` (Profil A), `bows100_B_compare_classic6_logo` (Profil B) i `bows100_A_fpr_all7_rand42` (FPR). W nawiasach kwadratowych 95% CI średniej.

| Metryka | Profil A (1024 bity) | Profil B (4096 bitów) |
|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 42,87 ± 2,41 [42,39; 43,34]; 37,31–47,51 | 36,60 ± 2,51 [36,10; 37,09]; 30,90–41,23 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9759 ± 0,0180 [0,9723; 0,9794] | 0,9149 ± 0,0607 [0,9028; 0,9269] |
| **BER bez ataku** (średnia) | 0,0000 (maks. 0,0000) | 0,0000 (maks. 0,0000) |
| **Obrazy spełniające progi bez ataku** | 91/100 | 24/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,325 [0,321; 0,328] | 0,323 [0,319; 0,326] |
| **Najmniejszy BER (3 ataki)** | szum σ = 5 – 0,000; wycięcie 10% – 0,065; JPEG 75 – 0,121 | szum σ = 5 – 0,000; wycięcie 10% – 0,057; JPEG 75 – 0,121 |
| **Największy BER (3 ataki)** | rozmycie 3 – 0,641; mediana 3 – 0,573; obrót 5° – 0,499 | rozmycie 3 – 0,642; mediana 3 – 0,574; obrót 5° – 0,497 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,503 / 0,001 | 0,500 / 0,001 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,501 | — |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 15,5 / 9,2 | 21,3 / 14,0 |

### 5.2. Ocena i wnioski

* **Niedostrzegalność (jakość wizualna):** 42,87 dB i SSIM 0,9759 w Profilu A; 91 obrazów spełnia progi (8 odpada przez SSIM < 0,95, 2 przez PSNR < 38 dB, jeden z obu powodów). W odróżnieniu od innych metod lepiej wypadają obrazy teksturowane (korelacja rang +0,65): w gładkich blokach bity trafiają na węzły $\Delta/2$ i $\Delta$, czyli zmiana jest większa niż sam sygnał. W Profilu B PSNR spada do 36,60 dB.
* **Odporność na ataki sygnałowe, geometryczne i DL (w tym anomalia `gaussian_blur`):** szum $\sigma = 5$ jest bezbłędny (BER 0,0003), JPEG 75 daje 0,121, a `dl_adv` 0,001. Rozmycie i mediana dają BER 0,641 i 0,573, czyli powyżej losowego, przy ujemnym NCC (−0,285 i −0,157): tłumienie $S_1$ systematycznie zamienia węzły kraty. Większe $\Delta$ poprawia JPEG (0,020 przy $\Delta = 82$), ale pogarsza rozmycie (0,686).
* **Przydatność praktyczna i rola w porównaniu:** ślepy, bezpieczny odpowiednik schematu Laia i Tsaia. Wierna implementacja artykułu (DWT-Haar-SVD) pozwala „odczytać” fałszywy znak na 100 ze 100 obrazów, a wariant QIM daje 0 fałszywych alarmów na 100 obrazach nieoznaczonych.
* **Werdykt:** dobra odporność na szum, umiarkowana na JPEG, brak odporności na filtrację. Naturalnym kierunkiem rozwoju jest kwantyzacja niezmiennicza względem skali (RDM) albo powielenie bitów w niewykorzystanych 87,5% bloków Profilu A.

---

## 6. Odwołania wewnętrzne repozytorium

Wariant QIM: `agents/project_rules/plugin.md` §1.4 i §4.5, `logs/dev_journal.md` wpis 33; kompensacja: wpisy 34–35; kalibracja: wpisy 36 i 226; anomalia rozmycia i nierówność nieostra: etap `11.2`, wpisy 284 i 285; zestawienie: `docs/dokumentacja.md` §4.6 i §8; pełne uzasadnienie autorskiego wariantu i porównanie z wariantem Jane i in.: `docs/Opracowanie_autorskiego_algorytmu.md` §3 (§3.4) i `docs/10_nBLIND_DWT_SVD.md`.
