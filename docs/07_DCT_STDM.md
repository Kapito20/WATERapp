# Algorytm DCT-STDM (Chen-Wornell-STDM-2001)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `workspace/plugins/dct_stdm_plugin.py` (klucz: `dct_stdm`, wtyczka użytkownika) |
| **Źródło naukowe** | B. Chen, G. W. Wornell, *„Quantization Index Modulation: A Class of Provably Good Methods for Digital Watermarking and Information Embedding”*, IEEE Transactions on Information Theory 47(4) (2001), s. 1423–1443, DOI: 10.1109/18.923725 (§V-B, równania (6), (7) i (27); dither z §V-A ii) |
| **Domena** | Częstotliwościowa (`DCT`) — średnie pasmo bloków $8 \times 8$ kanału luminancji $Y$ |
| **Typ ekstrakcji** | Ślepa (`Blind`, `is_blind = True`) |
| **Obsługiwane profile** | Profil A (1024 bity), Profil B (4096 bitów) |
| **Pojemność domyślna** | 4096 bitów ($64 \times 64$ bloki × 1 bit), niezależna od parametrów i od obrazu |
| **Parametry domyślne** | `delta = 132.0` ($\Delta$), `band_length = 16` ($L$), `band_start = 10`, `seed = 42` |
| **Wynik bramki `test_plugin.py`** | `PRZYJĘTO` (kod 0, bez ostrzeżeń) |

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

**QIM (*Quantization Index Modulation*)** Chena i Wornella zapisuje bit przez wybór jednego z dwóch kwantyzatorów: zaokrąglenie sygnału na siatkę „zerową” oznacza bit `0`, a na siatkę „jedynkową” — bit `1`. Dekoder nie zna oryginału; sprawdza tylko, której siatki odebrana wartość jest bliżej. W odróżnieniu od metod addytywnych sam nośnik nie jest dla dekodera szumem (*host-interference rejection*), więc bez ataku odczyt jest bezbłędny niezależnie od treści obrazu.

**STDM (*Spread-Transform Dither Modulation*)**, rozwinięcie opisane w §V-B artykułu, nie kwantuje pojedynczych współczynników, lecz **jeden rzut** wielu współczynników na losowy wektor jednostkowy. Cała zmiana wzdłuż tego wektora rozkłada się po równo na $L$ współczynników, a zaburzenia do niego prostopadłe nie wpływają na odczyt.

**Wykorzystane przekształcenia:**
1. **Blokowa ortonormalna 2D DCT-II ($8 \times 8$):** kanał $Y$ dzieli się na $64 \times 64 = 4096$ bloków. Transformata jest unitarna, więc energia zmiany w dziedzinie DCT równa się energii zmiany pikseli.
2. **Wektor hosta $\mathbf{x}$:** $L = 16$ współczynników o kolejnych pozycjach zigzag $10 \dots 25$ (przekątne $u + v = 4$ i $u + v = 5$ w całości oraz 5 z 7 pozycji przekątnej $u + v = 6$). Pasmo omija składową DC i najniższe częstotliwości, które są najlepiej widoczne, oraz najwyższe częstotliwości, które usuwa JPEG.
3. **Rzut na wektor rozpraszający (równ. 6):**
   $$\tilde{x} = \mathbf{x}^T \mathbf{v}, \qquad \mathbf{v} \in \{\pm 1/\sqrt{L}\}^L, \quad \|\mathbf{v}\| = 1$$
   Wektor $\mathbf{v}$ jest pseudolosowy, osobny dla każdego bloku i wynika wyłącznie z klucza `seed`.
4. **Dwie kraty z ditherem (§V-A ii):** $d[0]$ ma rozkład jednostajny w $[-\Delta/2, \Delta/2)$, a $d[1]$ jest przesunięte o pół kroku:
   $$d[1] = \begin{cases} d[0] + \Delta/2, & d[0] < 0 \\ d[0] - \Delta/2, & d[0] \ge 0 \end{cases}$$
   Dither ukrywa położenie krat przed osobą bez klucza i sprawia, że błąd kwantyzacji ma rozkład jednostajny niezależnie od obrazu.
5. **Kwantyzacja rzutu (równ. 27) i rekonstrukcja (równ. 7):**
   $$\tilde{s} = q_\Delta\big(\tilde{x} + d[m]\big) - d[m], \qquad q_\Delta(t) = \Delta \cdot \operatorname{round}(t / \Delta), \qquad \mathbf{s} = \mathbf{x} + (\tilde{s} - \tilde{x})\,\mathbf{v}$$
6. **Dekoder minimalnej odległości:** z odebranego bloku liczy się $\tilde{y} = \mathbf{y}^T \mathbf{v}$ i wybiera bit
   $$\hat{m} = \arg\min_{m \in \{0, 1\}} \big|\tilde{y} - \big(q_\Delta(\tilde{y} + d[m]) - d[m]\big)\big|$$
   Kraty są odległe o $\Delta/2$, więc bit jest odczytany poprawnie, dopóki zaburzenie rzutu nie przekroczy $\Delta/4$ (domyślnie 33).

**Zniekształcenie w postaci zamkniętej.** Błąd kwantyzacji jest jednostajny w $[-\Delta/2, \Delta/2]$, więc $\mathbb{E}[(\tilde{s} - \tilde{x})^2] = \Delta^2 / 12$ (równ. 24). Przy unitarnej DCT i $\|\mathbf{v}\| = 1$ błąd średniokwadratowy na piksel bloku nośnego wynosi:
$$\text{MSE} = \frac{\Delta^2}{12 \cdot 64}$$
Dla $\Delta = 132$ i 1024 z 4096 bloków (Profil A) daje to PSNR kanału $Y$ 40,59 dB, a dla wszystkich bloków (Profil B) 34,57 dB. Pomiar na obrazach deweloperskich: 40,46 i 34,46 dB.

---

## 2. Wady i zalety

### Zalety
* **Najlepsza odporność sygnałowa wśród metod ślepych zestawu:** na 100 obrazach BOWS2 (Profil A) BER 0,000 po JPEG 75 i po szumie $\sigma = 5$; BER ≤ 0,001 utrzymuje się do JPEG 50, a BER 0 do szumu $\sigma = 14$.
* **Jakość niezależna od treści obrazu:** zniekształcenie wynosi $\Delta^2/768$ na piksel bloku nośnego bez względu na nośnik, dlatego PSNR na 100 obrazach to 40,28 ± 0,26 dB. Jest to jedyna metoda zestawu, która zachowuje kalibrację 40 dB na całym zbiorze.
* **Bezbłędny odczyt bez ataku:** BER = 0 na wszystkich 100 obrazach w obu profilach, także w blokach nasyconych (kompensacja obcinania).
* **Odporność na perturbację adwersarialną:** atak `dl_adv` o budżecie $\varepsilon \le 4$ nie zmienia żadnego bitu, bo jego największy wpływ na rzut ($8\varepsilon = 32$) jest mniejszy niż margines $\Delta/4 = 33$.
* **Ekstrakcja ślepa z kluczem, mały koszt:** osadzanie ok. 6 ms, odczyt ok. 3 ms (Profil A, CPU); bez znajomości `seed` nieznane są kolejność bloków, wektory $\mathbf{v}$ i dither.
* **Pełna zgodność z kontraktem:** brak danych pomocniczych z ładunku, ekstrakcja bezstanowa, pojemność niezależna od parametrów.

### Wady
* **Wrażliwość na filtrację dolnoprzepustową:** rozmycie, mediana i zmniejszenie obrazu tłumią średnie pasmo (BER 0,253, 0,389 i 0,455), a krata o stałym kroku nie jest niezmiennicza względem skalowania amplitudy. Przeniesienie pasma niżej (np. `band_start = 3`) zmniejsza te wartości kosztem widoczności w gładkich obszarach.
* **Brak synchronizacji geometrycznej:** obrót już o 1° daje odczyt losowy (BER 0,506).
* **Regeneracja neuronowa usuwa znak:** po `dl_regen` BER wynosi 0,488.
* **Spadek jakości w Profilu B:** cztery razy więcej bloków nośnych to ok. 6 dB mniej (34,36 dB na 100 obrazach); przy sile kalibrowanej dla Profilu A żaden obraz nie spełnia progu PSNR ≥ 38 dB.
* **Widoczność w gładkich obszarach:** stałe zniekształcenie nie korzysta z maskowania teksturą; na 13 ze 100 obrazów SSIM spada poniżej 0,95.

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Obraz dzielimy na 4096 kafelków $8 \times 8$, a klucz losuje, który kafelek niesie który bit. Z kafelka bierzemy 16 „średnich” liczb DCT (ani zbyt widocznych, ani zbyt łatwych do skasowania przez JPEG) i mieszamy je w **jedną** liczbę: każdą mnożymy przez $+\tfrac14$ albo $-\tfrac14$ według tajnego wzoru i wszystko sumujemy. Tę jedną liczbę przesuwamy na najbliższą kreskę linijki. Linijki są dwie: „zerowa” i „jedynkowa”, o kreskach co 132, przesuniętych względem siebie o 66; każdy kafelek ma ponadto własne tajne przesunięcie obu linijek. Potrzebną zmianę rozdzielamy równo na wszystkie 16 liczb, więc żadna nie zmienia się mocno. Odbiorca z tym samym kluczem miesza liczby tak samo i sprawdza, do której linijki jest bliżej. Żeby zmienić bit, atakujący musiałby przesunąć wynik o ponad 33, a losowy szum z plusami i minusami w większości sam się znosi.

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Klucz:**
  1. Z `seed` wylosuj kolejno: permutację 4096 bloków, znaki wektorów $\mathbf{v}$ (macierz $4096 \times L$) i dither jednostkowy w $[-0{,}5;\, 0{,}5)$ dla każdego bloku.
* **Etap 2 — Rzut pasma DCT:**
  1. Podziel kanał $Y$ na bloki $8 \times 8$; bit $i$ trafia do bloku `order[i]`.
  2. Oblicz ortonormalną DCT-II bloków nośnych i odczytaj $L$ współczynników pasma.
  3. Oblicz rzut $\tilde{x} = \mathbf{x}^T\mathbf{v}$.
* **Etap 3 — Kwantyzacja na kratę bitu:**
  1. Wyznacz dither $d[m]$ dla osadzanego bitu i cel $\tilde{s} = q_\Delta(\tilde{x} + d[m]) - d[m]$.
  2. Jeśli celu nie da się osiągnąć pikselami z zakresu $[0, 255]$, zastąp go sąsiednim punktem **tej samej** kraty (odległym o $\Delta$).
  3. Dodaj $(\tilde{s} - \tilde{x})\,\mathbf{v}$ do współczynników pasma i wykonaj IDCT.
* **Etap 4 — Kompensacja obcinania (POCS):**
  1. Powtórz 16 razy: obetnij blok do $[0, 255]$, zmierz rzut w dziedzinie pikseli ($\langle \text{blok}, p \rangle$, gdzie $p = \text{IDCT}(\mathbf{v})$) i dodaj brakującą różnicę wzdłuż $p$.
  2. Na końcu zaokrąglij i przytnij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_DCT_STDM(obraz_Y[512x512], bity[0..N-1], delta=132, L=16, start=10, seed=42)
WEJŚCIE:  obraz_Y, wektor bitów bity ∈ {0, 1}
WYJŚCIE:  obraz_znakowany[512x512]

ETAP 1: Klucz
  1. rng ← generator_losowy(seed)
  2. order ← losowa permutacja 0..4095
  3. V[4096 x L] ← losowe znaki ±1 / pierwiastek(L)
  4. u[4096] ← losowe liczby z [-0.5, 0.5)
  5. pasmo ← pozycje zigzag start .. start + L - 1

ETAP 2–3: Rzut, kwantyzacja i rekonstrukcja
  6. DLA i = 0 .. min(N, 4096) - 1:
       b ← order[i];  v ← V[b]
       F ← DCT_2D(blok[b])                                  // ortonormalna
       x_t ← suma(F[pasmo] * v)                             // równ. (6)
       d0 ← delta * u[b]
       d1 ← d0 + delta/2 JEŻELI d0 < 0 INACZEJ d0 - delta/2
       d ← d1 JEŻELI bity[i] == 1 INACZEJ d0
       s_t ← delta * ZAOKRĄGLIJ((x_t + d) / delta) - d      // równ. (27)
       p ← IDCT_2D(v wstawione w pasmo)                     // wzorzec w pikselach, ||p|| = 1
       JEŻELI s_t > 255 * suma(max(p, 0)): s_t ← s_t - delta
       JEŻELI s_t < 255 * suma(min(p, 0)): s_t ← s_t + delta
       F[pasmo] ← F[pasmo] + (s_t - x_t) * v                // równ. (7)
       B ← IDCT_2D(F)

       // ETAP 4: naprzemienne rzutowanie na [0, 255]^64 i hiperpłaszczyznę <B, p> = s_t
       POWTÓRZ 16 razy:
           B ← przytnij(B, 0, 255)
           B ← B + (s_t - suma(B * p)) * p
       blok[b] ← B

  7. ZWRÓĆ przytnij_i_zaokrąglij_uint8(złóż bloki, 0, 255)
```

### 3.2. Ekstrakcja (odczyt — `extract`)

* **Etap 1 — Odtworzenie klucza:** z `seed` wylosuj te same: permutację, wektory $\mathbf{v}$ i dither.
* **Etap 2 — Odczyt rzutu:** dla kolejnych bloków permutacji oblicz DCT i rzut $\tilde{y} = \mathbf{y}^T\mathbf{v}$.
* **Etap 3 — Decyzja:** oblicz odległość $\tilde{y}$ od najbliższego punktu kraty `0` i kraty `1`; bit to indeks bliższej kraty (remis daje `0`). Bity ponad 4096 dopełnij zerami.

```text
ALGORYTM EKSTRAKCJA_DCT_STDM(obraz_Y[512x512], expected_length, delta=132, L=16, start=10, seed=42)
WEJŚCIE:  obraz_Y (potencjalnie po ataku), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

  1. odtwórz order, V, u i pasmo z seed (jak w ZNAKOWANIE_DCT_STDM)
  2. odczytane ← tablica zer o długości expected_length
  3. DLA i = 0 .. min(expected_length, 4096) - 1:
       b ← order[i]
       y_t ← suma(DCT_2D(blok[b])[pasmo] * V[b])
       DLA m = 0, 1:
           punkt[m] ← delta * ZAOKRĄGLIJ((y_t + d_m) / delta) - d_m
           odl[m] ← |y_t - punkt[m]|
       odczytane[i] ← 1 JEŻELI odl[1] < odl[0] INACZEJ 0
  4. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Wybór metody:** zestaw potrzebował odpornej, ślepej metody DCT obok kruchej wtyczki `DCT-RDH`. Wybrano STDM, bo ma ścisłe uzasadnienie w teorii informacji, wzór na zniekształcenie w postaci zamkniętej i nie potrzebuje danych pomocniczych.
2. **Opracowanie wyłącznie na podstawie dokumentacji kontraktu:** wtyczkę opracował zewnętrzny inżynier na podstawie opisu kontraktu, szablonu `plugin_template.py`, `test.py` i `test_plugin.py`. Przyjęto ją bez zmian w pliku, co jednocześnie sprawdziło kompletność zasad tworzenia wtyczek. Wtyczka pozostaje w `workspace/plugins/` jako przykład dołączenia własnego algorytmu.
3. **Wektor hosta i dziedzina (odstępstwo od artykułu):** artykuł definiuje STDM dla dowolnego wektora i nie wskazuje transformaty. Przyjęto $L = 16$ współczynników średniego pasma DCT bloku $8 \times 8$, po jednym bicie na blok, co daje dokładnie 4096 bitów (Profil B).
4. **Osobny wektor $\mathbf{v}$ i dither dla każdego bloku:** artykuł zaleca wektor pseudolosowy dla rozproszenia zniekształcenia i dopuszcza różne sekwencje ditheru w blokach. Zmniejsza to regularność wzoru i utrudnia jego odtworzenie.
5. **Brak kodowania korekcyjnego:** odpowiada przypadkowi „uncoded” artykułu ($z_i = b_i$), żeby BER mierzył samą modulację, porównywalnie z innymi wtyczkami.
6. **Kompensacja obcinania (POCS):** artykuł zakłada sygnał bez ograniczeń zakresu. W blokach nasyconych obcięcie do $[0, 255]$ zmienia rzut, więc naprzemienne rzutowanie na kostkę $[0, 255]^{64}$ i hiperpłaszczyznę $\langle \mathbf{s}, p \rangle = \tilde{s}$ przywraca jego wartość. Cel nieosiągalny w kostce zastępuje sąsiedni punkt tej samej kraty; $\Delta \le 255$ gwarantuje, że taki punkt istnieje.
7. **Kalibracja `delta`:** na `src/example.png` (Profil A) przy kalibracji 128 → 40,30 dB, **132 → 40,04 dB**, 136 → 39,79 dB, BER = 0. Po zmianie logo testowego i wprowadzeniu addytywnego scalania luminancji domyślna $\Delta = 132$ daje **PSNR = 39,86 dB** i SSIM = 0,9554 (Profil B: 33,90 dB, 0,8308), nadal w oknie 40 ± 1 dB.
8. **Zakres $\Delta \in [8, 255]$:** poniżej 8 zmiana pikseli ginie w zaokrągleniu do `uint8` (BER bez ataku 0,06 dla $\Delta = 6$ i 0,39 dla $\Delta = 4$).

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2)

Źródło: sesje `bows100_A_compare_all7_logo` (Profil A), `bows100_B_compare_classic6_logo` (Profil B) i `bows100_A_fpr_all7_rand42` (FPR). W nawiasach kwadratowych 95% CI średniej.

| Metryka | Profil A (1024 bity) | Profil B (4096 bitów) |
|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 40,28 ± 0,26 [40,23; 40,33]; 39,24–40,71 | 34,36 ± 0,24 [34,31; 34,41]; 33,31–34,64 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9692 ± 0,0167 [0,9659; 0,9725] | 0,8902 ± 0,0578 [0,8787; 0,9017] |
| **BER bez ataku** (średnia) | 0,0000 (maks. 0,0000) | 0,0000 (maks. 0,0000) |
| **Obrazy spełniające progi bez ataku** | 87/100 | 0/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,217 [0,216; 0,219] | 0,209 [0,208; 0,211] |
| **Najmniejszy BER (3 ataki)** | JPEG 75 – 0,000; szum σ = 5 – 0,000; sól i pieprz 1% – 0,060 | JPEG 75 – 0,000; szum σ = 5 – 0,000; sól i pieprz 1% – 0,056 |
| **Największy BER (3 ataki)** | obrót 5° – 0,520; skala 0,5 – 0,455; mediana 3 – 0,389 | obrót 5° – 0,504; skala 0,5 – 0,439; mediana 3 – 0,369 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,488 / 0,000 | 0,469 / 0,000 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,500 | — |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 6,1 / 2,7 | 23,1 / 4,2 |

**Przebieg parametru ataku (Profil A, średni BER, sesja `bows100_A_attack-sweep_robust4_logo`):**

| Atak | Wartości parametru → BER |
|---|---|
| JPEG (jakość) | 90 → 0,000; 70 → 0,000; 50 → 0,001; 30 → 0,194; 10 → 0,466 |
| Szum gaussowski ($\sigma$) | 2 → 0,000; 8 → 0,000; 14 → 0,000; 20 → 0,015 |
| Skalowanie (współczynnik) | 0,85 → 0,139; 0,65 → 0,324; 0,45 → 0,470; 0,25 → 0,533 |
| Obrót (stopnie) | 1 → 0,506; 5 → 0,520; 9 → 0,527; 13 → 0,529 |

**Przebieg siły osadzania (Profil A, sesja `bows100_A_plugin-sweep_stdm-svd-dwtdct_logo`):**

| $\Delta$ | PSNR [dB] | SSIM | Obrazy spełniające progi bez ataku | JPEG 75 | szum $\sigma = 5$ | rozmycie 3 |
|---|---|---|---|---|---|---|
| 72 | 45,59 | 0,989 | 100/100 | 0,000 | 0,000 | 0,300 |
| 102 | 42,54 | 0,980 | 100/100 | 0,000 | 0,000 | 0,272 |
| **132** | **40,28** | **0,969** | **87/100** | **0,000** | **0,000** | **0,253** |
| 162 | 38,48 | 0,958 | 56/100 | 0,000 | 0,000 | 0,240 |
| 192 | 36,98 | 0,946 | 0/100 | 0,000 | 0,000 | 0,233 |

### 5.2. Ocena i wnioski

* **Niedostrzegalność (jakość wizualna):** PSNR jest praktycznie stały (39,24–40,71 dB na 100 obrazach), a SSIM wynosi średnio 0,969. Ceną braku adaptacji do treści jest 13 obrazów gładkich z SSIM < 0,95, które jako jedyne nie spełniają progów bez ataku.
* **Odporność na ataki sygnałowe, geometryczne i DL:** kompresja JPEG i szum nie zmieniają odczytu w szerokim zakresie parametrów, a BER po szumie zgadza się z modelem $2Q(33/\sigma_Y)$. Słabym punktem są filtry dolnoprzepustowe, ataki geometryczne i regeneracja neuronowa. Liczba zaliczonych obrazów po JPEG 75, szumie, szumie sól i pieprz oraz wycięciu (87) jest równa liczbie obrazów spełniających progi jakości bez ataku, więc ogranicza ją jakość, a nie odczyt.
* **Porównanie z DCT-RDH i DWT-SVD:** w tej samej dziedzinie metoda RDH traci odczyt po szumie sól i pieprz (BER 0,408 wobec 0,060) i ma większy BER po szumie gaussowskim (0,057 wobec 0,000). Kwantyzacja rozproszonego rzutu daje też lepszy wynik po JPEG 75 niż kwantyzacja pojedynczej wartości osobliwej w DWT-SVD (0,000 wobec 0,121).
* **Przydatność praktyczna i rola w porównaniu:** najlepsza metoda ślepa zestawu (średni BER po 8 atakach klasycznych 0,217). Ustępuje tylko nieślepej DWT-DCT (0,156), która korzysta z oryginalnego nośnika.
* **Werdykt:** metoda odporna na kompresję i szum, o przewidywalnej jakości; dla samych JPEG 75 i szumu $\sigma = 5$ wystarcza już $\Delta = 72$ przy 45,59 dB. Nie nadaje się do zastosowań, w których obraz jest filtrowany, skalowany lub obracany bez resynchronizacji.

---

## 6. Odwołania wewnętrzne repozytorium

Wybór metody, odbiór wtyczki, przegląd kodu i kalibracja: `logs/dev_journal.md`, wpisy z 2026-11-26 (etapy oznaczone wówczas 12.1–12.3, obecnie cel 13); zestawienie z pozostałymi metodami: `docs/dokumentacja.md` §4.7 i §8; granice odporności na `dl_adv`: wpisy 2026-11-26 i 2026-11-28 (D4).
