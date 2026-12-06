# Plan dalszych badań ML

Stan: 6 grudnia 2026. Statusy oznaczają: wykonane, przetestowane, wymagające walidacji na większej próbie.

## Punkt wyjścia

Istnieją: wersjonowana cecha `shape-v2` (684 wartości dolnej półprzestrzeni), indeks LSH, odczyt próbki z PostgreSQL, grupowy podział bliskich kształtów i produktów, trening PCA poza Streamlit, artefakt NPZ z manifestem, wyszukiwanie PCA z dokładnym rankingiem, pilot 96 par oraz zamrożona próba 128 par. Działają testy numeryczne strumienia, interpolacji i porównania. Wersja NumPy dopuszcza 1.24; całkowanie używa teraz funkcji dostępnej także w tej wersji. Wyniki pilota i jego ograniczenia są w `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md` i `ML_HOLDOUT_RESULTS.md`.

Przegląd migracji potwierdza kolumny `file_id`, `algorithm_version`, `vector`, `feature_digest` w `photolab.feature_sets` oraz `sha256`, `format`, `quality_status` w `photolab.photometry_files`. Stan bazy i liczniki z dokumentacji wymagają ponownego odczytu przed większym eksportem. Próbka `ml_train` ma limit 20 000 i ładuje wektory do RAM; nie jest eksportem całego zbioru.

## Kolejne etapy

1. **Audyt kontraktu danych** — wykryto niestabilność obrotu kanonicznego dla niemal identycznych rozsyłów. Grupowanie do podziału danych uwzględnia wszystkie 36 obrotów C; starsze wyniki walidacyjne są historyczne. Wariant PCA sprawdzający 36 obrotów zapytania poprawił odzyskanie dokładnego top-10 na walidacji bez zmiany `shape-v2`. Ewentualna nowa reprezentacja wymaga osobnej wersji cechy.
2. **Eksport partiami** — zaimplementowany odczyt tylko do odczytu, filtr wersji i jakości, dyskowa deduplikacja `feature_digest`, metadane JSONL, porcje `.npy` i sumy kontrolne. Dodano deterministyczny wybór w równych przedziałach ID; przebieg 32 × 500 dał 11 211 unikalnych kształtów z 16 000 plików. Następnie zbadać rozkład producentów i deskryptorów względem katalogu, a przed jeszcze większą próbą oszacować RAM i czas grupowania.
3. **Podział zbioru** — dla maksymalnie 20 000 kształtów: kontrola sum eksportu, grupowanie bliskich rozsyłów po obrocie C i znanych wariantów produktu, podział 60/20/20 z ziarnem i wykluczenie całych grup zawierających skróty z zamrożonych par. Nowy podział 11 211 kształtów ma 7108 grup. Do pracy na pełnym katalogu potrzeba grupowania o pamięci dyskowej lub porcjowanego indeksu sąsiadów; trzeba też raportować brakujące metadane.
4. **Eksperyment PCA** — `ml_pipeline` przyjmuje jawny podział trening/walidacja/test; `ml_train_export` dopasowuje PCA wyłącznie na treningu i zapisuje `run.json`. Warianty 8, 16, 32, 64 i 128 powtórzono na nowym podziale 11 211 kształtów uwzględniającym obrót C. Starsze wyniki są historyczne. Następnie zmierzyć pamięć i zbadać błędy reprezentacji. Dla dużo większego zbioru zbadać IncrementalPCA. Nie stroić na zamrożonej próbie ocen.
5. **Wyszukiwanie** — na poprawionym podziale porównano pełny ranking, LSH i PCA-16 na 8840 kształtach i 100 zapytaniach. Wariant PCA z 36 obrotami zapytania osiągnął na walidacji 0,965 Recall top-10 przy puli 25. Pomiar powtórzonych embeddingów wykazał koszt pełnego skanu rzędu sekund przy 1,49 mln wierszy; przed integracją potrzeba pomiaru na rzeczywistym indeksie i rozważenia indeksu sąsiadów dla wielu obrotów. Następnie zamrozić protokół wyboru wariantu przed niezależną oceną testową oraz ekspercką. Ranking katalogowy LSH deduplikuje skróty i adaptacyjnie ponawia odczyt do limitu 20 000. Test pozostaje zamrożony do końcowej oceny.
6. **Kolejne reprezentacje i modele** — po zatwierdzeniu bazowego porównania opracować deskryptory B i wariant C, następnie MiniBatchKMeans, HDBSCAN na podzbiorze, Isolation Forest, LOF, a na końcu autoenkoder. Każdy wariant ma osobny protokół i jawny status eksperymentalny.

## Bramki interpretacji

Próg bliskości `1e-4` jest roboczą regułą podziału, nie miarą zamienności. Istniejące wyniki PCA pochodzą z 2000 kształtów; nie dowodzą przewagi ML ani skalowalności do katalogu. Zbiorów 96 i 128 ocen nie zmieniać. Wnioski o jakości rankingu dla całego katalogu wymagają nowego protokołu oceny kandydatów przez ekspertów.
