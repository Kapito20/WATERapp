# Specyfikacja Techniczna WATERapp: Mapa Dokumentacji i Dodatki

Plik zawiera wyłącznie treści, które nie występują w innych dokumentach: mapę źródeł (§1), specyfikację dodatków opcjonalnych (§2) oraz regułę kontekstowości modyfikacji (§3).

## 1. Mapa Źródeł (Single Source of Truth)
| Element specyfikacji | Jedyne źródło |
|---|---|
| Twarde ograniczenia, styl kodu, dziennik | `CLAUDE.md` §1, §3, §4 |
| Cele wymierne i nadrzędna lista zadań z promptami | `instrukcje.md` |
| Szczegółowe etapy poprawek poaudytowych i rozszerzeń (cele 9, 11, 13, 14, 16, 17, 19, 20) | `audyt_poprawki.md` (`agents/prompts/`) |
| Etapy celów GUI (7, 8, 10, 12, 15, 18), wymagania W1–W24 | `poprawki_gui.md` |
| Cel projektu, protokół badawczy, reguła 512x512, pomost YCbCr, profile i tryby ładunku, etapy, lista ataków klasycznych i DL z zakresami parametrów (w tym `cropping` z obszarem), sprawiedliwość porównania, zbiór testowy, zakres i ograniczenia | `01_PROJECT_ASSUMPTIONS.md` |
| Warstwy, etapy silnika, gałęzie wtyczek, składnia zakresu `start..stop..step`, funkcje na pliku własnym, plan analizy FPR, sesja robocza (sloty `current`, `previous`, `saved`, katalog `uploads`), `manifest.json`, `results.csv`, `fpr_results.csv`, raport zbiorczy i PDF, równoważność GUI i CLI | `02_ARCHITECTURE.md` |
| Stos technologiczny (w tym `tkinter` i `matplotlib`), inicjalizacja `.venv`, definicje metryk (PSNR, SSIM, BER, NCC, FPR), progi robocze | `03_TOOLS_AND_ENV.md` |
| Wygląd i układ GUI: motyw i konfiguracja Streamlit, zakazy, komponenty, widoki 7 zakładek, plany analizy zakładki Lab i scenariusze zakładki Analiza, kryteria akceptacji | `gui.md` (`agents/prompts/`) |
| Wersje zależności | `requirements.txt` w korzeniu repozytorium |
| Drzewo katalogów | `05_PROJECT_STRUCTURE.md` |
| Kontrakt wtyczek: sygnatury, dynamiczna pojemność, `PLUGIN_CONFIG`, `params`, `reference_image`, reguły numeryczne, rodziny algorytmów, antywzorce, wtyczka użytkownika | `plugin.md` |
| Typy i kształty danych `embed()` / `extract()`, szablon pliku wtyczki | `projekt.md` |
| Dodatki D1–D4 (D1 zlecony 2026-11-28, D3 zrealizowany, D4 włączony w cel 14) | ten plik, §2 |

---

## 2. Dodatki Opcjonalne i Rozszerzenia DL

Dodatek D1 (podpis tekstowy SHA3) został zlecony przez użytkownika 2026-11-28 (`instrukcje.md`, `audyt_poprawki.md` §17). Dodatek D2 pozostaje poza zakresem bazowym i jest realizowany wyłącznie na wyraźne polecenie użytkownika. Dodatek D3 (HiDDeN) został zrealizowany, a D4 (atak adwersarialny) został włączony do planu projektu w ramach celu 14 (`instrukcje.md`, `audyt_poprawki.md` §14). Żaden dodatek nie łamie kontraktu wtyczek ani wstecznej zgodności 18-kolumnowego `results.csv`.

### D1. Ładunek tekstowy: podpis SHA3 z redundancją i głosowaniem większościowym (tryb `signature`)
Zlecenie użytkownika 2026-11-28 zastępuje wcześniejszy wariant D1 (Profil C: logo szare `64 x 64` px, 8 bitów na piksel, oraz tekst UTF-8 rzutowany wprost do bitów). Tekstu nie osadza się wprost: obraz podpisuje się niewidocznie skrótem SHA3 tekstu, powtórzonym na całym nośniku profilu A lub B, a po ekstrakcji kopie głosują większościowo. Podpis to trzeci tryb ładunku obok `logo` i `random` (`01_PROJECT_ASSUMPTIONS.md` §3.2), a nie osobny profil: profil nadal określa długość nośnika `N`. Etapy realizacji: `audyt_poprawki.md` §17 (projekt po przeglądzie literatury, uzasadnienia i odrzucone warianty: `logs/dev_journal.md`, 2026-11-28).

```text
tekst --strip, NFC--> UTF-8 --SHA3-256--> 256 bitów --pierwsze L bitów--> s        (L ∈ {32, 64, 128, 256})
s --powtórzenie r = N/L razy (kopia k na pozycjach k·L … k·L+L−1)--> c      (N = 1024 / 4096: profil A / B)
c --plugin.embed()--> obraz ze znakiem --atak--> plugin.extract() --> c' --głosowanie kopii--> s'
weryfikacja: HD(s, s') ≤ τ_L  (P_fa ≤ α = 0,1%)      odczyt dokładny (wiadomość zachowana): HD(s, s') = 0
```

* **Dlaczego skrót, a nie tekst wprost (zagadnienie ładunku tekstowego):**
  * Stała długość `L` niezależnie od długości tekstu. UTF-8 polskiego tekstu to 8–16 bitów na znak, więc 1024 bity profilu A mieszczą bez żadnej redundancji najwyżej 128 znaków ASCII.
  * Bity skrótu są pseudolosowe i zrównoważone. Nośnik ma ok. 50% jedynek, a odległość Hamminga od odczytu z obrazu bez znaku ma rozkład `Bin(L, 1/2)`, czyli założenie testu dwumianowego (Fernandez i in. 2023, §3.1, równ. 1–2). Tekst ASCII ma stały najstarszy bit każdego bajtu, a niezrównoważony ładunek zaburza tę referencję (por. ostrzeżenie dla trybu `logo` w planie FPR).
  * Pojedynczy błąd bitu psuje znak tekstu albo całą sekwencję UTF-8, a weryfikacja skrótu toleruje `τ_L` błędów przy kontrolowanym FPR.
  * Koszt: skrót jest jednokierunkowy. Z obrazu nie odczytuje się tekstu, tylko potwierdza tekst deklarowany (weryfikacja zamiast odczytu).
  * Normalizacja Unicode NFC (UAX #15) przed kodowaniem UTF-8: ten sam tekst wpisany ze złożonymi albo rozłożonymi znakami diakrytycznymi daje ten sam podpis.
* **Podpis:** `s` – pierwsze `L` bitów (kolejność MSB-first) skrótu SHA3-256 (FIPS 202) tekstu po NFC. Skrót obcina się do skrajnych lewych bitów (NIST SP 800-107 Rev. 1 §5.1).
  * `L ∈ {32, 64, 128, 256}`, domyślnie `64`. Tekst jest niepusty (nie same białe znaki) i ma najwyżej `1024` znaki.
  * Białe znaki na początku i końcu tekstu są obcinane przed NFC (`payload_mgr.clean_signature_text`, decyzja użytkownika 2026-11-29): `" abc "` i `"abc"` dają ten sam podpis w GUI, CLI i presetach, a `manifest.json` przechowuje tekst po obcięciu. Białe znaki wewnątrz tekstu pozostają częścią podpisu.
  * Podpis jest jawny (bez klucza): identyfikuje deklarację, ale jej nie uwierzytelnia, bo każdy, kto zna tekst, może go wytworzyć. To podpis w sensie literatury znakowania: binarny identyfikator osadzony odpornie (Darbon i in. 2001; Fernandez i in. 2023).
  * Podpis nie wiąże treści obrazu (to nie jest znak kruchy uwierzytelniający treść). Wariant z kluczem (HMAC-SHA3-256, RFC 2104) jest poza zakresem; pole `hash` w `manifest.json` (`"sha3-256"`) zostawia miejsce na rozszerzenie.
* **Redundancja (kod powtórzeniowy):** `r = N / L` kopii (`L` dzieli `N`). Kopie tego samego bitu leżą `L` pozycji od siebie, czyli przy rastrowym przyporządkowaniu bitów do jednostek nośnych wtyczki w różnych obszarach obrazu (ochrona przed lokalnym zniszczeniem, np. `cropping`).
  * Nośnik jest zwykłym ładunkiem profilu, więc **wtyczki pozostają bez zmian** (kontrakt `embed()`/`extract()`, `supported_profiles` A/B).
  * `results.csv` (18 kolumn) też bez zmian: `ber` i `ncc` mierzą kanał, czyli nośnik przed głosowaniem; `passed` dotyczy kanału.
  * `3_extracted/` przechowuje bity nośnika w dotychczasowym formacie PNG, bez podglądu w GUI.
* **Głosowanie większościowe (dekodowanie twarde):** bit `s'_i` to wartość większości pełnych kopii mieszczących się w `capacity_bits` (`r_eff = min(r, capacity_bits // L) ≥ 1`). Remis (parzyste `r_eff`) rozstrzyga kopia pierwsza, a liczba remisów `ties` jest raportowana.
  * Prawdopodobieństwo błędu bitu po głosowaniu przy BER kanału `p` (Darbon i in. 2001, tab. 1, uzupełnione o człon remisu): `P_rep(p, r) = Σ_{i > r/2} C(r, i)·p^i·(1 − p)^(r − i) + ½·C(r, r/2)·p^(r/2)·(1 − p)^(r/2)·[r parzyste]`.
  * Dla parzystego `r` zachodzi `P_rep(p, r) = P_rep(p, r − 1)`: w kanale z błędami niezależnymi dodatkowa kopia nie zmniejsza błędu, zwiększa tylko rozproszenie przestrzenne.
  * Prawdopodobieństwo odczytu całego podpisu bez błędu: `(1 − P_rep)^L` (tamże, `P_sig`).
  * Kod powtórzeniowy wybrano, bo chroni monotonicznie aż do `p = 0,5`. Kody BCH zawodzą dla kanałów gorszych niż `p ≈ 0,1`, powyżej `p ≈ 0,15–0,20` powtórzenie jest od nich skuteczniejsze, a dla `p ≥ 0,25` jest „ostatnią deską ratunku” (Darbon i in. 2001, rys. 3–4 i wnioski). Konkatenacja BCH + powtórzenia (przewaga w przedziale `0,15 < p < 0,30`) pozostaje rozszerzeniem poza zakresem.
* **Weryfikacja i odczyt dokładny:** `HD = Σ [s_i ≠ s'_i]`.
  * Podpis jest potwierdzony, gdy `HD ≤ τ_L`, gdzie `τ_L` to największe `e` spełniające `P(Bin(L, 1/2) ≤ e) ≤ α`, a `α = metrics.FPR_TARGET = 0,1%`. To ten sam próg dwumianowy co w planie FPR (`03_TOOLS_AND_ENV.md` §3.1); postać zamknięta `FPR(τ) = I_{1/2}(τ+1, k−τ)` – Fernandez i in. 2023, równ. 2.
  * `τ_L` = 6 / 19 / 46 / 102 bity dla `L` = 32 / 64 / 128 / 256 (`P_fa` = 2,7·10⁻⁴ / 7,8·10⁻⁴ / 9,3·10⁻⁴ / 6,9·10⁻⁴).
  * Odczyt dokładny (wiadomość zachowana): `HD = 0`. Weryfikacja odpowiada na pytanie „czy obraz podpisano tym tekstem”, odczyt dokładny – „czy podpis przetrwał bez błędu”; to drugie jest celem głosowania.
  * Samo wykrycie obecności znaku na pełnym nośniku, bez głosowania, to istniejące `TPR@FPR` planu FPR. Jest to test statystycznie mocniejszy, bo twarda decyzja głosowania traci informację. Głosowanie służy więc odtworzeniu wiadomości, a nie samemu wykryciu.
  * Przy tolerancji `τ_L` losowo dobrane bity przechodzą weryfikację z prawdopodobieństwem `P_fa ≤ α` niezależnie od `L`. Dokładna zgodność (`τ = 0`) ogranicza to do `2^−L`. Skrót 32-bitowy daje odporność na kolizje tylko `2^16` (identyfikator w małym rejestrze, nie zabezpieczenie).
* **Kompromis długość podpisu – liczba kopii przy stałej pojemności** (teoria dla kanału z błędami niezależnymi; ataki geometryczne i `cropping` dają błędy skorelowane przestrzennie, więc odchylenie wyników od `P_rep` jest wnioskiem analizy):

  | Profil (`N`) | `L` | `r` | `τ_L` | P(odczyt dokładny) przy BER kanału 0,05 / 0,10 / 0,20 / 0,30 |
  |---|---|---|---|---|
  | A (1024) | 32 | 32 | 6 | 1,000 / 1,000 / 0,997 / 0,736 |
  | A (1024) | 64 | 16 | 19 | 1,000 / 0,998 / 0,762 / 0,037 |
  | A (1024) | 128 | 8 | 46 | 0,976 / 0,705 / 0,013 / 0,000 |
  | A (1024) | 256 | 4 | 102 | 0,155 / 0,001 / 0,000 / 0,000 |
  | B (4096) | 256 | 16 | 102 | 1,000 / 0,991 / 0,337 / 0,000 |

  Domyślne `L = 64` w profilu A daje odczyt dokładny przy BER kanału ≤ 0,1 i odporność na kolizje `2^32`. Pełny skrót SHA3-256 (`L = 256`) w profilu A wystarcza do weryfikacji, ale rzadko przetrwa bez błędu; do tego potrzebuje pojemności profilu B.
* **Profil analizy podpisu (bez podglądu obrazów znaku):** sesja w trybie `signature` nie pokazuje znaku jako obrazu w żadnym widoku ani w raporcie PDF, bo nośnik powtórzonego skrótu nie jest obrazem. Obrazy nośny, ze znakiem i po ataku oraz mapa osadzenia pozostają. W miejsce znaku odzyskanego i wzorcowego występuje **panel podpisu**: skrót oczekiwany i odczytany szesnastkowo (różniące się cyfry wyróżnione), `HD/L`, `τ_L`, werdykt „podpis potwierdzony”, „odczyt dokładny”, BER kanału przed głosowaniem i liczba remisów. Szczegóły widoków trafiają do `gui.md` w etapie `17.4`.
  * `Osadzanie` i kolumna 2 `Lab`: trzeci tryb ładunku „Podpis tekstowy (SHA3)” z polem tekstu, wyborem `L` i podglądem tekstowym (skrót, `r`, `τ_L`, `P_fa`) zamiast podglądu logo. Tryb jest dostępny we wszystkich planach `Lab`; w planie FPR oznacza fałszywą weryfikację na obrazach nieznakowanych.
  * `Ekstrakcja`: panel podpisu w wynikach sesji oraz weryfikacja pliku własnego (tekst deklarowany i `L`). `Lab`: piąta kolumna siatki kombinacji „Podpis odczytany” zamiast „Znak odzyskany”.
  * `Analiza`: widok „Weryfikacja podpisu” (domyślny dla sesji podpisu; kafelek „Znaki odzyskane” nie występuje) z kafelkami:
    1. macierz algorytm × atak udziału podpisów potwierdzonych i odczytów dokładnych z 95% CI Wilsona;
    2. zysk z głosowania: BER podpisu po głosowaniu względem BER kanału – punkty empiryczne, krzywa `P_rep(p, r)` i przekątna „bez głosowania”;
    3. rozkład `HD` dla obrazów podpisanych i (z planem FPR) nieznakowanych z referencją `Bin(L, 1/2)` i progiem `τ_L`;
    4. weryfikacja w funkcji parametru ataku (przy przebiegu parametru);
    5. fałszywa weryfikacja na obrazach nieznakowanych względem `P_fa(τ_L)`.
    
    Pasek KPI pokazuje „Podpisy potwierdzone” zamiast `passed`.
  * Raport PDF: te same kafelki; na stronie obrazów etapów panel podpisu zamiast znaku odzyskanego.
* **Zapis:**
  * `manifest.json`: `payload = {"mode": "signature", "text": …, "hash": "sha3-256", "signature_bits": L, "digest": "<L/4 cyfr szesnastkowych>", "seed": null, "logo": null}`. Kolumna `payload` ma postać `signature:sha3-256:L=<L>:<8 pierwszych cyfr szesnastkowych>`.
  * Nowy plik sesji `signature_results.csv` ma jeden wiersz na każdy wiersz `results.csv` oraz – z planu FPR – na każdą parę obraz nieznakowany × wtyczka. Kolumny: `image, plugin, params, profile, payload, attack, attack_params, marked, capacity_bits, signature_bits, copies, ties, raw_ber, signature_ber, hamming, tau_bits, verified, exact`. Cykl życia jak `fpr_results.csv` (`02_ARCHITECTURE.md` §3).
* **CLI:**
  * `--payload signature --text "<tekst>" [--signature-bits 64]` w `embed`, `run`, `benchmark` i `fpr`;
  * `extract --file <obraz> --plugin <wtyczka> --profile A --text "<tekst>" [--signature-bits 64]` – weryfikacja pliku własnego;
  * `report` – podsumowanie weryfikacji.
* **Zmiany:** `core/payload_mgr.py`, `core/metrics.py`, `core/engine.py`, `core/storage_mgr.py`, `core/report_mgr.py`, `cli/cli_app.py`, widoki `gui/`, testy w `tests/` oraz `test.py` (usunięcie pomocniczego profilu C). Bez zmian we wtyczkach i w 18 kolumnach `results.csv`; bez nowych zależności (`hashlib`, `unicodedata` z biblioteki standardowej).
* **Status (2026-11-29):** zrealizowany w silniku, CLI, raporcie PDF i GUI (`audyt_poprawki.md` §17: `17.1`–`17.5`); widoki GUI (`17.4`, po zadaniu `15.10`) opisuje `gui.md` §6–§8, a presety analizy przyjmują tryb `signature` (`text`, `signature_bits`). Sesje przebiegu kontrolnego `d1_A_L32_compare`, `d1_A_L64_compare`, `d1_A_L256_compare`, `d1_B_L256_compare` i `d1_A_L64_fpr` (zbiór `classic`, 5 obrazów, 8 ataków klasycznych) usunięto w `19.1` jako sesje sprzed `19.0a`; liczby i tabele: `logs/dev_journal.md`, 2026-11-29. Fałszywą weryfikację na 100 obrazach BOWS2 zawiera sesja `bows100_A_fpr_all7_sha3L64` (`19.1`).
* **Wnioski z przebiegu kontrolnego (`17.5`):**
  * Kompromis `L ↔ r` z tabeli powyżej potwierdzony co do kierunku: po atakach udział odczytów dokładnych maleje z `L` (A: 0,475 / 0,416 / 0,247 dla `L` = 32 / 64 / 256), a profil B przy `L = 256` przywraca go do poziomu `L = 64` w profilu A (0,411). Udział podpisów potwierdzonych rośnie z `L` (0,591 / 0,625 / 0,675), bo względny próg `τ_L / L` rośnie (0,19 / 0,30 / 0,40). Domyślne `L = 64` pozostaje bez zmian.
  * Korekta tabeli: wartości `P(odczyt dokładny)` są górnym oszacowaniem. Błędy kanału nie są niezależne – kopie bitu leżą `L` pozycji od siebie, czyli przy rastrowym przyporządkowaniu bitów do bloków w tej samej kolumnie siatki, a błąd zależy od lokalnej treści obrazu. Przy `r = 16` empiryczny BER podpisu przekracza `P_rep` 1,1–1,8 razy dla ataków sygnałowych i do 2,4 razy dla `cropping`; przy `r = 4` zgodność jest dobra (1,00–1,08). HiDDeN bez ataku (BER kanału 0,13–0,16) nie daje odczytu dokładnego mimo `P_rep ≈ 0,005`, bo jego błędy powtarzają się na tych samych pozycjach. Przeplot kopii (scrambling, Dodatek D2) jest naturalnym rozszerzeniem, poza zakresem.
  * Fałszywa weryfikacja: 0 z 40 obrazów nieznakowanych (95% CI Wilsona [0; 0,088]) przy `P_fa(τ_64) = 7,8·10⁻⁴`. Rozrzut `HD` jest większy niż w `Bin(64, 1/2)` (odchylenie 5,8 wobec 4,0), bo ekstraktory DCT-RDH i DWT-DCT zwracają na obrazach bez znaku niemal stały wektor, więc `HD` ≈ waga Hamminga podpisu (24 przy `τ = 19`). Gwarancja `P_fa ≤ α` dotyczy losowości skrótu (różnych tekstów), a nie obrazów przy ustalonym tekście; tekst o wadze podpisu bliskiej `τ_L` lub `L − τ_L` zwiększa ryzyko dla ekstraktorów o stałym wyjściu.
  * Niewidoczność z ładunkiem `signature` jest taka sama jak z `random` przy tych samych `params` (różnice ≤ 0,05 dB poza DCT-RDH ≤ 1,4 dB i DWT-SVD ≤ 0,7 dB); progi kalibracji 40 ± 1 dB i SSIM ≥ 0,95 spełniają w sesjach porównania DCT-STDM, DWT i HiDDeN, a pozostałe wtyczki mają te same odchylenia co w sesji `classic_A_compare` z ładunkiem `random` (parametry presetu, nie ładunek; sesja usunięta w `19.1`).
* **Źródła** (artykuły w katalogu `Literatura/`):
  * J. Darbon, B. Sankur, H. Maître, „Error Correcting Code Performance for Watermark Protection”, Proc. SPIE 4314 (Security and Watermarking of Multimedia Contents III), s. 663–672, 2001 – tab. 1, rys. 3–5, wnioski (`Literatura/Error_correcting_code_performance_for_watermark_protection.pdf`).
  * P. Fernandez, G. Couairon, H. Jégou, M. Douze, T. Furon, „The Stable Signature: Rooting Watermarks in Latent Diffusion Models”, ICCV 2023, arXiv:2303.15435 – §3.1 (równ. 1–2), §3.2 (równ. 3), założenie i.i.d. Bernoulli(0,5) pod H0 (`Literatura/The_Stable_Signature_Rooting_Watermarks_in_Latent_Diffusion_Models.pdf`; ta sama grupa co wagi `hidden_replicate.pth` z D3).
  * NIST FIPS 202 (2015), SHA-3 Standard; NIST SP 800-107 Rev. 1 (2012), §5.1 – obcięty skrót; Unicode Standard Annex #15 – formy normalizacji (NFC); E. B. Wilson, „Probable Inference, the Law of Succession, and Statistical Inference”, JASA 22 (1927) – przedział udziału.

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
`core/` i `plugins/` służą jako wyrocznia w pętli trenującej sieć generującą atak adwersarialny, a wyuczony model jest integrowany jako atak `dl_adv` w `core/attack_mgr.py` (`01_PROJECT_ASSUMPTIONS.md` §4.3). W czasie ataku generator nie zna wtyczki ani klucza: jeden przebieg w przód dla wszystkich metod, bez odpytywania ekstraktora (atak zamortyzowany – Poursaeed i in. 2018, GAP; sieć atakująca blokowe znaki wielobitowe ze stratą ataku i treści – Nam i in. 2021, WAN).

Projekt rekomendowany po przeglądzie literatury (2026-11-26; uzasadnienie i źródła: `logs/dev_journal.md`); ścieżkę i hiperparametry zatwierdza użytkownik w `14.3`:

```text
Y_w (luminancja obrazu ze znakiem), eps -> Generator G (residual U-Net) -> delta_Y = eps * tanh(G)
Y_a = round_STE(clip(Y_w + delta_Y, 0, 255))
        |                                   |
        v                                   v
  SSIM(I_w, I_a)                z_k = D_k(Y_a [, Y_cover]): marginesy decyzji
  (jak core.metrics.ssim)       różniczkowalnych odpowiedników ekstraktorów k
        |                                   |
        v                                   v
  Loss = lambda_1*(1 - SSIM) + lambda_2*mean_k (0.5 - BER~_k)**2 + lambda_3*mean_k abs(NCC~_k)
```

* **Odpowiedniki ekstraktorów `D_k` (dekoder zastępczy z konstrukcji):** transformaty `extract()` wtyczki odtworzone w PyTorch (falki z `mode="periodization"`, DCT 8x8, wartości osobliwe bloków 4x4, rzut STDM), a twarda decyzja zastąpiona marginesem: parzystość węzła kraty QIM → `cos(π·(r_2 − r_1)/Δ)` (Kundur) lub `cos(2π·S/Δ)` (Lai i Tsai), dwie kraty z ditherem → `cos(2π·(ỹ + d_0)/Δ)` (STDM), znak różnicy → wartość różnicy (Singh); materiał klucza pochodzi z funkcji wtyczki. Wymagana zgodność twardych bitów z `plugin.extract()` ≥ 99% (BPDA – Athalye i in. 2018; atak adaptacyjny – Tramèr i in. 2020). Rezerwa: dekoder uczony na parach obraz–bity z prawdziwej wtyczki (Lukas i in. 2024).
* **Skład wyroczni:** w pętli gradientowej DWT, DWT-DCT, DWT-SVD i DCT-STDM; LSB i DCT (Chang) tylko w ewaluacji (kruche), `HiDDeN` tylko jako cel transferu (raportowany osobno).
* **Miary różniczkowalne:** `BER~_k = mean_i σ(−s_i·z_i / T)` – oczekiwany BER przy miękkiej decyzji (`s_i = 2w_i − 1`, temperatura `T`); `NCC~_k` – korelacja Pearsona ładunku `w` z marginesami `z` (bez nasycenia sigmoidy). Cel to BER = 0,5 i NCC = 0 (odczyt losowy), nie BER = 1: odczyt odwrócony zdradza obecność znaku (detektor dwustronny – Jiang i in. 2023). Twarde BER i NCC liczy wyłącznie ewaluacja prawdziwymi wtyczkami i `core.metrics`.
* **Budżet perturbacji:** ε w poziomach jasności (skala 0–255), ε_train ∈ {2, 4, 6, 8} (siatka WAVES 2/255–8/255) podawane generatorowi jako stały kanał wejściowy; ograniczenie $L_\infty$ wymusza `tanh`, a nie strata (ε = 4 gwarantuje PSNR ≥ 36,1 dB). Jednakowe δ_Y dodane do R, G i B zmienia wyłącznie Y (Cb i Cr bez zmian, obraz szary pozostaje szary).
* **Klucze i dane:** losowe ładunki profilu A i losowe `seed` wtyczek różne od 42 (ewaluacja z 42 = atak bez znajomości klucza, zasada Kerckhoffsa); zbiór treningowy i walidacyjny rozłączny ze zbiorem `19.1` (`01_PROJECT_ASSUMPTIONS.md` §4.5).
* **Ocena:** przewaga adwersarialna ΔBER względem `gaussian_noise` o równym `attack_psnr` (z 95% CI po obrazach) oraz transfer na wtyczki spoza wyroczni; brak przewagi to dopuszczalny, opisany wynik negatywny.

Etapy realizacji (`audyt_poprawki.md` §14):
1. **Decyzje (`14.3`):** zatwierdzenie ścieżki (rekomendowane odpowiedniki analityczne; rezerwowo dekodery uczone; odrzucone: transfer z dekodera `HiDDeN`, optymalizacja bezgradientowa wymagająca wtyczki w czasie ataku, PGD optymalizowane per obraz), składu wyroczni, kluczy, architektury, straty i podziału danych – przed kodowaniem.
2. **Odpowiedniki ekstraktorów (`14.4`):** `training/surrogate_extractors.py` z testem zgodności bitów.
3. **Środowisko treningowe (`14.5`):** `training/adversarial_env.py` – osadzanie prawdziwymi wtyczkami w RAM jednego procesu (procesy robocze `DataLoader`), bez zapisu do `workspace/`; ewaluacja `plugin.extract()` i `core.metrics`; zapis stanu i wznawianie, opcjonalnie `torch.amp`; klasa generatora w `core/dl_attacks.py`.
4. **Trening i kalibracja (`14.6`):** dobór $\lambda_1, \lambda_2, \lambda_3$ i ε_train, ocena przewagi i transferu, zapis finalnych wag z metadanymi i sumą SHA-256.
5. **Integracja z silnikiem (`14.7`):** rejestracja ataku `dl_adv` w `core/attack_mgr.py` (leniwy import `torch`, jednorazowe ładowanie wag `weights_only=True`, inferencja na GPU, jeśli dostępne (inaczej na CPU) w `torch.no_grad()`, parametr `epsilon` w `PARAM_RANGES` i `PARAM_INFO`, walidacja metadanych, czytelny błąd przy braku wag). Pozostałe moduły `core/` nie wymagają logiki treningowej.
---

## 3. Kontekstowość Modyfikacji
Podczas refaktoryzacji lub naprawy błędów zwracaj wyłącznie zmodyfikowane moduły lub funkcje, unikając nadpisywania ustalonej architektury. Pozostałe reguły dla agentów: `CLAUDE.md` §1, §3 i §5.
