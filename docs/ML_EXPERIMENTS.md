# Dziennik eksperymentów ML

## 2026-12-06 — audyt kontraktu i zależności

Status: zmiana zaimplementowana i przetestowana na NumPy 2.5.5; wariant NumPy 1.24 wymaga osobnego uruchomienia. Przejrzano istniejący pipeline PCA, raporty pilota, migrację schematu i testy numeryczne. Kod całkowania używał `np.trapezoid`, którego nie ma w dopuszczonym NumPy 1.24. Dodano wybór `np.trapezoid` dla NumPy 2 oraz `np.trapz` dla starszych wersji. Wzory, siatki i jednostki pozostają takie same. Pełny zestaw: 227 testów zaliczonych przed zmianą i 227 po zmianie. Połączenie z lokalną bazą tylko do odczytu działa, tabela `photolab.feature_sets` istnieje. Nie uruchomiono treningu ani importu danych. Wynik nie stanowi nowego pomiaru skuteczności ML.

Wyniki wcześniejszych eksperymentów i ograniczenia: `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md`, `ML_HOLDOUT_RESULTS.md`. Następny eksperyment: ograniczony eksport cech z pomiarem czasu, RAM i przestrzeni dyskowej, po weryfikacji stanu bazy.

## 2026-12-06 — pilot eksportu cech

Status: zaimplementowany i przetestowany na 1000 rzeczywistych plikach. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_export --output experiments/runs/export-pilot-20261206 --batch-size 250 --max-files 1000`. Z 1000 zakwalifikowanych rekordów powstało 366 unikalnych `feature_digest`. Dane i manifest pozostają lokalnie w ignorowanym przez Git katalogu `experiments/runs/`. Eksport zapisuje wektory w partiach `.npy` (odczyt `mmap_mode="r"`), metadane w JSONL i rejestr deduplikacji w SQLite. `sha256` pliku jest unikalny w schemacie PostgreSQL. Pierwsze identyfikatory plików nie są próbą reprezentatywną, więc proporcja 366/1000 nie opisuje całej bazy. Nie mierzono jeszcze kosztów pełnego przebiegu ani zgodności rodzin produktów; eksport nie tworzy podziału treningowego.

## 2026-12-06 — podział próbnego eksportu

Status: zaimplementowany i przetestowany na próbce rzeczywistej. Eksport w wersji schematu 2 dopisuje producenta i numer katalogowy z pierwszego powiązanego pakietu ZIP. Nowy eksport 1000 plików dał 366 unikalnych kształtów. `photolab.ml_split` sprawdza sumy kontrolne, łączy rozsyły w promieniu `1e-4` oraz identyczne znane pary producent + numer katalogowy, po czym przydziela całe grupy do treningu, walidacji i testu z ziarnem 42. Po wykluczeniu skrótów z obu zamrożonych zbiorów ocen i całych związanych z nimi grup: trening 211, walidacja 71, test 72, wykluczone 12. Artefakt lokalny: `experiments/runs/split-pilot-20261206`. To pilot techniczny na pierwszych identyfikatorach, bez wniosków o skuteczności ML. Brakujące lub różnie zapisane identyfikatory produktu mogą pozostawić pokrewne produkty w różnych częściach. Próg bliskości jest zabezpieczeniem podziału, nie miarą zamienności. Dla pełnej bazy obecna implementacja grupowania w RAM wymaga zastąpienia metodą skalowalną.
