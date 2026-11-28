# Opisy zastosowanych algorytmów znakowania wodnego (`WATERapp`)

Katalog zawiera ujednolicone opracowania dla każdego algorytmu zaimplementowanego w repozytorium `WATERapp`. Każdy plik ma identyczną strukturę przygotowaną pod część teoretyczno-projektową pracy inżynierskiej:

1. **Opis algorytmu na podstawie literatury** — teoria i wykorzystane przekształcenia matematyczne.
2. **Wady i zalety** — syntetyczne zestawienie mocnych i słabych stron.
3. **Algorytm (etapy, kroki i pseudokod)** — przystępne wytłumaczenie znakowania i ekstrakcji krok po kroku (z intuicją i pseudokodem).
4. **Decyzje projektowe** — odstępstwa od publikacji źródłowej, kalibracja parametrów i rozwiązania problemów numerycznych z `logs/dev_journal.md`.
5. **Miejsce na ocenę** — gotowy szablon tabeli wyników i wniosków do uzupełnienia po pełnym benchmarku statystycznym na 100 obrazach (etap `19.1`).

## Zestawienie algorytmów

| Plik | Algorytm | Źródło literaturowe | Domena | Ekstrakcja | Profile / pojemność domyślna | Rola w benchmarku |
|---|---|---|---|---|---|---|
| [01_LSB.md](01_LSB.md) | **LSB** (`lsb_plugin.py`) | Bamatraf, Ibrahim, Mohd Salleh (ICCAIE 2010) | Spatial (kanał $Y$) | Ślepa (`Blind`) | A, B / 12 978 bitów | Punkt odniesienia (metoda krucha) |
| [02_DCT.md](02_DCT.md) | **DCT** (`dct_plugin.py`) | Chang, Lin, Tseng, Tai (Inf. Sci. 2007) | DCT (bloki $8\times 8$ kanału $Y$) | Ślepa (`Blind`) | A, B / maks. 8192 bity | Odwracalne ukrywanie danych (RDH), metoda krucha |
| [03_DWT.md](03_DWT.md) | **DWT** (`dwt_plugin.py`) | Kundur, Hatzinakos (IEEE ICASSP 1998) | DWT (wielopoziomowa, `db5`, kanał $Y$) | Ślepa (`Blind`) | A, B / 4096 bitów | Odporna metoda falkowa z głosowaniem |
| [04_DWT_DCT.md](04_DWT_DCT.md) | **DWT-DCT** (`dwt_dct_plugin.py`) | Singh (MTAP 2017) | Hybryda DWT Haar + DCT $8\times 8$ ($Y$) | Nieślepa (`Non-Blind`) | A, B / 15 360 bitów | Odporna hybryda z referencją oryginału |
| [05_DWT_SVD.md](05_DWT_SVD.md) | **DWT-SVD** (`dwt_svd_plugin.py`) | Lai, Tsai (IEEE TIM 2010), wariant QIM | Hybryda DWT Haar + SVD $4\times 4$ ($Y$) | Ślepa (`Blind`) | A, B / 8192 bity | Ślepa hybryda falkowo-osobliwa (QIM) |
| [06_HiDDeN.md](06_HiDDeN.md) | **HiDDeN** (`hidden_plugin.py`) | Zhu i in. (ECCV 2018); wagi Meta (ICCV 2023) | Deep Learning (CNN, kafle RGB) | Ślepa (`Blind`) | A / 1024 bity | Metoda oparta na uczeniu głębokim (Dodatek D3, raportowana osobno) |

> **Uwaga (Cel 13):** Po opracowaniu i włączeniu dodatkowej, odpornej wtyczki (np. średniopasmowego `DCT-STDM` z Chen & Wornell 2001 lub Koch & Zhao 1995) w niniejszym katalogu można dopisać kolejny plik `07_<nazwa>.md` według tego samego szablonu.
