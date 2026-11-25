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
| Wygląd i układ GUI: motyw i konfiguracja Streamlit, zakazy, komponenty, widoki 7 zakładek, plany i scenariusze zakładki Analysis, kryteria akceptacji | `gui.md` (`agents/prompts/`) |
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
`core/` i `plugins/` służą jako wyrocznia w pętli trenującej sieć generującą atak adwersarialny (np. residual U-Net z ograniczeniem budżetu perturbacji $\epsilon$), a wyuczony model jest integrowany jako atak `dl_adv` w `core/attack_mgr.py` (`01_PROJECT_ASSUMPTIONS.md` §4.3).

```text
Obraz ze znakiem -> Generator ataku (U-Net) -> Obraz zaatakowany
                                                    |
                     +------------------------------+
                     v
    SSIM(oryginal, zaatakowany)   BER(znak, plugin.extract(zaatakowany))
                     |
                     v
    Loss = lambda_1*(1 - SSIM) + lambda_2*(0.5 - BER)**2 + lambda_3*abs(NCC)
```

Etapy realizacji (`audyt_poprawki.md` §D4):
1. **Ścieżka optymalizacji i podział danych (`D4.1`):** wtyczki klasyczne są nieróżniczkowalne (kwantyzacja, `NumPy`); dopuszczalne ścieżki to model zastępczy (surrogate) naśladujący wtyczkę, trening przeciwko różniczkowalnemu dekoderowi z transferem na wtyczki klasyczne albo optymalizacja bezgradientowa – wybór zatwierdza użytkownik przed kodowaniem. Zbiór treningowy musi być ściśle rozłączny ze 100-obrazowym zbiorem testowym (`01_PROJECT_ASSUMPTIONS.md` §4.5).
2. **Środowisko treningowe (`D4.2`):** `training/adversarial_env.py` – adapter importujący wtyczki i `core.metrics` bezpośrednio w RAM jednego procesu, bez zapisu do `workspace/current/`; wagi wyroczni zamrożone (`requires_grad_(False)`, `torch.no_grad()`), opcjonalnie `torch.amp`.
3. **Trening i kalibracja (`D4.3`):** uczenie na zbiorze treningowym, dobór wag $\lambda_1, \lambda_2, \lambda_3$ i budżetu $\epsilon$, zapis finalnych wag z metadanymi i sumą SHA-256.
4. **Integracja z silnikiem (`D4.4`):** rejestracja ataku `dl_adv` w `core/attack_mgr.py` (leniwy import `torch`, jednorazowe ładowanie wag `weights_only=True`, deterministyczna inferencja w `torch.no_grad()`, parametry w `PARAM_RANGES` i `PARAM_INFO`, czytelny błąd przy braku wag). Pozostałe moduły `core/` nie wymagają logiki treningowej.

---

## 3. Kontekstowość Modyfikacji
Podczas refaktoryzacji lub naprawy błędów zwracaj wyłącznie zmodyfikowane moduły lub funkcje, unikając nadpisywania ustalonej architektury. Pozostałe reguły dla agentów: `CLAUDE.md` §1, §3 i §5.
