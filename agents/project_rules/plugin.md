# Zasady Tworzenia Wtyczek Algorytmów Znakowania (Plug and Play)

Dokument opisuje, jak przenieść algorytm znakowania wodnego opisany w literaturze do wtyczki WATERapp, którą silnik wykrywa i uruchamia bez żadnej zmiany w `core/`, `cli/` ani `gui/`.

Zakres bazowy projektu to rodziny LSB, DCT, DWT, DWT-DCT i DWT-SVD z profilami A i B. Profil C to Dodatek D1, a rodzina DL (HiDDeN) to Dodatek D3 (`aplikacja.md` §2); reguły tych dodatków obowiązują dopiero po ich zleceniu przez użytkownika.

* **`projekt.md`** – szablon kodu pliku wtyczki (sekcje A–C, walidacja, docstringi). Obowiązuje zawsze.
* **`plugin.md` (ten plik)** – kontrakt plug and play, metodologia przenoszenia algorytmu z artykułu, reguły dla rodzin: **DCT, DWT, DWT-DCT, DWT-SVD, DL (HiDDeN)** oraz instrukcja autora wtyczki wczytywanej z pliku (§7).

W razie sprzeczności rozstrzyga kolejność: `CLAUDE.md` → `plugin.md` → `projekt.md`.

---

## 1. Kontrakt Plug and Play

### 1.1. Lokalizacja, nazwa i wykrywanie
| Rodzina | Katalog | Wzorzec nazwy pliku | Przykład |
|---|---|---|---|
| Klasyczne bazowe (plan główny) | `plugins/classic/` | nazwy stałe | `lsb_plugin.py`, `dct_plugin.py`, `dwt_plugin.py`, `dwt_dct_plugin.py`, `dwt_svd_plugin.py` |
| Klasyczne dodatkowe (z artykułów) | `plugins/classic/` | `<rodzina>_<algorytm>_plugin.py` | `dct_qim_plugin.py`, `dct_stdm_plugin.py` |
| Deep Learning | `plugins/deep_learning/` | `<model>_plugin.py` | `hidden_plugin.py` |
| Wtyczka użytkownika (wczytana z pliku, §7) | `workspace/plugins/` | `<klucz>_plugin.py` | `dct_qim_plugin.py`, `moj_algorytm_plugin.py` |

Pięć bazowych wtyczek klasycznych z planu głównego (cele 3–4 w `instrukcje.md`) zachowuje stałe nazwy: `lsb_plugin.py`, `dct_plugin.py`, `dwt_plugin.py`, `dwt_dct_plugin.py` i `dwt_svd_plugin.py`. Dla każdej dodatkowej wtyczki implementowanej w repozytorium obowiązuje wzorzec `<rodzina>_<algorytm>_plugin.py` (np. `dct_qim_plugin.py`, `dct_stdm_plugin.py`): nazwa pliku ma identyfikować algorytm lub metodę, bez nazwiska autora i roku – autorzy oraz dane publikacji są wymienieni wewnątrz pliku (docstring modułu oraz `PLUGIN_CONFIG["source"]`).

Klucz wtyczki to nazwa pliku bez `_plugin.py` (małe litery ASCII, cyfry i `_`, identyfikuje algorytm bez nazwiska autora i roku); jest identyfikatorem w CLI, w nazwach plików sesji i w `results.csv`. Silnik wykrywa wtyczki wyłącznie po wzorcu `*_plugin.py` w `plugins/<podkatalog>/` i w `workspace/plugins/` (§7). Autor wtyczki użytkownika ma swobodę wyboru nazwy pliku `<klucz>_plugin.py` identyfikującej algorytm i nie musi znać listy zainstalowanych wtyczek: jeśli klucz koliduje z wtyczką bazową, importer zapisuje kopię w `workspace/plugins/` pod pierwszym wolnym sufiksem `<klucz>_2`, `<klucz>_3`, … bez zmiany pliku źródłowego (§7). Ręcznie umieszczony w `workspace/plugins/` plik o powtórzonym kluczu jest pomijany z wpisem w `app_errors.jsonl` (pierwszeństwo mają wtyczki bazowe). Dla każdego pliku:
1. importuje moduł jako `plugins.<podkatalog>.<nazwa>` (wtyczkę użytkownika – z pliku, ponownie po zmianie pliku),
2. odczytuje słownik `PLUGIN_CONFIG` z poziomu modułu,
3. waliduje nadpisania hiperparametrów względem `PLUGIN_CONFIG["params"]`,
4. tworzy instancję `WatermarkPlugin(**params)` (klasa dziedziczy po `plugins.base_plugin.BasePlugin`),
5. wywołuje `embed()` / `extract()` na danych przygotowanych przez `ImageManager` i `PayloadManager`.

Jeden plik = jeden algorytm = jedna klasa `WatermarkPlugin`. Warianty tego samego artykułu różniące się tylko liczbami są hiperparametrami (`params`), a nie osobnymi plikami. Warianty różniące się regułą osadzania lub ślepotą są osobnymi plikami.

### 1.2. Klasa i sygnatury
```python
from plugins.base_plugin import BasePlugin


class WatermarkPlugin(BasePlugin):
    def __init__(self, seed: int = 42, alpha: float = 0.1) -> None: ...

    def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray: ...

    def extract(
        self,
        watermarked_image: np.ndarray,
        expected_length: int = 1024,
        reference_image: np.ndarray | None = None,
    ) -> np.ndarray: ...
```

* **`__init__()`** przyjmuje wyłącznie jawne argumenty nazwane odpowiadające kluczom `PLUGIN_CONFIG["params"]`, z identycznymi wartościami domyślnymi. Bez `**kwargs`, aby literówka w nazwie parametru kończyła się `TypeError`, a nie cichym użyciem wartości domyślnej.
* **`effective_capacity_bits(self) -> int`** (opcjonalne nadpisanie w klasie wtyczki): zwraca rzeczywistą pojemność w bitach dla bieżących parametrów instancji (`self`). Domyślna implementacja w `BasePlugin` zwraca `PLUGIN_CONFIG["max_capacity_bits"]`. Wtyczki, których pojemność zależy od `params` (np. `dwt:level`, `lsb:step`, `dct:num_sets`), muszą nadpisywać tę metodę, aby silnik (`core/engine.py`), `test.py` i `test_plugin.py` raportowały prawdziwe `capacity_bits`, `bpp`, `BER` i `NCC`.
* **Chronione pomocniki walidacji `BasePlugin`:** klasa bazowa udostępnia (od etapu `11.1`) ujednolicone metody pomocnicze walidacji wejścia i parametrów (`_validate_image`, `_validate_payload`, `_require_in_range`, `_require_choice`), zgłaszające `TypeError` dla obiektu niebędącego `np.ndarray` oraz `ValueError` dla błędnego `dtype`/kształtu, bitów spoza `{0, 1}`, wartości spoza `[min, max]`/`choices` oraz liczb nieskończonych (`NaN`, `inf`) i `bool` przekazanego jako liczba. Własne wtyczki powinny korzystać z tych pomocników (albo zachować identyczną semantykę wyjątków).
* **`embed()`** nie może modyfikować wejścia w miejscu.
* **Typy i kształty danych** wszystkich argumentów i wartości zwracanych: `projekt.md` §2.
* **`reference_image`** – patrz 1.4.

### 1.3. Schemat `PLUGIN_CONFIG`
```python
PLUGIN_CONFIG: dict[str, Any] = {
    "name": "DWT-SVD",                        # akronim algorytmu w GUI i CLI
    "version": "1.0.0",
    "summary": "kwantyzacja QIM największej wartości osobliwej bloków podpasm transformaty falkowej",
    "source": {
        "title": "Digital Image Watermarking Using Discrete Wavelet Transform and Singular Value Decomposition",
        "authors": ["C.-C. Lai", "C.-C. Tsai"],
        "year": 2010,
        "venue": "IEEE Transactions on Instrumentation and Measurement 59(11), s. 3060–3063",
        "identifier": "DOI 10.1109/TIM.2010.2066770",
    },
    "domain": "DWT-SVD",                      # Spatial | DCT | DWT | DWT-DCT | DWT-SVD | DL
    "supported_colorspaces": ["Grayscale"],   # ["Grayscale"] (kanał Y) lub ["RGB"]
    "supported_profiles": ["Profile_A", "Profile_B"],
    "max_capacity_bits": 4096,
    "is_blind": True,
    "requires_gpu": False,
    "params": {
        "seed": {"default": 42, "type": "int", "min": 0, "max": 2**31 - 1, "tunable": False,
                 "description": "Ziarno permutacji bloków."},
        "delta": {"default": 24.0, "type": "float", "min": 1.0, "max": 128.0, "tunable": True, "symbol": "Δ",
                  "description": "Krok kwantyzacji QIM największej wartości osobliwej."},
    },
}
```

Klucze wymagane: `name`, `summary`, `source`, `domain`, `supported_colorspaces`, `supported_profiles`, `max_capacity_bits`, `is_blind`, `requires_gpu`, `params`; bez któregokolwiek silnik pomija wtyczkę, a `test.py` i `test_plugin.py` ją odrzucają. `version` jest opcjonalny.

| Klucz | Reguła |
|---|---|
| `name` | Krótka nazwa algorytmu w GUI, CLI i raportach: akronim wielkimi literami (`LSB`, `DCT-RDH`, `DWT`, `DWT-DCT`, `DWT-SVD`); wyjątek – nazwa własna z artykułu (np. `HiDDeN`). Bez nazwisk i roku – te niesie `source`. Wtyczki bazowe zachowują unikalne nazwy (drugi algorytm rodziny DCT w repozytorium to np. `DCT-STDM`, nie `DCT`). Autor wtyczki użytkownika ma swobodę wyboru niepustej nazwy – jeśli pokrywa się (bez rozróżniania wielkości liter) z inną wtyczką rejestru, plik nie jest odrzucany, a aplikacja rozróżnia etykietę wtyczki użytkownika kluczem w postaci `<name> (<klucz>)` (`PluginInfo.display_name`). |
| `version` | Opcjonalny: wersja implementacji `MAJOR.MINOR.PATCH`; nie wpływa na wyniki. |
| `summary` | Fraza opisu działania pisana małą literą, bez akronimu `name`, nazwisk i kropki końcowej; kończy zdanie kafelka algorytmu (`gui.md` §7.1) i jest polem `PluginInfo.description`. |
| `source` | Słownik źródła naukowego – te same dane co linia „Źródło naukowe” docstringu modułu: `title` (tytuł pracy), `authors` (lista `"Inicjały Nazwisko"`, np. `"C.-C. Lai"`; inicjały zakończone kropką), `year` (`int`), `venue` (czasopismo lub konferencja z tomem i stronami), `identifier` (`DOI …`, `arXiv:…` albo `ISBN …`), opcjonalnie `note` (np. pochodzenie wag sieci). |
| `domain` | Jedna z wartości: `Spatial`, `DCT`, `DWT`, `DWT-DCT`, `DWT-SVD`, `DL`. |
| `supported_colorspaces` | Pierwszy element decyduje o pomoście: `"Grayscale"` → wtyczka dostaje kanał Y, `"RGB"` → pełny obraz. |
| `supported_profiles` | Niepusta lista nazw z `payload_mgr.PROFILES` (`Profile_A`, `Profile_B`; `Profile_C` po Dodatku D1). Deklaruj profil tylko wtedy, gdy jego długość mieści się w `max_capacity_bits` (A = 1024, B = 4096, C = 32 768). |
| `max_capacity_bits` | Pojemność przy domyślnych `params` dla obrazu 512x512, policzona według sekcji 4. |
| `is_blind` | `False` wyłącznie, gdy reguła ekstrakcji z artykułu wymaga oryginału (sekcja 1.4). |
| `requires_gpu` | `True` wyłącznie, gdy wtyczka nie działa na CPU; metody klasyczne `False`. |
| `params` | Słownik `nazwa → wpis` według tabeli poniżej; kolejność wpisów jest kolejnością kontrolek w GUI. |

**Cel pola `params`:** silnik i GUI mogą stroić siłę osadzania (np. `alpha`, `delta`, `k`) tak, aby porównywać algorytmy przy wspólnym poziomie niewidoczności (np. PSNR ≈ 40 dB) oraz ten sam algorytm przy różnych parametrach. Parametr siły musi wpływać na zniekształcenie monotonicznie i być opisany w `description`.

**Wpis parametru.** Każdy hiperparametr jest opisany wyłącznie w `PLUGIN_CONFIG["params"]`; GUI generuje z niego kontrolkę, a silnik, CLI (`--plugin klucz:nazwa=wartość`) i `test.py --param` walidują wartość – bez list parametrów poza wtyczką.

| Element | Wymagany | Reguła |
|---|---|---|
| nazwa (klucz słownika) | tak | Nazwa zmiennej: identyczna z argumentem nazwanym `__init__()` i z kluczem w `params` manifestu, `results.csv` i składni CLI; `snake_case`, ASCII (np. `q`, `level`, `delta`). |
| `type` | tak | `int`, `float`, `str` albo `bool` – typ wartości przekazywanej do `__init__()`. |
| `default` | tak | Wartość domyślna: identyczna z wartością domyślną argumentu `__init__()`, mieści się w dozwolonych wartościach; przy niej liczona jest `max_capacity_bits`. |
| `min`, `max` | `int`, `float` | Dozwolone wartości: przedział domknięty `[min, max]`; wtyczka sprawdza go w `__init__()` (wraz ze skończonością liczb: `NaN`/`inf` i `bool` jako liczba → `ValueError`), odczytując granice ze wspólnych stałych modułu lub `PLUGIN_CONFIG["params"]`. |
| `choices` | `str` | Dozwolone wartości: lista; `bool` przyjmuje `True` / `False` bez dodatkowych kluczy. |
| `tunable` | tak | `True` – parametr sterowalny: GUI generuje dla niego kontrolkę w kafelku wtyczki. `False` – parametr stały: GUI przekazuje `default` i pokazuje go jako stały. Flaga dotyczy wyłącznie GUI; silnik, CLI i `test.py --param` przyjmują nadpisanie każdego parametru (odtwarzalność zapisanych sesji). |
| `symbol` | nie | Oznaczenie z artykułu (np. `"Q"`, `"L"`, `"α"`, `"Δ"`); etykieta kontrolki ma postać `symbol (nazwa)`, bez symbolu – sama nazwa. |
| `description` | tak | Jedno zdanie: rola w równaniu lub rysunku artykułu i kierunek wpływu na zniekształcenie lub odporność. |

**Dobór parametrów sterowalnych (`tunable`)** zależy od algorytmu i wynika z artykułu: sterowalne są parametry, których wpływ na kompromis niewidoczność–odporność–pojemność artykuł bada lub podaje w równaniach i wykresach (siła, krok kwantyzacji, poziom dekompozycji, liczba nośników, a także wariant trybu ekstrakcji porównywany w publikacji – np. `extraction_levels` w DWT według Kundur i Hatzinakos, 1998, rys. 3). Stałe są klucz (`seed`), wybór falki/położenia siatki bazowej, zabezpieczenia numeryczne i parametry techniczne środowiska (plik wag, urządzenie). Przykład – DWT (`dwt_plugin.py`, Q, L i tryb ekstrakcji):

```python
"params": {
    "seed": {"default": 42, "type": "int", "min": 0, "max": 2**31 - 1, "tunable": False,
             "description": "Klucz: ziarno permutacji przypisującej bity pozycjom każdego poziomu."},
    "wavelet": {"default": "db5", "type": "str", "choices": WAVELET_CHOICES, "tunable": False,
                "description": "Falka dekompozycji (artykuł: Daubechies 10-pt = db5)."},
    "level": {"default": DEFAULT_LEVEL, "type": "int", "min": MIN_LEVEL, "max": MAX_LEVEL, "tunable": True,
              "symbol": "L", "description": "Liczba poziomów dekompozycji L; pojemność = (512 / 2^L)^2 bitów."},
    "q": {"default": 3, "type": "int", "min": 1, "max": 32, "tunable": True, "symbol": "Q",
          "description": "Parametr kwantyzacji Q z równania (2); większe Q zmniejsza zniekształcenie i odporność."},
    "extraction_levels": {"default": "all", "type": "str", "choices": EXTRACTION_LEVEL_CHOICES, "tunable": True,
                          "description": "Poziomy głosujące przy ekstrakcji: wszystkie albo tylko najgrubszy (coarsest poprawia odporność na JPEG/filtrację)."},
},
```

GUI pokazuje dla DWT kontrolki `L (level)`, `Q (q)` oraz `extraction_levels`, a `seed` i `wavelet` jako wartości stałe.

### 1.4. Obraz referencyjny (`reference_image`) i ślepota
* Silnik przekazuje `reference_image` **wyłącznie** wtyczkom z `is_blind=False`. Wtyczka ślepa dostaje `None` i musi dawać ten sam wynik niezależnie od wartości tego argumentu.
* **Terminologia ścisła:** w docstringach i dokumentacji stosuje się wyłącznie podział dwuwartościowy zgodny z `is_blind`: `ślepa` (`Blind`, `is_blind=True`) albo `nieślepa` (`Non-Blind`, `is_blind=False`). Zakazuje się nazywania wtyczki wymagającej oryginalnego `reference_image` mianem „Semi-Blind”.
* `reference_image` to **oryginalny, nieoznakowany obraz nośny w przestrzeni wtyczki**: kanał Y `(512, 512)` dla `"Grayscale"` albo `(512, 512, 3)` dla `"RGB"`, `uint8`, przed atakami.
* Wtyczka nieślepa wywołana z `reference_image=None` zgłasza `ValueError` z czytelnym komunikatem.
* **Zakaz danych pomocniczych wyprowadzonych z ładunku.** Ekstrakcja nie może korzystać z macierzy, kluczy ani statystyk obliczonych z `payload_bits` lub z logo (np. `U_w`, `V_w` znaku w schematach typu Liu-Tan). Takie schematy „wyciągają” dowolny znak, którego macierze się poda (atak niejednoznaczności: Zhang i Li, 2005; Rykaczewski, 2007), więc BER przestaje mierzyć cokolwiek. Algorytm z artykułu, który tego wymaga, należy zaimplementować w wariancie z referencją pochodzącą tylko z obrazu nośnego i opisać to w sekcji „Odstępstwa od artykułu”.
* Dozwolone są klucze wyprowadzone deterministycznie z `seed` (permutacje bloków, sekwencje PN), bo są stałą algorytmu, a nie funkcją ładunku.

---

## 2. Od Artykułu do Wtyczki – Lista Kroków

1. **Identyfikacja domeny i przestrzeni.** Wyznacz `domain` i `supported_colorspaces`. Metody klasyczne operują na kanale Y; modele DL na RGB.
2. **Wypisanie równań osadzania.** Przepisz z artykułu numery równań, symbole i ich znaczenie. Każde równanie ma jedną metodę `_nazwa_kroku` w klasie.
3. **Reguła decyzyjna ekstrakcji.** Ustal, jak z odebranej wartości powstaje bit (próg, najbliższy węzeł kraty QIM, znak korelacji, porównanie z referencją).
4. **Dane pomocnicze → `is_blind`.** Jeżeli reguła wymaga czegokolwiek poza obrazem i stałymi z `__init__()`, sprawdź sekcję 1.4: oryginał nośnika → `is_blind=False`; dane z ładunku → zakazane, wymagany wariant zastępczy.
5. **Pojemność dla 512x512.** Policz liczbę jednostek nośnych (bloki, współczynniki, kafle) i bitów na jednostkę według sekcji 4. Wpisz `max_capacity_bits` i `supported_profiles`.
6. **Hiperparametry.** Wszystkie stałe liczbowe z artykułu (siła, krok, pozycje współczynników, falka, poziom, rozmiar bloku) trafiają do `params` z wartościami domyślnymi z artykułu.
7. **Docstring modułu** (sekcja A szablonu z `projekt.md`) zawiera dodatkowo:
   * mapowanie `Równanie (n) → metoda _krok`,
   * sekcję **„Odstępstwa od artykułu”**: każde odejście (inny rozmiar obrazu, wariant z referencją, zmieniona pozycja współczynnika, kodowanie nadmiarowe) z jednozdaniowym uzasadnieniem. Brak odstępstw zapisz jawnie jako „Brak”.
8. **Implementacja i weryfikacja** według sekcji 5.

---

## 3. Wspólne Reguły Numeryczne

* **Precyzja.** Obliczenia w `float64` (`cv2.dct` / `cv2.idct` wymagają `float32` – rzutuj tylko na czas wywołania).
* **Zaokrąglenie jest niejawnym atakiem.** Każde `embed()` kończy się kwantyzacją do `uint8`, która dodaje błąd do ±0.5 na piksel. Margines osadzania (siła, krok QIM, próg) musi być dobrany tak, by bez ataku BER = 0. Typowy objaw zbyt małego marginesu: BER rzędu 0.01–0.05 bez żadnego ataku.
* **Obcinanie do [0, 255].** W obszarach bardzo jasnych i ciemnych `np.clip` niszczy część modyfikacji. Rozwiązania z artykułu (np. kompensacja, pomijanie bloków nasyconych) implementuj jawnie; jeśli artykuł ich nie przewiduje, odnotuj to w „Odstępstwach”.
* **Wyrównanie rozmiarów.** 512 = 64 × 8, więc siatka 8x8 jest dokładna. Podpasmo DWT poziomu L ma bok 512 / 2^L. Używaj `mode="periodization"` w `pywt`, aby rozmiary były dokładnie potęgami dwójki, a rekonstrukcja dawała `(512, 512)` bez przycinania.
* **Kolejność bitów.** Bit `i` ładunku trafia do jednostki nośnej o indeksie `i` w ustalonej kolejności: rastrowo albo według permutacji `np.random.default_rng(self.seed).permutation(n_units)`. Ta sama kolejność obowiązuje w `extract()`.
* **Nadmiar pojemności.** Gdy jednostek jest więcej niż bitów, albo przerwij po ostatnim bicie, albo zastosuj zadeklarowaną redundancję (`params["redundancy"]` lub opis w `description`) z głosowaniem większościowym w `extract()`. Redundancja nie może być ukryta.
* **Niedobór pojemności.** Profilu przekraczającego `max_capacity_bits` nie deklaruj; w modelach blokowych i DL najpierw rozważ kafelkowanie (np. 16 kafli × 64 bity = 1024 bity, §4.6). Gdy silnik mimo to przekaże dłuższy ładunek (albo bieżące `params` zmniejszą pojemność), `embed()` osadza pierwsze `K = effective_capacity_bits()` bitów, a `extract()` dopełnia wynik zerami do `expected_length`. Silnik i `test.py` liczą wtedy BER i NCC wyłącznie na pierwszych `min(len(payload), K)` bitach i raportują rzeczywiste `bpp`; dopełnienie zerami służy tylko wizualnej rekonstrukcji niepełnego logo w GUI. Nigdy nie obcinaj po cichu ładunku profilu zadeklarowanego przy domyślnych `params`.
* **Ekstrakcja z obrazu nieznakowanego (plan FPR).** `extract()` jest wywoływane w planie analizy FPR (`03_TOOLS_AND_ENV.md` §3.1) także na czystych obrazach naturalnych bez osadzonego znaku — musi zawsze zwrócić poprawny wektor `{0, 1}` długości `expected_length` bez wyjątków, dzielenia przez zero i `NaN`. Dla wtyczki nieślepej (`is_blind=False`) plan FPR przekazuje jako `reference_image` inny nieznakowany nośnik (sąsiedni obraz w zestawie), więc `extract()` nie może zakładać niewielkiej różnicy między `watermarked_image` a `reference_image`.
* **Determinizm.** Wyłącznie `np.random.default_rng(self.seed)` tworzony lokalnie w metodzie. Zakaz `np.random.seed`, `random` i globalnego stanu.
* **Brak stanu między `embed()` a `extract()`.** `extract()` korzysta tylko z `watermarked_image`, `expected_length`, `reference_image` (gdy `is_blind=False`) oraz atrybutów ustawionych w `__init__()`.

---

## 4. Reguły dla Rodzin Algorytmów

### 4.1. Tabela pojemności (obraz 512x512, domyślne konfiguracje)
| Rodzina | Jednostka nośna | Liczba jednostek | Bity / jednostkę | Pojemność | Profile |
|---|---|---|---|---|---|
| DCT | blok 8x8 kanału Y | 64 × 64 = 4096 | 1 / 8 | 4096 / 32 768 | A, B / A, B, C |
| DWT (L1) | współczynnik lub blok 2x2 podpasma 256x256 | 65 536 / 16 384 | 1 | 65 536 / 16 384 | A, B, C / A, B |
| DWT (L2) | współczynnik podpasma 128x128 | 16 384 | 1 | 16 384 | A, B |
| DWT (L3) | współczynnik podpasma 64x64 | 4096 | 1 | 4096 | A, B |
| DWT-DCT | blok 8x8 podpasma L1 | 32 × 32 = 1024 | 1 / 4 | 1024 / 4096 | A / A, B |
| DWT-SVD | blok 4x4 podpasma LL L1 | 64 × 64 = 4096 | 1 | 4096 | A, B |
| DL HiDDeN-64 (Dodatek D3) | kafel 128x128 RGB | 4 × 4 = 16 | 64 | 1024 | A |

Tabela podaje typowe konfiguracje. Profil C w kolumnie „Profile” dotyczy wyłącznie Dodatku D1. Wtyczka liczy własną pojemność z rzeczywistych `params` i zapisuje ją w `max_capacity_bits`.

### 4.2. DCT (blokowe 8x8)
* **Potok:** Y → `float64` → siatka 64 × 64 bloków 8x8 → `cv2.dct(block.astype(np.float32))` → modyfikacja współczynników → `cv2.idct` → złożenie → `clip/round/uint8`.
* **Wybór współczynników:** pasmo średnich częstotliwości (np. pozycje zigzag 10–25, w tym pary `(4,1)/(3,2)`, `(2,3)/(3,2)`). Unikaj DC `(0,0)` – widoczne artefakty blokowe – oraz wysokich częstotliwości, które usuwa kompresja JPEG. Pozycje są `params`.
* **Reguły osadzania (najczęstsze w literaturze):**
  * *Porównanie par (Koch-Zhao):* bit 1 → `C(u1,v1) − C(u2,v2) ≥ k`, bit 0 → `≤ −k`; ekstrakcja przez znak różnicy. `k` jest parametrem siły.
  * *QIM / Dither Modulation:* `C' = Δ · round((C − d_b) / Δ) + d_b`, gdzie `d_0 = −Δ/4`, `d_1 = +Δ/4`; ekstrakcja przez najbliższą kratę. `Δ` jest parametrem siły.
  * *Rozpraszanie widma (PN):* dodanie `α · PN_b` do współczynników; ekstrakcja przez znak korelacji z sekwencją PN z `seed`.
* **Rozróżnienie wariantów DCT (kruchy RDH vs odporny średniopasmowy – cel 12):** bazowa wtyczka `dct_plugin.py` (Chang i in., 2007) realizuje odwracalne ukrywanie danych (RDH) na parach wysokoczęstotliwościowych i z natury jest krucha wobec JPEG i szumu. Odporna metoda średniopasmowa DCT (np. porównanie par współczynników / DCT-QIM) lub lepiej dopasowany algorytm z literatury (cel 12, `audyt_poprawki.md` §12) powstaje jako niezależny plik `<rodzina>_<algorytm>_plugin.py` (np. `dct_pairs_plugin.py`, `dct_qim_plugin.py` – nazwa identyfikuje algorytm, nie autora) wyłącznie na podstawie niniejszego dokumentu i `projekt.md`.
* **Profil C (Dodatek D1):** 8 współczynników na blok (8 bitów), co wymaga jawnej listy 8 pozycji w `params`.

### 4.3. DWT (falkowe)
* **Potok:** `coeffs = pywt.wavedec2(Y, wavelet, level=L, mode="periodization")` → modyfikacja wybranego podpasma → `pywt.waverec2(coeffs, wavelet, mode="periodization")`.
* **Nazewnictwo podpasm:** `pywt` zwraca `[cA_L, (cH_L, cV_L, cD_L), …, (cH_1, cV_1, cD_1)]`. Artykuły różnie nazywają `LH` i `HL`. W docstringu zapisz jawnie, której tablicy `pywt` odpowiada podpasmo z artykułu.
* **Skala współczynników:** dla ortonormalnej falki Haar współczynniki aproksymacji poziomu L mieszczą się w `[0, 255 · 2^L]`. Krok kwantyzacji i siła muszą skalować się z poziomem; wartość z artykułu dla innej normalizacji wymaga przeliczenia i wpisu w „Odstępstwach”.
* **Kompromis podpasm:** `cA` (LL) – największa odporność, większa widoczność; `cD` (HH) – najmniejsza widoczność, najsłabsza odporność na JPEG i filtrację. Falka (`haar`, `db2`, …), poziom i podpasmo są `params`.
* **Osadzanie:** QIM na pojedynczych współczynnikach lub na średniej bloku współczynników (odporniejsze), albo addytywnie `C' = C + α · w` z ekstrakcją progową.

### 4.4. DWT-DCT (hybryda)
* **Potok osadzania:** DWT (poziom L) → wybór podpasma → podział podpasma na bloki 8x8 (lub 4x4) → DCT każdego bloku → modyfikacja współczynników średnich częstotliwości → IDCT bloków → złożenie podpasma → IDWT.
* **Potok ekstrakcji:** ta sama sekwencja do momentu odczytu współczynników; odwrotne transformaty nie są potrzebne.
* **Kolejność odwracania** jest odwrotna do kolejności transformat: najpierw IDCT, potem IDWT. Odwrócenie tej kolejności to częsty błąd dający BER ≈ 0.5.
* **Pojemność:** podpasmo L1 256x256 daje 1024 bloki 8x8 (Profil A przy 1 bicie/blok, B przy 4 bitach/blok) albo 4096 bloków 4x4.
* **Reguły osadzania** w blokach DCT jak w 4.2 (w schematach typu Al-Haj najczęściej korelacja z dwiema sekwencjami PN z `seed`).

### 4.5. DWT-SVD
* **Potok:** DWT (zwykle L1, podpasmo `cA`) → bloki 4x4 → `U, S, Vt = np.linalg.svd(block)` → modyfikacja `S` → `U @ np.diag(S') @ Vt` → złożenie → IDWT.
* **Wariant ślepy (`is_blind=True`):** kwantyzacja QIM największej wartości osobliwej `S[0]` każdego bloku z krokiem `Δ`; ekstrakcja przez najbliższą kratę dla `S[0]` odebranego bloku. Po rekonstrukcji i zaokrągleniu `S[0]` dryfuje, więc `Δ` musi zapewnić margines z sekcji 3.
* **Wariant nieślepy (`is_blind=False`):** addytywna modyfikacja `S' = S + α · b`, gdzie `b ∈ {−1, +1}`. Ekstrakcja: ten sam potok DWT-SVD wykonany na `reference_image` daje `S_ref`; bit = `1`, gdy `S_odebrane[0] − S_ref[0] > 0`. Bez `reference_image` → `ValueError`.
* **Zakazane:** przechowywanie lub odtwarzanie `U_w`, `V_w`, `S_w` znaku wodnego (sekcja 1.4). Schematy osadzające macierz logo przez SVD (Liu-Tan, Ganic-Eskicioglu) implementuj jako wariant bitowy z referencją nośnika i opisz w „Odstępstwach”.
* **Uwaga numeryczna:** `np.linalg.svd` zwraca wartości osobliwe posortowane malejąco; modyfikacja nie może naruszyć tej kolejności, bo ekstrakcja odczyta wtedy inną wartość. Jeśli wartość po kwantyzacji spełnia `S'[0] < S'[1]`, podnieś ją o `Δ` (węzły tego samego bitu leżą co `Δ`, więc bit się nie zmienia). Równość `S'[0] = S'[1]` nie zamienia kolejności i w liczbach zmiennoprzecinkowych zachodzi tylko w bloku zerowym (`S = 0`, obszar płaski), który dla bitu 0 pozostaje zerowy i odczytuje się poprawnie; wymuszenie ostrej nierówności nadałoby mu energię `Δ` i w obszarach nasyconych obniżyło PSNR (o ok. 3,6 dB na `src/example.png`) bez zysku odporności. QIM nie jest niezmiennicza względem skalowania amplitudy: filtracja dolnoprzepustowa tłumi `S[0]` bloków podpasm szczegółów i może odwracać bity (BER > 0,5). Zachowanie na blokach płaskich (`S[0] ≈ 0`) oraz w filtracji dolnoprzepustowej odnotuj w „Odstępstwach”.

### 4.6. Deep Learning (HiDDeN i pokrewne) – Dodatek D3
Sekcja opisuje dodatek opcjonalny, realizowany wyłącznie na wyraźne polecenie użytkownika, w najprostszej implementacji.

**Architektura w pliku wtyczki.** Klasy `nn.Module` (`Encoder`, `Decoder`, `MetaEncoder`, `MetaDecoder`) definiuje się na poziomie modułu wtyczki, bez importu zewnętrznych repozytoriów i bibliotek spoza `requirements.txt`. Skrypt treningowy importuje te same klasy z wtyczki – jedno źródło architektury dla treningu i inferencji.

**Warianty wag.** Parametr `checkpoint` wskazuje plik w `plugins/deep_learning/checkpoints/` z listy `choices` (`hidden_replicate.pth`, `hidden64.pt`; wagi z innego pliku wymagają dopisania nazwy do `CHECKPOINT_CHOICES`); wariant wybiera zawartość pliku (klucze `encoder_decoder` i `params` → wagi Meta, klucz `meta` → wagi własne). Obsługiwany jest wyłącznie Profil A (1024 bity).
* **Domyślny: wagi Meta `hidden_replicate.pth`** – replikacja HiDDeN z repozytorium facebookresearch/stable_signature (katalog `hidden/`, Fernandez i in., ICCV 2023): L = 48 bitów, trening na obrazach 256x256 z augmentacjami crop, resize i JPEG. Licencja CC-BY-NC 4.0, dlatego plik nie trafia do repozytorium: użytkownik pobiera go według `README.md` i sprawdza SHA-256 `5a83d4d5c85f6d58abef7d1083d559dae1eb9171bf63ca0e0c13016fd4741443`.
  * Architektura (klasy `MetaEncoder`, `MetaDecoder` przepisane w pliku wtyczki): bloki Conv-BN (eps = 1e-3)-GELU; koder 4 bloki na obrazie, blok po złączeniu kanałów (wiadomość, cechy, obraz), splot 1x1 i tanh; dekoder 8 bloków, blok do 48 kanałów, średnia przestrzenna, `Linear(48, 48)`. Obraz w [0, 1] normalizowany statystykami ImageNet, wiadomość ±1, bit = logit > 0.
  * **Przydział bitów:** 64 kafle 64x64 × 48 = 3072 miejsca = 1024 bity × 3 kopie. Kopia `r` zajmuje miejsca `[1024·r, 1024·(r+1))`, miejsce `s` leży w kaflu `s // 48` w kolejności rastrowej. Odczyt: znak sumy logitów trzech kopii (jak `redundancy` w kodzie źródłowym). Profil B (kafle 32x32) nie jest deklarowany: BER ≈ 0,3 przy 40 dB.
  * Osadzanie: `I_w = I + strength · JND(I) · Δ` w przestrzeni znormalizowanej, gdzie Δ to wyjście kodera, a mapę JND (`hidden/attenuations.py`) liczy się na całym obrazie 512x512.
  * `__init__()` porównuje `params` checkpointu (`num_bits`, `redundancy`, głębokości, kanały, `use_tanh`) z `META_EXPECTED_PARAMS` i przy niezgodności zgłasza `ValueError`.
* **Alternatywny: wagi własne `hidden64.pt`** z `training/train_hidden.py` – wariant HiDDeN-64: kafle 128x128, L = 64, 4 × 4 kafle × 64 bity = 1024 bity; bity `[64·k, 64·(k+1))` trafiają do kafla `k` w kolejności rastrowej. Po 400 epokach BER bez ataku ≈ 0,29 (wynik negatywny, `logs/dev_journal.md`); plik pozostaje w repozytorium jako udokumentowana próba (wyjątek w `.gitignore`).

**Kontrakt checkpointu własnego** (`hidden64.pt`):
```python
{
    "state_dict": {"encoder": ..., "decoder": ...},
    "meta": {
        "architecture": "HiDDeN",
        "version": "1.0.0",
        "block_size": 128,
        "message_length": 64,
        "message_encoding": "binary01",     # binary01 | bipolar
        "normalization": "minus1_plus1",    # x / 127.5 - 1
        "noise_layers": ["Identity", "Quantization", "JpegMask", "Crop"],
    },
}
```
* `__init__()` ładuje checkpoint dokładnie raz: `torch.load(path, map_location=device, weights_only=True)` w kontekście `torch.serialization.safe_globals([argparse.Namespace])` (checkpoint Meta przechowuje parametry treningu jako `Namespace`), gdzie `path = Path(__file__).parent / "checkpoints" / checkpoint`, a `checkpoint` i `device` są `params`. To jedyna dozwolona operacja dyskowa we wtyczce.
* `__init__()` porównuje `meta` z `CHECKPOINT_META` (`block_size`, `message_length` → `max_capacity_bits`) i przy niezgodności zgłasza `ValueError`. Brak pliku → `FileNotFoundError`. Zakaz cichego działania na losowych wagach.
* Po załadowaniu: `model.eval()` (BatchNorm używa statystyk z treningu) i `requires_grad_(False)`.

**Inferencja.**
* `embed()`: RGB `uint8` → `float32` → normalizacja wariantu → kafle jako jeden batch → `with torch.no_grad():` koder → siła → złożenie kafli → denormalizacja → `clip/round/uint8`.
* `extract()`: ten sam podział → dekoder → reguła bitu wariantu (wagi Meta: znak sumy logitów kopii; wagi własne: próg `0.5` dla `binary01`) → 1024 bity w kolejności ładunku.
* Urządzenie z `params["device"]` (domyślnie `"cpu"`), `requires_gpu=False`, jeśli model działa na CPU. Weryfikacja determinizmu odbywa się na CPU; operacje cuDNN mogą być niedeterministyczne.
* **Siła (`params["strength"]`, zakres 0.1–3.0):** wagi Meta – mnożnik `JND · Δ`; wagi własne – `I_w = I_co + strength · (I_en − I_co)` przed denormalizacją. Wartość domyślna jest kalibrowana do PSNR 40 ± 1 dB na `src/example.png` (§5) dla wag domyślnych, także gdy BER bez ataku przekracza 0.01 (porównanie z metodami klasycznymi przy równym PSNR; decyzja użytkownika): `strength = 1.0` daje 40,05 dB i BER 0,043, a BER ≤ 0.01 osiąga `strength = 2.0` (34,1 dB). Dla `hidden64.pt` 40 dB daje `strength ≈ 0.6`. Parametr nie występuje w artykule – opis w „Odstępstwach”.
* Domyślny checkpoint: `hidden_replicate.pth` (poza repozytorium); `hidden64.pt` to jedyny plik wag objęty repozytorium (wyjątek w `.gitignore`).

**Trening (poza wtyczką, wyłącznie wagi własne).**
* Skrypt `training/train_hidden.py` w korzeniu projektu – nie w `plugins/`, bo trening czyta zbiór danych i zapisuje checkpointy. Uruchomienie: `python -m training.train_hidden --data workspace/datasets/<nazwa>`.
* Dane: `workspace/datasets/` (np. podzbiór COCO), losowe wycinki 128x128.
* Warstwy szumu: **kwantyzacja `uint8`** (zaokrąglenie z estymatorem straight-through) stosowana zawsze, bo inferencja kończy się `np.round` – bez niej BER bez ataku nie będzie zerowy; następnie dla każdego minibatcha losowo `Identity`, `JpegMask` (5 × 5 współczynników DCT w Y, 3 × 3 w U, V) albo `Crop` (p = 0.035), z parametrami z artykułu.
* Skrypt zapisuje checkpoint w formacie powyżej, z kompletnym `meta`.

---

## 5. Weryfikacja Wtyczki

1. `python test.py --plugin plugins/<podkatalog>/<plik>_plugin.py --profile <X>` dla **każdego** profilu z `supported_profiles` → `WYNIK: ZALICZONO` (flagi logiczne w `--param` przyjmują wyłącznie `true`/`false`, spójnie z CLI i GUI). `test.py` korzysta z `core.payload_mgr`, `core.image_mgr` i `core.metrics` i sprawdza m.in.:
   * sygnaturę `extract()` z `reference_image`, dziedziczenie `WatermarkPlugin` po `BasePlugin` i zgodność `__init__()` z `params`,
   * spójność `supported_profiles` z `max_capacity_bits` oraz ocenę metryk na rzeczywistej pojemności `effective_capacity_bits()`,
   * kontrakt typów i kształtów, brak modyfikacji wejścia, determinizm,
   * dozwolone wartości pól `PLUGIN_CONFIG` (`domain`, `supported_colorspaces`, `is_blind`, `requires_gpu`) według §1.3,
   * wpis każdego parametru według tabeli z §1.3 (`tunable` typu bool, niepusty `description`, `symbol` – jeśli jest – niepustym napisem, `min` i `max` dla `int`/`float`, `choices` dla `str`) oraz co najmniej jeden parametr sterowalny,
   * dla wtyczek ślepych – niezależność wyniku od `reference_image`; dla nieślepych – przekazanie referencji oraz `ValueError` przy `reference_image=None`,
   * BER bez ataku (domyślnie ≤ 0.01; cel: 0),
   * metryki informacyjne z `core.metrics`: PSNR (z `inf` przy `MSE = 0`) i SSIM (RGB), wycentrowane Pearsonowskie NCC w `[−1, 1]` (`03_TOOLS_AND_ENV.md` §3.1) oraz BER po ścieżce aplikacji (scalenie Y do RGB i ponowne rozdzielenie).
2. Pełny zestaw kontroli jednym poleceniem: `python test_plugin.py --plugin <plik>` – skan statyczny, rejestr, `test.py` dla każdego zadeklarowanego profilu, walidacja `params` w `__init__()` i potok silnika z 8 atakami (§7). Obowiązkowy dla wtyczki użytkownika; wtyczki klasyczne i szablon `plugins/plugin_template.py` (w kopii `<klucz>_plugin.py`) kończą go kodem 0. Wtyczka bazowa HiDDeN go nie przechodzi, bo wczytuje wagi (wyjątek z §4.6).
3. Kalibracja siły (wyłącznie profil A): `python test.py --plugin ... --profile A --param <nazwa>=<wartość> --psnr-range 39 41`; opcja `--psnr-range` zamienia PSNR (RGB) i SSIM (RGB) z metryk w kontrole. Wartość domyślna parametru siły daje na `src/example.png` dla profilu A **PSNR 40 ± 1 dB** (RGB) przy **SSIM ≥ 0.95** (`01_PROJECT_ASSUMPTIONS.md` §4.4); nie dotyczy LSB. Progi jakości nie obowiązują profilu B: ta sama siła osadza w nim 4× więcej bitów, co obniża PSNR o ok. 6 dB (np. DCT: 34,37 dB, SSIM 0,930), a PSNR i SSIM profilu B są metrykami raportowanymi. Zbiorczo: `python agents/tool/check_plugins.py --calibration` (kontrole jakości tylko w przebiegach profilu A).

`test.py` liczy BER w kanale Y z pominięciem scalenia do RGB, więc jest kontrolą kontraktu, a nie wynikiem pracy. BER w silniku może być nieznacznie wyższy (`01_PROJECT_ASSUMPTIONS.md` §2).
4. `pre-commit run --all-files` → wszystkie hooki `Passed`.
5. Wpis w `logs/dev_journal.md`, jeśli w trakcie wystąpił nieoczywisty problem numeryczny.

---

## 6. Antywzorce (odrzucenie wtyczki)

| Antywzorzec | Dlaczego |
|---|---|
| Atrybut ustawiony w `embed()` i czytany w `extract()` | Fałszywa ślepota; wyniki odporności są bezwartościowe. |
| Wtyczka ślepa korzystająca z `reference_image` | Zawyża odporność względem deklaracji `is_blind`. |
| Dane pomocnicze wyprowadzone z ładunku (`U_w`, `V_w`, kopia logo) | Atak niejednoznaczności; BER nie mierzy obecności znaku. |
| `**kwargs` w `__init__()` albo default różny od `params` | Literówki i rozjazd konfiguracji GUI z kodem. |
| Ciche obcięcie ładunku zadeklarowanego profilu | BER liczony na niepełnych danych. |
| `np.random.seed`, `random`, losowość bez `self.seed` | Brak powtarzalności eksperymentów. |
| `print`, logowanie, `open`, `cv2.imread/imwrite`, import GUI | Łamie izolację Zero I/O (wyjątek: `torch.load` w `__init__()` wtyczki DL). |
| Ładowanie wag w `embed()` / `extract()`, inferencja bez `torch.no_grad()` | Narzut I/O i wyciek pamięci VRAM w pętli benchmarku. |
| Zmiana rozmiaru obrazu lub przestrzeni barw wewnątrz wtyczki | To zadanie `ImageManager`; wtyczka dostaje gotowe dane. |

Antywzorce I/O, konsoli i globalnej losowości wykrywa bez wykonania kodu skan statyczny `test_plugin.py` (§7); stan między `embed()` a `extract()`, korzystanie z `reference_image` przez wtyczkę ślepą i rozjazd `params` z `__init__()` – kontrole `test.py` (§5). Dane pomocnicze z ładunku i zmianę rozmiaru wewnątrz wtyczki sprawdza przegląd kodu.

---

## 7. Wtyczka Użytkownika (Ładowanie z Pliku)

Własny algorytm dodaje się bez zmiany repozytorium: plik wskazany przyciskiem „Załaduj swój algorytm” w `Menu` (`gui.md` §7.1) albo komendą `python -m cli.cli_app import --plugin <plik>` przechodzi automatyczne testy `test_plugin.py` i po ich zaliczeniu trafia do `workspace/plugins/` (`02_ARCHITECTURE.md` §3, reguła 9). Obowiązują wszystkie reguły §1–§6; ten rozdział zbiera je w kolejności pracy autora.

**Kroki autora:**
1. Skopiuj szablon `plugins/plugin_template.py` jako `<klucz>_plugin.py`; klucz: małe litery ASCII, cyfry i `_`, na początku litera. Nazwa pliku (`<klucz>`) ma identyfikować algorytm, bez nazwiska autora i roku – źródło i autorzy są wymienieni wewnątrz pliku (docstring oraz `PLUGIN_CONFIG["source"]`, §1.1). Autor ma pełną swobodę wyboru klucza i nie musi znać listy wtyczek zainstalowanych w aplikacji – konflikt z kluczem wtyczki bazowej jest rozwiązywany automatycznie przy imporcie przez sufiks `_2`, `_3`, … bez zmiany pliku źródłowego. Szablon to działający przykład (QIM średniej bloku 8x8, `projekt.md` §4), który przechodzi wszystkie testy.
2. Zastąp docstring modułu według §2 krok 7 i `projekt.md` §3: źródło, domena, typ ekstrakcji, mapowanie równań na metody `_nazwa_kroku`, „Odstępstwa od artykułu”.
3. Wypełnij `PLUGIN_CONFIG` według §1.3: niepuste `name` (konflikt z inną wtyczką w rejestrze jest rozwiązywany automatycznie etykietą `<name> (<klucz>)` przy imporcie), `summary`, `source`, `params` z co najmniej jednym parametrem `tunable=True` i wartościami domyślnymi identycznymi z `__init__()`, `max_capacity_bits` i `supported_profiles` według §4.1.
4. Zaimplementuj kroki algorytmu; zachowaj sygnatury z §1.2, walidację obrazu, ładunku i parametrów chronionymi pomocnikami `BasePlugin` (§1.2: `self._validate_image(image)`, `self._validate_payload(payload_bits)`, `self._require_in_range(nazwa, wartość, min, max)`, `self._require_choice(nazwa, wartość, choices)`; kształt obrazu wynika z `supported_colorspaces`), dopełnienie zerami powyżej `effective_capacity_bits()` i końcowe `np.clip(np.round(img), 0, 255).astype(np.uint8)`. Gdy pojemność zależy od `params`, nadpisz `effective_capacity_bits()`. Dla `"RGB"` obraz ma kształt `(512, 512, 3)`; dla `is_blind=False` – §1.4 (referencję sprawdź tym samym `_validate_image(reference_image, "reference_image")`).
5. Skalibruj parametr siły do PSNR 40 ± 1 dB dla profilu A (§5); wartość poza zakresem daje ostrzeżenie, nie odrzucenie.
6. Sprawdź plik: `python test_plugin.py --plugin <plik>`; kod 0 („WYNIK: PRZYJĘTO”) oznacza, że aplikacja go przyjmie. Następnie wczytaj go w `Menu` albo w CLI.

**Ograniczenia** (sprawdzane bez wykonania kodu):
* Jeden samodzielny plik; importy wyłącznie z listy `ALLOWED_IMPORTS` w `test_plugin.py`: `numpy`, `cv2`, `pywt`, `scipy`, `skimage`, `torch`, `torchvision`, `plugins.base_plugin` oraz `__future__`, `abc`, `collections`, `dataclasses`, `enum`, `functools`, `itertools`, `math`, `numbers`, `typing`. Bez importów względnych.
* Zero I/O (§6): bez `open`, `print`, `input`, `eval`, `exec`, `compile`, `__import__`, `cv2.imread`/`imwrite`/`imshow`, `np.load`/`save`, `torch.load`/`save`, `torch.hub`, `skimage.io`, `scipy.io`, `torchvision.io`, `imageio`. Skan AST rozpoznaje obiekt/moduł wywołania, aby prywatne lub instancyjne metody pomocnicze (np. `self.load()`, `self.save()`) nie wywoływały fałszywych odrzuceń. Wtyczka użytkownika nie wczytuje wag – wyjątek z §4.6 dotyczy wyłącznie wtyczki bazowej HiDDeN.
* Losowość wyłącznie z `np.random.default_rng(self.seed)` (§3); `np.random.seed`, `np.random.rand` itd. są odrzucane.
* Skan statyczny wymusza izolację, ale nie jest piaskownicą: import wtyczki wykonuje jej kod z uprawnieniami użytkownika. Wczytuj wyłącznie pliki, którym ufasz.

**Testy przy wczytaniu** (`test_plugin.py` w osobnym procesie, limit `engine.PLUGIN_TEST_TIMEOUT_S` = 600 s; niezaliczona grupa zatrzymuje następne):

| Grupa | Kontrole |
|---|---|
| Plik | nazwa `<klucz>_plugin.py`, składnia Pythona w UTF-8 |
| Skan statyczny | dozwolone importy, brak wywołań I/O (w tym `skimage.io`/`scipy.io`/`torchvision.io`/`torch.hub`/`imageio`) i konsoli bez fałszywych alarmów dla metod `self.*`, brak globalnego generatora `numpy.random`, `PLUGIN_CONFIG` i `WatermarkPlugin` na poziomie modułu |
| Import i rejestr | import modułu, klucze wymagane z §1.3, dziedziczenie po `BasePlugin`; automatyczne rozwiązanie konfliktów bez odrzucenia (z ostrzeżeniem): klucz pokrywający się z wtyczką bazową otrzymuje pierwszy wolny sufiks `<klucz>_2`, …, a powtórzone `name` jest rozróżniane etykietą `<name> (<klucz>)` |
| Kontrakt | `supported_profiles` z `payload_mgr.PROFILES`; wszystkie kontrole `test.py` (§5) dla każdego zadeklarowanego profilu; spójność `effective_capacity_bits()` (§1.2): przy domyślnych `params` dodatnia liczba całkowita równa `max_capacity_bits`, a dla losowego ładunku dłuższego od pojemności `K` `extract()` zwraca zera od bitu `K` i odczytuje (nie dopełnia zerami) ostatnie z `min(K, najdłuższy zadeklarowany profil)` bitów ocenianych przez silnik – gdy wtyczka nadpisuje metodę, także dla każdego parametru na granicy `min`/`max` i w każdej innej wartości `choices`; bezpieczna ekstrakcja z obrazu nieznakowanego (plan FPR, §3): `src/example.png`, dla wtyczki nieślepej z obróconą o 180° kopią jako `reference_image`, w `np.errstate(divide="raise", invalid="raise")` – dzielenie przez zero lub `NaN` w obliczeniach `numpy` odrzuca wtyczkę (np. `np.where(x != 0, a / x, 0)` zastąp `np.divide(a, x, out=..., where=x != 0)`); `ValueError` z `__init__()` dla wartości spoza `min`/`max`/`choices` i liczb nieskończonych każdego parametru |
| Silnik | wykrycie przez `engine.discover_plugins()` i `engine.run` na `src/example.png` z 8 atakami klasycznymi (bez ataków DL i bez importu `torch`) dla każdego profilu w tymczasowym `workspace/`: bez błędów, wiersz `none` i wiersz każdego ataku w `results.csv` |

Pakiet `plugin.md` + `projekt.md` + `plugins/plugin_template.py` + `test.py` + `test_plugin.py` stanowi kompletną, samowystarczalną specyfikację wdrożeniową dla zewnętrznego inżyniera (cel 12, `audyt_poprawki.md` §12), bez konieczności analizowania kodu `core/`, `cli/` ani `gui/`.

Informacyjnie, z ostrzeżeniem i bez odrzucenia (decyzja użytkownika 2026-11-24): PSNR (RGB) profilu A poza 39–41 dB i SSIM < 0,95 dla domen innych niż `Spatial` oraz BER wiersza `none` w silniku powyżej `metrics.BER_MAX_UNATTACKED`. Ostrzeżenie (bez odrzucenia) generuje też automatyczne rozwiązanie konfliktu klucza z wtyczką bazową (`<klucz>` → `<klucz>_2`, …) oraz powtórzonej nazwy `name` (`<name>` → `<name> (<klucz>)`). Uwaga do wyników benchmarku: niespełnienie progów roboczych w wierszu bazowym `none` (`03_TOOLS_AND_ENV.md` §3.2) blokuje `passed = True` we wszystkich wierszach z atakami dla danej gałęzi (warunek spójności bazowej).

**Wynik:** wtyczka zaliczona jest kopiowana do `workspace/plugins/<klucz_docelowy>_plugin.py` (przy konflikcie z kluczem wtyczki bazowej pod pierwszym wolnym sufiksem `_2`, `_3`, …; przy wspólnym `name` wyświetlana jako `<name> (<klucz_docelowy>)`) i od razu dostępna we wszystkich zakładkach i w CLI (kafelek `Menu` z chipem „Użytkownika”); niezaliczona nie jest zapisywana, a GUI i CLI pokazują niezaliczone kontrole ze szczegółami (np. `linia 99: print()`). Ponowne wczytanie pliku o kluczu istniejącej wtyczki użytkownika zastępuje tę wtyczkę. Usunięcie: przycisk „Usuń” na kafelku albo `plugins --remove <klucz>`; plik źródłowy pozostaje, a sesje, które używały wtyczki, zachowują wyniki.
