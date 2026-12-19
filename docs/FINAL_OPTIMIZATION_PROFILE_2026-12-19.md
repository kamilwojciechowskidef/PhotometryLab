# Profil wydajności i plan wdrożenia PhotometryLab — 19.12.2026

## Zakres i stan danych

Profil wykonano na `perf/final-optimization`, checkout `bbef0349c4cca61c87d362d9224f0be2920b3c3a`; commit integracyjny miał identyczne drzewo. PostgreSQL w benchmarkach działał w wymuszonym trybie read-only. Nie zmieniano danych badawczych, modeli ani indeksów.

Kopia PostgreSQL i jej odtworzenie do odizolowanego środowiska testowego zakończyły się kodem 0; TOC `pg_restore --list` również przeszedł. Pełne identyfikatory, sumy, rozmiary i czasy przechowuje prywatny manifest lokalny, nie repozytorium. Liczności wszystkich tabel, schemat, statusy jakości i digest cech zgodziły się. Cała zawartość tabeli zasobów ZIP porównano po wszystkich kolumnach bez różnic. Dodatkowe porównanie wiersz po wierszu pozostałych tabel przerwano zgodnie z poleceniem; nie jest deklarowane jako zakończone.

Wcześniejsza różnica 300 assetów względem backupu z 13.12 wynika z dwóch późniejszych, poprawnych ponownych importów z 18.12; rekordy nie zostały usunięte ani poprawione. Bieżące ustawienie magazynu wskazuje niepełny katalog. Pełny magazyn źródeł był wcześniej zweryfikowany; nie powtarzano inwentaryzacji ani odtwarzania i nie zmieniano konfiguracji.

## Próba migracji 008

Read-only preflight potwierdził czysty stan migracji 001–007 i brak blokad. Po wyraźnym poleceniu wykonano migrację 008 wyłącznie w nowym, odizolowanym środowisku testowym: backfill 66,84 s, po migracji `mismatches = 0`. Pełne listy producentów, kolejność i filtry pusty, `%`, `_`, `\` oraz spacje były identyczne przed i po. Migracja pozostała zastosowana tylko w środowisku testowym; baza docelowa nie została zmieniona. Rollback SQL jest transakcyjny i objęty testami, ale nie wykonywano rollbacku.

## Benchmark wyszukiwania

Wspólny runner: Python 3.12.16, NumPy 2.5.5, psycopg 3.3.9, SQLite 3.54.1, PostgreSQL 19.0, Windows 11 build 26300. Fourier użył tych samych 20 zapytań, puli 2 000, rotacji i top-50 co zapisany etap 4. LSH użył tych samych 5 zapytań i limitu 10 000. P95 LSH przy pięciu zapytaniach równa się maksimum. Czas StageProfiler zawiera narzut instrumentacji; poniższe czasy operacji pochodzą z przebiegu bez profilera.

| Operacja | Zimny / pierwszy | Ciepła mediana | Mediana pełnej operacji | P95 pełnej operacji | Maksimum | Szczyt RSS |
|---|---:|---:|---:|---:|---:|---:|
| Fourier, 20 zapytań | 6,85 s | 5,29 s | 5,41 s | 6,85 s | 7,54 s | 635,7 MB |
| LSH, 5 zapytań | 6,88 s | 4,64 s | 5,10 s | 10,56 s | 10,56 s | 904,4 MB |
| AppTest — zimny start | 3,68 s | — | — | — | — | 261,3 MB |
| AppTest — ciepły rerun bez danych | — | 0,11 s | — | 0,115 s | 0,115 s | — |
| AppTest — katalog otwarty | 1,38 s | 0,95 s | — | 0,99 s | 0,99 s | — |
| AppTest — ranking/diagnostyka/wykresy dla dwóch fotometrii | 3,18 s | 2,02 s | — | 2,31 s | 2,31 s | — |
| AppTest — ML, reprezentanci i wykresy | 3,41 s | 3,02 s | — | 3,10 s | 3,10 s | — |

AppTest mierzy uruchomienia skryptu Streamlit, nie przeglądarkę ani transfer sieciowy. Playwright, Selenium i lokalna przeglądarka nie były dostępne. Zimne/rozgrzane w tym pomiarze oznacza kolejność uruchomienia w jednym procesie; nie wymuszano opróżniania cache systemu plików.

W porównaniu z etapem 4 pełny p95 spadł z 9,54 do 6,85 s dla Fourier i z 14,38 do 10,56 s dla LSH. Dla wszystkich 20+5 zapytań pule kandydatów, ich kolejność, SHA puli, digest cech oraz wszystkie pola top-50 (`file_id`, nazwa, RMSE, cosinus, obrót) są identyczne. Maksymalna różnica metryk wynosi 0. Cele Fourier <3 s i LSH <5 s nadal nie są osiągnięte.

## Profile kosztów

StageProfiler jest diagnostyczny, ma narzut i nie powinien służyć jako czas wydania. Największe koszty exclusive w Fourier (mediana / p95 na profilu, dla 20 zapytań):

1. Zapytanie PostgreSQL dla 2 000 kandydatów: 1,734 / 2,437 s.
2. Skan kompletu ID katalogu SQLite: 0,627 / 0,640 s.
3. Odczyt map chunków indeksu: 0,619 / 0,638 s.
4. Pobranie zbuforowanych wierszy PostgreSQL: 0,609 / 0,804 s.
5. `compare_many`: 0,459 / 0,488 s.

Ponowna integralność artefaktów kosztowała dodatkowo 0,422 / 0,490 s. Profil naliczył tysiące wywołań sprawdzania digestu, dziesiątki tysięcy walidacji cech i interpolacji. Fourier wykonywał średnio 1 zapytanie PostgreSQL i 80 odczytów SQLite na wejście.

Dla LSH największe exclusive koszty to odczyt fotometrii PostgreSQL (mediana 1,596 s, p95 5,357 s dla 10 odczytów w 5 kwerendach), `compare_many` (1,406 / 2,026 s), pobranie kandydatów SQL (0,701 / 1,412 s), fetch PostgreSQL (0,632 / 3,059 s) i interpolacja (0,596 / 1,509 s). Deserializacja wynosiła 0,455 / 1,338 s. Pula faktyczna liczyła 3 947–8 135 rekordów; wykonywano 2 zapytania PostgreSQL i 0 SQLite na wyszukiwanie.

### Ranking i predykcje

Na 1 200 kształtach, 36 obrotach i 7 próbach A/B `np.clip` zajęło medianowo 0,476 s, wariant skalarny 0,271 s (43% szybciej); SHA wyników są identyczne. Ponowne użycie ważonej referencji skróciło medianę z 0,679 do 0,623 s (8,3%), bitowo identycznie. Współdzielenie norm kandydata między obrotami zmieniało normę w 6 629/43 200 przypadkach i cosinus w 6 614; odrzucono je.

Weryfikacja rzeczywistych predykcji ośmiu zapisanych reprezentantów potwierdziła etykiety klastrów. Anomaly score nie był bitowo identyczny ze scoringiem `float32`; maksymalna różnica `1,1773e-8` mieści się w zaokrągleniu `float32`. Modele pozostały zamrożone, nie trenowano ich.

Syntetyczna selekcja Fourier dla 441 413 ID miała medianę ciepłą 2,032 s, p95 2,066 s, RSS 195,7 MB i identyczny digest puli. Dane embeddingów i ID są już ładowane przez `numpy.load(..., mmap_mode='r')`; problemem pozostaje koszt pełnej weryfikacji i skanowania chunków, a nie brak mmap.

## Pięć największych wąskich gardeł i kolejność prac

1. **Odczyt/transfer kandydatów PostgreSQL.** Zprofilować plan z BUFFERS i rozmiar JSONB. Najpierw pilot cache macierzy po kryptograficznym digestcie aktualnej fotometrii; nie zastępować macierzy danymi `feature_sets` bez dowodu bitowej zgodności.
2. **Deserializacja i interpolacja.** Dodać ograniczony LRU per sesja dla zdeserializowanej i interpolowanej macierzy, kluczowany tożsamością bazy, ID, digestem danych i parametrami siatki. Sprawdzać token stanu przed/po odczycie; brak/awaria tokenu ma wyłączyć reuse. A/B musi zachować wartości i wszystkie remisy.
3. **Walidacja artefaktów oraz skan SQLite.** Najpierw ograniczyć ponowne mapowanie i skanowanie w obrębie tego samego, niezmiennego snapshotu indeksu. Nie zastępować SHA-256 samym mtime/ChangeTime. Rozważać walidację jednorazową tylko dla rzeczywiście tylko-do-odczytu, niemutowalnych mountów oraz przy zachowaniu kontroli używanych chunków.
4. **Dokładny ranking LSH/Fourier.** Zachować skalarny `clip` i wspólne ważenie referencji, które mają zmierzoną korzyść i identyczne wyjścia. Nie wdrażać wektoryzacji redukcji ani współdzielenia norm zmieniających metryki.
5. **Reruny Streamlit i wykresy.** AppTest pokazuje 1,8–3,1 s ciepłego rerunu po załadowaniu danych/ML mimo cache wyników. Profilować koszt budowy DataFrame i serializacji Plotly osobno; cache’ować gotowe ramki i figury według wejścia, a `st.fragment` pilotować wyłącznie na niezależnych sekcjach. Zachować lazy loading ML i aktualne UI.

### Gotowe macierze i mmap

Mmap jest już używany dla indeksu Fourier. Gotowe, dokładne macierze fotometryczne mogłyby ograniczyć JSON parse i interpolację, ale wymagają klucza z digestem pełnych bieżących danych (nie tylko SHA oryginalnego IES ani digestu cechy LSH). Macierz `float64` 36×19 dla pełnego katalogu zajęłaby około 8 GB bez indeksu ID i metadanych; reprezentacja `float32` mogłaby zmienić RMSE/cosinus i nie jest dopuszczona bez dowodu. Rekomendowany jest mały pilot dla powtarzających się kandydatów: atomowo budowany plik `.npy` z mmap, read-only, manifestem i digestami. Nie przebudowywać teraz pełnego indeksu.

## Docelowe udostępnienie promotorowi

Proponowana architektura pozostawia PostgreSQL na lokalnym hoście. Kontener zawiera wyłącznie Streamlit, używa lokalnego adresu hosta i dedykowanej roli PostgreSQL tylko do odczytu. Zamrożony indeks Fourier, modele, scoring i magazyn źródeł są bind mountami tylko do odczytu; sekrety i dane nie trafiają do obrazu ani Git. Import, reprocessing i inne mutacje powinny być ukryte/wyłączone dla tej roli.

Compose: nie-rootowy kontener aplikacji z read-only rootfs, `tmpfs` na cache tymczasowy, `cap_drop: ALL`, `no-new-privileges`; wewnętrzny port Streamlit nie jest publicznie wystawiony. Oddzielny `cloudflared` kieruje tunnel do usługi aplikacji. Cloudflare Access ogranicza hostname do wskazanego promotora i wymaga uwierzytelnienia; token tunelu przechowuje się poza repozytorium. PostgreSQL pozostaje dostępny tylko lokalnie / z sieci Docker hosta, bez publicznego portu. Przed demonstracją trzeba zweryfikować łączność kontenera z hostem, politykę Access, brak uprawnień zapisu, rozdzielenie `session_state` i brak współdzielenia danych użytkowników w globalnym cache. Nie wykonano deploymentu.

## Regresja i ograniczenia

Po integracji `perf/exact-search-audit` uruchomiono pełną regresję: **427 passed, 8 skipped**. Osiem pominiętych testów wymaga zewnętrznej testowej konfiguracji PostgreSQL. Migrację 008 wykonano osobno na nowej bazie restore, nie na bazie docelowej. AppTest zakończył się bez wyjątków. Wyniki szczegółowe pozostają w lokalnych, ignorowanych plikach benchmarkowych.

## Głęboka optymalizacja — etap A (UI)

Ranking, diagnostyka i ML działają teraz jako niezależne `st.fragment`; zmiana kontrolki w tych sekcjach nie uruchamia całej strony. Prezentacyjne tabele i eksport CSV mają ograniczony cache w stanie sesji, kluczowany digestami wejść/modelu, a więc nie jest współdzielony między użytkownikami. Obliczenia i wygląd wykresów pozostają bez zmian.

AppTest A/B na trzech syntetycznych fotometriach, 20 zmianach kandydata: mediana zdarzenia spadła z 0,119 do 0,083 s (−30%). P95 wyniósł 0,182 s przed i 0,196 s po; pojedynczy maksymalny wynik po zmianie 2,445 s wskazuje na szum/rerun poza typową ścieżką. To test izolowanego UI, nie pomiar z pełną bazą i załadowanymi modelami. Wymagany p95 <0,5 s dla rzeczywistej sesji pozostaje niepotwierdzony. Testy ukierunkowane: 54 passed.

## Głęboka optymalizacja — etapy B i C

Etap B buforuje uporządkowane ID katalogu SQLite tylko dla zweryfikowanego SHA-256, stabilnego ChangeTime, liczności i ścieżki. Zmiana stanu podczas odczytu przerywa wyszukiwanie; gdy ChangeTime jest niedostępny, skan pozostaje niebuforowany. Zniknął jeden skan SQLite w każdym ciepłym zapytaniu Fourier. Zachowano istniejące `mmap_mode='r'` i kontrolę digestu każdego chunku.

A/B na tym samym read-only zbiorze, 20 zapytań Fourier i pool=2 000, etap B: mediana pełnej operacji 3,254 → 2,567 s, p95 4,466 → 3,307 s, RSS 636 → 639 MB. Pule wszystkich 20 zapytań i pełne top-50 były identyczne. P95 Fourier nadal przekracza cel 3 s.

Próba cache 1 024 aktywnych mmap dała medianę 2,294 s, p95 3,232 s i RSS 702 MB (około +60 MB względem B). Nie została zachowana: na Windows otwarta mapa blokowała podmianę/uszkodzenie pliku, przez co test regresyjny wykrywający zastąpienie artefaktu nie mógł wykonać zapisu. Dla bezpieczeństwa invalidacji wyszukiwanie nadal otwiera mmap ponownie dla każdego przebiegu, zachowując SHA-256 i kontrole stanu przed/po. Nie uznano ograniczonego zysku p95 za powód do utrzymania blokady artefaktów. Cache ID SQLite pozostaje aktywny. W profilu z cache mapowań `chunk_map_read` miało medianę 56 ms; pomiar ten dotyczy odrzuconego wariantu.

LSH pozostał bez zmian kodu; świeży pomiar tych samych pięciu zapytań dał medianę pełnej operacji 2,376 s, p95/maksimum 4,935 s oraz RSS 905 MB. P95 na pięciu próbach jest maksimum, więc cel <5 s ma niewielki margines. Pule i top-50 zgadzały się z wcześniejszym A/B dla wszystkich pięciu zapytań.

Pilot gotowych macierzy użył 128 kandydatów z każdego z dwóch różnych istniejących pul; unia miała 253 rekordy, przecięcie 3. Dokładne macierze `float64` 36×19 zajęły 1,38 MB. Wczytanie PostgreSQL zajęło 0,156 s, zbudowanie macierzy 0,018 s; pierwszy dostęp mmap 0,4 ms, ciepły dostęp medianowo 0,012 ms na zbiór 128 macierzy. Orientacja C×γ, hashe fotometrii, digesty cech i bajty macierzy zgadzały się z bieżącym odczytem. Pierwsze mmap nie opróżniało cache systemu plików. Jest to pilot/benchmark, nie indeks używany przez aplikację ani pełny katalog.

Po zmianie fragmentów AppTest z wymuszonym read-only PostgreSQL i dwoma rzeczywistymi zapisanymi fotometriami: 12 zmian kandydata rankingowego miało p95 0,095 s; 10 ciepłych przełączeń ML miało p95 0,084 s, bez wyjątków i z tabelą predykcji. Pierwsze pokazanie ML zajęło 0,518 s. Są to latencje AppTest/fragmentu, nie pełne czasy przeglądarkowe; pomiar przeglądarkowy pozostaje niedostępny.

Pilot macierzy można odtworzyć z dwóch wyników wyszukiwania bez tworzenia katalogu: `python scripts/benchmark_photometry_mmap.py --env-file .env --search-results <fourier-results.json> <lsh-results.json> --per-set 128 --output <new-empty-directory>`. Skrypt wymusza `default_transaction_read_only=on`, odrzuca istniejący katalog wyjściowy i weryfikuje pełną macierz oraz digest cech przed zapisaniem manifestu.

### Ostatni czysty przebieg

Po pełnej regresji runner wykonał świeże operacje na checkoutcie `67a7ca7` (worktree czyste, PostgreSQL read-only), na tych samych identyfikatorach. Fourier: mediana pełnej operacji 5,855 s, p95 7,711 s, maksimum 8,010 s, RSS 640 MB. LSH: mediana 4,745 s, p95/maksimum 11,451 s, RSS 904 MB (pięć zapytań, więc p95 jest maksimum). Pule, digesty cech i top-50 zgadzały się z wcześniejszym przebiegiem dla 20/20 Fourier i 5/5 LSH. Czasy mocno różniły się między seriami, bez potwierdzonej przyczyny; najnowsza seria nie spełnia celów Fourier <3 s ani LSH <5 s. Poprzednie szybsze wyniki A/B nie są podstawą do deklarowania osiągnięcia celów.

