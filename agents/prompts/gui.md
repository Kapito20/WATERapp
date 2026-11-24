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
| Stan aplikacji to pliki sesji (sloty `current/`, `previous/`, `saved/<nazwa>/`), nie `st.session_state`; `st.session_state` przechowuje wyłącznie definicję formularza przed akcją (np. listę kroków kaskady) | `02_ARCHITECTURE.md` §3 |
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
`border`, `background-color`, `border-radius`, `padding`.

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
* Wszystkie kontrolki parametrów (suwaki, pola liczbowe, przełączniki) znajdują się wewnątrz `st.form`. Poza formularzem dozwolone są kontrolki wyboru zmieniające układ (źródło, tryb ładunku, lista wtyczek, lista kaskad, obraz do podglądu, sesja, szablon planera, filtry), przyciski pomocnicze, które nie wywołują silnika, oraz kontrolki edytora kroku ataku i zaznaczenia obszaru w podglądzie wczytania (§6) – zmieniają wyłącznie podgląd w RAM.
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
     * progi `passed` ze stałych `metrics.PSNR_MIN_DB`, `metrics.SSIM_MIN`, `metrics.BER_MAX_ATTACKED`, `metrics.BER_MAX_UNATTACKED` (bez ataku), `metrics.NCC_MIN` – wartości nie są wpisywane ręcznie;
     * komendy CLI otwartej zakładki z `02_ARCHITECTURE.md` §4 (`st.code`, forma `python -m cli.cli_app ...`), w tym składnia ataku, kaskady i zakresu `start..stop..step`.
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
| Okna Eksploratora | Trzy funkcje w `gui/views/__init__.py` na `tkinter.filedialog`, wywoływane z przycisku pomocniczego: **wczytanie** (`askopenfilename(s)`, filtr rozszerzeń ze stałej `IMAGE_EXTENSIONS` w `core`), **zapis** („Zapisz jako”, `asksaveasfilename`) i **wybór folderu** (`askdirectory`). Okno powstaje na ukrytym `tk.Tk()` z atrybutem `-topmost` (nad przeglądarką) i jest niszczone po wyborze; anulowanie nie zmienia niczego. Wczytanie obrazu (nośnik, obraz ze znakiem) pokazuje przed zatwierdzeniem, jeden pod drugim (komponent mieści się w wąskiej kolumnie): „Obraz oryginalny” z zaznaczeniem obszaru (komponent `region_selector`, wiersz niżej; podgląd `image_mgr.thumbnail` o dłuższym boku ≤ 1024 px, obszar w pikselach obrazu pierwotnego przez `Thumbnail.to_original`), przycisk pomocniczy „Kadr środkowy” nad obrazem (wpisuje w pola współrzędne kadru środkowego z `image_mgr.center_region`; pola startują od tych wartości, a obszar równy kadrowi środkowemu trafia do importu jako brak obszaru – wynik identyczny z CLI `import` bez `--region`), „Obraz wczytany (512x512)” – wynik `image_mgr.to_cover(obraz, obszar)` – i opis operacji z `image_mgr` (rozmiar pierwotny, obszar, kadrowanie albo powiększenie, `01_PROJECT_ASSUMPTIONS.md` §2); przy kilku plikach plik do kadrowania wybiera `st.selectbox`, a obszary pozostałych plików są pamiętane w `st.session_state` (definicja formularza); „Szczegóły” – plik źródłowy → plik docelowy (`storage_mgr.import_target`) i obszar każdego pliku. Obszar poza obrazem → `st.error` i nieaktywny „Zatwierdź”; przycisk „Zatwierdź” wywołuje `storage_mgr.import_files(…, regions=…)` (obraz → `workspace/uploads/`, logo bez zmiany rozmiaru → `workspace/payloads/`), a zaimportowany plik staje się wybraną pozycją listy. Wybrana ścieżka zapisu lub folderu jest widoczna w polu tylko do odczytu przed akcją. **Wariant zamienny** (gdy okno `tkinter` w wątku Streamlit nie działa stabilnie: zawieszenie, okno pod przeglądarką, wyjątek Tcl): `st.file_uploader` zamiast wczytania i `st.download_button` zamiast zapisu – objaw i decyzja w dzienniku zadania 8.5. |
| Lista kaskad | Poza formularzem: lista kaskad do wykonania, każda jako rząd chipów kroków `nazwa(param=wartość, …)` z dymkiem opisów parametrów (§4; pojedynczy atak = kaskada z jednym krokiem); przyciski pomocnicze „Dodaj atak”, „Dodaj krok”, „Edytuj”, „Usuń” otwierają edytor kroku lub zmieniają listę w `st.session_state`. Lista trafia do silnika w składni ataku z `02_ARCHITECTURE.md` §2. Wyłącznie 8 ataków z `attack_mgr.attack_names()`. |
| Edytor kroku ataku | Jedyny `st.dialog` aplikacji: `@st.dialog("Krok ataku", width="large")`. Zawiera wybór ataku, kontrolki wszystkich jego parametrów i podgląd w wierszu obrazów: obraz źródłowy \| obraz po kroku (`attack_mgr.apply_attack` w RAM na wybranym pliku `1_embedded/` lub pliku własnym, §3) \| mapa różnic tej pary. Kontrolki edytora leżą poza `st.form`, bo podgląd odświeża się przy zmianie wartości (wyjątek §3); edytor nie wywołuje silnika i nie zapisuje plików. Przyciski „Zatwierdź krok” (dopisuje lub zastępuje krok w liście kaskad i zamyka okno przez `st.rerun()`) i „Anuluj”. Wspólny dla Attack i Lab. |
| ↳ kontrolki parametrów ataków | Etykieta `<etykieta> (nazwa)` i `help` = opis + zakres („Zakres 0 … 2 147 483 647.”), oba z `attack_mgr.PARAM_INFO` i `PARAM_RANGES` (`01_PROJECT_ASSUMPTIONS.md` §4.3), np. „Kąt obrotu [°] (angle)”. Wartości domyślne z `attack_mgr.resolve_params(name)`, granice wyłącznie z `attack_mgr.PARAM_RANGES` (GUI ich nie wymyśla): parametr `int` → `st.slider(step=1)`, `kernel` → `st.slider(step=2)` od 1 (wartości nieparzyste); `float` → `st.slider` z krokiem `0.01` dla zakresu o długości ≤ 1 i `0.1` dla pozostałych; `seed` → `st.number_input(step=1)` z granicami z `PARAM_RANGES`; `bool` (`oracle_resync`) → `st.checkbox`. Wartość spoza zakresu odrzuca `core` (`ValueError` → `st.error`). |
| ↳ zaznaczenie obszaru (`cropping`) | Wspólny komponent `region_selector` w `gui/views/__init__.py` (ten sam co w podglądzie wczytania z dysku): obraz jako `px.imshow` w `st.plotly_chart(fig, on_select=<funkcja zwrotna>, selection_mode="box", theme="streamlit")` – zaznaczenie prostokątem działa na samym `px.imshow`, bez dodatkowego śladu (sprawdzone w zadaniu 8.5a); funkcja zwrotna przelicza `selection.box` przez `attack_mgr.region_from_box` (granice obrazu, w edytorze 512x512) na całkowite `x`, `y`, `width`, `height` i wpisuje w pola `st.number_input` (widoczne i edytowalne, wywołanie tylko przy zmianie zaznaczenia, więc ręczna edycja pól nie jest nadpisywana). Bieżący obszar z pól jest rysowany na obrazie jako obrys (`add_shape`, `Thumbnail.to_preview`), więc obrys zawsze odpowiada polom, także po ręcznej edycji i po przycisku nad obrazem (wczytanie: „Kadr środkowy” wpisuje `image_mgr.center_region`). Obszar zmienia się nowym zaznaczeniem: uchwyty edycji zaznaczenia są wyłączone (`config={"editSelection": False}`), a po każdym zaznaczeniu wykres dostaje nowy klucz – edycja uchwytami zaznaczenia przywróconego po przeładowaniu nie zawsze trafia do Streamlit 1.67 (sondy zadania 8.5a), a nowe zaznaczenie trafia zawsze. Podgląd pokazuje fragment po sprowadzeniu do 512x512 (albo w pierwotnym położeniu przy `oracle_resync`). Brak zaznaczenia → `width = height = 0` i wariant `fraction` (`01_PROJECT_ASSUMPTIONS.md` §4.3). Krok zatwierdza przycisk „Zatwierdź krok”. |
| Kontrolka zakresu | Lab i planer `Analysis`. Poza formularzem (zmieniają układ): `st.checkbox` „Zakres parametru” i `st.selectbox` parametru liczbowego (ataku albo wtyczki). Wewnątrz `st.form`: trzy `st.number_input` – `start`, `stop`, `step` – z granicami wybranego parametru z `PARAM_RANGES` lub `PLUGIN_CONFIG["params"]`. Pod kontrolką podpis z tekstem `parametr=start..stop..step`, który trafia do silnika w składni z `02_ARCHITECTURE.md` §2 (rozwinięcie i walidację wykonuje `core`; `ValueError` → `st.error`). Jeden zakres na kaskadę lub na żądanie wtyczki. |
| Kolejka algorytmów (W19) | Embedding, Lab i planer `Analysis` – wspólny komponent `gui/views/__init__.py`. Poza formularzem (zmienia układ): `st.selectbox` „Algorytm” z przyciskiem pomocniczym „Dodaj do kolejki” (lista wyboru z nazwami algorytmów, `format_func=ui.plugin_label`) oraz lista wpisów `#n · <name>` (np. „#1 · DCT”) z przyciskiem „Usuń” przy każdym. Ta sama wtyczka może wystąpić kilka razy – każdy wpis to osobna gałąź tego samego nośnika z własnymi `params` (`02_ARCHITECTURE.md` §2). Wpisy leżą w `st.session_state` ze stałym identyfikatorem (nie pozycją), który tworzy klucze kontrolek `<widok>-<id wpisu>-<parametr>`: usunięcie wpisu nie przesuwa wartości pozostałych, a numer `#n` to bieżąca pozycja na liście. Pusta kolejka na starcie widoku (W17). |
| ↳ kafelek wpisu | Wewnątrz `st.form`: siatka kafelków wejścia `st.columns(3)` na całą szerokość formularza, jeden kafelek na wpis (`fill_row`): tytuł `#n · <name> · <cytat skrócony>` (np. „#1 · DCT · Chang i in., 2007”; cytat skrócony `ui.short_citation(source)`: nazwisko pierwszego autora, przy dwóch autorach „A i B”, przy trzech i więcej „A i in.”, oraz rok), podpis z pojemnością i ślepotą, kontrolki parametrów sterowalnych i chipy parametrów stałych (wiersz niżej). |
| Formularz parametrów wtyczek (`PLUGIN_CONFIG["params"]`) | Wewnątrz `st.form`, osobny blok na wtyczkę (kafelek wpisu kolejki albo kafelek parametrów pliku własnego w Extraction). Kontrolki wyłącznie dla parametrów `tunable=True` (`plugin.md` §1.3, `PluginInfo.tunable_params`), w kolejności deklaracji, z etykietą `symbol (nazwa)` (bez symbolu – sama nazwa): `int` z zakresem `max − min ≤ 1000` → `st.slider(min_value=min, max_value=max, value=default, step=1)`; `float` → `st.slider(min_value=min, max_value=max, value=default, step=0.001, format="%.3f")`; `int` o szerszym zakresie → `st.number_input(min_value=min, max_value=max, value=default, step=1)`; `str` z kluczem `choices` → `st.selectbox`. Zawsze `help=param["description"]`. Parametry `tunable=False` przyjmują `default` i są pokazane pod podpisem „Parametry stałe (wartości domyślne)” jako szare chipy `nazwa=wartość` z opisem w dymku. Do silnika trafia komplet `params`. |
| Przycisk akcji | Jeden przycisk główny na formularz: `type="primary"`, `width="stretch"`, bez ikony. Przyciski pomocnicze (okna Eksploratora, lista kaskad, nawigacja w nagłówku) mają `type="secondary"`. |
| Gotowość akcji (W17) | Każda wartość, której użyje akcja, jest widoczna w kontrolce jako wybrana; GUI nie dodaje niczego po cichu, a pozycje wybrane domyślnie można odznaczyć. Stała część potoku, której nie da się odznaczyć (wariant `none` w `Lab` i planerze `Analysis`), jest opisana podpisem przy liście ataków. Gdy brakuje wymaganego wyboru (algorytm, atak lub kaskada, obraz, folder, obraz oryginalny wtyczki nieślepej, folder zapisu, potwierdzenie), nad przyciskiem głównym stoi `st.info` „Nie wybrano: …” z nazwą kroku (`ui.action_ready`), a przycisk ma `disabled=True`: etap nie startuje, panel się nie zwija i nie pojawia się `st.error`. Pola tekstowe wewnątrz `st.form` (nazwa sesji) sprawdzane są po kliknięciu tym samym `st.info`. Dwa wpisy kolejki algorytmów tej samej wtyczki z identycznymi `params` (`core` scaliłby je po cichu w jedną gałąź) → `st.info` z numerami wpisów, np. „Wpisy #1, #2 (DCT) mają identyczne parametry…”; wartości kontrolek formularza docierają do skryptu dopiero z kliknięciem, więc przycisk pozostaje aktywny (nieaktywny zablokowałby wysłanie zmienionej wartości), a kliknięcie przy powtórzeniu nie uruchamia akcji i nie zwija panelu. Potwierdzenie akcji nieodwracalnej leży poza formularzem i obowiązuje dla jednego kliknięcia. |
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
* **Opis (kafelek neutralny, cała szerokość):** dwa–trzy zdania idei (powtarzalne porównanie algorytmów znakowania według jednego protokołu: osadzenie, atak, ekstrakcja, ocena); pod nimi rząd przycisków wyrównany do lewej, jak w `OverviewView.tsx`: „Zaplanuj badanie” (`st.switch_page` do `Analysis` z `query_params={"plan": "1"}` – otwarty planer), „Znakowanie” (`st.switch_page` do `Embedding`) i „Załaduj swój algorytm” (W22; okno Eksploratora z filtrem `*.py`, `engine.install_plugin` pod `st.spinner`, dymek ze wskazaniem szablonu `plugins/plugin_template.py` i `plugin.md` §7); pod przyciskami pasek założeń `st.columns(5)`: rozdzielczość (`image_mgr.COVER_SIZE`, pomost `RGB ↔ YCbCr`), profil A i profil B (`payload_mgr.PROFILES`: bity, wymiary logo), liczba ataków (`len(attack_mgr.attack_names())`), liczba wtyczek (`len(engine.discover_plugins())`, bazowe i użytkownika). Każda pozycja: etykieta `st.caption`, wartość czcionką o stałej szerokości, jednolinijkowy opis `st.caption`. Wartości wyłącznie ze stałych `core`.
* **Raport wczytania wtyczki (W22):** po „Załaduj swój algorytm” kafelek neutralny pod opisem, w stanie widoku do kliknięcia „Zamknij raport”: przyjęcie – `st.success` z nazwą `name`, plikiem i liczbą zaliczonych kontroli; odrzucenie – `st.error` z liczbą niezaliczonych kontroli i wskazaniem `plugin.md` §7, pod nim lista Markdown „grupa – kontrola: `szczegóły`”; ostrzeżenia `test_plugin.py` jako `st.warning`; `st.expander` z tabelą wszystkich kontroli i metryk informacyjnych.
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
  1. **Obraz nośny:** `st.selectbox` z `src/example.png` (domyślnie), obrazami i folderami z `workspace/datasets/` oraz obrazami z `workspace/uploads/`; przycisk „Wczytaj z dysku…” (okno Eksploratora, §6); podgląd nośnika.
  2. **Ładunek:** profil `A` / `B`, tryb `logo` (`st.selectbox` z `src/logo.png` – domyślnie – i plikami z `workspace/payloads/`, przycisk „Wczytaj logo…”, podgląd logo) albo `random` (ziarno `seed`).
  3. **Algorytmy:** kolejka algorytmów (§6) – wybór algorytmu, „Dodaj do kolejki”, lista wpisów `#n · <name>` z „Usuń”; ten sam algorytm można dodać kilka razy z innymi parametrami (W19).
  
  Kontrolki zmieniające układ (źródło, profil, tryb, logo, kolejka algorytmów, przyciski Eksploratora) leżą poza formularzem w wierszu kroków; wartości liczbowe leżą w `st.form` pod nim: ziarno `seed` (tryb `random`) w środkowej z 3 kolumn, pod nim siatka kafelków wpisów kolejki (§6). Przycisk główny „Uruchom osadzanie” wywołuje `engine.embed()` z paskiem postępu.
* **Porównanie gałęzi (po uruchomieniu, pod panelem):** kilka algorytmów to niezależne gałęzie tego samego nośnika (`02_ARCHITECTURE.md` §2). Jeden kafelek na gałąź z tytułem „Gałąź <name>” (np. „Gałąź DCT”) i wierszem 3 obrazów tej samej wielkości: nośnik `0_cover/` (wejście) | obraz ze znakiem `1_embedded/` (wynik wyróżniony) | mapa osadzenia (neutralny); pod wierszem chipy: wtyczka z `params`, `PSNR` [dB] i `SSIM` (podgląd §3). Przy wielu obrazach źródłowych obraz do porównania wybiera `st.selectbox`. Pod porównaniem `st.page_link` do `Attack` oraz „Pomiń ataki – przejdź do zakładki Extraction” (W18): `st.page_link` do `Extraction` z obrazem z listy „Obraz do porównania” w `query_params={"image": <nazwa>}`.

### 7.3. Attack (`attack.py`)
* **Źródło (§6):** „Bieżąca sesja” – pliki `1_embedded/` (domyślnie) albo „Plik własny”.
* **Kreator ataków (panel zwijany):** lista kaskad i edytor kroku ataku (§6); obraz do podglądu w edytorze wybiera `st.selectbox` (pliki `1_embedded/` z gałęzią wtyczki) albo jest nim plik własny. Bieżąca sesja: przycisk główny „Wykonaj ataki” wywołuje `engine.attack()` na wszystkich plikach `1_embedded/`. Plik własny: wczytanie przez okno Eksploratora, folder wyjściowy wskazany w oknie wyboru folderu, przycisk główny „Wykonaj i zapisz” wywołuje `engine.attack_file()` – bez PSNR, SSIM, `results.csv` i bez zmiany `workspace/current/` (W11).
* **Wyniki (pod panelem, cała szerokość):** plik źródłowy wybiera `st.selectbox`. Każdy atak i każda kaskada w osobnym kafelku neutralnym z opisem łańcucha nazwami ról (§4): Obraz ze znakiem (chip wtyczki z `params`) → Krok 1: atak (parametry czcionką o stałej szerokości) → Krok 2 … → Obraz po ataku; ścieżki `1_embedded/<plik>` i `2_attacked/<plik>` w „Szczegółach” kafelka, a pod opisem wiersz obrazów równej wielkości: obraz źródłowy (wejście) | obraz po każdym kroku z `attack_mgr.cascade_steps` (podgląd §3) | wynik z `2_attacked/` (wynik wyróżniony; ostatni krok jest mu równy) | mapa ataku `1_embedded/` → `2_attacked/` z paskiem skali. Każda mapa ma własną skalę, bo zakres zmian zależy od ataku. Dla pliku własnego te same kafelki ze ścieżką zapisanego wyniku zamiast `2_attacked/`. Pod wynikami `st.page_link` do `Extraction`.

### 7.4. Extraction (`extraction.py`)
* **Nagłówek:** przyciski „Analiza statystyczna” (`st.switch_page` do `Analysis` z `query_params={"session": "current"}`) i „Eksport PDF” (okno „Zapisz jako”, potem `report_mgr.export_pdf` bieżącej sesji); oba nieaktywne bez `results.csv`.
* **Źródło (§6):** „Bieżąca sesja” albo „Plik własny”.
* **Panel sterowania (zwijany):** bieżąca sesja – przycisk główny „Wyodrębnij i oceń” wywołuje `engine.extract()` (z `evaluate()`) z paskiem postępu. Plik własny (W11) – obraz ze znakiem wczytany przez okno Eksploratora, jawnie podana wtyczka z `params` i profil, dla wtyczki nieślepej (`is_blind=False`) także nośnik, opcjonalne logo wzorcowe, folder wyjściowy; przycisk główny „Odczytaj znak” wywołuje `engine.extract_file()` i pokazuje kafelek: obraz weryfikowany | znak odzyskany | znak wzorcowy (tylko z logo), BER i NCC tylko przy podanym logo; ścieżka zapisanego znaku pod kafelkiem. Bez `results.csv` i bez zmiany `workspace/current/`.
* **Wyniki sesji:** filtr kombinacji poza formularzem – `st.multiselect` wtyczek i ataków (domyślnie wszystkie) oraz `st.selectbox` obrazu przy sesji wieloobrazowej; parametr `image` z `st.query_params` (przejście z `Embedding`, W18) jednorazowo ustawia ten wybór i jest usuwany z adresu. Ekstrakcja bez etapu `attack` daje wyłącznie wariant `none`. Dla każdego wiersza `results.csv` po filtrze kafelek z jednym wierszem 3 obrazów tej samej wielkości: obraz weryfikowany (wejście; „Obraz ze znakiem” z `1_embedded/` dla `none`, inaczej „Obraz po ataku” z `2_attacked/`; nad wierszem chipy wtyczki z `params` i ataku z `attack_params`, ścieżki plików w „Szczegółach”) | znak odzyskany z `3_extracted/` (wynik wyróżniony – rola najmocniejsza) | znak wzorcowy (wzorzec; tryb `logo` – logo z manifestu po binaryzacji profilu, tryb `random` – bity wzorca z `payload_mgr` dla nazwy obrazu i ziarna jako obraz); pod wierszem chipy `BER`, `NCC`, `passed`. Pod kafelkami `st.expander("Tabela wyników (results.csv)")` z pełną tabelą.

### 7.5. Lab (`lab.py`)
* Układ bez zmian względem celu 7: wiersz wyboru i wiersz formularza w 4 kolumnach (obraz nośny | profil i ładunek | kolejka algorytmów | ataki i kaskady), w formularzu pod wierszem siatka kafelków wpisów kolejki (§6), przycisk główny „Uruchom analizę” wywołujący `engine.run()` ze `st.spinner`, siatka 5 kolumn na kombinację `wtyczka × atak` (Obraz oryginalny | Obraz ze znakiem | Mapa różnic: oryginał → ze znakiem, ze wspólną skalą | Obraz po ataku | Znak odzyskany – nazwy ról z §4, ścieżki `0_cover/` … `3_extracted/` w „Szczegółach” kombinacji) i tabela metryk.
* Obraz nośny: jak w Embedding (`src/example.png`, `workspace/datasets/`, `workspace/uploads/`, „Wczytaj z dysku…”); obraz własny jest nośnikiem nowej analizy.
* Kolumna ataków: lista kaskad z edytorem kroku ataku (§6, z zaznaczeniem obszaru dla `cropping`) oraz opcjonalna kontrolka zakresu jednego parametru ataku (§6), rozwijana przez silnik do listy ataków.
* Obrazy siatki mają tę samą wielkość (logo `np.repeat` do 512x512).

### 7.6. Analysis (`analysis.py`)
* **Nagłówek:** przycisk „Eksport PDF” (okno „Zapisz jako”, potem `report_mgr.export_pdf` wybranej sesji).
* **Źródło wyników:** `st.selectbox` slotów `current`, `previous` i sesji zapisanych (`storage_mgr.session_slots()`); domyślnie wartość `st.query_params["session"]`, w przeciwnym razie `current`. Wyniki wczytuje `storage_mgr.read_results`.
* **Planer badania:** `st.expander("Planer badania", expanded=<plan=1 w st.query_params albo brak wyników>)`. Szablon wybiera `st.segmented_control`:
  1. **Porównanie algorytmów** – folder, co najmniej dwa wpisy kolejki algorytmów (§6; także ta sama wtyczka z różnymi `params`), lista kaskad (domyślnie 8 ataków z parametrami domyślnymi);
  2. **Odporność w funkcji parametru ataku** – folder, kolejka algorytmów, jeden atak z kontrolką zakresu jednego parametru;
  3. **Kompromis parametr wtyczki – jakość** – folder, jeden wpis kolejki z kontrolką zakresu jednego parametru, opcjonalna lista kaskad.
  
  Folder z `workspace/datasets/` albo `workspace/uploads/` (przycisk „Wczytaj z dysku…” importuje kilka plików do `workspace/uploads/`); profil i ładunek (domyślnie `random`, `seed=42`). Przycisk główny „Uruchom badanie” wywołuje `engine.benchmark()` z paskiem postępu; po zakończeniu źródłem jest `current`.
* **Pasek KPI:** rząd 4 kart `st.metric` ze zliczeń wybranego `results.csv`: liczba wierszy, obrazów, wtyczek i wierszy `passed = tak`.
* **Kafelki scenariuszy:** §8.
* **Raport zbiorczy (na samym dole widoku, pod kafelkami scenariuszy – decyzja użytkownika 2026-11-20):** kafelek z tabelą `metrics.summarize_results()` (`średnia ± odchylenie` i `n`, reguła grupowania z `02_ARCHITECTURE.md` §3) oraz `st.expander("Surowe dane pomiarowe (results.csv)")`.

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
(średnia, odchylenie standardowe i `n` według reguły grupowania z `02_ARCHITECTURE.md` §3). Ta sama lista scenariuszy trafia
do raportu PDF. Każdy wykryty scenariusz to osobny kafelek neutralny: tytuł-zdanie, chipy (metryka, wtyczki, `n`), wykres
Plotly i zwinięty `st.expander` z tabelą scenariusza. Kolejność kafelków jak w tabeli.

| Scenariusz | Warunek wykrycia w `results.csv` | Przykładowy tytuł kafelka | Wykres |
|---|---|---|---|
| Jakość osadzenia | co najmniej jeden wiersz `attack = none` | „Niewidoczność wtyczek: PSNR i SSIM” | dwa wykresy słupkowe obok siebie: oś X wtyczka (z `params` przy kilku wariantach), oś Y średni `PSNR [dB]` i `SSIM`, słupki błędów = odchylenie |
| Odporność na atak | jeden kafelek na każdą nazwę ataku różną od `none` (kaskada = jedna nazwa z `+`) | „Wpływ algorytmu na odporność na jpeg” | słupkowy zgrupowany (`barmode="group"`): oś X wariant ataku (`attack_params`), serie = wtyczki (wszystkie na jednym wykresie), oś Y średni `BER` albo `NCC`, `error_y` = odchylenie |
| Przebieg parametru ataku | każda trójka wtyczka × atak pojedynczy × parametr, gdy parametr ma co najmniej 3 wartości przy stałych pozostałych parametrach ataku | „BER w funkcji jpeg.quality – dct” | liniowy z punktami: oś X wartość parametru, oś Y średni `BER` albo `NCC`, `error_y` = odchylenie; osobny kafelek dla każdej wtyczki |
| Przebieg parametru wtyczki | każda para wtyczka × parametr z `params` o co najmniej 3 wartościach | „PSNR i BER w funkcji dct.quant_scale” | dwa liniowe: `PSNR [dB]` (wiersze `none`) i `BER` (seria na każdy atak) w funkcji wartości parametru |
| Koszt czasowy | istnieją wyniki | „Koszt obliczeniowy wtyczek” | słupkowy: oś X wtyczka, średni `embed_time_s` i `extract_time_s` [s] |
| Macierz zaliczeń | co najmniej jeden atak poza `none` | „Zaliczenia: wtyczka × atak” | mapa ciepła: wiersze wtyczki, kolumny warianty ataku, wartość = udział `passed = tak` (0–1) z adnotacjami |

* Przełącznik metryki `BER` / `NCC` (`st.segmented_control` poza formularzem) jest wspólny dla kafelków odporności i przebiegu parametru ataku.
* Wszystkie wykresy renderowane przez `st.plotly_chart(fig, theme="streamlit")`; jedna stała paleta kolorów przypisana deterministycznie do nazw wtyczek we wszystkich wykresach (kolejność z rejestru wtyczek).
* **Linie progów:** zgodnie z `03_TOOLS_AND_ENV.md` §3.2 pozioma linia `fig.add_hline` (wartości ze stałych `core.metrics`), przerywana (`line_dash="dash"`), szara (`line_color="gray"`), bez wpisu w legendzie; dla BER dwie linie (po ataku i bez ataku); bez progów dla czasów.
* Tytuły osi zawierają nazwę metryki i jednostkę (`PSNR [dB]`, `BER`, `Czas [s]`); brak tytułu nad wykresem – opisuje go tytuł kafelka.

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
* `gui/theme.css` zawiera wyłącznie selektory `[class*="st-key-tile-<rola>-"]` dla 4 ról z §2 i nie zawiera `box-shadow`, `gradient`, `animation`, `transition`.
* W plikach `gui/` nie występują znaki emoji.
* Każde wywołanie z listy akcji §3 leży w gałęzi `if` przycisku akcji; kontrolki parametrów leżą wewnątrz `with st.form(...)`, z wyjątkiem edytora kroku ataku.
* Test interakcji `streamlit.testing.v1.AppTest` (jednorazowy skrypt w `agents/scratchpad/`, nie w repozytorium): w każdej zakładce zmiana wartości suwaka, pola parametru i kontrolki wyboru **bez** kliknięcia nie zmienia czasu modyfikacji ani liczby plików w `workspace/current/`, `workspace/previous/` i `workspace/saved/`, a kliknięcie przycisku akcji wykonuje akcję z ustawionymi wartościami (widocznymi w `manifest.json` / `results.csv` w kolumnie `params` lub `attack_params`). W `AppTest` wartość kontrolki formularza dociera do akcji tylko wtedy, gdy `set_value(...)` i `click()` poprzedzają ten sam `.run()`.
* Mapy różnic w `Embedding`, `Attack` i `Lab` pochodzą z `metrics.difference_map`; w `gui/` brak odejmowania macierzy obrazów i `np.abs`.
* Obrazy jednego wiersza (porównanie gałęzi, łańcuch kaskady, kafelek ekstrakcji, siatka Lab) mają tę samą wielkość wyświetlania; logo powiększone całkowitą krotnością (`np.repeat`) do 512x512 px bez interpolacji.
* Podpisy obrazów, tytuły kafelków i opisy łańcucha używają nazw ról ze słownika §4; w `gui/` żadne `st.image` nie ma parametru `caption` z nazwą pliku, każdy podpis obrazu ma `help` ze ścieżką pliku, a każdy kafelek z obrazami ma zwinięty `st.expander("Szczegóły")` ze ścieżkami i parametrami.
* Każda logiczna sekcja jest kafelkiem `st.container(border=True, key="tile-<rola>-…")`; wszystkie wywołania `st.plotly_chart` mają `theme="streamlit"`.
