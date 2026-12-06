# Plan dalszych badań ML

Stan: 6 grudnia 2026. Statusy oznaczają: wykonane, przetestowane, wymagające walidacji na większej próbie.

## Punkt wyjścia

Istnieją: wersjonowana cecha `shape-v2` (684 wartości dolnej półprzestrzeni), indeks LSH, odczyt próbki z PostgreSQL, grupowy podział bliskich kształtów i produktów, trening PCA poza Streamlit, artefakt NPZ z manifestem, wyszukiwanie PCA z dokładnym rankingiem, pilot 96 par oraz zamrożona próba 128 par. Działają testy numeryczne strumienia, interpolacji i porównania. Wersja NumPy dopuszcza 1.24; całkowanie używa teraz funkcji dostępnej także w tej wersji. Wyniki pilota i jego ograniczenia są w `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md` i `ML_HOLDOUT_RESULTS.md`.

Przegląd migracji potwierdza kolumny `file_id`, `algorithm_version`, `vector`, `feature_digest` w `photolab.feature_sets` oraz `sha256`, `format`, `quality_status` w `photolab.photometry_files`. Stan bazy i liczniki z dokumentacji wymagają ponownego odczytu przed większym eksportem. Próbka `ml_train` ma limit 20 000 i ładuje wektory do RAM; nie jest eksportem całego zbioru.

## Kolejne etapy

1. **Audyt kontraktu danych** — uzupełnić testy stabilności kanonizacji przy małych zaburzeniach i sprawdzić zgodność orientacji między rankingiem klasycznym, LSH i PCA. Utrzymać `shape-v2` bez zmiany indeksu; ewentualny pełny rozsył otrzyma odrębną wersję cechy.
2. **Eksport partiami** — zaimplementowany odczyt kluczowy po `file_id` w transakcji tylko do odczytu, z filtrem wersji i jakości, dyskową deduplikacją `feature_digest`, metadanymi JSONL, porcjami `.npy` do odczytu mmap i manifestem z sumami kontrolnymi. Pilot 1000 plików zakończony. Przed pełnym przebiegiem zmierzyć czas, RAM i miejsce na dysku na większym, zróżnicowanym fragmencie; obecny limit `--max-files` wybiera najniższe identyfikatory i nie daje próby reprezentatywnej.
3. **Podział zbioru** — zaimplementowany dla maksymalnie 20 000 kształtów: kontrola sum eksportu, grupowanie bliskich rozsyłów i znanych wariantów produktu, podział 60/20/20 z ziarnem i wykluczenie całych grup zawierających skróty z zamrożonych par. Pilot wykonany na 366 kształtach. Do pracy na pełnym katalogu potrzeba algorytmu grupowania o pamięci dyskowej lub porcjowanego indeksu sąsiadów; trzeba też raportować brakujące metadane i odległości między częściami.
4. **Eksperyment PCA** — istniejący `ml_pipeline` przyjmuje jawny podział trening/walidacja/test; `ml_train_export` dopasowuje PCA wyłącznie na treningu i zapisuje `run.json`. Na tym samym podziale porównano 8, 16, 32, 64 i 128 składowych (wyniki w `ML_EXPERIMENTS.md`). Następnie powtórzyć na większej, zróżnicowanej próbie i zmierzyć pamięć. Dla dużego zbioru zbadać IncrementalPCA. Nie stroić na zamrożonej próbie ocen.
5. **Wyszukiwanie** — na identycznych zapytaniach i katalogu porównać pełny ranking fotometryczny, LSH i PCA z dokładnym przeszeregowaniem. Mierzyć Recall@K względem pełnego rankingu osobno od zgodności z ocenami ekspertów; rejestrować koszt budowy indeksu i całego zapytania. Najpierw pilot, potem dopiero większa skala.
6. **Kolejne reprezentacje i modele** — po zatwierdzeniu bazowego porównania opracować deskryptory B i wariant C, następnie MiniBatchKMeans, HDBSCAN na podzbiorze, Isolation Forest, LOF, a na końcu autoenkoder. Każdy wariant ma osobny protokół i jawny status eksperymentalny.

## Bramki interpretacji

Próg bliskości `1e-4` jest roboczą regułą podziału, nie miarą zamienności. Istniejące wyniki PCA pochodzą z 2000 kształtów; nie dowodzą przewagi ML ani skalowalności do katalogu. Zbiorów 96 i 128 ocen nie zmieniać. Wnioski o jakości rankingu dla całego katalogu wymagają nowego protokołu oceny kandydatów przez ekspertów.
