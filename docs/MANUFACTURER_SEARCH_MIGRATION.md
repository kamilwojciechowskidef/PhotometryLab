# Wdrożenie migracji 008: indeks producentów

## Zakres i zgoda

**Stan docelowy 19.12.2026:** po jawnej zgodzie wykonano migrację 008 na `photolab_sql_restore`, `mismatches=0`. Wyniki i czasy: [odbiór wdrożenia](MIGRATION_008_TARGET_ACCEPTANCE_2026-12-19.md). Procedura poniżej dotyczy nowych środowisk; nie wykonuj ponownie backfillu na już zmigrowanej bazie.

Migracja tworzy małą tabelę distinct metadanych, wykonuje pełny backfill `photolab.photometries` i dodaje triggery aktualizujące liczniki. Blokuje zapisy do tabeli źródłowej podczas backfillu. W pomiarze lokalnym grupowanie około 1,49 mln rekordów trwało 57,5 s; rzeczywisty czas zależy od obciążenia i dysku. Nie uruchamiaj jej na bazie produkcyjnej ani demonstracyjnej bez osobnej zgody, kopii zapasowej i okna serwisowego.

Zwykłe `python -m photolab.database` celowo pomija migrację 008. Jawna flaga `--allow-manufacturer-search-backfill` stanowi zgodę operatora na blokadę i pełny skan. `lock_timeout` wynosi 5 s; jeśli migracja nie uzyska wymaganej blokady, transakcja kończy się błędem i cofa wszystkie jej zmiany.

## Preflight

Uruchom z katalogu repozytorium i sprawdź nazwę bazy, przybliżony rozmiar tabeli oraz liczbę aktywnych blokad konfliktujących. Preflight używa `pg_class.reltuples` i `pg_total_relation_size`, nie skanuje danych fotometrii:

```powershell
.venv\Scripts\python.exe -m photolab.database --preflight-manufacturer-search
```

Sprawdź, czy wdrożenie ma zatwierdzone okno, kopię zapasową oraz brak długich transakcji zapisujących do `photometries`. Nie kontynuuj, jeśli tabela metadanych istnieje bez znacznika migracji lub znacznik istnieje bez tabeli — preflight przerwie działanie w takim stanie.

## Wdrożenie

Uruchom wyłącznie po zatwierdzeniu zmian na wskazanej bazie:

```powershell
.venv\Scripts\python.exe -m photolab.database --allow-manufacturer-search-backfill
```

Polecenie drukuje preflight, po czym wykonuje wszystkie oczekujące migracje, w tym 008. Monitoruj czas blokady, obciążenie i log PostgreSQL. Po błędzie sprawdź przyczynę; nie zwiększaj `lock_timeout` w ciemno. Po udanym wdrożeniu standardowe uruchomienie nie powtarza backfillu.

## Kontrola spójności

Poniższe zapytanie powinno zwrócić zero. Porównuje każdą parę, wartość licznika i brakujące/dodatkowe wiersze z aktualnym źródłem:

```sql
WITH expected AS (
    SELECT trim(data->>'manufacturer') AS display_name,
           lower(data->>'manufacturer') AS search_value,
           count(*)::bigint AS source_count
    FROM photolab.photometries
    WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
    GROUP BY 1, 2
), differences AS (
    (SELECT * FROM expected
     EXCEPT
     SELECT display_name, search_value, source_count
     FROM photolab.manufacturer_search_values)
    UNION ALL
    (SELECT display_name, search_value, source_count
     FROM photolab.manufacturer_search_values
     EXCEPT
     SELECT * FROM expected)
)
SELECT count(*) AS mismatches FROM differences;
```

Sprawdź również katalog przez aplikację dla pustego hasła i zwykłych wyszukiwań. `strpos` zachowuje literalne znaczenie `%`, `_` i backslash. Trigger blokuje `TRUNCATE`; opróżnianie źródła należy wykonać przez `DELETE`, aby liczniki pozostały spójne.

## Rollback

Zatrzymaj aplikację/importery lub skieruj je na wersję aplikacji, która nie odczytuje tabeli metadanych. Przed poleceniem ustaw `DATABASE_URL` w sesji PowerShell z zatwierdzonego źródła sekretów; nie wpisuj jego wartości do historii terminala. Wykonaj transakcyjnie:

```powershell
psql "$env:DATABASE_URL" -v ON_ERROR_STOP=1 -f database/rollback/008_manufacturer_search_values.sql
```

Rollback usuwa oba triggery, funkcje, tabelę i znacznik `008`. Następnie sprawdź, że `to_regclass('photolab.manufacturer_search_values')` zwraca `NULL`. Stary odczyt producentów działa jako fallback, lecz ponownie skanuje tabelę źródłową. Nie usuwaj rozszerzeń ani innych obiektów PostgreSQL — migracja 008 ich nie tworzy.
