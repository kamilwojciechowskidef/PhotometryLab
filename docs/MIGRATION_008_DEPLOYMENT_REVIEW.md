# Przygotowanie wdrożenia migracji 008

Preflight read-only dla checkoutu `925c3c55a6e41ce6ea8f3945baee86f24020d0c8`: baza `photolab_sql_restore`, PostgreSQL 19.0, użytkownik `postgres`, migracje 001–007 obecne, 008 i tabela metadanych nieobecne. Szacunkowo 1 493 510 fotometrii, relacja z indeksami 16 985 743 360 B, baza 37 GB. Uprawnienia CREATE w schemacie, TRIGGER i własność tabeli potwierdzone. Nie było innych sesji w bazie ani blokad fotometrii; widoczność procesów importera ogranicza system operacyjny. W chwili sprawdzenia nie znaleziono procesu Python ani pg_dump. Wolne miejsce: C: 408 085 954 560 B, E: 539 876 343 808 B.

Nie potwierdzono aktualnej kopii PostgreSQL ani jej próbnego odtworzenia. Manifest `local-final-backup-20261212` obejmuje artefakty ML i nie dowodzi istnienia backupu bazy. Przeszukano katalog projektu pod kątem typowych rozszerzeń kopii; kopia może znajdować się poza nim. Koszt nowego `pg_dump -Fc`: pełny odczyt bazy, do oszacowania zależnie od kompresji i obciążenia; rozmiar i czas nie zostały zmierzone. Zarezerwować co najmniej 37 GB na kopię i dodatkowe 37 GB na bazę próbną, plus zapas na indeksy, WAL i wzrost; rozmiar logicznego eksportu może przekroczyć rozmiar bazy. Odtworzenie jest technicznie możliwe po potwierdzeniu dostępności zgodnych `pg_dump` i `pg_restore`, miejsca, uprawnień CREATE DATABASE, kompletności ról i prywatnego archiwum plików. Jest niezweryfikowane, dopóki odtworzenie i kontrola nie zakończą się sukcesem.

## Sekwencja po osobnej zgodzie

**Aktualizacja 19.12.2026:** historyczna decyzja NO-GO w tym dokumencie została zastąpiona po zabezpieczeniu danych, zgodzie użytkownika i poprawnym wdrożeniu 008 na bazie docelowej. Aktualny wynik: [odbiór migracji](MIGRATION_008_TARGET_ACCEPTANCE_2026-12-19.md). Poniższe kroki i wcześniejszy preflight pozostają zapisem historycznym; nie zlecają ponownego backupu ani migracji.

1. Potwierdź docelowy `DATABASE_URL` bez ujawniania hasła, okno serwisowe, brak importerów i aktywnych zapisów. Wykonaj aktualny backup przez `pg_dump -Fc` do nowej ścieżki bez nadpisywania; zapisz czas, rozmiar i SHA-256. Zweryfikuj `pg_restore --list` i odtwórz do osobnej bazy testowej; sprawdź migracje, liczności, kontrolę spójności oraz dostępność archiwum plików. Sprawdź wolne miejsce ponownie.
2. Uruchom `.venv\Scripts\python.exe -m photolab.database --preflight-manufacturer-search`. Potwierdź nazwę bazy, brak 008, brak konfliktujących blokad i uprawnienia; zatrzymaj wdrożenie przy niezgodności.
3. Przed migracją zapisz wynik i czas `list_catalogue_manufacturers` dla pustego hasła oraz kilku ustalonych filtrów, w tym `%`, `_` i backslash, z limitem 500. Zachowaj pełne listy lokalnie i ich digesty; powtórz identyczny odczyt po migracji. Mierz pierwszy i kolejne odczyty, podając, że cache systemu nie jest kontrolowany.
4. W zatwierdzonym oknie uruchom `.venv\Scripts\python.exe -m photolab.database --allow-manufacturer-search-backfill`. Polecenie obejmuje także inne oczekujące migracje, więc przed uruchomieniem potwierdź ich listę. Monitoruj blokady i czas; `lock_timeout = 5s` ogranicza jedynie oczekiwanie na blokadę, nie czas skanowania ani całej migracji.
5. Wykonaj zapytanie `mismatches` z [instrukcji migracji](MANUFACTURER_SEARCH_MIGRATION.md): musi wynieść zero. Porównaj pełne listy, kolejność i digesty z kroku 3; sprawdź odczyt UI oraz import w uzgodnionym zakresie. Nie uznawaj migracji za odebraną przy jakiejkolwiek rozbieżności.
6. W razie błędu zatrzymaj zapisy i aplikację, zbierz logi oraz sprawdź stan transakcji. Po zakończonym wdrożeniu rollback wykonaj plikiem `database/rollback/008_manufacturer_search_values.sql` zgodnie z instrukcją, potwierdź brak tabeli i znacznika oraz powrót starego odczytu. Backup odtwarzaj tylko według osobnej procedury i decyzji operatora.

Trigger porządkuje blokady par w obrębie pojedynczego wiersza. Transakcje wielowierszowe mogą uzyskać blokady w różnej kolejności między wierszami i nadal wywołać deadlock; PostgreSQL wycofa jedną transakcję. Importer musi obsłużyć błąd `40P01` przez ponowienie całej transakcji po ograniczonym opóźnieniu lub zgłosić go operatorowi. Nie zakładaj automatycznego retry bez potwierdzenia implementacji.

## Checklista odbioru

- [ ] Zatwierdzony cel, okno i osobna zgoda na migrację.
- [ ] Aktualny backup i udane próbne odtworzenie, role i archiwum plików.
- [ ] Miejsce i uprawnienia sprawdzone ponownie, importery zatrzymane.
- [ ] Preflight bez konfliktów, 008 wykonana, `mismatches = 0`.
- [ ] Wyniki producentów przed/po identyczne; czasy oraz UI zapisane.
- [ ] Rollback i osoby dyżurne przygotowane; brak błędów w logach.
- [ ] Cele Fourier i LSH jawnie zaakceptowane jako niespełnione albo odłożenie wydania.

## Proponowany opis PR do main

**Tytuł:** Optymalizacja odczytu katalogu i kontrolowane wdrożenie metadanych producentów

Zmiany ograniczają ponowne odczyty i pracę UI oraz przygotowują transakcyjnie utrzymywaną tabelę distinct producentów. Migracja 008 jest opcjonalna i wymaga preflightu oraz jawnej zgody na pełny backfill. Zachowano filtry, pule kandydatów, ranking i modele. Testy regresji oraz izolowane testy PostgreSQL opisuje [raport odbioru](OPTIMIZATION_ACCEPTANCE.md). Wydanie wymaga potwierdzonego backupu, próbnego odtworzenia, osobnej zgody na migrację i kontroli liczników. Fourier i LSH nadal przekraczają docelowe p95.

**Decyzja: NO-GO** do czasu potwierdzenia aktualnej kopii i próbnego odtworzenia oraz osobnej zgody na wdrożenie. Nie wykonano migracji ani merge.
