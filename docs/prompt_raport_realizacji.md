# Prompt dla analityka: raport z realizacji aplikacji WATERapp (WMBench-ET)

## 1. Rola i zadanie

Jesteś analitykiem technicznym. Na podstawie repozytorium `WATERapp` przygotuj po polsku raport z realizacji aplikacji do benchmarku algorytmów cyfrowego znakowania wodnego obrazów (projekt inżynierski). Wynikiem jest jeden plik DOCX.

**Odbiorca:** promotor, który zna dziedzinę, ale nie zna kodu. Ma się dowiedzieć, co zrealizowano, w jaki sposób, z jakim skutkiem i na jakiej literaturze.

**Styl:** sprawozdanie studenta z wykonanego zadania, rzeczowo i zwięźle.
- Czas przeszły, forma bezosobowa („zaimplementowano”, „wytrenowano”, „zaobserwowano”).
- Raport obejmuje wszystkie elementy realizacji, ale każdy opisuje krótko. Szczegóły (wyprowadzenia wzorów, pseudokod, struktura klas) pokażą praca dyplomowa i prezentacja, więc ich nie przepisuj.
- Opis algorytmu lub ataku to 1–3 zdania albo wiersz tabeli. Wzory tylko przy metrykach.
- Bez sformułowań reklamowych i ocennych bez liczb. Każdy wniosek wynika z wyniku pomiaru.
- Bez żargonu procesu wytwórczego: nazw etapów i celów („cel 14”, „D4.4”), znaczników `[S1]`, `[J …]`, numerów sekcji plików `.md` i nazw folderów agenta. Nazwy wtyczek, ataków i metryk są dozwolone.
- Skróty rozwiń przy pierwszym użyciu.

**Objętość:** 10–14 stron A4 bez strony tytułowej, spisu treści i bibliografii.

## 2. Zasady rzetelności

1. Każda liczba i każde stwierdzenie ma pokrycie w pliku źródłowym. Jeśli źródła brak, pomiń informację. Nie zgaduj i nie uzupełniaj z wiedzy ogólnej.
2. Liczby z wyników sprawdź w `results.csv` lub `fpr_results.csv` danej sesji, nie tylko w dokumentacji. Przy rozbieżności obowiązuje CSV, a rozbieżność opisz w notatce końcowej (pkt 8).
3. Przy każdym wyniku podaj warunki: zbiór, liczbę obrazów, profil, rodzaj ładunku. Nie mieszaj w jednym wierszu wyników z różnych warunków. Przykład: BER HiDDeN bez ataku wynosi 0,037 lub 0,043 na `src/example.png` (różne logo) i 0,086 średnio na 100 obrazach BOWS2.
4. Wyniki negatywne i częściowo negatywne (własny trening HiDDeN, `dl_adv` wobec większości metod) opisz otwarcie jako wynik badania.
5. Nie podawaj jako zrealizowanych: scramblingu ładunku, odporności na synchronizację geometryczną, końcowej regresji GUI/CLI.
6. COCOA (znak widoczny) i DWT-Haar-SVD (odczyt z kluczy zależnych od ładunku, poza silnikiem) nie są porównywalne z pozostałymi metodami. Przedstaw je osobno z jednym zdaniem uzasadnienia.
7. Repozytorium jest tylko do odczytu. Nie zmieniaj kodu, dokumentacji, `requirements.txt` ani niczego w `workspace/`. GUI i polecenia, które zapisują sesję lub podmieniają `workspace/current/`, uruchamiaj wyłącznie w odizolowanej kopii repozytorium z własnym katalogiem roboczym. W repozytorium mogą równolegle trwać inne prace.

## 3. Źródła

| Temat | Plik |
|---|---|
| Cel, wymagania, protokół, decyzje, ograniczenia, wyniki | `docs/dokumentacja.md` (wymagania: §1.2; metryki i ataki: §3; poprawki: §5; ograniczenia: §6; wyniki: §8) |
| Zestawienie 10 algorytmów i tabela wyników | `docs/README.md`, szczegóły: `docs/01_*.md` – `docs/10_*.md` |
| Modyfikacje metod względem artykułów | `docs/Opracowanie_autorskiego_algorytmu.md` |
| HiDDeN: własny trening i wagi gotowe | `docs/d3_HiDDeN.md`, `docs/06_HiDDeN.md`, `training/train_hidden.py`, `plugins/deep_learning/hidden_plugin.py` |
| Atak `dl_adv`: sieć, trening, odpowiedniki ekstraktorów | `training/adversarial_env.py`, `training/surrogate_extractors.py`, `core/dl_attacks.py`, `logs/dev_journal.md` (wyszukaj `D4.1`–`D4.5`) |
| Atak `dl_regen` | `core/dl_attacks.py`, `logs/dev_journal.md` (wyszukaj `dl_regen`, `10.1`) |
| Funkcje użytkowe i polecenia | `README.md` |
| Trudności i rozwiązania | `logs/dev_journal.md` (przeszukuj po słowach kluczowych, nie czytaj całości), `docs/dokumentacja.md` §5 |
| Surowe wyniki | `workspace/saved/<sesja>/` (`manifest.json`, `results.csv`, `fpr_results.csv`, `signature_results.csv`) |
| Gotowe raporty PDF i ich strony jako PNG | `agents/scratchpad/raporty_19_1/`, `agents/scratchpad/raporty_19_1/png/` |
| Literatura (PDF) | `D:\Karol\Studia\cyber7\Steganografia\SteganoProjekt\Literatura` (tekst: `python agents/tool/pdf2txt.py <plik>`) |

Sesje wyników (100 obrazów BOWS2, parametry domyślne):
- `bows100_A_compare_all7_logo` – 7 algorytmów niewidocznych z HiDDeN i DCT-STDM, Profil A, 10 ataków (główne źródło);
- `bows100_B_compare_classic6_logo` – Profil B;
- `bows100_A_attack-sweep_robust4_logo`, `bows100_A_plugin-sweep_stdm-svd-dwtdct_logo` – przebiegi parametru ataku i siły osadzania;
- `bows100_A_fpr_all7_rand42`, `bows100_A_fpr_all7_sha3L64` – fałszywe alarmy i weryfikacja podpisu;
- `proj_b_bows100_A_compare_dwtdct-dwtsvd-nblind_logo` – źródło wyników nBLIND-DWT-SVD;
- `proj_a_bows100_A_compare_lit7_logo` – źródło wyników COCOA.

Sesję `TEST_wersja_bazowa` pomiń. Sesje `bows100_A_compare_all7_logo`, `proj_a_…_A_compare…` i `proj_b_…_A_compare…` mają ten sam profil, logo i listę ataków. Przed połączeniem ich w jednej tabeli sprawdź w manifestach, czy lista obrazów i parametry wspólnych wtyczek też są zgodne.

## 4. Struktura raportu

### Strona tytułowa
Tytuł, rodzaj dokumentu („Sprawozdanie z realizacji aplikacji”), autor: Karol Tomczyk, data. Uczelnię, kierunek, promotora i numer albumu zostaw jako pola `[uzupełnić]`. Dalej automatyczny spis treści.

### 1. Cel pracy
Najwyżej pół strony: jaki problem rozwiązuje aplikacja, co i według jakiego protokołu porównuje, co jest wynikiem badawczym.

### 2. Wymagania wobec aplikacji
Tabela o dwóch kolumnach: **Wymaganie | Zrealizowano**. Druga kolumna mówi konkretnie, czym wymaganie zrealizowano (1–2 zdania, bez samego „tak”). Wymagań niezrealizowanych nie umieszczaj. Pogrupuj wiersze:
- wymagania funkcjonalne: osadzanie, ataki, ekstrakcja i ocena; algorytmy wbudowane; wczytanie własnego algorytmu z pliku z automatyczną kontrolą; ataki sygnałowe, geometryczne, DL i kaskady; metryki niewidoczności, odporności i detekcji; weryfikacja podpisu tekstowego; zautomatyzowany potok na 100 obrazach ze statystyką; kompromis trwałość–niedostrzegalność; raporty i eksport;
- wymagania niefunkcjonalne i założenia benchmarku: wspólny format 512×512 i kanał Y, profile A/B, kalibracja do 40 ± 1 dB, ten sam zbiór, ładunek i ataki dla wszystkich metod, powtarzalność (ziarna, manifest, presety), równoważność GUI i CLI, działanie lokalne bez serwera i bazy danych, niezależność części klasycznej od PyTorch, testy automatyczne.

Punktem wyjścia jest 5 wymagań z `docs/dokumentacja.md` §1.2. Pod tabelą krótko uzasadnij literaturą zasady benchmarku, z odwołaniami do bibliografii.

### 3. Rozwiązanie techniczne w skrócie
Najwyżej strona: język i biblioteki z wersjami, jeden schemat blokowy przepływu (obraz → osadzenie → atak → ekstrakcja → metryki → raport), warstwy silnik / wtyczki / GUI / CLI oraz idea wtyczek „plug and play”.

### 4. Dane i protokół badawczy
Zbiory (BOWS2 100 obrazów i sposób ich wyboru, USC-SIPI, COCO do treningu), rozłączność danych treningowych i testowych, profile A (1024 bity) i B (4096 bitów), tryby ładunku (logo, losowy, podpis SHA3), kalibracja siły, progi oceny, statystyka (średnia, odchylenie, 95% CI).

### 5. Metryki
Tabela: metryka | co mierzy | wzór lub definicja | próg. Uwzględnij PSNR, SSIM, `attack_psnr`/`attack_ssim`, BER, NCC, FPR, weryfikację podpisu, pojemność (bpp) i czasy. W 2–3 zdaniach wyjaśnij zastosowanie wycentrowanego NCC, wyprowadzenie progu 0,70 i przedział Wilsona dla FPR.

### 6. Zaimplementowane algorytmy
Tabela: algorytm | domena | ekstrakcja (ślepa/nieślepa) | profile | źródło [n] | zasada działania w jednym zdaniu | istotne odstępstwo od artykułu. Kolejność: LSB, DCT-RDH, DWT, DWT-DCT, DWT-SVD, DCT-STDM, nBLIND-DWT-SVD. Osobno pod tabelą COCOA i DWT-Haar-SVD. HiDDeN opisz w rozdziale 8. Zaznacz, które metody są wbudowane, a które dołączono jako wtyczki, oraz krótko własny wkład w modyfikację metod.

### 7. Rodzaje ataków
Tabela: rodzina (sygnałowe / geometryczne / DL) | atak | parametr i wartość w badaniu | co symuluje. Dodaj kaskady i jedno zdanie o braku mechanizmu resynchronizacji. Ataki DL tylko wymień i odeślij do rozdziału 8.

### 8. Uczenie głębokie
Rozdzielone jawnie na dwa podrozdziały.

**8.1. Wykorzystanie gotowych, przetrenowanych modeli**
- HiDDeN z wagami Meta (Stable Signature): pochodzenie i licencja wag, dane i sposób ich treningu, dlaczego je wybrano; dopasowanie do 1024 bitów (64 kafle 64×64 po 48 bitów, 3 kopie, suma logitów), mapa JND na całym obrazie, bezpieczne wczytanie i kontrola SHA-256, kalibracja `strength`, brak Profilu B.
- `dl_regen`: kodek `bmshj2018-factorized` z wagami CompressAI, architektura przepisana w PyTorch, rola parametru `quality`.

**8.2. Modele wytrenowane samodzielnie**
Dla każdego modelu tabela: rodzaj sieci i liczba parametrów (jeśli jest w źródle), dane i podział, funkcja straty, optymalizator i hiperparametry, liczba epok, sprzęt i czas, kryterium wyboru wag, wynik.
- **HiDDeN-64:** koder, dekoder i dyskryminator CNN, warstwy szumu w treningu, 400 epok na COCO. Wynik negatywny, krzywa BER i PSNR w funkcji epoki jako tabela lub wykres (dane: `docs/d3_HiDDeN.md` §2.3), sprawdzone i odrzucone hipotezy.
- **Generator ataku `dl_adv`:** residual U-Net, ograniczenie L∞, strata z SSIM, BER, NCC i karą nasycenia, różniczkowalne odpowiedniki ekstraktorów (BPDA), losowe klucze, siatka konfiguracji i trening finalny, ocena względem szumu o równym PSNR.

**8.3. Spostrzeżenia**
Najwyżej 8 punktów, każdy z liczbą. M.in.: wpływ rozmiaru kafla i gęstości ładunku, gotowe wagi wobec własnych przy zbliżonym PSNR, niestabilność treningu (przepełnienie float16, nasycenie tanh, wahania walidacji) i sposób jej opanowania, skuteczność `dl_adv` głównie wobec DWT, granica analityczna dla DCT-STDM, słaby transfer na HiDDeN, uniwersalność `dl_regen`.

### 9. Funkcjonalności użytkowe
Krótko, co aplikacja umożliwia i jak to działa; bez opisu wyglądu i układu GUI. Tabela: funkcja | działanie | polecenie CLI. Zakres: osadzanie, atak i kaskady, ekstrakcja i ocena, plik własny, benchmark na folderze, zakresy parametrów, plan FPR, podpis tekstowy, presety, sesje, porównanie sesji, raport PDF i CSV, import i kontrola wtyczek. Najwyżej 2–3 przykładowe polecenia.

### 10. Przykładowe wyniki
W skrócie, 2–3 strony:
- tabela zbiorcza Profilu A (PSNR, SSIM, BER bez ataku, średni BER po atakach klasycznych z 95% CI, `dl_regen`, `dl_adv`); HiDDeN oznaczony jako raportowany osobno;
- macierz BER algorytm × atak oraz kompromis niewidoczność–odporność (wykresy);
- skrót: Profil B, FPR z górną granicą Wilsona, podpis, czasy;
- 4–6 rycin potwierdzających wyniki: porównanie obrazu przed i po oznakowaniu, obraz po ataku, odzyskane logo dla kilku metod, zrzut widoku wyników lub strony raportu PDF. Preferuj pliki z `workspace/saved/` i `agents/scratchpad/raporty_19_1/png/`; zrzuty GUI wykonuj tylko z odizolowanej kopii. Każda rycina potwierdza konkretne stwierdzenie z tekstu. Nie twórz ilustracji udających wyniki.
- 5–7 wniosków, każdy z liczbą.

### 11. Trudności i ich rozwiązania
Tabela: trudność | przyczyna | rozwiązanie | efekt liczbowy. 8–12 najważniejszych pozycji z różnych obszarów. Kandydaci do sprawdzenia w źródłach: utrata jakości i BER bez ataku przy scalaniu YCbCr (scalanie addytywne i korekta gamy), niecentrowane NCC, niespójność kolumny `passed`, zbyt surowy próg NCC, niepewność FPR przy 100 obrazach, niewykonalność wiernego DWT-SVD bez danych pomocniczych, obciążenie ekstraktorów DCT i DWT-DCT, rozbieżność CPU/GPU (TF32), wyczerpanie pamięci procesów (`WinError 1455`), NaN w treningu (float16 → bfloat16), nasycenie tanh, brak zbieżności HiDDeN-64, pojemność HiDDeN.

### 12. Ograniczenia i możliwy rozwój
Najwyżej pół strony: co ogranicza wnioski (m.in. powiększone obrazy BOWS2, kalibracja na jednym obrazie, jeden klucz i jedna realizacja ataków losowych, n = 100 dla FPR) i 3–4 kierunki rozwoju.

### 13. Podsumowanie
5–8 zdań: stopień realizacji celu i główne wnioski.

### Wykorzystane narzędzia
Krótko: języki, biblioteki, sprzęt oraz – jako pole do potwierdzenia przez autora – `[uzupełnić: zakres użycia narzędzi AI zgodnie z zasadami uczelni]`. Treści tego pola nie wymyślaj.

### Bibliografia
Według rozdziału 5.

## 5. Bibliografia

**Zakres:** wyłącznie pozycje zgromadzone i wykorzystane w projekcie. W grupach, z numeracją ciągłą przez wszystkie grupy:
1. Znaki wodne – podstawy, przeglądy i ogólne działanie.
2. Metody zaimplementowane w aplikacji.
3. Uczenie głębokie i ataki zaimplementowane w aplikacji.
4. Zasady realizacji benchmarków, metryki i statystyka.
5. Zbiory danych, oprogramowanie i wagi modeli (tylko faktycznie użyte).

Wewnątrz grupy alfabetycznie. W tekście odwołania `[n]`. Każda pozycja jest przywołana w tekście co najmniej raz, a każde odwołanie ma pozycję.

**Skąd zebrać pozycje:** folder literatury, pola „Źródło naukowe” w `docs/*.md`, `docs/d3_HiDDeN.md` §10, docstringi wtyczek i modułów DL, publikacje przywołane w `logs/dev_journal.md` i `agents/project_rules/`. Publikację wspomnianą tylko jako odrzucona alternatywa pomiń. Samych plików projektu (dziennik, specyfikacja) nie cytuj.

**Format** (kolejność: autorzy, rok, tytuł, źródło, dalej według rodzaju):

- Artykuł: `1. Tang, S., Shelden, D. R., Eastman, C. M., Pishdad-Bozorgi, P., Gao, X. (2019). A review of building information modeling (BIM) and the internet of things (IoT) devices integration: present status and future trends. Automation in Construction, t. 101, s. 127–139, DOI: 10.1016/j.autcon.2019.01.020.`
- Artykuł dostępny online: `2. van Roosmale, S., Hellinckx, P., Meysman, J., Verbeke, S., Audenaert, A. (2024). Building automation and control systems for office buildings: Technical insights for effective facility management – A literature review. Journal of Building Engineering, t. 97, art. 110943, ISSN 2352-7102, DOI: 10.1016/j.jobe.2024.110943, dostępny online: https://… [dostęp: D MMM RRRR].`
- Konferencja: `Autorzy (rok). Tytuł. W: nazwa materiałów konferencyjnych, miejsce (jeśli znane), s. …, DOI.`
- Preprint: `Autorzy (rok). Tytuł. arXiv:numer, dostępny online: … [dostęp: …].`
- Praca dyplomowa: `Autor (rok). Tytuł. Praca magisterska, uczelnia.`
- Oprogramowanie, wagi, zbiór danych: `Autor lub instytucja (rok). Nazwa, wersja. Dostępny online: … [dostęp: …].`

Dwa przykłady są tylko wzorem formatu; nie należą do bibliografii. W obu zastosuj tę samą kolejność z rokiem po autorach. Tytułów nie tłumacz. Miesiąc dostępu zapisz cyfrą rzymską (np. `30 XI 2026`). Podaj wyłącznie datę, w której adres faktycznie sprawdzono.

**Weryfikacja:** metadane ustal ze strony tytułowej PDF, a DOI i dane wydawnicze potwierdź w serwisie wydawcy, Crossref lub arXiv. Brakującego pola nie uzupełniaj domysłem: pomiń je i zgłoś w notatce końcowej.

**Uwagi do konkretnych plików:**
- `Koncepcja.pdf`, `Aplikacja raport analityczny.pdf` i `Benchmarking_image_watermarking_algorithms_LeapSpace.pdf` to raporty wygenerowane przez narzędzie LeapSpace, nie publikacje. Nie umieszczaj ich w bibliografii. Publikację z ich przypisów można włączyć tylko wtedy, gdy występuje też w projekcie i została zweryfikowana u źródła.
- `DCT/DCTpaper2.pdf` nie ma warstwy tekstowej (skan). Ustal dane z obrazu strony, a jeśli się nie da lub artykuł nie był wykorzystany – pomiń.
- WAVES: plik w literaturze to wersja z warsztatów ICLR 2024, a projekt przywołuje ICML 2024 (arXiv:2401.08573). Zweryfikuj i wybierz jedną wersję.
- Pozycja z pliku w folderze literatury, której nie da się powiązać z treścią raportu, może trafić tylko do grupy 1 i wymaga przywołania w tekście.

## 6. Forma dokumentu DOCX

- A4, marginesy 2,5 cm, czcionka 11–12 pt z szeryfami lub Calibri, interlinia 1,15, tekst wyjustowany, numery stron w stopce.
- Style nagłówków Worda (numerowane), automatyczny spis treści, natywne tabele z powtarzanym wierszem nagłówka, język dokumentu: polski.
- Podpisy „Tabela n.” nad tabelą i „Rysunek n.” pod rysunkiem, z odwołaniem w tekście i warunkami pomiaru (zbiór, n, profil).
- Przecinek dziesiętny; stałe zaokrąglenia: PSNR 2 miejsca, SSIM 4, BER i NCC 3, czasy w ms.
- Wykresy czytelne w druku czarno-białym, na białym tle, z podpisanymi osiami i jednostkami.
- Szerokie tabele na stronie poziomej lub podzielone, bez czcionki poniżej 9 pt.

Plik zapisz jako `agents/scratchpad/raport/Raport_realizacji_WATERapp.docx`. Biblioteki do generowania DOCX instaluj poza `.venv` projektu.

## 7. Kolejność pracy

1. Sprawdź dostępność źródeł i zbuduj wewnętrzną listę: stwierdzenie → plik źródłowy.
2. Zweryfikuj liczby z CSV i aktualny wynik testów: `pytest tests/` uruchom w odizolowanej kopii. Starych liczb testów z dziennika nie przepisuj.
3. Zbierz i zweryfikuj bibliografię.
4. Przygotuj ryciny.
5. Napisz treść i wygeneruj DOCX.
6. Wyrenderuj dokument do PDF lub obrazów i obejrzyj każdą stronę: tabele, ryciny, podpisy, spis treści, polskie znaki.

## 8. Kontrola przed oddaniem

- [ ] Wszystkie rozdziały z pkt 4 są obecne, a objętość mieści się w limicie.
- [ ] Tabela wymagań ma dwie kolumny i nie zawiera wymagań niezrealizowanych.
- [ ] Modele gotowe i wytrenowane samodzielnie są jednoznacznie rozdzielone.
- [ ] Każda liczba zgadza się ze źródłem i ma podane warunki.
- [ ] Odwołania `[n]` i bibliografia są zgodne w obie strony, a format jest jednolity.
- [ ] Nie ma żargonu procesu, ścieżek agenta, znaczników źródeł ani placeholderów innych niż `[uzupełnić …]`.

W odpowiedzi podaj ścieżkę do pliku i krótką notatkę (poza DOCX): pola do uzupełnienia, rozbieżności między źródłami, pozycje bibliografii z niepełnymi danymi, kroki pominięte wraz z powodem.
