# Specyfikacja Techniczna WATERapp: Mapa Dokumentacji i Dodatki

Plik zawiera wyłącznie treści, które nie występują w innych dokumentach: mapę źródeł (§1), specyfikację dodatków opcjonalnych (§2) oraz regułę kontekstowości modyfikacji (§3).

## 1. Mapa Źródeł (Single Source of Truth)
| Element specyfikacji | Jedyne źródło |
|---|---|
| Twarde ograniczenia, styl kodu, dziennik | `CLAUDE.md` §1, §3, §4 |
| Cele wymierne i nadrzędna lista zadań z promptami | `instrukcje.md` |
| Szczegółowe etapy poprawek poaudytowych i rozszerzeń (cele 9–14, D4, E.1–E.3) | `audyt_poprawki.md` (`agents/prompts/`) |
| Cel projektu, protokół badawczy, reguła 512x512, pomost YCbCr, profile i tryby ładunku, etapy, lista ataków klasycznych i DL z zakresami parametrów (w tym `cropping` z obszarem), sprawiedliwość porównania, zbiór testowy, zakres i ograniczenia | `01_PROJECT_ASSUMPTIONS.md` |
| Warstwy, etapy silnika, gałęzie wtyczek, składnia zakresu `start..stop..step`, funkcje na pliku własnym, plan analizy FPR, sesja robocza (sloty `current`, `previous`, `saved`, katalog `uploads`), `manifest.json`, `results.csv`, `fpr_results.csv`, raport zbiorczy i PDF, równoważność GUI i CLI | `02_ARCHITECTURE.md` |
| Stos technologiczny (w tym `tkinter` i `matplotlib`), inicjalizacja `.venv`, definicje metryk (PSNR, SSIM, BER, NCC, FPR), progi robocze | `03_TOOLS_AND_ENV.md` |
| Wygląd i układ GUI: motyw i konfiguracja Streamlit, zakazy, komponenty, widoki 7 zakładek, plany analizy zakładki Lab i scenariusze zakładki Analiza, kryteria akceptacji | `gui.md` (`agents/prompts/`) |
| Wersje zależności | `requirements.txt` w korzeniu repozytorium |
| Drzewo katalogów | `05_PROJECT_STRUCTURE.md` |
| Kontrakt wtyczek: sygnatury, dynamiczna pojemność, `PLUGIN_CONFIG`, `params`, `reference_image`, reguły numeryczne, rodziny algorytmów, antywzorce, wtyczka użytkownika | `plugin.md` |
| Typy i kształty danych `embed()` / `extract()`, szablon pliku wtyczki | `projekt.md` |
| Dodatki opcjonalne D1–D4 (D3 zrealizowany, D4 włączony w cel 10) | ten plik, §2 |

---

## 2. Dodatki Opcjonalne i Rozszerzenia DL

Dodatki D1 i D2 pozostają poza zakresem bazowym i są realizowane wyłącznie na wyraźne polecenie użytkownika. Dodatek D3 (HiDDeN) został zrealizowany, a D4 (atak adwersarialny) został włączony do planu projektu w ramach celu 10 (`instrukcje.md`, `audyt_poprawki.md` §D4). Żaden dodatek nie łamie kontraktu wtyczek ani wstecznej zgodności 18-kolumnowego `results.csv`.

### D1. Profil C i ładunek tekstowy
* Profil C: logo w odcieniach szarości `64 x 64` px, 8 bitów na piksel, `32 768` bitów (`0.125 bpp`).
* Tekst: ciąg UTF-8 rzutowany do bitów i dopełniany zerami do długości profilu.
* Zmiany: `core/payload_mgr.py` oraz deklaracja `Profile_C` we wtyczkach o wystarczającej pojemności (`plugin.md` §4.1). Bez zmian w `core/engine.py`.

### D2. Scrambling ładunku
* Opcjonalna deterministyczna permutacja bitów przed osadzeniem i jej odwrotność po ekstrakcji: PRNG ze stałym ziarnem `seed=42` albo transformata Arnolda dla logo kwadratowego.
* Cel: rozproszenie strat po ataku `cropping`.
* Zmiany: `core/payload_mgr.py`, flaga `scramble` w `embed`/`extract` (GUI i CLI), pole `scramble` w `manifest.json`.

### D3. HiDDeN (najprostsza implementacja)
* Wtyczka `plugins/deep_learning/hidden_plugin.py` z domyślnymi wagami Meta `hidden_replicate.pth` (pobierane ręcznie według `README.md`, licencja CC-BY-NC, poza repozytorium) oraz minimalny skrypt `training/train_hidden.py` z wagami własnymi `hidden64.pt` (udokumentowana próba z wynikiem negatywnym, BER ≈ 0,29).
* Reguły architektury, wariantów wag, checkpointów i treningu: `plugin.md` §4.6.
* Zakres minimalny: wyłącznie Profil A; jeden wariant treningu własnego (128x128, L=64) na CPU lub GPU z `workspace/datasets/`, bez strojenia hiperparametrów i bez dodatkowych warstw szumu ponad wymagane w `plugin.md` §4.6.
* Wymaga `torch>=2.5` i `torchvision` w `requirements.txt`.

### D4. Opracowanie ataku adwersarialnego (trening i integracja w `attack_mgr`)
`core/` i `plugins/` służą jako wyrocznia w pętli trenującej sieć generującą atak adwersarialny, a wyuczony model jest integrowany jako atak `dl_adv` w `core/attack_mgr.py` (`01_PROJECT_ASSUMPTIONS.md` §4.3). W czasie ataku generator nie zna wtyczki ani klucza: jeden przebieg w przód dla wszystkich metod, bez odpytywania ekstraktora (atak zamortyzowany – Poursaeed i in. 2018, GAP; sieć atakująca blokowe znaki wielobitowe ze stratą ataku i treści – Nam i in. 2021, WAN).

Projekt rekomendowany po przeglądzie literatury (2026-11-26; uzasadnienie i źródła: `logs/dev_journal.md`); ścieżkę i hiperparametry zatwierdza użytkownik w `D4.1`:

```text
Y_w (luminancja obrazu ze znakiem), eps -> Generator G (residual U-Net) -> delta_Y = eps * tanh(G)
Y_a = round_STE(clip(Y_w + delta_Y, 0, 255))
        |                                   |
        v                                   v
  SSIM(I_w, I_a)                z_k = D_k(Y_a [, Y_cover]): marginesy decyzji
  (jak core.metrics.ssim)       różniczkowalnych odpowiedników ekstraktorów k
        |                                   |
        v                                   v
  Loss = lambda_1*(1 - SSIM) + lambda_2*mean_k (0.5 - BER~_k)**2 + lambda_3*mean_k abs(NCC~_k)
```

* **Odpowiedniki ekstraktorów `D_k` (dekoder zastępczy z konstrukcji):** transformaty `extract()` wtyczki odtworzone w PyTorch (falki z `mode="periodization"`, DCT 8x8, wartości osobliwe bloków 4x4, rzut STDM), a twarda decyzja zastąpiona marginesem: parzystość węzła kraty QIM → `cos(π·(r_2 − r_1)/Δ)` (Kundur) lub `cos(2π·S/Δ)` (Lai i Tsai), dwie kraty z ditherem → `cos(2π·(ỹ + d_0)/Δ)` (STDM), znak różnicy → wartość różnicy (Singh); materiał klucza pochodzi z funkcji wtyczki. Wymagana zgodność twardych bitów z `plugin.extract()` ≥ 99% (BPDA – Athalye i in. 2018; atak adaptacyjny – Tramèr i in. 2020). Rezerwa: dekoder uczony na parach obraz–bity z prawdziwej wtyczki (Lukas i in. 2024).
* **Skład wyroczni:** w pętli gradientowej DWT, DWT-DCT, DWT-SVD i DCT-STDM; LSB i DCT (Chang) tylko w ewaluacji (kruche), `HiDDeN` tylko jako cel transferu (raportowany osobno).
* **Miary różniczkowalne:** `BER~_k = mean_i σ(−s_i·z_i / T)` – oczekiwany BER przy miękkiej decyzji (`s_i = 2w_i − 1`, temperatura `T`); `NCC~_k` – korelacja Pearsona ładunku `w` z marginesami `z` (bez nasycenia sigmoidy). Cel to BER = 0,5 i NCC = 0 (odczyt losowy), nie BER = 1: odczyt odwrócony zdradza obecność znaku (detektor dwustronny – Jiang i in. 2023). Twarde BER i NCC liczy wyłącznie ewaluacja prawdziwymi wtyczkami i `core.metrics`.
* **Budżet perturbacji:** ε w poziomach jasności (skala 0–255), ε_train ∈ {2, 4, 6, 8} (siatka WAVES 2/255–8/255) podawane generatorowi jako stały kanał wejściowy; ograniczenie $L_\infty$ wymusza `tanh`, a nie strata (ε = 4 gwarantuje PSNR ≥ 36,1 dB). Jednakowe δ_Y dodane do R, G i B zmienia wyłącznie Y (Cb i Cr bez zmian, obraz szary pozostaje szary).
* **Klucze i dane:** losowe ładunki profilu A i losowe `seed` wtyczek różne od 42 (ewaluacja z 42 = atak bez znajomości klucza, zasada Kerckhoffsa); zbiór treningowy i walidacyjny rozłączny ze zbiorem `E.3` (`01_PROJECT_ASSUMPTIONS.md` §4.5).
* **Ocena:** przewaga adwersarialna ΔBER względem `gaussian_noise` o równym `attack_psnr` (z 95% CI po obrazach) oraz transfer na wtyczki spoza wyroczni; brak przewagi to dopuszczalny, opisany wynik negatywny.

Etapy realizacji (`audyt_poprawki.md` §D4):
1. **Decyzje (`D4.1`):** zatwierdzenie ścieżki (rekomendowane odpowiedniki analityczne; rezerwowo dekodery uczone; odrzucone: transfer z dekodera `HiDDeN`, optymalizacja bezgradientowa wymagająca wtyczki w czasie ataku, PGD optymalizowane per obraz), składu wyroczni, kluczy, architektury, straty i podziału danych – przed kodowaniem.
2. **Odpowiedniki ekstraktorów (`D4.2`):** `training/surrogate_extractors.py` z testem zgodności bitów.
3. **Środowisko treningowe (`D4.3`):** `training/adversarial_env.py` – osadzanie prawdziwymi wtyczkami w RAM jednego procesu (procesy robocze `DataLoader`), bez zapisu do `workspace/`; ewaluacja `plugin.extract()` i `core.metrics`; zapis stanu i wznawianie, opcjonalnie `torch.amp`; klasa generatora w `core/dl_attacks.py`.
4. **Trening i kalibracja (`D4.4`):** dobór $\lambda_1, \lambda_2, \lambda_3$ i ε_train, ocena przewagi i transferu, zapis finalnych wag z metadanymi i sumą SHA-256.
5. **Integracja z silnikiem (`D4.5`):** rejestracja ataku `dl_adv` w `core/attack_mgr.py` (leniwy import `torch`, jednorazowe ładowanie wag `weights_only=True`, inferencja na GPU, jeśli dostępne (inaczej na CPU) w `torch.no_grad()`, parametr `epsilon` w `PARAM_RANGES` i `PARAM_INFO`, walidacja metadanych, czytelny błąd przy braku wag). Pozostałe moduły `core/` nie wymagają logiki treningowej.
---

## 3. Kontekstowość Modyfikacji
Podczas refaktoryzacji lub naprawy błędów zwracaj wyłącznie zmodyfikowane moduły lub funkcje, unikając nadpisywania ustalonej architektury. Pozostałe reguły dla agentów: `CLAUDE.md` §1, §3 i §5.
