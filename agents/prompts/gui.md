# Przewodnik stylu GUI (cel 7, zadania 7.1–7.2)

Plik uzupełnia użytkownik. Agent czyta go przed zadaniami 7.1 i 7.2 i traktuje każdy wpis jako wymaganie.
Wymagania funkcjonalne GUI nie są tu powtarzane, a jedynie wskazywane odwołaniem do pliku źródłowego.
Ten plik opisuje wyłącznie **wygląd i układ**.

Prototyp referencyjny (pliki `.tsx`) znajduje się w `example/gui/`. Jest wzorcem wyłącznie dla trzech elementów:
górnego paska nawigacji (`components/layout/Navbar.tsx`), ciemnej palety Slate/Navy oraz układu widoków „Studio”
(`components/views/*View.tsx`). Pozostałe elementy prototypu nie są wymaganiem (§9).

---

## 1. Ograniczenia niezmienne (z dokumentacji projektu)

Poniższe ograniczenia wynikają z innych plików i mają pierwszeństwo przed opisem stylu:

| Ograniczenie | Źródło |
|---|---|
| Zakładki, pliki widoków i odpowiadające im funkcje silnika | `02_ARCHITECTURE.md` §4 |
| Zero logiki obliczeniowej w GUI; jedna akcja = jedno wywołanie `core.engine` lub `core.storage_mgr` | `CLAUDE.md` §1, `instrukcje.md` 7.1 |
| Biblioteki: `streamlit`, `pandas`, `plotly`; `numpy` wyłącznie do formatowania podglądu. GUI nie importuje `cv2`, `PIL`, `torch` ani modułów `cli/`; obrazy i logo wczytuje funkcjami `core` | `03_TOOLS_AND_ENV.md` §2, `CLAUDE.md` §1 |
| Stan aplikacji to pliki sesji, nie `st.session_state` jako źródło wyników | `02_ARCHITECTURE.md` §3 |
| Kolumny `results.csv` i raport zbiorczy (średnia ± odchylenie, `n`) | `02_ARCHITECTURE.md` §3 |
| Progi kolumny `passed` | `03_TOOLS_AND_ENV.md` §3.2 |
| Liczba miejsc po przecinku metryk (zgodna z CLI) | `cli/cli_app.py`, stała `METRIC_DECIMALS` |
| Nowe pliki (np. `gui/.streamlit/config.toml`, zrzuty wzorcowe) wymagają wpisu w drzewie | `05_PROJECT_STRUCTURE.md` |

---

## 2. Motyw (`gui/.streamlit/config.toml`)

Wartości trafiają do sekcji `[theme]` pliku `gui/.streamlit/config.toml`, który Streamlit wczytuje z katalogu skryptu
`gui/app.py`. Plik tworzy agent w zadaniu 7.1 (lub 7.2) i dopisuje go do `05_PROJECT_STRUCTURE.md`.

| Parametr | Znaczenie | Wartość |
|---|---|---|
| `base` | `light` albo `dark` | `dark` |
| `primaryColor` | kolor akcentu (przyciski główne, zaznaczenia) | `#3B82F6` |
| `backgroundColor` | tło obszaru głównego | `#0F172A` |
| `secondaryBackgroundColor` | tło pól formularzy i kontenerów | `#1E293B` |
| `textColor` | kolor tekstu | `#F8FAFC` |
| `font` | `sans serif`, `serif` albo `monospace` | `sans serif` |

* **Obsługa trybu jasnego i ciemnego (Light / Dark Mode):** Domyślnym motywem konfiguracyjnym jest ciemny motyw laboratoryjny (`Slate / Navy` wzorowany na prototypie z `example/gui/`). Użytkownik może przełączyć motyw na jasny (`Light`) lub systemowy w natywnym menu Streamlit (`Settings -> Theme`), a kontenery `st.container(border=True)` oraz wykresy Plotly (`theme="streamlit"`) adaptują kolorystykę bez utraty kontrastu.

---

## 3. Zakazy

Lista elementów, których GUI nie może zawierać:

* Brak emoji w `st.title`, `st.header`, `st.subheader`, nazwach zakładek, etykietach przycisków, komunikatach oraz nagłówkach tabel. Dozwolone są wyłącznie natywne ikony Material Symbols w Streamlit (np. `:material/help:`, `:material/science:`, `:material/shield:`).
* Brak `st.balloons()`, `st.snow()` oraz pływających powiadomień `st.toast()`; komunikaty statusu są wyświetlane wyłącznie jako statyczne bloki `st.success` / `st.error` w obrębie widoku.
* Brak wstrzykiwanego HTML i CSS (`unsafe_allow_html=True` jest całkowicie zakazane; karty i panele buduje się wyłącznie natywnym `st.container(border=True)`).
* Brak tekstów powitalnych, konwersacyjnych i opisów marketingowych („Witaj w…”, „Odkryj…”).
* Etapy silnika (`engine.embed`, `engine.attack`, `engine.extract`, `engine.extract_file`, `engine.run`, `engine.benchmark`) oraz operacje zmieniające sesję (`storage_mgr.save_session`, `storage_mgr.clear_current`) są wywoływane wyłącznie w gałęzi `if <przycisk akcji>:` (`st.form_submit_button` formularza lub `st.button`). Zmiana suwaka, pola liczbowego lub pola wyboru nie uruchamia obliczeń ani nie zmienia plików sesji.
* Wszystkie kontrolki parametrów (suwaki, pola liczbowe, przełączniki) znajdują się wewnątrz `st.form`. Poza formularzem dozwolone są tylko kontrolki wyboru pozycji (`st.multiselect` wtyczek i ataków, `st.selectbox` obrazu do podglądu lub sesji) i przyciski pomocnicze, które nie wywołują silnika.
* Podglądy liczone z plików sesji (mapa różnic, powiększone logo) są opakowane w `@st.cache_data` z kluczem (ścieżka pliku, czas modyfikacji), więc odświeżenie widoku wywołane kontrolką wyboru nie powtarza obliczeń; nowe wartości powstają tylko dla plików zapisanych przez akcję.
* Odczyty bez skutków ubocznych (`engine.discover_plugins`, `storage_mgr.current_status`, `storage_mgr.read_manifest`, `storage_mgr.read_results`, `storage_mgr.list_saved_sessions`, `metrics.summarize_results`) są dozwolone przy każdym renderowaniu widoku.
* Brak parametru `use_container_width` (przestarzały od Streamlit 1.46); szerokość ustawia się parametrem `width="stretch"`.
* Ramka `st.success` pojawia się wyłącznie bezpośrednio po zakończeniu etapu silnika, nigdy po zmianie wartości pola w formularzu.

---

## 4. Język, typografia i nazewnictwo

* Interfejs po polsku (etykiety kontrolek, tytuły kart, komunikaty, opisy sekcji, treść okna pomocy).
* Nazwy 6 zakładek po angielsku, ściśle według `02_ARCHITECTURE.md` §4: `Home`, `Embedding`, `Attacks`, `Extraction`, `Lab`, `Dashboard`.
* Podtytuły widoków mogą zawierać polskie rozwinięcie funkcjonalne nawiązujące do układu Studio (np. `Embedding – Studio osadzania znaku wodnego`, `Attacks – Studio degradacji i ataków`, `Extraction – Studio ekstrakcji i weryfikacji`).
* Nagłówki sekcji pisane zdaniem („Konfiguracja ładunku i wtyczek”, „Porównanie wizualne etapów”), nie Wielkimi Literami.
* Nagłówki kolumn tabel `st.dataframe` = dokładne nazwy kolumn `results.csv` bez tłumaczenia (`image`, `plugin`, `params`, `profile`, `payload`, `attack`, `attack_params`, `capacity_bits`, `bpp`, `psnr`, `ssim`, `ber`, `ncc`, `embed_time_s`, `extract_time_s`, `passed`), aby wynik GUI dało się porównać z CLI i plikiem.
* Jednostki podawane w etykietach kart `st.metric`, podpisach osi wykresów i opisach, nigdy wewnątrz komórek tabeli z liczbami.

---

## 5. Układ wspólny (`gui/app.py`)

Układ wzorowany na górnym pasku `Navbar.tsx` (strefy: marka | linki zakładek | stan):

* Konfiguracja strony: `st.set_page_config(page_title="WATERapp", layout="wide", initial_sidebar_state="collapsed")`. Pasek boczny (`st.sidebar`) nie jest używany.
* **Górny pasek nawigacji:** `st.navigation([...], position="top")` z 6 stronami `st.Page(..., title=..., icon=":material/...:")` w kolejności z `02_ARCHITECTURE.md` §4: `Home`, `Embedding`, `Attacks`, `Extraction`, `Lab`, `Dashboard`.
* **Pasek stanu** (odpowiednik strefy stanu z `Navbar.tsx`), renderowany w `app.py` przed `pg.run()`, czyli na każdej stronie, w układzie `st.columns([5, 1])`:
  1. Lewa kolumna: jedna linia `st.caption` ze stanem bieżącej sesji z `storage_mgr.current_status()`: tryb (`mode`), profil (`profile`), ładunek (`payload`), liczba obrazów oraz wykonane etapy (`stages_done`) w postaci `embed → attack → extract`. Przy braku manifestu: `Brak aktywnej sesji`.
  2. Prawa kolumna: `st.popover("Pomoc", icon=":material/help:")` wyświetlający:
     * skrót protokołu badawczego (`512x512` px, pomost `RGB <-> YCbCr`, kwantyzacja `uint8`),
     * parametry profili z `payload_mgr.PROFILES` (liczba bitów, wymiary logo) oraz kalibrację siły (PSNR `40 ± 1 dB` dla profilu A),
     * progi zaliczenia `passed` ze stałych `metrics.PSNR_MIN_DB`, `metrics.SSIM_MIN`, `metrics.BER_MAX_ATTACKED`, `metrics.BER_MAX_UNATTACKED` (bez ataku), `metrics.NCC_MIN` – wartości nie są wpisywane ręcznie,
     * równoważną komendę CLI (`python -m cli.cli_app ...`) dla aktualnie otwartej zakładki oraz instrukcję przełączania motywu `Light / Dark` w menu `Settings -> Theme`.
* **Układ obszaru głównego:**
  * Każdy widok rozpoczyna się nagłówkiem `st.header` z jednozdaniowym opisem `st.caption` definiującym rolę etapu w potoku.
  * Wszystkie logiczne sekcje (konfiguracja, podgląd obrazów, tabele, wykresy) są zamknięte w obramowanych kartach `st.container(border=True)`.
  * Widoki studyjne (`Embedding`, `Attacks`, `Extraction`) stosują układ dwukolumnowy `st.columns([1, 2])`: lewa kolumna (1/3) to karta konfiguracji i uruchomienia etapu, prawa kolumna (2/3) to karta inspekcji wizualnej i wyników.

---

## 6. Komponenty i prezentacja danych

| Element | Opis stylu |
|---|---|
| Karty i kontenery sekcji | Każda wydzielona sekcja funkcjonalna opakowana w `st.container(border=True)` z podtytułem `st.subheader` na górze karty. |
| Wybór wtyczek i ataków | Poza formularzem, na górze karty konfiguracji: `st.multiselect` wtyczek (z `engine.discover_plugins()`) lub ataków (z `attack_mgr.attack_names()`) oraz przycisk pomocniczy `Dodaj krok kaskady`. Wybór poza `st.form`, bo widżety wewnątrz formularza nie odświeżają widoku, a `st.button` jest w nim niedozwolony. |
| Formularz parametrów (`st.form`) | Pod wyborem, w tej samej karcie: wszystkie kontrolki parametrów wybranych pozycji i jeden przycisk `st.form_submit_button`. Kontrolki wewnątrz `st.form` nie odświeżają widoku, więc przesunięcie suwaka niczego nie uruchamia; wartości trafiają do silnika dopiero po kliknięciu. Reguła doboru kontrolki (zakresy wyłącznie z deklaracji, GUI ich nie wymyśla): |
| ↳ parametry wtyczek (`PLUGIN_CONFIG["params"]`) | `int` z zakresem `max − min ≤ 1000` → `st.slider(min_value=min, max_value=max, value=default, step=1)`; `float` → `st.slider(min_value=min, max_value=max, value=default, step=0.001, format="%.3f")`; `int` o szerszym zakresie (klucze `seed`) → `st.number_input(min_value=min, max_value=max, value=default, step=1)`; `str` z kluczem `choices` → `st.selectbox`. Zawsze `help=param["description"]`. |
| ↳ parametry ataków (`attack_mgr`) | Wartości domyślne z `attack_mgr.resolve_params(name)`. Parametry z zakresem w `01_PROJECT_ASSUMPTIONS.md` §4.3 (`jpeg.quality` 1–100, `salt_pepper.amount` 0–1, `cropping.fraction` 0–1) → `st.slider`, przy czym zakresy GUI odczytuje ze stałej `attack_mgr.PARAM_RANGES` (do utworzenia w 7.1; używana też przez walidację ataków). Pozostałe liczbowe (`sigma`, `angle`, `factor`, `seed`) → `st.number_input` bez wymyślonych granic; `kernel` → `st.number_input(min_value=1, step=2)`; `rotation.oracle_resync` → `st.checkbox`. Wartość spoza zakresu odrzuca `core` (`ValueError` → `st.error`). |
| Przycisk uruchamiający etap | Jeden główny przycisk na formularz z `type="primary"` i `width="stretch"`. Przyciski pomocnicze (dodanie kroku kaskady, czyszczenie sesji) mają `type="secondary"`. |
| Przejście do kolejnego etapu | Po zakończonym etapie, pod wynikami, `st.page_link` do następnej zakładki potoku (`Embedding → Attacks → Extraction`), odpowiednik przycisków „Send to…” z prototypu. Dane przekazuje sesja plikowa, nie stan widoku. |
| Obrazy (nośnik, ze znakiem, po ataku) | Obrazy zestawiane obok siebie w `st.columns`, wewnątrz kart `st.container(border=True)`, `st.image(ścieżka, width=256)` lub `width="stretch"` w siatce 4-kolumnowej, podpis (`caption`) = nazwa pliku z sesji. |
| Mapa różnic (wpływ algorytmu lub ataku na obraz) | Obliczenie w `core`, nie w GUI: w zadaniu 7.1 do `core/metrics.py` trafia funkcja `difference_map(reference, compared) -> np.ndarray`, zwracająca macierz `(512, 512)` `uint8` z największą bezwzględną różnicą kanałów RGB w każdym pikselu, `max_c |B − A|` (walidacja wejścia jak dla PSNR), z testami w `tests/test_metrics.py` (obrazy identyczne → same zera, zmiana o ±1 → same jedynki, wejście nie-RGB → `ValueError`). Dwa zastosowania: **mapa osadzenia** `0_cover/` → `1_embedded/` (wpływ algorytmu; Embedding, Lab) i **mapa ataku** `1_embedded/` → `2_attacked/` (zmiany wprowadzone przez atak lub kaskadę; Attacks). GUI wczytuje oba obrazy przez `image_mgr.load_image`, wywołuje `metrics.difference_map` i wyświetla wynik przez `px.imshow(mapa, color_continuous_scale="inferno", zmin=0)` z paskiem skali zatytułowanym `\|Δ\| [poziomy jasności]`, bez osi i bez sztucznego wzmocnienia (prawdziwa skala zamiast mnożnika ×10 i ×8 z prototypu). Mapa jest podglądem: nie trafia do sesji ani do `results.csv` i nie ma odpowiednika w CLI. |
| Logo binarne (oczekiwane i odzyskane) | Wczytane przez `payload_mgr.load_logo(ścieżka)` i powiększone całkowitą krotnością do `128x128` px przez `np.repeat` (32 → ×4, 64 → ×2), aby zachować ostrą siatkę pikseli bez interpolacji. |
| Karty KPI (`st.metric`) | Wyłącznie w zakładce `Dashboard` (§7.6). Pozostałe widoki nie mają rzędów kafelków. |
| Tabela wyników (`st.dataframe`) | `hide_index=True`. Liczby formatowane przez `st.column_config.NumberColumn(format="%.<N>f")`, gdzie `N` pochodzi z `METRIC_DECIMALS` (psnr 2, ssim/ber/ncc 4, bpp 5, czasy 4). GUI nie importuje `cli/`: w zadaniu 7.1 stała zostaje przeniesiona do `core/metrics.py`, a `cli/cli_app.py` importuje ją stamtąd. |
| Wyróżnienie kolumny `passed` | Tekst `tak`/`nie` jak w CLI; wiersze `nie` bez kolorowania tła, wyróżnione tylko tekstem. |
| Pasek postępu (`on_progress`) | Dla `engine.embed`, `engine.attack`, `engine.extract` i `engine.benchmark`: `st.progress(0.0)` aktualizowany funkcją zwrotną `on_progress(done, total)` z tekstem `Wykonano {done} / {total}`, czyszczony (`.empty()`) po zakończeniu. `engine.run()` nie przyjmuje `on_progress`, więc Lab używa `st.spinner`. |
| Błędy kombinacji (`StageReport.errors`) i błędy danych wejściowych | Błędy walidacji wejścia jako pojedynczy `st.error`. Błędy wykonania kombinacji zgrupowane pod tabelą w jednym zwiniętym `st.expander(f"Błędy wykonania ({len(errors)})")`. |
| Stan pusty (brak sesji, brak wyników) | Wewnątrz karty wyników pojedynczy komunikat `st.info` lub `st.caption` wskazujący dokładną nazwę zakładki, od której należy rozpocząć potok. |

---

## 7. Widoki (układ Studio z prototypu dostosowany do funkcji WATERapp)

### 7.1. Home (`home.py`)
* Układ dwukolumnowy `st.columns([1, 1])`, bez rzędu kafelków.
* **Kolumna lewa (Zarządzanie sesją roboczą):** Karta ze szczegółami bieżącego `manifest.json` (data utworzenia, tryb, profil, ładunek, zbiór obrazów, środowisko wykonawcze), formularz zapisu sesji pod nazwą do `workspace/saved/<nazwa>/` z opcją nadpisania (`session save`), przycisk czyszczenia sesji (`session clear`) oraz lista zapisanych sesji (`session list`). Bez przycisku usuwania zapisanej sesji: CLI nie ma takiej komendy (`02_ARCHITECTURE.md` §4).
* **Kolumna prawa (Rejestr wtyczek):** Karta z tabelą wtyczek z `engine.discover_plugins()` (`plugins`) prezentującą metadane z `PLUGIN_CONFIG`: `name`, `domain`, `supported_colorspaces`, `supported_profiles`, `max_capacity_bits`, `is_blind`, `author_reference`.

### 7.2. Embedding (`embedding.py` – wzorowany na `EmbeddingStudioView.tsx`)
* Układ `st.columns([1, 2])`.
* **Kolumna lewa (Konfiguracja osadzania):** Karta z wyborem źródła obrazów z `workspace/datasets/` (pojedynczy obraz lub cały folder), profilu (`A` / `B`), trybu ładunku (`logo` z plikiem z `workspace/payloads/` i podglądem logo albo `random` z ziarnem `seed`) oraz kolejki wtyczek z polami `params` (§6). Przycisk główny `Uruchom osadzanie` wywołujący `engine.embed()`.
* **Kolumna prawa (Inspekcja nośnika i znaku):** Karta porównania wizualnego z jednym wierszem `st.columns(3)` na każdą wtyczkę z kolejki: obraz z `0_cover/` | obraz z `1_embedded/` | mapa różnic (§6) tej pary, z podpisami nazw plików. Pod wierszem wartości `psnr` i `ssim` tej kombinacji, gdy `results.csv` już istnieje; w przeciwnym razie tylko mapa. Przy wielu obrazach źródłowych obraz do podglądu wybiera `st.selectbox`. Pod kartą `st.page_link` do `Attacks`.

### 7.3. Attacks (`attacks.py` – wzorowany na `DistortionStudioView.tsx`)
* Układ `st.columns([1, 2])`.
* **Kolumna lewa (Kreator ataków):** Karta definiująca listę pojedynczych ataków lub kaskad (łączonych znakiem `+`) wyłącznie z zamkniętej listy 8 ataków z `01_PROJECT_ASSUMPTIONS.md` §4.3, z parametrami domyślnymi (§6). Przycisk główny `Wykonaj ataki` wywołuje `engine.attack()` na plikach z `1_embedded/`. Pod formularzem `st.expander("Atak na pojedynczy plik")` – odpowiednik `attack --file`.
* **Kolumna prawa (Podgląd degradacji):** Obraz ze znakiem do podglądu wybiera `st.selectbox` (pliki z `1_embedded/`). Karta z jednym wierszem `st.columns(3)` na każdy atak lub kaskadę: obraz przed atakiem (`1_embedded/`) | obraz po ataku (`2_attacked/`) | mapa ataku (§6), z podpisami nazw plików i opisem zastosowanych `attack_params`. Każda mapa ma własny pasek skali, bo zakres zmian zależy od ataku (od kilku poziomów dla `jpeg` do 255 dla `cropping`). Pod kartą `st.page_link` do `Extraction`.

### 7.4. Extraction (`extraction.py` – wzorowany na `ExtractionStudioView.tsx`)
* Układ `st.columns([1, 2])`.
* **Kolumna lewa (Sterowanie ekstrakcją):** Karta z przyciskiem głównym `Wyodrębnij i oceń` uruchamiającym `engine.extract()` (który wywołuje `evaluate()` i zapisuje `results.csv`) dla bieżącej sesji. Poniżej `st.expander("Ekstrakcja pliku spoza sesji")` z wyborem pliku, wtyczki, profilu, pliku logo odniesienia oraz – dla wtyczki nieślepej (`is_blind=False`) – oryginalnego obrazu nośnego `cover`, wywołujący `engine.extract_file()`.
* **Kolumna prawa (Wyniki ekstrakcji):**
  * U góry zestawienie logo oczekiwanego i logo odzyskanych z `3_extracted/` (tylko tryb `logo`, powiększone do `128x128` px) z oznaczeniem `passed` (`tak`/`nie`).
  * Pod spodem pełna tabela `results.csv`.

### 7.5. Lab (`lab.py` – wzorowany na siatce konfiguracji `LaboratoryView.tsx`)
* **Góra (Konfiguracja analizy pojedynczej):** Karta podzielona na cztery kolumny `st.columns(4)`: obraz nośny | profil i tryb ładunku | kolejka wtyczek z `params` | ataki i kaskady. Pod kolumnami przycisk główny `Uruchom analizę` wywołujący `engine.run()` w jednym przebiegu, w czasie wykonania `st.spinner`.
* **Środek (Macierz wizualna etapów):** Karta z siatką, w której każdy wiersz odpowiada kombinacji `wtyczka × atak`, a 5 kolumn pokazuje kolejno: `0_cover` (nośnik), `1_embedded` (ze znakiem), mapa osadzenia (§6, `0_cover` → `1_embedded`), `2_attacked` (po ataku; dla `none` obraz ze znakiem) oraz `3_extracted` (odzyskane logo `128x128` px). Mapy osadzenia w całej siatce mają wspólny zakres skali (`zmin=0`, `zmax` = największa wartość wśród wyświetlanych map), aby wpływ wtyczek dało się porównać wzrokowo między wierszami.
* **Dół (Tabela metryk):** Karta z pełną tabelą `results.csv` wykonanego przebiegu.

### 7.6. Dashboard (`dashboard.py` – wzorowany na `AnalyticsView.tsx`)
* **Źródło wyników:** `st.selectbox` z bieżącą sesją oraz sesjami z `storage_mgr.list_saved_sessions()`; wyniki wczytuje `storage_mgr.read_results(sesja)`.
* **Generator benchmarku:** `st.expander("Konfiguracja nowego benchmarku statystycznego", expanded=not has_results)` z formularzem wywołującym `engine.benchmark()` dla folderu z `workspace/datasets/`, kolejki wtyczek i listy ataków (domyślny tryb ładunku `random`, `seed=42`) oraz paskiem postępu `on_progress`.
* **Pasek KPI:** Rząd 4 kart `st.metric` wyłącznie ze zliczeń wybranego `results.csv`: liczba wierszy, liczba obrazów, liczba wtyczek, liczba wierszy `passed = tak`. Bez nowych statystyk liczonych w GUI.
* **Raport zbiorczy (`report`):** Karta z tabelą `metrics.summarize_results()` (grupowanie po `plugin, params, profile, payload, attack, attack_params`) prezentującą `średnia ± odchylenie` dla `psnr`, `ssim`, `ber`, `ncc`, `embed_time_s`, `extract_time_s` oraz liczebność `n`.
* **Wizualizacja i dane surowe:** Karta z wykresami Plotly (§8) z filtrami widoku (wybór metryki, wtyczek i ataków) oraz `st.expander("Surowe dane pomiarowe (results.csv)")` z pełną tabelą wierszy.

---

## 8. Wykresy (Plotly, zakładka Dashboard)

Wzorowane na dwóch wykresach słupkowych `AnalyticsView.tsx` (jakość i czas), z danymi z raportu zbiorczego:

* Wszystkie wykresy renderowane przez `st.plotly_chart(fig, theme="streamlit")` (szerokość `stretch` jest domyślna), co zapewnia spójność z motywem ciemnym i jasnym.
* Jedna stała paleta kolorów przypisana deterministycznie do nazw wtyczek we wszystkich wykresach.
* **Wykres 1 (Odporność na ataki – BER / NCC):** Wykres słupkowy zgrupowany (`barmode="group"`), oś X = `attack` (z parametrami), oś Y = średni `ber` lub średni `ncc` (przełączane `st.radio(horizontal=True)`), serie = `plugin`, słupki błędów (`error_y`) = odchylenie standardowe z raportu zbiorczego.
* **Wykres 2 (Niewidoczność i wydajność):** Przełączany wykres porównawczy:
  * Wariant A: jakość obrazu – średni `psnr [dB]` oraz `ssim` dla poszczególnych wtyczek ze słupkami odchylenia standardowego.
  * Wariant B: koszt obliczeniowy – średni czas `embed_time_s [s]` oraz `extract_time_s [s]` dla poszczególnych wtyczek.
* **Linie progów roboczych:** Zgodnie z `03_TOOLS_AND_ENV.md` §3.2 pozioma linia progu przez `fig.add_hline` (wartości ze stałych `core.metrics`) jako linia przerywana (`line_dash="dash"`), szara (`line_color="gray"`), bez wpisu w legendzie.
* Tytuły osi zawierają nazwę metryki i jednostkę (np. `PSNR [dB]`, `BER`, `Czas [s]`); brak tytułu nad wykresem, gdy nagłówek karty `st.subheader` go opisuje.

---

## 9. Wzorce graficzne

| Plik lub źródło | Dotyczy | Przejąć | Nie przejmować |
|---|---|---|---|
| Prototyp `example/gui/` (`Navbar.tsx`, `EmbeddingStudioView.tsx`, `DistortionStudioView.tsx`, `ExtractionStudioView.tsx`, `LaboratoryView.tsx`, `AnalyticsView.tsx`) | `gui/app.py` i 6 widoków `gui/views/*.py` | Górny pasek nawigacji ze strefą stanu; ciemna paleta Slate/Navy (`#0F172A` / `#1E293B` / `#3B82F6`); obramowane karty sekcji; układ 1/3 (konfiguracja) + 2/3 (inspekcja) w widokach etapowych; mapa różnic nośnik–znak w `Embedding` i `Lab` oraz mapa zmian po ataku w `Attacks` (z prawdziwą skalą zamiast wzmocnienia ×10 i ×8); siatka konfiguracji w `Lab`; dwa wykresy porównawcze w `Dashboard` | Kafelki KPI poza `Dashboard`; modal szczegółów (`EvidenceModal.tsx`); powiadomienia `ToastNotification.tsx` i automatyczne przekierowanie; przeliczanie na żywo przy zmianie suwaka; suwak siły α, tryb ładunku Text, mapa błędnych bitów; eksport CSV i LaTeX z przeglądarki; sztuczne dane startowe; przycisk `Run Benchmark` w pasku; gradienty, poświaty i animacje; logika obliczeniowa w warstwie UI (`example/gui/core/*.ts`); nazwy zakładek, algorytmów i ataków spoza `01_PROJECT_ASSUMPTIONS.md` i `02_ARCHITECTURE.md` |

Wzorzec negatywny:

* Automatycznie generowane dashboardy („vibecoding”) zawierające emoji w każdym nagłówku, wstrzykiwane karty HTML/CSS (`unsafe_allow_html=True`), powiadomienia `st.balloons()` / `st.toast()`, brak obramowania sekcji prowadzący do zlania się formularzy z wynikami oraz przeliczanie silnika przy każdym ruchu suwaka bez zatwierdzenia formularza `st.form`.

---

## 10. Kryteria akceptacji

**Stałe:**

* `python -m streamlit run gui/app.py` uruchamia się bez błędów.
* Potok wykonany w zakładkach Embedding, Attacks i Extraction daje te same metryki co CLI (bez kolumn czasu).
* Widoki nie zawierają obliczeń na obrazach ani metrykach (tylko wywołania `core.engine`, `core.storage_mgr`, odczyty z §3 i formatowanie).

**Stylu:**

* `gui/app.py` buduje nawigację przez `st.navigation(..., position="top")`; widoki nie używają `st.sidebar`.
* `grep -rn "unsafe_allow_html\|st.balloons\|st.snow\|st.toast\|st.dialog\|use_container_width\|import cv2\|from cli" gui/` nie zwraca żadnych wyników.
* W plikach `gui/` nie występują znaki emoji w tytułach, nagłówkach, zakładkach ani przyciskach.
* Każde wywołanie etapu silnika i `save_session`/`clear_current` w `gui/` leży w gałęzi `if` przycisku akcji; kontrolki parametrów leżą wewnątrz `with st.form(...)`.
* Test interakcji `streamlit.testing.v1.AppTest` (jednorazowy skrypt w `agents/scratchpad/`, nie w repozytorium): w każdej zakładce zmiana wartości suwaka i pola parametru **bez** kliknięcia nie zmienia czasu modyfikacji ani liczby plików w `workspace/current/`, a kliknięcie przycisku akcji wykonuje etap z ustawionymi wartościami (widocznymi w `manifest.json` / `results.csv` w kolumnie `params` lub `attack_params`). W `AppTest` wartość kontrolki formularza dociera do akcji tylko wtedy, gdy `set_value(...)` i `click()` poprzedzają ten sam `.run()`.
* Mapy różnic w `Embedding`, `Attacks` i `Lab` pochodzą z `metrics.difference_map` (w `gui/` brak odejmowania macierzy obrazów i `np.abs`); `pytest tests/test_metrics.py` obejmuje testy tej funkcji i przechodzi.
* Każda logiczna sekcja formularza i wyników jest osadzona w `st.container(border=True)`, wszystkie wywołania `st.plotly_chart` mają `theme="streamlit"`, a logo binarne jest powiększone całkowitą krotnością (`np.repeat`) do `128x128` px bez interpolacji.
