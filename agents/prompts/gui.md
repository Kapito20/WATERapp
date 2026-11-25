# Przewodnik stylu GUI (cel 8, 7 zakładek)

Jedyne źródło wyglądu i układu GUI: motyw i konfiguracja Streamlit, zakazy, układ wspólny, komponenty, widoki 7 zakładek,
kafelki scenariuszy zakładki `Analysis` oraz kryteria akceptacji. Wymagania użytkownika W1–W14 z `instrukcje.md` (cel 8)
zostały tu przeniesione w zadaniu 8.1. Wymagania funkcjonalne (etapy silnika, sesja, ataki, reguła 512x512) nie są
powtarzane, a jedynie wskazywane odwołaniem do pliku źródłowego (§1).

Prototyp referencyjny (pliki `.tsx`) znajduje się w `example/gui/`. Jest wzorcem dla górnego paska nawigacji
(`components/layout/Navbar.tsx`), ciemnej palety Slate/Navy oraz układu i formatowania tekstu
(`components/views/OverviewView.tsx`). Pozostałe elementy prototypu nie są wymaganiem (§9).

---

## 1. Ograniczenia niezmienne (z dokumentacji projektu)

Poniższe ograniczenia wynikają z innych plików i mają pierwszeństwo przed opisem stylu:

| Ograniczenie | Źródło |
|---|---|
| Zakładki (nazwy, kolejność), pliki widoków, odpowiadające im komendy CLI i funkcje silnika | `02_ARCHITECTURE.md` §4 |
| Zero logiki obliczeniowej w GUI; jedna akcja = jedno wywołanie funkcji `core` (§3) | `CLAUDE.md` §1, `02_ARCHITECTURE.md` §1 |
| Biblioteki: `streamlit`, `pandas`, `plotly`; `numpy` wyłącznie do formatowania podglądu (§3); `tkinter.filedialog` (biblioteka standardowa) wyłącznie do okien Eksploratora Windows (§6), tylko w `gui/views/__init__.py`. GUI nie importuje `cv2`, `PIL`, `torch`, `matplotlib` ani modułów `cli/`; obrazy i logo wczytuje funkcjami `core` | `03_TOOLS_AND_ENV.md` §2, `CLAUDE.md` §1 |
| Stan aplikacji to pliki sesji (sloty `current/`, `previous/`, `saved/<nazwa>/`), nie `st.session_state`; `st.session_state` przechowuje wyłącznie definicję przed akcją (np. listę kroków kaskady), w tym konfigurację wspólną zakładek Embedding, Attack, Lab i Analysis (W23, §6) | `02_ARCHITECTURE.md` §3 |
| Reguła 512x512 dla obrazów wczytanych z dysku; katalogi `workspace/uploads/` i `workspace/payloads/` | `01_PROJECT_ASSUMPTIONS.md` §2, `02_ARCHITECTURE.md` §3 |
| Lista ataków, parametry i ich zakresy (`attack_mgr.PARAM_RANGES`), atak `cropping` z obszarem | `01_PROJECT_ASSUMPTIONS.md` §4.3 |
| Gałęzie wtyczek, składnia zakresu `start..stop..step`, funkcje na pliku własnym (`attack_file`, `extract_file`) | `02_ARCHITECTURE.md` §2 |
| Kolumny `results.csv`, raport zbiorczy (średnia ± odchylenie, `n`), raport PDF | `02_ARCHITECTURE.md` §3 |
| Progi kolumny `passed` (stałe `core.metrics`) | `03_TOOLS_AND_ENV.md` §3.2 |
| Liczba miejsc po przecinku metryk (zgodna z CLI) | `core/metrics.py`, stała `METRIC_DECIMALS` |
| Nowe pliki (np. `gui/theme.css`, `gui/views/session.py`) wymagają wpisu w drzewie | `05_PROJECT_STRUCTURE.md` |

---

## 2. Motyw i konfiguracja Streamlit (`gui/.streamlit/config.toml`, `gui/theme.css`)

Streamlit wczytuje `gui/.streamlit/config.toml` z katalogu skryptu `gui/app.py`. GUI działa **wyłącznie w motywie
ciemnym**; wyboru motywu nie ma (menu jest ukryte, niżej).

**Paleta – sekcja `[theme]`:**

| Parametr | Znaczenie | Wartość |
|---|---|---|
| `base` | motyw bazowy | `"dark"` |
| `primaryColor` | kolor akcentu (przyciski główne, zaznaczenia) | `"#3B82F6"` |
| `backgroundColor` | tło obszaru głównego | `"#0F172A"` |
| `secondaryBackgroundColor` | tło pól formularzy | `"#1E293B"` |
| `textColor` | kolor tekstu | `"#F8FAFC"` |
| `font` | tekst | `"sans-serif"` (czcionka wbudowana w Streamlit) |
| `codeFont` | wartości, wzory, ścieżki, komendy | `"monospace"` (czcionka wbudowana w Streamlit) |

**Lokalność i brak artefaktów Streamlit (W1, Streamlit 1.67):**

| Opcja | Wartość | Skutek |
|---|---|---|
| `server.showEmailPrompt` | `false` | brak pytania o email przy pierwszym uruchomieniu |
| `server.address` | `"localhost"` | serwer nasłuchuje tylko na pętli zwrotnej; bez tej opcji Streamlit odpytuje `checkip.amazonaws.com` i wypisuje „External URL” |
| `server.fileWatcherType` | `"none"` | brak monitu „Source file changed” |
| `server.runOnSave` | `false` | brak automatycznego przeładowania |
| `browser.gatherUsageStats` | `false` | brak telemetrii |
| `client.toolbarMode` | `"minimal"` | brak menu, przycisku Deploy i wyboru motywu |
| `client.showErrorDetails` | `"none"` | wyjątek w przeglądarce bez typu i śladu stosu (pełny opis w konsoli) |
| `logger.hideWelcomeMessage` | `true` | brak bloku powitalnego w terminalu, w tym monitu „Help agents write better Streamlit apps? … streamlit skills”; ukrywa też wiersz „URL: http://localhost:8501” (decyzja użytkownika, zadanie 8.5) – przeglądarka otwiera się automatycznie, a adres podaje `README.md` |

* Czcionki i zasoby wyłącznie lokalne: bez `[[theme.fontFaces]]`, adresów URL czcionek, obrazów i skryptów z sieci.
* Artefakt Streamlit, którego nie usuwa konfiguracja, wstrzymuje cel 8 do decyzji użytkownika o zmianie frameworka (open source, wyłącznie lokalny); agent nie migruje samodzielnie.

**Role kafelków – arkusz `gui/theme.css`:** jedyny arkusz CSS aplikacji, wczytany raz w `gui/app.py` przez
`st.html(Path(__file__).parent / "theme.css")` (Streamlit opakowuje plik `.css` w `<style>`). Kafelek to
`st.container(border=True, key=...)`; Streamlit nadaje kontenerowi klasę `st-key-<key>`, a prefiks klucza określa rolę.
Arkusz zawiera wyłącznie selektory klas `st-key-*` w postaci `[class*="st-key-tile-<rola>-"]` i wyłącznie właściwości
`border`, `background-color`, `border-radius`, `padding`, a ponadto regułę przycisków usuwania (decyzja użytkownika
2026-11-25): przycisk, którego klucz ma prefiks `danger-` (funkcja `danger_key` w `gui/views/__init__.py`), dostaje przez
`[class*="st-key-danger-"] button` czerwony styl – wyłącznie właściwości `border-color`, `background-color`, `color`:
przycisk pomocniczy z obramowaniem `#EF4444` i tekstem `#F87171` (najechanie: tło `#DC2626`, tekst `#F8FAFC`), przycisk
główny (`type="primary"`) z tłem `#DC2626` (najechanie `#B91C1C`); przycisk nieaktywny (`:disabled`) zachowuje styl Streamlit.
Prefiks `danger-` mają wszystkie przyciski „Usuń”: wpis listy algorytmów, krok listy kaskad, wtyczka użytkownika
(`Home`) i „Usuń sesję” (`Session`).

| Rola | Prefiks klucza | Obramowanie | Tło | Zastosowanie |
|---|---|---|---|---|
| neutralny | `tile-neutral-` | 1 px `#334155` | `#1E293B` | opisy, kafelki algorytmów i metryk, mapa różnic, scenariusze, metadane sesji |
| wejście | `tile-input-` | 1 px `#3B82F6` | `#1E293B` | kroki konfiguracji, nośnik, obraz źródłowy ataku, obraz weryfikowany |
| wynik wyróżniony | `tile-result-` | 2 px `#22D3EE` | `#0C2A36` | obraz ze znakiem, wynik ataku, znak odzyskany |
| wzorzec | `tile-reference-` | 1 px `#F59E0B` | `#1E293B` | znak wzorcowy (oczekiwany) |

---

## 3. Zakazy

Lista elementów, których GUI nie może zawierać, oraz jedyne dozwolone wyjątki:

* Brak emoji w tytułach, nagłówkach, nazwach zakładek, etykietach przycisków, komunikatach i nagłówkach tabel. Ikony Material Symbols (`:material/...:`) wyłącznie w nawigacji (`st.Page`) i przy przycisku „Pomoc” (W2).
* Brak `st.balloons()`, `st.snow()` oraz pływających powiadomień `st.toast()`; komunikaty statusu wyłącznie jako statyczne bloki `st.success` / `st.error` w obrębie widoku.
* Brak wstrzykiwanego HTML: `unsafe_allow_html=True` jest całkowicie zakazane. Jedynym wyjątkiem jest arkusz `gui/theme.css` z §2 wczytany jednym wywołaniem `st.html` w `gui/app.py`; inne wywołania `st.html` są zakazane. Arkusz nie zawiera cieni, gradientów, animacji, przejść, zmian czcionki ani ukrywania elementów Streamlit.
* Brak tekstów powitalnych, konwersacyjnych i opisów marketingowych („Witaj w…”, „Odkryj…”).
* `st.dialog` wyłącznie dla edytora kroku ataku (§6). Okno „Pomoc” to `st.popover`.
* Akcje zmieniające pliki są wywoływane wyłącznie w gałęzi `if <przycisk akcji>:` (`st.form_submit_button` formularza lub `st.button`): etapy i funkcje silnika (`engine.embed`, `engine.attack`, `engine.extract`, `engine.run`, `engine.benchmark`, `engine.attack_file`, `engine.extract_file`), operacje na sesji i plikach (`storage_mgr.save_session`, `restore_session`, `export_session`, `delete_saved_session`, `clear_session`, `import_files`) oraz zapis raportu `report_mgr.export_pdf`. Zmiana suwaka, pola liczbowego lub pola wyboru nie uruchamia obliczeń ani nie zmienia plików.
* Kontrolki parametrów (suwaki, pola liczbowe, przełączniki) znajdują się wewnątrz `st.form`, z wyjątkiem kontrolek konfiguracji wspólnej (W23, §6, decyzja użytkownika 2026-11-25): w Embedding, Attack, Lab i planerze `Analysis` wszystkie kontrolki konfiguracji leżą poza formularzem, każda zmiana od razu zmienia konfigurację wspólną, a akcję wywołuje wyłącznie przycisk akcji `st.button`. Poza formularzem dozwolone są ponadto kontrolki wyboru zmieniające układ (źródło, obraz do podglądu, sesja, szablon planera, filtry), przyciski pomocnicze, które nie wywołują silnika, oraz kontrolki edytora kroku ataku i zaznaczenia obszaru w podglądzie wczytania (§6) – zmieniają wyłącznie podgląd w RAM.
* Podglądy liczone w RAM bez zapisu do sesji są dozwolone bez przycisku akcji i opakowane w `@st.cache_data` z kluczem (ścieżka pliku, czas modyfikacji, parametry): podgląd kroku ataku i łańcucha kaskady (`attack_mgr.apply_attack`, `attack_mgr.cascade_steps`), mapa różnic (`metrics.difference_map`), PSNR i SSIM pary `0_cover/` → `1_embedded/` (`metrics.psnr`, `metrics.ssim` – te same funkcje co `evaluate()`), podgląd sprowadzenia wczytywanego obrazu do 512x512 (`image_mgr`), znak wzorcowy (`payload_mgr`).
* Formatowanie podglądu w `numpy` ogranicza się do powiększenia logo całkowitą krotnością (`np.repeat`), indeksowania tablicy barw mapy różnic i wyznaczenia `zmax` skali (§6). W `gui/` nie ma odejmowania macierzy obrazów ani `np.abs`.
* Odczyty bez skutków ubocznych są dozwolone przy każdym renderowaniu widoku: `engine.discover_plugins`, `storage_mgr.current_status`, `storage_mgr.session_slots`, `storage_mgr.read_manifest`, `storage_mgr.read_results`, `storage_mgr.list_saved_sessions`, `metrics.summarize_results`, `report_mgr.detect_scenarios`, `report_mgr.scenario_table`.
* Jedyna operacja dyskowa w `gui/` poza oknami Eksploratora: zapis bajtów raportu PDF zwróconych przez `report_mgr.export_pdf` do ścieżki wskazanej w oknie „Zapisz jako” (`Path.write_bytes`, jak w CLI).
* Brak parametru `use_container_width` (przestarzały od Streamlit 1.46); szerokość ustawia się parametrem `width="stretch"`.
* Ramka `st.success` pojawia się wyłącznie bezpośrednio po zakończeniu akcji, nigdy po zmianie wartości pola.

---

## 4. Język, typografia i nazewnictwo

* Interfejs po polsku (etykiety kontrolek, tytuły kafelków, komunikaty, opisy sekcji, treść okna „Pomoc”).
* Nazwy 7 zakładek po angielsku, ściśle według `02_ARCHITECTURE.md` §4: `Home`, `Embedding`, `Attack` (W20), `Extraction`, `Lab`, `Analysis` (dawny `Dashboard`), `Session`.
* Nagłówek widoku: nazwa zakładki z polskim rozwinięciem: `Embedding – Studio osadzania znaku wodnego`, `Attack – Studio ataków`, `Extraction – Studio ekstrakcji i weryfikacji`, `Lab – Analiza pojedyncza`, `Analysis – Analiza statystyczna`, `Session – Sesja robocza`; `Home` ma nagłówek `WATERapp`.
* Formatowanie tekstu jak w `OverviewView.tsx`:
  * wartości liczbowe, nazwy plików, parametry i komendy – czcionką o stałej szerokości (`` `…` `` w `st.markdown`, `st.code` dla komend w „Pomocy”); wzory metryk – zapisem matematycznym `st.latex` (§7.1);
  * etykiety-chipy – `st.badge`: `blue` – nazwa algorytmu, `gray` – rodzina, profil, parametry, atak, metryka, `green` / `red` – `passed` tak / nie, `violet` – wtyczka użytkownika („Użytkownika”);
  * wyróżnione słowa kluczowe (nazwy metod, profili, progów) – kolor Markdown `:blue[…]`, bez pogrubiania całych zdań;
  * liczby ≥ 10 000 z odstępem tysięcy (`12 978`, `2 147 483 647`) – pojemność, granice zakresów w dymkach, wartości parametrów w chipach.
* **Nazwa algorytmu (W21):** w chipach, tytułach kafelków, listach wyboru, filtrach, legendach wykresów i kolumnie `plugin` wyświetlanych tabel widnieje `PLUGIN_CONFIG["name"]` (`LSB`, `DCT`, `DWT`, `DWT-DCT`, `DWT-SVD`, `HiDDeN`; `ui.plugin_label`). Klucz wtyczki (`dct`) występuje wyłącznie w składni CLI i w ścieżkach plików w „Szczegółach”; dane `manifest.json` i `results.csv` pozostają bez zmian (zamiana tylko przy wyświetlaniu).
* **Parametry (W21):** chip parametrów ma postać `nazwa=wartość, nazwa=wartość` (przecinek i spacja), a jego dymek (`help`) to lista Markdown z wierszem na parametr: `symbol (nazwa) = wartość – opis` (bez symbolu – `nazwa = wartość – opis`); opis wtyczki z `PLUGIN_CONFIG["params"]`, opis ataku z `attack_mgr.PARAM_INFO`. Chip ataku ma postać `nazwa(param=wartość, …)`, kroki kaskady połączone ` + `, z tym samym dymkiem dla każdego kroku. Każda kontrolka parametru wtyczki, ataku, ładunku (profil, tryb, ziarno), obszaru i zakresu ma `help` z opisem. Składnia CLI (`jpeg:quality=50+median:kernel=3`, „Atak w składni CLI” w „Szczegółach”) pozostaje bez spacji.
* Nagłówki sekcji pisane zdaniem („Konfiguracja ładunku”, „Porównanie gałęzi”), nie Wielkimi Literami.
* **Nazwy obrazów w widokach (decyzja użytkownika 2026-11-20):** obrazy podpisuje się intuicyjną nazwą roli, nie nazwą pliku ani katalogu etapu. Słownik ról, jedyny w aplikacji:

  | Obiekt | Nazwa w widoku |
  |---|---|
  | nośnik (`0_cover/`, wybrany obraz źródłowy) | Obraz oryginalny |
  | `1_embedded/` | Obraz ze znakiem (obok chip wtyczki) |
  | `2_attacked/` | Obraz po ataku (obok chip ataku z parametrami) |
  | obraz po kroku kaskady (`attack_mgr.cascade_steps`) | Krok k: `<atak>` |
  | `3_extracted/` | Znak odzyskany |
  | logo albo bity wzorca z `payload_mgr` | Znak wzorcowy |
  | mapa `0_cover/` → `1_embedded/` | Mapa różnic: oryginał → ze znakiem |
  | mapa `1_embedded/` → `2_attacked/` | Mapa różnic: ze znakiem → po ataku |
  | plik własny w Attack i Extraction | Obraz własny |
  | podgląd wczytania z dysku | Obraz wczytany (512x512) |

  Pod obrazem `st.caption(<nazwa roli>, help=<ścieżka pliku względem repozytorium>)`: pełna nazwa pliku pojawia się w dymku po najechaniu na ikonę `?` podpisu (`st.image` nie ma parametru `help`, a wstrzykiwanie HTML jest zakazane, §3). Każdy kafelek z obrazami kończy się zwiniętym `st.expander("Szczegóły")` z listą: nazwa roli → ścieżka pliku czcionką o stałej szerokości oraz parametry operacji (wtyczka z `params`, atak z `attack_params`, operacja wczytania z `image_mgr`). Nazwy plików i katalogów etapów nie występują w podpisach, tytułach kafelków ani opisach łańcucha ataków; wyjątki: tabele `results.csv` (nazwy kolumn niżej), zakładka `Session` (lista obrazów sesji) i okno „Pomoc”.
* Nagłówki kolumn tabel `st.dataframe` = dokładne nazwy kolumn `results.csv` bez tłumaczenia (`image`, `plugin`, `params`, `profile`, `payload`, `attack`, `attack_params`, `capacity_bits`, `bpp`, `psnr`, `ssim`, `ber`, `ncc`, `embed_time_s`, `extract_time_s`, `passed`).
* Jednostki w etykietach, podpisach osi i opisach, nigdy wewnątrz komórek tabeli z liczbami.

---

## 5. Układ wspólny (`gui/app.py`) i okno „Pomoc”

Układ wzorowany na górnym pasku `Navbar.tsx` (strefy: marka | linki zakładek | stan):

* Konfiguracja strony: `st.set_page_config(page_title="WATERapp", layout="wide", initial_sidebar_state="collapsed")`. Pasek boczny (`st.sidebar`) nie jest używany.
* Arkusz `gui/theme.css` wczytany raz, przed nawigacją (§2).
* **Górny pasek nawigacji:** `st.navigation([...], position="top")` z 7 stronami `st.Page(..., title=..., icon=":material/...:")` w kolejności z `02_ARCHITECTURE.md` §4.
* **Pasek sesji** renderowany w `app.py` przed `pg.run()`, czyli na każdej stronie, w układzie `st.columns([5, 1])`:
  1. Lewa kolumna – krótki znacznik sesji: `st.page_link` do strony `Session` z jedną linią ze `storage_mgr.current_status()`: `Sesja: <mode> · profil <profile> · <tryb ładunku> · <liczba obrazów> obr. · <stages_done połączone " → ">`; przy braku manifestu `Brak aktywnej sesji`. Szczegóły sesji wyłącznie w zakładce `Session`.
  2. Prawa kolumna – `st.popover("Pomoc", icon=":material/help:")`, jedyne miejsce szczegółowego opisu (W2), zależne od otwartej zakładki (`app.py` przekazuje tytuł strony):
     * protokół badawczy: reguła 512x512 (wartość `image_mgr.COVER_SIZE`), pomost `RGB ↔ YCbCr`, kwantyzacja `uint8`;
     * profile z `payload_mgr.PROFILES` (liczba bitów, wymiary logo) i kalibracja siły (PSNR `40 ± 1 dB` dla profilu A);
     * progi `passed` ze stałych `metrics.PSNR_MIN_DB`, `metrics.SSIM_MIN`, `metrics.BER_MAX_ATTACKED`, `metrics.BER_MAX_UNATTACKED` (bez ataku), `metrics.NCC_MIN` oraz zasada spójności bazowej (`03_TOOLS_AND_ENV.md` §3.2) – wartości nie są wpisywane ręcznie;
     * pełna lista komend CLI otwartej zakładki z `02_ARCHITECTURE.md` §4 (`st.code`, forma `python -m cli.cli_app ...`), w tym `import --plugin`, `plugins --remove`, `import --region`, `logo`, plan FPR oraz składnia ataku, kaskady i zakresu `start..stop..step`.
* **Nagłówek widoku** (wzór: nagłówek z przyciskami w `OverviewView.tsx`): w `st.columns([3, 1])` lewa kolumna – `st.header` (§4) i jedno zdanie `st.caption` z rolą widoku w potoku; prawa kolumna – przyciski nawigacyjne i eksportu widoku w jednym rzędzie (`st.container(horizontal=True)`), bez ikon. Poza nagłówkiem i podpisami widok nie zawiera opisów (dłuższy tekst – „Pomoc”).
* **Obszar główny:** panel konfiguracji zwijany (§6) na całą szerokość nad wynikami; wyniki na całą szerokość pod panelem. Każda logiczna sekcja jest kafelkiem z rolą (§2, §6). Układ 1/3 + 2/3 z celu 7 nie jest stosowany.

---

## 6. Komponenty i prezentacja danych

Komponenty wspólne dla kilku widoków znajdują się w `gui/views/__init__.py`.

| Element | Opis stylu |
|---|---|
| Kafelek | `st.container(border=True, key="tile-<rola>-<identyfikator>")`, rola z §2, identyfikator unikalny w widoku (np. z nazwy pliku etapu). Na górze tytuł kafelka (`st.markdown("**…**")` albo `st.subheader` dla sekcji), pod nim chipy `st.badge` (§4) w jednym rzędzie (`ui.badge_row`, chip z opcjonalnym `help`): chip algorytmu z dymkiem „<cytat skrócony>: <summary>”, chip parametrów i chip ataku z dymkiem opisów parametrów (§4). |
| Siatka kafelków | `st.columns(n)` o równych szerokościach, w każdej kolumnie jeden kafelek (Home: 3 kolumny algorytmów, 4 kolumny metryk). Kafelki jednego wiersza mają równą wysokość: `st.container(..., height="stretch")` dorównuje najwyższemu kafelkowi wiersza (bez stałej wysokości w pikselach i bez przewijania). Formularz wewnątrz kafelka ma `st.form(..., border=False)` – obramowanie niesie kafelek. |
| Wiersz obrazów równej wielkości | `st.columns(k)` o równych szerokościach; w każdej kolumnie kafelek z obrazem `st.image(..., width="stretch")` bez parametru `caption` i podpisem `st.caption(<nazwa roli>, help=<ścieżka pliku>)` według słownika ról z §4; ścieżki wszystkich obrazów wiersza w zwiniętym `st.expander("Szczegóły")` pod wierszem. Wszystkie obrazy wiersza mają 512x512 px, więc wyświetlają się w tej samej wielkości. Wiersz liczy co najwyżej 6 obrazów; dłuższy łańcuch zawija się do kolejnego wiersza. |
| Logo binarne (oczekiwane i odzyskane) | Wczytane funkcjami `payload_mgr` i powiększone całkowitą krotnością do 512x512 px przez `np.repeat` (32 → ×16, 64 → ×8), bez interpolacji; w wierszu obrazów ma tę samą wielkość co obrazy etapów. |
| Mapa różnic (wpływ algorytmu lub ataku) | Wartości z `metrics.difference_map(reference, compared)` (`(512, 512)` `uint8`, `max_c \|B − A\|`) wyświetlone jako obraz tej samej wielkości co sąsiednie: tablica 256 barw skali `inferno` (`plotly.colors.sample_colorscale`) indeksowana wartością znormalizowaną do `zmax`, `st.image(..., width="stretch")`. Pod obrazem pasek skali: poziomy gradient tej samej tablicy barw (`st.image`) z podpisem `0 … <zmax>  \|Δ\| [poziomy jasności]`. `zmax` = największa wartość mapy (w Lab wspólna dla siatki), dla mapy zerowej `zmax = 1`; bez sztucznego wzmocnienia. Dwa zastosowania: **mapa osadzenia** `0_cover/` → `1_embedded/` (Embedding, Lab) i **mapa ataku** `1_embedded/` → `2_attacked/` (Attack). Mapa jest podglądem: nie trafia do sesji ani do `results.csv` i nie ma odpowiednika w CLI. |
| Panel zwijany | Konfiguracja widoku w `st.expander(<tytuł>, expanded=<brak wyników>)` na całą szerokość nad wynikami; po wykonaniu akcji panel jest zwinięty, a wyniki zajmują całą szerokość. |
| Wybór źródła | Poza formularzem, na górze panelu: `st.segmented_control` „Bieżąca sesja” (domyślnie) / „Plik własny” (Attack, Extraction). Plik własny jest przetwarzany jako funkcja bez zmiany sesji (`02_ARCHITECTURE.md` §2); widok pokazuje wtedy wyłącznie wynik funkcji. W `Analysis` źródłem jest slot sesji (§7.6). |
| Okna Eksploratora | Trzy funkcje w `gui/views/__init__.py` na `tkinter.filedialog`, wywoływane z przycisku pomocniczego: **wczytanie** (`askopenfilename(s)`, filtr rozszerzeń ze stałej `IMAGE_EXTENSIONS` w `core`), **zapis** („Zapisz jako”, `asksaveasfilename`) i **wybór folderu** (`askdirectory`). Okno powstaje na ukrytym `tk.Tk()` z atrybutem `-topmost` (nad przeglądarką) i jest niszczone po wyborze; anulowanie nie zmienia niczego. Wczytanie obrazu (nośnik, obraz ze znakiem) pokazuje przed zatwierdzeniem, jeden pod drugim (komponent mieści się w wąskiej kolumnie): „Obraz oryginalny” z zaznaczeniem obszaru (komponent `region_selector`, wiersz niżej; podgląd `image_mgr.thumbnail` o dłuższym boku ≤ 1024 px, obszar w pikselach obrazu pierwotnego przez `Thumbnail.to_original`), przycisk pomocniczy „Kadr środkowy” nad obrazem (wpisuje w pola współrzędne kadru środkowego z `image_mgr.center_region`; pola startują od tych wartości, a obszar równy kadrowi środkowemu trafia do importu jako brak obszaru – wynik identyczny z CLI `import` bez `--region`), „Obraz wczytany (512x512)” – wynik `image_mgr.to_cover(obraz, obszar)` – i opis operacji z `image_mgr` (rozmiar pierwotny, obszar, kadrowanie albo powiększenie, `01_PROJECT_ASSUMPTIONS.md` §2); przy kilku plikach plik do kadrowania wybiera `st.selectbox`, a obszary pozostałych plików są pamiętane w `st.session_state` (definicja formularza); „Szczegóły” – plik źródłowy → plik docelowy (`storage_mgr.import_target`) i obszar każdego pliku. Obszar poza obrazem → `st.error` i nieaktywny „Zatwierdź”; przycisk „Zatwierdź” wywołuje `storage_mgr.import_files(…, regions=…)` (obraz → `workspace/uploads/`, logo bez zmiany rozmiaru → `workspace/payloads/`), a zaimportowany plik staje się wybraną pozycją listy. **Wczytanie folderu** (Embedding, planer Analysis; zadanie 8.8a): przycisk „Wczytaj folder…” otwiera okno wyboru folderu; oba przyciski źródeł leżą w jednym wierszu bez zawijania (`source_import_controls`: `st.container(horizontal=True, wrap=False)`, przyciski `width="stretch"` z zawijaniem etykiety; decyzja użytkownika 2026-11-25), a podglądy wczytania pod tym wierszem; podgląd przed zatwierdzeniem (kafelek wejścia jak przy plikach) podaje folder źródłowy, folder docelowy `workspace/uploads/<nazwa>/`, liczbę obrazów, pominięte podfoldery i pliki innego typu, ostrzeżenie o zastąpieniu istniejącego folderu docelowego oraz do 4 pierwszych obrazów (2 kolumny) jako „Obraz wczytany (512x512)” z opisem operacji pod obrazem (bez zaznaczania obszaru – każdy obraz to kadr środkowy całego obrazu); „Zatwierdź” wywołuje `storage_mgr.import_folder` z paskiem postępu, a wczytany folder staje się wybraną pozycją listy. Wybrana ścieżka zapisu lub folderu jest widoczna w polu tylko do odczytu przed akcją. **Wariant zamienny** (gdy okno `tkinter` w wątku Streamlit nie działa stabilnie: zawieszenie, okno pod przeglądarką, wyjątek Tcl): `st.file_uploader` zamiast wczytania i `st.download_button` zamiast zapisu – objaw i decyzja w dzienniku zadania 8.5. |
| Lista kaskad | Poza formularzem: lista kaskad do wykonania, każda jako rząd chipów kroków `nazwa(param=wartość, …)` z dymkiem opisów parametrów (§4; pojedynczy atak = kaskada z jednym krokiem); przyciski pomocnicze „Dodaj atak”, „Dodaj krok”, „Edytuj”, „Usuń” otwierają edytor kroku lub zmieniają listę w `st.session_state`. W kafelku pozycji chip kroku leży w osobnej linii, a pod nim „Edytuj” i „Usuń” (czerwony, §2) w jednym wierszu bez zawijania (`st.container(horizontal=True, wrap=False)`), także w wąskiej kolumnie siatki (decyzja użytkownika 2026-11-25). Pozycje to kafelki: w Attack jeden pod drugim nad przyciskiem „Dodaj atak”; w Lab i planerze `Analysis` siatka kafelków `st.columns(4)` (`fill_row`) w wierszu pod wierszem wyboru, wypełniana od lewej do prawej, z kolejnym wierszem co 4 pozycje, a w kolumnie ataków zostaje „Dodaj atak” (decyzja użytkownika 2026-11-25). Lista należy do konfiguracji wspólnej (klucz `config-attack-list`) i startuje od 8 ataków klasycznych z parametrami domyślnymi; pozycje można usunąć (W17), a ataki DL (`dl_regen`, `dl_adv` z `01_PROJECT_ASSUMPTIONS.md` §4.3) można dodać przez „Dodaj atak”. Lista trafia do silnika w składni ataku z `02_ARCHITECTURE.md` §2 i korzysta wyłącznie z rejestru `attack_mgr.attack_names()`. |
| Edytor kroku ataku | Jedyny `st.dialog` aplikacji: `@st.dialog("Krok ataku", width="large")`. Zawiera wybór ataku, kontrolki wszystkich jego parametrów i podgląd w wierszu obrazów: obraz źródłowy \| obraz po kroku (`attack_mgr.apply_attack` w RAM na wybranym pliku `1_embedded/` lub pliku własnym, §3) \| mapa różnic tej pary. Kontrolki edytora leżą poza `st.form`, bo podgląd odświeża się przy zmianie wartości (wyjątek §3); edytor nie wywołuje silnika i nie zapisuje plików. Przyciski „Zatwierdź krok” (dopisuje lub zastępuje krok w liście kaskad i zamyka okno przez `st.rerun()`) i „Anuluj”. Wspólny dla Attack i Lab. |
| ↳ kontrolki parametrów ataków | Etykieta `<etykieta> (nazwa)` i `help` = opis + zakres („Zakres 0 … 2 147 483 647.”), oba z `attack_mgr.PARAM_INFO` i `PARAM_RANGES` (`01_PROJECT_ASSUMPTIONS.md` §4.3), np. „Kąt obrotu [°] (angle)”. Wartości domyślne z `attack_mgr.resolve_params(name)`, granice wyłącznie z `attack_mgr.PARAM_RANGES` (GUI ich nie wymyśla): parametr `int` → `st.slider(step=1)`, `kernel` → `st.slider(step=2)` od 1 (wartości nieparzyste); `float` → `st.slider` z krokiem `0.01` dla zakresu o długości ≤ 1 i `0.1` dla pozostałych; `seed` → `st.number_input(step=1)` z granicami z `PARAM_RANGES`; `bool` (`oracle_resync`) → `st.checkbox`. Wartość spoza zakresu odrzuca `core` (`ValueError` → `st.error`). |
| ↳ zaznaczenie obszaru (`cropping`) | Wspólny komponent `region_selector` w `gui/views/__init__.py` (ten sam co w podglądzie wczytania z dysku): obraz jako `px.imshow` w `st.plotly_chart(fig, on_select=<funkcja zwrotna>, selection_mode="box", theme="streamlit")` – zaznaczenie prostokątem działa na samym `px.imshow`, bez dodatkowego śladu (sprawdzone w zadaniu 8.5a); funkcja zwrotna przelicza `selection.box` przez `attack_mgr.region_from_box` (granice obrazu, w edytorze 512x512) na całkowite `x`, `y`, `width`, `height` i wpisuje w pola `st.number_input` (widoczne i edytowalne, wywołanie tylko przy zmianie zaznaczenia, więc ręczna edycja pól nie jest nadpisywana). Bieżący obszar z pól jest rysowany na obrazie jako obrys (`add_shape`, `Thumbnail.to_preview`), więc obrys zawsze odpowiada polom, także po ręcznej edycji i po przycisku nad obrazem (wczytanie: „Kadr środkowy” wpisuje `image_mgr.center_region`). Obszar zmienia się nowym zaznaczeniem: uchwyty edycji zaznaczenia są wyłączone (`config={"editSelection": False}`), a po każdym zaznaczeniu wykres dostaje nowy klucz – edycja uchwytami zaznaczenia przywróconego po przeładowaniu nie zawsze trafia do Streamlit 1.67 (sondy zadania 8.5a), a nowe zaznaczenie trafia zawsze. Podgląd pokazuje fragment po sprowadzeniu do 512x512 (albo w pierwotnym położeniu przy `oracle_resync`). Brak zaznaczenia → `width = height = 0` i wariant `fraction` (`01_PROJECT_ASSUMPTIONS.md` §4.3). Krok zatwierdza przycisk „Zatwierdź krok”. |
| Konfiguracja wspólna (W23) | Embedding, Attack, Lab i planer `Analysis` rysują te same kontrolki z kluczami `config-*` (wspólne komponenty `gui/views/__init__.py`): obraz (`config-image`), folder (`config-folder`), źródło etapu embed (`config-source-kind`), profil, tryb ładunku, logo, ziarno, lista algorytmów z `params` i zakresem parametru algorytmu, lista ataków i zakres parametru ataku. Każda zakładka pokazuje kroki, których używa jej akcja; wartość zmieniona w dowolnej zakładce jest widoczna w pozostałych. Wartość początkowa trafia do `st.session_state` przed utworzeniem kontrolki (kontrolka bez `value`/`index` – Streamlit 1.67 ostrzega o podwójnym źródle wartości), a `ui.persist_configuration` w `gui/app.py` przed każdym widokiem utrwala zarejestrowane klucze, bo Streamlit usuwa stan kontrolek nienarysowanych w przebiegu (sonda AppTest 2026-11-25); zmiana zakładki zamyka edytor kroku ataku. Argumenty silnika buduje `ui.shared_configuration()` wyłącznie ze stanu, więc akcja uruchamia dokładnie to, co pokazuje podgląd. Wartości domyślne: `src/example.png`, pierwszy folder z obrazami, profil A, tryb `logo` (`src/logo.png`), `seed=42`, pusta lista algorytmów, 8 ataków domyślnych, zakresy wyłączone. „Wyczyść bieżącą sesję” (`Session`) przywraca wartości domyślne. |
| Podgląd konfiguracji | `Analysis`, między „Źródłem wyników” a planerem: dwa kafelki obok siebie – „Konfiguracja wspólna (następne uruchomienie)” (obraz, folder, źródło etapu embed, ładunek, algorytmy `#n` z chipami `params` – zakres jako `start..stop..step`, ataki z wariantem `none`) i „Konfiguracja sesji <slot> (manifest.json)” wybranej sesji (utworzenie, tryb, obrazy, ładunek, algorytmy, ataki). Chipy jak w §4 (`ui.plugin_badges`, `ui.attack_chip`). |
| Kontrolka zakresu | Konfiguracja wspólna, dwa niezależne zakresy. **Zakres parametru ataku** – pod listą ataków: `st.checkbox` „Zakres parametru ataku”, `st.selectbox` parametru liczbowego kroku (pozycja.krok · atak.parametr) i trzy `st.number_input` – `start`, `stop`, `step` – z granicami `PARAM_RANGES`. **Zakres parametru algorytmu** – pod listą algorytmów: `st.checkbox` „Zakres parametru algorytmu” i `st.selectbox` parametru wpisu (`#n · <name> · symbol (nazwa)`, parametry `int`/`float` z `min` i `max`); pola `start`, `stop`, `step` w kafelku wpisu w miejscu kontrolki parametru, z granicami `PLUGIN_CONFIG["params"]`. Pod polami podpis z tekstem `parametr=start..stop..step`, który trafia do silnika w składni z `02_ARCHITECTURE.md` §2 (rozwinięcie i walidację wykonuje `core`; `ValueError` → `st.error`). Włączony zakres bez parametru liczbowego → „Nie wybrano: …” (W17). |
| Lista algorytmów analizy (W19) | Embedding, Lab i planer `Analysis` – wspólny komponent `gui/views/__init__.py`, lista konfiguracji wspólnej: `st.selectbox` „Algorytm” z przyciskiem pomocniczym „Dodaj do analizy” (lista wyboru z nazwami algorytmów, `format_func=ui.plugin_label`) oraz lista wpisów `#n · <name>` (np. „#1 · DCT”) z przyciskiem „Usuń” przy każdym. Ta sama wtyczka może wystąpić kilka razy – każdy wpis to osobna gałąź tego samego nośnika z własnymi `params` (`02_ARCHITECTURE.md` §2). Wpisy leżą w `st.session_state` ze stałym identyfikatorem (nie pozycją), który tworzy klucze kontrolek `config-<id wpisu>-<parametr>`: usunięcie wpisu nie przesuwa wartości pozostałych i usuwa klucze wpisu, a numer `#n` to bieżąca pozycja na liście. Pusta lista algorytmów na starcie aplikacji (W17); słowo „kolejka” dotyczy wyłącznie ataków (decyzja użytkownika 2026-11-25). |
| ↳ kafelek wpisu | Siatka kafelków wejścia `st.columns(3)` na całą szerokość panelu pod wierszem wyboru, jeden kafelek na wpis (`fill_row`): tytuł `#n · <name> · <cytat skrócony>` (np. „#1 · DCT · Chang i in., 2007”; cytat skrócony `ui.short_citation(source)`: nazwisko pierwszego autora, przy dwóch autorach „A i B”, przy trzech i więcej „A i in.”, oraz rok), podpis z pojemnością i ślepotą, pola zakresu parametru algorytmu (gdy wpis jest objęty zakresem), kontrolki parametrów sterowalnych i chipy parametrów stałych (wiersz niżej). |
| Formularz parametrów wtyczek (`PLUGIN_CONFIG["params"]`) | Osobny blok na wtyczkę: kafelek wpisu listy algorytmów (konfiguracja wspólna, poza `st.form`) albo kafelek parametrów pliku własnego w Extraction (wewnątrz `st.form`). Kontrolki wyłącznie dla parametrów `tunable=True` (`plugin.md` §1.3, `PluginInfo.tunable_params`), w kolejności deklaracji, z etykietą `symbol (nazwa)` (bez symbolu – sama nazwa), wartość początkowa `default` w `st.session_state`: `int` z zakresem `max − min ≤ 1000` → `st.slider(min_value=min, max_value=max, step=1)`; `float` → `st.slider(min_value=min, max_value=max, step=0.001, format="%.3f")`; `int` o szerszym zakresie → `st.number_input(min_value=min, max_value=max, step=1)`; `str` z kluczem `choices` → `st.selectbox`. Zawsze `help=param["description"]`. Parametry `tunable=False` przyjmują `default` i są pokazane pod podpisem „Parametry stałe (wartości domyślne)” jako szare chipy `nazwa=wartość` z opisem w dymku. Do silnika trafia komplet `params`. |
| Przycisk akcji | Jeden przycisk główny na akcję: `type="primary"`, `width="stretch"`, bez ikony – `st.form_submit_button` formularza albo `st.button` pod konfiguracją wspólną (Embedding, Lab, planer `Analysis`). Przyciski pomocnicze (okna Eksploratora, lista kaskad, nawigacja w nagłówku) mają `type="secondary"`. |
| Gotowość akcji (W17) | Każda wartość, której użyje akcja, jest widoczna w kontrolce jako wybrana; GUI nie dodaje niczego po cichu, a pozycje wybrane domyślnie można odznaczyć. Stała część potoku, której nie da się odznaczyć (wariant `none` w `Lab` i planerze `Analysis`), jest opisana podpisem przy liście ataków. Gdy brakuje wymaganego wyboru (algorytm, atak lub kaskada, obraz, folder, parametr zakresu, obraz oryginalny wtyczki nieślepej, folder zapisu, potwierdzenie), nad przyciskiem głównym stoi `st.info` „Nie wybrano: …” z nazwą kroku (`ui.action_ready`), a przycisk ma `disabled=True`: etap nie startuje, panel się nie zwija i nie pojawia się `st.error`. Pola tekstowe wewnątrz `st.form` (nazwa sesji) sprawdzane są po kliknięciu tym samym `st.info`. Dwa wpisy listy algorytmów tej samej wtyczki z identycznymi `params` (`core` scaliłby je po cichu w jedną gałąź) → `st.info` z numerami wpisów, np. „Wpisy #1, #2 (DCT) mają identyczne parametry…”, i nieaktywny przycisk akcji: kontrolki konfiguracji wspólnej leżą poza formularzem, więc powtórzenie jest widoczne przed kliknięciem. Potwierdzenie akcji nieodwracalnej leży poza formularzem i obowiązuje dla jednego kliknięcia. |
| Sesja wyników | Sekcja wyników opartych na `workspace/current/` zaczyna się podpisem `ui.session_caption`: data utworzenia, obrazy i wtyczki z `manifest.json`, aby wyniki wcześniejszej sesji nie wyglądały na wynik ostatniego kliknięcia. |
| Przejście do kolejnego etapu | Po zakończonym etapie, pod wynikami, `st.page_link` do następnej zakładki potoku (`Embedding → Attack → Extraction`). Dane przekazuje sesja plikowa, nie stan widoku; przejście do `Analysis` przekazuje slot sesji w `st.query_params` (`session`). Z `Embedding` drugi odnośnik pomija `Attack` i otwiera `Extraction` z wybranym obrazem źródłowym w `st.query_params` (`image`, W18). |
| Tabela wyników (`st.dataframe`) | `hide_index=True`. Liczby formatowane przez `st.column_config.NumberColumn(format="%.<N>f")`, gdzie `N` pochodzi z `metrics.METRIC_DECIMALS`. |
| Wyróżnienie `passed` | W tabelach tekst `tak`/`nie` jak w CLI, bez kolorowania tła; w kafelkach chip `st.badge` (`green` / `red`). |
| Pasek postępu (`on_progress`) | Dla `engine.embed`, `engine.attack`, `engine.extract` i `engine.benchmark`: `st.progress(0.0)` aktualizowany funkcją zwrotną `on_progress(done, total)` z tekstem `Wykonano {done} / {total}`, czyszczony (`.empty()`) po zakończeniu. `engine.run()` nie przyjmuje `on_progress`, więc Lab używa `st.spinner`. |
| Błędy | Błędy walidacji wejścia zgłoszone przez `core` (wartość spoza dziedziny, uszkodzony plik) jako pojedynczy `st.error`; brak wyboru nie jest błędem (wiersz „Gotowość akcji”); tekst wyjątku wyświetlany dosłownie (znaki Markdown poprzedzone `\`, inaczej ścieżka Windows `…\_plik` traci ukośnik). Błędy wykonania kombinacji (`StageReport.errors`) zgrupowane pod wynikami w jednym zwiniętym `st.expander(f"Błędy wykonania ({len(errors)})")`. |
| Stan pusty | W miejscu wyników pojedynczy `st.info` wskazujący dokładną nazwę zakładki, od której należy zacząć (np. „Brak obrazów ze znakiem – zacznij od zakładki Embedding”). |
| Karty KPI (`st.metric`) | Wyłącznie w zakładce `Analysis` (§7.6). |

---

## 7. Widoki (w kolejności zakładek)

### 7.1. Home (`home.py` – wzorowany na `OverviewView.tsx`)
* **Nagłówek:** `WATERapp` i jedno zdanie roli aplikacji, bez przycisków w prawej kolumnie (wyjątek od §5).
* **Opis (kafelek neutralny, cała szerokość):** dwa–trzy zdania idei (powtarzalne porównanie algorytmów znakowania według jednego protokołu: osadzenie, atak, ekstrakcja, ocena); pod nimi rząd przycisków wyrównany do lewej, jak w `OverviewView.tsx`: „Zaplanuj badanie” (`st.switch_page` do `Analysis` z `query_params={"plan": "1"}` – otwarty planer), „Znakowanie” (`st.switch_page` do `Embedding`) i „Załaduj swój algorytm” (W22; okno Eksploratora z filtrem `*.py`, `engine.install_plugin` pod `st.spinner`, dymek ze wskazaniem szablonu `plugins/plugin_template.py` i dokumentacji tworzenia wtyczek – bez ujawniania wewnętrznych ścieżek `agents/project_rules/` w komunikatach UI); pod przyciskami pasek założeń `st.columns(5)`: rozdzielczość (`image_mgr.COVER_SIZE`, pomost `RGB ↔ YCbCr`), profil A i profil B (`payload_mgr.PROFILES`: bity, wymiary logo), liczba ataków (`len(attack_mgr.attack_names())`), liczba wtyczek (`len(engine.discover_plugins())`, bazowe i użytkownika). Każda pozycja: etykieta `st.caption`, wartość czcionką o stałej szerokości, jednolinijkowy opis `st.caption`. Wartości wyłącznie ze stałych `core`.
* **Raport wczytania wtyczki (W22):** po „Załaduj swój algorytm” kafelek neutralny pod opisem, w stanie widoku do kliknięcia „Zamknij raport”: przyjęcie – `st.success` z nazwą `name`, plikiem i liczbą zaliczonych kontroli; odrzucenie – `st.error` z liczbą niezaliczonych kontroli i odwołaniem do dokumentacji wtyczek (`plugin.md` §7, w UI bez wewnętrznej ścieżki `agents/project_rules/`), pod nim lista Markdown „grupa – kontrola: `szczegóły`”; ostrzeżenia `test_plugin.py` jako `st.warning`; `st.expander` z tabelą wszystkich kontroli i metryk informacyjnych.
* **Wtyczki znakowania (W21):** siatka kafelków neutralnych (3 kolumny) z `engine.discover_plugins()`, bez powtórzeń nazwy algorytmu. Kafelek z góry do dołu:
  1. trzy chipy: nazwa `name` (`blue`) · rodzina · podkategoria (`gray`) według tabeli `domain` niżej; wtyczka użytkownika ma czwarty chip „Użytkownika” (`violet`, dymek ze ścieżką `workspace/plugins/…`);
  2. zdanie „Algorytm opracowany w pracy „<title>” w roku <year>, opublikowanej w <venue>: <summary>.” (`source` i `summary` z `PLUGIN_CONFIG`, `plugin.md` §1.3);
  3. wiersz „Autorzy: …” (lista `authors` rozdzielona przecinkami);
  4. `identifier` czcionką o stałej szerokości, pod nim `note` (jeśli jest);
  5. stopka zwykłą czcionką (`st.markdown`, nie `st.caption`) z jednostką w etykiecie: „Pojemność [bit] `12 978` · Ekstrakcja `ślepa` · Profile `A, B`” (`nieślepa` dla `is_blind=False`);
  6. tylko wtyczka użytkownika: przycisk „Usuń” (`engine.remove_plugin`, dymek: plik źródłowy i wyniki sesji pozostają).

  | `domain` | Rodzina | Podkategoria |
  |---|---|---|
  | `Spatial` | Klasyczny | Dziedzina przestrzenna |
  | `DCT`, `DWT` | Klasyczny | Dziedzina częstotliwości |
  | `DWT-DCT`, `DWT-SVD` | Klasyczny | Hybrydowy |
  | `DL` | DL | Koder-dekoder CNN |
* **Metryki:** siatka 4 kafelków neutralnych – PSNR, SSIM, BER, NCC: nazwa z jednostką, wzór w zapisie matematycznym `st.latex` (definicje z `03_TOOLS_AND_ENV.md` §3.1; KaTeX i jego czcionki są w paczce Streamlit, bez zasobów z sieci), zakres wartości, próg ze stałych `core.metrics` (BER: po ataku i bez ataku).
* Bez stanu sesji (→ `Session`) i bez tabeli rejestru wtyczek (→ CLI `plugins`).

### 7.2. Embedding (`embedding.py`)
* **Panel konfiguracji (zwijany):** jeden wiersz trzech kroków `st.columns(3)`, każdy krok w kafelku wejścia:
  1. **Obraz nośny:** `st.segmented_control` „Źródło obrazów” – „Jeden obraz” (domyślnie; `st.selectbox` z `src/example.png`, obrazami z `workspace/datasets/` i `workspace/uploads/`, przycisk „Wczytaj z dysku…”) albo „Folder” (`st.selectbox` folderów z `workspace/datasets/` i `workspace/uploads/`, przyciski „Wczytaj z dysku…” i „Wczytaj folder…” w jednym wierszu); okna Eksploratora §6; podgląd nośnika (dla folderu – pierwszy obraz). Obraz to ten sam wybór co w Lab, a folder – co w planerze `Analysis` (konfiguracja wspólna, §6; decyzja 2026-11-25: Lab potrzebuje obrazu, a Analysis folderu, więc jedna lista obrazów i folderów została rozdzielona).
  2. **Ładunek:** profil `A` / `B`, tryb `logo` (`st.selectbox` z `src/logo.png` – domyślnie – i plikami z `workspace/payloads/`, przycisk „Wczytaj logo…”, podgląd ładunku profilu) albo `random` (ziarno `seed`).
  3. **Algorytmy:** lista algorytmów analizy (§6) – wybór algorytmu, „Dodaj do analizy”, lista wpisów `#n · <name>` z „Usuń”; ten sam algorytm można dodać kilka razy z innymi parametrami (W19); opcjonalny zakres parametru algorytmu (§6).
  
  Wszystkie kontrolki należą do konfiguracji wspólnej (§6) i leżą poza formularzem: wiersz kroków, pod nim siatka kafelków wpisów listy algorytmów (§6). Przycisk główny `st.button` „Uruchom osadzanie” wywołuje `engine.embed()` z paskiem postępu.
* **Porównanie gałęzi (po uruchomieniu, pod panelem):** kilka algorytmów to niezależne gałęzie tego samego nośnika (`02_ARCHITECTURE.md` §2). Jeden kafelek na gałąź z tytułem „Gałąź <name>” (np. „Gałąź DCT”) i wierszem 3 obrazów tej samej wielkości: nośnik `0_cover/` (wejście) | obraz ze znakiem `1_embedded/` (wynik wyróżniony) | mapa osadzenia (neutralny); pod wierszem chipy: wtyczka z `params`, `PSNR` [dB] i `SSIM` (podgląd §3). Przy wielu obrazach źródłowych obraz do porównania wybiera `st.selectbox`. Pod porównaniem `st.page_link` do `Attack` oraz „Pomiń ataki – przejdź do zakładki Extraction” (W18): `st.page_link` do `Extraction` z obrazem z listy „Obraz do porównania” w `query_params={"image": <nazwa>}`.

### 7.3. Attack (`attack.py`)
* **Źródło (§6):** „Bieżąca sesja” – pliki `1_embedded/` (domyślnie) albo „Plik własny”.
* **Kreator ataków (panel zwijany):** lista kaskad konfiguracji wspólnej z opcjonalnym zakresem parametru ataku i edytor kroku ataku (§6); obraz do podglądu w edytorze wybiera `st.selectbox` (pliki `1_embedded/` z gałęzią wtyczki) albo jest nim plik własny. Bieżąca sesja: przycisk główny „Wykonaj ataki” wywołuje `engine.attack()` na wszystkich plikach `1_embedded/`. Plik własny: wczytanie przez okno Eksploratora, folder wyjściowy wskazany w oknie wyboru folderu, przycisk główny „Wykonaj i zapisz” wywołuje `engine.attack_file()` – bez PSNR, SSIM, `results.csv` i bez zmiany `workspace/current/` (W11).
* **Wyniki (pod panelem, cała szerokość):** plik źródłowy wybiera `st.selectbox`. Każdy atak i każda kaskada w osobnym kafelku neutralnym z opisem łańcucha nazwami ról (§4): Obraz ze znakiem (chip wtyczki z `params`) → Krok 1: atak (parametry czcionką o stałej szerokości) → Krok 2 … → Obraz po ataku; ścieżki `1_embedded/<plik>` i `2_attacked/<plik>` w „Szczegółach” kafelka, a pod opisem wiersz obrazów równej wielkości: obraz źródłowy (wejście) | obraz po każdym kroku z `attack_mgr.cascade_steps` (podgląd §3) | wynik z `2_attacked/` (wynik wyróżniony; ostatni krok jest mu równy) | mapa ataku `1_embedded/` → `2_attacked/` z paskiem skali. Każda mapa ma własną skalę, bo zakres zmian zależy od ataku. Dla pliku własnego te same kafelki ze ścieżką zapisanego wyniku zamiast `2_attacked/`. Pod wynikami `st.page_link` do `Extraction`.

### 7.4. Extraction (`extraction.py`)
* **Nagłówek:** przyciski „Analiza statystyczna” (`st.switch_page` do `Analysis` z `query_params={"session": "current"}`) i „Eksport PDF” (okno „Zapisz jako”, potem `report_mgr.export_pdf` bieżącej sesji); oba nieaktywne bez `results.csv`.
* **Źródło (§6):** „Bieżąca sesja” albo „Plik własny”.
* **Panel sterowania (zwijany):** bieżąca sesja – przycisk główny „Wyodrębnij i oceń” wywołuje `engine.extract()` (z `evaluate()`) z paskiem postępu. Plik własny (W11) – obraz ze znakiem wczytany przez okno Eksploratora, jawnie podana wtyczka z `params` i profil, dla wtyczki nieślepej (`is_blind=False`) także nośnik, opcjonalne logo wzorcowe, folder wyjściowy; przycisk główny „Odczytaj znak” wywołuje `engine.extract_file()` i pokazuje kafelek: obraz weryfikowany | znak odzyskany | znak wzorcowy (tylko z logo), BER i NCC tylko przy podanym logo; ścieżka zapisanego znaku pod kafelkiem. Bez `results.csv` i bez zmiany `workspace/current/`.
* **Wyniki sesji:** filtr kombinacji poza formularzem – `st.multiselect` wtyczek i ataków (domyślnie wszystkie) oraz `st.selectbox` obrazu przy sesji wieloobrazowej; parametr `image` z `st.query_params` (przejście z `Embedding`, W18) jednorazowo ustawia ten wybór i jest usuwany z adresu. Ekstrakcja bez etapu `attack` daje wyłącznie wariant `none`. Dla każdego wiersza `results.csv` po filtrze kafelek z jednym wierszem 3 obrazów tej samej wielkości: obraz weryfikowany (wejście; „Obraz ze znakiem” z `1_embedded/` dla `none`, inaczej „Obraz po ataku” z `2_attacked/`; nad wierszem chipy wtyczki z `params` i ataku z `attack_params`, ścieżki plików w „Szczegółach”) | znak odzyskany z `3_extracted/` (wynik wyróżniony – rola najmocniejsza) | znak wzorcowy (wzorzec; tryb `logo` – logo z manifestu po binaryzacji profilu, tryb `random` – bity wzorca z `payload_mgr` dla nazwy obrazu i ziarna jako obraz); pod wierszem chipy `BER`, `NCC`, `passed`. Pod kafelkami `st.expander("Tabela wyników (results.csv)")` z pełną tabelą.

### 7.5. Lab (`lab.py`)
* Konfiguracja wspólna z Embedding, Attack i planerem `Analysis` (W23, §6), układ jak w planerze: wiersz wyboru w 4 kolumnach (obraz nośny | profil i ładunek | algorytmy z zakresem parametru algorytmu | „Dodaj atak” z zakresem parametru ataku), pod nim siatka kafelków listy ataków (§6) i siatka kafelków wpisów listy algorytmów, przycisk główny `st.button` „Uruchom analizę” wywołujący `engine.run()` ze `st.spinner`, siatka 5 kolumn na kombinację `wtyczka × atak` (Obraz oryginalny | Obraz ze znakiem | Mapa różnic: oryginał → ze znakiem, ze wspólną skalą | Obraz po ataku | Znak odzyskany – nazwy ról z §4, ścieżki `0_cover/` … `3_extracted/` w „Szczegółach” kombinacji) i tabela metryk.
* Obraz nośny: obraz konfiguracji wspólnej (`config-image`, ten sam co „Jeden obraz” w Embedding: `src/example.png`, `workspace/datasets/`, `workspace/uploads/`, „Wczytaj z dysku…”); obraz własny jest nośnikiem nowej analizy.
* Ataki: lista kaskad z edytorem kroku ataku (§6, z zaznaczeniem obszaru dla `cropping`), domyślnie 8 ataków, oraz opcjonalny zakres jednego parametru ataku (§6), rozwijany przez silnik do listy ataków.
* Obrazy siatki mają tę samą wielkość (logo `np.repeat` do 512x512).

### 7.6. Analysis (`analysis.py`)
* **Nagłówek:** przycisk „Eksport PDF” (okno „Zapisz jako”, potem `report_mgr.export_pdf` wybranej sesji).
* **Źródło wyników:** `st.selectbox` slotów `current`, `previous` i sesji zapisanych (`storage_mgr.session_slots()`); domyślnie wartość `st.query_params["session"]`, w przeciwnym razie `current`. Wyniki wczytuje `storage_mgr.read_results`.
* **Podgląd konfiguracji (§6):** pod „Źródłem wyników” kafelki „Konfiguracja wspólna (następne uruchomienie)” i „Konfiguracja sesji <slot> (manifest.json)” wybranej sesji (W23).
* **Planer badania:** `st.expander("Planer badania", expanded=<plan=1 w st.query_params albo brak wyników>)`. Planer rysuje konfigurację wspólną (§6) w wierszu 4 kolumn (folder | profil i ładunek | algorytmy z zakresem parametru algorytmu | „Dodaj atak” z zakresem parametru ataku), pod nim siatkę kafelków listy ataków i siatkę kafelków wpisów listy algorytmów. Szablon (`st.segmented_control`) wyznacza tryb uruchomienia i wymagania gotowości (W17) wobec konfiguracji wspólnej (typowe plany analizy benchmarkowej – cel 9):
  1. **Porównanie algorytmów** – folder, co najmniej dwa wpisy listy algorytmów (§6; także ta sama wtyczka z różnymi `params`), lista kaskad (domyślnie 8 ataków klasycznych; opcjonalnie ataki DL `dl_regen`, `dl_adv`);
  2. **Odporność w funkcji parametru ataku** – folder, co najmniej jeden wpis listy algorytmów, włączony zakres parametru ataku (§6);
  3. **Kompromis parametr wtyczki – jakość** – folder, co najmniej jeden wpis listy algorytmów, włączony zakres parametru algorytmu (§6), lista kaskad według potrzeby (pozycje można usunąć);
  4. **Analiza FPR (obrazy nieznakowane)** – opcjonalny plan oceny fałszywych alarmów (`03_TOOLS_AND_ENV.md` §3.1): folder czystych obrazów, profil/ładunek i co najmniej jeden wpis listy algorytmów; przełącznik `st.toggle` „Dołącz benchmark z listą ataków (TPR@FPR)” (domyślnie wyłączony, widoczny tylko w szablonie 4): wyłączony – przycisk uruchamia `engine.evaluate_fpr()` (lista ataków nieużywana, CLI `fpr`) i zapisuje `fpr_results.csv`; włączony – `engine.benchmark(…, fpr=True)` z listą ataków i plan FPR na tych samych nośnikach (CLI `benchmark --fpr`, zestawienie `TPR@FPR`);
  5. **Porównanie pojemności (Profil A vs B)** – zestawienie porównawcze dwóch sesji o tym samym zbiorze obrazów (np. tych samych algorytmów w Profilu A i Profilu B) prezentowane bez ponownego uruchamiania silnika (`report_mgr.compare_sessions`, `02_ARCHITECTURE.md` §3; CLI `report --session <1> --compare <2>`; decyzja użytkownika 2026-11-25). Zamiast wiersza konfiguracji wspólnej i przycisku „Uruchom badanie” planer pokazuje dwie kolumny: „Sesja 1” – slot wybrany w „Źródle wyników” – i „Sesja 2” – `st.selectbox` „Sesja porównywana” (sloty z `results.csv` poza sesją 1); brak którejś sesji z wynikami → `st.info` „Nie wybrano: …” (W17). Pod wyborem podpis „Odpowiednik CLI” i kafelek „Zestawienie sesji: <sesja 1> vs <sesja 2>”: chipy sesji (profil; dymek: ładunek, liczba obrazów, data utworzenia), dwa wykresy słupkowe zgrupowane (oś X algorytm, słupki – sesje, wąsy 95% CI po obrazach): PSNR osadzenia i średni BER po atakach z równym ważeniem kategorii (z linią progu BER po ataku), tabele „Algorytmy” i „Warianty ataku” (`report_mgr.format_comparison` – te same komórki co CLI, w jednej linii) i legenda `report_mgr.COMPARISON_LEGEND`. Kafelek leży w planerze (bez `st.expander` – planer jest panelem zwijanym); różne zbiory obrazów → `st.error` z treścią `ValueError`.
  
  Folder z `workspace/datasets/` albo `workspace/uploads/` (przycisk „Wczytaj z dysku…” importuje kilka plików do `workspace/uploads/`, a „Wczytaj folder…” – folder z dowolnej lokalizacji do `workspace/uploads/<nazwa>/`, §6); profil i ładunek konfiguracji wspólnej (domyślnie `logo`, `src/logo.png`; decyzja 2026-11-25 – jedna wartość domyślna dla wspólnego stanu). Przycisk główny `st.button` „Uruchom badanie” wywołuje `engine.benchmark()` (dla szablonu 4 – `engine.evaluate_fpr()` albo `engine.benchmark(…, fpr=True)` według przełącznika) z paskiem postępu; po zakończeniu źródłem jest `current`. Pod przyciskiem (szablony 1–4, gdy wybrano folder i co najmniej jeden algorytm) podpis „Odpowiednik CLI: `python -m cli.cli_app benchmark … | fpr …`” – komenda uruchamiająca ten sam plan z bieżącej konfiguracji wspólnej: `--plugin` i `--attack` w składni z zakresami `start..stop..step`, profil i ładunek jawnie (`--logo` albo `--seed`), `--fpr` dla szablonu 4 z przełącznikiem.
* **Pasek KPI:** rząd 4 kart `st.metric` ze zliczeń wybranego `results.csv`: liczba wierszy, obrazów, wtyczek i wierszy `passed = tak`.
* **Konfiguracja wykresów (W24):** kafelek neutralny pod paskiem KPI: `st.segmented_control` „Widok” – „Porównanie algorytmów” (domyślnie; jakość osadzenia, odporność na atak, degradacja obrazu po ataku, kompromis, macierz średniego BER, znaki odzyskane, koszt czasowy, oraz sekcja FPR gdy obecny `fpr_results.csv`) albo „Wpływ parametru” (degradacja obrazu po ataku, kompromis, przebiegi parametru ataku i wtyczki; bez przebiegu – `st.info` z odesłaniem do szablonów 2 i 3 planera), przełącznik „Metryka odporności” `BER` / `NCC`, `st.multiselect` „Algorytmy” (warianty wtyczek z `report_mgr.series_keys`, etykieta z nazwą algorytmu i parametrami różniącymi warianty) i „Ataki” (nazwy z `report_mgr.attack_names`; wariant `none` zawsze), oba domyślnie z kompletem pozycji i z kluczem zależnym od listy opcji (nowa sesja zaczyna od pełnego wyboru), oraz „Obraz macierzy znaków” (`st.selectbox` przy kilku obrazach sesji). Kontrolki leżą poza `st.form`: zmieniają wyłącznie prezentację wyników z pliku (tabele scenariuszy buforowane `st.cache_data` po czasie modyfikacji `results.csv` i wyborze), bez wywołań silnika. Pusty wybór algorytmów – `st.info` zamiast kafelków (W17).
* **Kafelki scenariuszy:** §8. Kafelek planu FPR jest ostatnim kafelkiem widoku „Porównanie algorytmów” i podlega filtrowi „Algorytmy”; sesja z samym planem FPR (bez `results.csv`) pokazuje wyłącznie kafelek FPR – bez paska KPI, „Konfiguracji wykresów” i raportu zbiorczego.
* **Raport zbiorczy (na samym dole widoku, pod kafelkami scenariuszy – decyzja użytkownika 2026-11-20):** kafelek z tabelą `metrics.summarize_results()` w formacie `report_mgr.format_summary` (komórka „średnia ± odchylenie [dolna; górna]” – 95% CI w tej samej linii, `n`; reguła grupowania i definicja CI z `02_ARCHITECTURE.md` §3) z nazwami algorytmów w kolumnie `plugin` oraz `st.expander("Surowe dane pomiarowe (results.csv)")`.

### 7.7. Session (`session.py`)
* **Bieżąca sesja (kafelek neutralny):** manifest (`created`, `mode`, profil, ładunek, liczba obrazów z listą w `st.expander`, wtyczki z `params`, ataki z parametrami, `stages_done`), etapy z liczbą plików (`0_cover/`, `1_embedded/`, `2_attacked/`, `3_extracted/`), środowisko (`environment`) i liczba wierszy `results.csv`. Brak manifestu → `st.info` z nazwami zakładek `Embedding`, `Lab`, `Analysis`.
* **Sloty sesji (kafelek neutralny):** tabela `storage_mgr.session_slots()` – slot (`current`, `previous`, `saved/<nazwa>`), data utworzenia, tryb, profil, liczba obrazów, liczba wierszy wyników.
* **Akcje (kafelki wejścia, każda w osobnym `st.form` z przyciskiem głównym):**
  * zapis bieżącej sesji pod własną nazwą z opcją nadpisania – `storage_mgr.save_session`;
  * przywrócenie `previous` albo sesji zapisanej do `current` (podpis: bieżąca sesja trafi do `previous/`) – `storage_mgr.restore_session`;
  * eksport slotu jako folder albo ZIP do folderu wskazanego w oknie Eksploratora – `storage_mgr.export_session`;
  * usunięcie sesji zapisanej z polem potwierdzenia – `storage_mgr.delete_saved_session`;
  * wyczyszczenie bieżącej sesji z polem potwierdzenia – `storage_mgr.clear_session` (bieżąca sesja trafia do `previous/`, `02_ARCHITECTURE.md` §3), a następnie restart widoków: `st.session_state` i `st.query_params` są czyszczone i aplikacja przeładowuje się (`st.rerun`), więc wszystkie zakładki wracają do stanu pierwszego uruchomienia – nośnik `src/example.png`, logo `src/logo.png`, otwarte panele konfiguracji, puste listy wyboru; komunikat o wyniku w kafelku akcji po przeładowaniu (decyzja użytkownika 2026-11-23).
* Reguły slotów (przeniesienie `current/` → `previous/`, przywracanie, eksport): `02_ARCHITECTURE.md` §3.

---

## 8. Kafelki scenariuszy (zakładka Analysis) i wykresy

Scenariusze wykrywa `report_mgr.detect_scenarios(results)`, a wartości wykresu podaje `report_mgr.scenario_table(results, scenario)`
(średnia, odchylenie standardowe, 95% przedział ufności CI, minimum, maksimum i `n` według reguły grupowania z `02_ARCHITECTURE.md` §3). Ta sama lista
scenariuszy (dla wszystkich wyników sesji) trafia do raportu PDF. W `Analysis` wyniki zawęża najpierw „Konfiguracja wykresów”
(§7.6, `report_mgr.select_results(results, series, attacks)`: wybrane warianty wtyczek `(klucz, params)` i nazwy ataków; wiersze
`none` wybranych wariantów zostają zawsze), a widok pokazuje swoje rodzaje scenariuszy. Każdy wykryty scenariusz to osobny kafelek
neutralny: tytuł-zdanie, chipy (metryka, wtyczki, `n` albo obraz), wykres Plotly i zwinięty `st.expander` z tabelą scenariusza.
Kolejność kafelków jak w tabeli. Wzorce wykresów z przeglądu literatury (W24, 2026-11-25, oraz cel 9): Jane i in. (tab. 3, rys. 7–8),
Yusof i Khalifa (rys. 8, 11, 14–17), Macq i in. (2004), WAVES (An i in., 2024).

| Scenariusz | Widok | Warunek wykrycia w `results.csv` | Przykładowy tytuł kafelka | Wykres |
|---|---|---|---|---|
| Jakość osadzenia | porównanie | co najmniej jeden wiersz `attack = none` | „Niewidoczność wtyczek: PSNR i SSIM” | dwa wykresy słupkowe obok siebie: oś X wtyczka (z `params` przy kilku wariantach), oś Y średni `PSNR [dB]` i `SSIM` |
| Odporność na atak | porównanie | jeden kafelek na każdą nazwę ataku różną od `none` (kaskada = jedna nazwa z `+`) | „Wpływ algorytmu na odporność na jpeg” | słupkowy zgrupowany (`barmode="group"`): oś X wariant ataku (`attack_params`), serie = wtyczki (wszystkie na jednym wykresie), oś Y średni `BER` albo `NCC` |
| Odporność a degradacja obrazu po ataku | porównanie i parametr | wiersz z atakiem z określonym `attack_psnr` (sesje sprzed kolumny – bez kafelka) | „Odporność a degradacja obrazu po ataku” | punktowy: oś X średni `PSNR po ataku [dB]`, oś Y średni `BER` albo `NCC`; kolor – wariant wtyczki, znacznik – nazwa ataku (osobna legenda znaczników), warianty jednego ataku połączone linią w kolejności osi X; punkt = grupa wariant wtyczki × wariant ataku; gdy wśród ataków kafelka jest atak geometryczny (`rotation`, `scaling`, `cropping`, także jako krok kaskady) – zastrzeżenie `report_mgr.geometric_note` o nieporównywalności `attack_psnr` ataków geometrycznych z sygnałowymi (`03_TOOLS_AND_ENV.md` §3.1): w Analysis `st.caption` pod wykresem, w PDF tekst pod wykresem strony |
| Kompromis niewidoczność–odporność | porównanie i parametr | wiersze `none` i wiersze z atakiem | „Kompromis niewidoczność–odporność” | punktowy: oś X średni `PSNR [dB]` osadzenia (wiersze `none`), oś Y średni `BER` agregowany z **równym ważeniem kategorii ataków** (najpierw średnia w obrębie nazwy ataku, następnie średnia po kategoriach – eliminacja zniekształcenia przy przeszukiwaniu parametrów jednego ataku; definicja i rozdzielenie dyspersji międzyobrazowej od międzyatakowej: `02_ARCHITECTURE.md` §3); wąsy obu osi – 95% CI po obrazach (decyzja użytkownika 2026-11-25); dymek: `n` obrazów, 95% CI, min–max po obrazach oraz rozrzut kategorii ataków (`ber_attack_std`, `ber_attack_min`, `ber_attack_max`, `n_attacks`); chipy `n` (obrazy) i „kategorie ataków”; warianty jednej wtyczki połączone linią; pionowa linia progu PSNR i pozioma progu BER po ataku |
| Przebieg parametru ataku | parametr | każda trójka wtyczka × atak pojedynczy × parametr, gdy parametr ma co najmniej 3 wartości przy stałych pozostałych parametrach ataku | „BER i PSNR po ataku w funkcji jpeg.quality – DCT” (metryka według przełącznika) | dwa liniowe z punktami: oś X wartość parametru, oś Y średni `BER` albo `NCC` oraz średni `PSNR po ataku [dB]` (siła ataku); osobny kafelek dla każdej wtyczki |
| Przebieg parametru wtyczki | parametr | każda para wtyczka × parametr z `params` o co najmniej 3 wartościach | „PSNR, SSIM, BER i NCC w funkcji quant_scale – DCT” (stałe pozostałe `params` w nawiasie) | cztery liniowe (2 × 2) w funkcji wartości parametru: `PSNR [dB]` i `SSIM` (wiersze `none`, jedna linia na wtyczkę) oraz `BER` i `NCC` (seria na każdy wariant ataku) |
| Macierz średniego BER | porównanie | co najmniej jeden atak poza `none` | „Średni BER: algorytm × atak” | mapa ciepła: wiersze warianty wtyczek, kolumny warianty ataku (z `none`), wartość = średni `BER` z adnotacjami, skala od 0 do odczytu losowego 0,5 (wyższe wartości w kolorze krańcowym); dymek i tabela scenariusza z udziałem `passed = tak` (`passed_share`) i `n` |
| Znaki odzyskane | porównanie | istnieją wyniki | „Znaki odzyskane: algorytm × atak” | siatka obrazów (bez Plotly) dla obrazu z „Konfiguracji wykresów”: pierwsza komórka „Znak wzorcowy”, potem wiersz na wariant wtyczki (chip nazwy) i komórka na wariant ataku – logo z `3_extracted/` (`report_mgr.recovered_mark_path`) powiększone bez interpolacji, podpis „<wariant ataku> · BER <wartość>”, ścieżka pliku w dymku; tabela scenariusza to wiersze `results.csv` bez grupowania (kolumna `image`, `ber`, `ncc`) |
| Koszt czasowy | porównanie | co najmniej jeden wiersz `attack = none` | „Koszt obliczeniowy wtyczek” | słupkowy: oś X wtyczka, średni `embed_time_s` i `extract_time_s` [s] |
| Analiza FPR (fałszywe alarmy, cel 9) | porównanie (plan FPR) | obecny plik `fpr_results.csv` w sesji | „Fałszywe alarmy (FPR) na obrazach nieznakowanych” | rozkład `BER` bez osadzenia dla każdej wtyczki z linią progu `τ` i odczytu losowego `0,5`, krzywa `FPR(τ)` (oraz opcjonalnie `TPR@FPR`, gdy sesja zawiera także `results.csv`), tabela empirycznego `FPR` i referencji dwumianowej |

* Przełącznik metryki `BER` / `NCC` („Konfiguracja wykresów”) jest wspólny dla kafelków odporności na atak, degradacji obrazu po ataku i przebiegu parametru ataku.
* **Wąsy min–max:** słupki i punkty to średnia, wąsy obejmują zakres od minimum do maksimum w grupie (`report_mgr.whiskers`: długości `średnia − min` i `max − średnia`); wąsy ±σ wychodziłyby poza dziedzinę BER (poniżej 0). Wyjątek: wykres kompromisu niewidoczność–odporność i wykresy zestawienia sesji (szablon 5) mają wąsy 95% CI po obrazach (`report_mgr.confidence_whiskers`). Dymek punktu podaje `n`, 95% CI, minimum i maksimum; odchylenie standardowe i 95% CI pozostają w tabeli scenariusza (kolumny `_ci_low`, `_ci_high`) i raporcie zbiorczym.
* Wszystkie wykresy renderowane przez `st.plotly_chart(fig, theme="streamlit")`; jedna stała paleta kolorów przypisana deterministycznie do nazw wtyczek we wszystkich wykresach (kolejność z rejestru wtyczek w danym `workspace`).
* **Linie progów:** zgodnie z `03_TOOLS_AND_ENV.md` §3.2 pozioma linia `fig.add_hline` z opisem, przerywana (`line_dash="dash"`), szara (`line_color="gray"`), bez wpisu w legendzie; wartości i opisy z `report_mgr.METRIC_THRESHOLDS` (stałe `core.metrics`) – te same linie i opisy rysuje raport PDF; dla BER dwie linie (po ataku i bez ataku), na wykresach degradacji obrazu po ataku, kompromisu i FPR (wyłącznie wiersze z atakiem albo bez osadzenia) tylko próg po ataku (`report_mgr.ATTACKED_BER_THRESHOLDS`); bez progów dla czasów i PSNR po ataku.
* **Linia odczytu losowego:** każdy wykres z osią `BER` ma poziomą linię kropkowaną (`line_dash="dot"`) na poziomie `metrics.RANDOM_GUESS_BER` = 0,5 z opisem `report_mgr.RANDOM_GUESS_LABEL` „odczyt losowy (BER = 0.5)” (`03_TOOLS_AND_ENV.md` §3.1), także w PDF.
* **Jedno źródło prezentacji (`report_mgr`):** kolejność ataków (`report_mgr.ordered_attacks`, `attack_rank`), nazwy algorytmów (`report_mgr.plugin_name`, etykiety wariantów `series_labels` – także w tytułach, legendach i tabelach PDF), formatowanie liczb (`report_mgr.format_number`, `format_metric`), kaskada wiersza (`row_cascade`), plik znaku odzyskanego (`recovered_mark_path`), znak wzorcowy (`reference_logo`) i powiększanie logo (`enlarge_logo` z rozmiarem docelowym) są wspólne dla zakładki Analysis i raportu PDF; GUI ich nie powiela.
* Tytuły osi zawierają nazwę metryki i jednostkę (`PSNR [dB]`, `PSNR po ataku [dB]`, `BER`, `Czas [s]`); brak tytułu nad wykresem – opisuje go tytuł kafelka.
* **Zakres rozszerzony (cel 9):** analiza fałszywych alarmów (`FPR` i opcjonalne `TPR@FPR`) jest dostępna w dedykowanym planie analizy FPR (`fpr_results.csv`, `03_TOOLS_AND_ENV.md` §3.1), a porównanie pojemności Profilu A i Profilu B realizuje zestawienie dwóch zapisanych sesji (plan 5 w §7.6). Poza zakresem pozostaje wykres radarowy.

---

## 9. Wzorce graficzne

| Plik lub źródło | Dotyczy | Przejąć | Nie przejmować |
|---|---|---|---|
| `example/gui/components/layout/Navbar.tsx` | `gui/app.py` | strefy marka – linki zakładek – stan: górna nawigacja i znacznik sesji z odnośnikiem do `Session` | gradient i poświata znaku marki, pulsująca kropka i znacznik wersji, przycisk `Run Benchmark` i licznik `BATCH` w pasku, nazwy zakładek prototypu (obowiązuje `02_ARCHITECTURE.md` §4) |
| `example/gui/components/views/OverviewView.tsx` | `Home` i formatowanie tekstu wszystkich widoków | nagłówek z przyciskami; pasek założeń (etykieta – wartość czcionką o stałej szerokości – opis); kafelki algorytmów (chip klucza, rodzina, nazwa, opis, odwołanie do artykułu, stopka z pojemnością); kafelki metryk (nazwa, wzór czcionką o stałej szerokości, opis z progiem); wyróżnione kolorem nazwy metod | gradienty (`bg-gradient-*`, `radial-gradient`), cienie, `animate-pulse`, teksty marketingowe, wartości prototypu (32 768 bitów profilu B, 13 ataków, INN-JPEG, „Complexity”) – wartości wyłącznie ze stałych `core` |
| Paleta Slate/Navy prototypu | §2 | `#0F172A`, `#1E293B`, `#334155`, `#3B82F6`, `#22D3EE`, `#F59E0B` | półprzezroczystość i rozmycie tła (`backdrop-blur`) |
| Pozostałe pliki `example/gui/` (`*StudioView.tsx`, `LaboratoryView.tsx`, `AnalyticsView.tsx`, `EvidenceModal.tsx`, `ToastNotification.tsx`, `core/*.ts`) | – | – | nazwa zakładki ataków z prototypu (obowiązuje `Attack`, W20), modal szczegółów, powiadomienia i automatyczne przekierowanie, przeliczanie na żywo przy zmianie suwaka (poza edytorem kroku ataku), suwak siły α, tryb ładunku Text, mapa błędnych bitów, eksport CSV i LaTeX z przeglądarki, sztuczne dane startowe, logika obliczeniowa w warstwie UI |

Wzorzec negatywny:

* Automatycznie generowane dashboardy („vibecoding”) z emoji i ikonami w każdym nagłówku, wstrzykiwanymi kartami HTML (`unsafe_allow_html=True`), gradientami i poświatami, powiadomieniami `st.balloons()` / `st.toast()`, sekcjami bez obramowania zlewającymi formularze z wynikami oraz przeliczaniem silnika przy każdym ruchu suwaka bez zatwierdzenia formularza.

---

## 10. Kryteria akceptacji

**Stałe:**

* `python -m streamlit run gui/app.py` uruchamia się bez błędów; `pytest tests/` jest zielony.
* Potok wykonany w zakładkach `Embedding`, `Attack` i `Extraction` daje te same metryki co CLI (bez kolumn czasu).
* Widoki nie zawierają obliczeń na obrazach ani metrykach: tylko wywołania `core`, odczyty i podglądy z §3 oraz formatowanie.

**Pierwsze uruchomienie (W1):**

* Zmienne `USERPROFILE` i `HOME` wskazują pusty katalog w `agents/scratchpad/`; `python -m streamlit run gui/app.py` nie zadaje pytań w terminalu, a w wyjściu nie ma pytania o email ani wierszy „Network URL” i „External URL”.
* Po otwarciu strony `Get-NetTCPConnection -OwningProcess <pid procesu Streamlit>` pokazuje wyłącznie adresy pętli zwrotnej (`127.0.0.1`, `::1`).
* W przeglądarce brak menu, przycisku Deploy i wyboru motywu; zmiana pliku w `gui/` nie wywołuje monitu „Source file changed”; wyjątek w widoku nie pokazuje typu ani śladu stosu.
* `streamlit.config.get_option` przy skrypcie `gui/app.py` zwraca wartości z §2.

**Stylu:**

* `gui/app.py` buduje nawigację przez `st.navigation(..., position="top")` z 7 stronami w kolejności z `02_ARCHITECTURE.md` §4; widoki nie używają `st.sidebar`.
* `grep -rn "unsafe_allow_html\|st.balloons\|st.snow\|st.toast\|use_container_width\|import cv2\|from PIL\|matplotlib\|from cli" gui/` nie zwraca wyników.
* `st.html` występuje w `gui/` dokładnie raz (`gui/app.py`, arkusz `theme.css`); `st.dialog` i `tkinter` występują wyłącznie w `gui/views/__init__.py`; parametr `icon=` wyłącznie w `gui/app.py`.
* `gui/theme.css` zawiera wyłącznie selektory `[class*="st-key-tile-<rola>-"]` dla 4 ról z §2 oraz `[class*="st-key-danger-"] button` przycisków usuwania (§2) i nie zawiera `box-shadow`, `gradient`, `animation`, `transition`; każdy przycisk „Usuń” w `gui/` ma klucz z `danger_key`.
* W plikach `gui/` nie występują znaki emoji.
* Każde wywołanie z listy akcji §3 leży w gałęzi `if` przycisku akcji; kontrolki parametrów leżą wewnątrz `with st.form(...)`, z wyjątkiem edytora kroku ataku i konfiguracji wspólnej (§3, §6).
* Konfiguracja wspólna (W23): `AppTest` – wartości ustawione w jednej z zakładek Embedding, Attack, Lab, `Analysis` (obraz, wpis listy algorytmów z parametrem, zakresy, lista ataków, tryb ładunku i ziarno) są widoczne w pozostałych, w podglądzie `Analysis` i po powrocie do zakładki; w wyjściu brak ostrzeżenia „…created with a default value but also had its value set via the Session State API”.
* Test interakcji `streamlit.testing.v1.AppTest` (jednorazowy skrypt w `agents/scratchpad/`, nie w repozytorium): w każdej zakładce zmiana wartości suwaka, pola parametru i kontrolki wyboru **bez** kliknięcia nie zmienia czasu modyfikacji ani liczby plików w `workspace/current/`, `workspace/previous/` i `workspace/saved/`, a kliknięcie przycisku akcji wykonuje akcję z ustawionymi wartościami (widocznymi w `manifest.json` / `results.csv` w kolumnie `params` lub `attack_params`). W `AppTest` wartość kontrolki formularza dociera do akcji tylko wtedy, gdy `set_value(...)` i `click()` poprzedzają ten sam `.run()`.
* Mapy różnic w `Embedding`, `Attack` i `Lab` pochodzą z `metrics.difference_map`; w `gui/` brak odejmowania macierzy obrazów i `np.abs`.
* Obrazy jednego wiersza (porównanie gałęzi, łańcuch kaskady, kafelek ekstrakcji, siatka Lab) mają tę samą wielkość wyświetlania; logo powiększone całkowitą krotnością (`np.repeat`) do 512x512 px bez interpolacji.
* Podpisy obrazów, tytuły kafelków i opisy łańcucha używają nazw ról ze słownika §4; w `gui/` żadne `st.image` nie ma parametru `caption` z nazwą pliku, każdy podpis obrazu ma `help` ze ścieżką pliku, a każdy kafelek z obrazami ma zwinięty `st.expander("Szczegóły")` ze ścieżkami i parametrami.
* Każda logiczna sekcja jest kafelkiem `st.container(border=True, key="tile-<rola>-…")`; wszystkie wywołania `st.plotly_chart` mają `theme="streamlit"`.
