# Odbiór końcowy optymalizacji warstwy danych

## Zakres zmian

- Migracja 008 blokuje zapisy do fotometrii na czas spójnego backfillu, ma `lock_timeout` 5 s i utrzymuje liczniki producentów triggerem w tej samej transakcji co INSERT, UPDATE i DELETE.
- Trigger blokuje starą i nową parę advisory lockami w stabilnej kolejności, a wiersz licznika blokuje przez `SELECT ... FOR UPDATE`. Usunięcie ostatniego źródła usuwa wiersz metadanych. `TRUNCATE photolab.photometries` jest jawnie blokowany, bo nie uruchamia triggera wierszowego.
- Zwykłe `python -m photolab.database` pomija migrację 008. Wymaga ona jawnej flagi `--allow-manufacturer-search-backfill`; `--preflight-manufacturer-search` wykonuje wyłącznie odczyty i nie skanuje źródłowych JSON-ów.
- `list_catalogue_manufacturers` korzysta po migracji z kompaktowej tabeli, a przed migracją zachowuje dotychczasowe zapytanie. Utrata tokenu WAL nie zmusza do skanu głównej tabeli po wdrożeniu 008.
- Raport benchmarku EXPLAIN przechodzi rekurencyjnie wszystkie węzły planu. Nie dodano indeksów dodatkowych do tabeli producentów.

## Rzeczywiste testy PostgreSQL

Osiem testów integracyjnych wykonało migrację na każdorazowo tworzonej i usuwanej bazie testowej, zbudowanej na podstawie `template1`. Nie kopiowano głównej bazy i nie zmieniano istniejącej bazy demonstracyjnej ani głównej.

- **8/8 testów integracyjnych zaliczone** (`tests/test_manufacturer_search_postgres_integration.py`, 18,09 s).
- Pełna pula porównania źródła z tabelą metadanych zwróciła **0 rozbieżności** liczników. Wyniki starego i nowego zapytania były identyczne dla pustego wyszukiwania, zwykłych nazw, spacji, `%`, `_`, backslash i braku trafień.
- Sprawdzono duplikat importu `ON CONFLICT DO NOTHING`, reprocessing bez zmiany producenta, zmianę nazwy, DELETE do zera oraz rollback transakcji fotometrii.
- Równoległy INSERT i DELETE ścigały się o ostatnią referencję tej samej pary; liczniki po obu transakcjach zgadzały się ze źródłem. Dwa równoległe UPDATE zmieniały producentów w przeciwnych kierunkach; oba zakończyły się bez deadlocku i liczniki pozostały zgodne.
- Próba TRUNCATE została odrzucona triggerem. Rollback migracji usunął obiekty i znacznik 008; ponowne wdrożenie odtworzyło zgodny stan.
- Przy trzymanej blokadzie zapisu migracja przekroczyła limit oczekiwania 5 s, zakończyła się błędem i pozostawiła brak tabeli oraz znacznika migracji. Po zwolnieniu blokady wdrożenie zakończyło się poprawnie.
- Brak tokenu rewizji WAL nadal zwracał producentów przez tabelę kompaktową. Test preflight potwierdził bazę, przybliżony rozmiar tabeli, stan migracji i konfliktujące blokady.

Pełna regresja: **398 testów zaliczonych, 8 pominiętych** (`pytest -q`, 35,01 s). Pominięte testy to opt-in integracja PostgreSQL; wszystkie **8 zaliczono** osobno z `PHOTOLAB_TEST_DATABASE_URL` wskazującym lokalny PostgreSQL (18,09 s). Zestaw docelowy dla zmian warstwy danych miał 47 zaliczonych testów (18,43 s). Reprodukcję opisuje [instrukcja migracji 008](MANUFACTURER_SEARCH_MIGRATION.md).

## Wydajność i ograniczenia

Poprzedni pomiar źródłowy bez migracji wykazał 17,646 s dla zimnego pustego wyszukiwania producentów. Na odtworzonej tabeli 745 distinct par wariant z samym kluczem podstawowym zajmował 168 KiB łącznie, a ciepły odczyt miał medianę 0,647 ms; B-tree i GIN trigram nie poprawiły czasu ani nie zostały użyte w planie. Wcześniejszy pomiar grupowania około 1,49 mln źródłowych rekordów trwał 57,470 s. Są to pomiary lokalne; nie obiecują czasu wdrożenia na innej maszynie.

Wyniki Fourier i LSH pozostają jak w [raporcie wydajności](PERFORMANCE.md): pełny czas Fourier p95 9,545 s, LSH 14,381 s. Cele <3 s i <5 s nie są spełnione. Ciepła responsywność AppTest spełniała poprzedni cel <0,5 s; AppTest nie jest pomiarem przeglądarki. W tym etapie nie wykonywano kolejnych szerokich benchmarków ani zmian rankingu, modeli, indeksów badawczych, puli kandydatów lub danych.

## Decyzja i warunki wydania

Kod jest przygotowany do kontrolowanego wdrożenia, ale odbiór wydania na istniejącej bazie pozostaje **warunkowy**. Migracji nie uruchomiono na bazie demonstracyjnej ani głównej. Cel producentów wymaga najpierw osobnej zgody na migrację, kopii zapasowej, okna serwisowego i kontroli spójności wynikiem `mismatches = 0`. Jeśli warunki nie są spełnione, aplikacja zachowuje zgodny odczyt źródłowy, lecz jego zimny czas pozostaje powolny.

Nie osiągnięto celów Fourier i LSH. Nie należy deklarować zgodności z tymi progami dla wydania; wymagają osobnego zakresu optymalizacji i walidacji badawczej.
