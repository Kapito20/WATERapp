# Struktura Katalogów Projektu WATERapp

Jedyne źródło drzewa katalogów projektu. Pozostałe dokumenty odwołują się do tego pliku.
Dane robocze w `workspace/` i `logs/` są wykluczone z repozytorium Git.
Pliki spoza tego drzewa nie powstają bez zmiany tego dokumentu i zgody użytkownika.

```text
WATERapp/
├── .gitignore
├── .gitattributes
├── LICENSE
├── .pre-commit-config.yaml      # Hooki czystości kodu
├── requirements.txt             # Jedyne źródło zależności (Python 3.12)
├── CLAUDE.md                    # Konstytucja projektu dla agenta
├── test.py                      # Narzędzie deweloperskie: kontrakt pojedynczej wtyczki (nie jest źródłem wyników)
├── test_plugin.py               # Pełna weryfikacja nowej wtyczki: skan statyczny, rejestr, test.py, potok silnika; bramka wczytania (plugin.md §7)
├── README.md                    # Opis projektu i instrukcja uruchomienia
├── deployment.py                # Budowa wydań w katalogu nadrzędnym: WMBench (wersja czysta) i WATERapp_SDK (zadanie 16.1)
│
├── deploy/                      # README wydań, kopiowane przez deployment.py jako README.md
│   ├── README_WMBench.md
│   ├── README_WMBench_docs.md   # Spis opisów algorytmów wydania WMBench (kopiowany jako docs/README.md)
│   └── README_SDK.md
│
├── src/                         # Domyślne pliki testowe dla test.py
│   ├── example.png              # Domyślny obraz nośny (kalibracja siły wtyczek)
│   ├── logo.png                 # Domyślne logo znaku wodnego
│   ├── lena_color.png           # Tylko testy deweloperskie (01_PROJECT_ASSUMPTIONS.md §4.5)
│   └── lena_gray.png            # Tylko testy deweloperskie
│
├── example/                     # Samodzielne demonstracje algorytmów i opis projektu do przeglądu literatury
│
├── agents/
│   ├── project_rules/           # Dokumentacja: 01, 02, 03, 05, projekt.md, plugin.md, aplikacja.md
│   ├── prompts/
│   │   ├── instrukcje.md        # Cele wymierne i nadrzędna lista zadań z promptami (cele 1–20)
│   │   ├── audyt_poprawki.md    # Szczegółowe etapy realizacji poprawek poaudytowych (cele 9, 11, 13, 14, 16, 17, 19, 20)
│   │   ├── poprawki_gui.md      # Etapy celów GUI 7, 8, 10, 12, 15, 18 (GUI, wizualizacje, PDF, presety)
│   │   └── gui.md               # Przewodnik stylu GUI (7 zakładek, komponenty, scenariusze analizy)
│   ├── tool/                    # Narzędzia agenta ograniczające zużycie tokenów (CLAUDE.md §2)
│   │   ├── doc_section.py       # Wybrane sekcje dokumentu zamiast całego pliku
│   │   ├── check_plugins.py     # test.py dla wszystkich wtyczek, jeden wiersz na przebieg
│   │   ├── check_docs.py        # Odsyłacze §, usunięte pojęcia, pliki spoza drzewa
│   │   └── pdf2txt.py           # PDF artykułu -> oczyszczony tekst w agents/scratchpad/
│   └── scratchpad/              # Pliki robocze agenta (ignorowane przez Git)
│
├── core/                        # SILNIK
│   ├── engine.py                # Etapy embed/attack/extract/evaluate, run(), benchmark(), evaluate_fpr(), wykrywanie i zarządzanie wtyczkami
│   ├── image_mgr.py             # Wczytanie, reguła 512x512 (kadr / powiększenie), pomost RGB <-> YCbCr, zapis PNG
│   ├── payload_mgr.py           # Ładunek: logo <-> bity, bity losowe z ziarnem, podpis SHA3 z kodem powtórzeniowym i głosowaniem (profile A i B)
│   ├── attack_mgr.py            # 8 ataków klasycznych, 2 ataki DL (cel 14 / D4) i kaskada
│   ├── dl_attacks.py            # Ataki DL: kodek bmshj2018-factorized (dl_regen), generator dl_adv (D4); torch, import leniwy z attack_mgr
│   ├── metrics.py               # PSNR, SSIM, BER, NCC, FPR (cel 9), progi robocze, raport zbiorczy
│   ├── report_mgr.py            # Scenariusze analizy wyników (gui.md §8) i raport PDF sesji
│   ├── storage_mgr.py           # Sloty sesji current/, previous/, saved/; presety presets/; import do uploads/; manifest.json, results.csv, fpr_results.csv, signature_results.csv, app_errors.jsonl
│   └── checkpoints/             # Wagi ataków DL: bmshj2018-factorized-prior-<q>-<hash>.pth.tar (CompressAI, pobierane, poza git; SHA-256 w dl_attacks.py), dl_adv_generator.pt (14.6, wagi własne z metadanymi, w git; SHA-256 w dl_attacks.py)
│
├── plugins/                     # WTYCZKI
│   ├── base_plugin.py           # Kontrakt abstrakcyjny embed() / extract()
│   ├── plugin_template.py       # Szablon wtyczki (projekt.md §4), działający przykład; nie jest wykrywany
│   ├── classic/
│   │   ├── lsb_plugin.py        # Punkt odniesienia (kruchy)
│   │   ├── dct_plugin.py
│   │   ├── dwt_plugin.py
│   │   ├── dwt_dct_plugin.py
│   │   └── dwt_svd_plugin.py
│   └── deep_learning/           # DODATEK D3
│       ├── hidden_plugin.py
│       └── checkpoints/         # Wagi modeli: hidden_replicate.pth (Meta, pobierany, poza git), hidden64.pt
│
├── training/                    # DODATKI D3 i D4 (poza plugins/, dozwolone I/O)
│   ├── train_hidden.py          # D3: minimalny trening HiDDeN-64 (wagi własne hidden64.pt)
│   ├── surrogate_extractors.py  # D4: różniczkowalne odpowiedniki ekstraktorów wtyczek wyroczni (marginesy decyzji, BPDA)
│   └── adversarial_env.py       # D4: trening generatora dl_adv (osadzanie wtyczkami w RAM, walidacja plugin.extract(), checkpoint, --resume, ocena checkpointu --evaluate)
│
├── cli/
│   └── cli_app.py               # Komendy: plugins, embed, attack, extract, run, benchmark, fpr, report, import, logo, session, preset
│
├── gui/
│   ├── app.py                   # Nawigacja 7 zakładek, znacznik sesji, okno Pomoc
│   ├── theme.css                # Role kafelków (selektory st-key-tile-*, gui.md §2)
│   ├── .streamlit/
│   │   └── config.toml          # Motyw ciemny i konfiguracja lokalna (gui.md §2); Streamlit wczytuje go z katalogu skryptu gui/app.py
│   └── views/
│       ├── __init__.py          # Wspólne komponenty widoków (kafelki, okna Eksploratora, kontrolki, tabele, podglądy)
│       ├── home.py              # Zakładka Menu: idea i założenia protokołu, wtyczki, metryki i opis testu FPR
│       ├── embedding.py         # Zakładka Osadzanie: etap embed
│       ├── attack.py            # Zakładka Atak: etap attack i ataki na pliku własnym
│       ├── extraction.py        # Zakładka Ekstrakcja: etap extract + metryki
│       ├── lab.py               # Zakładka Lab: planer analiz (analiza pojedyncza, badanie statystyczne, FPR) i presety workspace/presets/
│       ├── analysis.py          # Zakładka Analiza: podgląd wyników sesji, raport zbiorczy i wykresy
│       └── session.py           # Zakładka Sesja: sloty sesji (stan, zapis, przywracanie, eksport, usuwanie, czyszczenie) oraz zapis i usuwanie presetów
│
├── workspace/                   # STAN APLIKACJI (opis: 02_ARCHITECTURE.md §3)
│   ├── datasets/                # Zbiory obrazów nośnych: classic/, <nazwa>/
│   ├── payloads/                # Pliki logo użytkownika (także wczytane z dysku, bez zmiany rozmiaru)
│   ├── uploads/                 # Obrazy wczytane z dysku po sprowadzeniu do 512x512 (PNG); foldery jako uploads/<nazwa>/
│   ├── plugins/                 # Wtyczki użytkownika <klucz>_plugin.py przyjęte po test_plugin.py
│   ├── current/                 # Bieżąca sesja: manifest.json, 0_cover/, 1_embedded/, 2_attacked/, 3_extracted/, results.csv (opcjonalnie fpr_results.csv, signature_results.csv)
│   ├── previous/                # Jedna poprzednia sesja (przeniesiona automatycznie przy nowej analizie)
│   ├── saved/                   # Zapisane sesje: saved/<nazwa>/
│   ├── presets/                 # Presety analizy (pliki <nazwa>.json, śledzone startowe presety badawcze)
│   └── logs/
│       └── app_errors.jsonl     # Błędy silnika i wtyczek (jeden obiekt JSON na linię)
│
├── logs/
│   └── dev_journal.md           # Dziennik: [Data] [Moduł] Zadanie | Problem lub decyzja | Rozwiązanie lub uzasadnienie
│
├── docs/                        # Dokumentacja: opisy zastosowanych algorytmów (teoria, pseudokod, decyzje, ocena), Dodatek D3 (d3_HiDDeN.md) i dokumentacja końcowa (dokumentacja.md, zadanie 19.3)
│
└── tests/                       # Pytest
    ├── test_core.py             # image_mgr, payload_mgr, attack_mgr, test integracyjny silnika, wtyczki użytkownika
    ├── test_metrics.py          # PSNR, SSIM, BER, NCC
    ├── test_report.py           # Scenariusze, tabele scenariuszy, raport PDF
    └── test_adversarial.py      # D4: odpowiedniki ekstraktorów (zgodność, transformaty, gradient), środowisko treningu (SSIM, budżet ε, rozłączność danych, przebieg dymny); pomijany bez torch
```
