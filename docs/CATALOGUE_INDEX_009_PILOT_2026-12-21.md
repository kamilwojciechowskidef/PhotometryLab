# Pilotaż indeksu 009 — 21.12.2026

**Późniejszy etap 2C:** [wdrożenie docelowe wycofano po błędzie frontendu](CATALOGUE_INDEX_009_DEPLOYMENT_2026-12-21.md).
Poniższy PASS dotyczy pilotażu SQL; końcowy odbiór aplikacji ma NO-GO.

**GO do kontrolowanego wdrożenia po osobnej zgodzie użytkownika.** Pilotaż
i rollback zakończono pomyślnie. Na `photolab_sql_restore` nie wykonano DDL;
na bazie testowej przywrócono stan bez 009. Cel SQL pierwszej strony <0,3 s
osiągnięto dla wszystkich pięciu producentów. Czas interakcji Docker/UI
pozostaje do odbioru po ewentualnym wdrożeniu docelowym.

## Zakres i preflight

Punkt odniesienia: `8e8d6bc604837015c68794b204001a702f1b3057`, gałąź
`perf/final-optimization`, PostgreSQL 19.0/Windows. Wykorzystano istniejącą
`photolab_restore_check_20261219_008`. Jej przeznaczenie potwierdzono lokalnym
manifestem `E:\PhotometryLab-backup-20261219-008\manifest.json`: udane
odtworzenie i wcześniejsza próba 008 wskazują tę samą bazę. Nie tworzono
nowej bazy, backupu ani kopii magazynu.

Przed DDL potwierdzono osobny OID bazy testowej, zgodność kodowania UTF-8,
kolacji i ctype `Polish_Poland.1250`, schematu oraz funkcji ze źródłem,
migracje dokładnie 001–008 i brak indeksu 009. Brak importerów, innych
klientów i konfliktujących blokad w bazie testowej oraz transakcji
przygotowanych. Uprawnienia właściciela wystarczały do budowy indeksu.
Wszystkie odczyty porównawcze wymuszały tryb read-only; jedynie połączenie
DDL do jawnie wskazanej bazy testowej mogło wykonywać zapis.

Dokładne liczności wszystkich 11 tabel były zgodne ze źródłem, m.in.:

| Tabela | Rekordy |
|---|---:|
| photometry_files | 1 551 720 |
| photometries | 1 491 513 |
| feature_sets | 1 486 853 |
| zip_bundle_assets | 4 291 205 |
| zip_product_bundles | 1 372 918 |
| manufacturer_search_values | 745 |

Potwierdzono również statusy jakości, pełny uporządkowany strumień siedmiu
kolumn katalogu, zapisane digesty cech oraz deterministyczną próbę pełnego
JSON fotometrii. Szczegóły zakresu porównań podano niżej.

## Budowa i stan indeksu

Wykonano niezmieniony [projekt 009](../database/proposals/009_catalogue_manufacturer_page.sql)
przez `psql` w autocommit, z jawnym `approved_database` i
`approve_009=CREATE_CATALOGUE_INDEX_009`. `lock_timeout=5s`,
`statement_timeout=30min`. Nie używano standardowego runnera migracji,
`BEGIN` ani `psql -1`. CREATE INDEX CONCURRENTLY nie jest atomowe ze
wstawieniem znacznika migracji; po awarii trzeba sprawdzić oba stany.
`lock_timeout` ogranicza oczekiwanie na blokadę, nie czas całej budowy.

Rzeczywista pełna definicja z `pg_get_indexdef`:

```sql
CREATE INDEX photometries_manufacturer_file_id_idx
ON photolab.photometries USING btree
(lower(TRIM(BOTH FROM COALESCE((data ->> 'manufacturer'::text), ''::text))), file_id);
```

Sprawdzono pełną definicję oraz oba klucze osobno: dokładne wyrażenie
producenta i `file_id`, B-tree, ASC, brak predykatu częściowego i brak
unikalności, dwa klucze i dwie kolumny. `indisvalid`, `indisready`,
`indislive` były `true`; migracje wynosiły dokładnie 001–009.
Nie wykonywano ANALYZE: plany już wykorzystywały nowy indeks.

| Pomiar | Wynik |
|---|---:|
| CREATE INDEX CONCURRENTLY, czas polecenia psql | 12,447525 s |
| Cały proces psql, wraz z kontrolami i obserwacją | 14,007 s |
| Rzeczywisty rozmiar indeksu | 86 867 968 B = 82,844 MiB |
| Przyrost WAL w oknie budowy, różnica LSN | 78 691 520 B = 75,046 MiB |
| Wolne C: przed / po budowie / po rollbacku | 239,847 / 239,547 / 239,628 GiB |

WAL jest pomiarem całego klastra w oknie budowy, obejmuje znacznik migracji
i ewentualną pracę tła; nie jest izolowanym licznikiem samego indeksu.
Zmiana wolnego miejsca także nie jest wyłącznie rozmiarem indeksu.

## EXPLAIN i rzeczywiste czasy SQL

To samo zapytanie `list_catalogue`, pełne siedem kolumn, JOIN, dokładny
producent, `ORDER BY p.file_id`, `LIMIT 50 OFFSET 0`. EXPLAIN
`(ANALYZE, BUFFERS, FORMAT JSON)` mierzono osobno od zwykłego SELECT.
Węzły planów sprawdzano rekurencyjnie. Nie opróżniano cache OS/PostgreSQL.

| Producent | Liczność | EXPLAIN przed [ms] | EXPLAIN z 009 [ms] | SELECT z 009, mediana / maksimum [ms] |
|---|---:|---:|---:|---:|
| Gotham Architectural Lighting | 202 268 | 2 287,600 | 1,513 | 0,709 / 0,863 |
| COOPER STREETWORKS¹ | 78 738 | 10 640,984 | 2,997 | 1,888 / 10,770 |
| XAL | 99 333 | 9 687,619 | 3,428 | 2,850 / 3,293 |
| TRILUX | 9 516 | 18 622,020 | 9,454 | 7,477 / 8,022 |
| Soraa Inc. | 110 | 268,844 | 1,863 | 1,558 / 1,891 |

¹ Pełny filtr: `COOPER LIGHTING SOLUTIONS - STREETWORKS (FORMERLY EATON)`.
Mediana/maksimum: po pięć kolejnych execute+fetch na otwartym połączeniu,
bez cache wyników aplikacji, łącznie 25 próbek. Przed indeksowaniem plan
skanował `photometries_pkey` i odrzucał wiersze po wyliczeniu JSONB.
Po budowie wszystkie pięć planów użyło nowego Index Scan z `Index Cond`
producenta, JOIN przez `photometry_files_pkey`, bez Sort. Odczyty/hity
shared_buffers w korzeniu planu po budowie: Gotham 60/651, COOPER 121/1209,
XAL 59/1018, TRILUX 170/1309, Soraa 46/1293; nie sumowano rodziców i dzieci.

Pierwsze wywołanie funkcji po budowie, z nowym połączeniem i pobraniem
pełnej strony, trwało odpowiednio **0,042 / 0,154 / 0,043 / 0,050 / 0,042 s**.
Przed budową: **2,353 / 10,931 / 9,713 / 17,547 / 0,375 s**.
Pomiar nie obejmuje osobnego COUNT, renderowania ani przeglądarki.
Pierwszy odczyt po budowie nie oznacza zimnego cache systemowego.

## Zgodność i rollback

**19 przypadków przed/po: identyczne pełne wiersze, kolejność i liczności.**
Obejmują pięciu producentów, drugą stronę Gotham i COOPER, pozytywny filtr
modelu `ARP100` dla Soraa (6 rekordów), literalne `%`, `_`, `\` w filtrach
modelu i producenta, puste/białe wartości, zmianę wielkości liter i trim,
Unicode `ŁÓDŹ` oraz wyszukiwanie podciągu `Soraa` (526 zamiast 110 dla
dokładnego `Soraa Inc.`). Testy znaków specjalnych/Unicode zwróciły zero
trafień; nie są dowodem zachowania na nieistniejących dodatnich przykładach.

Dodatkowo, źródło i test przed budową oraz test po budowie i rollbacku
miały identyczny SHA-256 pełnego strumienia siedmiu kolumn katalogu,
uporządkowanego po ID, dla wszystkich 1 491 513 rekordów:
`2dbfec03431bbef86418af417ebf132c0724f939dfaad026d10f7dfd6b0f9b89`.
Strumień COPY BINARY miał 360 371 359 bajtów; nie zapisywano eksportu.
Próba 248 pełnych JSON (pierwsze/ostatnie 50 i ID podzielne przez 10007)
również pozostała identyczna. To nie jest porównanie pełnego JSON wszystkich
fotometrii. Zgodność strumienia zapisanych digestów cech, wersji algorytmu,
wymiarów i obrotu potwierdzono ponownie po rollbacku; nie przeliczano cech.

Wykonano [rollback](../database/proposals/009_catalogue_manufacturer_page.rollback.sql)
z `DROP INDEX CONCURRENTLY` i usunięciem znacznika 009. Polecenie DROP:
15,961 ms; cały proces psql: 2,006 s, exit 0. Potwierdzono:

- brak indeksu i znacznika 009, migracje dokładnie 001–008;
- identyczne wcześniejsze definicje i stany indeksów, ACL oraz RLS;
- zero nieprawidłowych indeksów w schemacie `photolab`;
- przywrócone dokładne liczności wszystkich 11 tabel oraz digesty;
- zgodne strony i liczności Gotham/COOPER, powrót wcześniejszych planów;
- osobno: brak indeksu i znacznika 009 na `photolab_sql_restore`.

Kontrola braku innych klientów raz zatrzymała sterownik przed DDL z powodu
własnego dodatkowego SELECT read-only. Po zakończeniu odczytu wznowiono
checkpoint, zachowując wyniki; budowę i rollback wykonano po jednym razie.

Regresja na niezmienionym kodzie: **475 passed, 8 skipped** (17,00 s).
Pominięte testy wymagają osobnej konfiguracji integracyjnej PostgreSQL;
rzeczywisty pilotaż opisany powyżej wykonano niezależnie od nich.

## Decyzja i ograniczenia

**GO dla 009 po osobnej akceptacji wdrożenia docelowego.** Wystarcza jeden
indeks z projektu; nie uzasadniono dodatkowych struktur ani zmian aplikacji.
Przed produkcyjnym DDL trzeba ponowić krótki preflight z
[procedury etapu 2](CATALOGUE_FIRST_PAGE_STAGE2_2026-12-20.md), a po nim
sprawdzić pełną definicję/oba klucze, stany indeksu, znacznik, zgodność
wyników i czas interakcji na aktualnym Dockerze. Pamiętać o usunięciu
ewentualnego INVALID indeksu po nieudanej budowie przed ponowieniem.

Baza testowa była nieaktywna, z odtworzoną fizyczną strukturą tabeli
(łącznie 11,04 GiB wobec 15,82 GiB na źródle). Czas budowy/WAL na bazie
docelowej może się różnić. Nie mierzono narzutu zapisów/importu ani wpływu
na HOT; dodatkowy B-tree wymaga utrzymania przy zmianach danych.
Odczyty testowe wykonywał właściciel w read-only; nie zmieniano grantów
ani DSN aplikacji. Nie wykonano odbioru Docker/UI na indeksie testowym.
Brak zgody na docelowe DDL pozostaje warunkiem wstrzymującym wdrożenie.

Lokalne dowody poza Git: `deploy/private/pilot009-preflight-20261221.json`,
`pilot009-run-20261221.json`, `pilot009-final-check-20261221.json` oraz logi
`pilot009-{build,rollback}-20261221.log`. Nie zawierają nowych backupów;
raporty z rekordami i ścieżkami pozostają prywatne. Nie zmieniano aplikacji,
modeli, algorytmów, zabezpieczeń ani konfiguracji Funnel.
