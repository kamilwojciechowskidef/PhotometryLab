# Dziennik eksperymentów ML

## 2026-12-06 — audyt kontraktu i zależności

Status: zmiana zaimplementowana i przetestowana na NumPy 2.5.5; wariant NumPy 1.24 wymaga osobnego uruchomienia. Przejrzano istniejący pipeline PCA, raporty pilota, migrację schematu i testy numeryczne. Kod całkowania używał `np.trapezoid`, którego nie ma w dopuszczonym NumPy 1.24. Dodano wybór `np.trapezoid` dla NumPy 2 oraz `np.trapz` dla starszych wersji. Wzory, siatki i jednostki pozostają takie same. Pełny zestaw: 227 testów zaliczonych przed zmianą i 227 po zmianie. Połączenie z lokalną bazą tylko do odczytu działa, tabela `photolab.feature_sets` istnieje. Nie uruchomiono treningu ani importu danych. Wynik nie stanowi nowego pomiaru skuteczności ML.

Wyniki wcześniejszych eksperymentów i ograniczenia: `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md`, `ML_HOLDOUT_RESULTS.md`. Następny eksperyment: ograniczony eksport cech z pomiarem czasu, RAM i przestrzeni dyskowej, po weryfikacji stanu bazy.

## 2026-12-06 — pilot eksportu cech

Status: zaimplementowany i przetestowany na 1000 rzeczywistych plikach. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_export --output experiments/runs/export-pilot-20261206 --batch-size 250 --max-files 1000`. Z 1000 zakwalifikowanych rekordów powstało 366 unikalnych `feature_digest`. Dane i manifest pozostają lokalnie w ignorowanym przez Git katalogu `experiments/runs/`. Eksport zapisuje wektory w partiach `.npy` (odczyt `mmap_mode="r"`), metadane w JSONL i rejestr deduplikacji w SQLite. `sha256` pliku jest unikalny w schemacie PostgreSQL. Pierwsze identyfikatory plików nie są próbą reprezentatywną, więc proporcja 366/1000 nie opisuje całej bazy. Nie mierzono jeszcze kosztów pełnego przebiegu ani zgodności rodzin produktów; eksport nie tworzy podziału treningowego.

## 2026-12-06 — podział próbnego eksportu

Status: zaimplementowany i przetestowany na próbce rzeczywistej. Eksport w wersji schematu 2 dopisuje producenta i numer katalogowy z pierwszego powiązanego pakietu ZIP. Nowy eksport 1000 plików dał 366 unikalnych kształtów. `photolab.ml_split` sprawdza sumy kontrolne, łączy rozsyły w promieniu `1e-4` oraz identyczne znane pary producent + numer katalogowy, po czym przydziela całe grupy do treningu, walidacji i testu z ziarnem 42. Po wykluczeniu skrótów z obu zamrożonych zbiorów ocen i całych związanych z nimi grup: trening 211, walidacja 71, test 72, wykluczone 12. Artefakt lokalny: `experiments/runs/split-pilot-20261206`. To pilot techniczny na pierwszych identyfikatorach, bez wniosków o skuteczności ML. Brakujące lub różnie zapisane identyfikatory produktu mogą pozostawić pokrewne produkty w różnych częściach. Próg bliskości jest zabezpieczeniem podziału, nie miarą zamienności. Dla pełnej bazy obecna implementacja grupowania w RAM wymaga zastąpienia metodą skalowalną.

## 2026-12-06 — PCA na zamrożonym podziale eksportu

Status: pipeline zaimplementowany i przetestowany; wynik jest pilotem technicznym. `photolab.ml_train_export` sprawdza sumy eksportu i przypisań, dopasowuje PCA wyłącznie na treningu, liczy błąd rekonstrukcji na walidacji i zapisuje test bez liczenia jego metryk. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_train_export --source experiments/runs/export-pilot-products-20261206 --split experiments/runs/split-pilot-20261206 --output experiments/runs/pca32-export-pilot-run3-20261206 --components 32`. PCA-32: 211 wektorów treningowych, 71 walidacyjnych, 72 testowe; błąd rekonstrukcji walidacji 0,00134762, suma wyjaśnionej wariancji treningowej 0,99358. Lokalny `run.json` zapisuje sumy wejść, skróty kodu, wersje bibliotek, sprzęt, ziarno i czas; pomiar dopasowania i transformacji 0,074 s w tym uruchomieniu, bez odczytu i walidacji danych. Indeks zapisuje również reprezentacje testowe do przyszłego porównania wyszukiwania, ale nie używa ich do dopasowania PCA ani wyboru liczby składowych. Ze względu na kolejność ID w eksporcie oraz małą próbę wynik nie mierzy uogólnienia na cały katalog.

## 2026-12-06 — porównanie liczby składowych PCA

Status: porównanie wykonane na rzeczywistym pilocie; nie jest walidacją dla pełnego katalogu. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_compare_pca --source experiments/runs/export-pilot-products-20261206 --split experiments/runs/split-pilot-20261206 --output experiments/runs/pca-dimensions-final-20261206`. Wszystkie warianty korzystają z tych samych 211 wektorów treningowych, 20 pierwszych zapytań walidacyjnych i katalogu 282 wektorów (trening + walidacja). Test i wykluczone grupy nie uczestniczą w doborze wariantu. Recall oznacza odzyskanie dokładnego top-10 ważonego RMSE z dopasowaniem obrotu C przez pulę sąsiadów PCA; nie jest miarą zgodności z ocenami ekspertów. Wyniki per zapytanie są w lokalnym `per_query.csv`, a modele, sumy kontrolne i konfiguracja w katalogu eksperymentu.

| Składowe | Wyjaśniona wariancja treningu | RMSE rekonstrukcji walidacji | Recall top-10, pula 25 | Pula 50 | Pula 100 |
|---:|---:|---:|---:|---:|---:|
| 8 | 93,35% | 0,002537 | 0,960 | 0,965 | 0,990 |
| 16 | 97,56% | 0,001880 | 0,950 | 0,960 | 0,990 |
| 32 | 99,36% | 0,001348 | 0,950 | 0,960 | 0,985 |
| 64 | 99,96% | 0,000979 | 0,950 | 0,950 | 0,975 |
| 128 | 99,9997% | 0,000664 | 0,950 | 0,960 | 0,975 |

Błąd rekonstrukcji maleje wraz z liczbą składowych, lecz odzyskanie top-10 w tej próbce nie rośnie. Przy puli 25 PCA-8 przewyższyło PCA-128 tylko na 2 z 20 zapytań; na pozostałych 18 wynik był równy. Różnica odpowiada dwóm pozycjom z 200 możliwych i nie uzasadnia wniosku o przewadze PCA-8 w całym katalogu. Krótkich czasów dopasowania (około 0,015–0,085 s) i wyszukania pojedynczego sąsiada nie należy ekstrapolować na większą bazę ani traktować jako stabilnego benchmarku wydajności. Następny krok: większa, zróżnicowana próba i porównanie PCA z LSH oraz rankingiem pełnym na identycznych zapytaniach.
