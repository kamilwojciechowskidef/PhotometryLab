# Plan dalszych badań ML

Stan: 7 grudnia 2026. Statusy oznaczają: wykonane, przetestowane, wymagające walidacji na większej próbie.

## Plan prowadzący do zakończenia badań wyszukiwania

1. **Zamknąć wybór wariantu** — roboczo Fourier-PCA-32 i 100 kandydatów; ograniczony audyt błędów walidacyjnych opisano w `ML_EXPERIMENTS.md`. Nie rozpoczynać kolejnej szerokiej serii strojenia na tych samych zapytaniach.
2. **Ustalić i zamrozić protokół** — porównanie pełnego rankingu, LSH i Fourier-PCA na identycznych zapytaniach, korpusie i zasadach wykluczania, z jawnym rozliczeniem czasu i pamięci. Projekt poniżej wymaga implementacji i sprawdzenia przed użyciem zbioru testowego.
3. **Przeprowadzić niezależną ocenę testową** — po zamrożeniu protokołu wykonać porównanie i opublikować wyniki per zapytanie, rozkład recall oraz ograniczenia; nie dostrajać modelu na podstawie tych wyników.
4. **Sprawdzić skalowalność** — pilot na większej próbce rzeczywistych danych, obejmujący koszt budowy indeksu, pamięć, pobranie danych, wyszukiwanie i dokładny ranking; przed kosztownym rozszerzeniem oszacować zasoby.
5. **Zbudować kompletny przepływ** — po pozytywnych wynikach połączyć zapisany model i indeks z istniejącym wyszukiwaniem oraz dokładnym rankingiem fotometrycznym.
6. **Pozostałe cele** — grupowanie, wykrywanie nietypowych rozsyłów i porównanie autoenkodera z PCA; osobno rozszerzyć rzeczywiste oceny eksperckie.

Etap wyszukiwania uznajemy za zamknięty po utrwaleniu protokołu, niezależnej ocenie, pomiarze większego indeksu i przygotowaniu działającego przepływu. Wynik niekorzystny dla ML również jest prawidłowym wynikiem badawczym.

### Projekt protokołu testowego — jeszcze niezamrożony

- Model: istniejący Fourier-PCA-32 wytrenowany na 6768 kształtach treningowych; pula 100, dokładny ranking top-10 po obrotach C. Bez ponownego dopasowania na teście.
- Zapytania: 100 identyfikatorów ze zbioru testowego wybranych deterministycznie i równomiernie po uporządkowanych ID; zapisać listę i skrót. Korpus: trening, walidacja i test z poprawionego podziału, bez 112 wykluczonych rekordów. Wszystkie metody używają tego samego korpusu.
- Wykluczyć zapytanie, identyczne skróty i znane warianty tego samego produktu przed ustaleniem rankingu oraz limitu puli. Sprawdzić dostępność metadanych i jawnie policzyć braki; grupy podobieństwa stosowane przy podziale nie są automatycznie tożsame z wariantami produktu.
- Punkt odniesienia: pełne ważone RMSE po 36 obrotach, przy remisach malejący cosinus i rosnący identyfikator. LSH i Fourier-PCA wybierają do 100 dopuszczonych kandydatów i stosują identyczny ranking końcowy; raportować także przypadki z mniejszą pulą.
- Raportować recall dokładnego top-10, rozkład i wyniki dla każdego zapytania, czas ekstrakcji, budowy indeksu, wyszukiwania i rankingu oraz pamięć; wyniki i konfigurację zapisać z wersjami, skrótami i środowiskiem. Metryka ta nie jest oceną ekspercką.
- Przed zamrożeniem sprawdzić, czy implementacja LSH i metadane pozwalają zastosować powyższe wykluczenia identycznie dla wszystkich metod; w przeciwnym razie opisać ograniczenie i poprawić protokół. Zbiór 128 par eksperckich pozostaje odrębny.

**Stan wdrożenia:** `ml_validation_comparison` łączy porównania PCA, LSH i Fourier-PCA z metadanymi sprawdzonego eksportu, weryfikuje powiązanie podziału i modeli oraz zapisuje wspólny raport walidacyjny. Wszystkie trzy metody wykonują dokładny ranking wybranej puli, a reguła wykluczeń działa przed jej ograniczeniem. Przed oceną testową trzeba przygotować i zweryfikować osobny zamrożony przebieg testowy oraz uzupełnić pełne pomiary zasobów. Pobieranie pełnej kolejności sąsiadów na potrzeby poprawnego filtrowania jest implementacją badawczą, nie pomiarem wydajności produkcyjnej.

## Punkt wyjścia

Istnieją: wersjonowana cecha `shape-v2` (684 wartości dolnej półprzestrzeni), indeks LSH, odczyt próbki z PostgreSQL, grupowy podział bliskich kształtów i produktów, trening PCA poza Streamlit, artefakt NPZ z manifestem, wyszukiwanie PCA z dokładnym rankingiem, pilot 96 par oraz zamrożona próba 128 par. Działają testy numeryczne strumienia, interpolacji i porównania. Wersja NumPy dopuszcza 1.24; całkowanie używa teraz funkcji dostępnej także w tej wersji. Wyniki pilota i jego ograniczenia są w `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md` i `ML_HOLDOUT_RESULTS.md`.

Przegląd migracji potwierdza kolumny `file_id`, `algorithm_version`, `vector`, `feature_digest` w `photolab.feature_sets` oraz `sha256`, `format`, `quality_status` w `photolab.photometry_files`. Stan bazy i liczniki z dokumentacji wymagają ponownego odczytu przed większym eksportem. Próbka `ml_train` ma limit 20 000 i ładuje wektory do RAM; nie jest eksportem całego zbioru.

## Kolejne etapy

1. **Audyt kontraktu danych** — wykryto niestabilność obrotu kanonicznego dla niemal identycznych rozsyłów. Grupowanie do podziału danych uwzględnia wszystkie 36 obrotów C; starsze wyniki walidacyjne są historyczne. Wariant PCA sprawdzający 36 obrotów zapytania poprawił odzyskanie dokładnego top-10 na walidacji bez zmiany `shape-v2`. Ewentualna nowa reprezentacja wymaga osobnej wersji cechy.
2. **Eksport partiami** — zaimplementowany odczyt tylko do odczytu, filtr wersji i jakości, dyskowa deduplikacja `feature_digest`, metadane JSONL, porcje `.npy` i sumy kontrolne. Dodano deterministyczny wybór w równych przedziałach ID; przebieg 32 × 500 dał 11 211 unikalnych kształtów z 16 000 plików. Następnie zbadać rozkład producentów i deskryptorów względem katalogu, a przed jeszcze większą próbą oszacować RAM i czas grupowania.
3. **Podział zbioru** — dla maksymalnie 20 000 kształtów: kontrola sum eksportu, grupowanie bliskich rozsyłów po obrocie C i znanych wariantów produktu, podział 60/20/20 z ziarnem i wykluczenie całych grup zawierających skróty z zamrożonych par. Nowy podział 11 211 kształtów ma 7108 grup. Do pracy na pełnym katalogu potrzeba grupowania o pamięci dyskowej lub porcjowanego indeksu sąsiadów; trzeba też raportować brakujące metadane.
4. **Eksperyment PCA** — `ml_pipeline` przyjmuje jawny podział trening/walidacja/test; `ml_train_export` dopasowuje PCA wyłącznie na treningu. Warianty 8, 16, 32, 64 i 128 powtórzono na podziale uwzględniającym obrót C. Dodatkowo wytrenowano osobną, wersjonowaną reprezentację 361 modułów FFT i PCA-8/16/32/64/128 wyłącznie na treningu; Fourier-PCA-32 odzyskało na walidacji 0,982 dokładnego top-10 przy puli 25. Następnie zbadać kolizje fazowe i pamięć indeksu. Dla dużo większego zbioru zbadać IncrementalPCA. Nie stroić na zamrożonej próbie ocen.
5. **Wyszukiwanie** — na poprawionym podziale porównano pełny ranking, LSH, zwykłe PCA, PCA z 36 obrotami i Fourier-PCA. Fourier-PCA-32 daje 0,982 Recall top-10 przy puli 25 na walidacji, z szybkim lokalnym wyszukaniem; PCA z obrotami daje 0,965, ale pełny skan ma koszt rzędu sekund przy tablicy wielkości indeksu. Następnie zbadać trudne przypadki, kolizje fazowe i skalowalność na rzeczywistym indeksie. Przed oceną testową zamrozić wybór modelu i protokół. Test pozostaje nietknięty do końcowej oceny; zgodność z ocenami ekspertów jest osobnym zadaniem.
6. **Kolejne reprezentacje i modele** — po zatwierdzeniu bazowego porównania opracować deskryptory B i wariant C, następnie MiniBatchKMeans, HDBSCAN na podzbiorze, Isolation Forest, LOF, a na końcu autoenkoder. Każdy wariant ma osobny protokół i jawny status eksperymentalny.

## Bramki interpretacji

Próg bliskości `1e-4` jest roboczą regułą podziału, nie miarą zamienności. Aktualne wyniki walidacyjne dotyczą próbki 11 211 kształtów, a nie całego katalogu; starsze wyniki z 2000 kształtów są historyczne. Zbiorów 96 i 128 ocen nie zmieniać. Wnioski o jakości rankingu dla całego katalogu wymagają nowego protokołu oceny kandydatów przez ekspertów.
