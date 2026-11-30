# Algorytm COCOA (Tsai-COCOA-2009, znak widoczny)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `workspace/plugins/cocoa_plugin.py` (klucz: `cocoa`, wtyczka użytkownika) |
| **Źródło naukowe** | M.-J. Tsai, *„A visible watermarking algorithm based on the content and contrast aware (COCOA) technique”*, Journal of Visual Communication and Image Representation 20 (2009), s. 323–338, DOI: 10.1016/j.jvcir.2009.03.011 |
| **Domena** | Falkowa (`DWT`) — 5-poziomowa biortogonalna transformata CDF 9/7 (`bior4.4`) kanału $Y$ |
| **Typ znaku i ekstrakcji** | **Znak widoczny** (*visible watermarking*); ekstrakcja nieślepa (`Non-Blind`, `is_blind = False`) przez algebraiczne odwrócenie równania (10) z `reference_image` |
| **Obsługiwane profile** | Profil A (1024 bity → logo $32\times 32$), Profil B (4096 bitów → logo $64\times 64$) |
| **Pojemność domyślna** | 4096 bitów (logo powiększane do $512\times 512$) |
| **Parametry domyślne** | `flat_strength = 0.08` ($K$), `gamma_shape = 0.65` ($\gamma$), `beta_cap = 0.20` ($\beta_{\max}$) |
| **Wynik bramki `test_plugin.py`** | `PRZYJĘTO` (kod 0) z dwoma oczekiwanymi ostrzeżeniami kalibracji: PSNR 31,27 dB poza 39–41 dB i SSIM 0,8993 < 0,95 |

> **Rola wtyczki:** jedyny algorytm znakowania **widocznego** dołączony do aplikacji. Progi niewidoczności (PSNR ≥ 38 dB, SSIM ≥ 0,95) z definicji go nie dotyczą, dlatego nie wchodzi do porównania metod niewidocznych.

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Metoda **COCOA** (*Content and Contrast Aware*) zaproponowana przez Min-Jena Tsaia (2009) jest klasycznym algorytmem **widocznego znakowania wodnego** (*visible watermarking*). W przeciwieństwie do znaków niewidocznych (steganograficznych/odpornych), których celem jest ukrycie obecności danych przy $\text{PSNR} \approx 40\text{ dB}$, znak widoczny ma być **natychmiast czytelny dla człowieka** (np. logo właściciela praw autorskich na fotografii), a jednocześnie na tyle **półprzezroczysty i adaptacyjny**, aby nie zasłaniać szczegółów tła oraz utrudniać automatyczne usunięcie znaku.

COCOA realizuje tę zasadę w dziedzinie falkowej poprzez połączenie dwóch modeli **ludzkiego układu wzrokowego (HVS — *Human Visual System*)**:
1. **Globalnej wrażliwości na kontrast (CSF — *Contrast Sensitivity Function*)** — opisującej, jak bardzo ludzkie oko jest wrażliwe na zmiany w poszczególnych poziomach rozdzielczości i orientacjach transformaty falkowej.
2. **Lokalnej funkcji widoczności szumu (NVF — *Noise Visibility Function*)** — odróżniającej obszary gładkie (gdzie oko łatwo zauważa zniekształcenia) od obszarów silnie teksturowanych i krawędzi (gdzie tło maskuje silniejszą modulację).

### Wykorzystane przekształcenia i równania (1:1 z §3.1–§3.3.1 artykułu)

1. **Konwersja przestrzeni barw ($RGB \to YCbCr$):** znakowanie odbywa się wyłącznie w kanale luminancji $Y$ ($512\times 512$), natomiast chrominancje $Cb, Cr$ pozostają nietknięte (`ImageManager`, `supported_colorspaces = ["Grayscale"]`).
2. **5-poziomowa biortogonalna transformata falkowa CDF 9/7 (`bior4.4`):**
   Zarówno kanał luminancji nośnika $X$, jak i obraz logo znaku wodnego $S$ ($512\times 512$) rozkładane są na 5 poziomów dekompozycji ($\lambda \in \{1, 2, 3, 4, 5\}$) w czterech orientacjach $\theta \in \{LL, HL, LH, HH\}$ (16 podpasm: $LL_5$ oraz po trzy pasma szczegółów na każdym z 5 poziomów). W `PyWavelets` falka Cohena–Daubechies–Feauveau 9/7 odpowiada dokładnie `bior4.4` (9 i 7 niezerowych współczynników filtrów).
3. **Wagi globalne $\alpha_{\lambda,\theta}$ i $\beta_{\lambda,\theta}$ z maski CSF (Rys. 2(b), Tabela 1 i równ. 9 artykułu):**
   Dla każdego podpasma $(\lambda, \theta)$ artykuł definiuje jedną z 11 unikalnych wag maski CSF $r_{\lambda,\theta} \in [1{,}00;\; 7{,}20]$ oraz amplitudę funkcji bazowej $A_{\lambda,\theta}$ falki 9/7:
   * Wagi CSF (Rys. 2(b)): $LL_5 = 3{,}78$; poziom 5: $HL/LH = 3{,}48, HH = 3{,}21$; poziom 4: $HL/LH = 3{,}55, HH = 3{,}48$; poziom 3: $HL/LH = 5{,}30, HH = 7{,}20$ (maksimum wrażliwości); poziom 2: $HL/LH = 4{,}74, HH = 3{,}75$; poziom 1: $HL/LH = 2{,}33, HH = 1{,}00$.
   * Amplitudy bazowe $A_{\lambda,\theta}$ (Tabela 1, poziomy 1–5):
     * $LL$: $(0{,}62171;\; 0{,}34537;\; 0{,}18004;\; 0{,}09140;\; 0{,}045943)$,
     * $HL, LH$: $(0{,}67234;\; 0{,}41317;\; 0{,}22726;\; 0{,}11792;\; 0{,}059758)$,
     * $HH$: $(0{,}72709;\; 0{,}49428;\; 0{,}28688;\; 0{,}15214;\; 0{,}077727)$.

   Na ich podstawie równanie (9) wyznacza siłę osadzania znaku $\beta_{\lambda,\theta}$ oraz współczynnik zachowania tła $\alpha_{\lambda,\theta}$:
   $$\beta_{\lambda,\theta} = \min\!\left(\left(0{,}4 + \frac{(7{,}20 - r_{\lambda,\theta})^2}{7{,}20^2}\right) \cdot A_{\lambda,\theta},\;\; \beta_{\max}\right), \qquad \alpha_{\lambda,\theta} = 1 - \beta_{\lambda,\theta}$$
   gdzie domyślny limit z artykułu to $\beta_{\max} = 0{,}20$.
4. **Stacjonarna funkcja widoczności szumu NVF dla uogólnionego rozkładu Gaussa (GG, §3.2.2, równ. 6):**
   Dla każdego współczynnika $x(i, j)$ w podpasmie liczy się lokalną średnią $\bar{x}(i, j)$ w oknie $3\times 3$ oraz globalną wariancję $\sigma_x^2$ tego podpasma. Przy parametrze kształtu $\gamma = 0{,}65$ stała normalizacyjna wynosi:
   $$\eta(\gamma) = \sqrt{\frac{\Gamma(3/\gamma)}{\Gamma(1/\gamma)}}$$
   a stacjonarna funkcja NVF w równaniu (6):
   $$\operatorname{NVF}(i, j) = \frac{w(i,j)}{w(i,j) + \sigma_x^2}, \qquad w(i,j) = \frac{\gamma\,\eta(\gamma)^\gamma}{|r(i,j)|^{2 - \gamma}}, \qquad r(i,j) = \frac{x(i,j) - \bar{x}(i,j)}{\sigma_x}$$
   Dla $|r| = 0$ iloraz w definicji $w$ prowadziłby do dzielenia przez zero; równoważna postać, identyczna dla każdego $|r| > 0$ i ciągła w zerze:
   $$\operatorname{NVF}(i, j) = \frac{\gamma\,\eta(\gamma)^\gamma}{\gamma\,\eta(\gamma)^\gamma + \sigma_x^2 \cdot |r(i,j)|^{2 - \gamma}}$$
   zwraca dokładnie $\operatorname{NVF} = 1$ w obszarach płaskich ($|r| = 0$) i dąży do $0$ na krawędziach i silnych teksturach ($|r| \gg 0$).
5. **Adaptacyjne łączenie współczynników falkowych (równ. 10 artykułu):**
   W każdym z 16 podpasm współczynniki obrazu wynikowego $Y_{\lambda,\theta}$ wyznacza się wzorem:
   $$Y_{\lambda,\theta}(i,j) = \alpha_{\lambda,\theta}\,X_{\lambda,\theta}(i,j) + \big(1 - \operatorname{NVF}(i,j)\big)\,\beta_{\lambda,\theta}\,S_{\lambda,\theta}(i,j) + \operatorname{NVF}(i,j)\,K\,S_{\lambda,\theta}(i,j)$$
   gdzie domyślna stała w obszarach gładkich wynosi $K = 0{,}08$ (`flat_strength`). Na teksturach ($\operatorname{NVF} \to 0$) znak wchodzi z siłą $\beta_{\lambda,\theta}$, a w obszarach gładkich ($\operatorname{NVF} \to 1$) z łagodniejszą siłą $K = 0{,}08$.
6. **Odwrotna 5-poziomowa DWT 9/7:** rekonstrukcja kanału $Y'$ z 16 zmodyfikowanych podpasm oraz przycięcie i zaokrąglenie do `uint8`.
7. **Nieślepa ekstrakcja odwrotna (dostosowanie do kontraktu `BasePlugin`):**
   Artykuł Tsaia (2009) definiuje wyłącznie osadzanie widoczne (weryfikowane wzrokowo). Aby wtyczka realizowała pełny kontrakt `BasePlugin` bez przechowywania jakichkolwiek danych z ładunku, w metodzie `extract()` zastosowano dokładne algebraiczne odwrócenie równania (10) z użyciem oryginalnego nośnika $X$ (`reference_image`):
   $$\hat{S}_{\lambda,\theta}(i,j) = \frac{Y'_{\lambda,\theta}(i,j) - \alpha_{\lambda,\theta}\,X_{\lambda,\theta}(i,j)}{\big(1 - \operatorname{NVF}(i,j)\big)\,\beta_{\lambda,\theta} + \operatorname{NVF}(i,j)\,K}$$
   Po 5-poziomowej odwrotnej DWT odzyskany obraz logo $\hat{S}$ jest uśredniany (`INTER_AREA`) do siatki $32\times 32$ lub $64\times 64$ i progowany przy $127{,}5$.

---

## 2. Wady i zalety

### Zalety
* **Świadomość treści i kontrastu (CSF + NVF):** w przeciwieństwie do zwykłego mieszania pikseli $Y = (1 - \alpha) X + \alpha S$, COCOA dostosowuje siłę logo do pasma częstotliwości (CSF) i lokalnej tekstury (NVF): szczegóły tła w obszarach gładkich pozostają czytelne, a na złożonych fakturach logo jest wzmocnione.
* **Wieloskalowość (5 poziomów CDF 9/7):** energia logo rozkłada się na 16 podpasm od $LL_5$ po $HH_1$, więc nie powstają artefakty blokowe, a usunięcie znaku wymaga ingerencji w wiele skal.
* **Odporność odczytu na filtrację i kompresję:** na 100 obrazach BOWS2 (Profil A) BER wynosi 0,000 po JPEG 75, rozmyciu, skalowaniu 0,5 i obu atakach DL, a ≤ 0,002 po medianie i obu szumach.
* **Brak danych pomocniczych z ładunku:** odczyt wymaga tylko oryginału (`reference_image`) i parametrów, więc wtyczka działa bezstanowo i przechodzi plan FPR.

### Wady
* **Celowo niski PSNR i SSIM:** na 100 obrazach BOWS2 średnio 31,31 dB (29,32–33,34) i SSIM 0,9552, a na `src/example.png` 31,27 dB i 0,8993. Metoda nie nadaje się do zastosowań wymagających niewidoczności.
* **Jakość zależna od logo:** znak jest rozjaśnieniem obrazu pod jedynkami logo, więc PSNR zależy od udziału jedynek i treści nośnika.
* **Wyższa złożoność obliczeniowa:** 5-poziomowa DWT nośnika i logo oraz okienkowa NVF z potęgowaniem w każdym z 16 podpasm (ok. 29 ms osadzanie i 27 ms odczyt, CPU).
* **Wrażliwość odczytu na utratę synchronizacji i treści:** odejmowanie współczynników oryginału wymaga zgodności współrzędnych, więc obrót o 5° daje BER 0,378, a wycięcie 10% brzegu 0,225.
* **Odczyt jest dodatkiem do artykułu:** publikacja zakłada weryfikację wzrokową i nie definiuje ekstraktora bitów.

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Wyobraź sobie, że chcesz nałożyć półprzezroczysty stempel (logo) na zdjęcie tak, żeby było je wyraźnie widać, ale jednocześnie żeby nie zepsuło gładkiego nieba ani nie zniknęło na tle gęstego lasu. Zamiast wklejać stempel na sztywno, rozkładamy **i zdjęcie, i stempel** na 5 warstw szczegółowości (od ogólnych plam po najdrobniejsze rysy — to 5-poziomowa transformata falkowa). Dla każdej z 16 warstw mamy z badań nad ludzkim okiem tabelę czułości (**CSF**), która mówi, jak mocno można tam włożyć stempel (`beta`). Dodatkowo w każdym punkcie warstwy sprawdzamy w okienku $3\times 3$, czy obraz wokół jest gładki, czy chropowaty — to liczy wskaźnik **NVF** (bliski `1` na gładkim niebie, bliski `0` w gęstym lesie). Tam, gdzie obraz jest gładki, dodajemy stempel delikatnie (ze stałą `K = 0.08`), a tam, gdzie tło ma dużo detali, pozwalamy mu wejść mocniej (z wagą `beta`). Na końcu składamy wszystkie 16 warstw z powrotem w gotowe zdjęcie z widocznym, eleganckim znakiem wodnym!

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Przygotowanie logo i 5-poziomowa dekompozycja DWT 9/7:**
  1. Zamień wektor bitów `payload_bits` (Profil A: 1024 bity $\to 32\times 32$, Profil B: 4096 bitów $\to 64\times 64$) na czarno-biały obraz logo $S$ (`0` / `255`) i powiększ go metodą najbliższego sąsiada do $512\times 512$.
  2. Rozłóż kanał $Y$ nośnika ($X$) oraz obraz logo ($S$) 5-poziomową biortogonalną transformatą falkową CDF 9/7 (`bior4.4`, `mode="periodization"`), otrzymując po 16 podpasm ($LL_5$ oraz $LH_l, HL_l, HH_l$ dla $l = 5, 4, 3, 2, 1$).
* **Etap 2 — Wyznaczenie wag HVS (CSF + NVF) i połączenie każdego podpasma:**
  1. Dla każdego z 16 podpasm $(\lambda, \theta)$ odczytaj wagę $r_{\lambda,\theta}$ z maski CSF oraz amplitudę bazową $A_{\lambda,\theta}$ z Tabeli 1.
  2. Oblicz $\beta_{\lambda,\theta} = \min\big((0{,}4 + (7{,}20 - r_{\lambda,\theta})^2 / 7{,}20^2)\cdot A_{\lambda,\theta},\; \beta_{\max}\big)$ oraz $\alpha_{\lambda,\theta} = 1 - \beta_{\lambda,\theta}$.
  3. Wyznacz mapę NVF podpasma nośnika $X_{\lambda,\theta}$ w oknie $3\times 3$ (średnia lokalna, globalna wariancja podpasma $\sigma_x^2$, parametr kształtu $\gamma = 0{,}65$).
  4. Połącz współczynniki nośnika i logo równaniem (10):
     `Y = alpha * X + (1 - NVF) * beta * S + NVF * K * S`.
* **Etap 3 — Rekonstrukcja obrazu:**
  1. Wykonaj 5-poziomową odwrotną DWT 9/7 z 16 połączonych podpasm.
  2. Przytnij wynik do `[0, 255]` i zaokrąglij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_COCOA(obraz_Y[512x512], bity[0..N-1], K=0.08, gamma=0.65, beta_max=0.20)
WEJŚCIE:  obraz_Y (kanał luminancji 512x512), wektor bitów logo bity ∈ {0, 1}
WYJŚCIE:  obraz_z_widocznym_znakiem[512x512]

ETAP 1: Przygotowanie obrazu logo i 5-poziomowa DWT 9/7
  1. bok ← 32 JEŻELI N <= 1024 INACZEJ 64
  2. logo_małe[bok x bok] ← ułóż pierwsze min(N, 4096) bitów w siatkę (0 → 0.0, 1 → 255.0)
  3. S[512x512] ← powiększ logo_małe do 512x512 (najbliższy sąsiad)
  4. pasma_X ← DWT_2D(obraz_Y, falka="bior4.4", poziomy=5, tryb="periodization")
  5. pasma_S ← DWT_2D(S,       falka="bior4.4", poziomy=5, tryb="periodization")
  6. eta ← pierwiastek( Gamma(3 / gamma) / Gamma(1 / gamma) )
  7. licznik_nvf ← gamma * (eta ^ gamma)

ETAP 2: Adaptacyjne łączenie dla każdego z 16 podpasm (poziom λ, orientacja θ)
  8. DLA KAŻDEGO podpasma (X, S_p, λ, θ) w (pasma_X, pasma_S):
       // Równanie (9): wagi globalne z CSF i Tabeli 1
       r ← CSF_WAGI[θ, λ]
       A ← AMPLITUDY_BAZOWE[θ, λ]
       beta ← min( (0.4 + ((7.20 - r) / 7.20)^2) * A,  beta_max )
       alpha ← 1.0 - beta

       // Równanie (6): lokalna funkcja widoczności szumu NVF (okno 3x3)
       var_x ← wariancja(X)
       JEŻELI var_x <= 1e-12:
           NVF ← macierz samych jedynek o rozmiarze X
       INACZEJ:
           średnia_3x3 ← filtr_uśredniający_3x3(X)
           odchylenie ← |X - średnia_3x3| / pierwiastek(var_x)
           NVF ← licznik_nvf / (licznik_nvf + var_x * (odchylenie ^ (2 - gamma)))

       // Równanie (10): nałożenie znaku
       pasma_Y[θ, λ] ← alpha * X + (1 - NVF) * beta * S_p + NVF * K * S_p

ETAP 3: Odwrotna 5-poziomowa DWT 9/7
  9. obraz_wynik ← IDWT_2D(pasma_Y, falka="bior4.4", tryb="periodization")
 10. ZWRÓĆ przytnij_i_zaokrąglij_uint8(obraz_wynik, 0, 255)
```

### 3.2. Ekstrakcja (odczyt odwrotny — `extract`)

* **Etap 1 — Dekompozycja oryginału i obrazu ze znakiem:**
  1. Sprawdź obecność `reference_image` (bez niego zgłoś `ValueError`).
  2. Wykonaj 5-poziomową DWT 9/7 na oryginale $X$ (`reference_image`) oraz na obrazie badanym $Y'$ (`watermarked_image`).
* **Etap 2 — Algebraiczne odwrócenie równania (10) w każdym podpasmie:**
  1. Z oryginału $X$ odtwórz dokładnie te same wagi $\alpha_{\lambda,\theta}, \beta_{\lambda,\theta}$ i mapę $\operatorname{NVF}(i,j)$.
  2. Oblicz łączną wagę znaku `waga = (1 - NVF) * beta + NVF * K` (zawsze dodatnia, rzędu `0.08..0.20`) i wyznacz $\hat{S}_{\lambda,\theta} = (Y'_{\lambda,\theta} - \alpha_{\lambda,\theta} X_{\lambda,\theta}) / \text{waga}$.
* **Etap 3 — Rekonstrukcja logo i progowanie bitów:**
  1. Złóż odtworzone podpasma $\hat{S}_{\lambda,\theta}$ przez odwrotną 5-poziomową DWT 9/7 do obrazu $\hat{S}$ ($512\times 512$).
  2. Zmniejsz $\hat{S}$ przez uśrednianie powierzchniowe (`INTER_AREA`) do siatki $32\times 32$ (Profil A) lub $64\times 64$ (Profil B) i proguj przy `127.5` (`>= 127.5 → 1`, `< 127.5 → 0`).

```text
ALGORYTM EKSTRAKCJA_COCOA(obraz_Y_prim[512x512], obraz_oryg_X[512x512], expected_length, K=0.08, gamma=0.65, beta_max=0.20)
WEJŚCIE:  obraz_Y_prim (ze znakiem / po ataku), obraz_oryg_X (reference_image), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Walidacja i 5-poziomowa DWT 9/7 obu obrazów
  1. JEŻELI obraz_oryg_X == BRAK: ZGŁOŚ ValueError
  2. M ← min(expected_length, 4096)
  3. odczytane ← tablica zer o długości expected_length
  4. pasma_X ← DWT_2D(obraz_oryg_X, falka="bior4.4", poziomy=5, tryb="periodization")
  5. pasma_Y ← DWT_2D(obraz_Y_prim, falka="bior4.4", poziomy=5, tryb="periodization")

ETAP 2: Odwrócenie równania (10) w każdym z 16 podpasm
  6. DLA KAŻDEGO podpasma (X, Y_p, λ, θ) w (pasma_X, pasma_Y):
       wyznacz alpha, beta oraz mapę NVF z podpasma oryginału X (identycznie jak w embed)
       waga_znaku ← max((1 - NVF) * beta + NVF * K, 1e-12)
       pasma_S_odzysk[θ, λ] ← (Y_p - alpha * X) / waga_znaku

ETAP 3: Odwrotna DWT, pomniejszenie i progowanie
  7. S_odzysk[512x512] ← IDWT_2D(pasma_S_odzysk, falka="bior4.4", tryb="periodization")
  8. bok ← 32 JEŻELI M <= 1024 INACZEJ 64
  9. siatka[bok x bok] ← przeskaluj S_odzysk do (bok, bok) metodą uśredniania (INTER_AREA)
 10. odczytane[0 .. M-1] ← (spłaszcz(siatka)[0 .. M-1] >= 127.5) jako {0, 1}
 11. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Wierność równaniom (6), (9) i (10):** wagi maski CSF (rys. 2(b)), amplitudy funkcji bazowych (Tabela 1), $\gamma = 0{,}65$, $K = 0{,}08$ i $\beta_{\max} = 0{,}2$ przyjęto z artykułu bez zmian. Siły celowo nie skalibrowano do 40 ± 1 dB, bo znak z założenia ma być widoczny.
2. **Ładunek jako obraz logo:** artykuł przyjmuje gotowy obraz znaku, a kontrakt wtyczki wektor bitów; bity układane są w siatkę $32\times 32$ lub $64\times 64$ i powiększane do $512\times 512$ metodą najbliższego sąsiada (wartości 0/255).
3. **Tryb brzegowy `periodization`:** podpasma na 5 poziomach mają boki będące potęgami dwójki ($256 \dots 16$), więc rekonstrukcja nie zmienia rozmiaru obrazu.
4. **Równoważny zapis NVF:** postać bez dzielenia przez $|r|$ daje w płaskich oknach dokładnie $\operatorname{NVF} = 1$, bez `NaN` i dzielenia przez zero; dla $|r| > 0$ wartości są identyczne z równaniem (6).
5. **Ekstrakcja przez odwrócenie równania (10):** wagi $\alpha$, $\beta$ i NVF wyznacza się z oryginału identycznie jak przy osadzaniu. Po odwrotnej DWT każde pole logo uśredniane jest powierzchniowo i progowane przy 127,5.
6. **Zgodność z publikacją:** Tabela 2 artykułu podaje dla Leny 31,6–32,7 dB i dla Baboon 30,2–31,0 dB; implementacja daje na Lenie 32,30 dB (logo `src/logo.png`).

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2)

Pomiar uzupełniający tym samym silnikiem, zbiorem, logo i atakami co sesje `bows100_A_compare_all7_logo` i `bows100_B_compare_classic6_logo`; FPR z ładunkiem `random` (seed 42). W nawiasach kwadratowych 95% CI średniej.

| Metryka | Profil A (1024 bity) | Profil B (4096 bitów) |
|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 31,31 ± 1,07 [31,09; 31,52]; 29,32–33,34 | 31,48 ± 1,11 [31,26; 31,70]; 29,42–33,54 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9552 ± 0,0157 [0,9521; 0,9584] | 0,9562 ± 0,0150 [0,9532; 0,9592] |
| **BER bez ataku** (średnia) | 0,0000 (maks. 0,0010) | 0,0000 (maks. 0,0015) |
| **Obrazy spełniające progi bez ataku** | 0/100 | 0/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,076 [0,074; 0,078] | 0,073 [0,071; 0,075] |
| **Najmniejszy BER (3 ataki)** | JPEG 75 – 0,000; rozmycie 3 – 0,000; skala 0,5 – 0,000 | rozmycie 3 – 0,000; JPEG 75 – 0,000; skala 0,5 – 0,000 |
| **Największy BER (3 ataki)** | obrót 5° – 0,378; wycięcie 10% – 0,225; mediana 3 – 0,002 | obrót 5° – 0,380; wycięcie 10% – 0,196; mediana 3 – 0,003 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,000 / 0,000 | 0,000 / 0,000 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,501 | — |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 29,3 / 26,8 | 37,4 / 33,1 |

### 5.2. Ocena i wnioski

* **Widoczność znaku i jakość tła:** 31,31 ± 1,07 dB w Profilu A i 31,48 ± 1,11 dB w Profilu B, czyli w zakresie publikacji (powyżej 30 dB). PSNR prawie nie zależy od profilu, bo zmienia się tylko rozdzielczość logo. Żaden obraz nie spełnia progu PSNR ≥ 38 dB, co jest oczekiwane dla znaku widocznego; kolumna `passed` nie ma tu znaczenia.
* **Odporność odczytu:** kompresja, filtry, skalowanie, szumy i oba ataki DL praktycznie nie zmieniają odczytu (BER ≤ 0,002 w Profilu A i ≤ 0,003 w Profilu B). Regeneracja neuronowa, która usuwa znaki niewidoczne (BER 0,186–0,503), zachowuje znak widoczny, który jest częścią treści obrazu. Psują odczyt tylko obrót o 5° (0,378) i wycięcie 10% (0,225). Na obrazach nieoznaczonych jest 0/100 fałszywych alarmów.
* **Znakowanie widoczne a niewidoczne:** niski BER jest skutkiem dużej energii znaku (o ok. 9 dB niższy PSNR niż metod skalibrowanych do 40 dB) i dostępu do oryginału. Nie oznacza to przewagi nad metodami niewidocznymi; odporność znaku widocznego to w praktyce odporność na jego usunięcie z obrazu, której benchmark nie mierzy.
* **Rola w aplikacji:** przykład przeniesienia algorytmu widocznego na wspólny kontrakt wtyczki i działania ostrzeżeń kalibracji bramki `test_plugin.py`.
* **Werdykt:** poprawna i bezstanowa implementacja metody widocznej; do oznaczania własności w treści obrazu, poza rankingiem odporności metod niewidocznych.

---

## 6. Odwołania wewnętrzne repozytorium

Wykluczenie znakowania widocznego z benchmarku: `agents/project_rules/01_PROJECT_ASSUMPTIONS.md` §4.7 i `docs/dokumentacja.md` §6.1; zgodność z kontraktem: `agents/project_rules/plugin.md` §1.4 i §6; pomiar uzupełniający: wpis `logs/dev_journal.md` z 2026-11-30.
