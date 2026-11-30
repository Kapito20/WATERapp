# Algorytm HiDDeN (Zhu i in., ECCV 2018)

| Atrybut | Wartość w `WATERapp` |
|---|---|
| **Plik wtyczki** | `plugins/deep_learning/hidden_plugin.py` (klucz: `hidden`) |
| **Źródło naukowe** | J. Zhu, R. Kaplan, J. Johnson, L. Fei-Fei, *„HiDDeN: Hiding Data With Deep Networks”*, ECCV 2018, arXiv:1807.09937. Wagi domyślne: P. Fernandez i in., *„The Stable Signature”*, ICCV 2023 (`facebookresearch/stable_signature`, `hidden_replicate.pth`, CC-BY-NC 4.0) |
| **Domena** | Uczenie głębokie (`DL`) — sieci konwolucyjne (CNN) na kaflach obrazu RGB |
| **Typ ekstrakcji** | Ślepa (`Blind`, `is_blind = True`) |
| **Obsługiwane profile** | Wyłącznie Profil A (1024 bity) |
| **Pojemność domyślna** | 1024 bity (wagi Meta: 64 kafle $64 \times 64 \times 48$ bitów = 3072 miejsca = $1024 \times 3$ kopie; wagi własne: 16 kafli $128 \times 128 \times 64$ bity) |
| **Parametry domyślne** | `checkpoint = "hidden_replicate.pth"`, `device = "cpu"`, `strength = 1.0` |

---

## 1. Opis algorytmu na podstawie literatury — teoria i wykorzystane przekształcenia

**HiDDeN (*Hiding Data With Deep Networks*)** to przełomowa architektura znakowania oparta na **głębokich splotowych sieciach neuronowych (CNN)** trenowanych wspólnie od końca do końca (*end-to-end*). Zamiast ręcznie projektować reguły matematyczne w DCT czy DWT, trzy (lub dwie) sieci uczą się same, *gdzie* i *jak* ukryć bity w obrazie, aby przetrwały określone zniekształcenia:

1. **Koder $E_\theta(I, M)$:** sieć konwolucyjna składająca się z bloków `Conv(3×3) → BatchNorm → aktywacja` (ReLU w oryginale / GELU w wagach Meta). Wyciąga mapy cech obrazu, dołącza kanałowo przestrzennie powielony wektor wiadomości $M$ oraz sam obraz, a na wyjściu przez splot $1 \times 1$ generuje obraz oznakowany lub rezydualną mapę zmian $\Delta \in (-1, 1)$.
2. **Różniczkowalne warstwy szumu $N(\cdot)$ (wyłącznie podczas treningu):** pomiędzy koderem a dekoderem wstawia się symulowane ataki (tożsamość, kadrowanie `Crop`, przybliżona kompresja `JpegMask` / różniczkowalny JPEG, rozmycie, kwantyzacja `uint8` z estymatorem *straight-through*), wymuszając na sieci wyuczenie odpornej reprezentacji.
3. **Dekoder $D_\phi(I_{\text{noisy}})$:** ciąg 7–8 bloków konwolucyjnych sprowadzających obraz do $L$ kanałów, następnie **globalne uśrednianie przestrzenne** (`AdaptiveAvgPool2d(1)`, dzięki czemu dekoder przyjmuje kafle dowolnego rozmiaru!) oraz warstwa liniowa $L \times L$ zwracająca logity poszczególnych bitów.
4. **Dyskryminator $A_\gamma$ (w oryginale Zhu i in.):** opcjonalna sieć adwersarialna (GAN) pilnująca wizualnej nierozróżnialności obrazów oznakowanych.
5. **Mapa maskowania percepcyjnego JND (*Just Noticeable Difference*, wariant domyślny Meta):** w wagach `hidden_replicate.pth` niewidoczność zapewnia explicite psychowizualna mapa progu widoczności $\text{JND}(I)$ wyznaczana na całym obrazie $512 \times 512$ z luminancji tła (`la` — filtr uśredniający $5 \times 5$) oraz kontrastu krawędzi (`cm` — moduł gradientu Sobela):
   $$\text{JND}(I) = \frac{\text{la} + \text{cm} - 0{,}3 \cdot \min(\text{la}, \text{cm})}{255}$$
   Dzięki temu zmiany kodera $\Delta$ dodawane są według wzoru:
   $$I_w = I + \text{strength} \cdot \text{JND}(I) \cdot \Delta$$
   czyli silniej na krawędziach i w fakturach, a słabiej na gładkich powierzchniach.

---

## 2. Wady i zalety

### Zalety
* **Automatyczne uczenie reprezentacji bez ręcznej inżynierii cech:** sieć sama dopasowuje sposób modulacji pikseli RGB pod ataki obecne w zbiorze treningowym.
* **Ekstrakcja w pełni ślepa (`Blind`) i praca bezpośrednio na kolorowym RGB:** brak konieczności konwersji YCbCr (brak błędów zaokrąglenia między przestrzeniami barw) i brak wymogu posiadania oryginału.
* **Psychowizualne maskowanie JND i miękkie łączenie kopii:** mapa JND chowa perturbację w teksturach, a sumowanie logitów trzech kopii bitów (miękkie głosowanie) wyraźnie obniża BER w porównaniu z twardym głosowaniem większościowym (np. przy `strength = 1.5`: BER spada z 0,056 do 0,031).
* **Niezależność architektury dekodera od rozmiaru kafla:** warstwa `AdaptiveAvgPool2d(1)` pozwala uruchomić model wytrenowany na $256 \times 256$ także na kaflach $64 \times 64$ bez zmiany wag.

### Wady
* **Gorszy kompromis PSNR–BER przy 40 dB i 1024 bitach niż metody klasyczne:** w przeciwieństwie do artykułu (30 bitów na $128 \times 128$, gęstość $0{,}0018$ bitu/piksel), Profil A wymaga ponad dwukrotnie większej gęstości ($0{,}0039$ bitu/piksel). Zmusza to do cięcia obrazu na małe kafle $64 \times 64$, co czterokrotnie zmniejsza obszar uśredniania dekodera — przy kalibracji 40 dB (`strength = 1.0`) BER bez ataku wynosi **0,037** na `src/example.png` (i średnio 0,086 na 100 obrazach BOWS2 oraz 0,115 na zbiorze `classic`), więc przy 40 dB nie przechodzi progu bazowego `BER ≤ 0,01` (dopiero przy `strength = 2.0` i PSNR ≈ 34,1 dB).
* **Słaba odporność na ataki przy kalibracji 40 dB:** na 100 obrazach BOWS2 BER po JPEG, filtracji, obrocie i skalowaniu wynosi 0,30–0,38; obrót dodatkowo rozsuwa siatkę kafli $64 \times 64$.
* **Brak obsługi Profilu B:** 4096 bitów wymagałoby kafli $32 \times 32$, dla których BER bez ataku sięga 0,30 przy 40 dB.
* **Wysoki koszt obliczeniowy i zależność od ciężkich wag zewnętrznych:** inferencja na CPU trwa ok. 270 ms (`embed`) i 395 ms (`extract`) — o rzędy wielkości dłużej niż metody klasyczne; ponadto domyślny plik `hidden_replicate.pth` (5,5 MB, licencja CC-BY-NC 4.0) wymaga ręcznego pobrania spoza repozytorium.
* **Trudny i kosztowny własny trening:** próba własnego treningu `hidden64.pt` (400 epok, 10,7 h na GPU RTX 3050) zakończyła się wynikiem negatywnym (BER ≈ 0,29 bez ataku).

---

## 3. Algorytm — etapy, kroki i pseudokod

> **Intuicja dla licealisty:** Zamiast ręcznego wzoru matematycznego mamy dwie wytrenowane sieci neuronowe: **Koder** (artystę ukrywającego kod) i **Dekoder** (detektywa odczytującego kod). Ponieważ sieć Meta potrafi ukryć naraz 48 bitów w jednym kafelku, tniemy zdjęcie $512 \times 512$ na **64 mniejsze kafelki $64 \times 64$**. To daje $64 \times 48 = 3072$ miejsca — dokładnie tyle, żeby nasz 1024-bitowy znak zapisać aż **trzy razy** w różnych częściach zdjęcia! Zanim Koder naniesie poprawki, liczymy „mapę wrażliwości oka” (JND): gdzie zdjęcie jest gładkie jak niebo, mapa każe sieci malować ledwo widocznie; gdzie są liście czy włosy — pozwala na mocniejszy sygnał. Przy odczycie Dekoder ogląda każdy z 64 kafelków i dla każdej z 3 kopii bitu podaje nie tylko decyzję, ale i swoją *pewność* (liczbę ujemną dla `0`, dodatnią dla `1`). Sumujemy trzy pewności i znak sumy daje ostateczny bit!

*(Poniżej opisano domyślny wariant produkcyjny z wagami Meta `hidden_replicate.pth`; alternatywny wariant własny `hidden64.pt` działa analogicznie na 16 kaflach $128 \times 128$ po 64 bity bez mapy JND i bez powielania kopii.)*

### 3.1. Znakowanie (osadzanie — `embed`)

* **Etap 1 — Wczytanie i zamrożenie wag (jednorazowo przy starcie wtyczki):**
  1. Wczytaj bezpiecznie (`weights_only = True`) checkpoint `hidden_replicate.pth`, sprawdź zgodność jego parametrów architektury i przełącz koder oraz dekoder w tryb ewaluacji (`eval`, bez liczenia gradientów).
* **Etap 2 — Przygotowanie obrazu, mapy JND i 3 kopii ładunku:**
  1. Przeskaluj piksele RGB z `[0, 255]` do `[0, 1]`.
  2. Na **całym** obrazie $512 \times 512$ oblicz psychowizualną mapę `JND(I)` (z jasności tła $5 \times 5$ i gradientu krawędzi Sobela), aby uniknąć sztucznych krawędzi na brzegach kafelków.
  3. Podziel zarówno obraz, jak i mapę JND na **64 kafelki $64 \times 64$** (siatka $8 \times 8$ wiersz po wierszu) i znormalizuj obraz statystykami ImageNet.
  4. Przytnij/dopełnij ładunek do 1024 bitów, powtórz go **3 razy** (razem 3072 miejsca), zamień bity `{0, 1}` na bipolarne `{-1, +1}` i potnij na 64 paczki po 48 wartości (po jednej paczce na kafel).
* **Etap 3 — Przejście przez sieć Kodera (w `torch.no_grad()`):**
  1. Przepuść wszystkie 64 kafelki razem z ich 48-elementowymi wiadomościami przez `MetaEncoder`, otrzymując dla każdego kafelka rezydualną mapę zmian `delta` w zakresie `(-1, 1)`.
  2. Dodaj zmiany ważone mapą JND i siłą `strength`: `kafel_znakowany = kafel_norm + strength * JND_kafel * delta`.
* **Etap 4 — Złożenie obrazu i denormalizacja:**
  1. Cofnij normalizację ImageNet, złóż 64 kafelki z powrotem w obraz RGB $512 \times 512$, pomnóż przez `255`, przytnij do `[0, 255]` i zaokrąglij do `uint8`.

```text
ALGORYTM ZNAKOWANIE_HIDDEN_META(obraz_RGB[512x512x3], bity[0..N-1], strength=1.0)
WEJŚCIE:  obraz_RGB (0..255), wektor bitów bity ∈ {0, 1}
WYJŚCIE:  obraz_znakowany[512x512x3]

ETAP 1: Przygotowanie ładunku (3 kopie)
  1. wektor1024 ← pierwsze 1024 bity z bity (krótszy dopełnij zerami)
  2. miejsca[0..3071] ← [wektor1024, wektor1024, wektor1024]   // 3 odległe kopie
  3. wiadomości[0..63][0..47] ← zamień miejsca na {-1, +1} i podziel na 64 paczki po 48

ETAP 2: Mapa JND i podział na kafelki
  4. obraz_01 ← obraz_RGB / 255.0
  5. mapa_JND ← oblicz_JND(obraz_01)                            // na całym 512x512!
  6. kafle_JND[0..63] ← potnij mapa_JND na 64 kafle 64x64
  7. kafle_norm[0..63] ← potnij obraz_01 na 64 kafle 64x64 i znormalizuj (ImageNet)

ETAP 3: Inferencja sieci Kodera (bez uczenia / bez gradientów)
  8. delta[0..63] ← MetaEncoder(kafle_norm, wiadomości)         // wartości w (-1, 1)
  9. kafle_nowe ← kafle_norm + strength * kafle_JND * delta

ETAP 4: Złożenie obrazu
 10. kafle_01 ← cofnij normalizację ImageNet(kafle_nowe)
 11. obraz_znakowany ← złóż 64 kafle w 512x512x3, pomnóż przez 255
 12. ZWRÓĆ przytnij_i_zaokrąglij_uint8(obraz_znakowany, 0, 255)
```

### 3.2. Ekstrakcja (odczyt — `extract`)

* **Etap 1 — Podział i normalizacja:**
  1. Przeskaluj badany obraz RGB do `[0, 1]`, potnij go na 64 kafelki $64 \times 64$ i znormalizuj statystykami ImageNet (mapa JND i oryginalny obraz nie są potrzebne!).
* **Etap 2 — Przejście przez sieć Dekodera:**
  1. Przepuść wszystkie 64 kafelki przez `MetaDecoder` (w `torch.no_grad()`), uzyskując 64 wektory po 48 liczb rzeczywistych (logitów) — łącznie 3072 wartości.
* **Etap 3 — Miękkie łączenie 3 kopii (suma logitów):**
  1. Ułóż 3072 logity jako 3 wiersze po 1024 liczby (odpowiadające 3 kopiom znaku).
  2. Dla każdej pozycji `j` z `0..1023` zsumuj 3 odpowiadające jej logity:
     * suma $> 0 \to$ bit **`1`**,
     * suma $\le 0 \to$ bit **`0`**.
  3. Zwróć żądaną długość `expected_length` (dla wartości $> 1024$ dopełniając zerami).

```text
ALGORYTM EKSTRAKCJA_HIDDEN_META(obraz_RGB[512x512x3], expected_length)
WEJŚCIE:  obraz_RGB (potencjalnie po ataku), expected_length
WYJŚCIE:  odczytane[0..expected_length-1] ∈ {0, 1}

ETAP 1: Przygotowanie kafli
  1. obraz_01 ← obraz_RGB / 255.0
  2. kafle_norm[0..63] ← potnij obraz_01 na 64 kafle 64x64 i znormalizuj (ImageNet)

ETAP 2: Inferencja sieci Dekodera
  3. logity[0..3071] ← spłaszcz( MetaDecoder(kafle_norm) )

ETAP 3: Miękkie głosowanie trzech kopii
  4. odczytane ← tablica zer o długości expected_length
  5. M ← min(expected_length, 1024)
  6. DLA j = 0 .. M - 1:
       suma ← logity[j] + logity[j + 1024] + logity[j + 2048]
       odczytane[j] ← 1 JEŻELI suma > 0 INACZEJ 0

  7. ZWRÓĆ odczytane
```

---

## 4. Decyzje projektowe

1. **Dwuetapowy proces wdrożenia:**
   * *Własny trening (`hidden64.pt`):* 16 kafli $128 \times 128 \times 64$ bity na 8000 obrazach treningowych + 1000 walidacyjnych COCO (400 epok, 10,7 h na RTX 3050, AMP float16) zakończył się wynikiem negatywnym (BER ≈ 0,29 bez ataku). Wagi zachowano w repozytorium jako wariant alternatywny i rzetelny wynik negatywny.
   * *Adaptacja gotowych wag Meta (`hidden_replicate.pth`):* wybrano oficjalną replikację HiDDeN (48 bitów/kafel), przepisując klasy `MetaEncoder`, `MetaDecoder` i `jnd_heatmap` w pliku wtyczki (zero zależności od zewnętrznych repozytoriów).
2. **Kafelkowanie $64 \times 64$ z potrójną redundancją i miękkim sumowaniem logitów:** jest to jedyny podział $512 \times 512$ mieszczący 1024 bity ($64 \times 48 = 3072$ miejsca); trzy kopie każdego bitu trafiają do odległych kafli, a miękka suma logitów obniżyła BER prawie o połowę względem twardego głosowania.
3. **Mapa JND liczona globalnie na całym obrazie $512 \times 512$:** obliczanie JND osobno na kaflach tworzyło sztuczne krawędzie przy dopełnianiu zerami i zawyżało gradient Sobela.
4. **Kalibracja `strength = 1.0` do wspólnego PSNR ≈ 40 dB:** na `src/example.png` daje to **PSNR = 40,14 dB** (SSIM = 0,9496, BER = 0,037; przy kalibracji, na wcześniejszym logo: 1,0 → 40,05 dB i BER 0,043, 1,25 → 38,13 dB i 0,027, 1,5 → 36,55 dB i 0,0127, 2,0 → 34,12 dB i 0,0039). Próg BER $\le 0{,}01$ osiąga dopiero `strength = 2.0`. Domyślnie przyjęto `strength = 1.0`, aby porównanie odbywało się przy równej jakości obrazu, a wyniki wtyczki DL raportuje się osobno.
5. **Bezpieczeństwo, licencja i brak importu `torch` dla metod klasycznych:** wagi wczytywane są jednorazowo w `__init__()` przez `torch.load(..., weights_only=True)` z `safe_globals([argparse.Namespace])` (wymaga `torch >= 2.5`) i ścisłą walidacją metadanych checkpointu. Plik `hidden_replicate.pth` nie jest częścią repozytorium MIT (licencja CC-BY-NC 4.0) — weryfikowany jest sumą SHA-256 z `README.md`.

---

## 5. Ocena

### 5.1. Wyniki liczbowe (100 obrazów BOWS2, Profil A)

Źródło: sesje `bows100_A_compare_all7_logo` i `bows100_A_fpr_all7_rand42`. W nawiasach kwadratowych 95% CI średniej. Kolumny oznaczone gwiazdką to pomiar uzupełniający tym samym silnikiem, zbiorem, logo i atakami; FPR z ładunkiem `random` (seed 42).

| Metryka | `strength = 1.0` | `strength = 2.0`* |
|---|---|---|
| **PSNR osadzenia [dB]** (średnia ± SD [95% CI]; min–max) | 40,28 ± 2,48 [39,79; 40,77]; 36,56–47,29 | 34,33 ± 2,48 [33,84; 34,82]; 30,77–41,62 |
| **SSIM osadzenia** (średnia ± SD [95% CI]) | 0,9819 ± 0,0107 [0,9798; 0,9841] | 0,9381 ± 0,0280 [0,9325; 0,9436] |
| **BER bez ataku** (średnia) | 0,0858 (maks. 0,3457) | 0,0088 (maks. 0,1670) |
| **Obrazy spełniające progi bez ataku** | 1/100 | 0/100 |
| **Średni BER po 8 atakach klasycznych** [95% CI] | 0,263 [0,252; 0,274] | 0,153 [0,143; 0,163] |
| **Najmniejszy BER (3 ataki)** | szum σ = 5 – 0,100; wycięcie 10% – 0,104; sól i pieprz 1% – 0,193 | wycięcie 10% – 0,012; szum σ = 5 – 0,015; sól i pieprz 1% – 0,068 |
| **Największy BER (3 ataki)** | skala 0,5 – 0,382; obrót 5° – 0,356; JPEG 75 – 0,336 | skala 0,5 – 0,297; mediana 3 – 0,235; obrót 5° – 0,234 |
| **BER po atakach DL** (`dl_regen` / `dl_adv`) | 0,476 / 0,098 | 0,462 / 0,010 |
| **Fałszywe alarmy, $\tau = 0{,}15$** (ładunek `random`) | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,500 | 0/100 (górna granica Wilsona 95%: 0,037); średni BER 0,500 |
| **Średni czas `embed` / `extract` [ms]** (CPU) | 270,2 / 394,8 | 252,5 / 337,8 |

### 5.2. Ocena i wnioski

* **Niedostrzegalność (jakość wizualna i działanie mapy JND):** przy `strength = 1.0` średnio 40,28 dB i SSIM 0,9819; rozrzut 36,56–47,29 dB wynika z mapy JND, która dopuszcza większe zmiany w teksturach (korelacja rang PSNR z gradientem −0,93). Przy `strength = 2.0` PSNR spada do 34,33 dB, poniżej progu 38 dB na 89 obrazach, choć BER bez ataku (średnio 0,0088) spełnia próg 0,01 na 82 obrazach.
* **Odporność na ataki sygnałowe, geometryczne i DL:** przy 40 dB BER bez ataku wynosi 0,0858 i tylko 1 obraz spełnia wszystkie progi, więc ocena odporności opiera się na samym BER i NCC. Metoda nie wygrywa w żadnej kategorii sygnałowej, ale jako jedyna zachowuje część znaku po obrocie o 5° (0,356 wobec 0,475–0,520 metod klasycznych; przy `strength = 2.0` 0,234). Atak adwersarialny prawie jej nie szkodzi (0,098), a regeneracja neuronowa usuwa znak (0,476).
* **Zestawienie podejścia głębokiego (DL) z metodami klasycznymi przy 1024 bitach:** średni BER po atakach klasycznych 0,263 przy 40 dB jest gorszy niż w DCT-STDM (0,217) i DWT-DCT (0,156). Podwojenie siły obniża go do 0,153, lecz kosztem ok. 6 dB, czyli poza porównaniem przy równej jakości. Czas na CPU jest co najmniej 10 razy dłuższy niż metod klasycznych.
* **Werdykt:** sieć trenowana na krótki ładunek nie przenosi się bez strat na 1024 bity w 64 małych kaflach. Jej zaletą jest częściowa odporność geometryczna; do rankingu przy 40 dB wnosi głównie punkt odniesienia dla metod DL.

---

## 6. Odwołania wewnętrzne repozytorium

Dodatek D3: `docs/d3_HiDDeN.md` (trening własny `training/train_hidden.py`, miękkie łączenie kopii §3.3); osobne raportowanie DL: `agents/project_rules/01_PROJECT_ASSUMPTIONS.md` §4.6; pomiar `strength = 2.0` na 100 obrazach: wpis `logs/dev_journal.md` z 2026-11-30; zestawienie: `docs/dokumentacja.md` §4.8 i §8.8.
