# Pierwsza strona katalogu — etap 2, 20.12.2026

**Aktualny stan: [PASS końcowego etapu 2F](CATALOGUE_INDEX_009_FINAL_ACCEPTANCE_2026-12-21.md),
009 wdrożony i pozostawiony na bazie docelowej.** Poniżej historyczna diagnoza
i procedura wymagająca jawnej zgody.

Aktualizacja 21.12: [pilotaż 009 na istniejącej bazie izolowanej](CATALOGUE_INDEX_009_PILOT_2026-12-21.md)
zakończył się PASS wraz z rollbackiem. Poniżej historyczna diagnoza i projekt;
na bazie docelowej późniejsze [wdrożenie 2C wycofano po błędzie frontendu](CATALOGUE_INDEX_009_DEPLOYMENT_2026-12-21.md).

**Rekomendacja: jeden indeks B-tree (dokładne wyrażenie producenta, file_id).**
To projekt 009 do osobnej akceptacji. Nie wykonano DDL, zapisów danych,
backupu ani zmian kodu aplikacji, architektury etapu 1, modeli lub UI.
Punkt odniesienia i kod działającej aplikacji: `6f9b301`.

## Metoda

PostgreSQL 19.0/Windows, baza docelowa, rola `photolab_demo`, wymuszone
`default_transaction_read_only=on`, limit pojedynczego SELECT 90 s.
Pełne EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) i A/B zapisano lokalnie w
`deploy/private/catalogue-stage2-plans-20261220.json` (poza Git).
Skanowano rekurencyjnie wszystkie węzły planu. Bufory poniżej dotyczą
korzenia planu; nie sumowano nakładających się liczników rodzica i dzieci.
Shared read oznacza wczytanie do shared_buffers, nie dowód odczytu SSD
z pominięciem cache systemu. `track_io_timing=off`; nie zmieniano ustawień
bazy i nie przypisuje się osobnych milisekund CPU/dekompresji/I/O.

Brak opróżniania cache OS/PostgreSQL. EXPLAIN i zwykłe SELECT mierzono
oddzielnie. A/B: po trzy przebiegi każdej wersji, z odwracaniem kolejności.
Sprawdzano identyczność wszystkich siedmiu kolumn, kolejności i SHA-256
wyników w każdym z 18 SELECT. Nie ograniczano puli ani pól metadanych.
CTE z przeniesieniem LIMIT dopuszczono tylko przy zweryfikowanym FK i braku
RLS na tabeli dołączanej; tego wariantu nie wdrożono do aplikacji.

## Zapytanie i istniejące indeksy

`list_catalogue`, photolab/database.py:375, dla wybranego producenta:

```sql
SELECT p.file_id, p.data->>'filename', p.data->>'manufacturer',
       p.data->>'luminaire', p.data->>'format', f.sha256,
       p.data->>'catalogue_number'
FROM photolab.photometries p
JOIN photolab.photometry_files f ON f.id = p.file_id
WHERE lower(trim(coalesce(p.data->>'manufacturer', ''))) = lower($1)
ORDER BY p.file_id LIMIT $2 OFFSET $3;
```

Brakujący producent, trim, PostgreSQL lower i parametry pozostają bez zmian.
Opcjonalny model używa `strpos(lower(concat_ws(...)), lower($n)) > 0`, a wariant
niedokładnego producenta używa strpos na lower surowej wartości. Te predykaty
nie są równoważne dokładnemu producentowi i nie uzyskują ogólnej obietnicy 2 s.

Istnieją: photometries_pkey(file_id), photometry_files_pkey(id), unikatowy
photometry_files_sha256_key(sha256), indeksy file_aliases i PK tabeli 008.
Nie ma indeksu na wyrażeniu producenta. PK tabeli 008 przyspiesza wybór nazw
i liczenie, lecz nie mapuje producenta na file_id. Indeks SHA nie pomaga
w tym filtrze; JOIN już korzysta z właściwego PK.

## Rzeczywiste plany

Wszystkie pięć oryginalnych planów:

```text
Limit (50)
  Nested Loop
    Index Scan photometries_pkey on photometries p
      Filter: lower(TRIM(BOTH FROM COALESCE(data->>'manufacturer',''))) = lower($1)
    Index Scan photometry_files_pkey on photometry_files f
      Index Cond: id = p.file_id; actual loops = 50
```

Filtr producenta jest **Filter, nie Index Cond**. Nie występuje Sort:
PK dostarcza kolejność, ale musi odrzucać wcześniejsze rekordy innych marek.

| Producent | Pełna liczność z 008 | Execution Time [s] | Odrzucone rekordy p | Root shared hit / read [bloki 8 KiB] |
|---|---:|---:|---:|---:|
| Gotham | 202 268 | 2,198 | 232 958 | 691 545 / 164 611 |
| COOPER STREETWORKS | 78 738 | 10,565 | 841 944 | 2 327 630 / 884 538 |
| XAL | 99 333 | 9,145 | 678 109 | 1 985 549 / 789 491 |
| TRILUX | 9 516 | 17,521 | 1 397 605 | 3 689 412 / 1 436 881 |
| Soraa Inc. | 110 | 0,272 | 30 796 | 97 772 / 17 175 |

Gotham: pierwszy wiersz skanu p dopiero po 2196,579 ms; zakończenie tego
skanu 2196,923 ms. JOIN f: średnio 0,005 ms × 50 pętli. COOPER: pierwszy
wiersz po 10555,924 ms, koniec skanu 10561,710 ms; JOIN f 0,009 ms × 50.
Dominują przejście po prefiksie PK i filtrowanie JSONB, nie JOIN czy odbiór
50 wynikowych wierszy. Sama liczność producenta nie przewiduje czasu:
istotne jest rozmieszczenie jego rekordów w kolejności file_id.

Estymacja pełnej liczby trafień wynosiła stale 7468 (około 0,5% reltuples),
mimo bardzo różnych rzeczywistych liczności. Nie ma statystyk tego wyrażenia
w użytecznym indeksie. Tabela ma dokładnie 1 491 513 rekordów; reltuples
szacowało 1 493 510. Tabela z TOAST: 15,76 GiB, sam TOAST: 14,41 GiB,
istniejące indeksy tabeli: 59,66 MiB. Nie przenoszono pełnego JSONB do Pythona.

## A/B bez DDL — zwykły SELECT, mediana / maksimum [s]

| Producent | Oryginał | MATERIALIZED CTE: najpierw 50 ID | ORDER BY (file_id + 0): skan równoległy + top-N |
|---|---:|---:|---:|
| Gotham | 2,138 / 2,197 | 2,136 / 2,163 | 7,505 / 7,548 |
| COOPER | 10,688 / 10,827 | 10,708 / 10,824 | 7,455 / 7,582 |

CTE nadal filtruje ten sam prefiks PK, dodając 50 ponownych odczytów p.
Różnice są na poziomie szumu. Wariant +0 zachowuje kolejność bigint bez
zmiany wartości; usuwa możliwość wykorzystania kolejności PK i daje
Parallel Seq Scan → Sort → Gather Merge → Nested Loop → Limit.
Przyspiesza COOPER o około 30%, ale pogarsza Gotham około 3,5 raza i nadal
nie mieści się w 2 s. Nie wdrożono heurystyki zależnej od nazwy producenta
ani globalnych zmian planera. Nie znaleziono skutecznej uniwersalnej poprawki
bez DDL dla badanego zapytania.

## SQL a pozostałe koszty interakcji

Osobny instrumentowany AppTest w niezmienionym obrazie Docker, nowe filtry
w sesji, read-only. Liczniki dotyczą jednego przebiegu, nie różnych pomiarów:

| Producent | Cały AppTest [s] | Execute SQL + fetch [s] | Łączenie [s] | Reszta serwera/frameworka [s] |
|---|---:|---:|---:|---:|
| Gotham | 2,931 | 2,234 | 0,647 | 0,050 |
| COOPER | 11,568 | 10,964 | 0,554 | 0,050 |

Po 10 wywołań SQL na pierwszy filtr, w tym kontrole rewizji i liczność;
fetch buforowanych wartości poniżej 0,1 ms. Nie zmieniano architektury ani
liczby kontroli etapu 1. AppTest **nie mierzy przeglądarki**. Ostatnie wyniki
Playwright etapu 1: 3,116 / 12,527 s; nie odejmuje się od nich czasów z innego
przebiegu w celu rzekomo dokładnego wyliczenia renderowania/network.

Usunięcie skanu pozostawia około 0,60–0,70 s zmierzonego narzutu serwera
poza SQL. Indeks powinien zmienić skan setek tysięcy rekordów w seek i odczyt
50 pozycji. Oczekiwane SQL rzędu dziesiątek/setek ms i interakcja około
0,8–1,5 s są **hipotezą, nie wynikiem pomiaru indeksu**. Cel ≤2 s wymaga
odbioru Playwright po zatwierdzonej budowie; obecnie nie jest spełniony.

## Minimalny indeks i projekt 009

```sql
CREATE INDEX CONCURRENTLY photometries_manufacturer_file_id_idx
ON photolab.photometries USING btree
((lower(trim(coalesce(data->>'manufacturer', '')))), file_id);
```

| Wariant | Ocena |
|---|---|
| Istniejące PK / przepisanie SQL | Zmierzone; nie rozwiązują skanu producenta. |
| B-tree tylko na wyrażeniu | Mniejszy dzięki deduplikacji, orientacyjnie 10–20 MiB; nie zapewnia ORDER BY file_id. Dla dużego producenta nadal może wymagać pobrania/sortowania wielu trafień lub wyboru starego PK. |
| B-tree (wyrażenie, file_id) | **Rekomendowany jeden indeks**: równość na pierwszym kluczu i żądana kolejność na drugim. Oryginalny SQL nie wymaga zmiany. |

Bez INCLUDE(data), dodatkowych indeksów i tabel metadanych. Maksymalna
zmierzona długość znormalizowanej nazwy w 008: 79 bajtów, ważona średnia
26,80 bajtu. Estymacja: około 52 bajtów wpisu z line pointer, /0,9 fillfactor
× 1 491 513 daje około 82 MiB; przyjąć **80–120 MiB**, operacyjnie do 160 MiB.
To szacunek struktury, nie zmierzony rozmiar. Deduplikacja pierwszego wariantu
również nie została zmierzona przez budowę indeksu.

Budowa CONCURRENTLY wykonuje dwa skany i oczekuje na odpowiednie transakcje.
Pełny skan w zmierzonym planie top-N trwał 7–14 s, ale nie jest benchmarkiem
budowy B-tree. Planować orientacyjnie **2–10 minut pracy plus oczekiwania**;
czas może być dłuższy przy zimnym I/O lub długich transakcjach. Obecne
maintenance_work_mem=64MB i max_parallel_maintenance_workers=2; możliwe
pliki sortowania na dysku. Nie zmieniano tych ustawień.

Rezerwa operacyjna: co najmniej 2 GiB na indeks, sortowanie i dodatkowy WAL,
powiększona o normalny ruch i retencję WAL. To nie jest ścisły limit szczytu.
Odczyt wolnego miejsca: C około 242 GiB, E około 462 GiB; dane i domyślne
tabele tymczasowe PostgreSQL znajdują się na C, więc sama przestrzeń E
nie jest rezerwą tego indeksu. Nie kopiować bazy.

INSERT i zmiany data/file_id dodają utrzymanie jednego B-tree, generują WAL
i przyszłą pracę VACUUM. Zmiany całego JSONB mogą utracić HOT także przy
niezmienionym producencie; szczególnie dotyczy to reprocessingu. DELETE
pozostawia dodatkowe martwe wpisy do sprzątnięcia. **Narzutów zapisu nie
zmierzono**, ponieważ zapisów danych nie dopuszczono w tym etapie.

CONCURRENTLY nie blokuje zwykłego INSERT/UPDATE/DELETE jak zwykłe CREATE
INDEX, ale konkuruje o zasoby i blokadę ShareUpdateExclusive, m.in. z inną
budową indeksu/VACUUM/ANALYZE/DDL. lock_timeout=5s ogranicza oczekiwanie na
blokadę, nie czas skanowania. statement_timeout=30min jest administracyjnym
limitem całego polecenia, nie prognozą. Anulowanie może pozostawić INVALID
index, który należy jawnie sprawdzić i usunąć przed ponowieniem. Procedura
nie jest atomową transakcją; CONCURRENTLY nie działa wewnątrz BEGIN.

## Procedura po osobnej zgodzie — teraz NIE wykonywać

Projekt: [009](../database/proposals/009_catalogue_manufacturer_page.sql),
[rollback](../database/proposals/009_catalogue_manufacturer_page.rollback.sql).
Pliki są celowo poza database/migrations: standardowe python -m
photolab.database nie może ich uruchomić. Wymagają psql autocommit, dokładnej
nazwy bazy, jawnego tokenu zgody i połączenia właściciela z read_only=off.
Nie używać roli photolab_demo, --single-transaction ani ogólnego runnera.

1. Najpierw osobna zgoda i próba na zatwierdzonej bazie izolowanej. Nie
   wykonano tutaj żadnej budowy indeksu, także w bazie izolowanej.
2. Ponowić krótki preflight: właściwa baza/rola, migracje 001–008, brak
   istniejącej nazwy indeksu, importerów/reprocessingu, długich transakcji,
   konfliktujących blokad; wolne miejsce, lokalizacja WAL/temp i retencja.
3. Uruchomić projekt tylko po zgodzie, z chronionym hasłem pobieranym przez
   psql interaktywnie lub prywatny pgpass; bez URI z hasłem w argumentach:

```powershell
# NIE URUCHOMIONO. Przykład wyłącznie po osobnej zgodzie na bazę docelową.
& 'C:\Program Files\PostgreSQL\19\bin\psql.exe' -X -h 127.0.0.1 -U postgres -W `
  -d photolab_sql_restore -v approved_database=photolab_sql_restore `
  -v approve_009=CREATE_CATALOGUE_INDEX_009 `
  -f database/proposals/009_catalogue_manufacturer_page.sql
```

4. Monitorować pg_stat_progress_create_index i blokady. Po budowie sprawdzić
   indisvalid/indisready/indislive, pg_get_indexdef i rozmiar; dopiero poprawny
   indeks uprawnia do znacznika 009 (projekt robi to w tej kolejności).
   Ocenić ANALYZE w zatwierdzonym oknie dla statystyk nowego wyrażenia;
   nie wykonywano go w obecnym etapie.
5. Powtórzyć EXPLAIN i te same SELECT/digesty dla stron/filtrów, w tym
   pustych wartości i znaków specjalnych. Oczekiwać Index Cond na wyrażeniu
   producenta i kolejności file_id bez Sort. Ograniczony model nadal może
   wymagać przejścia po wielu rekordach producenta; duży OFFSET nie jest
   obietnicą stałego czasu. Zachować rolę read-only i działające RLS.
6. Nowa sesja/odświeżenie cache oraz Playwright: pierwszy wybór Gotham/COOPER,
   ≥5 powtórzeń, latencja ≤2 s; regresja ciepłych interakcji etapu 1.
7. Przy niezgodności/regresji sprawdzić definicję indeksu, następnie wykonać
   chroniony rollback z approve_009=DROP_CATALOGUE_INDEX_009 i tą samą
   approved_database. DROP INDEX CONCURRENTLY usuwa wyłącznie ten indeks;
   po sukcesie usuwany jest znacznik 009. Aplikacja nie wymaga cofania kodu,
   wraca poprzedni plan/czas. Przerwane DROP również wymaga inspekcji stanu.

Nie zmienia się filtrów, JOIN, sortowania, paginacji, pełnych wierszy ani
uprawnień. Indeks nie wymaga nowych grantów dla aplikacji. Nie jest indeksem
badawczym Fourier/LSH. Brak pomiaru z faktycznie zbudowanym indeksem pozostaje
warunkiem odbioru przed jego wdrożeniem na bazie docelowej.

## Odtwarzanie i testy

```powershell
# Prywatny plik DSN roli demonstracyjnej; ścieżka nie zawiera hasła.
.venv\Scripts\python.exe scripts/profile_catalogue_page.py `
  --url-file '<prywatny-plik-DSN>' --host 127.0.0.1 `
  --iterations 3 --output deploy/private/catalogue-stage2-plans.json
.venv\Scripts\python.exe -m pytest -q
```

Runner wymusza read-only i zapisuje rzeczywisty SHA checkoutu, hash modułu
bazy/runnera, rolę, wersję PostgreSQL, pełne plany i digesty A/B. Surowe plany
i AppTest: deploy/private/catalogue-stage2-plans-20261220.json oraz
catalogue-stage2-ui-costs.jsonl. **475 passed, 8 skipped**; pominięte testy
wymagają zewnętrznej testowej konfiguracji PostgreSQL. Projekt DDL nie został
sprawdzony wykonaniem; testy chronią jego wyłączenie z automatycznych migracji
i wymaganie jawnej zgody. Cel ≤2 s nie jest jeszcze odebrany.

Podstawa zachowania CREATE INDEX CONCURRENTLY i indeksów wielokolumnowych:
[PostgreSQL 19 CREATE INDEX](https://www.postgresql.org/docs/19/sql-createindex.html),
[blokady](https://www.postgresql.org/docs/19/explicit-locking.html).
