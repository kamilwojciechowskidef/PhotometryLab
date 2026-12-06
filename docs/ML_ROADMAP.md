# Plan dalszych badań ML

Stan: 6 grudnia 2026. Statusy oznaczają: wykonane, przetestowane, wymagające walidacji na większej próbie.

## Punkt wyjścia

Istnieją: wersjonowana cecha `shape-v2` (684 wartości dolnej półprzestrzeni), indeks LSH, odczyt próbki z PostgreSQL, grupowy podział bliskich kształtów i produktów, trening PCA poza Streamlit, artefakt NPZ z manifestem, wyszukiwanie PCA z dokładnym rankingiem, pilot 96 par oraz zamrożona próba 128 par. Działają testy numeryczne strumienia, interpolacji i porównania. Wersja NumPy dopuszcza 1.24; całkowanie używa teraz funkcji dostępnej także w tej wersji. Wyniki pilota i jego ograniczenia są w `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md` i `ML_HOLDOUT_RESULTS.md`.

Przegląd migracji potwierdza kolumny `file_id`, `algorithm_version`, `vector`, `feature_digest` w `photolab.feature_sets` oraz `sha256`, `format`, `quality_status` w `photolab.photometry_files`. Stan bazy i liczniki z dokumentacji wymagają ponownego odczytu przed większym eksportem. Próbka `ml_train` ma limit 20 000 i ładuje wektory do RAM; nie jest eksportem całego zbioru.

## Kolejne etapy

1. **Audyt kontraktu danych** — uzupełnić testy stabilności kanonizacji przy małych zaburzeniach i sprawdzić zgodność orientacji między rankingiem klasycznym, LSH i PCA. Utrzymać `shape-v2` bez zmiany indeksu; ewentualny pełny rozsył otrzyma odrębną wersję cechy.
2. **Eksport partiami** — zaimplementowany odczyt tylko do odczytu, filtr wersji i jakości, dyskowa deduplikacja `feature_digest`, metadane JSONL, porcje `.npy` i sumy kontrolne. Dodano deterministyczny wybór w równych przedziałach ID; przebieg 32 × 500 dał 11 211 unikalnych kształtów z 16 000 plików. Następnie zbadać rozkład producentów i deskryptorów względem katalogu, a przed jeszcze większą próbą oszacować RAM i czas grupowania.
3. **Podział zbioru** — zaimplementowany dla maksymalnie 20 000 kształtów: kontrola sum eksportu, grupowanie bliskich rozsyłów i znanych wariantów produktu, podział 60/20/20 z ziarnem i wykluczenie całych grup zawierających skróty z zamrożonych par. Pilot wykonany na 366 kształtach. Do pracy na pełnym katalogu potrzeba algorytmu grupowania o pamięci dyskowej lub porcjowanego indeksu sąsiadów; trzeba też raportować brakujące metadane i odległości między częściami.
4. **Eksperyment PCA** — `ml_pipeline` przyjmuje jawny podział trening/walidacja/test; `ml_train_export` dopasowuje PCA wyłącznie na treningu i zapisuje `run.json`. Powtórzono warianty 8, 16, 32, 64 i 128 na 11 211 kształtach oraz 100 rozproszonych zapytaniach walidacyjnych; wyniki w `ML_EXPERIMENTS.md`. Następnie zmierzyć pamięć, rozszerzyć analizę rozkładu błędów i porównać z LSH. Dla dużo większego zbioru zbadać IncrementalPCA. Nie stroić na zamrożonej próbie ocen.
5. **Wyszukiwanie** — wykonano lokalne porównanie pełnego rankingu, LSH i PCA-16 z dokładnym przeszeregowaniem na 8874 kształtach i 100 zapytaniach, również dla pul 200/500/1000. Przy puli 1000 PCA odzyskało 0,834, a LSH 0,669 dokładnego top-10. Ranking katalogowy deduplikuje skróty i adaptacyjnie ponawia odczyt do limitu 20 000. Na 20 zapytaniach zmierzono pełny koszt wyszukiwania LSH: mediana 0,870 s. Wyniki w `ML_EXPERIMENTS.md`. Następnie zbadać trudne zapytania i zgodność z ocenami ekspertów oddzielnie od Recall@K względem RMSE. Test pozostaje zamrożony do końcowej oceny.
6. **Kolejne reprezentacje i modele** — po zatwierdzeniu bazowego porównania opracować deskryptory B i wariant C, następnie MiniBatchKMeans, HDBSCAN na podzbiorze, Isolation Forest, LOF, a na końcu autoenkoder. Każdy wariant ma osobny protokół i jawny status eksperymentalny.

## Bramki interpretacji

Próg bliskości `1e-4` jest roboczą regułą podziału, nie miarą zamienności. Istniejące wyniki PCA pochodzą z 2000 kształtów; nie dowodzą przewagi ML ani skalowalności do katalogu. Zbiorów 96 i 128 ocen nie zmieniać. Wnioski o jakości rankingu dla całego katalogu wymagają nowego protokołu oceny kandydatów przez ekspertów.
