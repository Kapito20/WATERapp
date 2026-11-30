# Opracowanie autorskiego algorytmu znakowania wodnego i uzasadnienie zmian w rodzinie wtyczek DWT

Dokument opisuje różnice projektowe, matematyczne i inżynierskie między wtyczkami falkowymi `WATERapp` a publikacjami, na których je oparto:

1. **`plugins/classic/dwt_plugin.py`** — zmiany względem Kundur i Hatzinakosa (1998) wraz z uzasadnieniem i pomiarami (§2).
2. **`plugins/classic/dwt_svd_plugin.py`** — autorski, ślepy wariant DWT-SVD-QIM opracowany po analizie wiernej implementacji Laia i Tsaia (2010) z pliku `workspace/plugins/dwthaar_svd_plugin.py`, w tym pomiar ataku niejednoznaczności (§3), oraz różnice względem wariantu najbliższego artykułowi Jane i in. (2014) z pliku `workspace/plugins/nblind_dwt_svd_plugin.py` (§3.4).
3. **`plugins/classic/dwt_dct_plugin.py`** — zmiany względem Singha (2017) (§4).
4. **Weryfikacja w bramce `test_plugin.py`** — porównanie z wiernymi implementacjami `cocoa_plugin.py` i `dwthaar_svd_plugin.py` oraz wnioski (§5).

**Pochodzenie liczb.** Wyniki „100 obrazów” to średnie z 100 obrazów BOWS2 (Profil A, logo `verified_badge_32.png`, ataki z parametrami domyślnymi); dla wtyczek bazowych z sesji `bows100_A_compare_all7_logo` i `bows100_A_fpr_all7_rand42`, dla pozostałych z pomiaru uzupełniającego na tych samych danych. Wyniki na `src/example.png` i zbiorze `classic` (logo `src/logo.png`, Profil A, jeśli nie podano inaczej) zmierzono bieżącą wersją aplikacji. Liczby z wcześniejszych pomiarów, których nie powtórzono, są oznaczone wprost.

---

## 1. Dlaczego schematy literaturowe wymagają modyfikacji w jednolitym benchmarku?

Wiele klasycznych publikacji przyjmuje założenia, przy których algorytmów nie da się porównać na wspólnych zasadach:

* **Różne warunki jakości wizualnej:** artykuły raportują odporność przy bardzo różnym PSNR (od ok. 31 dB dla znaków widocznych do ponad 50 dB dla metod nieślepych z kluczami). `WATERapp` kalibruje siłę osadzania na `src/example.png` do **PSNR = 40 ± 1 dB** i **SSIM ≥ 0,95** w Profilu A.
* **Niespójny format nośnika i ładunku:** publikacje używają m.in. szarych obrazów $256\times 256$ z logo $128\times 128$ lub krótkiego tekstu. `WATERapp` wymaga kanału $Y$ ($512\times 512$, `uint8`, pomost YCbCr) i dwóch profili binarnych: **Profil A (1024 bity)** i **Profil B (4096 bitów)**.
* **Brak analizy przypadków brzegowych:** wiele prac pomija zaokrąglenie `float64 → uint8`, obcinanie do `[0, 255]`, płaskie obszary obrazu ($\Delta = 0$, $S = 0$) i drogę $Y' \to RGB \to Y$.
* **Zakaz danych pomocniczych z ładunku i bezstanowość:** ekstraktor jest nową instancją i korzysta wyłącznie z klucza `seed`, stałych parametrów oraz — w metodach nieślepych — oryginalnego nośnika `reference_image`. Wyklucza to metody przechowujące macierze $U_W, V_W$ z osadzania, które umożliwiają atak niejednoznaczności i uniemożliwiają test fałszywych alarmów (**FPR**).

---

## 2. Różnice wprowadzone w `plugins/classic/dwt_plugin.py` (Kundur i Hatzinakos, 1998)

Wtyczka opiera się na pracy D. Kundur i D. Hatzinakosa, *„Digital watermarking using multiresolution wavelet decomposition”* (IEEE ICASSP 1998, vol. 5, s. 2969–2972, DOI: 10.1109/ICASSP.1998.678149). Zachowano rdzeń artykułu: wielopoziomową DWT falką Daubechies 10-punktową (`db5`), sortowanie trójki szczegółów $f_{k_1} \le f_{k_2} \le f_{k_3}$, szerokość przedziału $\Delta = (f_{k_3} - f_{k_1}) / (2Q - 1)$, kwantyzację środkowego współczynnika $f_{k_2}$ na naprzemiennych węzłach i głosowanie większościowe. Wprowadzono **9 celowych zmian**.

### 2.1. Tabela porównawcza

| Aspekt | Kundur i Hatzinakos (1998) | `dwt_plugin.py` | Główny powód zmiany |
|---|---|---|---|
| **1. Klucz i wybór pozycji** | Losowa maska binarna wybierająca podzbiór pozycji | Oznaczane **wszystkie pozycje** każdego poziomu; `seed` daje osobną permutację na poziom, która przypisuje pozycji bit `i mod N` (`_assign_bits_to_positions`) | Komplet bitów na każdym poziomie, obsługa trybu `"coarsest"` z Rys. 3, PSNR niezależny od profilu |
| **2. Domyślne $Q$** | $Q = 4$ (§4 artykułu) | **`q = 3`** (zakres `1..32`) | Kalibracja do okna 40 ± 1 dB: $Q = 4$ daje 42,84 dB, $Q = 3$ daje **39,86 dB** (SSIM 0,9626) |
| **3. Węzeł docelowy** | Przesunięcie do najbliższego węzła (Rys. 2) bez warunku brzegowego | Przycięcie `node = np.clip(node, bits, 2*Q - 2 + bits)` (`_quantize_middle`) | Utrzymanie $f'_{k_2} \in [f_{k_1}, f_{k_3}]$, aby dekoder odtworzył tę samą siatkę $\Delta$ |
| **4. Pozycje płaskie ($\Delta = 0$)** | Nierozważane | Próg `MIN_BIN_WIDTH = 1e-9`: trójki z $\Delta \le 10^{-9}$ nie są zmieniane i **nie głosują** | Brak dzielenia przez zero i `NaN` w jednolitych fragmentach |
| **5. Remisy głosów** | „Losowy wybór” (§2.2 p. 3) | Deterministyczne losowanie z `np.random.default_rng(self.seed)` po wygenerowaniu permutacji wszystkich poziomów (`_majority_vote`) | Powtarzalność `extract()` i niezależność generatora od trybu `extraction_levels` |
| **6. Alfabet bitów** | $\{-1, +1\}$ | `{0, 1}` (`0` odpowiada $-1$: węzły parzyste, `1`: nieparzyste) | Wspólny kontrakt wtyczek |
| **7. Pojemność** | Stała dla eksperymentu ($L = 3$) | `effective_capacity_bits() = (512 >> self.level) ** 2` | Poprawne liczenie BER i NCC przy zmianie `level` (dla `level = 4` pojemność 1024 < 4096 bitów Profilu B) |
| **8. Tryb ekstrakcji** | Porównanie na Rys. 3 bez formalnego parametru | Parametr `extraction_levels` (`"all"` / `"coarsest"`, domyślnie `"all"`) | Możliwość badania wymiany odporności między klasami ataków (§2.2) |
| **9. Nośnik i tryb brzegowy DWT** | Obraz szary „barb”, brak specyfikacji trybu | Kanał $Y$ ($512\times 512$), `mode="periodization"` | Podpasma o bokach będących potęgami dwójki ($256, 128, 64, 32$) |

### 2.2. Uzasadnienie najważniejszych zmian

1. **Osobna permutacja wszystkich pozycji zamiast maski binarnej.** Przy losowym podzbiorze pozycji część bitów mogłaby nie mieć reprezentanta na najgrubszym poziomie ($64\times 64 = 4096$ pozycji dla $L = 3$), a ekstrakcja tylko z tego poziomu (Rys. 3 artykułu) zwracałaby dla nich wartości losowe. Przypisanie `i mod N` w permutacji każdego poziomu sprawia, że:
   * każdy poziom niesie **komplet** $N$ bitów (Profil A, $L = 3$: 64 kopie na poziomie 1, 16 na poziomie 2 i 4 na poziomie 3, łącznie 84 głosy na bit),
   * PSNR nie zależy od długości ładunku (100 obrazów: 40,55 dB w Profilu A i 40,57 dB w Profilu B),
   * ta sama siła służy obu profilom.

2. **Kalibracja `q = 3`.** Pomiar na `src/example.png`:

   | $Q$ | PSNR [dB], Profil A | SSIM | BER bez ataku, Profil A / B |
   |---|---:|---:|---|
   | 2 | 35,32 | 0,9194 | 0 / 0 |
   | **3** | **39,86** | **0,9626** | **0 / 0,0078** |
   | 4 (artykuł) | 42,84 | 0,9785 | 0 / 0,0227 |

   Tylko $Q = 3$ mieści się w oknie 40 ± 1 dB i spełnia SSIM ≥ 0,95. Kalibracja dotyczy obrazu referencyjnego: na 100 obrazach PSNR wynosi 40,55 ± 4,18 dB (34,43–53,21), bo $\Delta$ rośnie z lokalnym kontrastem.

3. **Tryb `extraction_levels = "coarsest"` — wymiana odporności, a nie poprawa bez kosztu.** Na poziomie 1 leży 76% głosów (64 z 84), a w gładkich obszarach jego siatka jest bardzo gęsta: $\Delta < 1$ ma tam średnio 37% pozycji na 100 obrazach (63% na `src/example.png`), wobec 14% na poziomie 3 (7%). Głosy te łatwo odwraca kompresja i filtr dolnoprzepustowy. Pomiar na 100 obrazach (średni BER, te same obrazy ze znakiem):

   | Atak (Profil A) | `"all"` | `"coarsest"` | Zmiana |
   |---|---:|---:|---:|
   | bez ataku | 0,0036 | 0,0327 | +0,0291 |
   | JPEG 75 | 0,257 | **0,109** | −58% |
   | szum gaussowski $\sigma = 5$ | 0,158 | 0,159 | bez zmian |
   | sól i pieprz 1% | **0,048** | 0,405 | +0,357 |
   | rozmycie gaussowskie 3 | 0,328 | **0,105** | −68% |
   | mediana 3 | 0,428 | **0,285** | −33% |
   | obrót 5° | 0,501 | 0,505 | bez zmian |
   | skala 0,5 | 0,448 | **0,286** | −36% |
   | wycięcie 10% | **0,006** | 0,101 | +0,095 |
   | `dl_regen` | 0,482 | 0,431 | −11% |
   | `dl_adv` | 0,476 | **0,236** | −50% |
   | **średnia 8 ataków klasycznych** (95% CI) | 0,272 [0,262; 0,281] | 0,244 [0,233; 0,256] | −10% |

   Cztery głosy zamiast 84 wystarczają, gdy zniekształcenie jest równomierne i dolnoprzepustowe, ale nie chronią przed błędami lokalnymi: pojedynczy piksel „sól/pieprz” lub wycięty fragment psuje współczynnik obejmujący duży obszar. Próg bazowy BER ≤ 0,01 przekraczają w trybie `"coarsest"` 44 obrazy zamiast 2, dlatego domyślnie pozostaje `"all"`. Wcześniejszy pomiar rozwojowy na 6 obrazach nie obejmował soli i pieprzu ani wycięcia i zaniżał koszt bez ataku (0,0046), więc sugerował korzyść bez istotnej ceny; pomiar na 100 obrazach tego nie potwierdza.

4. **Czego świadomie nie zmieniono.** Pozostawiono równe wagi głosów (bez ważenia przez $\Delta$) i brak kompensacji zaokrąglenia, jak w artykule. Na `src/example.png` daje to BER = 0 w Profilu A i 0,0078 w Profilu B. Na 100 obrazach koszt jest widoczny: w Profilu A średnio 0,0036 (2 obrazy powyżej 0,01), a w Profilu B 0,0128 (20 obrazów powyżej 0,01).

---

## 3. Autorski algorytm `DWT-SVD` (`plugins/classic/dwt_svd_plugin.py`) na tle Laia i Tsaia (2010)

Najgłębiej przebudowaną metodą bazową jest `DWT-SVD`. Wtyczka DWT uściśla regułę artykułu, natomiast wierna implementacja C.-C. Laia i C.-C. Tsaia (2010, DOI: 10.1109/TIM.2010.2066770) okazała się niezdatna do bezpiecznego i sprawiedliwego porównania. Sprawdzono to na wtyczce referencyjnej `workspace/plugins/dwthaar_svd_plugin.py`.

### 3.1. Dlaczego schemat z artykułu wymagał przeprojektowania?

1. **Dane pomocnicze z ładunku.** Równanie (2), $S^k + \alpha W^k = U_W^k S_W^k V_W^{kT}$, daje cztery macierze ortogonalne zależne od znaku (ok. 2 MB na obraz). Bez nich nowa instancja nie obliczy równania (5), dlatego `test_plugin.py` odrzuca wtyczkę w grupie „Kontrakt” (ekstrakcja z obrazu nieznakowanego, plan FPR; kod wyjścia 1).

2. **Atak niejednoznaczności (Zhang i Li, 2005).** Informacja o kształcie znaku tkwi głównie w kluczach $(U_W^k, V_W^k)$, a nie w obrazie. Klucze obliczone dla obcego znaku pozwalają go „odczytać”. Pomiar na 100 obrazach; podano BER względem **fałszywego** znaku i liczbę obrazów z BER ≤ 0,15:

   | $\alpha$ | Fałszywy znak | Obraz nieoznaczony | Obraz oznaczony prawdziwym logo |
   |---|---|---|---|
   | 0,05 | odwrócone logo | BER 0,362; 2/100 | BER 0,0000; **100/100** |
   | 0,05 | losowy (`seed = 999`) | BER 0,098; **84/100** | BER 0,0004; **100/100** |
   | 0,01 | odwrócone logo | BER 0,014; **96/100** | BER 0,0000; **100/100** |
   | 0,01 | losowy (`seed = 999`) | BER 0,004; **99/100** | BER 0,0001; **100/100** |

   Na pojedynczych obrazach (logo `src/logo.png`, $\alpha = 0{,}05$) wynik jest zgodny: z obrazu oznaczonego prawdziwym logo fałszywe klucze dają BER = 0 i NCC = 1 dla obu fałszywych znaków, zarówno na `src/example.png`, jak i na Lenie. Z obrazu nieoznaczonego losowy znak odczytuje się na `src/example.png` z BER 0,0205 (NCC 0,960), a odwrócone logo z BER 0,261 (NCC 0,569).

3. **„Iluzja odporności” przy małym $\alpha$.** Pięciokrotne osłabienie znaku ($0{,}05 \to 0{,}01$, PSNR 40,15 → 69,88 dB na 100 obrazach) pozornie **poprawia** odporność: BER po obrocie o 5° spada z 0,210 do 0,016, a po rozmyciu z 0,410 do 0,141. Na jednym obrazie osadzanie nie zmieniło żadnego piksela, a odczyt z kluczy nadal dał BER = 0. Odczyt pochodzi więc z kluczy, a nie z obrazu.

4. **Za mało wartości osobliwych.** Podpasmo $256\times 256$ ma 256 wartości osobliwych (512 dla `LH` i `HL` łącznie), co przy jednym bicie na wartość nie mieści nawet Profilu A.

### 3.2. Architektura autorskiego wariantu

Z publikacji zachowano ideę domeny hybrydowej: **1. poziom DWT Haara**, podpasma **`LH` i `HL`**, nietknięte `LL` i `HH`, podział ładunku na dwie połowy $W = W^1 + W^2$ oraz zmianę wartości osobliwych przy zachowaniu baz $U, V^T$. Osadzanie i ekstrakcję zaprojektowano od nowa jako **ślepy schemat blokowy DWT-SVD-QIM**:

| Element | Wierna implementacja (`dwthaar_svd_plugin.py`) | Wariant autorski (`dwt_svd_plugin.py`) | Uzasadnienie |
|---|---|---|---|
| **Ekstrakcja** | Nieślepa, z ok. 2 MB kluczy z ładunku | **Ślepa, bezstanowa** (`is_blind = True`); potrzebne tylko `seed` i `delta` | Brak kluczy z ładunku wyklucza atak niejednoznaczności i umożliwia plan FPR |
| **Granularność SVD** | Całe podpasmo $256\times 256$ | **Bloki $4\times 4$** ($64\times 64 = 4096$ na podpasmo, **8192 bity** łącznie) | Profile A i B mieszczą się przy 1 bicie na blok |
| **Reguła osadzania** (zamiast równ. 2) | $S^k + \alpha W^k$ i powtórne SVD | **QIM** największej wartości osobliwej $S_1$ bloku na dwóch przeplatanych kratach $\Delta(m + b/2)$ | Zbędne $U_W$, $V_W$ i oryginał; margines błędu $\Delta/4 = 13$ |
| **Kolejność $S'_1 \ge S_2$** | Niewymagana | Podniesienie węzła o $\Delta$, gdy `quantized < second`; nierówność celowo **nieostra** | Dekoder odczytuje właściwą wartość. Nierówność ostra zmieniałaby bloki zerowe (80 nośników na `src/example.png`): PSNR 40,14 → **36,54 dB**, a BER po rozmyciu 0,595 → 0,618 |
| **Wybór bloków** | Stały podział góra/dół macierzy znaku | Osobna permutacja `default_rng(seed)` w `LH` i `HL` | Rozproszenie zmian po obrazie (Profil A zajmuje 12,5% bloków) |
| **Obcinanie do `[0, 255]`** | Brak kompensacji | **Kompensacja bloków $8\times 8$** (`_compensate_clipping`) | Bez niej BER bez ataku 0,0098 na `src/example.png`. Stałe przesunięcie bloku $8\times 8$ zmienia tylko `LL`, więc $S_1$ bloków `LH` i `HL` pozostaje nietknięte; koszt 3,7 dB (43,85 → 40,14 dB) |
| **Siła** | $\alpha \in [0{,}01;\, 0{,}09]$, domyślnie 0,05 | Krok kraty `delta = 52.0` (zakres 4–512) | Kalibracja: **PSNR 40,14 dB**, **SSIM 0,9540**, **BER 0** |
| **Falka** | `haar` | `haar` (stała) | Tylko dla falki Haara nośnikiem bloku $4\times 4$ w `LH`/`HL` jest dokładnie blok $8\times 8$ pikseli, czego wymaga kompensacja |

Kalibracja kroku na `src/example.png` (BER bez ataku 0 w każdym przypadku):

| $\Delta$ | 40 | 44 | 48 | **52** | 56 | 64 | 96 |
|---|---:|---:|---:|---:|---:|---:|---:|
| PSNR [dB] | 42,83 | 41,83 | 40,96 | **40,14** | 39,36 | 37,97 | 33,70 |
| SSIM | 0,9657 | 0,9618 | 0,9579 | **0,9540** | 0,9501 | 0,9423 | 0,9121 |

W oknie 40 ± 1 dB mieszczą się 48, 52 i 56; wybrano wartość najbliższą 40 dB.

### 3.3. Granica konstrukcji QIM (anomalia rozmycia) i kierunki rozwoju

Po rozmyciu gaussowskim $3\times 3$ BER przekracza $0{,}5$: średnio 0,641 na 100 obrazach, od 0,592 na teksturowanym `4.2.03_mandrill` do 0,758 na gładkim `4.2.01_splash` i 0,595 na `src/example.png`.

**Mechanizm:**
* Krata QIM o stałym kroku **nie jest niezmiennicza względem skalowania amplitudy**.
* Filtr $3\times 3$ tłumi $S_1$ bloków `LH` i `HL` o czynnik $\gamma = S_1^* / S'_1$ (mediana 0,31–0,44 na zbiorze `classic`, 0,40 na `src/example.png`).
* W gładkich obszarach ($S_1 < \Delta/2$: 86% nośników na `splash`, 25% na `mandrill`) bit `1` leży na węźle $\Delta/2$, a bit `0` na węźle $\Delta$ (lub $0$ w bloku zerowym).
* Dla $\gamma \in [1/4, 1/2)$ iloczyn $\gamma \Delta$ trafia w otoczenie $\Delta/2$ (**`0` staje się `1`**), a $\gamma \Delta / 2$ w otoczenie $0$ (**`1` staje się `0`**), stąd systematyczna inwersja bitów.

To własność kraty, a nie błąd implementacji. Większe $\Delta$ jej nie usuwa: przy $\Delta = 82$ BER po JPEG 75 spada do 0,020, ale po rozmyciu rośnie do 0,686 (100 obrazów).

**Propozycje do dalszych prac (niezrealizowane):**
1. **RDM (*Rational Dither Modulation*, Pérez-González i in., 2005):** kwantyzacja ilorazu $S_1 / g(S_{\text{sąsiednie}})$, w którym wspólne tłumienie $\gamma$ się skraca.
2. **Redundancja lub głębszy poziom DWT:** Profil A zajmuje 1024 z 8192 bloków, więc każdy bit można osadzić do 8 razy i głosować albo wybierać bloki o wyższej energii ($S_1 \ge \Delta/2$), jeśli wybór da się odtworzyć przy odczycie. Na poziomie ładunku powtórzenie z głosowaniem zapewnia już tryb podpisu tekstowego (`signature`).
3. **Korekcja błędów (np. BCH):** zmniejszenie resztkowego BER po JPEG (0,121) i po szumie sól i pieprz (0,202). Błędów systematycznych po rozmyciu kod korekcyjny nie naprawi.

### 3.4. Trzy wersje DWT-SVD: wariant projektowy, wersja najbliższa oryginałowi i kroki 1:1 (Jane, Elbaşı, İlk, 2014)

Artykuł O. Jane, E. Elbaşı i H. G. İlka, *„Hybrid Non-Blind Watermarking Based on DWT and SVD”* (2014, DOI: 10.1016/S1665-6423(14)70091-4), osadza znak w podpasmie `LL` przez podwójne SVD. Wierne kroki 1:1 wymagają kluczy $U_{SSL}, V_{SSL}$ z ładunku, więc w aplikacji działa ich dopuszczalny odpowiednik `nblind_dwt_svd` z bazą SVD liczoną z oryginału.

| Element | Kroki 1:1 z artykułu | `nblind_dwt_svd` (najbliższa oryginałowi) | `dwt_svd` (wariant projektowy) |
|---|---|---|---|
| **Podpasmo / SVD** | `LL`, pełne $256\times 256$ | `LL`, pełne $256\times 256$ | `LH` i `HL`, bloki $4\times 4$ |
| **Drugie SVD (krok 4)** | tak | nie | nie |
| **Reguła osadzania** | $U_{LL} S_{SSL} V_{LL}^T$ | $U_{LL}(S_{LL} + \alpha W)V_{LL}^T$ | QIM $S_1$ bloku, krok $\Delta$ |
| **Ekstrakcja** | nieślepa, klucze z ładunku | nieślepa, tylko `reference_image` | ślepa |
| **Pojemność / redundancja (A)** | logo $256\times 256$ | 4096 bitów / 64 | 8192 bity / 1 |
| **Obcinanie do $[0, 255]$** | brak kompensacji | brak kompensacji | kompensacja bloków $8\times 8$ |
| **Siła domyślna** | $\alpha$ = 20–23 | $\alpha = 7{,}0$ | $\Delta = 52$ |
| **PSNR**, 100 obrazów, Profil A | 44,87 dB ($\alpha = 20$), 59,92 dB ($\alpha = 7$) | 40,43 dB | 42,87 dB |
| **BER klasyczny**, Profil A | niemiarodajny (0,0002 i 0,0016) | 0,149 | 0,325 |
| **Znak odczytany z obrazu, w którym go nie osadzono** | 99/100 ($\alpha = 20$), 100/100 ($\alpha = 7$) | 0/100 | 0/100 |
| **Zgodność z artykułem** | pełna | DWT, SVD `LL`, $S + \alpha W$, próg 0,5 | tylko DWT i SVD (podstawa: Lai i Tsai, 2010) |

Wnioski:

1. **Kroki 1:1 nie mierzą obrazu.** Klucze $U_{SSL}, V_{SSL}$ same odtwarzają znak, więc odczyt z obrazu nieoznaczonego daje BER ≤ 0,15 na 99–100 ze 100 obrazów, a klucze obcego znaku odczytują go z obrazu oznaczonego prawdziwym logo na 100 ze 100. Jest to ta sama luka co w schemacie Laia i Tsaia (§3.1).
2. **`nblind_dwt_svd` jest bezpieczna pod tym względem, bo nie używa kluczy z ładunku.** Płaci za to energią znaku: przy pełnej macierzy $\alpha W$ PSNR spada (przy $\alpha = 20$ do ok. 31 dB), stąd $\alpha = 7{,}0$.
3. **Wariant projektowy `dwt_svd` to inny algorytm,** ślepy i z większą pojemnością, ale mniej odporny na filtrację i JPEG (§3.3). Przewaga `nblind_dwt_svd` wynika częściowo z dostępu do oryginału i redundancji 64, więc porównanie należy czytać razem z typem ekstrakcji.

Pomiar kroków 1:1 wykonano poza silnikiem, z ręcznie przekazanymi kluczami, na 100 obrazach BOWS2 (Profil A, logo `verified_badge_32.png`). Wyniki wtyczek: sesje `proj_b_*`; szczegóły: `docs/10_nBLIND_DWT_SVD.md`.

---

## 4. Zmiany w `plugins/classic/dwt_dct_plugin.py` (Singh, 2017)

Zmiany w nieślepej hybrydzie względem A. K. Singha (*Multimedia Tools and Applications* 76, 2017, DOI: 10.1007/s11042-016-3514-z):

| Zmiana względem artykułu | Powód |
|---|---|
| **Usunięcie kroku SVD** | Dla ortonormalnej DCT wartości osobliwe $C A C^T$ są równe wartościom osobliwym $A$, więc krok DCT byłby zbędny, a ekstrakcja $S_c + \alpha S_w$ wymagałaby zakazanych kluczy $U_w, V_w$. Połączono dziedzinę DWT-DCT ścieżki obrazowej z regułą bitową (równ. 11–12) ścieżki tekstowej. |
| **Blokowa DCT $8\times 8$ w `cA`, pasmo $u + v \in [3, 6]$** | 15 współczynników na blok (15 360 bitów pojemności) z pominięciem DC i najwyższych częstotliwości. |
| **Globalny wybór $N$ największych $\lvert f \rvert$** | W gładkich blokach $f \approx 0$ i zmiana multiplikatywna znikała (pomiar rozwojowy: BER 0,13 bez ataku); selekcja globalna, zgodna z §4.3 artykułu, daje BER = 0 w Profilu A. |
| **Dolny próg `min_change = 8.0`** | Zmiana $c$ współczynnika DCT w `cA` rozkłada się na $16\times 16$ pikseli z amplitudą $\le c/8$; poniżej $c = 4$ zaokrąglenie ją kasuje. Na `src/example.png` w Profilu B przy $\alpha = 0{,}05$ próg zmniejsza BER z 0,0166 do 0 kosztem 3,4 dB. Przy domyślnym $\alpha = 0{,}21$ jest na tym obrazie nieaktywny i zabezpiecza obrazy o małych $\lvert f \rvert$ (Lena, $\alpha = 0{,}2$, Profil B, pomiar rozwojowy: 0,0027 → 0). |
| **`alpha = 0.21`** (0,05 w artykule dotyczy reguły SVD) | Kalibracja: 0,18 → 41,62 dB; 0,20 → 40,73; **0,21 → 40,32 (SSIM 0,9863)**; 0,22 → 39,93; 0,25 → 38,84. |

W Profilu B na `src/example.png` pozostaje BER 0,0029 (38,80 dB). Jest to skutek obcinania w blokach o pełnej rozpiętości jasności, którego artykuł nie kompensuje, i nie zależy od domyślnego `min_change`. Na 100 obrazach metoda ma najlepszą odporność wśród niewidocznych wtyczek bazowych (średni BER 0,156 wobec 0,325 DWT-SVD i 0,272 DWT), ale korzysta z oryginalnego nośnika.

---

## 5. Weryfikacja w aplikacji i wnioski

### 5.1. Wierne implementacje w bramce `test_plugin.py`

W `workspace/plugins/` znajdują się dwie wtyczki zgodne z publikacjami bez naginania równań do progów projektu. Pokazują one, jak działa bramka:

| Wtyczka | Schemat | Werdykt | Co wykazała bramka |
|---|---|---|---|
| **`cocoa_plugin.py`** (Tsai, 2009) | Widoczne znakowanie DWT 9/7 (CSF i NVF) z bezstanową ekstrakcją odwrotną | **`PRZYJĘTO`** (kod 0, 2 ostrzeżenia) | Wszystkie grupy kontroli zaliczone. Ostrzeżenia kalibracji: PSNR 31,27 dB poza 39–41 dB i SSIM 0,8993 < 0,95, czyli znak widoczny, nieporównywalny przy równej niewidoczności |
| **`dwthaar_svd_plugin.py`** (Lai i Tsai, 2010) | Pełne SVD podpasm `LH`/`HL` z kluczami $U_W^k, V_W^k$ | **`ODRZUCONO`** (kod 1) | Plik, skan statyczny, rejestr i metryki poprawne (PSNR 42,02 dB poza zakresem kalibracji, BER 0). Kontrakt: ekstrakcja z obrazu nieznakowanego zgłasza `ValueError` o zależności od macierzy z ładunku |

### 5.2. Porównanie liczbowe

**`src/example.png`** (Profil A, `src/logo.png`, BER):

| Wtyczka | PSNR [dB] | SSIM | bez ataku | JPEG 75 | szum $\sigma = 5$ | sól i pieprz 1% | rozmycie 3 | mediana 3 | obrót 5° | skala 0,5 | wycięcie 10% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `cocoa` (widoczna, nieślepa) | 31,27 | 0,8993 | 0,000 | 0,000 | 0,007 | 0,005 | 0,000 | 0,000 | 0,420 | 0,000 | 0,205 |
| `dwthaar_svd`, $\alpha = 0{,}05$* | 42,02 | 0,9910 | 0,000 | 0,000 | 0,000 | 0,025 | 0,145 | 0,056 | 0,097 | 0,428 | 0,000 |
| `dwthaar_svd`, $\alpha = 0{,}01$* | 71,25 | 1,0000 | 0,000 | 0,003 | 0,019 | 0,026 | 0,012 | 0,010 | 0,009 | 0,183 | 0,003 |
| `dwt_svd` (autorska, ślepa) | 40,14 | 0,9540 | 0,000 | 0,154 | 0,001 | 0,217 | 0,595 | 0,464 | 0,498 | 0,497 | 0,060 |

**100 obrazów BOWS2** (Profil A, średni BER):

| Wtyczka | PSNR [dB] | SSIM | bez ataku | JPEG 75 | szum $\sigma = 5$ | sól i pieprz 1% | rozmycie 3 | mediana 3 | obrót 5° | skala 0,5 | wycięcie 10% | średnia (95% CI) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `dwthaar_svd`, $\alpha = 0{,}05$* | 40,15 | 0,9877 | 0,0002 | 0,000 | 0,000 | 0,023 | 0,410 | 0,370 | 0,210 | 0,474 | 0,086 | 0,197 [0,192; 0,202] |
| `dwt_svd` (autorska, ślepa) | 42,87 | 0,9759 | 0,0000 | 0,121 | 0,000 | 0,202 | 0,641 | 0,573 | 0,499 | 0,494 | 0,065 | 0,325 [0,321; 0,328] |
| `nblind_dwt_svd` (nieślepa, najbliższa Jane i in.) | 40,43 | 0,9685 | 0,0002 | 0,005 | 0,002 | 0,069 | 0,173 | 0,234 | 0,464 | 0,184 | 0,062 | 0,149 [0,145; 0,153] |
| `dwt` (`all`, ślepa) | 40,55 | 0,9855 | 0,0036 | 0,257 | 0,158 | 0,048 | 0,328 | 0,428 | 0,501 | 0,448 | 0,006 | 0,272 [0,262; 0,281] |
| `dwt_dct` (nieślepa) | 43,39 | 0,9961 | 0,0000 | 0,000 | 0,001 | 0,070 | 0,171 | 0,180 | 0,475 | 0,304 | 0,047 | 0,156 [0,153; 0,160] |

*\*Zmierzone poza silnikiem z ręcznie przekazanymi kluczami $(U_W^k, V_W^k)$. Te same klucze obliczone dla obcego znaku dają na obrazie oznaczonym BER ≤ 0,15 na 100 ze 100 obrazów (§3.1), więc wyników tych nie można porównywać z pozostałymi.*

Fałszywe alarmy na obrazach nieoznaczonych (próg $\tau = 0{,}15$, ładunek `random`): `dwt`, `dwt_dct`, `dwt_svd` i `nblind_dwt_svd` mają 0/100 (górna granica Wilsona 95%: 0,037). Dla `dwthaar_svd` testu nie da się wykonać.

### 5.3. Wnioski

1. **`dwt_plugin.py`:** permutacja wszystkich pozycji, `q = 3`, przycięcie węzła, pomijanie trójek płaskich, deterministyczne remisy i pojemność zależna od `level` usuwają nieokreśloności artykułu i wyrównują jakość na obrazie referencyjnym. Tryb `"coarsest"` zmniejsza BER po JPEG (−58%) i rozmyciu (−68%), ale traci odporność na sól i pieprz i na wycięcie oraz poprawny odczyt bez ataku, więc pozostaje opcją badawczą.
2. **`dwt_svd_plugin.py`:** blokowe SVD $4\times 4$, ślepa kwantyzacja QIM i kompensacja obcinania bloków $8\times 8$ usuwają lukę niejednoznaczności i umożliwiają weryfikację FPR. Ceną jest wyższy zmierzony BER (0,325 wobec niemiarodajnego 0,197) i brak odporności na filtrację dolnoprzepustową, która wynika z kraty o stałym kroku i wskazuje na RDM jako kierunek rozwoju.
3. **`dwt_dct_plugin.py`:** reguła bitowa z globalnym wyborem nośników daje najlepszą odporność wśród niewidocznych wtyczek bazowych, pod warunkiem dostępu do oryginału.
4. **`nblind_dwt_svd`:** w Profilu A ma BER klasyczny zbliżony do `dwt_dct` (0,149 wobec 0,156, różnica mała i niejednoznaczna, PSNR niższy o ok. 3 dB), a w Profilu B wyższy (0,192 wobec 0,176). Jest literaturowym punktem odniesienia dla autorskiego `dwt_svd`.
5. **Wtyczki wierne publikacjom** potwierdzają rolę bramki `test_plugin.py`: poprawny algorytm widoczny jest przyjmowany z ostrzeżeniem o kalibracji, a schemat z danymi pomocniczymi z ładunku jest odrzucany, zanim trafi do porównania.

---

## 6. Odwołania wewnętrzne repozytorium

Kontrakt i zakaz danych pomocniczych: `agents/project_rules/plugin.md` §1.4, §5 i §6, `projekt.md` §2. Decyzje w `logs/dev_journal.md`: DWT — wpisy 7, 25–27, 226, 278, 282 i 283; DWT-SVD — wpisy 33–36, 284 i 285; DWT-DCT — wpisy 28–30; pomiary uzupełniające na 100 obrazach i ponowny pomiar na `src/example.png` — wpisy z 2026-11-30. Pełne opisy algorytmów: `docs/03_DWT.md`, `04_DWT_DCT.md`, `05_DWT_SVD.md`, `08_COCOA.md` i `09_DWT_Haar_SVD.md`. Pierwotne notatki `example/cocoa_plugin.md` i `example/dwthaar_svd_plugin.md` zawierają liczby sprzed zmiany logo testowego i addytywnego scalania luminancji.
