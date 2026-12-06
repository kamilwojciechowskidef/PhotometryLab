# Dziennik eksperymentów ML

## 2026-12-06 — audyt kontraktu i zależności

Status: zmiana zaimplementowana i przetestowana na NumPy 2.5.5; wariant NumPy 1.24 wymaga osobnego uruchomienia. Przejrzano istniejący pipeline PCA, raporty pilota, migrację schematu i testy numeryczne. Kod całkowania używał `np.trapezoid`, którego nie ma w dopuszczonym NumPy 1.24. Dodano wybór `np.trapezoid` dla NumPy 2 oraz `np.trapz` dla starszych wersji. Wzory, siatki i jednostki pozostają takie same. Pełny zestaw: 227 testów zaliczonych przed zmianą i 227 po zmianie. Połączenie z lokalną bazą tylko do odczytu działa, tabela `photolab.feature_sets` istnieje. Nie uruchomiono treningu ani importu danych. Wynik nie stanowi nowego pomiaru skuteczności ML.

Wyniki wcześniejszych eksperymentów i ograniczenia: `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md`, `ML_HOLDOUT_RESULTS.md`. Następny eksperyment: ograniczony eksport cech z pomiarem czasu, RAM i przestrzeni dyskowej, po weryfikacji stanu bazy.

## 2026-12-06 — pilot eksportu cech

Status: zaimplementowany i przetestowany na 1000 rzeczywistych plikach. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_export --output experiments/runs/export-pilot-20261206 --batch-size 250 --max-files 1000`. Z 1000 zakwalifikowanych rekordów powstało 366 unikalnych `feature_digest`. Dane i manifest pozostają lokalnie w ignorowanym przez Git katalogu `experiments/runs/`. Eksport zapisuje wektory w partiach `.npy` (odczyt `mmap_mode="r"`), metadane w JSONL i rejestr deduplikacji w SQLite. `sha256` pliku jest unikalny w schemacie PostgreSQL. Pierwsze identyfikatory plików nie są próbą reprezentatywną, więc proporcja 366/1000 nie opisuje całej bazy. Nie mierzono jeszcze kosztów pełnego przebiegu ani zgodności rodzin produktów; eksport nie tworzy podziału treningowego.
