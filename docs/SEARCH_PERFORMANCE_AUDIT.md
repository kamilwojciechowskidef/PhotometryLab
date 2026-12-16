# Audyt ścieżek wyszukiwania Fourier i LSH

## Zakres i status dowodów

Dokument opisuje przepływ kodu na bazie `39cbc70` i zmiany diagnostyczne tego etapu. Nie wykonywano zapytań do PostgreSQL, migracji, pełnych benchmarków ani pełnej regresji. Profilowanie online wymaga późniejszego, uzgodnionego uruchomienia read-only z istniejącymi lokalnymi artefaktami.

Rozróżniamy trzy kategorie:

- **Potwierdzone z kodu** — operacja występuje w danej ścieżce; jej czas i koszt w danych rzeczywistych pozostają nieznane.
- **Hipoteza pomiarowa** — możliwe wąskie gardło wymagające profilu, planu zapytania lub A/B.
- **Wynik historyczny** — wcześniej zapisany pomiar z konkretnego środowiska; nie jest wynikiem tego audytu. Zestawienie i ograniczenia są w [PERFORMANCE.md](PERFORMANCE.md).

## Przepływ danych

### Fourier-PCA-32

1. `app.py` wybiera fotometrię wzorcową, wylicza klucz cache i odczytuje token rewizji katalogu.
2. `read_with_catalogue_revision` z [cache_control.py](../photolab/cache_control.py) odczytuje rewizję przed i po wyszukiwaniu; przy zmianie próbuje raz ponownie. UI osobno sprawdza stan manifestu, modelu i fragmentów.
3. `search` w [ml_catalogue_search.py](../photolab/ml_catalogue_search.py) buduje cechę wzorca, weryfikuje manifest i skróty modelu/katalogu, ładuje projekcję Fourier i przesiewa fragmenty indeksu.
4. Selekcja porównuje embeddingi partiami, sprawdza kompletność ID przez odczyt posortowanych ID z SQLite, pobiera metadane tylko dla konkurencyjnych kandydatów i stosuje wykluczenia produktu, fotometrii i digestu. Zwraca maksymalnie 2000 ID.
5. `_rank_database` pobiera kandydatów jednym zapytaniem PostgreSQL. Łączy pliki, JSONB fotometrii, cechy i dane produktu przez `LATERAL`; sprawdza zgodność z eksportem, odtwarza `Photometry`, interpoluje macierz, ponownie wylicza cechę i porównuje kandydatów obrotowo.
6. Wyniki są sortowane i ograniczane do top 50, a Streamlit buduje tabelę i wykresy.

### LSH

1. UI wybiera tę samą fotometrię wzorcową i sprawdza token rewizji.
2. `candidate_file_ids` w [indexing.py](../photolab/indexing.py) generuje cechę oraz osiem bucketów; jedno zapytanie wybiera pasujące ID, z opcjonalną drugą próbą do 20 000 wierszy przy niedostatecznej liczbie unikalnych kształtów.
3. `load_stored_photometries` pobiera fotometrie wybranego zbioru jednym `ANY(%s)` i deserializuje poprawne rekordy. `rank_catalogue` zgłasza błąd, jeśli odczyt nie jest kompletny.
4. `compare_many` oblicza dokładne wyniki, po czym cała pula jest sortowana i ograniczana do top 50.

W tych funkcjach nie ma zapytania PostgreSQL na każdy kandydujący plik. Potencjalny koszt `LATERAL JOIN` w Fourier zależy od planu wykonania i liczby kandydatów, nie oznacza osobnego połączenia sieciowego na wiersz.

## Wąskie gardła do sprawdzenia

| Priorytet | Mechanizm widoczny w kodzie | Pomiar potrzebny | Ryzyko optymalizacji |
|---|---|---|---|
| P0 | Fourier sprawdza integralność modelu, SQLite i fragmentów; selekcja skanuje wszystkie ID SQLite, choć embeddingi przetwarza partiami. `select_candidates`, `_verified_digest`. | Oddzielić czas hashy, skanu ID, mapowania chunków, dystansów i lookupów metadanych. Raportować liczbę ID i pamięć. | Pomijanie kontroli może zaakceptować niekompletny lub zmieniony indeks; globalne bufory ID zwiększają RAM liniowo. |
| P0 | Dokładne profilowanie dotychczasowe obejmuje wyszukiwanie łącznie. Zapytanie benchmarkowe zawiera pobranie danych, konwersję sterownika i ranking. | `--profile-stages` rozdziela dostępne granice Python/drivera; pełny pomiar online nadal wymagany. | Czasy zagnieżdżone łatwo podwójnie zsumować; skrypt raportuje czas własny i łączny osobno. |
| P1 | Fourier pobiera JSONB i wektor cechy dla maksymalnie 2000 kandydatów, a potem deserializuje, waliduje, interpoluje i ponownie generuje cechę. `database.py`, `_rank_database`. | Zmierzyć rozmiary/transfer, `execute`, pobieranie buforowanych wierszy, mapowanie, deserializację, interpolację i generowanie cech osobno. | Selektywne kolumny muszą zachować weryfikację SHA, jakości, produktu i cech; reprezentacja binarna może wymagać kontraktu lub schematu. |
| P1 | LSH liczy punktację ośmiu bucketów, sortuje wynik SQL i może ponowić pobranie przy duplikatach kształtu. `candidate_file_ids`; migracja 005 ma osobny indeks `(algorithm_version, bucket_n)` dla każdego pasma. | Zmierzyć liczbę surowych wierszy przed i po deduplikacji, oba czasy zapytań, plan `EXPLAIN (ANALYZE, BUFFERS)` w osobnym zatwierdzonym audycie. | Zmiana SQL/indeksów może zmienić skład lub kolejność puli; zmiany indeksów wymagają osobnej decyzji migracyjnej. |
| P1 | Zapytanie Fourier używa `LATERAL` do pobrania produktu dla każdego rekordu w wyniku. Jest indeks `zip_bundle_assets(photometry_file_id)`, lecz nie ma pomiaru planu w tym etapie. | Czas `execute` plus plan zapytania i liczniki pętli/węzłów dla realistycznej liczby kandydatów. `execute` nie jest czasem samego serwera. | Alternatywny join/agregacja może wybrać inną relację produktu przy wielu assetach; zachować `ORDER BY bundle_id LIMIT 1`. |
| P2 | UI sprawdza rewizję bazy przed i po odczycie oraz sygnaturę artefaktów; brak tokenu wyłącza reuse. `app.py`, `cache_control.py`, `artifact_state_signature`. | Oddzielić koszt sprawdzenia rewizji, odczytu sygnatur plików i ciepłego/zimnego rerunu UI. | Zbyt szeroki cache może zwrócić nieaktualne dane; `pg_current_wal_insert_lsn()` może unieważnić cache po niezwiązanym zapisie. |
| P2 | Pula wyników i macierze fotometrii są trzymane w pamięci na potrzeby dokładnego sortowania. `load_stored_photometries`, `_rank_database`, `compare_many`. | Working set procesu oraz liczby rekordów i bajtów etapami; porównać limity 2000/10 000 tylko w zatwierdzonym benchmarku. | Strumieniowanie lub top-k ogranicza pamięć, ale musi zachować remisy i stabilną kolejność; nie zmieniać polityki puli w tym audycie. |

## Warianty optymalizacji do późniejszego A/B

- **Mniej pracy przy walidacji Fourier:** osobno policzyć digest/vector i bucket-y LSH; selekcja Fourier używa obecnie digestu oraz wektora, a nie bucketów. Ominięcie bucketów może zmniejszyć obliczenia bez zmiany rankingu, ale wymaga testu identyczności cech.
- **Mniejszy transfer PostgreSQL:** zwrócić uwagę na kolumnę `photometries.data` JSONB. Psycopg binary result format może ograniczyć koszt konwersji tylko po pomiarze konkretnego loadera; binarna reprezentacja fotometrii w schemacie wymagałaby wersjonowanej migracji i jest większą zmianą kontraktu.
- **Partiowy/strumieniowy odczyt kandydatów:** LSH obecnie pobiera całą pulę w jednym `fetchall`; Fourier materializuje mapę rekordów i obiekty przed rankingiem. Partiowe przetwarzanie oraz dokładny top-k mogą obniżyć szczyt RAM, ale trzeba zachować pełną walidację, remisowanie i tę samą pulę.
- **Ponowne użycie macierzy:** Fourier już przekazuje interpolowane macierze do generowania cechy i `compare_many` w jednym wyszukiwaniu. Zmierz, czy LSH lub powtórne renderowanie UI ma opłacalny wspólny czas życia cache; trwały cache zwiększa RAM i ryzyko nieaktualności.
- **Zapytanie produktu:** porównać bieżący `LATERAL JOIN` z alternatywą dopiero po zachowaniu dokładnej reguły najniższego `bundle_id`; bez planu i danych nie zakładać, że dodatkowy indeks pomoże.

### Kolumny i indeksy

W zapytaniu Fourier kolumny `id`, `sha256`, `quality_status`, `schema_version`, `data`, `feature_digest`, `vector` i dane producenta/modelu są używane w walidacji lub rankingu. Obecnie nie wskazuję kolumny jako zbędnej bez osobnego dowodu kontraktu. LSH pobiera `file_id` i `feature_digest` dla selekcji, a następnie `file_id,data` do rankingu. Klucze główne istnieją dla plików, fotometrii i cech; feature buckets mają po jednym indeksie `(algorithm_version, bucket_n)`. Migracja 006 indeksuje `zip_bundle_assets.photometry_file_id`. Skuteczność indeksów, bitmap OR i planu `LATERAL` pozostaje hipotezą do pomiaru.

## Instrumentacja

Runner `scripts/performance_search.py` zachowuje dotychczasowe argumenty i JSON. Dodanie `--profile-stages` włącza per-zapytanie profile oraz agregaty mediany, p95 i maksimum; `--profile-summary` drukuje dziesięć najdroższych etapów. Bez flagi profilowania nie są instalowane wrappery funkcji, a punkty czasowe w kodzie używają współdzielonego `nullcontext`.

Profil rozróżnia czas łączny i własny zagnieżdżonych etapów. Czasy własne nie dublują mierzonych dzieci; czasów łącznych nie należy sumować. Raport obejmuje połączenia i instrukcje PostgreSQL/SQLite, liczbę pobranych wierszy, liczbę kandydatów, wywołania etapów, SHA checkoutu, wersje środowiska i peak working set, jeśli system go udostępnia.

`cursor.execute` psycopg może obejmować wykonanie serwera, transfer sieciowy, buforowanie oraz dekodowanie danych przez sterownik. `fetchall` zwykle mierzy pobranie wierszy z bufora klienta i utworzenie listy. Profil nie przypisuje czasu `execute` wyłącznie PostgreSQL. Kalibracja narzutu instrumentacji wymaga późniejszego porównania identycznych wejść z profilowaniem włączonym i wyłączonym; raport jawnie oznacza ten narzut jako nierozdzielony.

Runner nadal wymusza `default_transaction_read_only=on` i sprawdza `SHOW transaction_read_only`. Tryb nie wykonuje migracji. Przy starszym checkoutcie bez punktów profilowania szczegółowość ogranicza się do dostępnych granic funkcji i proxy SQL, bez błędu nieznanego argumentu `profile`.

## Reprodukcja po zgodzie na pomiar

Uruchamiać dopiero po zakończeniu odtwarzania, na tych samych ID, indeksie, modelu, limitach i środowisku. Przykład nie zawiera lokalnych ścieżek ani identyfikatorów:

```powershell
python scripts/performance_search.py --checkout <checkout> --env-file <lokalny-env> --query-ids <lokalny-json-id> --mode fourier --index <lokalny-indeks> --fourier <lokalny-model> --output <lokalny-raport.json> --profile-stages --profile-summary
python scripts/performance_search.py --checkout <checkout> --env-file <lokalny-env> --query-ids <lokalny-json-id> --mode lsh --max-candidates 10000 --output <lokalny-raport.json> --profile-stages --profile-summary
```

Raporty z ID zapytań i danych z bazy pozostają lokalne i nie należy ich publikować. Najpierw porównać wyniki/digesty bez profilowania, potem profilować każdy wariant szeregowo. Pełny pomiar UI powinien dodatkowo uwzględnić tokeny rewizji, kontrolę artefaktów, konwersję tabeli i renderowanie; runner mierzy silnik oraz osobny odczyt wzorca, nie przeglądarkę.

## Kolejne etapy

1. **P0:** uruchomić lekkie testy profilowania/proxy; po zakończeniu odtwarzania wykonać profil na ustalonym małym read-only zestawie, a następnie reprezentatywnym zestawie Fourier i LSH.
2. **P1:** na podstawie profilu rozstrzygnąć koszt walidacji cech, transferu JSONB, planu `LATERAL` oraz odczytu/unikalności bucketów. Dopiero potem przygotować osobne warianty A/B zachowujące identyczne pule i dokładny ranking.
3. **P2:** ocenić przepływ UI, cache i pamięć oraz ewentualne przechowywanie gotowych macierzy. Zmiany schematu PostgreSQL lub indeksów wymagają odrębnego planu, pomiaru i zgody; migracji 008 nie dotyczy ten audyt.
