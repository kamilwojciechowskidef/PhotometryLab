# Indeks 009 — wdrożenie i odbiór 2C, 21.12.2026

Kontynuacja: [diagnostyka 2D bez 009 i plan izolowanej reprodukcji](CATALOGUE_DELTA_PATH_STAGE2D_2026-12-21.md).
Nie potwierdzono przyczyny ani reprodukcji błędu bez indeksu; aplikacji nie zmieniono.

**NO-GO dla końcowego odbioru. Wdrożenie wycofane.** Budowa, SQL i zgodność
danych przeszły, lecz Playwright wykrył pustą stronę po filtrowaniu TRILUX.
Zgodnie z warunkiem użytkownika wykonano kontrolowany rollback.
Stan końcowy `photolab_sql_restore`: migracje 001–008, brak indeksu i znacznika
009, zero nieprawidłowych indeksów; aplikacja i Caddy healthy.

## Preflight i wykonanie

Punkt odniesienia: `6c6f122cde4426901eb3f3e3f589a8e9f5dd29ef`,
`perf/final-optimization`. Użytkownik osobno zatwierdził docelowe DDL oraz
rollback. Potwierdzono PostgreSQL 19.0, właściwą bazę, migracje 001–008,
brak indeksu 009, importerów, konfliktujących blokad, długich transakcji
(próg 60 s) i transakcji przygotowanych. C: miało 239,464 GiB wolnego;
rezerwa operacyjna 2 GiB była spełniona. Brak slotów replikacji.
`maintenance_work_mem=64MB`, `max_parallel_maintenance_workers=2`;
nie zmieniano ustawień.

Wykonano niezmieniony [projekt 009](../database/proposals/009_catalogue_manufacturer_page.sql)
przez psql autocommit, z jawną nazwą bazy i tokenem zgody, bez BEGIN/-1.
`lock_timeout=5s`, `statement_timeout=30min`. Wszystkie odczyty porównawcze
używały `photolab_demo` z wymuszonym read-only. Połączenie właściciela
wykonało wyłącznie zatwierdzone DDL i obsługę znacznika migracji.

| Pomiar | Wynik |
|---|---:|
| CREATE INDEX CONCURRENTLY, czas polecenia | 25,591470 s |
| Cały proces psql wraz z obserwacją | 26,024 s |
| Rozmiar | 86 867 968 B = 82,844 MiB |
| Przyrost WAL, różnica LSN w oknie budowy | 78 695 320 B = 75,050 MiB |
| Wolne C: po budowie | 239,164 GiB |

WAL obejmuje cały klaster w tym oknie, także znacznik i ewentualne tło;
nie jest izolowanym licznikiem samego indeksu. Nie wykonywano ANALYZE.
Proces psql zakończył się kodem 0. Sprawdzono rzeczywistą pełną definicję:

```sql
CREATE INDEX photometries_manufacturer_file_id_idx
ON photolab.photometries USING btree
(lower(TRIM(BOTH FROM COALESCE((data ->> 'manufacturer'::text), ''::text))), file_id);
```

Oba klucze sprawdzono również osobno: dokładne wyrażenie i `file_id`;
B-tree, dwa klucze/kolumny, ASC, bez predykatu częściowego i unikalności.
`indisvalid/indisready/indislive=true`, migracje dokładnie 001–009.
ACL/RLS tabel nie zmieniły się. Rola demonstracyjna zachowała SELECT,
bez INSERT/UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER i uprawnień administracyjnych.

## SQL i zgodność — PASS

Pełna pierwsza strona: siedem kolumn, JOIN, dokładny producent,
`ORDER BY p.file_id`, `LIMIT 50 OFFSET 0`. Zwykły SELECT execute+fetch:
po pięć powtórzeń na otwartym połączeniu `photolab_demo`; EXPLAIN
`(ANALYZE, BUFFERS, FORMAT JSON)` oddzielnie. Bez cache wyników aplikacji,
opróżniania cache OS/PostgreSQL ani zmiany planera.

| Producent | SELECT mediana / maksimum [ms] | EXPLAIN [ms] |
|---|---:|---:|
| Gotham Architectural Lighting | 1,539 / 2,124 | 3,174 |
| COOPER STREETWORKS¹ | 3,449 / 4,402 | 5,693 |
| XAL | 5,420 / 6,706 | 5,185 |
| TRILUX | 11,628 / 13,312 | 15,566 |
| Soraa Inc. | 2,659 / 3,734 | 3,199 |

¹ `COOPER LIGHTING SOLUTIONS - STREETWORKS (FORMERLY EATON)`.
Wszystkie pięć planów użyło nowego Index Scan z Index Cond na producencie,
bez Sort; JOIN wykorzystywał `photometry_files_pkey`. Plany sprawdzano
rekurencyjnie. Cel SQL <0,3 s spełniony w każdej z 25 prób.

Pojedyncze pierwsze wywołania `list_catalogue`, wraz z nowym połączeniem
i pełną stroną, przed → po: Gotham **7,743 → 0,106 s**, COOPER
**36,796 → 0,090 s**, XAL **11,519 → 0,090 s**, TRILUX
**61,914 → 0,097 s**, Soraa **0,805 → 0,099 s**. To pomiary funkcji,
bez osobnego COUNT i renderowania; nie są pomiarami zimnego cache OS.

**19 przypadków przed/po: identyczne pełne wiersze, kolejność i liczności.**
Wyniki sprzed wdrożenia były również zgodne z zaakceptowanym pilotażem.
Zakres: pięciu producentów, druga strona Gotham/COOPER, pozytywny model
ARP100 (6 rekordów), literalne `%`, `_`, `\` w modelu i producencie,
puste/białe filtry, trim/wielkość liter, Unicode ŁÓDŹ oraz podciąg Soraa.
Liczności: 202 268 / 78 738 / 99 333 / 9 516 / 110; cały katalog
1 491 513. Specjalne znaki/Unicode dawały zgodne puste wyniki.
Nie wykonywano ponownego pełnego audytu magazynu ani backupu.

## Playwright na aktualnym Dockerze — odbiór przerwany

Edge 159.0.4402.72, prawdziwa przeglądarka, port 8501. Hashe `app.py`,
`catalogue_controls.py` i `database.py` w obrazie były identyczne jak
w checkoutcie. Bez zmian UI, obrazu, modeli i zabezpieczeń.
Sesja miała dwa pliki IES/LDT, działający lokalny ranking i załadowane ML.

Pomiar: zatwierdzenie wyboru → `script_finished`, stan idle i dwie klatki
renderowania. Pierwsze wybory nie miały cache strony tej sesji.
Ze względu na limit 500 producentów używano istniejącego pola wyszukiwania,
aby udostępnić daną nazwę w selectbox. Jego osobną interakcję mierzono
oddzielnie od zatwierdzenia producenta; nie wliczano jej do poniższej tabeli.

| Interakcja | Pojedynczy pomiar [s] |
|---|---:|
| Pierwszy wybór Gotham | 1,492 |
| Pierwszy wybór COOPER | 1,243 |
| Pierwszy wybór XAL | 1,229 |
| Zaznaczenie Gotham | 0,280 |
| Zaznaczenie COOPER | 0,255 |

To **nie są mediany ani pełny odbiór**: nie ukończono wymaganych pięciu
powtórzeń. Mediana/maksimum dwóch zaobserwowanych zaznaczeń wyniosły
0,267 / 0,280 s (n=2). Wstępne filtrowanie nazw trwało 0,641–0,699 s,
a otwarcie katalogu 2,271 s. Cały wieloetapowy przepływ z wyszukaniem nazwy
i czasem obsługi dropdownu nie jest równoważny pojedynczemu wyborowi.

Te działania użyły wyłącznie fragmentów, bez pełnego rerunu, komunikatów
generowania Plotly i wyjątków backendu. Następnie przy filtrze TRILUX
frontend zgłosił:

```text
Bad delta path index 10 (should be between [0, 9])
```

Potwierdzono `pageerror`, stack frontendu Streamlit, pusty body i brak
kontrolek. Początkowy komunikat sterownika „No option TRILUX” był skutkiem
tej awarii, a nie braku producenta w danych. Odczyt compact metadata
potwierdził etykiety TRILUX i TRILUX GmbH & Co. KG.

Zatrzymano odbiór i wykonano rollback. Nie ukończono prób Soraa/TRILUX,
ponownych wyborów producentów, dodawania do analizy ani zachowania wyboru
między stronami z 009. Nie deklaruje się spełnienia celów UI ani braku
regresji etapu 1 na podstawie tych niepełnych pomiarów.

## Rollback i stan końcowy

Wykonano zatwierdzony [rollback](../database/proposals/009_catalogue_manufacturer_page.rollback.sql)
przez psql autocommit: DROP INDEX CONCURRENTLY **22,745 ms**, cały proces
**0,181 s**, exit 0. Znacznik 009 usunięto dopiero po DROP.
Potwierdzono identyczność stanu ze sprzed wdrożenia: migracje 001–008,
definicje i valid/ready/live wszystkich wcześniejszych indeksów, ACL/RLS;
brak indeksu 009 i zero nieprawidłowych indeksów w `photolab`.
`photolab_demo` nadal read-only, efektywne uprawnienia zapisu do tabel: zero.

Po rollbacku minimalny scenariusz nowej sesji „otwarcie katalogu → filtr
TRILUX”, z oczekiwaniem na zakończenie fragmentu, przeszedł bez błędu
JavaScript (0,951 s). Nie odtworzono jednak całej wcześniejszej sekwencji.
**Nie rozstrzygnięto przyczyny ani związku przyczynowego z indeksem.**
SQL pozostawał poprawny; problem dotyczył ścieżek delta frontendu.
Nie naprawiano fragmentów ani UI poza zakresem zgody.

Smoke po rollbacku: dwie niezależne sesje, upload IES/LDT, izolowane eksporty
rankingu, ML i 16 wykresów — PASS. ML render: 0,374 s; aplikacja i Caddy
healthy. Regresja: **475 passed, 8 skipped**; pominięte testy wymagają
osobnej konfiguracji integracyjnej PostgreSQL.

**Bloker:** wyjaśnienie i usunięcie błędu delta path w osobnym etapie UI,
potem ponowny kontrolowany odbiór ≥5 prób wszystkich interakcji. SQL uzasadnia
indeks, ale obecny odbiór aplikacji nie pozwala pozostawić go wdrożonego.
Nie wykonano kolejnej budowy. Funnel nie został aktywowany.

Dowody lokalne poza Git: `deploy/private/deploy009-20261221.json`,
`deploy009-{build,rollback}-20261221.log`, `catalogue009-browser-20261221.json`,
`catalogue009-trilux-errors.json`, `catalogue009-trilux-after-rollback-completed.json`
i `catalogue009-restored-smoke-20261221.json`. Nieudane przygotowanie sterownika
i niepełne próby zachowano, nie zaliczając ich jako udanego odbioru.
