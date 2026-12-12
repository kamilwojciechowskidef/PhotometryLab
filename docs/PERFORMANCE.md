# Optymalizacja wydajności aplikacji

Gałąź `perf/application-optimization`, punkt odniesienia `5773ae4` (`main` przed zmianami). Pomiary wykonano 12 grudnia 2026 r. na lokalnej bazie PostgreSQL w trybie read-only i lokalnym zamrożonym indeksie Fourier-PCA-32. Pełna baza zawierała 1 551 720 plików, 1 491 513 rekordów fotometrii i 1 486 853 aktualne cechy; indeks Fourier miał 441 413 kształtów i 167 899 136 B. Szczegóły zapytań i identyfikatory próby pozostały w ignorowanym katalogu `benchmark/perf-baseline/`; nie dołączono danych ani artefaktów do repozytorium.

## Wyniki

| Operacja | Przed | Po | Zmiana | Cel |
|---|---:|---:|---:|---|
| Lista katalogu, pusty filtr, 50 rekordów | mediana 0,086 s | mediana 0,037 s | 2,3× szybciej | katalog <2 s |
| Liczebność katalogu, pusty filtr | mediana 19,553 s | mediana 0,260 s | 75× szybciej | katalog <2 s |
| Lista producentów, 500 opcji | mediana 18,648 s | mediana 14,905 s | 1,25× szybciej | katalog <2 s |
| Fourier-PCA-32, 20 zapytań, 2 000 kandydatów | mediana 5,044 s; p95 5,611 s | mediana 3,170 s; p95 3,606 s | 1,59× mediana; 1,56× p95 | <3 s |
| LSH pełny przepływ, 5 zapytań | brak kontrolowanego pomiaru bazowego | mediana 2,924 s; p95 5,553 s | — | <5 s |
| Główna strona Streamlit, bez bazy, AppTest | brak porównywalnego pomiaru | pierwsze uruchomienie 1,609 s; ciepłe odświeżenia mediana 0,035 s, p95 0,037 s | — | zwykła interakcja <0,5 s; gotowy wynik <0,5 s |

Fourier po zmianie spełnia cel mediany, ale p95 przekracza 3 s. Czas LSH zależy silnie od rozmiaru puli (3 947–8 135 rekordów w tej próbie); dwa z pięciu zapytań przekroczyły 5 s. Zestaw LSH jest pomiarem po zmianie, bez porównywalnego przebiegu bazowego. Aplikacyjny pomiar AppTest nie obejmuje prawdziwej przeglądarki, transferu sieciowego ani wolnego startu Streamlit.

### Pamięć i poprawność

Windows zgłosił szczytowy working set procesu Fourier równy 637 587 456 B (608 MiB) po zmianie; wcześniejszy przebieg wyniósł 584 990 720 B (558 MiB), różnica około +9%. To working set procesu, nie izolowany pomiar RSS; przebiegi nie miały w pełni kontrolowanego obciążenia systemu, więc różnicę pamięci traktuj orientacyjnie.

Na 20 identycznych zapytaniach Fourier porównano pełne top-10: identyfikatory i kolejność, RMSE, cosinus oraz obrót C były identyczne bitowo (maksymalna różnica RMSE i cosinusa 0). Testy `compare_many` dodatkowo porównują metryki i remisy z dotychczasową funkcją skalarną. Nie zmieniono modeli, predykcji klastrów ani punktacji Isolation Forest; ten etap nie przeliczał osobnej migawki tych wyjść. Kontrole aktualnej fotometrii, cech, jakości, SHA-256 indeksu, wykluczenia i deterministyczne sortowanie wyszukiwania pozostają aktywne.

## Zmiany i ustalone wąskie gardła

- Zapytania katalogowe pomijają warunki dla pustych filtrów; liczebność katalogu nie łączy już tabeli plików, gdy liczy rekordy fotometrii.
- Główna przeglądarka katalogu jest ładowana po wybraniu opcji. Parsowanie plików przesłanych przez użytkownika i raport jakości są przechowywane w ograniczonym cache sesji (do 16 wpisów, klucz: nazwa i SHA-256). Gotowe wyniki wyszukiwania są przechowywane w stanie sesji i tracą ważność po zmianie wejścia, ustawień, migawek bazy, cache katalogu albo stanu plików artefaktów.
- W rankingu fotometrycznym macierz próbki, wagi i wspólne parametry referencji są używane ponownie; dozwolone obroty C są liczone partiami z zachowaniem reguł remisów.
- Wyszukiwanie Fourier buforuje potwierdzone skróty według stanu pliku, pobiera metadane SQLite w większych partiach i łączy odczyt/aktualność rekordów w jedno zapytanie do PostgreSQL. Zmiana pliku wymusza ponowne hashowanie; bieżąca fotometria i wektory cech nadal są weryfikowane przed rankingiem.
- Profil wcześniejszego Fourier wskazał koszt walidacji/odczytu kandydatów, pętli porównań, wielokrotnych odczytów SQLite i ponownego hashowania. Profil po zmianie pokazuje, że samo dokładne porównanie nadal dominuje. Profil LSH wskazał koszt budowy próbek kształtu i dokładnych porównań większej puli.
- Lista producentów nadal wykonuje długi skan. Nie dodano indeksów ani migracji, zgodnie z ograniczeniem projektu. EXPLAIN liczebności po zmianie wskazał równoległy skan indeksu klucza głównego z czasem 254,607 ms; przed zmianą plan złączenia zużył 18 935,776 ms. Odczyty planów wykonano z sesji read-only.

## Odtwarzanie

Uruchamiaj polecenia z katalogu repozytorium. Lokalna konfiguracja `.env`, baza, indeks oraz model Fouriera nie są częścią Git. Nie ustawiaj nowych indeksów ani nie uruchamiaj migracji do benchmarku.

```powershell
.venv\Scripts\python.exe -m photolab.database_benchmark --samples 20 --max-candidates 10000 --output benchmark\database
.venv\Scripts\python.exe -m pytest -q
```

Pomiary katalogu używają trzy razy tych samych metod `list_catalogue`, `count_catalogue` i `list_catalogue_manufacturers`, z pustymi filtrami dla listy/liczebności i limitem 50 dla listy. Osobny skrypt pomiarowy odczytał plany przez `EXPLAIN (ANALYZE, BUFFERS)` przy `default_transaction_read_only=on`; nie zapisuje ich ponownie w bazie.

Próba Fourier używa identyfikatorów zapisanych w prywatnym `benchmark/perf-baseline/fourier-query-ids.json`. Zachowaj identyczne ID, indeks, model, rozmiar puli 2 000 i `allow_rotation=True` przy odtwarzaniu. Mierz czas od rozpoczęcia wyszukiwania do gotowej listy wyników dla każdego zapytania; raportuj medianę i percentyl 95 oddzielnie od pierwszego uruchomienia procesu. Wynikowe identyfikatory znajdują się w `fourier-results-before.json` i `fourier-after.json`; benchmark nie odtwarza zimnego cache systemu operacyjnego.

Próba LSH po zmianie wybiera ID o indeksach 0, 4, 8, 12 i 16 z tej samej deterministycznej listy. Każde wyszukiwanie wykonuje selekcję, pobranie rekordów, walidację, dokładny ranking i sortowanie. Czas pobrania referencji mierzono poza odcinkiem rankingu; `result.candidates_examined` zapisuje rozmiar rzeczywiście zwróconej puli. W wynikach po zmianie `benchmark/perf-baseline/lsh-after.json` zachowano top-10.

## Regresja

Punkt bazowy przed optymalizacją: 363 testy. Końcowa regresja po zmianach: **374 passed**. SHA commita jest raportowany w historii gałęzi.
