# Dodatek D3: dostosowanie HiDDeN do WATERapp

Dokument opisuje, jak metoda HiDDeN (Zhu i in., ECCV 2018) trafiła do aplikacji jako wtyczka `hidden` (`plugins/deep_learning/hidden_plugin.py`). Prace przebiegły w dwóch etapach. Najpierw powstał własny trening wariantu HiDDeN-64, który dał wynik negatywny. Potem do aplikacji dostosowano gotowe wagi Meta.

Liczby pochodzą z wpisów `logs/dev_journal.md` z 19–20 listopada 2026 r., z wyjścia `test.py` oraz z sesji `workspace/saved/classic_A_hidden/`. Skrypty diagnostyczne były jednorazowe i nie trafiły do repozytorium; ich wyniki zapisano w dzienniku.

## Podsumowanie

- Wtyczka spełnia kontrakt aplikacji: `embed()` i `extract()` na `np.ndarray`, jedyne I/O to jednorazowe `torch.load` w `__init__()`, inferencja w `torch.no_grad()`, ekstrakcja ślepa, determinizm na CPU. Działa w CLI i GUI.
- Własny trening HiDDeN-64 (400 epok, 10,7 h na RTX 3050) zakończył się BER bez ataku ≈ 0,29. Wagi `hidden64.pt` zostały w repozytorium jako udokumentowana próba i wariant alternatywny.
- Domyślne są gotowe wagi Meta `hidden_replicate.pth` (48 bitów na obraz). Profil A uzyskano przez 64 kafle 64x64 i trzykrotny zapis każdego bitu.
- Przy PSNR ≈ 40 dB (kalibracja wspólna z metodami klasycznymi) BER bez ataku wynosi 0,043 na `src/example.png` z logo oraz 0,125 średnio na 5 obrazach USC-SIPI z ładunkiem losowym. BER ≤ 0,01 daje dopiero `strength = 2.0` przy 34,1 dB.
- Obsługiwany jest wyłącznie profil A.

## 1. Wymagania aplikacji a artykuł

| Cecha | Artykuł HiDDeN | Wymaganie WATERapp |
|---|---|---|
| Obraz | 128x128 | 512x512 RGB (`ImageManager`) |
| Wiadomość | L = 30 bitów na obraz | profil A: 1024 bity (logo 32x32) |
| Gęstość ładunku | 30 / 128² ≈ 0,0018 bitu na piksel | 1024 / 512² ≈ 0,0039 bitu na piksel |
| Jakość | brak wspólnej kalibracji | PSNR 40 ± 1 dB, jak dla metod klasycznych |
| Odczyt bez ataku | – | BER ≤ 0,01 (`test.py`) |
| Kod | – | `embed`/`extract` bez I/O, wyjście `np.clip(np.round(img), 0, 255).astype(np.uint8)` |

Z tabeli wynikają dwa warunki. Obraz 512x512 trzeba dzielić na kafle, a ładunek jest ponad dwa razy gęstszy niż w artykule.

## 2. Etap 1: własny trening HiDDeN-64

### 2.1. Projekt wariantu

- **Układ:** 16 kafli 128x128 × L = 64 bity = 1024 bity. Bity `[64·k, 64·(k+1))` trafiają do kafla `k` w kolejności rastrowej.
- **Architektura (dodatek A artykułu):**
  - koder: 4 bloki Conv-BN-ReLU (64 kanały), złączenie cech z wiadomością powieloną przestrzennie i z obrazem, blok Conv-BN-ReLU, splot 1x1 do 3 kanałów;
  - dekoder: 7 bloków, blok do L kanałów, średnia przestrzenna, `Linear(L, L)`;
  - dyskryminator: 3 bloki.
- **Trening:**
  - funkcja straty `L = L_M + 0,7·L_I + 0,001·L_G`;
  - Adam z lr = 1e-3, batch 12, 400 epok.
- **Warstwy szumu:** kwantyzacja do `uint8` z estymatorem straight-through stosowana zawsze, a potem losowo `Identity`, `JpegMask` (5×5 współczynników DCT w Y, 3×3 w U i V) albo `Crop` (p = 0,035, czyli wycinek 24x24 z kafla 128x128).
- **Odstępstwa od artykułu:**
  - L = 64 zamiast 30;
  - RGB w [−1, 1] zamiast YUV, bo konwersję barw wykonuje `ImageManager`;
  - losowe wycinki 128x128 zamiast skalowania obrazów;
  - 8000 obrazów treningowych i 1000 walidacyjnych zamiast 10 000 i 1000;
  - dyskryminator z jednym logitem i BCE.
- **Jedno źródło architektury:** `training/train_hidden.py` importuje klasy `Encoder` i `Decoder` z pliku wtyczki.

### 2.2. Dane i środowisko

- **Dane:** 9000 obrazów COCO train2017 (1,4 GB) wybranych deterministycznie: sortowanie po `id`, `np.random.default_rng(42).permutation(118287)`, pierwsze 9000. Podział: permutacja z ziarnem 42, ostatnie 1000 obrazów to walidacja.
- **CPU:** torch w wersji CPU przetwarzał 5,7 obrazu/s, czyli około 2 doby na 100 epok. Trening przeniesiono na GPU RTX 3050 8 GB z torch CUDA.
- **Mieszana precyzja:** krok kodera z dekoderem w fp32 trwał 238 ms. Po włączeniu autocast float16 z `GradScaler` dla przejść sieci pełny krok z dyskryminatorem trwa 139 ms, czyli około 93 s na epokę. Kwantyzacja, JpegMask, straty i walidacja zostały w float32.
- **Odrzucone przyspieszenia:**
  - bf16, bo jego precyzja (≈ 0,004 przy 1,0) jest rzędu zmiany obrazu przy 40 dB;
  - `channels_last`, bo był wolniejszy.
- **Wznawianie:** po każdej epoce skrypt zapisuje pełny stan do `hidden64_state.pt`: sieci, optymalizatory, skalery i generatory losowe. Opcja `--resume` kontynuuje od ostatniej ukończonej epoki.

### 2.3. Przebieg treningu

Walidacja na 1000 obrazach (środkowe wycinki 128x128, stała wiadomość z ziarna):

| Epoka | BER Identity | BER JpegMask | BER Crop | PSNR [dB] |
|---|---|---|---|---|
| 1 | 0,489 | 0,489 | 0,492 | 26,8 |
| 10 | 0,462 | 0,461 | 0,465 | 32,1 |
| 30 | 0,453 | 0,454 | 0,455 | 36,2 |
| 40 | 0,408 | 0,417 | 0,418 | 34,8 |
| 100 | 0,341 | 0,343 | 0,352 | 35,4 |
| 150 | 0,313 | 0,325 | 0,328 | 35,6 |
| 245 | 0,297 | 0,310 | 0,317 | 35,9 |
| 300 | 0,295 | 0,306 | 0,315 | 36,1 |
| 400 | 0,293 | 0,307 | 0,318 | 35,6 |

Przebieg miał trzy fazy:

1. Do około 30. epoki BER stał w pobliżu 0,45–0,49, czyli niewiele lepiej niż losowe zgadywanie (0,5). W tym czasie koder uczył się odtwarzać nośnik, co widać po wzroście PSNR.
2. Między 30. a 100. epoką BER spadł do 0,341.
3. Od około 245. epoki BER praktycznie przestał się zmieniać (około 0,00005 na epokę).

Łączny czas epok wyniósł 10,7 h, z trzema wznowieniami po epokach 10, 165 i 245.

### 2.4. Diagnostyka

| Hipoteza | Test | Wynik | Wniosek |
|---|---|---|---|
| Start spowalniają mieszanka warstw, kwantyzacja STE albo AMP | 1500 kroków, 2000 obrazów, tylko Identity; warianty bez STE i bez AMP | BER 0,470; bez STE 0,501; fp32 0,470 | różnice mieszczą się w rozrzucie jednego ziarna |
| Strata obrazu blokuje naukę wiadomości | λ_I = λ_G = 0 | 0,434 po 200 krokach, potem bez zmian; wyjście kodera poza [−1, 1] (L_I = 3,07) | kwantyzacja obcina sygnał, test nierozstrzygający |
| Koder bez połączenia rezydualnego musi odtwarzać obraz | `I_en = I_co + E(·)`, 1500 kroków | Identity 0,493 (bazowo 0,470); mieszanka warstw 0,491; bez L_I trening rozbieżny (L_I = 30,8) | hipoteza odrzucona |
| Crop (wycinek 24x24) ogranicza odczyt całego kafla | dotrenowanie wag z epoki 400 przez 10 epok bez Crop | Identity 0,293 → 0,282, JpegMask 0,307 → 0,287, Crop 0,318 → 0,372 | hipoteza odrzucona: poprawa około 0,001 na epokę |
| Znak jest za słaby | `strength` 0,1 / 0,6 / 1,0 / 2,0 / 3,0 na wagach z epoki 400 | PSNR 54,2 / 39,7 / 35,3 / 29,5 / 26,1 dB; BER (logo) 0,366 / 0,164 / 0,156 / 0,169 / 0,178 | wzmocnienie nie obniża BER |

### 2.5. Wynik etapu 1

- **Walidacja po epoce 400:** BER Identity 0,293, JpegMask 0,307, Crop 0,318, PSNR 35,6 dB.
- **`test.py --profile A`:** PSNR 35,31 dB, SSIM 0,913, BER 0,156 z logo, NIEZALICZONO.
- **Ładunek losowy na `src/example.png`:** BER 0,276. Logo ma 59% jedynek i skorelowane bity, więc zaniża BER.
- **Przyczyna:** nie została ustalona jednoznacznie. Wykluczono kwantyzację, AMP, warstwę Crop i brak połączenia rezydualnego. Pozostaje połączenie dwukrotnie większej gęstości ładunku z wymaganiem odporności i powolnej optymalizacji.
- **Decyzja:** dalsze próby (większa sieć, harmonogram lr, dłuższy trening) wykraczają poza zakres „bez strojenia hiperparametrów” (`aplikacja.md` §2 D3) i każda kosztowałaby kilka do kilkunastu godzin. Etap 1 zamknięto jako wynik negatywny.

## 3. Etap 2: gotowe wagi

### 3.1. Przegląd dostępnych modeli

| Model | Pojemność | Uwagi |
|---|---|---|
| HiDDeN „replicate” (Meta, repozytorium stable_signature) | 48 bitów na obraz 256x256 | ta sama metoda; licencja CC-BY-NC 4.0 |
| MBRS (Jia i in., ACM MM 2021) | nazwa wag `MBRS_256_m256` sugeruje 256 bitów na 256x256 (niepotwierdzone) | inna metoda, rozwinięcie HiDDeN |
| TrustMark, WAM, Video Seal | 100 / 32 / 256 bitów na obraz | inne metody |

Wybrano wagi Meta, bo pozwalają pozostać przy metodzie HiDDeN.

### 3.2. Charakterystyka wag Meta

Dane odczytane z parametrów zapisanych w checkpoincie:

- **Plik:** `hidden_replicate.pth`, 5 737 317 B, SHA-256 `5a83d4d5c85f6d58abef7d1083d559dae1eb9171bf63ca0e0c13016fd4741443`.
- **Trening:** obrazy 256x256 z COCO train2014, L = 48.
- **Architektura:**
  - koder: 4 bloki, 64 kanały, tanh na wyjściu;
  - dekoder: 8 bloków, 64 kanały;
  - bloki Conv-BN(eps = 1e-3)-GELU.
- **Funkcja straty:** BCE dla wiadomości ±1, bez straty obrazu (λ_I = 0).
- **Optymalizacja:** Lamb z lr = 2e-2 i harmonogramem cosinusowym, 300 epok, batch 16 × 8 GPU.
- **Augmentacje:** crop, resize i JPEG z prawdopodobieństwem 1.
- **Normalizacja wejścia:** statystyki ImageNet.
- **Niewidoczność znaku:** zapewnia mnożnik JND przy osadzaniu: `I_w = I + s_w · JND(I) · Δ`, gdzie Δ to wyjście kodera. Notatnik demonstracyjny Meta używa JND z `s_w = 1,5`.

### 3.3. Dopasowanie do profilu A

**Rozmiar kafla.** Model niesie 48 bitów na kafel niezależnie od jego rozmiaru, ale mniejszy kafel to mniej pikseli do uśrednienia w dekoderze. Pomiar przy JND, `s_w = 1,5`, średnio na `src/example.png` i 5 obrazach USC-SIPI:

| Kafel | Miejsc na bity | PSNR [dB] | Surowy BER na kafel |
|---|---|---|---|
| 256x256 | 192 | 37,41 | 0,048 |
| 128x128 | 768 | 37,35 | 0,068 |
| 64x64 | 3072 | 37,28 | 0,148 |

Tylko kafle 64x64 mieszczą 1024 bity: 64 kafle × 48 bitów = 3072 miejsca, czyli każdy bit zapisany 3 razy. Kopia `r` zajmuje miejsca `[1024·r, 1024·(r+1))`, a miejsce `s` leży w kaflu `s // 48` w kolejności rastrowej. Dzięki temu trzy kopie bitu trafiają do odległych kafli.

**Łączenie kopii.** Porównano głosowanie twarde (większość z trzech decyzji) z miękkim (znak sumy logitów). Kod źródłowy Meta łączy kopie miękko (parametr `redundancy`), a ten sam sposób daje niższy BER:

| `s_w` | Głosowanie twarde | Suma logitów |
|---|---|---|
| 1,0 | 0,151 | 0,109 |
| 1,5 | 0,056 | 0,031 |
| 2,0 | 0,019 | 0,009 |

**Test wykonalności.** Głosowanie twarde, ładunek losowy, średnie dla 6 obrazów:

| Tryb | `s_w` | PSNR [dB] | SSIM | BER (1024 bity) | BER po JPEG Q90 | BER po JPEG Q50 |
|---|---|---|---|---|---|---|
| JND | 1,0 | 40,83 | 0,977 | 0,151 | 0,319 | 0,427 |
| JND | 1,5 | 37,26 | 0,953 | 0,056 | 0,206 | 0,385 |
| JND | 2,0 | 34,82 | 0,928 | 0,019 | 0,129 | 0,329 |
| JND | 2,5 | 32,89 | 0,898 | 0,006 | – | – |
| JND | 3,0 | 31,32 | 0,867 | 0,003 | 0,041 | 0,236 |
| bez JND | 0,2 | 28,12 | 0,676 | 0,0002 | 0,005 | 0,091 |

Tryb bez JND daje niski BER kosztem nieakceptowalnej jakości obrazu, dlatego wtyczka stosuje JND.

**Profil B.** 4096 bitów wymaga kafli 32x32: 256 × 48 = 12 288 miejsc, czyli zapis ×3. Przy 40,7 dB BER wynosi 0,298, a przy 28,7 dB nadal 0,024 (najgorszy obraz 0,042). Profil B nie jest deklarowany.

## 4. Integracja z aplikacją

- **Jedna wtyczka, dwa warianty.** Wariant wybiera zawartość pliku wskazanego parametrem `checkpoint`:
  - klucze `encoder_decoder` i `params` oznaczają wagi Meta (`MetaHidden48Codec`);
  - klucz `meta` oznacza wagi własne (`Hidden64Codec`).
- **Architektura Meta przepisana w pliku wtyczki** (`MetaEncoder`, `MetaDecoder`, `jnd_heatmap`), bez importu zewnętrznego repozytorium. Nazwy atrybutów odpowiadają kluczom `state_dict` Meta, więc wagi ładują się ściśle (`load_state_dict` bez pominięć).
- **Bezpieczne wczytanie.** Checkpoint Meta przechowuje parametry treningu jako `argparse.Namespace`. `torch.load(..., weights_only=True)` działa w kontekście `torch.serialization.safe_globals([argparse.Namespace])`, który dopuszcza tylko tę klasę i nie wykonuje dowolnego kodu z pliku. Ta funkcja wymaga torch ≥ 2.5, stąd zmiana w `requirements.txt`.
- **Walidacja.** `__init__()` porównuje parametry treningu (`num_bits`, `redundancy`, głębokości, kanały, `use_tanh`) z oczekiwaniami. Niezgodność zgłasza `ValueError`, a brak pliku `FileNotFoundError` z instrukcją pobrania. Wtyczka nie działa po cichu na losowych wagach.
- **Mapa JND liczona na całym obrazie 512x512,** a nie na kaflach, bo dopełnienie zerami na brzegach kafla tworzy sztuczne krawędzie i zawyża gradient Sobela.
- **Kontrakt:**
  - wyjście `embed()` kończy się `clip/round/uint8`;
  - `extract()` zwraca 1024 bity i dopełnia zerami do `expected_length`;
  - `reference_image` jest ignorowany;
  - obliczenia w float32.
- **Licencja.** Wagi Meta są objęte CC-BY-NC 4.0, a repozytorium licencją MIT. Plik `hidden_replicate.pth` nie trafia więc do repozytorium (`*.pth` w `.gitignore`). Użytkownik pobiera go według `README.md` i sprawdza SHA-256. W repozytorium zostaje tylko `hidden64.pt`.

## 5. Kalibracja siły

Wartości z `test.py --profile A`, `src/example.png` z logo, wtyczka z sumą logitów:

| Wagi | `strength` | PSNR [dB] | SSIM | BER | `test.py` |
|---|---|---|---|---|---|
| Meta | **1,0 (domyślna)** | 40,05 | 0,944 | 0,043 | NIEZALICZONO |
| Meta | 1,25 | 38,13 | 0,928 | 0,027 | NIEZALICZONO |
| Meta | 1,5 | 36,55 | 0,910 | 0,013 | NIEZALICZONO |
| Meta | 2,0 | 34,12 | 0,880 | 0,004 | ZALICZONO |
| Meta | 2,5 | 32,22 | 0,848 | 0,003 | ZALICZONO |
| własne | 0,6 | 39,65 | 0,948 | 0,164 | NIEZALICZONO |
| własne | 1,0 | 35,31 | 0,913 | 0,156 | NIEZALICZONO |

Domyślne `strength = 1.0` wybrano tak, aby porównanie z metodami klasycznymi odbywało się przy równym PSNR (decyzja użytkownika), mimo że BER przekracza 0,01, a SSIM spada poniżej 0,95. Wariant `strength = 2.0` jest opisany jako ustawienie, przy którym znak daje się odczytać bez ataku. Czas na CPU przy domyślnych parametrach: `embed()` 256 ms, `extract()` 338 ms.

## 6. Weryfikacja

| Sprawdzenie | Wynik |
|---|---|
| `test.py --plugin plugins/deep_learning/hidden_plugin.py --profile A` | wszystkie punkty kontraktu OK (kształty, typy, brak modyfikacji wejścia, determinizm, ekstrakcja bez stanu, ignorowanie `reference_image`); BER 0,043 > 0,01 |
| `test.py ... --param checkpoint=hidden64.pt` | wagi własne działają w tej samej wtyczce |
| `test.py ... --param checkpoint=brak.pth` | `FileNotFoundError` z instrukcją pobrania |
| `python agents/tool/check_plugins.py --calibration` | wtyczki klasyczne 5/5 |
| `pytest tests/` | 133 passed |
| `python -m cli.cli_app plugins` | `hidden`, `HiDDeN_Zhu2018`, DL, RGB, Profile_A, 1024 bity |
| GUI (`streamlit run gui/app.py`) | `/_stcore/health` zwraca `ok`, `engine.discover_plugins()` zawiera `hidden` |
| `pre-commit run`, `python agents/tool/check_docs.py` | OK |

## 7. Wyniki w benchmarku

`python -m cli.cli_app benchmark workspace/datasets/classic -p hidden` z 8 atakami o parametrach domyślnych, ładunek `random:seed=42`, 5 obrazów USC-SIPI, sesja `workspace/saved/classic_A_hidden/` (45 wierszy). PSNR 40,97 ± 1,52 dB, SSIM 0,982 ± 0,007.

| Atak | BER (średnia ± odch. std.) | NCC |
|---|---|---|
| none | 0,125 ± 0,020 | 0,873 |
| cropping | 0,145 ± 0,024 | 0,854 |
| gaussian_noise | 0,204 ± 0,031 | 0,788 |
| salt_pepper | 0,295 ± 0,038 | 0,705 |
| gaussian_blur | 0,329 ± 0,023 | 0,679 |
| median | 0,350 ± 0,036 | 0,659 |
| jpeg | 0,356 ± 0,031 | 0,658 |
| rotation | 0,380 ± 0,032 | 0,636 |
| scaling | 0,390 ± 0,032 | 0,624 |

Wyniki HiDDeN raportuje się osobno od metod klasycznych (`01_PROJECT_ASSUMPTIONS.md` §4.6).

## 8. Ograniczenia i wnioski

- **Przy 40 dB** i 1024 bitach na obrazie 512x512 HiDDeN nie osiąga BER ≤ 0,01 nawet bez ataku. Próg spełnia dopiero `strength = 2.0` (34,1 dB).
- **Odporność na ataki jest słaba.** Najlepiej wypada `cropping`: domyślny wariant zeruje brzeg obejmujący 10% powierzchni bez przesuwania treści, więc kafle wewnętrzne zachowują swoje bity. Filtracja, JPEG, skalowanie (zmniejszenie i powrót do 512x512, siatka zachowana) oraz obrót podnoszą BER do 0,30–0,39; obrót dodatkowo przesuwa treść względem siatki kafli.
- **Główne źródło słabości to rozmiar kafla.** Kafle 64x64 są czterokrotnie mniejsze niż obrazy treningowe Meta, a surowy BER kafla rośnie z 0,048 (256x256) do 0,148 (64x64).
- **Własny trening (etap 1)** pokazał, że wariant L = 64 na kaflach 128x128 w protokole artykułu, bez strojenia, nie zbiega w 400 epokach. To również wynik do pracy: gotowe wagi trenowane innym protokołem (bez straty obrazu, z JND, Lamb, batch 128) są przy tym samym PSNR wyraźnie lepsze. Przy około 35 dB dają BER 0,019 wobec około 0,28 dla wag własnych.
- **Profil B nie jest obsługiwany.**
- **Wagi domyślne wymagają ręcznego pobrania** (licencja CC-BY-NC).

## 9. Odtworzenie

```bash
# wagi Meta (raz)
curl -L -o plugins/deep_learning/checkpoints/hidden_replicate.pth https://dl.fbaipublicfiles.com/ssl_watermarking/hidden_replicate.pth
sha256sum plugins/deep_learning/checkpoints/hidden_replicate.pth   # 5a83d4d5c85f6d58abef7d1083d559dae1eb9171bf63ca0e0c13016fd4741443

# kalibracja i kontrakt
python test.py --plugin plugins/deep_learning/hidden_plugin.py --profile A --psnr-range 39 41
python test.py --plugin plugins/deep_learning/hidden_plugin.py --profile A --param strength=2.0

# benchmark
python -m cli.cli_app benchmark workspace/datasets/classic -p hidden -a jpeg -a gaussian_noise -a salt_pepper -a gaussian_blur -a median -a rotation -a scaling -a cropping

# wagi własne (etap 1)
python -m training.train_hidden --data workspace/datasets/coco9k
python test.py --plugin plugins/deep_learning/hidden_plugin.py --profile A --param checkpoint=hidden64.pt
```

## 10. Źródła

- J. Zhu, R. Kaplan, J. Johnson, L. Fei-Fei, „HiDDeN: Hiding Data With Deep Networks”, ECCV 2018, arXiv:1807.09937.
- P. Fernandez, G. Couairon, H. Jégou, M. Douze, T. Furon, „The Stable Signature: Rooting Watermarks in Latent Diffusion Models”, ICCV 2023, arXiv:2303.15435. Kod i wagi HiDDeN: <https://github.com/facebookresearch/stable_signature/tree/main/hidden>, plik <https://dl.fbaipublicfiles.com/ssl_watermarking/hidden_replicate.pth>.
- Z. Jia, H. Fang, W. Zhang, „MBRS: Enhancing Robustness of DNN-based Watermarking by Mini-Batch of Real and Simulated JPEG Compression”, ACM MM 2021, arXiv:2108.08211.
- Przegląd modeli bazowych: <https://github.com/facebookresearch/videoseal/blob/main/docs/baselines.md>.
- Specyfikacja: `agents/project_rules/plugin.md` §4.6, `agents/project_rules/aplikacja.md` §2 D3.
- Przebieg prac: `logs/dev_journal.md`, wpisy z 19–20 listopada 2026 r. oznaczone D3.
