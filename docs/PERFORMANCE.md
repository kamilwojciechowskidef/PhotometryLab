# Optymalizacja wydajno?ci PhotometryLab

Ga??? `perf/application-optimization`, baza por?wnawcza `5773ae4` (zamro?ony `main`), etap 1 `8a9c3bb`, etap 2 bie??cy commit. Pomiary wykonano 12 grudnia 2026 r. na tej samej lokalnej bazie PostgreSQL w trybie read-only i lokalnym indeksie Fourier-PCA-32. Baza zawiera?a 1 551 720 plik?w, 1 491 513 rekord?w fotometrii i 1 486 853 aktualne cechy. Indeks zawiera 441 413 kszta?t?w.

## Wyniki

| Operacja | Baseline `5773ae4` | Etap 1 `8a9c3bb` | Etap 2 | Cel |
|---|---:|---:|---:|---:|
| Lista katalogu, pusty filtr, 50 rekord?w | med. 0,086 s | med. 0,037 s | bez zmiany | <2 s |
| Liczebno?? katalogu, pusty filtr | med. 19,553 s | med. 0,260 s | bez zmiany | <2 s |
| Producenci, cache zimny | med. 18,648 s (bez cache) | med. 14,905 s (bez cache) | 15,108 s (pojedynczy odczyt) | <2 s |
| Producenci, cache ciep?y | ? | ? | pusty filtr 0,029 s; wyszukiwanie 0,058?0,059 s | <2 s |
| Fourier-PCA-32, 20 ID, pula 2 000 | med. 5,238 s; p95 5,701 s | med. 3,201 s; p95 3,752 s | med. 3,383 s; p95 4,105 s | p95 <3 s |
| LSH, 5 ID, pula do 10 000 | med. 4,339 s; p95 7,551 s | med. 2,930 s; p95 5,482 s | med. 3,279 s; p95 6,108 s | p95 <5 s |
| UI AppTest, 2 zapisane fotometrie i modele | brak por?wnywalnego pomiaru | brak por?wnywalnego pomiaru | zimny 1,712 s; ciep?a med. 0,145 s, p95 0,215 s | ciep?a interakcja <0,5 s |

Pomiary rankingu u?ywaj? tych samych identyfikator?w w trzech wersjach. Dla Fourier by?o to 20 ID z `benchmark/perf-baseline/fourier-query-ids.json`; dla LSH pi?? ID o pozycjach 0, 4, 8, 12 i 16 z tej samej pr?by. Przebiegi obejmuj? pe?n? selekcj?, walidacj?, dok?adny ranking i sortowanie. Etap 2 zachowa? ca?? pul? kandydat?w i wynikowe top-50. Cele Fourier i LSH nie zosta?y osi?gni?te; nie zmieniono algorytmu, puli ani metryk, aby wymusi? kr?tszy czas.

Pomiary producent?w wywo?a?y `get_brands` raz z pustym wyszukiwaniem (zimne wczytanie), ponownie z pustym wyszukiwaniem i z filtrami `Ac` oraz `BE` (ciep?e wczytania). Ka?dy odczyt zwraca maksymalnie 500 wynik?w. Cache ciep?y poprawia wyszukiwanie, lecz jego pe?ny PostgreSQL skan nadal ogranicza zimny start i r?czne od?wie?enie. Nie dodano schematu ani indeks?w.

AppTest wykona? prawdziwe odczyty dw?ch zapisanych fotometrii z lokalnej bazy i u?y? lokalnego pakietu modeli oraz wynik?w inferencji; checkbox ML w??czono po pierwszym uruchomieniu. Po rozgrzaniu przebieg skryptu wykona? 2 odczyty tokenu WAL i nie ponawia? odczytu fotometrii; przebieg w??czaj?cy ML wykona? 3 polecenia PostgreSQL. Peak working set procesu AppTest wyni?s? 261 627 904 B (249,5 MiB). Czasy AppTest to wykonanie skryptu Streamlit, nie czas przegl?darki ani pe?ny transfer UI. W ?rodowisku nie by?o Playwright, Selenium ani dost?pnej przegl?darki, wi?c pomiar pe?nej latencji przegl?darkowej nie jest dost?pny. AppTest jest raportowany oddzielnie od rankingu.

## Pami??, odczyty i zgodno??

Peak working set (Windows, MiB = 1 048 576 B) dla procesu benchmarku:

| Operacja | Baseline | Etap 1 | Etap 2 |
|---|---:|---:|---:|
| Fourier, 20 zapyta? | 561 MiB | 609 MiB | 608 MiB |
| LSH, 5 zapyta? | 861 MiB | 861 MiB | 861 MiB |

To szczytowy working set procesu, nie izolowany przyrost pami?ci samej funkcji. Fourier wykona? dla ka?dego zapytania 3/1/1 polecenia PostgreSQL w baseline/etapie 1/etapie 2 oraz 1 060/290/290 polece? SQLite. LSH wykona? 2 polecenia PostgreSQL na zapytanie we wszystkich wersjach; dob?r kandydat?w korzysta? z pami?ci podr?cznej indeksu, bez polece? SQLite.

Dla wszystkich 20 zapyta? Fourier i 5 LSH por?wnano uporz?dkowan?, pe?n? pul? kandydat?w (hash i liczb?), digest cech oraz wszystkie pola top-50: ID, nazw? pliku, RMSE, cosinus i obr?t. Wyniki s? identyczne pomi?dzy baseline, etapem 1 i etapem 2. Zatem kolejno??, remisy, metryki i wyb?r obrotu r?wnie? si? nie zmieni?y. Test `compare_many` por?wnuje rezultat bit po bicie z `compare` dla losowych fotometrii i sprawdza wszystkie dozwolone obroty. Pr?ba wsp?lnej wektoryzacji redukcji zmienia?a RMSE o oko?o 5e-17 i zosta?a wycofana, bo mog?a zmieni? remisy. Etap 2 pozostawia redukcje o tej samej kolejno?ci operacji; profil jednego Fourier wykaza? oko?o 1,10 s w `compare_many` oraz 0,21 s w 2 001 wywo?aniach `build_feature`.

Weryfikacje ML wykorzystuj? niezmienione modele. Test integracyjny sprawdza rzeczywiste predykcje, oddzielenie jako?ci danych od nietypowo?ci modelu i ponowne u?ycie predykcji z cache; nie trenowano modeli. W profilu UI odczytano wybrane fotometrie tylko raz na stabiln? rewizj? WAL. Przy niedost?pnym tokenie cache nie jest u?ywany.

Rozmiar 167 899 136 B dotyczy wy??cznie pliku SQLite `catalogue.sqlite3`, a nie ca?ego indeksu Fourier. Katalog pe?nego indeksu z manifestem i plikami pomocniczymi zajmuje 228 091 829 B (572 pliki). To r??ne zakresy pomiaru, nie rozbie?ne wersje rozmiaru jednego pliku.

## Cache i ograniczenia producent?w

Indeks producent?w w pami?ci przechowuje distinct pary nazwy wy?wietlanej i warto?ci znormalizowanej przez PostgreSQL. Filtrowanie lokalne zachowuje dotychczasowe dopasowanie podci?gu, kolejno?? i limit. Token `pg_current_wal_insert_lsn()` jest konserwatywnym tokenem klastra: zapis mo?e uniewa?ni? cache nawet je?li nie dotkn?? katalogu. Nie jest to identyfikator snapshotu transakcji ani gwarancja izolacji; indeks jest sprawdzany przed i po odczycie, a przy zmianie odczyt ponawiany. Brak tokenu wy??cza reuse. Import i r?czne od?wie?enie jawnie czyszcz? cache.

Przy zimnym odczycie PostgreSQL nadal wykonuje pe?ny skan i sortowanie warto?ci producenta. Propozycja do osobnej oceny na kopii bazy (nie wdro?ona): indeks B-tree po `trim(coalesce(data->>'manufacturer',''))` dla pustego filtra, a dla podci?g?w indeks GIN trigram po `lower(data->>'manufacturer')`. Sam operator `strpos` nie korzysta bezpo?rednio z trigram?w; wdro?enie wymaga?oby r?wnowa?nego wzorca `LIKE` z escapingiem `%`, `_` i `\`, a tak?e por?wnania wynik?w dla wszystkich nazw.

```sql
-- propozycja, nie uruchamia? na bazie produkcyjnej bez osobnego przegl?du
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX CONCURRENTLY photometries_manufacturer_trim_idx
ON photolab.photometries ((trim(coalesce(data->>'manufacturer', ''))))
WHERE trim(coalesce(data->>'manufacturer', '')) <> '';

CREATE INDEX CONCURRENTLY photometries_manufacturer_trgm_idx
ON photolab.photometries USING gin ((lower(data->>'manufacturer')) gin_trgm_ops)
WHERE trim(coalesce(data->>'manufacturer', '')) <> '';
```

Koszt rozmiaru i czasu budowy nie zosta? zmierzony, bo ograniczenia etapu zabraniaj? zmian PostgreSQL. JSONB warto?ci producenta i trigramy mog? da? indeks o rozmiarze od setek MiB do wielu GiB zale?nie od d?ugo?ci i unikalno?ci danych; przed decyzj? nale?y wykona? `EXPLAIN (ANALYZE, BUFFERS)` i `pg_relation_size` na odtworzonej kopii oraz zmierzy? narzut zapisu/importu. Szacunku rozmiaru nie nale?y wywodzi? z 167 899 136 B pliku SQLite. Wycofanie: `DROP INDEX CONCURRENTLY IF EXISTS photolab.photometries_manufacturer_trgm_idx;` oraz analogicznie dla indeksu B-tree. Rozszerzenie `pg_trgm` mo?na usun?? tylko gdy nie u?ywa go ?aden inny obiekt; propozycja nie dodaje go automatycznie.

## Odtwarzanie benchmark?w

Polecenia uruchamiaj z katalogu repozytorium. Wymagaj? lokalnych `.env`, bazy, indeksu oraz modelu Fouriera poza Git. Pliki ID i raporty z pomiaru s? prywatnymi artefaktami ignorowanymi przez Git.

```powershell
# Testy
.venv\Scripts\python.exe -m pytest -q

# Pe?ny katalog (read-only)
.venv\Scripts\python.exe -m photolab.database_benchmark --samples 20 --max-candidates 10000 --output benchmark\database

# Fourier ? te same 20 ID i limit 2 000
.venv\Scripts\python.exe scripts\performance_search.py --checkout (Resolve-Path .).Path --env-file (Resolve-Path .env).Path --query-ids benchmark\perf-baseline\fourier-query-ids.json --mode fourier --index ..\PhotometryLab-integration\benchmark\full-fourier-index-20261212 --fourier benchmark\perf-stage2-20261212\fourier-model --max-candidates 2000 --output benchmark\fourier.json

# LSH ? te same 5 ID i limit 10 000
.venv\Scripts\python.exe scripts\performance_search.py --checkout (Resolve-Path .).Path --env-file (Resolve-Path .env).Path --query-ids benchmark\perf-stage2-20261212\lsh-query-ids.json --mode lsh --max-candidates 10000 --output benchmark\lsh.json
```

Aby por?wna? wersje, przeka? `--checkout` ?cie?k? do checkoutu `5773ae4`, `8a9c3bb` lub etapu 2. Skrypt raportuje median?, p95, pierwsze i ciep?e uruchomienie, working set, liczb? odczyt?w PostgreSQL/SQLite, pe?n? pul? kandydat?w, digest cech oraz top-50. Benchmark nie czy?ci cache systemu operacyjnego i nie nale?y por?wnywa? pierwszego uruchomienia z ciep?ymi pomiarami bez osobnego oznaczenia.

## Testy

Etap 1: 374 testy zaliczone. Wynik pe?nej regresji etapu 2 i SHA commita s? raportowane w historii ga??zi.
