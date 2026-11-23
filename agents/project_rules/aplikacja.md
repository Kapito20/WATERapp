# Specyfikacja Techniczna WATERapp: Mapa Dokumentacji i Dodatki

Plik zawiera wyłącznie treści, które nie występują w innych dokumentach: mapę źródeł (§1), specyfikację dodatków opcjonalnych (§2) oraz regułę kontekstowości modyfikacji (§3).

## 1. Mapa Źródeł (Single Source of Truth)
| Element specyfikacji | Jedyne źródło |
|---|---|
| Twarde ograniczenia, styl kodu, dziennik | `CLAUDE.md` §1, §3, §4 |
| Cele wymierne i lista zadań z promptami | `instrukcje.md` |
| Cel projektu, protokół badawczy, reguła 512x512, pomost YCbCr, profile i tryby ładunku, etapy, lista ataków z zakresami parametrów (w tym `cropping` z obszarem), sprawiedliwość porównania, zbiór testowy, zakres bazowy, ograniczenia | `01_PROJECT_ASSUMPTIONS.md` |
| Warstwy, etapy silnika, gałęzie wtyczek, składnia zakresu `start..stop..step`, funkcje na pliku własnym, sesja robocza (sloty `current`, `previous`, `saved`, katalog `uploads`), `manifest.json`, `results.csv`, raport zbiorczy i PDF, równoważność GUI i CLI | `02_ARCHITECTURE.md` |
| Stos technologiczny (w tym `tkinter` i `matplotlib`), inicjalizacja `.venv`, definicje metryk, progi robocze | `03_TOOLS_AND_ENV.md` |
| Wygląd i układ GUI: motyw i konfiguracja Streamlit, zakazy, komponenty, widoki 7 zakładek, scenariusze zakładki Analysis, kryteria akceptacji | `gui.md` (`agents/prompts/`) |
| Wersje zależności | `requirements.txt` w korzeniu repozytorium |
| Drzewo katalogów | `05_PROJECT_STRUCTURE.md` |
| Kontrakt wtyczek: sygnatury, `PLUGIN_CONFIG`, `params`, `reference_image`, reguły numeryczne, rodziny algorytmów, antywzorce | `plugin.md` |
| Typy i kształty danych `embed()` / `extract()`, szablon pliku wtyczki | `projekt.md` |
| Dodatki opcjonalne D1–D4 | ten plik, §2 |

---

## 2. Dodatki Opcjonalne

Dodatki nie należą do celów projektu. Agent realizuje dodatek wyłącznie na wyraźne polecenie użytkownika, po zakończeniu celów 1–7 z `instrukcje.md`, w najprostszej działającej implementacji. Żaden dodatek nie zmienia kontraktu wtyczek ani struktury sesji.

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

### D4. Trening adwersarialny (U-Net usuwający znak)
`core/` i `plugins/` służą jako wyrocznia w pętli trenującej sieć generującą atak.

```text
Obraz ze znakiem -> U-Net (generator ataku) -> Obraz zaatakowany
                                                   |
                    +------------------------------+
                    v
   SSIM(oryginal, zaatakowany)   BER(znak, plugin.extract(zaatakowany))
                    |
                    v
   Loss = lambda_1*(1 - SSIM) + lambda_2*(0.5 - BER)**2 + lambda_3*abs(NCC)
```

* Plik: `training/adversarial_env.py` – adapter importujący wtyczki i `core.metrics` bezpośrednio, cała wymiana danych w RAM jednego procesu, bez zapisu do `workspace/current/`.
* Wtyczki klasyczne są nieróżniczkowalne (kwantyzacja, `NumPy`). Dopuszczalne ścieżki: model zastępczy (surrogate) naśladujący wtyczkę albo optymalizacja bezgradientowa. Wybór ścieżki należy do użytkownika przed rozpoczęciem D4.
* Pamięć GPU: wagi wyroczni zamrożone (`requires_grad_(False)`, `torch.no_grad()`), opcjonalnie `torch.amp`.
* Bez zmian w `core/`.

---

## 3. Kontekstowość Modyfikacji
Podczas refaktoryzacji lub naprawy błędów zwracaj wyłącznie zmodyfikowane moduły lub funkcje, unikając nadpisywania ustalonej architektury. Pozostałe reguły dla agentów: `CLAUDE.md` §1, §3 i §5.
