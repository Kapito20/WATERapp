# Przewodnik stylu GUI (cel 7, zadania 7.1–7.2)

Plik uzupełnia użytkownik. Agent czyta go przed zadaniami 7.1 i 7.2 i traktuje każdy wpis jako wymaganie.
Wymagania funkcjonalne GUI nie są tu powtarzane, a jedynie wskazywane odwołaniem do pliku źródłowego.
Ten plik opisuje wyłącznie **wygląd i układ**.

**Zasady wypełniania:**
1. Każdy wpis jest regułą sprawdzalną: da się wskazać w kodzie lub na ekranie, czy jest spełniona.
   Źle: „nowoczesny, czysty wygląd”. Dobrze: „jeden kolor akcentu `#1F4E79`; przyciski drugorzędne bez wypełnienia”.
2. Miejsca do uzupełnienia oznaczono `[DO UZUPEŁNIENIA]`. Wpis pozostawiony z tym oznaczeniem agent rozstrzyga sam,
   wybierając wariant najprostszy, i zapisuje decyzję w `logs/dev_journal.md`.
3. Linie zaczynające się od `Przykład:` pokazują formę wpisu. Nie są wymaganiem, dopóki nie zostaną przepisane jako wpis.
4. Reguła sprzeczna z sekcją 1 jest nieważna. Sekcji 1 nie zmienia się w tym pliku.

---

## 1. Ograniczenia niezmienne (z dokumentacji projektu)

Poniższe ograniczenia wynikają z innych plików i mają pierwszeństwo przed opisem stylu:

| Ograniczenie | Źródło |
|---|---|
| Zakładki, pliki widoków i odpowiadające im funkcje silnika | `02_ARCHITECTURE.md` §4 |
| Zero logiki obliczeniowej w GUI; jedna akcja = jedno wywołanie `core.engine` lub `core.storage_mgr` | `CLAUDE.md` §1, `instrukcje.md` 7.1 |
| Biblioteki: wyłącznie `streamlit`, `pandas`, `plotly`; brak komponentów zewnętrznych spoza `requirements.txt` | `03_TOOLS_AND_ENV.md` §2, `CLAUDE.md` §1 |
| Stan aplikacji to pliki sesji, nie `st.session_state` jako źródło wyników | `02_ARCHITECTURE.md` §3 |
| Kolumny `results.csv` i raport zbiorczy (średnia ± odchylenie, `n`) | `02_ARCHITECTURE.md` §3 |
| Progi kolumny `passed` | `03_TOOLS_AND_ENV.md` §3.2 |
| Liczba miejsc po przecinku metryk (zgodna z CLI) | `cli/cli_app.py`, stała `METRIC_DECIMALS` |
| Nowe pliki (np. `gui/.streamlit/config.toml`, zrzuty wzorcowe) wymagają wpisu w drzewie | `05_PROJECT_STRUCTURE.md` |

---

## 2. Motyw (`gui/.streamlit/config.toml`)

Wartości trafiają do sekcji `[theme]` pliku `gui/.streamlit/config.toml`, który Streamlit wczytuje z katalogu skryptu
`gui/app.py`. Plik tworzy agent w zadaniu 7.1 (lub 7.2), gdy ta sekcja jest wypełniona albo GUI wymaga innych ustawień
Streamlit, i dopisuje go do `05_PROJECT_STRUCTURE.md`. Pusta sekcja = motyw domyślny Streamlit.

| Parametr | Znaczenie | Wartość |
|---|---|---|
| `base` | `light` albo `dark` | [DO UZUPEŁNIENIA] |
| `primaryColor` | kolor akcentu (przyciski główne, zaznaczenia) | [DO UZUPEŁNIENIA] |
| `backgroundColor` | tło obszaru głównego | [DO UZUPEŁNIENIA] |
| `secondaryBackgroundColor` | tło paska bocznego i pól formularzy | [DO UZUPEŁNIENIA] |
| `textColor` | kolor tekstu | [DO UZUPEŁNIENIA] |
| `font` | `sans serif`, `serif` albo `monospace` | [DO UZUPEŁNIENIA] |

Przykład: `base = light`, `primaryColor = #1F4E79`, `font = sans serif`; reszta domyślna.

---

## 3. Zakazy

Lista elementów, których GUI nie może zawierać. To najskuteczniejsza część pliku: usuwa nawyki typowe dla kodu
generowanego automatycznie.

[DO UZUPEŁNIENIA]

Przykład:
- Brak emoji w `st.title`, `st.header`, `st.subheader`, nazwach zakładek i etykietach przycisków.
- Brak `st.balloons()`, `st.snow()` i `st.toast()`.
- Brak wstrzykiwanego HTML i CSS (`unsafe_allow_html=True`).
- Brak tekstów powitalnych i opisów marketingowych („Witaj w…”, „Odkryj…”).
- Ramka `st.success` tylko po zakończeniu etapu, nie po każdej zmianie pola.

---

## 4. Język, typografia i nazewnictwo

Opisz język interfejsu, wielkość liter w nagłówkach i sposób nazywania kolumn tabel.

[DO UZUPEŁNIENIA]

Przykład:
- Interfejs po polsku; nazwy zakładek po angielsku, zgodnie z `02_ARCHITECTURE.md` §4.
- Nagłówki zdaniem („Wyniki ekstrakcji”), nie Wielkimi Literami.
- Nagłówki kolumn tabel = nazwy kolumn `results.csv` bez tłumaczenia, aby wynik GUI dało się porównać z CLI i plikiem.
- Jednostki w nagłówku kolumny, nie w komórce: `psnr [dB]`, `embed_time_s`.

---

## 5. Układ wspólny (`gui/app.py`)

Opisz nawigację, szerokość strony i zawartość paska bocznego.

[DO UZUPEŁNIENIA]

Przykład:
- `st.set_page_config(layout="wide")`, tytuł karty przeglądarki: `WATERapp`.
- Nawigacja w pasku bocznym w kolejności z `02_ARCHITECTURE.md` §4.
- Pod nawigacją stały blok stanu sesji: tryb, profil, wykonane etapy (z `manifest.json`), bez dodatkowych akcji.
- Formularz w kolumnie lewej (1/3 szerokości), wyniki w prawej (2/3).

---

## 6. Komponenty i prezentacja danych

Opisz, jak wyglądają powtarzalne elementy wszystkich widoków.

| Element | Opis stylu |
|---|---|
| Formularze (`st.form`, pola wyboru wtyczek i ataków) | [DO UZUPEŁNIENIA] |
| Przycisk uruchamiający etap | [DO UZUPEŁNIENIA] |
| Obrazy (nośnik, ze znakiem, po ataku, logo odzyskane) | [DO UZUPEŁNIENIA] |
| Tabela wyników (`st.dataframe`) | [DO UZUPEŁNIENIA] |
| Wyróżnienie kolumny `passed` | [DO UZUPEŁNIENIA] |
| Pasek postępu (`on_progress`) | [DO UZUPEŁNIENIA] |
| Błędy kombinacji (`StageReport.errors`) i błędy danych wejściowych | [DO UZUPEŁNIENIA] |
| Stan pusty (brak sesji, brak wyników) | [DO UZUPEŁNIENIA] |

Przykład:
- Obrazy w jednym rzędzie `st.columns`, stała szerokość 256 px, podpis = nazwa pliku z sesji.
- `passed` jako `tak`/`nie` jak w CLI; wiersze `nie` bez koloru tła, wyróżnione tylko tekstem.
- Błędy kombinacji w jednym `st.expander` pod tabelą, z liczbą błędów w tytule.
- Stan pusty: jedno zdanie `st.caption` z nazwą zakładki, w której należy zacząć.

---

## 7. Widoki

Wymagane elementy każdego widoku określa `instrukcje.md` (7.1, 7.2) i `02_ARCHITECTURE.md` §4. Tu opisz tylko
ich rozmieszczenie i, jeśli jest, przypisany zrzut wzorcowy z sekcji 9.

### 7.1. Home (`home.py`)
[DO UZUPEŁNIENIA]

### 7.2. Embedding (`embedding.py`)
[DO UZUPEŁNIENIA]

### 7.3. Attacks (`attacks.py`)
[DO UZUPEŁNIENIA]

### 7.4. Extraction (`extraction.py`)
[DO UZUPEŁNIENIA]

### 7.5. Lab (`lab.py`)
[DO UZUPEŁNIENIA]

### 7.6. Dashboard (`dashboard.py`)
[DO UZUPEŁNIENIA]

Przykład (Lab): u góry formularz w dwóch kolumnach (wtyczki | ataki), pod nim siatka obrazów: wiersz = wtyczka,
kolumny = nośnik, ze znakiem, po ataku, logo odzyskane; pod siatką pełna tabela wyników. Układ wg zrzutu `gui_lab.png`.

---

## 8. Wykresy (Plotly, zakładka Dashboard)

Opisz rodzaje wykresów, osie, kolory serii i szablon.

[DO UZUPEŁNIENIA]

Przykład:
- Szablon `plotly_white`; jedna paleta kolorów dla wtyczek, ta sama we wszystkich wykresach.
- Wykres słupkowy: oś X = atak, oś Y = średni BER, grupy = wtyczka, słupki błędów = odchylenie standardowe.
- Linia pozioma progu z `03_TOOLS_AND_ENV.md` §3.2 jako przerywana, szara, bez etykiety w legendzie.
- Tytuł osi z jednostką; bez tytułu wykresu, jeśli nagłówek sekcji go powtarza.

---

## 9. Wzorce graficzne

Zrzuty ekranu lub nazwy aplikacji wzorcowych. Każdy wzorzec ma opis, co z niego przejąć i czego nie przejmować.
Lokalizację plików zrzutów należy dopisać do `05_PROJECT_STRUCTURE.md` przed ich dodaniem.

| Plik lub źródło | Dotyczy | Przejąć | Nie przejmować |
|---|---|---|---|
| [DO UZUPEŁNIENIA] | | | |

Przykład: `gui_lab.png` (zrzut MLflow, porównanie przebiegów) | Lab | obrazy w siatce, tabela pod spodem |
kolory i ikony MLflow.

Wzorzec negatywny (opcjonalnie): zrzut lub opis wyglądu, którego należy unikać, z podaniem powodu.

[DO UZUPEŁNIENIA]

---

## 10. Kryteria akceptacji

Lista kontrolna sprawdzana po zadaniach 7.1 i 7.2. Kryteria stałe wynikają z `instrukcje.md`, kryteria stylu dopisuje
użytkownik.

**Stałe:**
- `python -m streamlit run gui/app.py` uruchamia się bez błędów.
- Potok wykonany w zakładkach Embedding, Attacks i Extraction daje te same metryki co CLI (bez kolumn czasu).
- Widoki nie zawierają obliczeń na obrazach ani metrykach (tylko wywołania `core.engine`, `core.storage_mgr`
  i formatowanie).

**Stylu:**

[DO UZUPEŁNIENIA]

Przykład: `grep -rn "unsafe_allow_html\|st.balloons" gui/` nie zwraca wyników; każdy widok mieści formularz bez
przewijania przy oknie 1920×1080.
