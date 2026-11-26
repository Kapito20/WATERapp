# Opracowanie autorskiego algorytmu znakowania wodnego i uzasadnienie zmian w rodzinie wtyczek DWT

Niniejszy dokument podsumowuje różnice projektowe, matematyczne i inżynierskie wprowadzone w przygotowanych wcześniej wtyczkach falkowych projektu `WATERapp` względem źródłowych publikacji naukowych — w szczególności:
1. **Różnice wprowadzone w `plugins/classic/dwt_plugin.py`** względem artykułu Kundur i Hatzinakosa (1998) — wraz z uzasadnieniem każdej modyfikacji i wynikami pomiarów.
2. **Opracowanie autorskiego wariantu hybrydowego `plugins/classic/dwt_svd_plugin.py`** na bazie krytycznej analizy wiernej implementacji 1:1 Lai i Tsaia (2010) (`example/dwthaar_svd_plugin.py`), w tym empiryczny dowód luki bezpieczeństwa (atak niejednoznaczności Zhang i Li, 2005) oraz weryfikacja w bramce `test_plugin.py`.
3. **Zwięzłe zestawienie zmian w trzeciej wtyczce rodziny DWT — `plugins/classic/dwt_dct_plugin.py`** (Singh, 2017) oraz roli wtyczek referencyjnych 1:1 umieszczonych w katalogu `example/` (`example/cocoa_plugin.py`, `example/dwthaar_svd_plugin.py`).

---

## 1. Dlaczego schematy literaturowe wymagają modyfikacji w rygorystycznym benchmarku?

W literaturze znakowania wodnego wiele klasycznych publikacji powstawało przy założeniach nieprzystających do jednolitego, sprawiedliwego porównania algorytmów na współczesnym zbiorze obrazów:
* **Różne warunki jakości wizualnej:** artykuły raportują odporność przy skrajnie różnym PSNR (od ~31 dB dla znaków widocznych po > 50 dB dla metod nieślepych z kluczami), co uniemożliwia rzetelne porównanie odporności między domenami. `WATERapp` wprowadza wspólną kalibrację na `src/example.png`: **$\text{PSNR} = 40 \pm 1\text{ dB}$** oraz **$\text{SSIM} \ge 0{,}95$** w Profilu A (`plugin.md` §5).
* **Niespójny format nośnika i ładunku:** publikacje używają obrazów szarych $256\times 256$ z obrazkowym logo $128\times 128$ lub krótkim ciągiem tekstowym; `WATERapp` wymaga ujednoliconego kanału $Y$ ($512\times 512$, `uint8`, pomost YCbCr) i dwóch standardowych profili binarnych: **Profil A (1024 bity)** oraz **Profil B (4096 bitów)** (`projekt.md` §2).
* **Brak analizy przypadków brzegowych numerycznych:** wiele prac pomija zaokrąglenie `float64 → uint8`, obcinanie do `[0, 255]`, płaskie obszary obrazu ($\Delta = 0$, $S = 0$) oraz konwersję powrotną `Y' → RGB → Y`.
* **Zakaz danych pomocniczych zależnych od ładunku i wymóg bezstanowości (`plugin.md` §1.4, §6):** ekstraktor w `WATERapp` działa jako świeża, bezstanowa instancja i może korzystać wyłącznie z klucza użytkownika (`seed`), stałych parametrów algorytmu oraz — dla metod nieślepych — z samego oryginalnego nośnika `reference_image`. Wyklucza to metody oparte na przechowywaniu macierzy $U_W, V_W$ z osadzania, które otwierają drogę do ataku niejednoznaczności i uniemożliwiają wykonanie testu fałszywych alarmów (**FPR**).

---

## 2. Różnice wprowadzone w `plugins/classic/dwt_plugin.py` (Kundur i Hatzinakos, 1998) i dlaczego

Wtyczka `plugins/classic/dwt_plugin.py` opiera się na pracy D. Kundur i D. Hatzinakosa, *„Digital watermarking using multiresolution wavelet decomposition”* (IEEE ICASSP 1998, vol. 5, s. 2969–2972, DOI: `10.1109/ICASSP.1998.678149`). Rdzeń matematyczny artykułu — wielopoziomowa DWT falką Daubechies 10-punktową (`db5`), sortowanie trójki szczegółów $f_{k_1} \le f_{k_2} \le f_{k_3}$, szerokość przedziału $\Delta = (f_{k_3} - f_{k_1}) / (2Q - 1)$, kwantyzacja środkowego współczynnika $f_{k_2}$ na naprzemiennych węzłach oraz głosowanie większościowe — został zachowany wiernie. Wprowadzono jednak **9 celowych zmian inżynierskich**, z których każda rozwiązuje konkretny problem wykryty podczas projektowania i testów (`logs/dev_journal.md` wpisy 7, 25–27, 226, 278, 282–283).

### 2.1. Tabela porównawcza: artykuł 1:1 vs `plugins/classic/dwt_plugin.py`

| Aspekt | Oryginał Kundur & Hatzinakos (1998) | Wtyczka `plugins/classic/dwt_plugin.py` | Główny powód zmiany |
|---|---|---|---|
| **1. Mechanizm klucza i wybór pozycji** | Losowa maska binarna wybierająca podzbiór pozycji szczegółów | Oznaczane **wszystkie pozycje** każdego poziomu; klucz `seed` generuje osobną permutację na poziom przypisującą pozycji bit `i mod N` (`_assign_bits_to_positions`) | Gwarancja kompletu wszystkich bitów na każdym poziomie, obsługa trybu `"coarsest"` z Rys. 3 i stały PSNR niezależny od profilu |
| **2. Domyślny parametr kwantyzacji $Q$** | $Q = 4$ (§4 artykułu) | **`q = 3`** (zakres sterowalny `1..32`) | Kalibracja do okna `40 ± 1 dB` na `src/example.png`: $Q = 4$ daje `42,46 dB` (za wysoko), $Q = 3$ daje **`39,72 dB`** (`SSIM ≈ 0,961`) |
| **3. Ograniczenie węzła docelowego** | Rys. 2 zakłada przesunięcie do najbliższego węzła bez formalnego warunku brzegowego | Jawne przycięcie `node = np.clip(node, bits, 2*Q - 2 + bits)` (`_quantize_middle`) | Utrzymanie $f'_{k_2} \in [f_{k_1}, f_{k_3}]$, aby nie zamienić ról skrajnych współczynników i zachować identyczną siatkę $\Delta$ w dekoderze |
| **4. Pozycje płaskie ($\Delta = 0$)** | Przypadek nierozważany w artykule | Próg `MIN_BIN_WIDTH = 1e-9`: trójki z $\Delta \le 10^{-9}$ nie są modyfikowane i **nie głosują** | Ochrona przed dzieleniem przez zero i `NaN` w jednolitych fragmentach obrazu (wymóg `np.errstate(divide="raise", invalid="raise")` w `test_plugin.py`) |
| **5. Rozstrzyganie remisów głosów** | Ogólne „losowy wybór” (§2.2 p. 3) | Deterministyczne losowanie z `np.random.default_rng(self.seed)` po wygenerowaniu permutacji wszystkich poziomów (`_level_assignments`, `_majority_vote`) | 100% powtarzalność `extract()` oraz niezależność stanu RNG od trybu `extraction_levels` |
| **6. Alfabet bitów** | Bipolarny $\{-1, +1\}$ | Binarny `{0, 1}` (`uint8`, gdzie `0` odpowiada `-1` — węzły parzyste, `1` — nieparzyste) | Zgodność z kontraktem `BasePlugin` (`projekt.md` §2) |
| **7. Dynamiczna pojemność** | Stała dla jednego eksperymentu (`L = 3`) | Nadpisana metoda `effective_capacity_bits() = (512 >> self.level) ** 2` | Poprawne liczenie BER/NCC i dopełnianie zerami przy zmianie `level` (dla `level = 4`: `K = 1024` < 4096 bitów Profilu B) |
| **8. Sterowalny tryb ekstrakcji** | Porównanie trybów na Rys. 3 bez formalnego parametru | Parametr `extraction_levels` (`"all"` / `"coarsest"`, `tunable = True`, domyślnie `"all"`) | Skokowy wzrost odporności na JPEG, szum i rozmycie przez odrzucenie drobnych poziomów (pomiary w §2.2) |
| **9. Nośnik i tryb brzegowy DWT** | Obraz szary `barb`, brak specyfikacji trybu brzegowego | Kanał $Y$ ($512\times 512$, pomost YCbCr), `mode="periodization"` | Dokładne wymiary podpasm będące potęgami dwójki ($256, 128, 64, 32$) zgodnie z `plugin.md` §3 |

### 2.2. Szczegółowe uzasadnienie najważniejszych zmian w `dwt_plugin.py`

1. **Dlaczego zmieniono maskę binarną na osobną permutację wszystkich pozycji na każdym poziomie?**
   W oryginalnym artykule klucz binarny wybierał losowe pozycje w drzewie DWT, co stwarzało ryzyko, że na najgrubszym poziomie $L$ (tylko $64\times 64 = 4096$ pozycji dla $L = 3$) część bitów ładunku w ogóle nie miałaby reprezentanta — a wówczas zalecana przez samych autorów (Rys. 3) ekstrakcja wyłącznie z poziomu najgrubszego zwracałaby losowe bity. Przypisanie `i mod N` w tajnej permutacji każdego poziomu gwarantuje, że:
   * każdy poziom przenosi **pełny zestaw** wszystkich $N$ bitów (dla Profilu A i $L = 3$: 64 kopie na poziomie 1, 16 na poziomie 2 i 4 na poziomie 3 — łącznie 84 głosy/bit),
   * zniekształcenie osadzania (PSNR) nie zależy od długości ładunku,
   * metoda obsługuje zarówno Profil A (1024 bity), jak i Profil B (4096 bitów) bez zmiany siły.

2. **Dlaczego kalibrowano `q = 3` zamiast `Q = 4`?**
   W `logs/dev_journal.md` (wpisy 26 i 226) zmierzono na obrazie referencyjnym `src/example.png`:
   * `q = 2` $\to \text{PSNR} = 35{,}49\text{ dB}$, $\text{SSIM} = 0{,}920$ (zbyt silne zniekształcenie),
   * **`q = 3`** $\to \text{PSNR} = \mathbf{39{,}72\text{ dB}}$, $\text{SSIM} \approx \mathbf{0{,}961}$, $\text{BER} = 0$ (idealnie w oknie $40 \pm 1\text{ dB}$),
   * `q = 4` (artykuł) $\to \text{PSNR} = 42{,}46\text{ dB}$ (zbyt słabe osadzanie — niesprawiedliwie gorsza odporność względem innych wtyczek skalibrowanych na 40 dB).

3. **Dlaczego `extraction_levels = "coarsest"` udostępniono jako parametr sterowalny (etap `11.2`)?**
   Na najdrobniejszym poziomie $l = 1$ znajduje się aż $76\%$ wszystkich pozycji (64 z 84 głosów w Profilu A), a jednocześnie ponad $60\%$ tych pozycji w gładkich obszarach ma $\Delta < 1$, przez co kompresja JPEG i filtry dolnoprzepustowe niemal całkowicie je niszczą — ich błędne głosy „przegłosowują” nienaruszony poziom $l = 3$. Pomiary na 6 obrazach (`src/example.png` + `datasets/classic`, Profil A, ładunek `random`, `logs/dev_journal.md` wpis 283) potwierdziły dramatyczną poprawę po przełączeniu na `"coarsest"`:

   | Atak (Profil A, średnia z 6 obrazów) | `extraction_levels = "all"` (BER) | `extraction_levels = "coarsest"` (BER) | Zmiana BER |
   |---|---:|---:|---:|
   | `none` (bez ataku) | `0,0000` | `0,0046` | $+0{,}0046$ (koszt 4 głosów zamiast 84) |
   | `jpeg` | `0,288` | **`0,100`** | **$-65\%$** |
   | `gaussian_noise` | `0,237` | **`0,159`** | **$-33\%$** |
   | `gaussian_blur` | `0,287` | **`0,066`** | **$-77\%$** |
   | `median` | `0,367` | **`0,181`** | **$-51\%$** |
   | `scaling` | `0,413` | **`0,227`** | **$-45\%$** |

   Domyślnie pozostawiono `"all"`, aby utrzymać zerowy BER bez ataku i pełną zgodność bazową z literaturą, udostępniając jednocześnie `"coarsest"` do badań porównawczych w GUI/CLI.

4. **Czego świadomie NIE zmieniono w `dwt_plugin.py`?**
   Pozostawiono równe wagi głosów (bez heurystycznego ważenia przez $\Delta$) oraz brak kompensacji zaokrąglenia do `uint8`, ponieważ w Profilu A daje to `BER = 0`, a w Profilu B `BER ≈ 0,0066 ≤ 0,01` — zachowując przejrzystość oryginalnego schematu Kundur i Hatzinakosa.

---

## 3. Opracowanie autorskiego algorytmu `DWT-SVD` (`plugins/classic/dwt_svd_plugin.py`) na tle 1:1 Lai i Tsai (2010)

Spośród wszystkich algorytmów zaimplementowanych w `WATERapp` **najgłębszą, najbardziej autorską przebudowę** względem artykułu źródłowego przeszedł algorytm `DWT-SVD` (`plugins/classic/dwt_svd_plugin.py`). W przeciwieństwie do `dwt_plugin.py` (który usprawnia i utwardza oryginalną regułę kwantyzacji trójek), w przypadku publikacji C.-C. Laia i C.-C. Tsaia (2010) **wierna implementacja 1:1 okazała się zasadniczo niezdatna do bezpiecznego i sprawiedliwego benchmarku** — co bezpośrednio zweryfikowano za pomocą bliźniaczej wtyczki referencyjnej 1:1 `example/dwthaar_svd_plugin.py`.

### 3.1. Dlaczego wierny 1:1 Lai i Tsai (2010) musiał zostać przeprojektowany?

Weryfikacja `example/dwthaar_svd_plugin.py` (szczegóły w `example/dwthaar_svd_plugin.md`) wykazała trzy fundamentalne bariery oryginalnego schematu:

1. **Odrzucenie przez bramkę `test_plugin.py` (naruszenie bezstanowości i zakazu danych z ładunku):**
   Równanie (2) artykułu: $S^k + \alpha W^k = U_W^k S_W^k V_W^{kT}$ produkuje cztery macierze ortogonalne $(U_W^1, V_W^1, U_W^2, V_W^2)$ zależne wprost od osadzanego znaku $W$ (~2 MB kluczy na jeden obraz). Bez nich świeża instancja `extract()` nie potrafi obliczyć równania (5) — w efekcie bramka `test_plugin.py` **odrzuca** `example/dwthaar_svd_plugin.py` w Grupie 4 (`Kontrakt`, plan FPR, kod wyjścia `1`).
2. **Krytyczna luka bezpieczeństwa — atak niejednoznaczności (Zhang i Li, 2005) oraz „iluzja odporności”:**
   W schemacie 1:1 informacja o kształcie znaku $W$ tkwi głównie w kluczach $(U_W^k, V_W^k)$, a nie w obrazie. Przeprowadzony w niniejszym projekcie eksperyment na `example/dwthaar_svd_plugin.py` ($\alpha = 0{,}05$, Profil A) udowodnił to liczbowo:
   * Na **czystym, nieznakowanym** `src/example.png` podstawienie sfałszowanych kluczy dla losowego ciągu `seed=999` zwraca **`BER = 0,0205`, `NCC = 0,9598`** (dla odwróconego logo: `BER = 0,0605`, `NCC = 0,8751`).
   * Na **obrazie znakowanym prawdziwym logo** `src/logo.png` sfałszowane klucze odwróconego logo dają **`BER = 0,0000`, `NCC = 1,0000`** — zarówno na `src/example.png`, jak i na `src/lena_color.png`!
   * Co więcej, 5-krotne **osłabienie** znaku ($\alpha = 0{,}05 \to 0{,}01$, PSNR $39{,}39 \to 52{,}81\text{ dB}$) pozornie „poprawia” BER po obrocie $5^\circ$ z `0,372` do `0,022` i po rozmyciu z `0,438` do `0,022`, ponieważ przy małym $\alpha$ ekstrakcja odczytuje już wyłącznie strukturę zakodowaną w kluczach $U_W, V_W$.
3. **Niewystarczająca liczba wartości osobliwych do bezpiecznego kodowania bitowego:**
   Pełne podpasmo $256\times 256$ ma zaledwie 256 wartości osobliwych ($2 \times 256 = 512$ dla `LH` i `HL`), co przy bezpiecznym kodowaniu 1 bit / wartość osobliwa nie mieści nawet Profilu A (1024 bity), nie mówiąc o Profilu B (4096 bitów).

### 3.2. Architektura autorskiego `plugins/classic/dwt_svd_plugin.py` — zestawienie wszystkich różnic

Zachowano z publikacji Laia i Tsaia (2010) ideę domeny hybrydowej (**1. poziom DWT Haara**, podpasma pośrednie **`LH` i `HL`**, nietknięte `LL` i `HH`, podział ładunku na dwie połowy $W = W^1 + W^2$, modyfikacja wartości osobliwych z zachowaniem oryginalnych baz $U, V^T$), a cały mechanizm osadzania i ekstrakcji zaprojektowano od nowa jako **ślepy, bezpieczny schemat blokowy DWT-SVD-QIM**:

| Element | Wierna 1:1 (`example/dwthaar_svd_plugin.py`) | Autorska (`plugins/classic/dwt_svd_plugin.py`) | Uzasadnienie projektowe |
|---|---|---|---|
| **Typ ekstrakcji** | Nieślepa + 2 MB kluczy z ładunku $(U_W^k, V_W^k)$ | **W pełni ślepa (`Blind`, `is_blind = True`)**, bezstanowa | Spełnienie `plugin.md` §1.4 i §6, odporność na atak niejednoznaczności, obsługa planu FPR |
| **Granularność SVD** | Pełne SVD całego podpasma $256\times 256$ (256 wartości osobliwych/podpasmo) | **Blokowe SVD $4\times 4$** ($64\times 64 = 4096$ bloków/podpasmo $\to$ **8192 bity pojemności**) | Pokrycie Profilu A (1024 bity) i Profilu B (4096 bitów) z zapasem przy 1 bicie na blok |
| **Reguła osadzania (zastępstwo równ. 2)** | Addytywne $S^k + \alpha W^k = U_W^k S_W^k V_W^{kT}$ | **Ślepa kwantyzacja indeksowa QIM** największej wartości osobliwej $S_1$ bloku na dwóch przeplatanych kratach $\Delta\cdot(m + b/2)$ | Eliminacja $U_W, V_W$ i oryginału `reference_image`; jednoznaczny margines błędu $\Delta / 4 = 13$ jednostek |
| **Gwarancja kolejności $S'_1 \ge S_2$** | Niewymagana (całe nowe $S_W^k$ z SVD) | Podniesienie węzła o $\Delta$, gdy `quantized < second` (nierówność celowo **nieostra** `<`) | Zapobiega zamianie $S_1 \leftrightarrow S_2$ w dekoderze; nieostrość `<` chroni czarne bloki zerowe ($S=0$) przed sztucznym rozjaśnieniem (+26 poziomów) i spadkiem PSNR z `40,37` do `36,80 dB` (`dev_journal.md` wpis 285) |
| **Wybór i kolejność bloków** | Stały podział góra/dół macierzy $256\times 256$ | Niezależna tajna permutacja bloków `default_rng(seed)` w `LH` i `HL` | Równomierne rozproszenie modyfikacji po obrazie w Profilu A (12,5% bloków) i utrudnienie lokalizacji znaku |
| **Kompensacja obcinania do `[0, 255]`** | Brak (proste `np.clip`) | **Autorska kompensacja blokowa $8\times 8$ (`_compensate_clipping`)** wykorzystująca własność falki Haara | Bez niej obcinanie w nasyconych obszarach dawało `BER = 0,0107` bez ataku. Stałe przesunięcie bloku $8\times 8$ trafia **wyłącznie do `cA` (`LL`)**, nie naruszając $S_1$ bloków `LH`/`HL` — zeruje BER bez ataku kosztem $\approx 4\text{ dB}$ PSNR (`dev_journal.md` wpis 34–35) |
| **Parametr siły i kalibracja** | $\alpha \in [0{,}01;\; 0{,}09]$ (domyślnie `0,05`) | Krok kraty `delta = 52.0` (`[4.0, 512.0]`) | Kalibracja na `src/example.png`: **PSNR = 40,37 dB**, **SSIM = 0,9562**, **BER = 0,0000** |
| **Wybór falki** | Stała: `haar` | Stała: `haar` | Ścisły warunek matematyczny kompensacji obcinania: nośnik bloku $4\times 4$ w `LH`/`HL` to dokładnie blok $8\times 8$ pikseli wyłącznie dla falki Haara |

### 3.3. Zdiagnozowana granica konstrukcji QIM (anomalia `gaussian_blur`) i kierunek dalszego rozwoju autorskiego algorytmu

W etapie `11.2` (`logs/dev_journal.md` wpis 284) wykryto i w pełni wyjaśniono ilościowo interesujące zjawisko w autorskim `dwt_svd_plugin.py`: po rozmyciu gaussowskim $3\times 3$ BER przekracza $0{,}5$ (od `0,555` na teksturowanym `mandrill` do `0,747` na gładkim `splash`; `0,604` na `src/example.png`).

**Mechanizm fizyczno-matematyczny:**
* QIM ze stałym krokiem $\Delta$ **nie jest niezmiennicza względem skalowania amplitudy**.
* Filtr dolnoprzepustowy $3\times 3$ tłumi największą wartość osobliwą $S_1$ bloków `LH`/`HL` o czynnik $\gamma = S_1^* / S'_1 \in [0{,}31;\; 0{,}44]$.
* W gładkich obszarach ($S_1 < \Delta/2$, na `splash` aż 86% nośników) bit `1` leży na węźle $\Delta/2$, a bit `0` na węźle $\Delta$ (lub $0$ dla bloku dokładnie zerowego).
* Dla $\gamma \in [1/4, 1/2)$ iloczyn $\gamma \cdot \Delta$ wpada w otoczenie $\Delta/2$ (**bit `0` zamienia się w `1`**), natomiast $\gamma \cdot (\Delta/2)$ wpada w otoczenie $0$ (**bit `1` zamienia się w `0`**) — stąd systematyczna inwersja bitów ($\text{BER} > 0{,}5$).

**Kierunki ewolucji autorskiego algorytmu (propozycja badawcza do dalszych prac):**
1. **RDM (*Rational Dither Modulation*, Pérez-González i in., 2005):** zamiast kwantyzować bezwzględne $S_1$, kwantyzować bezwymiarowy iloraz $S_1 / g(S_{\text{sąsiednie}})$ (np. względem średniej $S_1$ sąsiednich bloków lub normy bloku $LL$), który przy jednakowym tłumieniu $\gamma$ skraca się w liczniku i mianowniku, zapewniając odporność na skalowanie amplitudy i rozmycie.
2. **Przeniesienie na głębszy poziom DWT (poziom 2 lub 3) albo dodanie redundancji z głosowaniem (wzorem `dwt_plugin.py`):** w Profilu A zajęte jest tylko 12,5% bloków (1024 z 8192), więc można osadzić każdy bit kilkukrotnie (do 8 kopii w Profilu A) lub w blokach o wyższej energii (unikając bloków z $S_1 < \Delta/2$).
3. **Korekcja błędów (ECC, np. kod BCH/Repetition) i scrambling XOR z kluczem `seed`:** stabilizacja FPR na niezbalansowanym logo i redukcja resztkowego BER po JPEG oraz szumie sól i pieprz.

---

## 4. Zwięzłe zestawienie zmian w trzeciej wtyczce rodziny DWT — `plugins/classic/dwt_dct_plugin.py` (Singh, 2017)

Dla kompletności opisu rodziny falkowej w `WATERapp` zestawiono również różnice wprowadzone w nieślepej hybrydzie `plugins/classic/dwt_dct_plugin.py` względem artykułu A. K. Singha (*Multimedia Tools and Applications* 76, 2017, DOI: `10.1007/s11042-016-3514-z`):

| Zmiana względem Singh (2017) | Powód inżynierski i matematyczny |
|---|---|
| **Usunięcie kroku SVD ze ścieżki DWT-DCT-SVD** | Dla ortonormalnej DCT wartości osobliwe $C A C^T$ są identyczne z wartościami osobliwymi $A$ — krok DCT byłby matematycznie zbędny, a ekstrakcja $S_c + \alpha S_w$ wymagałaby zakazanych kluczy $U_w, V_w$ (`plugin.md` §1.4). Połączono więc dziedzinę DWT-DCT ścieżki obrazowej z regułą bitową (równ. 11–12) ścieżki tekstowej artykułu. |
| **Blokowa DCT $8\times 8$ w aproksymacji `cA` i pasmo średnie $u + v \in [3, 6]$** | Lokalny wybór średnich częstotliwości (15 współczynników/blok $\to$ 15 360 bitów pojemności) z pominięciem składowej DC i najwyższych częstotliwości usuwanych przez JPEG. |
| **Globalny wybór $N$ największych $|f|$ zamiast 1 bitu/blok** | W gładkich blokach $f \approx 0$ dawało `BER = 0,13` bez ataku; selekcja globalna (zgodna z §4.3 artykułu) zredukowała BER Profilu A do `0,0000` (`dev_journal.md` wpis 29). |
| **Dolny próg `min_change = 8.0`** | Zmiana $c$ współczynnika DCT w `cA` rozkłada się na $16\times 16$ pikseli z amplitudą $\le c/8$; poniżej $c = 4$ zaokrąglenie do `uint8` tworzy strefę martwą (w Profilu B `BER = 0,012 → 0,0017`, `dev_journal.md` wpis 30). |
| **Kalibracja `alpha = 0.21` (zamiast `0.05` z tabel SVD)** | Uzyskanie **PSNR = 40,22 dB**, **SSIM ≈ 0,985** na `src/example.png` w Profilu A. |

---

## 5. Jak aplikacja `WATERapp` weryfikuje i uwidacznia niezgodności wtyczek 1:1 (`example/`)

W katalogu `example/` opracowano dwie samodzielne wtyczki 1:1 zgodne z publikacjami naukowymi, celowo **bez naginania ich równań** do rygorystycznych progów projektu — tak, aby bramka `test_plugin.py` sama zademonstrowała swoją rolę kontrolną:

| Wtyczka w `example/` | Rodzaj schematu 1:1 | Werdykt `test_plugin.py` | Co dokładnie wykazała bramka aplikacji? |
|---|---|---|---|
| **`example/cocoa_plugin.py`** *(Tsai 2009)* | Widoczne znakowanie DWT 9/7 (CSF + NVF) + dokładna bezstanowa ekstrakcja odwrotna | **`PRZYJĘTO`** *(kod 0, 2 ostrzeżenia)* | Wszystkie 5 grup (`Plik`, `Skan statyczny`, `Rejestr`, `Kontrakt`, `Silnik` + 8 ataków) przeszły poprawnie. Bramka wyraźnie wypisała **ostrzeżenia kalibracji**: `PSNR = 30.67 dB` poza `39–41 dB` oraz `SSIM = 0.8727 < 0.95` — ostrzegając użytkownika, że jest to znak widoczny, nieporównywalny przy równej niewidoczności z wtyczkami 40 dB. |
| **`example/dwthaar_svd_plugin.py`** *(Lai & Tsai 2010)* | Pełne SVD podpasm `LH`/`HL` z kluczami $U_W^k, V_W^k$ z równania (2) | **`ODRZUCONO`** *(kod 1, FAIL w Grupie 4)* | Grupy 1–3 (`Plik`, `Skan statyczny`, `Rejestr`) oraz metryki 1:1 (`PSNR = 39.39 dB`, `BER = 0.0000`) przeszły poprawnie. W Grupie 4 (`Kontrakt`, kontrola ekstrakcji bezstanowej planu FPR) bramka **zablokowała wtyczkę** z jawnym komunikatem o zależności od macierzy $U_W, V_W$ z ładunku (`plugin.md` §1.4, §6). |

### Podsumowanie porównawcze na obrazie referencyjnym `src/example.png` (Profil A, `src/logo.png`)

| Algorytm (plik) | Status w `WATERapp` | PSNR [dB] | SSIM | `none` | `jpeg` | `gauss_noise` | `salt_pepper` | `gauss_blur` | `median` | `rotation` | `scaling` | `cropping` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`example/cocoa_plugin.py`** (1:1 widoczny, Non-Blind) | `PRZYJĘTO` (ostrzeżenia) | 30,67 | 0,8727 | 0,000 | 0,000 | 0,015 | 0,009 | 0,000 | 0,000 | 0,352 | 0,000 | 0,016 |
| **`example/dwthaar_svd_plugin.py`** (1:1 $\alpha=0{,}05$, z $U_W,V_W$) | **`ODRZUCONO`** (luka $U_W,V_W$) | 39,39 | 0,9825 | 0,000 | 0,000* | 0,000* | 0,007* | 0,438* | 0,172* | 0,372* | 0,617* | 0,001* |
| **`plugins/classic/dwt_svd_plugin.py`** (autorski Blind QIM) | **`PRZYJĘTO`** (0 ostrzeżeń) | 40,37 | 0,9562 | 0,000 | 0,150 | 0,000 | 0,191 | 0,604 | 0,489 | 0,520 | 0,538 | 0,068 |

*\*Wyniki oznaczone gwiazdką dla `example/dwthaar_svd_plugin.py` zmierzono poza silnikiem `WATERapp` z ręcznym przekazaniem kluczy $(U_W^k, V_W^k)$ z `embed()` — w tym samym protokole fałszywe klucze odwróconego logo dają na znakowanym obrazie `BER = 0,0000` (`NCC = 1,0000`), a na czystym nośniku dla losowego ładunku `BER = 0,0205` (`NCC = 0,9598`), co podważa wiarygodność pozornej odporności schematu 1:1.*

---

## 6. Podsumowanie — wnioski projektowe

1. **W `plugins/classic/dwt_plugin.py`** modyfikacje (pełna permutacja na poziom, `q = 3`, przycięcie węzła do $[f_{k_1}, f_{k_3}]$, pomijanie $\Delta \le 10^{-9}$, deterministyczny remis, dynamiczne `effective_capacity_bits()` oraz sterowalne `extraction_levels = "coarsest"`) usunęły nieokreśloności numeryczne artykułu Kundur i Hatzinakosa (1998), wyrównały PSNR do progu benchmarku i umożliwiły wykorzystanie pełnego potencjału trybu `"coarsest"` (redukcja BER po JPEG i rozmyciu o 65–77%).
2. **W `plugins/classic/dwt_svd_plugin.py`** przeprojektowanie schematu Lai i Tsaia (2010) na blokowe SVD $4\times 4$, ślepą kwantyzację QIM z nieostrą nierównością `quantized < second` i autorską kompensację obcinania bloków $8\times 8$ Haara wyeliminowało krytyczną lukę bezpieczeństwa (atak niejednoznaczności $U_W, V_W$) i umożliwiło rzetelną, ślepą weryfikację w planie FPR — jednocześnie ujawniając fundamentalną granicę samej kraty QIM wobec tłumienia amplitudy (`gaussian_blur`), co wyznacza bezpośredni kierunek dalszego rozwoju w stronę RDM.
3. **Wtyczki referencyjne 1:1 w `example/`** stanowią praktyczny dowód poprawności działania bramki `test_plugin.py`: poprawny algorytm widoczny (`cocoa_plugin.py`) zostaje przyjęty z precyzyjnym ostrzeżeniem o kalibracji, natomiast algorytm naruszający bezstanowość i zakaz danych z ładunku (`dwthaar_svd_plugin.py`) zostaje automatycznie odrzucony zanim trafi do oficjalnego benchmarku.
