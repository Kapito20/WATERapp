# Algorytm DWT-Haar-SVD (LaiTsai-DWT-SVD-2010, wierna implementacja 1:1)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `workspace/plugins/dwthaar_svd_plugin.py` (klucz: `dwthaar_svd`, wtyczka użytkownika) |
| **Źródło naukowe** | C.-C. Lai, C.-C. Tsai, *„Digital Image Watermarking Using Discrete Wavelet Transform and Singular Value Decomposition”*, IEEE Trans. Instrumentation and Measurement 59(11) (2010), s. 3060–3063, DOI: 10.1109/TIM.2010.2066770 |
| **Domena** | Hybrydowa (`DWT-SVD`) — 1. poziom DWT Haara + **pełne SVD** podpasm `LH` i `HL` ($256\times 256$) kanału $Y$ |
| **Typ ekstrakcji** | Nieślepa z kluczami zależnymi od ładunku (`Non-Blind`, `is_blind = False`) — wymaga oryginału `reference_image` (dla $S^k$) **oraz** macierzy $U_W^k, V_W^k$ z równania (2) osadzania |
| **Obsługiwane profile** | Profil A (1024 bity → logo $32\times 32$), Profil B (4096 bitów → logo $64\times 64$) |
| **Pojemność domyślna** | 4096 bitów (obraz znaku $256\times 256$ dzielony na $W = W^1 + W^2$) |
| **Parametry domyślne** | `alpha = 0.05` (środek przedziału 0,01–0,09 z Tabel I–II artykułu) |
| **Wynik bramki `test_plugin.py`** | `ODRZUCONO` (kod 1, grupa „Kontrakt”) — oryginalny schemat wymaga danych pomocniczych z ładunku |

> **Rola wtyczki:** jest to celowo wierna implementacja artykułu. Pokazuje, dlaczego wtyczka bazowa DWT-SVD używa ślepego wariantu QIM zamiast schematu z publikacji. W potoku silnika etap `embed` działa, a etap `extract` zawsze zgłasza `ValueError`, bo silnik tworzy nową instancję bez kluczy; wtyczka nie wchodzi więc do porównań.

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

Publikacja C.-C. Laia i C.-C. Tsaia (2010) to jeden z najczęściej cytowanych schematów hybrydowego znakowania **DWT-SVD**. Autorzy postanowili uniknąć bezpośredniego osadzania znaku w macierzy wartości osobliwych całego obrazu (podatnego na artefakty wizualne), przenosząc operację SVD do **podpasm średnich częstotliwości pierwszego poziomu transformaty falkowej Haara** — poziomych szczegółów $LH$ oraz pionowych szczegółów $HL$. Podpasmo aproksymacji $LL$ (najwrażliwsze wizualnie) oraz szczegóły diagonalne $HH$ (najszybciej niszczone przez kompresję) pozostają nietknięte.

### Wykorzystane przekształcenia i równania (1:1 z §II-C artykułu)

1. **Jednopoziomowa 2D DWT (falka Haara):**
   Obraz nośny $A$ ($512\times 512$, kanał $Y$) rozkładany jest na cztery podpasma $256\times 256$: $(LL, LH, HL, HH)$. W `PyWavelets` odpowiadają im kolejno `cA`, `cH` ($LH$), `cV` ($HL$) i `cD` ($HH$).
2. **Pełny rozkład SVD podpasm $LH$ i $HL$ (równ. 1):**
   Dla $k \in \{1, 2\}$ (gdzie $A^1 = LH$, $A^2 = HL$) wykonuje się pełny rozkład SVD całej macierzy $256\times 256$:
   $$A^k = U^k \cdot S^k \cdot V^{kT}$$
   gdzie $U^k, V^k$ są macierzami ortogonalnymi, a $S^k = \operatorname{diag}(\sigma_1^k, \dots, \sigma_{256}^k)$ jest diagonalną macierzą wartości osobliwych.
3. **Podział obrazu znaku wodnego na dwie rozłączne połowy (Krok 3):**
   Macierz znaku wodnego $W$ ($256\times 256$, piksele $\{0, 255\}$) rozbija się addytywnie na dwie macierze tego samego wymiaru:
   $$W = W^1 + W^2$$
   gdzie $W^1$ zawiera górną połowę logo (wiersze $0 \dots 127$, dół wyzerowany), a $W^2$ dolną połowę logo (wiersze $128 \dots 255$, góra wyzerowana).
4. **Modyfikacja wartości osobliwych i powtórne SVD (równ. 2):**
   Do macierzy diagonalnej $S^k$ dodaje się przeskalowaną połowę znaku $\alpha \cdot W^k$ (macierz przestaje być diagonalna!), po czym wykonuje się drugie SVD:
   $$S^k + \alpha \cdot W^k = U_W^k \cdot S_W^k \cdot V_W^{kT}$$
   Wartości osobliwe $S_W^k$ trafiają do obrazu, natomiast **macierze ortogonalne $(U_W^k, V_W^{kT})$ muszą zostać zapamiętane jako klucz do ekstrakcji**.
5. **Rekonstrukcja zmodyfikowanych podpasm i odwrotna DWT (równ. 3 i Krok 6):**
   $$A^{*k} = U^k \cdot S_W^k \cdot V^{kT}, \qquad k \in \{1, 2\}$$
   Następnie wykonuje się odwrotną DWT Haara dla krotki $(LL, (A^{*1}, A^{*2}, HH))$ i rzutuje piksele na `uint8`.
6. **Ekstrakcja 1:1 (równ. 4–5):**
   Z odebranego obrazu $A^*_W$ (po potencjalnym ataku) oblicza się DWT Haara i SVD jego podpasm $LH, HL$:
   $$A_W^{*k} = U^{*k} \cdot S_W^{*k} \cdot V^{*kT}$$
   Następnie przy użyciu **zapamiętanych z osadzania macierzy $U_W^k, V_W^{kT}$** odtwarza się macierze pośrednie $D^{*k}$, a korzystając ze znanych z **oryginalnego nośnika** wartości $S^k$, wylicza obie połowy znaku:
   $$D^{*k} = U_W^k \cdot S_W^{*k} \cdot V_W^{kT}, \qquad W^{*k} = \frac{D^{*k} - S^k}{\alpha}, \qquad W^* = W^{*1} + W^{*2}$$

---

## 2. Wady i zalety

### Zalety (w ujęciu oryginalnej publikacji)
* **Wysoka jakość obrazu:** na 100 obrazach BOWS2 przy $\alpha = 0{,}05$ średni PSNR wynosi 40,15 dB, a SSIM 0,988; na `src/example.png` odpowiednio 42,02 dB i 0,9910.
* **Prawie bezbłędny odczyt bez ataku, gdy dostępne są klucze i oryginał:** BER = 0 na 99 ze 100 obrazów (maksimum 0,0156).
* **Prosta algebra liniowa:** 4 rozkłady SVD macierzy $256\times 256$ przy osadzaniu i 4 przy ekstrakcji (ok. 90 ms na operację, CPU).
* **Nietknięte podpasma $LL$ i $HH$:** brak ingerencji w aproksymację chroni globalną jasność obrazu.

### Wady (luki bezpieczeństwa i metodologii, opisane także w literaturze)
* **Atak niejednoznaczności (*ambiguity attack*, Zhang i Li 2005):** w równaniu (2) informacja o kształcie znaku $W^k$ trafia niemal w całości do macierzy ortogonalnych $U_W^k, V_W^k$, a nie do wartości osobliwych $S_W^k$ zapisanych w obrazie. Klucze wyliczone dla dowolnego innego znaku pozwalają „wyodrębnić” ten znak z obrazu oznaczonego czymś innym, a często także z obrazu nieoznaczonego (pomiary w §4.3).
* **Iluzja odporności przy małym $\alpha$:** pięciokrotne osłabienie znaku ($0{,}05 \to 0{,}01$) zmniejsza BER po obrocie o 5° z 0,210 do 0,016, a po rozmyciu z 0,410 do 0,141. Nie jest to odporność, lecz skutek tego, że odczyt pochodzi z kluczy (§4.2).
* **Dane pomocnicze zależne od ładunku:** do ekstrakcji trzeba przechować oprócz oryginału cztery macierze $256\times 256$ (ok. 2 MB na obraz).
* **Niezdatność do testu FPR:** ekstraktor nie działa bez wcześniejszego osadzenia konkretnego znaku, więc nie można zbadać fałszywych alarmów na obrazach nieoznaczonych.

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Wyobraź sobie, że zdjęcie po rozłożeniu falką Haara ma dwie „szuflady” ze szczegółami: poziomymi ($LH$) i pionowymi ($HL$). Każdą szufladę rozkładamy matematycznym kluczem SVD na trzy elementy: układ kierunków $U$, tabelę „wag” (wartości osobliwych $S$ na przekątnej) oraz drugi układ kierunków $V^T$. Teraz przecinamy obrazek z naszym logo na pół: górę dodajemy (pomnożoną przez małe $\alpha = 0{,}05$) do tabeli wag $S$ z pierwszej szuflady, a dół do tabeli $S$ z drugiej szuflady. Ponieważ po dodaniu logo tabela nie ma już samych zer poza przekątną, rozkładamy ją jeszcze raz przez SVD — dostajemy nowe wagi $S_W$ oraz dwa „stemple kierunków” $U_W, V_W$. Nowe wagi $S_W$ wkładamy z powrotem do zdjęcia, a stemple $U_W, V_W$ chowamy do sejfu. Przy odczycie wyciągamy wagi ze zdjęcia, przykładamy do nich **stemple $U_W, V_W$ z sejfu**, odejmujemy oryginalne wagi $S$ i dzielimy przez $\alpha$. Haczyk? Te stemple $U_W, V_W$ z sejfu są tak „dopasowane” do kształtu naszego logo, że potrafią odbić to logo nawet na całkiem czystym zdjęciu, w którym nigdy go nie było!

### 3.1. Znakowanie 1:1 (osadzanie — `embed`)

* **Etap 1 — DWT Haara i przygotowanie połówek logo:**
  1. Rozłóż kanał $Y$ ($512\times 512$) na 1. poziom DWT Haara: `(LL, (LH, HL, HH))`.
  2. Zamień wektor bitów (Profil A: $32\times 32$, Profil B: $64\times 64$) na macierz $W$ ($256\times 256$) o wartościach `{0, 255}`.
  3. Podziel $W = W^1 + W^2$ (wiersze $0 \dots 127$ w $W^1$, wiersze $128 \dots 255$ w $W^2$).
* **Etap 2 — Podwójne SVD w podpasmach `LH` i `HL` (równ. 1–3):**
  1. Dla `LH` ($k = 1$) i `HL` ($k = 2$):
     * oblicz pełne SVD podpasma: $A^k = U^k \operatorname{diag}(S^k) V^{kT}$,
     * dodaj połowę znaku do macierzy diagonalnej: $M^k = \operatorname{diag}(S^k) + \alpha \cdot W^k$,
     * oblicz drugie pełne SVD: $M^k = U_W^k \operatorname{diag}(S_W^k) V_W^{kT}$,
     * **zapamiętaj parę kluczy $(U_W^k, V_W^{kT})$** dla ekstrakcji,
     * złóż zmodyfikowane podpasmo z oryginalnych baz nośnika i nowych wartości osobliwych: $A^{*k} = U^k \operatorname{diag}(S_W^k) V^{kT}$.
* **Etap 3 — Odwrotna DWT:**
  1. Złóż `(LL, (A*1, A*2, HH))` przez odwrotną DWT Haara, przytnij do `[0, 255]` i zaokrąglij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_LAI_TSAI_1_DO_1(obraz_Y[512x512], bity[0..N-1], alpha=0.05)
WEJŚCIE:  obraz_Y, wektor bitów bity ∈ {0, 1}, skala alpha
WYJŚCIE:  obraz_znakowany[512x512], klucze_ekstrakcji = ((U_W1, Vt_W1), (U_W2, Vt_W2))

ETAP 1: DWT Haar i podział znaku W = W^1 + W^2
  1. (LL, (LH, HL, HH)) ← DWT_2D(obraz_Y, falka="haar", poziom=1, tryb="periodization")
  2. bok ← 32 JEŻELI N <= 1024 INACZEJ 64
  3. W[256x256] ← powiększ siatkę bitów (bok x bok, wartości 0/255) do 256x256
  4. W1 ← macierz zer 256x256;  W1[0..127, :]   ← W[0..127, :]
  5. W2 ← macierz zer 256x256;  W2[128..255, :] ← W[128..255, :]

ETAP 2: Równania (1)–(3) dla LH (k=1) i HL (k=2)
  6. DLA (podpasmo, Wk) w [(LH, W1), (HL, W2)]:
       (Uk, Sk, Vtk)      ← SVD(podpasmo)                     // równ. (1)
       (U_Wk, S_Wk, Vt_Wk) ← SVD(diag(Sk) + alpha * Wk)       // równ. (2)
       zapamiętaj klucz (U_Wk, Vt_Wk)                         // zależny od ładunku!
       podpasmo_nowe      ← Uk * diag(S_Wk) * Vtk             // równ. (3)

ETAP 3: Odwrotna DWT Haar
  7. obraz_wynik ← IDWT_2D((LL, (LH_nowe, HL_nowe, HH)), falka="haar", tryb="periodization")
  8. ZWRÓĆ przytnij_i_zaokrąglij_uint8(obraz_wynik, 0, 255)   // + zapisane klucze U_W, Vt_W
```

### 3.2. Ekstrakcja 1:1 (odczyt — `extract`)

* **Etap 1 — Weryfikacja zależności (oryginał + klucze $U_W, V_W$):**
  1. Wymagaj oryginalnego nośnika `reference_image` (do odtworzenia $S^k$).
  2. Wymagaj zapamiętanych kluczy $((U_W^1, V_W^{1T}), (U_W^2, V_W^{2T}))$ z równania (2). Jeśli wtyczka jest świeżą, bezstanową instancją bez kluczy — **zgłoś `ValueError`** (bramka `test_plugin.py` wykrywa w ten sposób naruszenie bezstanowości).
* **Etap 2 — Dekompozycja i równania (4)–(5):**
  1. Rozłóż DWT Haara zarówno oryginał $A$, jak i odebrany obraz $A^*_W$.
  2. Dla $LH$ i $HL$ wyznacz wartości osobliwe oryginału $S^k$ oraz obrazu odebranego $S_W^{*k}$ (równ. 4).
  3. Zrekonstruuj macierze pośrednie $D^{*k} = U_W^k \operatorname{diag}(S_W^{*k}) V_W^{kT}$ oraz połowy znaku $W^{*k} = (D^{*k} - \operatorname{diag}(S^k)) / \alpha$ (równ. 5).
* **Etap 3 — Złożenie znaku i progowanie bitów:**
  1. Zsumuj $W^* = W^{*1} + W^{*2}$ ($256\times 256$).
  2. Zmniejsz $W^*$ uśrednianiem (`INTER_AREA`) do siatki $32\times 32$ lub $64\times 64$ i proguj przy `127.5`.

```text
ALGORYTM EKSTRAKCJA_LAI_TSAI_1_DO_1(obraz_badany[512x512], obraz_oryg[512x512], klucze_U_Vt, expected_length, alpha=0.05)
WEJŚCIE:  obraz_badany, obraz_oryg (reference_image), klucze ((U_W1, Vt_W1), (U_W2, Vt_W2)), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Kontrola wymagań
  1. JEŻELI obraz_oryg == BRAK:   ZGŁOŚ ValueError (brak S^k oryginału)
  2. JEŻELI klucze_U_Vt == BRAK:  ZGŁOŚ ValueError (brak kluczy U_W, V_W z równ. 2 — naruszenie bezstanowości)
  3. M ← min(expected_length, 4096)

ETAP 2: Równania (4)–(5) dla LH i HL
  4. (_, (LH_ref, HL_ref, _)) ← DWT_2D(obraz_oryg,   falka="haar", poziom=1)
  5. (_, (LH_rec, HL_rec, _)) ← DWT_2D(obraz_badany, falka="haar", poziom=1)
  6. DLA (ref_p, rec_p, U_Wk, Vt_Wk) w [(LH_ref, LH_rec, U_W1, Vt_W1), (HL_ref, HL_rec, U_W2, Vt_W2)]:
       (_, S_ref, _) ← SVD(ref_p)
       (_, S_rec, _) ← SVD(rec_p)                                // równ. (4)
       D_gwiazdka    ← U_Wk * diag(S_rec) * Vt_Wk                // krok 3 ekstrakcji
       Wk_odzysk     ← (D_gwiazdka - diag(S_ref)) / alpha        // równ. (5)

ETAP 3: Złożenie W* = W*1 + W*2 i dekodowanie bitów
  7. W_odzysk[256x256] ← W1_odzysk + W2_odzysk
  8. bok ← 32 JEŻELI M <= 1024 INACZEJ 64
  9. siatka[bok x bok] ← przeskaluj W_odzysk do (bok, bok) metodą uśredniania (INTER_AREA)
 10. odczytane[0 .. M-1] ← (spłaszcz(siatka)[0 .. M-1] >= 127.5) jako {0, 1}
 11. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe i zgodność z kontraktem

1. **Wierność 1:1:** równania (1)–(5) artykułu zaimplementowano bez zmian. Dostosowania dotyczą wyłącznie interfejsu: nośnik $512\times 512$ (podpasma $256\times 256$ zamiast $128\times 128$), kanał $Y$ zamiast obrazu szarego oraz wektor bitów powiększany do binarnego obrazu znaku $256\times 256$.
2. **Jawny błąd zamiast obejścia:** `extract()` bez kluczy zgłasza `ValueError`. Klucze można przekazać wyłącznie poza silnikiem metodami `get_extraction_keys()` i `set_extraction_keys()`. Odrzucono przechowywanie kluczy we wtyczce między etapami, bo ukryłoby to naruszenie kontraktu.
3. **Domyślne $\alpha = 0{,}05$:** środek zakresu z artykułu, bez kalibracji do okna 40 ± 1 dB.

### 4.1. Wynik bramki `test_plugin.py`

| Grupa kontroli | Wynik | Szczegóły |
|---|---|---|
| Plik, skan statyczny, import i rejestr | `OK` | dozwolone importy (`cv2`, `numpy`, `pywt`), brak operacji na plikach, kompletny `PLUGIN_CONFIG` |
| Kontrakt, profile A i B | `OK` | PSNR 42,02 / 42,31 dB, SSIM 0,9910 / 0,9915, BER = 0, NCC = 1 |
| Kontrakt, ekstrakcja z obrazu nieoznaczonego (plan FPR) | **`FAIL`** | `ValueError`: wymagane macierze $U_W, V_W$ z równania (2), niedostępne w nowej bezstanowej instancji |
| Silnik | nieuruchomiona | etap `extract` zgłosiłby ten sam błąd |
| Ostrzeżenie | – | PSNR 42,02 dB poza zakresem kalibracji 39–41 dB |
| **Werdykt** | **`ODRZUCONO`** | kod wyjścia 1 |

Kontrola „Ekstrakcja bez stanu z `embed()`” w `test.py` przechodzi, ponieważ instancja użyta do odczytu wykonała wcześniej `embed()` w teście determinizmu. Naruszenie ujawnia dopiero odczyt instancją, która nic nie osadzała.

### 4.2. Pomiar z przekazanymi kluczami i paradoks parametru $\alpha$

Średni BER na 100 obrazach BOWS2 (Profil A, logo `verified_badge_32.png`, ataki z parametrami domyślnymi, klucze $U_W^k, V_W^k$ z osadzania przekazane do ekstrakcji poza silnikiem):

| $\alpha$ | PSNR [dB] | SSIM | bez ataku | JPEG 75 | szum $\sigma = 5$ | sól i pieprz 1% | rozmycie 3 | mediana 3 | obrót 5° | skala 0,5 | wycięcie 10% | średnia (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0,05 | 40,15 | 0,9877 | 0,0002 | 0,000 | 0,000 | 0,023 | 0,410 | 0,370 | 0,210 | 0,474 | 0,086 | 0,197 [0,192; 0,202] |
| 0,01 | 69,88* | 0,9999 | 0,0006 | 0,005 | 0,011 | 0,032 | 0,141 | 0,072 | 0,016 | 0,330 | 0,153 | 0,095 [0,086; 0,104] |

*\*Średnia z 99 obrazów: na jednym obrazie osadzanie nie zmieniło ani jednego piksela (PSNR nieskończony), a mimo to odczyt z kluczami dał BER = 0.*

Słabszy znak wydaje się odporniejszy na rozmycie, medianę, obrót i skalowanie. Przy małym $\alpha$ wartości osobliwe obrazu i oryginału prawie się nie różnią, więc $D^{*k} = U_W^k S_W^{*k} V_W^{kT}$ odtwarza kształt znaku z samych kluczy.

Na obrazach `src/example.png` i Lena (logo `src/logo.png`, Profil A) PSNR wynosi 42,02 i 38,67 dB dla $\alpha = 0{,}05$ oraz 71,25 i 59,67 dB dla $\alpha = 0{,}01$. Tabela II artykułu podaje dla Leny 51,14 dB przy $\alpha = 0{,}01$; wartości nie są porównywalne wprost, bo artykuł używa obrazu szarego $256\times 256$ i innego znaku.

### 4.3. Atak niejednoznaczności (Zhang i Li, 2005)

Dla każdego ze 100 obrazów wyliczono fałszywe klucze dwóch obcych znaków: odwróconego logo i losowego ciągu bitów (`seed = 999`). Następnie odczytano znak fałszywymi kluczami z obrazu nieoznaczonego i z obrazu oznaczonego prawdziwym logo. Podano średni BER względem **fałszywego** znaku oraz liczbę obrazów, na których odczyt spełnia próg detekcji BER ≤ 0,15:

| $\alpha$ | Fałszywy znak | Obraz nieoznaczony: BER, NCC | BER ≤ 0,15 | Obraz z prawdziwym logo: BER, NCC | BER ≤ 0,15 |
|---|---|---|---|---|---|
| 0,05 | odwrócone logo | 0,362, 0,407 | 2/100 | 0,0000, 1,000 | **100/100** |
| 0,05 | losowy | 0,098, 0,815 | **84/100** | 0,0004, 0,999 | **100/100** |
| 0,01 | odwrócone logo | 0,014, 0,977 | **96/100** | 0,0000, 1,000 | **100/100** |
| 0,01 | losowy | 0,004, 0,993 | **99/100** | 0,0001, 1,000 | **100/100** |

Z obrazu oznaczonego prawdziwym logo można na wszystkich 100 obrazach „odczytać” dokładne przeciwieństwo tego logo. Przy $\alpha = 0{,}01$ dowolny znak daje się „odczytać” także z obrazu, którego nikt nie oznaczył. Odczyt nie dowodzi więc obecności znaku.

---

## 5. Ocena

### 5.1. Wyniki liczbowe w zestawieniu z wtyczką bazową DWT-SVD (QIM)

Wyniki DWT-Haar-SVD pochodzą z pomiaru poza silnikiem (§4.2 i §4.3; 100 obrazów BOWS2, Profil A), a wyniki DWT-SVD z sesji `bows100_A_compare_all7_logo` i `bows100_A_fpr_all7_rand42`.

| Kryterium | DWT-Haar-SVD, $\alpha = 0{,}05$ (z kluczami) | DWT-SVD QIM, $\Delta = 52$ |
|---|---|---|
| **Bramka `test_plugin.py`** | `ODRZUCONO` | `PRZYJĘTO` |
| **PSNR osadzenia [dB]** (średnia ± SD) | 40,15 ± 1,31 | 42,87 ± 2,41 |
| **SSIM osadzenia** (średnia ± SD) | 0,9877 ± 0,0113 | 0,9759 ± 0,0180 |
| **BER bez ataku** | 0,0002 (maks. 0,0156) | 0 (maks. 0) |
| **Średni BER po 8 atakach klasycznych** (95% CI) | 0,197 [0,192; 0,202] – wynik niemiarodajny | 0,325 [0,321; 0,328] |
| **Dane potrzebne do odczytu** | oryginał i ok. 2 MB kluczy zależnych od znaku | tylko `seed` i `delta` |
| **Fałszywy znak na obrazie oznaczonym** | BER ≤ 0,15 na 100/100 obrazach | niemożliwe (brak kluczy z ładunku) |
| **Fałszywe alarmy na obrazach nieoznaczonych** | test niewykonalny; fałszywe klucze: 84/100 | 0/100 (95% CI: ≤ 0,037) |
| **Czas `embed` / `extract` [ms]** (CPU) | ok. 88 / 88 | 15,5 / 9,2 |

### 5.2. Ocena i wnioski

* **Wierność literaturze:** równania artykułu zaimplementowano bez zmian, a odczyt z kluczami jest bezbłędny bez ataku. Wysoka jakość i odporność z publikacji są więc odtwarzalne, ale tylko w protokole z przekazanymi kluczami.
* **Wiarygodność odporności:** BER niższy niż w DWT-SVD QIM nie oznacza odporniejszego znaku. Atak niejednoznaczności i paradoks $\alpha$ pokazują, że odczyt odtwarza w dużej części klucze, dlatego metody nie można porównywać z pozostałymi po wartości BER.
* **Znaczenie odrzucenia przez bramkę:** zakaz danych pomocniczych z ładunku i wymóg odczytu nową instancją wykrywają całą klasę schematów SVD, które przechowują $U_W, V_W$.
* **Werdykt:** wtyczka demonstracyjna i dowód, że schemat z artykułu nie nadaje się do weryfikacji własności. Jej odpowiednikiem do zastosowań i porównań jest ślepa wtyczka DWT-SVD (QIM).

---

## 6. Odwołania wewnętrzne repozytorium

Zakaz danych pomocniczych i bezstanowość: `agents/project_rules/plugin.md` §1.4 i §6; porównanie z autorskim wariantem QIM: `docs/Opracowanie_autorskiego_algorytmu.md` §3 i §5 (pomiary sprzed zmiany logo testowego i scalania luminancji); pomiar 100 obrazów z kluczami i atak niejednoznaczności: wpis `logs/dev_journal.md` z 2026-11-30.
