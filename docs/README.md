# Opisy algorytmów znakowania wodnego

Katalog zawiera opisy wszystkich algorytmów dołączonych do aplikacji: 6 wtyczek bazowych (`plugins/`) i 4 wtyczek użytkownika (`workspace/plugins/`). Każdy plik ma tę samą strukturę:

1. **Opis algorytmu na podstawie literatury** — teoria i wykorzystane przekształcenia matematyczne.
2. **Wady i zalety** — zestawienie mocnych i słabych stron.
3. **Algorytm (etapy, kroki i pseudokod)** — znakowanie i ekstrakcja krok po kroku z intuicją i pseudokodem.
4. **Decyzje projektowe** — odstępstwa od publikacji źródłowej, kalibracja parametrów, rozwiązane problemy numeryczne.
5. **Ocena** — wyniki na 100 obrazach BOWS2 i wnioski.

Docstring pliku wtyczki opisuje mapowanie kroków artykułu na metody kodu.

## Zestawienie algorytmów

| Plik | Algorytm (klucz) | Źródło literaturowe | Domena | Ekstrakcja | Profile / pojemność domyślna | Rola |
|---|---|---|---|---|---|---|
| [01_LSB.md](01_LSB.md) | **LSB** (`lsb`) | Bamatraf, Ibrahim, Mohd Salleh (ICCAIE 2010) | przestrzenna (kanał $Y$) | ślepa | A, B / 12 978 bitów | punkt odniesienia, metoda krucha |
| [02_DCT_2D -DCT-II.md](<02_DCT_2D -DCT-II.md>) | **DCT-RDH** (`dct`) | Chang, Lin, Tseng, Tai (Inf. Sci. 2007) | DCT (bloki $8\times 8$ kanału $Y$) | ślepa | A, B / maks. 8192 bity | odwracalne ukrywanie danych, metoda krucha |
| [03_DWT.md](03_DWT.md) | **DWT** (`dwt`) | Kundur, Hatzinakos (IEEE ICASSP 1998) | DWT (3 poziomy, `db5`, kanał $Y$) | ślepa | A, B / 4096 bitów | metoda falkowa z głosowaniem |
| [04_DWT_DCT.md](04_DWT_DCT.md) | **DWT-DCT** (`dwt_dct`) | Singh (MTAP 2017) | DWT Haar + DCT $8\times 8$ (kanał $Y$) | nieślepa | A, B / 15 360 bitów | odporna hybryda z referencją oryginału |
| [05_DWT_SVD.md](05_DWT_SVD.md) | **DWT-SVD** (`dwt_svd`) | Lai, Tsai (IEEE TIM 2010), ślepy wariant QIM | DWT Haar + SVD $4\times 4$ (kanał $Y$) | ślepa | A, B / 8192 bity | ślepa hybryda falkowo-osobliwa |
| [06_HiDDeN.md](06_HiDDeN.md) | **HiDDeN** (`hidden`) | Zhu i in. (ECCV 2018); wagi Meta (ICCV 2023) | sieć CNN na kaflach RGB | ślepa | A / 1024 bity | metoda DL, raportowana osobno |
| [07_DCT_STDM.md](07_DCT_STDM.md) | **DCT-STDM** (`dct_stdm`, wtyczka użytkownika) | Chen, Wornell (IEEE Trans. Inf. Theory 2001) | DCT (średnie pasmo bloków $8\times 8$, kanał $Y$) | ślepa | A, B / 4096 bitów | odporna metoda DCT |
| [08_COCOA.md](08_COCOA.md) | **COCOA** (`cocoa`, wtyczka użytkownika) | Tsai (JVCIR 2009) | DWT 9/7 (5 poziomów, kanał $Y$) | nieślepa | A, B / 4096 bitów | znak widoczny, poza porównaniem metod niewidocznych |
| [09_DWT_Haar_SVD.md](09_DWT_Haar_SVD.md) | **DWT-Haar-SVD** (`dwthaar_svd`, wtyczka użytkownika) | Lai, Tsai (IEEE TIM 2010), wierna 1:1 | DWT Haar + SVD podpasm $256\times 256$ (kanał $Y$) | nieślepa z kluczami z ładunku | A, B / 4096 bitów | demonstracja schematu odrzucanego przez `test_plugin.py` |
| [10_nBLIND_DWT_SVD.md](10_nBLIND_DWT_SVD.md) | **nBLIND-DWT-SVD** (`nblind_dwt_svd`, wtyczka użytkownika) | Jane, Elbaşı, İlk (JART 2014), wariant z referencją nośnika | DWT Haar + SVD `LL` $256\times 256$ (kanał $Y$) | nieślepa | A, B / 4096 bitów | wariant DWT-SVD najbliższy artykułowi |

## Wyniki w skrócie (Profil A, 100 obrazów BOWS2)

Wartości średnie; „BER klasyczny” to średni BER po 8 atakach klasycznych z parametrami domyślnymi, w nawiasach 95% CI.

| Algorytm | PSNR [dB] | SSIM | BER bez ataku | BER klasyczny [95% CI] | `dl_regen` / `dl_adv` |
|---|---|---|---|---|---|
| LSB | 57,87 | 0,9995 | 0,0000 | 0,351 [0,349; 0,353] | 0,498 / 0,481 |
| DCT-RDH | 39,27 | 0,9869 | 0,0000 | 0,290 [0,287; 0,293] | 0,477 / 0,017 |
| DWT | 40,55 | 0,9855 | 0,0036 | 0,272 [0,262; 0,281] | 0,482 / 0,476 |
| DWT-DCT (nieślepa) | 43,39 | 0,9961 | 0,0000 | 0,156 [0,153; 0,160] | 0,186 / 0,016 |
| DWT-SVD | 42,87 | 0,9759 | 0,0000 | 0,325 [0,321; 0,328] | 0,503 / 0,001 |
| HiDDeN | 40,28 | 0,9819 | 0,0858 | 0,263 [0,252; 0,274] | 0,476 / 0,098 |
| DCT-STDM | 40,28 | 0,9692 | 0,0000 | 0,217 [0,216; 0,219] | 0,488 / 0,000 |
| COCOA (widoczny, nieślepa) | 31,31 | 0,9552 | 0,0000 | 0,076 [0,074; 0,078] | 0,000 / 0,000 |
| nBLIND-DWT-SVD (nieślepa) | 40,43 | 0,9685 | 0,0002 | 0,149 [0,145; 0,153] | 0,370 / 0,000 |
| DWT-Haar-SVD (z kluczami, poza silnikiem) | 40,15 | 0,9877 | 0,0002 | 0,197 [0,192; 0,202] | – |

COCOA osadza znak widoczny, a DWT-Haar-SVD odtwarza znak z kluczy, więc ich BER nie jest porównywalny z pozostałymi (uzasadnienie w plikach 08 i 09).

---

## 6. Odwołania wewnętrzne repozytorium

Dokumentacja końcowa pracy: `dokumentacja.md`; proces dostosowania HiDDeN: `d3_HiDDeN.md`; uzasadnienie zmian w rodzinie DWT: `Opracowanie_autorskiego_algorytmu.md`. Sekcja 6 każdego opisu wskazuje wpisy `logs/dev_journal.md` i dokumenty projektowe; `deployment.py` pomija ją w wydaniach.
