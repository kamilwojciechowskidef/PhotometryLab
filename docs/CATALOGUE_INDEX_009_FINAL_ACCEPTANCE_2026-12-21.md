# Końcowy odbiór katalogu — etap 2F, 21.12.2026

**PASS. Indeks 009 pozostawiono na `photolab_sql_restore`; etap optymalizacji
katalogu zamknięty.** Odbiór dotyczy obecnego kodu i zaobserwowanych przebiegów.
Nie ustalono przyczyny wcześniejszego błędu delta path i nie deklaruje się
jego naprawienia. Aplikacji, modeli i zabezpieczeń nie zmieniano.

## Wdrożenie i integralność

Punkt odniesienia `d892c80`, gałąź `perf/final-optimization`. Użytkownik
zatwierdził ponowne docelowe DDL i rollback w razie awarii. Krótki preflight
potwierdził właściwą bazę, migracje 001–008, brak 009, importerów, długich
transakcji i konfliktujących blokad oraz ponad 238 GiB wolnego na C:.
PostgreSQL 19.0, Streamlit 1.68.0, aktualny obraz aplikacji jak w 2E.

Wykonano niezmieniony [projekt 009](../database/proposals/009_catalogue_manufacturer_page.sql)
przez psql autocommit, z jawną nazwą bazy i tokenem zgody, bez BEGIN/-1.
`lock_timeout=5s`, `statement_timeout=30min`. CREATE INDEX CONCURRENTLY trwało
**13,394386 s**, cały proces psql 14,008 s, exit 0. Rozmiar:
**86 867 968 B = 82,844 MiB**. Przyrost WAL klastra w oknie budowy:
**78 686 984 B** (obejmuje także znacznik i ewentualne tło).

Zweryfikowana pełna definicja:

```sql
CREATE INDEX photometries_manufacturer_file_id_idx
ON photolab.photometries USING btree
(lower(TRIM(BOTH FROM COALESCE((data ->> 'manufacturer'::text), ''::text))), file_id);
```

Sprawdzono osobno oba klucze, metodę B-tree, ASC, brak unikalności/predykatu,
`indisvalid/indisready/indislive=true`, migracje dokładnie 001–009 i zero
nieprawidłowych indeksów. Istniejące indeksy, ACL/RLS i uprawnienia roli demo
pozostały identyczne. `photolab_demo` zachowuje SELECT i brak praw zapisu
oraz administracyjnych. Nie były potrzebne nowe granty ani ANALYZE.

Przed DDL powiązano zamrożony wynik 19 przypadków z aktualną bazą jednym
pełnym uporządkowanym strumieniem siedmiu kolumn katalogu: 360 371 359 bajtów,
SHA-256 `2dbfec03431bbef86418af417ebf132c0724f939dfaad026d10f7dfd6b0f9b89`.
To zgodny digest wszystkich 1 491 513 rekordów katalogu; strumienia nie
zapisywano jako eksportu. Sprawdzono odpowiadające filtrom liczniki 008.
Ich suma obejmuje tylko niepustych producentów (1 490 347), zgodnie z migracją;
nie porównuje się jej do liczności całego katalogu. Pierwsze błędne założenie
sterownika o tych sumach zatrzymało próbę przed DDL; raport zachowano.

Po budowie ponownie wykonano **wszystkie 19 przypadków przez rolę demo,
read-only**: pełne wiersze, kolejność i liczności były identyczne. Zakres:
pięciu producentów, strony 1/2 Gotham i COOPER, pozytywny model ARP100,
literalne `%`, `_`, `\`, puste/białe wartości, wielkość liter/trim, Unicode
i podciąg Soraa. Nie zmieniano filtrów, JOIN, sortowania ani paginacji.

## SQL i pełne interakcje przeglądarkowe

SQL: execute+fetch pierwszych 50 pełnych wierszy, po pięć powtórzeń na
otwartym połączeniu `photolab_demo`, read-only, bez cache wyników aplikacji.
EXPLAIN ANALYZE BUFFERS mierzono osobno; wszystkie pięć planów użyło 009.
Ich Execution Time wyniosło 1,390 / 3,220 / 2,952 / 9,351 / 2,040 ms.

Przeglądarka: sprawdzony sterownik 2E, Edge 159.0.4402.72, docelowy port
8501. Zatwierdzenie kontrolki → zakończenie odpowiedniego przebiegu, idle
i dwie klatki renderowania. Dla pierwszych wyborów utworzono pięć nowych
kontekstów, z rotacją kolejności producentów: każda dokładna strona była
odczytywana pierwszy raz w danej sesji. Cache OS/PostgreSQL nie opróżniano.
Wyszukanie nazwy producenta jest osobną interakcją poprzedzającą dropdown.

| Producent | SQL mediana / maksimum [ms], n=5 | Pierwszy wybór UI mediana / maksimum [s], n=5 |
|---|---:|---:|
| Gotham Architectural Lighting | 0,788 / 1,205 | 0,827 / 1,117 |
| COOPER STREETWORKS¹ | 1,938 / 2,273 | 0,797 / 0,927 |
| XAL | 2,753 / 2,944 | 0,651 / 0,796 |
| TRILUX | 7,757 / 7,803 | 0,610 / 1,045 |
| Soraa Inc. | 1,510 / 1,597 | 0,812 / 1,027 |

¹ `COOPER LIGHTING SOLUTIONS - STREETWORKS (FORMERLY EATON)`.

Łącznie **25 pierwszych wyborów**: mediana 0,767 s, maksimum 1,117 s.
Ponowne wybory: **0,345 / 0,562 s** (mediana/maksimum, n=16).
Zaznaczenia opraw: **0,158 / 0,162 s** (n=3).
Wszystkie obserwacje spełniły odpowiednio 0,3 s SQL, 2 s UI i 0,5 s zaznaczeń.

Główna sesja wykonała **54 kolejne interakcje** z aktywnym ML/rankingiem:
producentów, filtry modelu, strony, zaznaczenia, dodanie trzech opraw
i usunięcie jednej. Łącznie z drugą sesją i czterema dodatkowymi kontekstami
zapisano **99 interakcji katalogowych**.
**Zero pageerror, delta path errors, wyjątków backendu i pustych ekranów.**
Wybór zachował się między stronami i filtrami. Eksporty ML/rankingu po
przeglądaniu pozostały identyczne, a po dodaniu obejmowały rozszerzony zestaw.
Druga jednocześnie otwarta sesja nie odziedziczyła wyborów DB ani uploadów.

Dokładnie dwa pełne reruny głównej sesji wynikały z dodania/usunięcia zestawu.
Pozostałe interakcje katalogowe wykonały fragmenty bez ponownego Plotly.
Zmiany stron: mediana/maksimum 0,450/0,647 s (n=3); dodanie 1,141 s,
usunięcie 0,782 s. **Filtr modelu osobno:** pozytywny filtr 3,172 s,
wyczyszczenie 0,407 s. Zgodnie z zakresem nie podlega celowi 2 s.

## Zerowe odczyty, regresja i stan końcowy

Liczniki sprawdzono w osobnym chwilowym klonie na 8502: ten sam obraz,
ta sama docelowa baza i rola read-only, zachowane oryginalne kontrole
entrypointu i zabezpieczenia. Instancja 8501 nie była instrumentowana,
restartowana ani rekonfigurowana; wszystkie powyższe pomiary UI pochodzą z niej.

Pięć zaznaczeń katalogu w przebiegu profilowanym: **0 SQL, 0 odczytów źródeł
i fotometrii, 0 predykcji, weryfikacji reprezentantów i Plotly**.
Zachowano absolutne liczniki przed/po, różnice i surowy log. Klon oraz jego
sieć usunięto. Nie doliczano profilowanych czasów do tabeli odbioru.

Pełna regresja przed/po: **475 passed, 8 skipped**. Pominięte testy wymagają
osobnej konfiguracji integracyjnej PostgreSQL; nie kierowano ich zapisów na
bazę docelową. Testy używały prywatnego `--basetemp` w workspace.

Końcowy odczyt potwierdził poprawny 009 i znacznik, identyczne wcześniejsze
indeksy i ACL/RLS, zachowane uprawnienia read-only oraz **healthy aplikacji
i Caddy**. ID, obraz i czas startu kontenera 8501 nie zmieniły się.
Tailscale Funnel: **No serve config**. Nie wykonywano backupów, zmian modeli,
metod fotometrycznych, zabezpieczeń ani dodatkowych optymalizacji.

**Decyzja: PASS, pozostawić 009 i zamknąć optymalizację katalogu.** Rollback
nie był potrzebny; sprawdzony projekt cofnięcia pozostaje dostępny.
Nie deklaruje się przyczyny ani naprawienia wcześniejszego błędu 2C.

Dowody lokalne poza Git: `deploy/private/stage2f-summary-20261221.json`
z sumami SHA-256, `stage2f-deploy-20261221.json`,
`stage2f-browser-final-acceptance.json`, `stage2f-browser-profile.json`,
`stage2f-raw-counters.jsonl`, `stage2f-final-check.json`, logi psql i pytest.
Sterowniki `stage2f_deploy.py`, `stage2f_browser.py`,
`stage2f_profile_browser.py` pozostają prywatne. Do Git trafia dokumentacja.
