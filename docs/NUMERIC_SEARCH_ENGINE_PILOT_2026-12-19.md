# Prototyp numerycznego indeksu fotometrii — 19.12.2026

## Zakres

Dodano opcjonalną warstwę `photolab.numeric_photometry_index`. Przechowuje ona
osobną macierz `float64` 36×19 dla każdego `file_id`: wiersze odpowiadają
`C_GRID`, kolumny `GAMMA_GRID`. Nie deduplikuje rekordów po digestach cech.
Wersja indeksu zawiera mapę ID, wektory i digesty cech, SHA-256 kanonicznych
danych JSONB, wersję parsera/cechy i siatkę oraz manifest SHA-256 plików.

Budowa czyta PostgreSQL w transakcji `REPEATABLE READ READ ONLY`, partiami po
128 fotometrii. Zapisuje do nowego katalogu wersji; aktywuje ją przez atomową
podmianę `CURRENT`. Na Windows zamyka mapy przed publikacją. Wyszukiwanie
przed rankingiem weryfikuje sumy i stan plików, weryfikuje bieżącą fotometrię,
cechy oraz metadane PostgreSQL zbiorczo, a po rankingu ponawia odczyt stanu.
Niezgodność, częściowe pokrycie, błąd lub uszkodzenie zwraca sterowanie do
dotychczasowego rankingu PostgreSQL/JSONB. Nie cache’uje rankingów ani wyników.

Warstwa jest opcjonalna. Istniejące API `search()` Fourier i `rank_catalogue()`
LSH przyjmują `numeric_index`; aplikacja może wskazać katalog pilotu przez
`PHOTOLAB_NUMERIC_INDEX`. Nie zmienia to metody wyszukiwania ani kryteriów
kwalifikacji. Jeśli choć jednego kandydata brakuje, całe zapytanie korzysta z
dotychczasowej ścieżki.

## Odtworzenie

Najpierw utwórz pilot z pełnych, zapisanych pul benchmarkowych:

```powershell
.venv\Scripts\python.exe scripts\build_numeric_photometry_pilot.py `
  --env-file .env `
  --search-results benchmark\perf-final-20261219\fourier-final-clean.json benchmark\perf-final-20261219\lsh-final-clean.json `
  --index-root benchmark\perf-final-20261219\numeric-index-pilot `
  --build --output benchmark\perf-final-20261219\numeric-pilot-ranking.json
```

Późniejsze pomiary bez ponownej budowy pomijają `--build`; indeks musi być
kompletny względem zapisanych pul. Pełny pomiar całego wyszukiwania (pobranie
wzorca, selekcja kandydatów i ranking), wymuszający read-only, można wykonać
tak:

```powershell
.venv\Scripts\python.exe scripts\performance_search.py `
  --checkout (Resolve-Path .).Path --env-file (Resolve-Path .env).Path `
  --query-ids benchmark\perf-final-20261219\fourier-query-ids.json `
  --mode fourier --index ..\PhotometryLab-integration\benchmark\full-fourier-index-20261212 `
  --fourier benchmark\perf-stage2-20261212\fourier-model `
  --numeric-index benchmark\perf-final-20261219\numeric-index-pilot `
  --output benchmark\perf-final-20261219\fourier-numeric-full.json
```

LSH:

```powershell
.venv\Scripts\python.exe scripts\performance_search.py `
  --checkout (Resolve-Path .).Path --env-file (Resolve-Path .env).Path `
  --query-ids benchmark\perf-final-20261219\lsh-query-ids.json `
  --mode lsh --numeric-index benchmark\perf-final-20261219\numeric-index-pilot `
  --output benchmark\perf-final-20261219\lsh-numeric-full.json
```

Wersję klasyczną odtwarza się przez pominięcie `--numeric-index`. Wynik pilota oraz indeks pozostają
lokalne i są ignorowane przez Git. Przedstawione czasy należy rozdzielać na
pełną operację, silnik, AppTest i przeglądarkę.

## Pomiar i ograniczenia

Porównanie kontrolne `67473d1` z bieżącym kodem użyło naprzemiennej losowej
kolejności świeżych procesów, read-only PostgreSQL i bez cache’u rankingów.
Checkout bazowy miał SHA `fe36bf8`, ale jego drzewo Git jest identyczne z
`67473d1`. Fourier (8 zapytań): mediana 6,86→8,10 s, p95 8,68→9,27 s, szczyt
RSS 442→445 MB. LSH (5): mediana 5,74→5,23 s, p95 12,02→14,01 s, RSS
902→903 MB. Pule i top-50 były identyczne. Zmienność jest duża; aktywny był
plan zasilania „Oszczędzanie energii”, PostgreSQL nie miał innych aktywnych
sesji. Dostępu do liczników temperatury i dysku nie było, więc przyczyna
pozostałej zmienności nie jest ustalona.


## Wyniki pilota

Benchmarki końcowej ścieżki numerycznej i klasycznej uruchomiono na tych samych zapytaniach i konfiguracji z `performance_search.py`, osobnymi procesami, read-only oraz bez cache’u rankingów. Checkout kodu miał HEAD `afed68e` (`checkout_sha_verified_against_head=true`, `checkout_dirty=true`; zmiany tego etapu były jeszcze lokalne). Pełne pule i top-50 były identyczne także w tych pomiarach. Klasyczna próba Fourier: p95 8,32 s; numeryczna: 6,45 s. LSH: 13,02→9,94 s; przy pięciu zapytaniach p95 jest maksimum. To pomiary kolejnych serii w zmiennym środowisku, nie sparowany test statystyczny.

Unia pełnych pul z 20 zapytań Fourier i 5 LSH zawierała 63 065 rekordów;
macierze zajęły 345 091 808 B, wektory cech 172 545 968 B, pliki ID i digestów
8 577 224 B; razem 526 215 000 B. Pierwsza budowa trwała około 4 min 01 s.
Odczyt macierzy jest przez mmap, a budowa ograniczona partią 128 rekordów.

| Pełna operacja (wzorzec + selekcja + ranking) | Klasyczna mediana / p95 | Numeryczna mediana / p95 | Pierwsza operacja | Ciepła mediana | Szczyt RSS |
|---|---:|---:|---:|---:|---:|
| Fourier, 20 zapytań | 6,55 / 8,32 s | 5,31 / 6,45 s | 8,27 / 8,53 s | 6,47 / 5,28 s | 640 / 305 MB |
| LSH, 5 zapytań | 5,65 / 13,02 s | 5,64 / 9,94 s | 8,26 / 8,99 s | 5,02 / 5,60 s | 904 / 490 MB |

W każdej parze wartości w tabeli kolejność to klasyczna / numeryczna. P95 LSH
przy pięciu zapytaniach jest maksimum. „Pierwsza” oznacza pierwszy proces
indeksu z walidacją digestów; cache systemu plików nie był opróżniany. Ciepłe
wyniki nie korzystały z cache’u rankingów. Numeryczny ranking zapisuje wyłącznie
metadane, wektor cechy i digest, bez transferu pełnego JSONB kandydata. Nie
rejestrowaliśmy bajtów protokołu PostgreSQL; liczba poleceń SQL w rankingu
wynosiła 4 dla Fourier i 5 dla LSH, w tym ustawienia read-only/izolacji i
kontrola digestu przed oraz po rankingu. Klasyczna ścieżka używała odpowiednio
1 i 2 poleceń w tym zakresie.

Pełne pule kandydatów i top-50 były identyczne dla wszystkich 20+5 zapytań.
Osobny ranking całych zapisanych pul potwierdził identyczne pełne kolejności,
RMSE, cosinus, rotacje i remisy bitowo; 25/25 wyników zgodnych. Testy obejmują
częściowe trafienie, zmianę fotometrii między odczytami, uszkodzony plik,
niezgodność wersji, brak możliwości reuse oraz fallback do ścieżki klasycznej.

Wynik daje wyraźnie niższy RSS i szybszy warm Fourier, lecz nie osiąga celów
Fourier <3 s ani LSH <5 s. LSH ma podobną medianę, a ciepła mediana jest wolniejsza;
przebiegi nie były naprzemiennym, sparowanym eksperymentem end-to-end, a
środowisko wykazało istotną zmienność. Nie uznaję przyspieszenia za dostatecznie
pewne, by rekomendować pełny indeks lub włączenie go domyślnie. Nowe zapytania
poza pilotem bezpiecznie wracają do ścieżki PostgreSQL.

Wyłącznie orientacyjnie: objęcie 441 413 kształtów istniejącego katalogu Fourier
zajęłoby około 3,68 GB w tym formacie (2,42 GB macierze; 1,21 GB wektory; około
60 MB ID i digesty), a ekstrapolacja budowy pilota to około 28 minut. To nie
obejmuje rozszerzenia LSH poza tę pulę i nie jest zgodą na budowę. Pełnego
indeksu nie zbudowano.
