# Specyfikacja Techniczna WATERapp: Mapa Dokumentacji i Integracja ML

Plik zawiera wyłącznie treści, które nie występują w innych dokumentach: integrację z treningiem adwersarialnym (§2) oraz regułę kontekstowości modyfikacji (§3). Pozostałe elementy specyfikacji mają po jednym źródle, wskazanym w §1.

## 1. Mapa Źródeł (Single Source of Truth)
| Element specyfikacji | Jedyne źródło |
|---|---|
| Twarde ograniczenia, styl kodu, etapy realizacji (Etapy 0–6), dziennik | `CLAUDE.md` §1, §3, §4, §5 |
| Cel projektu, rozdzielczość 512x512, pomost YCbCr, profile ładunku A/B/C, przepływ danych | `01_PROJECT_ASSUMPTIONS.md` |
| Warstwy systemu (FastAPI, CLI, GUI), File-system as DB, schemat blokowy | `02_ARCHITECTURE.md` |
| Stos technologiczny, inicjalizacja `.venv`, metryki i progi sukcesu | `03_TOOLS_AND_ENV.md` |
| Wersje zależności | plik `requirements.txt` w korzeniu repozytorium |
| Drzewo katalogów | `05_PROJECT_STRUCTURE.md` |
| Kontrakt wtyczek: sygnatury, `PLUGIN_CONFIG`, `params`, `reference_image`, nazewnictwo, reguły numeryczne, rodziny algorytmów, antywzorce | `plugin.md` |
| Typy i kształty danych `embed()` / `extract()`, szablon pliku wtyczki | `projekt.md` |

---

## 2. Architektura pod Trening Adwersarialny (ML Integration & Solutions)

System został zaprojektowany tak, aby katalog `core/` oraz `plugins/` mógł działać jako zewnętrzna biblioteka (Wyrocznia / Środowisko) w pętli trenującej modele generatywne (np. U-Net) usuwające znaki wodne.

### 2.1. Schemat Pętli Treningowej (Adversarial Loop)
```text
                      ZBIOR TRENINGOWY
                      (Obrazy ze znakiem wodnym)
                                |
                                v
+=======================================================================+
|                   GENERATOR ATAKOW (Siec U-Net)                       |
| 1. Analizuje obraz ze znakiem wodnym (512x512).                       |
| 2. Generuje szum adwersarialny z wykorzystaniem Skip Connections.     |
| 3. Zwraca: OBRAZ ZAATAKOWANY (Adversarial Example)                    |
+=======================================================================+
                                |
                                v
+=======================================================================+
|             WATERapp CORE (Srodowisko / Wyrocznia w RAM)            |
| 1. Metryka Jakosci: calculate_SSIM(Oryginal, Zaatakowany)             |
| 2. Ekstrakcja Znaku: plugin.extract(Zaatakowany)                      |
| 3. Skutecznosc Ataku: calculate_BER(Znak_Oryginalny, Znak_Wyciagniety)|
+=======================================================================+
                                |
                                v
+=======================================================================+
|                     FUNKCJA STRATY (Loss Function)                    |
| Loss = lambda_1*(1 - SSIM)+Lambda_2*(0.5 - BER)**2+lambda_3*abs(NCC)  |
+=======================================================================+
                                |
                                | (Propagacja wsteczna / Backpropagation)
                                v
                       (Aktualizacja wag U-Net)
```

### 2.2. Rozwiązania Inżynierskich Wąskich Gardeł (Bottlenecks)
Podczas weryfikacji lub rozbudowy systemu pod kątem treningu ML należy stosować następujące wzorce architektoniczne rozwiązujące zidentyfikowane trudności techniczne:

1.  **Eliminacja narzutu komunikacyjnego (API Overhead):**
    *   *Problem:* Komunikacja przez protokół HTTP (FastAPI) lub wywołania podprocesów CLI (`subprocess`) przy $100\,000$ epok treningowych drastycznie obniża wydajność.
    *   *Rozwiązanie:* Zastosowanie wzorca **Adapter** (`AdversarialEnvironment`), który całkowicie pomija warstwę serwera FastAPI i bezpośrednio importuje klasy z `core/` oraz `plugins/` do skryptu trenującego PyTorch, utrzymując wymianę danych wyłącznie w pamięci RAM jednego procesu.
2.  **Rozwiązanie problemu nieróżniczkowalności (Non-differentiability):**
    *   *Problem:* Klasyczne algorytmy (LSB, DCT, DWT) oparte na operacjach kwantyzacji, zaokrąglania i tablicach `NumPy`/`OpenCV` przerywają przepływ gradientów w procesie propagacji wstecznej (`loss.backward()`).
    *   *Rozwiązanie:* Architektura wspiera trzy ścieżki integracji:
        *   *Programowanie różniczkowalne (Differentiable Programming):* Implementacja transformat i metryk bezpośrednio na tensorach PyTorch (np. przy użyciu biblioteki `kornia`).
        *   *Modele Zastępcze (Surrogate Models):* Wykorzystanie wyjścia klasycznej wtyczki do wstępnego wytrenowania różniczkowalnej sieci neuronowej naśladującej dany algorytm (np. DWT), która następnie służy jako wyrocznia dla generatora U-Net.
        *   *Optymalizacja bezgradientowa (Zero-Order / Black-Box):* Wykorzystanie rdzenia w pętli uczenia ze wzmocnieniem (*Reinforcement Learning*) lub algorytmów ewolucyjnych.
3.  **Ominięcie wąskiego gardła operacji dyskowych (I/O Bottleneck):**
    *   *Problem:* Domyślny zapis zniszczonych obrazów do katalogu `evidence/` oraz logowanie plików `.csv` w każdej iteracji doprowadzi do nasycenia przepustowości dysku SSD.
    *   *Rozwiązanie:* Zastosowanie wzorca **Strategia** w module `storage_mgr.py` poprzez interfejs `BaseStorageManager` z dwiema implementacjami: `FileSystemStorage` (dla standardowej pracy z GUI/CLI) oraz `MemoryStorage` (aktywowany flagą `--training-mode`), który całkowicie wyłącza zapis na dysk, agregując statystyki wyłącznie w pamięci podręcznej.
4.  **Ochrona przed przepełnieniem pamięci karty graficznej (VRAM OOM):**
    *   *Problem:* Jednoczesne utrzymywanie w pamięci GPU modelu znakującego (wtyczki), generatora ataków (U-Net) oraz ich drzew gradientowych przekracza limity lokalnych stacji roboczych.
    *   *Rozwiązanie:* Zamrożenie wag wtyczki-wyroczni (`requires_grad = False` oraz blok `with torch.no_grad():`), wykorzystanie automatycznej mieszanej precyzji (`torch.amp` – rzutowanie z $\text{FP32}$ na $\text{FP16}$) oraz dynamiczne przenoszenie nieaktywnych modułów na pamięć procesora (`.to('cpu')`).


---

## 3. Kontekstowość Modyfikacji
Podczas refaktoryzacji lub naprawy błędów zwracaj wyłącznie zmodyfikowane moduły lub funkcje, unikając nadpisywania ustalonej architektury. Pozostałe reguły dla agentów i deweloperów: `CLAUDE.md` §1, §3 i §5.
