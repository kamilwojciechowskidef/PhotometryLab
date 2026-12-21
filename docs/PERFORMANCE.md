# Optymalizacja wydajności PhotometryLab

## Etap 2B: narzut profilowania (status)

Profil szczegółowy ma własny narzut. Do oceny wydajności aplikacji używaj przebiegu bez `--profile-stages`; profil służy diagnozowaniu przyczyn kosztów. Iteracyjne liczenie wierszy nie tworzy już osobnego kontekstu pomiarowego na każdy rekord. Koszt proxy i liczników pozostaje częścią przebiegu z profilerem. Przy wyłączonym profilerze iteracja korzysta bezpośrednio z natywnego kursora.

Skrypt `scripts/performance_sqlite_proxy.py` jest powtarzalnym mikrobenchmarkiem syntetycznym dla 1 000, 10 000 i 50 000 rekordów. W wersji `00fcae7` wariant `proxy_unprofiled` omijał proxy, dlatego jego wcześniejszy wynik i wniosek o narzucie wycofano. Po poprawce benchmark sprawdza wykonanie zapytania przez proxy oraz liczbę wierszy w obu wariantach profilowanych. Wyniki lokalnego powtórzenia Windows oraz osobno raportowanych wyników Linux są w `SEARCH_PERFORMANCE_AUDIT.md`. Są to pomiary syntetyczne, nie wydajność indeksu produkcyjnego.

Wyniki historycznych benchmarków aplikacji opisane niżej pochodzą z wcześniejszych sesji i nie są wynikiem lokalnej weryfikacji Etapu 2B. Lokalna weryfikacja obejmuje ukierunkowane testy jednostkowe/proxy oraz powyższy mikrobenchmark syntetyczny. Pełna regresja i benchmarki wydajności aplikacji pozostają oczekujące.

## Zakres i środowisko

Nowsze problemy komunikacji z bazą oraz plan profilowania opisuje [audyt ścieżek Fourier i LSH](SEARCH_PERFORMANCE_AUDIT.md). Podane dalej pomiary są historyczne i dotyczą środowiska wskazanego przy każdej tabeli.

Porównano zamrożony `main` (`5773ae4`), etap 1 (`8a9c3bb`), etap 2 (`d1790b8`, tree `b5c52e5`) i etap 3. Wszystkie bieżące porównania wyszukiwania wykonano read-only na tej samej lokalnej bazie, tym samym zamrożonym indeksie Fourier-PCA-32 i tych samych identyfikatorach. Kolejność wersji była zmienna: Fourier etap 2, 3, 1, baseline; LSH etap 3, 1, 2, baseline. Baza pomiarowa miała 1 551 720 plików, 1 491 513 rekordów fotometrii i 1 486 853 aktualne cechy; eksport Fourier ma 441 413 kształtów.

Runner zapisał SHA checkoutu, stan worktree, wersje Python/NumPy/SQLite/psycopg/PostgreSQL, konfigurację, czasy każdego zapytania, peak working set oraz odczyty. Każde połączenie testu wymuszało `default_transaction_read_only=on`, sprawdzone przez `SHOW transaction_read_only`. Wersje: Python 3.12.16, NumPy 2.5.5, SQLite 3.54.1, psycopg 3.3.9, PostgreSQL 19.0, Windows 11.

## Wyniki A/B

Czasy są sekundami. „Pierwszy” oznacza pierwsze zapytanie nowego procesu, a „ciepła med.” medianę kolejnych zapytań w tym procesie; nie czyszczono cache systemu operacyjnego. P95 to najbliższa ranga z 20 zapytań Fourier lub pięciu LSH. Mała próba LSH powoduje, że p95 jest maksimum.

| Pomiar | Baseline `5773ae4` | Etap 1 `8a9c3bb` | Etap 2 `d1790b8` | Etap 3 |
|---|---:|---:|---:|---:|
| Fourier 20: med. / p95 / max | 14,010 / 15,662 / 19,209 | 8,610 / 10,365 / 11,274 | 8,826 / 10,288 / 10,682 | 9,584 / 10,566 / 12,193 |
| Fourier: pierwszy / ciepła med. | 14,948 / 13,996 | 10,365 / 8,574 | 10,288 / 8,751 | 12,193 / 9,359 |
| Fourier peak working set | 559,6 MiB | 609,4 MiB | 608,9 MiB | 610,5 MiB |
| LSH 5: med. / p95 / max | 11,441 / 22,594 / 22,594 | 7,740 / 15,885 / 15,885 | 8,612 / 16,867 / 16,867 | 7,758 / 16,228 / 16,228 |
| LSH: pierwszy / ciepła med. | 17,522 / 10,874 | 11,651 / 7,252 | 12,757 / 8,074 | 14,242 / 7,563 |
| LSH peak working set | 861,4 MiB | 861,8 MiB | 861,7 MiB | 861,3 MiB |
| Producenci, zimny / ciepły | — | — | 15,108 s / 0,029–0,059 s | 19,798 s / 0,078–0,170 s |
| UI AppTest: zimny / ML włączone / ciepła med. / p95 | — | — | 1,712 / 0,329 / 0,145 / 0,215 | 4,690 / 0,982 / 0,315 / 0,329 |
| UI AppTest peak working set | — | — | 249,5 MiB | 253,0 MiB |

Etap 3 osiąga cel ciepłej interakcji UI (<0,5 s) medianą 0,315 s i p95 0,329 s. Fourier p95 (cel <3 s), LSH p95 (cel <5 s) i zimny odczyt producentów (cel <2 s) nadal celu nie osiągają. Pomiary tej sesji były wolniejsze od historycznych wyników etapów 1–2; powyższa tabela używa wspólnego read-only runnera dla wszystkich czterech wersji. AppTest to wykonanie skryptu Streamlit, nie czas przeglądarki ani przesyłania odpowiedzi. Nie znaleziono Playwright, Selenium ani dostępnej przeglądarki.

Fourier używa 20 ID z `benchmark/perf-baseline/fourier-query-ids.json`, puli 2 000 i `allow_rotation=True`. LSH używa ID na pozycjach 0, 4, 8, 12 i 16 z tej samej próby oraz limitu 10 000. Etap 3 powtórzono na czystym commitcie `aef1f55` po próbie mieszanej kolejności; wahania p95 pokazują szum obciążenia, nie zmianę wejść. Runner zapisał batch size 10 000 oraz SHA manifestu, SQLite i modelu; ich integralność jest zachowana. AppTest mierzył dwie zapisane fotometrie z lokalnej bazy i lokalny, zapisany bundle modeli; predykcje włączono osobną interakcją. Warm AppTest wykonał jeden odczyt tokenu WAL na uruchomienie skryptu i nie powtarzał odczytu fotometrii.

### Odczyty i pamięć

Polecenia PostgreSQL na zapytanie Fourier w kolejności baseline / etap 1 / etap 2 / etap 3: **3 / 1 / 1 / 1**. Polecenia SQLite: **1 060 / 290 / 290 / 44**. Etap 3 scala metadane kolejnych plików indeksu w partie do 10 000 rekordów; bufor embeddingów jest ograniczony do około 1,3 MB. Pełne pule kandydatów nie uległy zmianie. LSH wykonał dwa polecenia PostgreSQL na zapytanie i zero SQLite we wszystkich wersjach.

Pamięć to szczytowy Windows working set procesu, nie przyrost samej funkcji. Plik `catalogue.sqlite3` ma 167 899 136 B; cały katalog indeksu z manifestem i plikami pomocniczymi zajmuje 228 091 829 B dla 572 plików. Są to dwa różne zakresy pomiaru.

## Zgodność wyników i ML

Dla 20 zapytań Fourier i pięciu LSH pełne pule kandydatów, ich kolejność i SHA, digest cech oraz wszystkie pola top-50 (ID, nazwa, RMSE, cosinus, obrót) są identyczne między baseline, etapem 1, 2 i 3. Nie stwierdzono dokładnych remisów punktacji w tych top-50; testy numeryczne wciąż sprawdzają zachowanie wszystkich remisów i obrotów. Pełne listy wyników i metryki zachowano w prywatnym katalogu benchmarku.

Porównanie `compare_many` na 1 200 deterministycznych kształtach, siatce 36×19 i wszystkich 36 obrotach dało medianę 1,080 s dla `np.clip` w pętli oraz 0,840 s dla równoważnych warunków skalarnych: **22,2% szybciej**. To wyjaśnia regresję rankingu w etapie 2: etap 1 miał warunkowe obcinanie skalarne, a etap 2 zastąpił je `np.clip`; lokalny A/B daje 0,240 s różnicy na tej próbie. Wahania pełnego czasu Fourier między etapami (2,5% mediany etapu 1→2) obejmują też koszt odczytu i rankingu oraz szum pomiaru, więc nie przypisuję ich w całości temu wywołaniu. Etap 3 przywraca warunkowe obcinanie. Digest wszystkich RMSE, cosinusów i obrotów był identyczny. Zapisany test A/B odtwarza oba warianty.

Wspólne ważenie referencji przed pętlą miało medianę 0,691 s wobec 0,632 s przy ponownym użyciu już ważonej referencji (8,5% szybciej), przy identycznych wartościach bitowych. Ponowne używanie normy kandydata pomiędzy obrotami odrzucono: kolejność sumowania NumPy zmieniała normę dla 6 629 z 43 200 obrotów i zmieniała część wartości cosinusa. Wektorowej redukcji nie wdrożono.

Osiem zapisanych reprezentantów policzono niezmienionym bundle modeli we wszystkich trzech etapach; SHA predykcji i etykiety klastrów były identyczne. Etykiety zgadzały się ze scoringiem archiwalnym. Anomaly score różnił się od zachowanego pliku `float32` maksymalnie o `1,18e-8` po porównaniu z bieżącym wynikiem `float64`, w granicy zaokrąglenia `float32`. Nie trenowano ani nie zmieniano modeli.

## Cache i ograniczenia tokenu WAL

Brak lub błąd tokenu WAL nie blokuje świeżego odczytu ani wyszukiwania; wyłącza tylko reuse. Cache fotometrii, reprezentantów i rankingów uwzględnia tożsamość bazy, wejście, ustawienia, artefakty i rewizję invalidacji ręcznej/importu. Rzeczywisty odczyt fotometrii lub rankingu sprawdza token przed i po pracy, wykonuje jedną ponowną próbę, jeśli stan się zmienił, i nie buforuje niestabilnych wyników ani wyjątków. Ciepłe użycie cache porównuje klucz z bieżącym tokenem raz na render UI.

`pg_current_wal_insert_lsn()` jest konserwatywnym tokenem klastra, nie wersją tabeli ani snapshotu. Zapis w innej tabeli może unieważnić cache. Nie daje gwarancji między replikami, dla zmian poza WAL ani wobec zmiany wykonanej po ostatnim odczycie tokenu. Dlatego brak tokenu oznacza świeży odczyt, a niestabilny token nie upoważnia do trwałego zapisu wyniku w cache.

Testy regresji obejmują brak tokenu i świeży odczyt, zmianę tokenu w trakcie pracy, tożsamość bazy, ręczną invalidację, błędy odczytu, podmianę artefaktu ze starym mtime, błąd ChangeTime, zmianę pliku podczas hashowania i równoczesną modyfikację katalogu.

## Producenci: pomiary i rekomendacja PostgreSQL

Nie wdrozono zmian na glownej bazie. Stary SQL zmierzyl sie na 1 491 513 rekordach fotometrii: zimny pusty odczyt 17,646 s, cieply 16,613 s, wyszukiwanie `Ac` 12,400 s. Grupowanie do 745 par nazw (1 490 347 rekordow zrodlowych) zajelo 57,470 s. Tymczasowa tabela w tej samej migawce zwrocila dokladnie te same wyniki dla pustego hasla i `Ac` (licznosc i SHA-256); nie zmienila danych zrodlowych.

| Wariant izolowanej tabeli | Budowa | Pierwszy odczyt | Ciepla med. / p95 | Rozmiar z indeksami | Uzyty indeks |
|---|---:|---:|---:|---:|---|
| Distinct metadata + wymagany PK | 0,068 s | 0,853 ms | 0,647 / 0,873 ms | 64 KiB heap; 168 KiB lacznie | brak |
| + B-tree po `search_value` | 0,077 s | 0,865 ms | 0,622 / 1,046 ms | 216 KiB lacznie | brak |
| + GIN trigram | 0,072 s | 0,819 ms | 0,647 / 0,957 ms | 312 KiB lacznie | brak |

Rekomendacja: kompaktowa tabela `manufacturer_search_values` z kluczem glownym `(display_name, search_value)` i bez indeksu dodatkowego. Na zbiorze 745 par B-tree i GIN nie zostaly uzyte przez planner ani nie poprawily pomiaru. Czasy odczytu po backfillu pochodza z malej tabeli w izolowanej bazie; nie sa pomiarem produkcyjnego cache ani zimnego urzadzenia.

Migracja `database/migrations/008_manufacturer_search_values.sql` blokuje zapisy do `photometries` na czas spojnego backfillu przez blokade `SHARE ROW EXCLUSIVE`. Pomiar grupowania na aktualnej bazie wyniosl 57,470 s, wiec wymaga okna serwisowego i monitorowania. Trigger dziala w tej samej transakcji co `INSERT`, `UPDATE` i `DELETE`; zmiana nazwy przenosi licznik, bez zmian nazwy nie wykonuje pracy, a usuniecie ostatniego zrodla usuwa pare zamiast naruszyc `CHECK (source_count > 0)`. Obsluguje ponowny import (w tym `ON CONFLICT DO NOTHING`) i reprocessing. Izolowane testy przeszly INSERT, UPDATE, DELETE do zera, duplikat importu, niezmienny reprocessing, puste/brakujace pola, kontrole spojnosci (0 rozbieznosci) i rollback. Backfill testowy z 9 wierszy trwal 0,057 s; nie jest reprezentatywny dla pelnej bazy.

| Operacja na 1 000 wierszy | Z triggerem | Bez triggera | Roznica |
|---|---:|---:|---:|
| INSERT | 0,033 s | 0,006 s | +0,027 s |
| UPDATE nazwy | 0,073 s | 0,007 s | +0,066 s |
| Reprocessing bez zmiany nazwy | 0,011 s | 0,007 s | +0,004 s |
| DELETE | 0,040 s | 0,001 s | +0,038 s |

Rollback `database/rollback/008_manufacturer_search_values.sql` usuwa trigger, funkcje, tabele i znacznik migracji. Nalezy go uruchomic po skierowaniu aplikacji z powrotem na odczyt zrodlowy. Migracja i rollback sa przygotowane; na bazie produkcyjnej ani demonstracyjnej ich nie uruchamiano. Wdrozenie wymaga osobnego zatwierdzenia, kopii zapasowej oraz uzgodnionego okna serwisowego.

Zapytanie aplikacji zachowuje semantyke `trim` nazwy wyswietlanej, `lower` wartosci zrodlowej, `strpos` dla literalnego podciagu, sortowania po nazwie i limitu 500. Nie uzyto `LIKE`, wiec `%`, `_` i backslash nie zmieniaja znaczenia. Test syntetyczny porownal puste/brakujace wartosci, wielkosc liter, znaki specjalne, wyszukiwanie ze spacjami, brak trafien i sortowanie. Przed migracja aplikacja uzywa starego zapytania jako fallback.

## Pelny czas Fourier i LSH

Pelny czas operacji obejmuje odczyt fotometrii wzorcowej z PostgreSQL i czas funkcji wyszukiwania. Czas wyszukiwania obejmuje walidacje artefaktow/cech oraz ranking; AppTest i przegladarka to osobne warstwy. Surowe czasy odczytu wzorcow dodano do czasu silnika. Czasy checkoutow pochodza z tych samych identyfikatorow i raportow read-only; implementacja wyszukiwania jest identyczna z etapem 3. Zaktualizowany runner odrzuca SHA niezgodne z HEAD.

| Metoda / wersja | Silnik med. / p95 / max | Pelna operacja med. / p95 / max | Odczyty PG / SQLite na zapytanie | Peak working set |
|---|---:|---:|---:|---:|
| Fourier baseline | 14,010 / 15,662 / 19,209 s | 14,092 / 15,748 / 19,294 s | 4 / 1 060 | 559,6 MiB |
| Fourier etap 1 | 8,610 / 10,365 / 11,274 s | 8,702 / 10,450 / 11,365 s | 2 / 290 | 609,4 MiB |
| Fourier etap 2 | 8,826 / 10,288 / 10,682 s | 8,911 / 10,491 / 10,769 s | 2 / 290 | 608,9 MiB |
| Fourier etap 3 / checkout `a0460a6` | 9,584 / 10,566 / 12,193 s | 9,710 / 10,699 / 12,291 s | 2 / 44 | 610,5 MiB |
| LSH baseline | 11,441 / 22,594 / 22,594 s | 11,534 / 22,676 / 22,676 s | 3 / 0 | 861,4 MiB |
| LSH etap 1 | 7,740 / 15,885 / 15,885 s | 7,825 / 15,969 / 15,969 s | 3 / 0 | 861,8 MiB |
| LSH etap 2 | 8,612 / 16,867 / 16,867 s | 8,798 / 16,957 / 16,957 s | 3 / 0 | 861,7 MiB |
| LSH etap 3 / checkout `a0460a6` | 7,758 / 16,228 / 16,228 s | 7,839 / 16,320 / 16,320 s | 3 / 0 | 861,3 MiB |

Fourier ma 20 probek, LSH piec, wiec p95 LSH rowna sie maksimum. Odczyty PG w tabeli obejmuja pobranie wzorca; Fourier wykonuje ponadto 44 odczyty SQLite na zapytanie w etapie 3. Nie czyszczono cache systemu, wiec pierwszy pomiar procesu nie oznacza kontrolowanego cold-startu dysku. Fourier i LSH nadal przekraczaja cele p95 <3 s i <5 s. Zmian algorytmu rankingu nie wprowadzono.

Kontrolny pelny przebieg na checkout `a0460a649b387b403cd27754a454bb4c883c3763` wykonano ponownie po aktualizacji runnera. SHA zgadzal sie z rzeczywistym HEAD, polaczenie PostgreSQL bylo `transaction_read_only=on`, 20 zapytan Fourier oraz 5 LSH uzyly tych samych identyfikatorow i ustawien. Dla tej sesji: Fourier silnik 7,982 / 9,416 / 9,903 s med./p95/max, pelna operacja 8,069 / 9,545 / 9,991 s, 44 SQLite + 2 PostgreSQL na zapytanie, peak 609,3 MiB; LSH silnik 7,835 / 14,280 / 14,280 s, pelna operacja 7,931 / 14,381 / 14,381 s, 2 PostgreSQL, peak 861,5 MiB. Rozrzut miedzy sesjami jest znaczny; cele Fourier i LSH nadal nie sa spelnione.

Pelne pule kandydatow, ich SHA, digest cech i wszystkie pola top-50 byly identyczne bitowo z zapisanymi wynikami etapu 3 dla wszystkich 25 zapytan (20 Fourier + 5 LSH). Zachowane predykcje osmiu reprezentantow pozostaja zgodne ze scoringiem etapu 3; modele nie byly zmieniane ani trenowane. Raport szczegolowy z czasem kazdej operacji to ignorowane pliki `benchmark/perf-stage4-20261213/fourier-full-flow.json` i `lsh-full-flow.json`.

## Odtwarzanie benchmarków

Wymagają lokalnego `.env`, bazy, indeksu, modelu Fouriera, modeli ML i zapisanych wyników poza Git. Raporty pozostają w prywatnym, ignorowanym katalogu `benchmark/`. Archiwalne checkouty wymagają `--checkout-sha`.

```powershell
# Pełna read-only próba Fourier
.venv\Scripts\python.exe scripts\performance_search.py --checkout (Resolve-Path .).Path --checkout-sha <SHA> --env-file (Resolve-Path .env).Path --query-ids benchmark\perf-baseline\fourier-query-ids.json --mode fourier --index ..\PhotometryLab-integration\benchmark\full-fourier-index-20261212 --fourier benchmark\perf-stage2-20261212\fourier-model --max-candidates 2000 --output benchmark\fourier.json

# Pełna read-only próba LSH
.venv\Scripts\python.exe scripts\performance_search.py --checkout (Resolve-Path .).Path --checkout-sha <SHA> --env-file (Resolve-Path .env).Path --query-ids benchmark\perf-stage2-20261212\lsh-query-ids.json --mode lsh --max-candidates 10000 --output benchmark\lsh.json

# A/B cosine clip i wspólnego ważenia referencji
.venv\Scripts\python.exe scripts\performance_compare_many.py --candidates 1200 --iterations 7 --seed 42 --output benchmark\compare-many.json

# Rzeczywiste predykcje zapisanych reprezentantów
.venv\Scripts\python.exe scripts\performance_predictions.py --checkout (Resolve-Path .).Path --checkout-sha <SHA> --env-file (Resolve-Path .env).Path --model-bundle ..\PhotometryLab-integration\benchmark\ml-model-bundle-final-20261212 --scoring-results ..\PhotometryLab-integration\benchmark\ml-scoring-final2-20261212 --output benchmark\predictions.json

.venv\Scripts\python.exe -m pytest -q
```

Dla porównania etapów 1–3 użyj zamrożonych checkoutów `8a9c3bb`, `d1790b8` i bieżącego SHA; mieszaj kolejność uruchomień. Zachowaj identyczne ID, indeks i limity. Raportuj pierwsze zapytanie procesu osobno od kolejnych. Runner nie czyści cache systemu operacyjnego i nie zmienia bazy.

## Testy i ograniczenia

Etap 2: 384 testy. Etap 3: 391 testów. Etap 4: **394 testy zaliczone** (`pytest -q`, 37,68 s). Końcowy etap odbioru: **398 testów zaliczonych, 8 pominiętych** (`pytest -q`, 35,01 s); wszystkie 8 opt-in testów integracyjnych PostgreSQL zaliczono osobno. AppTest raportuje się oddzielnie od pomiaru przeglądarki. Nie dodano indeksów badawczych ani nie zmieniono danych lub artefaktów. Migracji producentów nie wdrożono.

## Końcowy odbiór etapu 008

Pomiar izolowanej tabeli wykazał, że najlepsza jest tabela distinct z kluczem podstawowym `(display_name, search_value)`, bez B-tree i bez GIN. Poprzednia rekomendacja tabeli z GIN w sekcji powyżej została zastąpiona wynikiem pomiaru z etapu 4: indeksy dodatkowe nie były używane przez planner ani nie przyspieszyły odczytu. Tabela miała 168 KiB łącznie, a ciepły odczyt medianowo 0,647 ms. Grupowanie około 1,49 mln rekordów źródłowych trwało 57,470 s.

Migracja 008 blokuje `TRUNCATE`, szereguje blokady par producentów w stałej kolejności i blokuje wiersz licznika przez `FOR UPDATE`. Zwykłe `python -m photolab.database` pomija tę kosztowną migrację; jawna zgoda wymaga flagi `--allow-manufacturer-search-backfill`. Preflight, kontrola liczników, wdrożenie i rollback opisano w [instrukcji migracji](MANUFACTURER_SEARCH_MIGRATION.md). Wyniki integracji PostgreSQL i warunki wydania są w [raporcie odbioru](OPTIMIZATION_ACCEPTANCE.md).

## Audyt wyszukiwania 16.12.2026

Punktem odniesienia był commit `651e387` na gałęzi `perf/application-optimization`. Audyt objął selekcję Fourier, odczyt puli LSH i wspólny ranking dokładny. Pracę wykonano w izolacji od prywatnych danych i trwającego odtwarzania.

### Poprawność i koszty

1. **LSH.** Odczyt zbiorczy może pominąć brakujący lub nieczytelny rekord. Wcześniej aplikacja pokazywała wówczas ranking niepełnej puli. Teraz sprawdza równość zbiorów ID po odczycie i przerywa ranking przy rozbieżności. Mniejsza pula wynikająca z samego wyszukiwania LSH pozostaje prawidłowa. Kontrola ID nie wykrywa zmiany treści pod tym samym ID.
2. **Fourier.** Kontrola liczności każdej partii oddzielnie przepuszczała ID powtórzone w innej partii kosztem pominiętego rekordu. Teraz każdy identyfikator musi wystąpić dokładnie raz w całym indeksie i mieć odpowiednik w SQLite, również po wykluczeniu produktu wzorcowego. Uporządkowane ID i maska zajmują 9 B na rekord, około 3,79 MiB dla 441 413 rekordów. SQLite działa w jednej transakcji odczytu. Partie wektorów zawierają maksymalnie 10 000 pozycji przy domyślnych ustawieniach.
3. **Selekcja.** Dopiero gdy jest 2000 kwalifikujących się kandydatów, można pominąć odczyt metadanych tekstowych dla par (odległość, ID) gorszych od ostatniej w puli. Próg może się jedynie poprawić. Przy równej odległości mniejsze ID wciąż może wejść do puli. Filtry skrótu cech, SHA źródła i produktu obowiązują przed przyjęciem każdego kandydata. Nadal sprawdzane są sumy plików i wszystkie wektory. Liczba odczytów SQLite zależy od danych.
4. **Ranking.** Dla jednej fotometrii naraz NumPy oblicza metryki wszystkich dozwolonych obrotów. Każdy obrót zachowuje własną normę i sumowanie po osiach C i γ. Kolejność rozstrzygania remisów i tolerancja 1e-12 pozostały bez zmian. Zerowa norma przekazanej macierzy powoduje jawny błąd.

Dodane testy obejmują niepełne pule i odczyty, mniejsze ID na granicy puli, wykluczenia w późniejszej partii, 36 obrotów, wyłączony obrót i remisy. Nie wykonano ich na bazowym kodzie w tej sesji.

### Pomiary syntetyczne — status audytu

Wartości wydajności i skróty wyników podane w dostarczonym patchu są hipotezą; nie zostały niezależnie odtworzone w tym audycie. Podczas pracy działało wiele procesów Pythona intensywnie zużywających CPU, a dostęp do ich wierszy poleceń był zablokowany. Po bazowej próbie pytest i krótkim zestawie regresji obciążenie było na tyle duże, że pomiary A/B odłożono, aby nie zakłócać odtwarzania. Nie ma więc nowych pomiarów czasu, p95, maksimum ani pamięci, ani niezależnego skrótu porównawczego.

Do powtórzenia w dwóch zaufanych checkoutach służą poniższe polecenia. Uruchom je z katalogu nowej wersji. Skrypt syntetyczny tworzy własny tymczasowy katalog SQLite, losowe wektory i testową projekcję. Nie wymaga dostępu do prywatnego indeksu ani modeli.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
Push-Location ../baseline
try {
    python scripts/performance_compare_many.py --candidates 1200 --iterations 7 --seed 42 --output benchmark/rotations-before.json
} finally {
    Pop-Location
}
python scripts/performance_compare_many.py --candidates 1200 --iterations 7 --seed 42 --output benchmark/rotations-after.json
python scripts/performance_fourier_synthetic.py --checkout ../baseline
python scripts/performance_fourier_synthetic.py --checkout .
```

W tym audycie przeszło 7 ukierunkowanych przypadków regresyjnych (6 testów, jeden parametryzowany na dwa warianty). Pełny zestaw po zmianach nie został uruchomiony; historyczny wynik bazowy z wcześniejszego odbioru to 398 zaliczonych i 8 pominiętych, ale nie jest to pomiar wykonany w tej sesji.

### Warunki odbioru

Pomiarów etapów nie można sumować ani przeliczać na p95 całej aplikacji. Brakuje m.in. czasu pobierania danych z PostgreSQL, odtwarzania obiektów i sprawdzenia zgodności cech z rzeczywistym indeksem. Po zakończeniu odtwarzania należy powtórzyć procedurę z sekcji „Odtwarzanie benchmarków” na obu wersjach w tym samym środowisku. Należy porównać kolejność i skróty całych pul, skróty cech, wszystkie pola top 50, szczytowe użycie pamięci i p95 pełnej operacji. Nadal obowiązują cele poniżej 3 s dla Fourier i 5 s dla LSH. Przy pięciu zapytaniach LSH p95 jest maksimum. Migracja 008 pozostaje poza zakresem tej zmiany.
## Migracja 008 — wynik docelowego wdrożenia 19.12.2026

Po zgodzie użytkownika wdrożono 008 na bazie docelowej: 46,62 s, `mismatches=0`. Pierwszy odczyt producentów API: 17,876→0,058 s; pierwsze otwarcie katalogu w Edge: 36,553→2,155 s. Ciepłe mediany: producenci 17,677→0,044 s, katalog 0,973→0,916 s. Szczegóły metody, ograniczenia i smoke: [odbiór migracji](MIGRATION_008_TARGET_ACCEPTANCE_2026-12-19.md). Wcześniejsze wyniki w tym dokumencie pozostają historyczne.

## Interakcje katalogu — etap 1, 20.12.2026

Punkt odniesienia: `56a6a23`, istniejący obraz Docker. Odbiór po zmianie:
przebudowany obraz `sha256:4b4122093759181d5a0fea0209380d83bcc4d60245c4153a947f18403209ca7a`;
zgodność bajtów trzech zmienionych modułów z checkoutem sprawdzana oddzielnie.
Nie zmieniono schematu, indeksów SQL, modeli, metod fotometrycznych ani zabezpieczeń.

Obie przeglądarki katalogu są fragmentami; zaznaczenia mają własny fragment.
Zaznaczanie edytuje wyłącznie wyświetlony snapshot, bez SQL i ponownego
renderowania analizy. Dopiero rzeczywiste dodanie/usunięcie opraw wywołuje
pełny rerun. Powtórne dodanie istniejącej oprawy nie uruchamia analizy.
Wybór roboczy pozostaje w sesji między filtrami i stronami; limit 20 opraw
obejmuje unię wyboru roboczego i zestawu analizy. Jakość fotometrii nadal
sprawdza dotychczasowa ścieżka ładowania i kwalifikacji do porównań.

Cache stron/liczności jest prywatny dla sesji: do 16 wpisów i 8 MiB według
rekurencyjnego rozmiaru obiektów Python. Klucze obejmują bazę, filtry,
paginację, rewizję WAL i ręczną invalidację; usunięto minutowy klucz.
Rewizję sprawdza się przy odczycie katalogu; zmiana podczas odczytu powoduje
ponowną weryfikację, brak tokenu wyłącza reuse, błędy nie są buforowane.
WAL pozostaje konserwatywnym tokenem klastra, nie gwarantowaną wersją danych.
Kliknięcie zaznaczenia nie odpytuje bazy o aktualność już wyświetlonej strony.
Filtracja/paginacja/odświeżenie ponownie sprawdzają rewizję; zastosowanie
wyboru pobiera świeże metadane po ID przed odczytem fotometrii. Ręczne
odświeżenie zeruje robocze zaznaczenia danego panelu. Zmiana źródła nie
pozwala mieszać zestawów analizy z różnych baz.

Liczniki 008 zastępują COUNT tylko dla niepustego, dokładnego producenta,
bez filtra modelu i bez aktywnego RLS źródła/metadanych. Sumowanie obejmuje
warianty wielkości liter zgodnie z PostgreSQL `lower`; pozostałe filtry
i brak migracji zachowują poprzednie zapytanie. Tabela 008 nie obejmuje
pustych producentów, dlatego nie zastępuje ogólnego COUNT.

### Playwright przed/po — rzeczywista aplikacja Docker, port 8501

Dwie syntetyczne fotometrie w analizie, załadowane ML i osiem reprezentantów,
24 wykresy. Identyczni producenci, kolejność i viewport 1550×1000; po pięć
zaznaczeń i pięć powrotów dla każdego producenta. Czas od zatwierdzenia
opcji do zakończenia rerunu przez WebSocket i dwóch klatek przeglądarki;
bez wpisywania filtra listy i bez profilera. Nie opróżniano cache systemowych.
Pierwsze odczyty mają n=1 i nie oznaczają zimnego startu hosta. W trakcie
zbierania baseline wykonywano też krótkie testy jednostkowe; maksima nie są
czystym pomiarem zysku CPU. Odbiór po zmianie wykonano bez równoległego
profilowania/regresji. Nie deklaruje się p95 na podstawie pięciu prób.

| Interakcja | Przed: mediana / maksimum [s] | Po: mediana / maksimum [s] |
|---|---:|---:|
| Gotham — zaznaczanie, n=5 | 4,565 / 21,582 | 0,148 / 0,156 |
| COOPER — zaznaczanie, n=5 | 13,541 / 23,226 | 0,150 / 0,165 |
| Gotham — ponowny wybór, n=5 | 3,500 / 12,025 | 0,292 / 0,506 |
| COOPER — ponowny wybór, n=5 | 22,088 / 25,928 | 0,280 / 0,281 |
| Gotham — pierwszy wybór, n=1 | 38,140 | 3,116 |
| COOPER — pierwszy wybór, n=1 | 23,611 | 12,527 |

Po zmianie wszystkie mierzone interakcje katalogu były fragment rerunami;
wysłano **0 komunikatów wykresów Plotly**, podczas gdy baseline wysyłał 24.
Osobny instrumentowany AppTest w aktualnym kontenerze: pięć zaznaczeń,
**0 SQL, 0 odczytów plików fotometrycznych, 0 pełnych rerunów oraz 0 wywołań
sekcji ML/rankingu/diagnostyki**. AppTest odczytuje własny `app.py`; tego
odczytu nie utożsamia się z fotometrią ani czasem przeglądarki.

### Zgodność i regresja

- PostgreSQL `REPEATABLE READ READ ONLY`: stare funkcje z `56a6a23` i nowe
  zwróciły identyczne pełne wiersze, kolejność i digesty stron 1/2 (po 50)
  Gotham i COOPER; liczności odpowiednio 202 268 i 78 738. Ogólny COUNT zgodny.
- Testy obejmują brak metadanych 008, RLS, puste wartości, `%`, `_`, `\\`,
  limit pamięci, źródło bazy, filtry/stronę, zmianę rewizji podczas odczytu,
  awarię tokenu/odczytu, ręczną invalidację i atomowy limit 20.
- Rzeczywiste dwa konteksty Playwright: zachowanie roboczego wyboru między
  stronami i dodanie opraw z obu stron wyłącznie do jednej sesji — PASS.
- Pełna regresja: **470 passed, 8 skipped**. Pominięte testy wymagają
  zewnętrznej testowej konfiguracji PostgreSQL. Produkcyjnych zapisów nie
  wykonywano; zmianę danych przy invalidacji symulowano w testach.

Wyniki lokalne: `deploy/private/catalogue-stage1-{before,after}-20261220.json`,
`catalogue-stage1-counters.jsonl`, `catalogue-stage1-equivalence-20261220.json`
i `catalogue-stage1-isolation-20261220.json`. Sterownik pomiaru lokalnego:
`.venv\Scripts\python.exe deploy/private/catalogue-stage1-acceptance.py --phase after`.
Prywatne raporty/sterownik nie są dystrybuowane przez Git. Szeroki dodatkowy
GROUP BY porównujący wszystkich producentów przekroczył limit 60 s;
nie wykorzystano go jako dowodu zgodności całego katalogu.

**Odbiór etapu 1: PASS dla ciepłych interakcji. Etap 2:** pierwszy odczyt
nowego producenta nadal przekracza 2 s (3,116 / 12,527 s). Cache nie zastępuje
szybkiego wyszukania pierwszej strony po producencie w JSONB. Przyspieszenie
tego odczytu wymaga osobnego etapu; nie zmieniano teraz indeksów SQL.

Etap 2 (20.12.2026): EXPLAIN (ANALYZE, BUFFERS) pięciu producentów i A/B
bez DDL potwierdziły koszt skanu JSONB w kolejności PK. Przygotowano wyłącznie
projekt indeksu 009 (wyrażenie producenta, file_id); nie wdrożono go.
[Plany, czasy, koszty i warunki osobnej zgody](CATALOGUE_FIRST_PAGE_STAGE2_2026-12-20.md).

21.12.2026: [pilotaż indeksu 009](CATALOGUE_INDEX_009_PILOT_2026-12-21.md)
na istniejącej bazie izolowanej: budowa 12,448 s, 82,844 MiB, WAL w oknie
75,046 MiB; SQL pięciu producentów 0,709–7,477 ms mediany (maksimum
10,770 ms, po 5 prób). Zgodność 19 przypadków i pełnego strumienia katalogu
oraz rollback: PASS. Regresja 475 passed, 8 skipped. Indeks usunięto po próbie;
wdrożenie docelowe wymaga osobnej zgody, a czas UI osobnego odbioru.

Późniejszy [etap 2C — wdrożenie docelowe i rollback](CATALOGUE_INDEX_009_DEPLOYMENT_2026-12-21.md):
budowa 25,591 s, 82,844 MiB, WAL w oknie 75,050 MiB. SQL roli demo:
mediany 1,539–11,628 ms, maksimum 13,312 ms (5 producentów × 5 prób),
19 przypadków zgodności PASS. Odbiór UI przerwano po błędzie JavaScript
`Bad delta path index` i pustej stronie przy filtrze TRILUX. Wykonano
kontrolowany rollback; końcowy stan bez 009, NO-GO. Nie ukończono pięciu
powtórzeń UI i nie deklaruje się spełnienia jego kryteriów. Regresja:
475 passed, 8 skipped; smoke przywróconej aplikacji ML/ranking/2 sesje PASS.

[Diagnostyka 2D](CATALOGUE_DELTA_PATH_STAGE2D_2026-12-21.md): bez 009 nie
potwierdzono błędu delta path. Po wykluczeniu zawodnego selektora klawiatury
pełna sekwencja do wyboru TRILUX zakończyła 11 interakcji bez pageerror,
pustego ekranu, pełnego rerunu i ponownego Plotly. Nie jest to odbiór ≥50
interakcji. Kod aplikacji pozostawiono bez zmian zgodnie z warunkiem zadania;
dalsze odtworzenie z indeksem zaplanowano tylko na istniejącej bazie testowej.

[Izolowany etap 2E](CATALOGUE_DELTA_PATH_STAGE2E_2026-12-21.md): 54 kolejne
interakcje jednej sesji z 009 i aktywnymi ML/rankingiem oraz izolacja drugiej
sesji — PASS obserwowanej stabilności, zero pageerror/pustych ekranów.
Pierwszy producent mediana/maksimum 0,878/1,145 s (n=5), ponowny
0,351/0,569 s (n=16), zaznaczenie 0,145/0,146 s (n=3). Osobne pięć
zaznaczeń profilowanych: zero SQL, odczytów źródeł/fotometrii, ML i Plotly.
Filtr modelu nadal 2,899 s maksimum. Kod bez zmian; przyczyny nie ustalono
i nie deklaruje się naprawy. Testową instancję, 009 i granty wycofano.
Regresja: 475 passed, 8 skipped.

**[Końcowy odbiór 2F — PASS](CATALOGUE_INDEX_009_FINAL_ACCEPTANCE_2026-12-21.md).**
009 pozostaje na `photolab_sql_restore`; optymalizacja katalogu zamknięta.
SQL mediana/maksimum pięciu producentów: 0,788–7,757 / 1,205–7,803 ms,
po 5 prób. Pierwsze wybory UI 0,767/1,117 s (n=25, po 5 na producenta,
nowe sesje bez cache danej strony); ponowne 0,345/0,562 s (n=16), zaznaczenia
0,158/0,162 s (n=3). 54 kolejne interakcje głównej sesji, łącznie 99:
zero pageerror/pustych ekranów/utraty stanu; 19 przypadków zgodności PASS.
Osobny profil identycznego klonu na tej samej bazie read-only: 5 zaznaczeń,
zero SQL/odczytów/ML/Plotly; klon usunięty. Filtr modelu osobno 3,172 s,
poza celem 2 s. Regresja 475 passed, 8 skipped; aplikacja/Caddy healthy.
Kod bez zmian, przyczyna wcześniejszego delta path nadal niepotwierdzona.
