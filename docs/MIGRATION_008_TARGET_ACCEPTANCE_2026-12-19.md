# Odbiór migracji 008 na bazie docelowej — 19.12.2026

Po jawnej zgodzie użytkownika wdrożono wyłącznie `008` na `photolab_sql_restore` z checkoutu `e579946`. Kontener aplikacji był zatrzymany. Preflight potwierdził migracje 001–007, brak tabeli i znacznika 008, brak innych sesji bazy, znanych procesów importu/reprocessingu oraz blokad źródła. Nie wykonywano nowych backupów, restore, inwentaryzacji magazynu ani zmian artefaktów badawczych.

Zastosowano istniejący runner `apply_migrations` z listą zawierającą tylko `database/migrations/008_manufacturer_search_values.sql` i jawnym `allow_manufacturer_search_backfill=True`. DDL, backfill, triggery oraz znacznik wersji zostały zatwierdzone jedną transakcją. Migracja trwała **46,62 s**. `lock_timeout=5s` ograniczał czekanie na blokadę, nie czas backfillu. Nie zmieniano implementacji migracji.

Kontrola po wdrożeniu:

- `mismatches = 0`: porównanie grupowania źródła z tabelą metadanych w obu kierunkach, łącznie z licznikami.
- 745 wierszy metadanych zgodnych z pełną migawką producentów sprzed migracji.
- Pełne listy bez limitu, kolejność i 10 filtrów identyczne; uwzględniono pusty filtr, spacje, wielkość liter, `%`, `_`, backslash, znaki polskie i `İ` oraz brak wyniku.
- Publiczne API odczytu przez rolę demo dało zgodne wyniki dla tych filtrów z limitami 1/50/500.
- Nadano wyłącznie `GRANT SELECT ON photolab.manufacturer_search_values TO photolab_demo`. Efektywne prawa INSERT/UPDATE/DELETE/TRUNCATE/TRIGGER pozostają nieobecne.
- Kontener uruchomiono ponownie; healthcheck `healthy`.

## Pomiar przed i po

| Operacja | Przed | Po |
|---|---:|---:|
| Pierwsze otwarcie katalogu w Edge | 36,553 s | 2,155 s |
| Katalog — ciepła mediana, 3 odczyty | 0,973 s | 0,916 s |
| Lista producentów, pierwszy odczyt API | 17,876 s | 0,058 s |
| Producenci — ciepła mediana, 3 odczyty API | 17,677 s | 0,044 s |

Przed i po użyto tej samej aplikacji, konfiguracji Docker i roli demo. Kontener restartowano przed pierwszym pomiarem w każdej serii. Mierzono otwarcie katalogu od kliknięcia do gotowego widoku; czas API zawiera zestawienie połączenia i odczyt do 500 wyników. Odczyty API nastąpiły po pomiarze UI. Nie opróżniano cache systemu ani PostgreSQL; „pierwszy” nie oznacza fizycznie zimnego dysku. Trzy ciepłe próbki służą kontroli odbiorowej, nie estymacji p95. Raport i pełne listy źródłowe są prywatne: `deploy/private/migration008-results.json`, `migration008-baseline-data.json`.

## Smoke test i decyzja odbiorowa

Testy migracji i kontrolek producentów: **13 passed**. Po wznowieniu kontenera rzeczywisty smoke w Edge potwierdził dwa niezależne zestawy IES/LDT, eksporty, 16 wykresów, podgląd JSON i grafiki oraz wyszukiwanie i zapisane predykcje. Czasy jednego przebiegu: LSH **3,12 s**, Fourier **15,90 s**, pokazanie ML **0,91 s**; to kontrola działania po restarcie, nie nowy benchmark wydajności ani p95. Prywatny raport: `deploy/private/migration008-browser-smoke.json`. Nie zmieniano silników wyszukiwania ani modeli.

**GO dla migracji 008 i lokalnej aplikacji.** Brak blokera spójności lub uprawnień. Cel latencji Fourier oraz ciepłego UI nie jest deklarowany jako osiągnięty; te ograniczenia pozostają niezależne od poprawności migracji. Tunel nadal wyłączony.

## Rollback i dalsze utrzymanie

Nie wykryto rozbieżności, więc rollback nie był potrzebny. Przed uruchomieniem przygotowano wykonanie `database/rollback/008_manufacturer_search_values.sql` przy niezgodności po zatwierdzeniu migracji. Rollback usuwa wyłącznie obiekty 008 i znacznik wersji; aplikacja wraca do wolniejszego odczytu źródła. Błąd podczas samej migracji wycofuje jej transakcję.

Triggery utrzymują liczniki po INSERT/UPDATE/DELETE; TRUNCATE jest jawnie blokowany. Transakcje wielowierszowe nadal mogą wywołać deadlock; klient zapisujący musi obsłużyć wycofanie i ponowienie całej transakcji. Rola demonstracyjna nie zapisuje danych. Publicznego tunelu nie uruchomiono; nie wykonano merge.
