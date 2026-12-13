# Optymalizacja wydajności PhotometryLab

## Zakres i środowisko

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

## Producenci: rekomendacja dla PostgreSQL

Zimny odczyt skanuje wszystkie wartości producenta i wykonuje distinct/sortowanie. Najlepszą opcją do oceny na kopii jest **tabela małych metadanych z unikalną parą nazwy wyświetlanej i wyszukiwanej oraz indeksem GIN trigram**. Zawiera jedną pozycję na distinct parę źródłową, więc kolejne zapytania czytają małą strukturę. Import powinien zmieniać licznik referencji tej pary w tej samej transakcji co import fotometrii; zmiana/usunięcie rekordu zmniejsza licznik i usuwa parę przy zerze. Backfill wykonuje jednorazowy skan. To utrzymuje odczyt spójny i tani, za cenę rozszerzenia wszystkich ścieżek importu.

| Wariant | Odczyt i koszt | Aktualizacja, ryzyko i rollback |
|---|---|---|
| Funkcyjny B-tree po `trim(...)` | Niewielki indeks i narzut zapisu; może pomóc pełnej liście i sortowaniu. Nie przyspiesza ogólnego wyszukiwania podciągu. | Aktualny query może dalej skanować wiele rekordów. `DROP INDEX CONCURRENTLY`. |
| GIN trigram po JSONB | Obsługuje podciąg `LIKE '%tekst%'`, ale wymaga zmiany zapytania z `strpos` i escapingiem `%`, `_`, `\\`. Zwiększa storage, WAL, koszt importu i vacuum; krótkie zapytania mogą skanować. | Indeks musi śledzić każde źródło; `DROP INDEX CONCURRENTLY`. |
| Tabela metadanych + GIN trigram (rekomendowana) | Mały zbiór distinct par; pojedynczy indeks GIN, nadal kosztowny względem B-tree, lecz znacznie mniejszy niż na całej tabeli. | Transakcyjne zwiększanie/zmniejszanie `source_count`, inicjalny backfill. Błąd w jednej ścieżce importu grozi nieaktualną nazwą. `DROP TABLE`. |
| Materialized view + GIN trigram | Podobny koszt odczytu do tabeli; prostszy backfill, ale odświeżenie przelicza cały widok. | `REFRESH MATERIALIZED VIEW CONCURRENTLY` wymaga unikalnego indeksu i pełnego przeliczenia; ryzyko nieświeżych nazw między odświeżeniami. `DROP MATERIALIZED VIEW`. |

Przykładowe SQL dla kopii testowej (nie uruchamiać na istniejącej bazie):

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE photolab.manufacturer_search_values (
    display_name text NOT NULL,
    search_value text NOT NULL,
    source_count bigint NOT NULL CHECK (source_count > 0),
    PRIMARY KEY (display_name, search_value)
);
CREATE INDEX manufacturer_search_values_trgm_idx
ON photolab.manufacturer_search_values USING gin (search_value gin_trgm_ops);

-- Jednorazowy backfill na kopii.
INSERT INTO photolab.manufacturer_search_values (display_name, search_value, source_count)
SELECT trim(data->>'manufacturer'), lower(data->>'manufacturer'), count(*)
FROM photolab.photometries
WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
GROUP BY trim(data->>'manufacturer'), lower(data->>'manufacturer');

-- Przy przyroście jednej fotometrii, w jej transakcji importu:
INSERT INTO photolab.manufacturer_search_values
    (display_name, search_value, source_count)
VALUES (trim(%s), lower(%s), 1)
ON CONFLICT (display_name, search_value)
DO UPDATE SET source_count = photolab.manufacturer_search_values.source_count + 1;

-- Filtr: escape_like(lower(search)) zastępuje `\` przez `\\`, `%` przez `\%` i `_` przez `\_`.
SELECT DISTINCT display_name
FROM photolab.manufacturer_search_values
WHERE search_value LIKE ('%' || escape_like(lower(%s)) || '%') ESCAPE E'\\'
ORDER BY display_name
LIMIT 500;
```

`escape_like` w przykładzie jest parametrem przygotowanym po stronie aplikacji, nie istniejącą funkcją bazy. Dla usunięcia/zmiany trzeba atomowo zmniejszyć poprzednią parę i wykonać `DELETE ... WHERE source_count = 0`. Query musi zachować obecne `lower`, `trim`, podciąg, kolejność i limit; trzeba przetestować puste/krótkie zapytania i literalne `%`, `_`, `\\`.

Nie zmierzono rozmiaru ani czasu budowy tych struktur, bo etap zabrania modyfikacji istniejącej bazy. GIN może wymagać od setek MiB do wielu GiB zależnie od treści; dokładny koszt trzeba zmierzyć na kopii przez `pg_relation_size`, `EXPLAIN (ANALYZE, BUFFERS)`, czas backfillu i próbny import. Zmierz również WAL, vacuum, wzrost tabeli i opóźnienie importu. Potrzebna jest odtworzona kopia testowa. Jeśli jej nie ma, konkretną propozycją jest osobna kopia ze schematem zbliżonym do `photolab.photometries`; nie jest potrzebna zgoda na zmianę produkcyjnej bazy, bo migracja pozostaje poza zakresem. Rozszerzenie `pg_trgm` usuwa się wyłącznie po sprawdzeniu zależności.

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

Etap 2: 384 testy zaliczone. Etap 3: **391 testów zaliczonych** (`pytest -q`, 40,67 s). AppTest raportuj oddzielnie od pomiaru przeglądarki. Nie dodano ani nie zbudowano indeksów PostgreSQL, nie zmieniono danych ani zamrożonych artefaktów badawczych.
