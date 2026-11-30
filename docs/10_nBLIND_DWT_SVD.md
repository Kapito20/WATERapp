# Algorytm nBLIND-DWT-SVD (Jane-Elbasi-Ilk-DWT-SVD-2014, wariant z referencją nośnika)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `workspace/plugins/nblind_dwt_svd_plugin.py` (klucz: `nblind_dwt_svd`, wtyczka użytkownika) |
| **Źródło naukowe** | O. Jane, E. Elbaşı, H. G. İlk, *„Hybrid Non-Blind Watermarking Based on DWT and SVD”*, Journal of Applied Research and Technology 12(4) (2014), s. 750–761, DOI: 10.1016/S1665-6423(14)70091-4 |
| **Domena** | Hybrydowa (`DWT-SVD`) — podpasmo `LL` 1. poziomu DWT Haara i **pełne SVD** $256\times 256$ kanału $Y$ |
| **Typ ekstrakcji** | Nieślepa (`Non-Blind`, `is_blind = False`) — wymaga wyłącznie oryginału `reference_image`; bez danych z ładunku |
| **Obsługiwane profile** | Profil A (1024 bity → logo $32\times 32$), Profil B (4096 bitów → logo $64\times 64$) |
| **Pojemność domyślna** | 4096 bitów (obraz znaku $256\times 256$) |
| **Parametry domyślne** | `alpha = 7.0` ($\alpha$), `threshold = 0.5` ($TH$) |
| **Wynik bramki `test_plugin.py`** | `PRZYJĘTO` (kod 0): PSNR 40,82 dB, SSIM 0,9562, BER 0 w Profilu A; 40,96 dB, 0,9574 i 0,0002 w Profilu B |

> **Rola wtyczki:** najbliższy artykułowi wariant DWT-SVD, który działa w potoku silnika. Nie jest to implementacja 1:1: pomija drugie SVD artykułu, bo wymaga ono danych z ładunku (§4.1). Wtyczka bazowa DWT-SVD to osobny, autorski wariant ślepy (§4.2).

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Jane, Elbaşı i İlk (2014) łączą jednopoziomową DWT z rozkładem SVD podpasma $LL$. Znak $W \in \{0, 1\}^{256\times 256}$ dodaje się ze skalą $\alpha$ do diagonalnej macierzy wartości osobliwych, a sumę rozkłada się ponownie (drugie SVD). Do obrazu trafiają tylko nowe wartości osobliwe, a kluczem odczytu są macierze drugiego rozkładu.

### Schemat z artykułu (rozdz. 4–5)

1. **DWT:** podział obrazu na $LL, LH, HL, HH$ (artykuł nie podaje falki; wtyczka używa Haara).
2. **Pierwsze SVD:** $LL = U_{LL}\,S_{LL}\,V_{LL}^T$.
3. **Znak:** $S_D = S_{LL} + \alpha W$.
4. **Drugie SVD:** $S_D = U_{SSL}\,S_{SSL}\,V_{SSL}^T$.
5. **Rekonstrukcja:** $LL' = U_{LL}\,S_{SSL}\,V_{LL}^T$, a następnie odwrotna DWT (krok 6).
6. **Ekstrakcja:** $S_w$ z SVD odebranego $LL^*$, $S^* = U_{SSL}\,S_w\,V_{SSL}^T$, $W^* = (S^* - S_{LL})/\alpha$ i próg $TH = 0{,}5$.

### Schemat wtyczki

Wtyczka zachowuje kroki 1–3 i 6 oraz próg, a kroki 4–5 zastępuje rekonstrukcją z pełnej macierzy:

$$LL' = U_{LL}\,(S_{LL} + \alpha W)\,V_{LL}^T = LL + \alpha\,U_{LL} W V_{LL}^T$$

Ekstrakcja rzutuje odebrane podpasmo na bazę oryginału, odtworzoną z `reference_image`:

$$W^* = \frac{U_{LL}^T\,LL^*\,V_{LL} - S_{LL}}{\alpha}, \qquad \hat{w}_{ij} = [\,W^*_{ij} \ge TH\,]$$

Macierze $U_{LL}, V_{LL}$ są ortogonalne, więc $\lVert LL' - LL \rVert_F^2 = \alpha^2 \lVert W \rVert_F^2$. Zniekształcenie zależy od liczby jedynek znaku, a nie od profilu ani treści obrazu (poza obcinaniem do $[0, 255]$).

---

## 2. Wady i zalety

### Zalety
* **Brak danych z ładunku:** odczyt korzysta wyłącznie z oryginału i parametrów, więc wtyczka jest bezstanowa, przechodzi plan FPR i nie ma luki niejednoznaczności artykułu.
* **Redundancja:** bit zajmuje 64 (Profil A) albo 16 (Profil B) elementów macierzy znaku i rozstrzyga go głos większości.
* **Odporność na kompresję i szum:** BER 0,005 po JPEG 75 i 0,002 po szumie $\sigma = 5$ (100 obrazów, Profil A).
* **PSNR niezależny od profilu:** ten sam $\alpha$ służy obu profilom.

### Wady
* **Wymaga oryginału:** ekstrakcja i każda weryfikacja potrzebują `reference_image`.
* **Zależność od synchronizacji:** baza $U_{LL}, V_{LL}$ jest związana z położeniem pikseli, więc obrót niszczy odczyt.
* **Niski SSIM:** zmiana $\alpha\,U W V^T$ obejmuje cały obraz, także obszary gładkie; przy $\alpha = 8$ SSIM na `src/example.png` spada do 0,946.
* **Nie chroni przed sporem o oryginał:** weryfikacja ufa przedstawionemu `reference_image`.
* **Bez klucza tajnego:** kto ma oryginał, może odczytać albo usunąć znak.

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Zmniejszony i rozmyty obraz ($LL$) rozkładamy na dwa układy kierunków ($U$ i $V$) oraz tabelę wag ($S$), w której liczby stoją tylko na przekątnej. Do tej tabeli dodajemy obrazek logo pomnożony przez $\alpha$ i składamy obraz z powrotem. Przy odczycie bierzemy oryginał, odtwarzamy z niego te same kierunki, patrzymy „przez nie” na badany obraz i odejmujemy oryginalną tabelę wag. Zostaje logo. Każdy bit jest zapisany w wielu komórkach, więc decyduje głosowanie.

### 3.1. Znakowanie (osadzanie — `embed`)

```text
ALGORYTM ZNAKOWANIE_NBLIND_DWT_SVD(obraz_Y[512x512], bity[0..N-1], alpha=7.0)
WEJŚCIE:  obraz_Y, wektor bitów bity ∈ {0, 1}, skala alpha
WYJŚCIE:  obraz_znakowany[512x512]

ETAP 1: DWT Haar i obraz znaku
  1. (LL, (LH, HL, HH)) ← DWT_2D(obraz_Y, falka="haar", poziom=1, tryb="periodization")
  2. bok ← 32 JEŻELI N <= 1024 INACZEJ 64
  3. W[256x256] ← siatka bitów (bok x bok) powiększona przez powielenie elementów

ETAP 2: SVD podpasma LL i dodanie znaku
  4. (U, S, Vt) ← SVD(LL) z jednoznacznym znakiem wektorów osobliwych
  5. LL_nowe ← U * (diag(S) + alpha * W) * Vt

ETAP 3: Odwrotna DWT
  6. obraz_wynik ← IDWT_2D((LL_nowe, (LH, HL, HH)), falka="haar", tryb="periodization")
  7. ZWRÓĆ przytnij_i_zaokrąglij_uint8(obraz_wynik, 0, 255)
```

### 3.2. Ekstrakcja (odczyt — `extract`)

```text
ALGORYTM EKSTRAKCJA_NBLIND_DWT_SVD(obraz_badany[512x512], obraz_oryg[512x512], expected_length, alpha=7.0, TH=0.5)
WEJŚCIE:  obraz_badany, obraz_oryg (reference_image), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

  1. JEŻELI obraz_oryg == BRAK: ZGŁOŚ ValueError
  2. M ← min(expected_length, 4096); bok ← 32 JEŻELI M <= 1024 INACZEJ 64
  3. LL_rec ← podpasmo LL z DWT_2D(obraz_badany); LL_ref ← podpasmo LL z DWT_2D(obraz_oryg)
  4. (U, S, Vt) ← SVD(LL_ref) z tą samą normalizacją znaku
  5. W_odczyt ← (U^T * LL_rec * Vt^T - diag(S)) / alpha
  6. głosy ← (W_odczyt >= TH)
  7. DLA KAŻDEGO bitu: odczytane ← 1 JEŻELI co najmniej połowa elementów jego komórki głosuje na 1 INACZEJ 0
  8. Bity powyżej pojemności ← 0
  9. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

### 4.1. Różnice między wariantem wtyczki a wersją najbliższą oryginałowi (kroki 1:1)

| Element | Wersja najbliższa oryginałowi (1:1) | Wariant wtyczki |
|---|---|---|
| **Krok 4: drugie SVD** | $S_{LL} + \alpha W = U_{SSL} S_{SSL} V_{SSL}^T$ | brak |
| **Krok 5: rekonstrukcja $LL$** | $U_{LL} S_{SSL} V_{LL}^T$ (zmienione tylko wartości osobliwe) | $U_{LL}(S_{LL} + \alpha W)V_{LL}^T$ (macierz pełna) |
| **Ekstrakcja, kroki 2–3** | $S_w$ z SVD $LL^*$, potem $U_{SSL} S_w V_{SSL}^T$ | rzut $U_{LL}^T LL^* V_{LL}$ |
| **Dane do odczytu** | $U_{SSL}, V_{SSL}, S_{LL}$, zależne od ładunku (kontrakt zakazuje) | tylko `reference_image` |
| **Miejsce informacji o znaku** | głównie klucze | obraz |
| **Znak** | logo $256\times 256$, $\alpha$ = 20–23 | ładunek $32\times 32$ / $64\times 64$ powiększony do $256\times 256$, $\alpha = 7{,}0$, głosowanie |
| **PSNR**, 100 obrazów | 59,92 dB ($\alpha = 7$); 44,87 dB ($\alpha = 20$) | 40,43 dB ($\alpha = 7$) |
| **BER bez ataku / po 8 atakach klasycznych** | 0,0000 / 0,0016 ($\alpha = 7$); 0,0000 / 0,0002 ($\alpha = 20$) | 0,0002 / 0,149 |
| **Znak „odczytany” z obrazu, w którym go nie osadzono** (BER ≤ 0,15) | **100/100** ($\alpha = 7$), 99/100 ($\alpha = 20$) | 0/100 (plan FPR) |
| **Jw., klucze i inny obraz BOWS2** | 73/100; 76/100 | nie dotyczy (brak kluczy) |
| **Klucze obcego znaku, obraz oznaczony prawdziwym znakiem** | **100/100** odczytuje obcy znak | nie dotyczy (brak kluczy) |

Pomiar wersji 1:1: poza silnikiem, w pamięci, z ręcznie przekazanymi kluczami; 100 obrazów BOWS2, Profil A, logo `verified_badge_32.png` powiększone do $256\times 256$, te same ataki. Wiersze FPR mierzono inaczej: dla wersji 1:1 logo, oryginał i własne klucze, a dla wtyczki ładunek `random` i sąsiedni nośnik jako `reference_image`.

BER 0,0016 wersji 1:1 nie oznacza odporności. Ten sam znak odczytuje się z nieoznaczonego obrazu, czyli odczyt pochodzi z kluczy. Dlatego wersja 1:1 nie wchodzi do porównań ani do wtyczek aplikacji.

### 4.2. Różnice względem wtyczki bazowej DWT-SVD (wariant projektowy)

| Element | nBLIND-DWT-SVD (najbliższy artykułowi Jane i in.) | DWT-SVD (wariant projektowy) |
|---|---|---|
| **Podpasmo** | `LL` | `LH` i `HL` |
| **SVD** | jeden rozkład $256\times 256$ | 8192 bloki $4\times 4$ |
| **Reguła osadzania** | $U(S + \alpha W)V^T$ z obrazem znaku | QIM największej wartości osobliwej bloku, krok $\Delta$ |
| **Ekstrakcja** | nieślepa, z oryginałem, próg $TH$ i głosowanie | ślepa, parzystość węzła kraty |
| **Pojemność / redundancja** | 4096 bitów / 64 (A) lub 16 (B) | 8192 bity / 1 |
| **Siła domyślna** | $\alpha = 7{,}0$ | $\Delta = 52$ |
| **PSNR a ładunek** | zależy od udziału jedynek | spada z liczbą bitów (Profil B o ok. 6 dB) |
| **Obcinanie do $[0, 255]$** | bez kompensacji | kompensacja bloków $8\times 8$ pikseli |
| **Klucz** | brak | `seed` (permutacja bloków) |
| **Wspólne z artykułem Jane i in.** | DWT, SVD $LL$, $S + \alpha W$, próg 0,5 | tylko DWT i SVD |

### 4.3. Kalibracja i decyzje numeryczne

1. **`alpha = 7.0`:** na `src/example.png` (Profil A) $\alpha = 6 / 7 / 7{,}5 / 8$ daje 42,13 / **40,82** / 40,23 / 39,68 dB i SSIM 0,966 / **0,956** / 0,951 / 0,946. Wybrano 7,0: okno 40 ± 1 dB z zapasem do progu SSIM 0,95. Wartości 20–23 z artykułu dotyczą schematu z drugim SVD i tutaj dałyby ok. 30–31 dB (logo z 48% jedynek).
2. **Normalizacja znaku wektorów osobliwych:** para $(u_i, v_i)$ jest wyznaczona z dokładnością do wspólnego znaku. Element $(i, j)$ znaku zmienia znak razem z $u_i$ lub $v_j$, więc bez normalizacji inna biblioteka LAPACK mogłaby odwrócić część bitów.
3. **Głosowanie większościowe na elementach po progu:** zachowuje próg $TH$ z artykułu i pozwala użyć ładunku 1024 lub 4096 bitów zamiast logo $256\times 256$.
4. **Brak kompensacji obcinania:** artykuł jej nie przewiduje; redundancja wystarcza (BER bez ataku 0 w Profilu A i 0,0002 w Profilu B na `src/example.png`).

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2)

Źródło: sesje `proj_b_bows100_A_compare_dwtdct-dwtsvd-nblind_logo`, `proj_b_bows100_B_compare_dwtdct-dwtsvd-nblind_logo` i `proj_b_bows100_A_fpr_dwtdct-dwtsvd-nblind_rand42`. W nawiasach kwadratowych 95% CI średniej.

| Metryka | Profil A (1024 bity) | Profil B (4096 bitów) |
|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 40,43 ± 0,18 [40,39; 40,46]; 39,92–41,00 | 40,56 ± 0,18 [40,52; 40,59]; 40,04–41,13 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9685 ± 0,0165 [0,9652; 0,9718] | 0,9694 ± 0,0161 [0,9662; 0,9725] |
| **BER bez ataku** (średnia) | 0,0002 (maks. 0,0186) | 0,0004 (maks. 0,0225) |
| **Obrazy spełniające progi bez ataku** | 85/100 | 88/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,149 [0,145; 0,153] | 0,192 [0,186; 0,197] |
| **Najmniejszy BER (3 ataki)** | szum σ = 5 – 0,002; JPEG 75 – 0,005; wycięcie 10% – 0,062 | szum σ = 5 – 0,003; JPEG 75 – 0,016; wycięcie 10% – 0,139 |
| **Największy BER (3 ataki)** | obrót 5° – 0,464; mediana 3 – 0,234; skala 0,5 – 0,184 | obrót 5° – 0,482; mediana 3 – 0,264; sól i pieprz 1% – 0,234 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,370 / 0,000 | 0,400 / 0,001 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,499 | — |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 25,4 / 24,5 | 24,2 / 24,2 |

### 5.2. Ocena i wnioski

* **Niedostrzegalność:** PSNR jest prawie stały (40,43 ± 0,18 dB), bo zniekształcenie zależy tylko od liczby jedynek ładunku. Progi bez ataku spełnia 85 obrazów w Profilu A; 15 ma SSIM < 0,95 (zmiana obejmuje też obszary gładkie), a jeden BER > 0,01.
* **Odporność wobec DWT-DCT:** średni BER klasyczny w Profilu A wynosi 0,149 wobec 0,156, ale różnica jest mała i niejednoznaczna (średnia różnica sparowana −0,007, 95% CI [−0,013; −0,0005], niższy BER tylko na 49 ze 100 obrazów, test Wilcoxona p = 0,16), a PSNR niższy o ok. 3 dB. W Profilu B DWT-DCT jest lepsza (0,176 wobec 0,192; p < 0,001). Po `dl_regen` DWT-DCT też jest lepsza (0,186 wobec 0,370).
* **Odporność wobec wariantu projektowego DWT-SVD:** w obu profilach niższy BER klasyczny (0,149 wobec 0,325 w A, 0,192 wobec 0,322 w B), przede wszystkim po JPEG, rozmyciu, medianie i skalowaniu. Porównanie nie jest jednak symetryczne: nBLIND korzysta z oryginału, a DWT-SVD odczytuje znak ślepo.
* **Wady:** obrót niszczy odczyt (0,464), a regeneracja neuronowa silnie go osłabia (0,370).
* **Werdykt:** nieślepa hybryda porównywalna z DWT-DCT w Profilu A i słabsza w B. Służy jako literaturowy punkt odniesienia dla DWT-SVD.

---

## 6. Odwołania wewnętrzne repozytorium

Zakaz danych pomocniczych z ładunku: `agents/project_rules/plugin.md` §1.4 i §4.5; weryfikacja zgodności z artykułem, kalibracja i pomiary: wpisy `logs/dev_journal.md` z 2026-11-30; uzasadnienie trzech wersji DWT-SVD: `docs/Opracowanie_autorskiego_algorytmu.md` §3.4.
