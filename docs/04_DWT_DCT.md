# Algorytm DWT-DCT (Singh-DWT-DCT-2017)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `plugins/classic/dwt_dct_plugin.py` (klucz: `dwt_dct`) |
| **Źródło naukowe** | A. K. Singh, *„Improved hybrid algorithm for robust and imperceptible multiple watermarking using digital images”*, Multimedia Tools and Applications 76 (2017), s. 8881–8900, DOI: 10.1007/s11042-016-3514-z |
| **Domena** | Hybrydowa (`DWT-DCT`) — 1. poziom DWT (`cA`) + blokowa DCT $8 \times 8$ kanału $Y$ |
| **Typ ekstrakcji** | Nieślepa (`Non-Blind`, `is_blind = False` — wymaga oryginalnego nośnika `reference_image`) |
| **Obsługiwane profile** | Profil A (1024 bity), Profil B (4096 bitów) |
| **Pojemność domyślna** | 15 360 bitów ($32 \times 32$ bloki $8 \times 8$ × 15 współczynników pasma średniego) |
| **Parametry domyślne** | `seed = 42`, `wavelet = "haar"`, `alpha = 0.21`, `min_change = 8.0` |

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Metody hybrydowe **DWT-DCT** łączą zalety obu domen częstotliwościowych: stabilność energetyczną podpasma aproksymacji falkowej (DWT) z precyzyjną selekcją średnich częstotliwości bloków kosinusowych (DCT). Kompresja JPEG i filtry dolnoprzepustowe usuwają przede wszystkim wysokie częstotliwości szczegółów, podczas gdy energia obrazu — oraz zmiana wprowadzona w niskich/średnich częstotliwościach podpasma aproksymacji $cA$ — przetrwa nawet agresywne zniekształcenia.

**Wykorzystane przekształcenia:**
1. **Jednopoziomowa 2D DWT (falka Haara):** rozkłada kanał $Y$ ($512 \times 512$) na aproksymację $cA$ ($256 \times 256$) i trzy podpasma szczegółów $(cH, cV, cD)$, które pozostają nietknięte.
2. **Blokowa ortonormalna 2D DCT-II ($8 \times 8$) podpasma $cA$:** dzieli $cA$ ($256 \times 256$) na $32 \times 32 = 1024$ bloków $8 \times 8$. W każdym bloku wybiera się **pasmo średnich częstotliwości** zdefiniowane sumą indeksów $u + v \in [3, 6]$ (dokładnie 15 współczynników na blok) — omija ono składową stałą DC (chroni jasność bloku) oraz najwyższe częstotliwości usuwane przez JPEG.
3. **Adaptacyjny wybór najsilniejszych nośników:** spośród wszystkich $1024 \times 15 = 15\,360$ współczynników średniego pasma wybiera się $N$ pozycji o **największej wartości bezwzględnej $|f|$** w oryginalnym nośniku (tam modyfikacja proporcjonalna do $|f|$ jest najlepiej zamaskowana przez silną energię lokalną — efekt maskowania kontrastem).
4. **Multiplikatywna modulacja amplitudy (równ. 11 artykułu):** dla bitu bipolarnego $w(k) \in \{-1, +1\}$ ($0 \mapsto -1$, $1 \mapsto +1$):
   $$f'(m, n) = f(m, n) + \operatorname{sgn}\!\big(f(m, n)\big) \cdot w(k) \cdot \max\!\big(\alpha \cdot |f(m, n)|,\; \text{min\_change}\big)$$
   Oznacza to: dla bitu `1` **zwiększamy** moduł współczynnika $|f|$ (oddalamy go od zera), a dla bitu `0` **zmniejszamy** $|f|$ (zbliżamy go do zera).
5. **Demodulacja z referencją oryginału (równ. 12 artykułu):** mając oryginalny obraz nośny (`reference_image`), wyznaczamy oryginalne współczynniki $f$, te same pozycje nośników i sprawdzamy kierunek zmiany:
   $$w_r(k) = \frac{f'(m, n) - f(m, n)}{\alpha \cdot f(m, n)}, \qquad \hat{b}_k = \begin{cases} 1 & \text{gdy } (f' - f)\cdot \operatorname{sgn}(f) > 0 \\ 0 & \text{w przeciwnym razie} \end{cases}$$
6. **Odwrotna kolejność transformat:** najpierw odwrotna 2D IDCT bloków $8 \times 8$ (odtworzenie $cA'$), a następnie odwrotna 2D IDWT (złożenie $cA'$ z nietkniętymi szczegółami $(cH, cV, cD)$).

---

## 2. Wady i zalety

### Zalety
* **Najwyższa odporność na ataki sygnałowe w całym zestawie klasycznym:** osadzanie w najsilniejszych współczynnikach aproksymacji DWT w paśmie średnim DCT i odniesienie do oryginału sprawia, że znak doskonale znosi kompresję JPEG, szum Gaussa, szum sól i pieprz oraz filtrację (w wstępnym benchmarku 5 obrazów średni BER po 8 atakach wyniósł ok. 0,15 — ponad dwukrotnie mniej niż pozostałe metody klasyczne).
* **Bardzo dobry kompromis jakość–pojemność:** nawet w Profilu B (4096 bitów) przy sile skalibrowanej dla Profilu A utrzymuje wysoki PSNR ($\approx 38{,}8$ dB) i SSIM ($\approx 0{,}978$).
* **Wysoka pojemność (15 360 bitów):** bezpieczny zapas ponad Profil B.
* **Prosta, przejrzysta i szybka matematyka:** jednoznaczny znak różnicy $(f' - f)\cdot\operatorname{sgn}(f)$ bez skomplikowanych iteracji.

### Wady
* **Ekstrakcja nieślepa (`Non-Blind`, `is_blind = False`):** do odczytu znaku **bezwzględnie wymagany jest oryginalny, nieoznakowany obraz nośny** (`reference_image`), co wyklucza zastosowania, w których detektor działa bez bazy oryginałów.
* **Nadal wrażliwa na ataki geometryczne bez resynchronizacji:** obrót i przeskalowanie przesuwają współrzędne pikseli względem oryginalnego nośnika, przez co odejmowanie $f' - f$ porównuje niepasujące fragmenty obrazu.
* **Zależność jakości od długości ładunku:** w Profilu B wybierane jest 4096 zamiast 1024 najsilniejszych współczynników, więc metoda sięga po słabsze składowe (konieczność dolnego progu `min_change`).
* **Efekt regresji do średniej w analizie FPR na niezbalansowanym logo (etap `9.3`):** przy parowaniu z innym czystym obrazem nośnym, ponieważ pozycje wybrane z $I_{\text{ref}}$ to jego najsilniejsze ekstrema $|f|$, w niezależnym obrazie $I_{\text{test}}$ w tych samych pozycjach zachodzi niemal zawsze $f'\cdot\operatorname{sgn}(f) < |f|$, więc odczyt daje przewagę zer (dla ładunku `random` BER pozostaje idealnie $\approx 0{,}50$, dla `logo` z 62% jedynek rośnie do $\approx 0{,}61$).

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Najpierw zmniejszamy obraz o połowę (biorąc uśrednioną wersję z 1. poziomu falki Haara — podpasmo $cA$), a potem dzielimy tę miniaturkę na 1024 kafelki $8 \times 8$ i zamieniamy każdy kafelek na współczynniki falowe DCT. Ze środka każdego kafelka (pasma średnich częstotliwości) zbieramy wszystkie współczynniki i wybieramy `N` **najmocniejszych** (o największej wartości bezwzględnej). Żeby zapisać bit `1`, jeszcze bardziej **wzmacniamy** taki współczynnik (o `21%`, lecz co najmniej o `8` jednostek), a dla bitu `0` — lekko go **osłabiamy** w stronę zera. Podczas odczytu bierzemy oryginał zdjęcia obok badanego zdjęcia, sprawdzamy te same `N` najmocniejszych współczynników i pytamy: *„czy ten współczynnik urósł (oddalił się od zera) względem oryginału, czy zmalał?”*. Jeśli urósł — to była `1`; jeśli zmalał — to było `0`!

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Pierwszy poziom transformaty falkowej (DWT):**
  1. Rozłóż kanał $Y$ ($512 \times 512$) falką Haara na aproksymację $cA$ ($256 \times 256$) i trzy podpasma szczegółów $(cH, cV, cD)$. Szczegóły odłóż bez zmian.
* **Etap 2 — Blokowa transformata DCT aproksymacji:**
  1. Podziel $cA$ na $32 \times 32 = 1024$ bloki $8 \times 8$ i policz ortonormalną 2D DCT każdego bloku.
* **Etap 3 — Wybór nośników i tajna kolejność:**
  1. Z każdego bloku wyodrębnij 15 pozycji pasma średniego ($3 \le u + v \le 6$).
  2. Spośród wszystkich 15 360 kandydatów wybierz $N$ współczynników o największym $|f|$ (stabilne sortowanie malejące).
  3. Wymieszaj kolejność tych $N$ pozycji za pomocą permutacji z klucza `seed`.
* **Etap 4 — Modulacja multiplikatywna (równ. 11):**
  1. Dla każdego z $N$ wybranych współczynników $f$:
     * ustal znak bazowy `sgn = +1` (gdy $f \ge 0$) lub `-1` (gdy $f < 0$),
     * policz siłę zmiany `skok = max(alpha * |f|, min_change)`,
     * dla bitu `1` przesuń współczynnik od zera: `f' = f + sgn * skok`,
     * dla bitu `0` przesuń współczynnik w stronę zera: `f' = f - sgn * skok`.
* **Etap 5 — Rekonstrukcja (odwrotna kolejność: IDCT, potem IDWT):**
  1. Policz odwrotną 2D IDCT wszystkich bloków $8 \times 8$ i złóż zmodyfikowane podpasmo $cA'$.
  2. Policz odwrotną 2D IDWT z $(cA', (cH, cV, cD))$, przytnij do `[0, 255]` i zaokrąglij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_DWT_DCT(obraz_Y[512x512], bity[0..N-1], seed=42, falka="haar", alpha=0.21, min_change=8.0)
WEJŚCIE:  obraz_Y, wektor bitów bity ∈ {0, 1}
WYJŚCIE:  obraz_znakowany[512x512]

ETAP 1 i 2: DWT + blokowa DCT
  1. (cA, szczegóły) ← DWT_2D(obraz_Y, falka, poziom=1)       // cA ma rozmiar 256x256
  2. bloki_DCT ← podziel cA na 1024 bloki 8x8 i policz 2D DCT (norm="ortho")
  3. K ← min(N, 15360)

ETAP 3: Wybór K najsilniejszych nośników pasma średniego
  4. kandydaci ← wszystkie pozycje (u, v) w każdym bloku, gdzie 3 <= u + v <= 6
  5. najsilniejsze ← K indeksów z kandydaci o największej wartości |bloki_DCT[indeks]|
  6. nośniki ← losowa permutacja listy najsilniejsze z użyciem seed

ETAP 4: Modulacja amplitudy (równanie 11)
  7. DLA i = 0 .. K - 1:
       f ← bloki_DCT[nośniki[i]]
       polaryzacja ← +1 JEŻELI f >= 0 INACZEJ -1
       w ← +1 JEŻELI bity[i] == 1 INACZEJ -1
       zmiana ← max(alpha * |f|, min_change)
       bloki_DCT[nośniki[i]] ← f + w * polaryzacja * zmiana

ETAP 5: IDCT → IDWT
  8. cA_nowe ← policz 2D IDCT każdego bloku i złóż z powrotem w macierz 256x256
  9. obraz_znakowany ← IDWT_2D((cA_nowe, szczegóły), falka)
 10. ZWRÓĆ przytnij_i_zaokrąglij_uint8(obraz_znakowany, 0, 255)
```

### 3.2. Ekstrakcja (odczyt — `extract`)

* **Etap 1 — Sprawdzenie oryginału (`reference_image`):**
  1. Upewnij się, że przekazano oryginalny obraz nośny `reference_image` (bez niego zgłoś `ValueError`).
* **Etap 2 — Równoległa analiza oryginału i obrazu badanego:**
  1. Wykonaj ten sam potok `DWT (cA) → blokowa 2D DCT` osobno na **oryginale** (`original`) oraz na **obrazie badanym** (`received`).
* **Etap 3 — Odtworzenie pozycji nośników i porównanie (równ. 12):**
  1. Z macierzy **oryginału** (`original`) wybierz dokładnie te same `M = min(expected_length, 15360)` najsilniejszych współczynników pasma średniego i wymieszaj je kluczem `seed`.
  2. Dla każdego nośnika porównaj wartość odebraną `f'` z oryginalną `f`:
     * jeśli `(f' - f) * polaryzacja(f) > 0` (moduł wzrósł względem oryginału) $\to$ bit **`1`**,
     * w przeciwnym razie $\to$ bit **`0`**.
  3. Jeśli `expected_length > 15360`, dopełnij wynik zerami.

```text
ALGORYTM EKSTRAKCJA_DWT_DCT(obraz_badany[512x512], obraz_oryginalny[512x512], expected_length, seed=42, falka="haar")
WEJŚCIE:  obraz_badany (po ataku), obraz_oryginalny (reference_image), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Walidacja
  1. JEŻELI obraz_oryginalny == BRAK: ZGŁOŚ BŁĄD (wtyczka nieślepa wymaga oryginału)
  2. M ← min(expected_length, 15360)
  3. odczytane ← tablica zer o długości expected_length

ETAP 2: DWT + blokowa DCT obu obrazów
  4. oryg_DCT ← blokowa_DCT_8x8( DWT_2D(obraz_oryginalny, falka).cA )
  5. odebr_DCT ← blokowa_DCT_8x8( DWT_2D(obraz_badany, falka).cA )

ETAP 3: Odtworzenie nośników z oryginału i demodulacja (równanie 12)
  6. nośniki ← wybierz M najsilniejszych współczynników z oryg_DCT (3 <= u+v <= 6) i wymieszaj z seed
  7. DLA i = 0 .. M - 1:
       f ← oryg_DCT[nośniki[i]]
       f_prim ← odebr_DCT[nośniki[i]]
       polaryzacja ← +1 JEŻELI f >= 0 INACZEJ -1
       JEŻELI (f_prim - f) * polaryzacja > 0:
           odczytane[i] ← 1
       INACZEJ:
           odczytane[i] ← 0

  8. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Przeniesienie reguły bitowej ze ścieżki tekstowej i rezygnacja z SVD:** oryginalna praca Singh (2017) osadzała obraz-logo poprzez SVD ($S_c + \alpha S_w$), co do ekstrakcji wymagało macierzy $U_w, V_w$ znaku — zakazanych w `plugin.md` §1.4 (atak niejednoznaczności). Ponadto dla ortonormalnej DCT wartości osobliwe macierzy $C A C^T$ są identyczne z wartościami osobliwymi $A$, więc krok SVD redukowałby metodę do DWT-SVD. Połączono więc dziedzinę DWT-DCT ścieżki obrazowej z regułą bitową (równ. 11–12) ścieżki tekstowej artykułu (`logs/dev_journal.md` wpis 28).
2. **Globalny wybór $N$ największych $|f|$ zamiast 1 współczynnika na blok:** przy osadzaniu w każdym bloku z osobna w gładkich/nasyconych blokach zachodziło $f \approx 0$, więc zmiana multiplikatywna znikała i dawała BER = 0,13 bez ataku. Wybór globalny w obrębie całego podpasma $cA$ (zgodny z §4.3 artykułu) zredukował BER Profilu A do `0,0000` (`logs/dev_journal.md` wpis 29).
3. **Dolny próg zmiany `min_change = 8.0` (strefa martwa zaokrąglenia):** zmiana $c$ współczynnika DCT w $cA$ rozkłada się na obszar $16 \times 16$ pikseli z amplitudą $\le c/8$; przy $c < 4$ zaokrąglenie do `uint8` całkowicie kasuje bit (w Profilu B dawało to BER = 0,012). Próg `min_change = 8.0` wyeliminował strefę martwą kosztem $\le 0{,}2$ dB (`logs/dev_journal.md` wpis 30).
4. **Kalibracja `alpha`:** przebadano $\alpha \in \{0{,}18; 0{,}20; 0{,}21; 0{,}22; 0{,}25\}$; wartość **`alpha = 0.21`** dała na `src/example.png` (Profil A) **PSNR = 40,22 dB**, SSIM ≈ 0,985, BER = 0 (Profil B: 38,76 dB, BER ≈ 0,0017 przez pojedyncze obcięcia w blokach o pełnej rozpiętości jasności — brak kompensacji, jak w artykule).
5. **Korekta terminologii (`11.2`):** w docstringu zmieniono opis z mylącego „Semi-Blind” na ścisłe **`Non-Blind` (nieślepa)** zgodnie z `plugin.md` §1.4.
6. **Parowanie sąsiedniego nośnika w planie FPR (`9.3`):** przekazanie własnego czystego nośnika jako referencji dałoby $f' - f \equiv 0$ (sztuczny wektor samych zer). Silnik przekazuje więc sąsiedni nieznakowany nośnik, a efekt regresji do średniej na maksimach $|f|$ opisano w notatce metodologicznej `logs/dev_journal.md` (wpis 238).

---

## 5. Miejsce na ocenę

*(Do uzupełnienia po przeprowadzeniu pełnego benchmarku na 100 obrazach w etapie `19.1`)*

### 5.1. Podsumowanie wyników liczbowych (100 obrazów)

| Metryka / scenariusz | Profil A (1024 bity) | Profil B (4096 bitów) | Uwagi / źródło sesji |
|---|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD, 95% CI) | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |
| **SSIM osadzenia** (średnia ± SD, 95% CI) | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |
| **BER bez ataku (`none`)** | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |
| **Średni BER po atakach klasycznych** (równo ważony, 95% CI) | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |
| **Najlepsza odporność (atak / BER)** | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |
| **Najgorsza odporność (atak / BER)** | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |
| **BER po atakach DL (`dl_regen` / `dl_adv`)** | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |
| **FPR przy $\tau = 0{,}15$ (ładunek `random`)** | `[DO UZUPEŁNIENIA]` | — | |
| **Średni czas `embed` / `extract` [ms]** | `[DO UZUPEŁNIENIA]` | `[DO UZUPEŁNIENIA]` | |

### 5.2. Ocena autorska i wnioski

* **Niedostrzegalność (jakość wizualna):** `[miejsce na ocenę]`
* **Odporność na ataki sygnałowe, geometryczne i DL:** `[miejsce na ocenę]`
* **Koszt wymogu nieślepoty (`reference_image`) wobec zysku odporności:** `[miejsce na ocenę]`
* **Ocena końcowa / werdykt:** `[miejsce na ocenę]`
