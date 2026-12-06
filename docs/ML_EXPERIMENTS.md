# Dziennik eksperymentów ML

## 2026-12-06 — audyt kontraktu i zależności

Status: zmiana zaimplementowana i przetestowana na NumPy 2.5.5; wariant NumPy 1.24 wymaga osobnego uruchomienia. Przejrzano istniejący pipeline PCA, raporty pilota, migrację schematu i testy numeryczne. Kod całkowania używał `np.trapezoid`, którego nie ma w dopuszczonym NumPy 1.24. Dodano wybór `np.trapezoid` dla NumPy 2 oraz `np.trapz` dla starszych wersji. Wzory, siatki i jednostki pozostają takie same. Pełny zestaw: 227 testów zaliczonych przed zmianą i 227 po zmianie. Połączenie z lokalną bazą tylko do odczytu działa, tabela `photolab.feature_sets` istnieje. Nie uruchomiono treningu ani importu danych. Wynik nie stanowi nowego pomiaru skuteczności ML.

Wyniki wcześniejszych eksperymentów i ograniczenia: `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md`, `ML_HOLDOUT_RESULTS.md`. Następny eksperyment: ograniczony eksport cech z pomiarem czasu, RAM i przestrzeni dyskowej, po weryfikacji stanu bazy.
