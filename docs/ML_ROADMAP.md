# Plan dalszych badań ML

## Harmonogram zakończenia — decyzja z 9 grudnia 2026

Termin wewnętrzny całego projektu: **27 grudnia 2026**. Dni 28–31 grudnia są rezerwą na poprawki przed nieprzekraczalnym terminem 1 stycznia 2027. Priorytety: kompletność, poprawność naukowa, terminowość i prostota. Poniższe punkty zastępują sprzeczne z nimi historyczne plany w dalszej części dokumentu.

- **10–13 grudnia:** zachować zamrożony Fourier-PCA-32 i pulę 2000; przygotować skalowalną budowę indeksu deduplikowanego katalogu, rozpocząć integrację wyszukiwania z aplikacją i CLI oraz przygotować analizę 500 rzeczywistych ocen. Prace niezależne prowadzić bez oczekiwania na oceniającego.
- **12–15 grudnia:** grupowanie: KMeans, MiniBatchKMeans, HDBSCAN, uzasadnione reprezentacje, silhouette, stabilność, interpretacja fotometryczna, reprezentanci i wizualizacje.
- **15–17 grudnia:** Isolation Forest i LOF na danych rzeczywistych oraz kontrolowanych zaburzeniach; rozróżniać błędne dane od poprawnych, nietypowych rozsyłów.
- **18–19 grudnia — wykonano 12 grudnia:** ograniczone porównanie autoenkodera 32D na grupowym podziale, z oceną 500 par wykorzystaną wyłącznie opisowo. Autoencoder nie poprawił Fourier-PCA-32 i nie będzie integrowany. Szczegóły oraz audyt ograniczeń anomalii w `ML_EXPERIMENTS.md`.
- **Do 21 grudnia:** integracja zweryfikowanych metod, zapisanych modeli i indeksów; pełne testy regresyjne i integracyjne.
- **Do 24 grudnia:** zamknięcie badań, raportów, tabel, wykresów i wniosków oraz zamrożenie aplikacji.
- **Do 27 grudnia:** ukończenie całości pracy i projektu; 28–31 grudnia pozostają rezerwą na poprawki.

Nie dostrajać na zamrożonych zbiorach testowych, nie tworzyć fikcyjnych ocen ani nie prowadzić dalszych eksperymentów wyszukiwania bez konkretnej potrzeby rozwiązania końcowego. Oceny wykonuje użytkownik; pojedynczy oceniający nie pozwala oszacować zgodności między ekspertami. Wyniki z próby o częściowym pokryciu rankingu wymagają podania pokrycia. Jeśli termin jest zagrożony, zastosować minimalny poprawny wariant i jasno opisać jego ograniczenia.

**10 grudnia — postęp:** przygotowano partiową budowę indeksu z eksportu i zbudowano indeks 124 023 kształtów; szczegóły w [dzienniku](ML_EXPERIMENTS.md). Pełny bieżący eksport katalogu, kontrola jego spójności z bazą oraz integracja odczytu indeksu z UI i CLI pozostają otwarte. Czas budowy próbki nie jest estymatą czasu pełnego eksportu ani latencji wyszukiwania.

**10 grudnia — ocena ekspercka:** zebrano rzeczywiste 500/500 ocen jednej osoby, sporządzono analizę opisową, tabele oraz lokalny wykres; wnioski i ograniczenia niepełnego top-10 podano w [dzienniku](ML_EXPERIMENTS.md). Dalsze prace nad indeksem, integracją oraz pozostałymi badaniami pozostają niezależne od tej oceny.

**Integracja wyszukiwania:** eksperymentalny odczyt indeksu Fourier z dokładnym rankingiem jest dostępny w CLI i aplikacji, z kontrolą sum i wybranych kandydatów w bazie. Wykonano pojedynczą kontrolę przepływu na próbnym indeksie 124 023 kształtów. Pełny eksport, kontrola aktualności całego katalogu i szersze testy integracyjne pozostają otwarte.

**12 grudnia — pełny indeks:** spójny eksport 1 486 853 kwalifikujących się plików dał 441 413 reprezentantów; zbudowano pełny indeks oraz sprawdzono ich skróty, statusy i klucze w bieżącej migawce bazy. Przeprowadzono pojedynczą kontrolę przepływu, testy UI i CLI. Ograniczenia kontroli, związane z oryginałami, niezindeksowanymi duplikatami i możliwymi późniejszymi zmianami, opisano w [dzienniku](ML_EXPERIMENTS.md). Kolejny priorytet według harmonogramu: badania grupowania.

**12 grudnia — grupowanie:** porównano trzy algorytmy i trzy reprezentacje na wspólnej próbce 12 000 z pełnego eksportu; MiniBatchKMeans Fourier-PCA-32 przypisał także pełny eksport 441 413 kształtów. Audyt wykazał, że średnie seed-ARI MiniBatchKMeans skopiowano do KMeans; poprawiono stabilność obu metod bez powtarzania silhouette, bazowych klastrów ani pełnego przypisania. Wybór MiniBatch Fourier zachowano ze względu na koszt pełnego eksportu i odporność na obrót, nie z powodu przewagi stabilności. Szczegóły i polecenie odtworzenia: [dziennik](ML_EXPERIMENTS.md). Wyniki pozostają eksploracyjne.

**12 grudnia — anomalie:** audyt wykrył błąd skali wag 20,743× oraz niezgodność osi perturbacji w starym generatorze; stare wyniki oznaczono jako unieważnione i zachowano lokalnie. Sześć konfiguracji powtórzono na poprawnie znormalizowanych klasach i grupowym podziale podobnych kształtów 7104/2351/2545. Próg i wybór IF Fourier-PCA-32 oparto na tune; testowy F1 wyniósł 0,739. Nie oznacza to trafności na błędach realnych. Szczegóły, surowe ograniczenia i odtworzenie: [dziennik](ML_EXPERIMENTS.md).

Stan: 7 grudnia 2026. Statusy oznaczają: wykonane, przetestowane, wymagające walidacji na większej próbie.

**Stan po korekcie, 8 grudnia 2026:** użytkownik zgłosił zakończenie poprawy plików. Powtórne migawki i przeliczenie cech potwierdziły zgodność bieżącej fotometrii i wektorów w 246 rekordach ocenianych prób oraz w kontrolnej próbce 128 rekordów większego eksportu. Wynik próbki nie potwierdza całej bazy ani historycznej fotometrii. Trzy niemal identyczne pary między pilotem a holdout nadal występują; ocena niezależności oraz dalsze wyniki wymagają uwzględnienia tego ograniczenia. Szczegóły w `ML_EXPERIMENTS.md`.

**Kontrola prób:** nowe migawki porównano automatycznie przy użyciu `ml_snapshot_audit`, a `ml_review_independence` powtórzono na nowych migawkach. Osobnym zadaniem pozostaje kontrola zgodności obrotów we wszystkich metodach oraz ocena zakresu danych spoza prób.

## Plan prowadzący do zakończenia badań wyszukiwania

1. **Zamknąć wybór wariantu** — roboczo Fourier-PCA-32 i 100 kandydatów; ograniczony audyt błędów walidacyjnych opisano w `ML_EXPERIMENTS.md`. Nie rozpoczynać kolejnej szerokiej serii strojenia na tych samych zapytaniach.
2. **Ustalić i zamrozić protokół** — porównanie pełnego rankingu, LSH i Fourier-PCA na identycznych zapytaniach, korpusie i zasadach wykluczania, z jawnym rozliczeniem czasu i pamięci. Projekt poniżej wymaga implementacji i sprawdzenia przed użyciem zbioru testowego.
3. **Niezależna ocena testowa — wykonana** — po zamrożeniu protokołu porównano 100 zapytań i zapisano wyniki per zapytanie. Fourier-PCA-32 odzyskało pełne top-10 dla każdego z nich; ograniczenia korpusu i metadanych są opisane w `ML_EXPERIMENTS.md`. Nie dostrajać modelu na podstawie tych wyników.
4. **Sprawdzić skalowalność — w toku** — przygotowano indeksy 50 000 i 100 000 rzeczywistych kształtów i porównano 100 zapytań walidacyjnych z pełnym rankingiem; szczegóły w `ML_EXPERIMENTS.md`. Audyt trudnego zapytania wykazał zatłoczenie puli podobnymi kształtami już w pełnej przestrzeni FFT. Następnie porównać dobór kandydatów uwzględniający podobne kształty, koszt pracy z bazą i szczyt pamięci procesu. Model pozostaje wytrenowany na poprzednim zbiorze, bez zmiany zamrożonej oceny testowej.
5. **Zbudować kompletny przepływ** — po pozytywnych wynikach połączyć zapisany model i indeks z istniejącym wyszukiwaniem oraz dokładnym rankingiem fotometrycznym.
6. **Pozostałe cele** — grupowanie, wykrywanie nietypowych rozsyłów i porównanie autoenkodera z PCA; osobno rozszerzyć rzeczywiste oceny eksperckie.

Etap wyszukiwania uznajemy za zamknięty po utrwaleniu protokołu, niezależnej ocenie, pomiarze większego indeksu i przygotowaniu działającego przepływu. Wynik niekorzystny dla ML również jest prawidłowym wynikiem badawczym.

### Zamrożony protokół testowy — 7 grudnia 2026

- Model: istniejący Fourier-PCA-32 wytrenowany na 6768 kształtach treningowych; pula 100, dokładny ranking top-10 po obrotach C. Bez ponownego dopasowania na teście.
- Zapytania: 100 identyfikatorów ze zbioru testowego wybranych deterministycznie i równomiernie po uporządkowanych ID; zapisać listę i skrót. Korpus: trening, walidacja i test z poprawionego podziału, bez 112 wykluczonych rekordów. Wszystkie metody używają tego samego korpusu.
- Wykluczyć zapytanie, identyczne skróty i znane warianty tego samego produktu przed ustaleniem rankingu oraz limitu puli. Sprawdzić dostępność metadanych i jawnie policzyć braki; grupy podobieństwa stosowane przy podziale nie są automatycznie tożsame z wariantami produktu.
- Punkt odniesienia: pełne ważone RMSE po 36 obrotach, przy remisach malejący cosinus i rosnący identyfikator. LSH i Fourier-PCA wybierają do 100 dopuszczonych kandydatów i stosują identyczny ranking końcowy; raportować także przypadki z mniejszą pulą.
- Raportować recall dokładnego top-10, rozkład i wyniki dla każdego zapytania, lokalne czasy dostępne w implementacji i pamięć tablicy embeddingów; wyniki i konfigurację zapisać z wersjami, skrótami i środowiskiem. Ekstrakcja, PostgreSQL, pełna pamięć procesu i pełna budowa indeksu katalogowego wymagają osobnego benchmarku. Metryka nie jest oceną ekspercką.
- Ten sam filtr jest stosowany przed limitem we wszystkich metodach; brak metadanych produktu uniemożliwia pełne wykluczenie jego wariantów. LSH może zwrócić mniej niż 100 kandydatów. Zbiór 128 par eksperckich pozostaje odrębny.

**Stan wdrożenia:** `ml_validation_comparison` weryfikuje powiązanie podziału i modeli oraz obsługuje oddzielny tryb testowy o stałych parametrach. Wszystkie trzy metody wykonują dokładny ranking wybranej puli. Pobieranie pełnej kolejności sąsiadów na potrzeby poprawnego filtrowania jest implementacją badawczą, nie pomiarem wydajności produkcyjnej.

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

## Audyt integracyjny 2026-12-08 — kolejność dalszych prac

Punktem wyjścia jest ML `7816c297` i lokalna referencja `origin/main` `61b23ee`; lokalny `main` jest o osiem commitów starszy. Na osobnej gałęzi integracyjnej połączono zmiany obu linii, zachowując historię i artefakty. Zmiany parserów LDT i IES wpływają na wiarygodność parametrów bezwzględnych; zgodność `shape-v2`, zapisanych modeli i wcześniej przetworzonej fotometrii wymaga pomiaru, nie wynika z samej nazwy wersji. Migracja 007 nie została uruchomiona w ramach audytu.

Etap I pozostaje otwarty: konieczne są pełne sprawdzenie 11 211 identyfikatorów i 6768 rekordów treningowych w partiach read-only, kontrola wektorów, skrótów, metadanych i parametrów bezwzględnych, wpływu na grupy oraz testy numeryczne fotometrii. Trzeba także wyjaśnić użycie historycznego `pca32-v5` w aplikacji i CLI. Po zakończeniu audytu i ocenie wpływu na istniejące modele można przejść do porównań walidacyjnych strategii wyszukiwania. Zamrożony test nie służy do strojenia, a nowa metoda wymaga niezależnego testu.

### Wynik kontroli z 9 grudnia 2026

Audyt wszystkich 11 211 wektorów, metadanych i oryginałów oraz ograniczoną kontrolę zgodności konkretnego indeksu źródłowego modelu zakończono; wyniki i ograniczenia opisuje [audyt techniczny](ML_TECHNICAL_AUDIT_20261209.md). Można przygotować kolejne eksperymenty walidacyjne z zachowaniem opisanych ograniczeń strumieni, metadanych i niebitowej zgodności embeddingów.

Oryginały wszystkich 11 211 rekordów głównego eksportu sprawdzono w `E:\zip`; wynik opisuje [audyt techniczny](ML_TECHNICAL_AUDIT_20261209.md). Niezależne potwierdzenie deklaracji producentów pozostaje poza zakresem tego sprawdzenia. Dopuszczono jeden konkretny indeks źródłowy, z zachowaniem szczegółowej kontroli jego integralności.

Walidacja czterech strategii selekcji na 100 zapytaniach została wykonana po zamrożeniu kodu `c64024b`. Pula 100 i rozwinięte grupy uzyskały recall 1,0 w tej próbie, reprezentanci grup 0,633; nie ustalono przewagi wariantu z grupowaniem. Wyniki i ograniczenia: [dziennik eksperymentów](ML_EXPERIMENTS.md). Kolejny priorytet: przypadki niepełnego recall z większego korpusu, w szczególności `991396`, i pomiar zasobów.

Eksploracja trzech trudnych przypadków i dwóch kontroli na 100 tys. kształtów: pula 2000 i rozwinięcie grup odzyskały top-10 we wszystkich pięciu, lecz dla `991396` rozwinięcie obejmowało całą pulę 2000, a grupowanie miało wysoki koszt. Nie wybrano metody na podstawie tej celowej próby; wyniki i ograniczenia: [dziennik](ML_EXPERIMENTS.md). Następny etap: walidacja na szerszym, wcześniej ustalonym zbiorze zapytań, kontrola ryzyka zmiany jakości większego eksportu oraz pełny pomiar online i pamięci.

Porównanie sześciu strategii na 100 uprzednio wybranych zapytaniach walidacyjnych i indeksie 100 000 zakończono: pula 100 Recall@10 0,989, pula 400 1,000, grupy rozwinięte 0,999. Jest to warunkowa próba walidacyjna; wcześniejsze `991396` nie odzyskiwało pełnego top-10 przy puli 400. Przed zamrożeniem rozwiązania potrzebne są dalsza analiza trudnych przypadków, szersza kontrola jakości dużego eksportu, pomiar end-to-end i niezależna próba testowa. Szczegóły: [dziennik](ML_EXPERIMENTS.md).

Audyt 100 000 kształtów indeksu potwierdził zgodność wszystkich zapisanych i przeliczonych wektorów z eksportem; 24 statusy zmieniły się z `valid` na `valid with limitations`, a 4377 rekordów nie ma pełnego klucza produktu. Szczegóły: [dziennik](ML_EXPERIMENTS.md). Pełnego hashowania 100 000 oryginałów nie wykonywano.

Diagnostyka siedmiu niepowodzeń wykazała pominięcia poza pierwszą setką już w pełnych modułach FFT. Audyt 100 000 kształtów potwierdził zgodność wektorów z bieżącą fotometrią; 24 statusy zmieniły się na `valid with limitations`. Pilotaż 20 zapytań z odczytem bazy porównał pule Fourier-PCA 400 i 2000; ta druga zwiększyła medianę lokalnego czasu z 0,168 do 0,390 s, ale odzyskała wcześniej trudny przypadek 991396. Osobna kwerenda LSH SQL była zgodna z selekcją w RAM na 20 zapytaniach. Opisane w [dzienniku](ML_EXPERIMENTS.md) czasy nie stanowią kompletnego benchmarku produkcyjnego. Przed końcowym wyborem i testem nadal potrzebna jest niezależna próba, kontrola nieznanych rodzin i ocena kosztów pełnego przepływu; następnie rzeczywista ocena ekspercka.

Dodatkowy pilot na 20 zapytaniach mierzył pobranie pełnych fotometrii i `compare`: mediana przepływu katalogowego wyniosła 0,519 s dla 400 i 2,079 s dla 2000 kandydatów. Późniejszy pełny ranking klasyczny po pobraniu wszystkich fotometrii opisano poniżej; porównanie nadal nie jest kompletnym benchmarkiem produkcyjnym. Szczegóły: [dziennik](ML_EXPERIMENTS.md).

Po jednozapytaniowym pilocie użytkownik zatwierdził pełny pomiar 20 zapytań. Mediana pełnego klasycznego rankingu wyniosła 98,322 s, p95 119,108 s, maksimum 121,066 s. Dla wszystkich 20 zapytań top-10 miało tę samą kolejność co niezależny ranking wektorowy. To nadal nie jest pełna latencja produkcyjna; szczegóły i ograniczenia: [dziennik](ML_EXPERIMENTS.md).

Wstępna kontrola dostępności materiału dla przyszłej próby niezależnej: poza indeksowanymi 100 000 z eksportu 124 023 kształtów jest 24 023 rekordy. Po sekwencyjnym wykluczeniu ID, skrótów cech i znanych kluczy produktów obecnych w indeksie, źródłowym eksporcie oraz dwóch historycznych próbach ocen pozostało 21 462 rekordy; wśród nich 963 bez pełnego klucza produktu. To wyłącznie kontrola wykonalności oparta na metadanych i identycznych skrótach, nie gotowa ani niezależna próba: nadal trzeba sprawdzić podobieństwo po obrocie, transytywność grup, stan danych i nieznane produkty. Nie wykonano oceny skuteczności na tych kandydatach.

Kandydat badawczy Fourier-PCA-32 z pulą 2000 został zamrożony przed nowym sprawdzianem 100 grupowo odseparowanych zapytań z tej samej populacji i uzyskał Recall@10 1,000 względem rankingu klasycznego. To nie jest zewnętrzna walidacja ani dowód zamienności. Dalszy priorytet: nowa, odseparowana próba do rzeczywistej oceny ekspertów; [metoda, wyniki i ograniczenia](ML_EXPERIMENTS.md).

Przygotowano zaślepioną próbę ekspercką v1: 50 zapytań, 500 pustych par i migawkę 541 różnych rekordów, z oddzielnymi wersjonowanymi zapisami dla oceniających. Wyniki metod w wielu przypadkach pokrywają się, co ogranicza porównanie; szczegóły i instrukcje: [dziennik](ML_EXPERIMENTS.md), [README](../README.md). Następnym krokiem jest rzeczywista ocena człowieka, a nie generowanie etykiet.

**12 grudnia — audyt autoencodera i korekty etapów ML:** `v000500.csv` jest bajtowo identyczny z zatwierdzonym `v000501.csv`; 500/500 par pokryto bez ponownego treningu, a pule rzeczywiste sprawdzono. Fourier-PCA-32 nadal przewyższa AE. Skorygowano wnioski ARI grupowania i badanie anomalii; istniejące duże artefakty i indywidualne oceny pozostają poza Git. Szczegóły i komendy odtworzenia: [dziennik](ML_EXPERIMENTS.md). Etap 4 zakończony.

**12 grudnia — zamknięcie audytu przed integracją:** poprawione sześć konfiguracji anomalii odtworzono ponownie z zamrożonym protokołem i kontrolą SHA-256 przygotowanych wejść. Wynik wyboru pozostaje Isolation Forest / Fourier-PCA-32 (test F1 0,739; wybór/progowanie wyłącznie na tune), wyłącznie dla kontrolowanych zaburzeń. Weryfikacja ARI potwierdziła skopiowanie wartości MiniBatchKMeans do wierszy KMeans; poprawione średnie zapisano w dzienniku. Zatwierdzona migawka obejmuje dokładnie 500/500 par, bez rozbieżności względem `v000500.csv`, a zmierzone pule wynoszą 2 000 na zapytanie. Testy i sumy artefaktów: [zagregowany audyt](ml_audit_results_20261212.json). Pozostałe etapy: integracja zweryfikowanych metod, regresja całej aplikacji, końcowe raporty i zamrożenie do 24 grudnia.

**12 grudnia — etap 5 integracji:** zapisane manifesty MiniBatchKMeans Fourier-PCA-32 i IF Fourier-PCA-32 mają niezależne bazy PCA oraz SHA-256; binarne artefakty pozostają lokalne. Odtworzono 100% etykiet istniejącego pełnego grupowania i wykonano batchowy scoring 441 413 kształtów (46,07 s, peak RSS 211 808 256 B) z checkpointem. UI/CLI korzystają ze wspólnej ścieżki inferencji i nie trenują modeli przy odświeżaniu; wyszukiwanie i jakość danych pozostają rozdzielone od nietypowości. Instrukcja i komendy: [ML_DEPLOYMENT.md](ML_DEPLOYMENT.md). Kontrole integracyjne/regresyjne i zgodność wyników opisano w dzienniku eksperymentów. Następny krok: zamknięcie raportów i zamrożenie wersji do 24 grudnia.

## Zamknięcie projektu — 12 grudnia 2026

Etapy 1–5 harmonogramu zakończono, a etap 6 jest w realizacji na gałęzi integracyjnej. Zbiorcze zweryfikowane wyniki i materiały do pracy: [ML_FINAL_RESULTS.md](ML_FINAL_RESULTS.md). Nie powtarzać eksportu, treningów ani zamkniętych eksperymentów. Nie używać 500 ocen do strojenia. Nie interpretować przekroczeń syntetycznego progu IF jako błędów.

| Termin | Priorytet końcowy | Status |
|---|---|---|
| 12–14 grudnia | Poprawki UI, raport końcowy, tabele/figury, manifest i kopia lokalna; pełna regresja; kandydat zamrożenia | W toku, bez nowych badań |
| 15–21 grudnia | Wyłącznie poprawki wykryte przez recenzję materiałów lub regresję; weryfikacja wdrożenia na zapisanych artefaktach | Nie rozszerzać funkcji ani modeli |
| 22–24 grudnia | Zamknięcie wyników do pracy, zamrożenie aplikacji i manifestu wydania | Termin zamrożenia |
| 25–27 grudnia | Tylko poprawki błędów, składu pracy i reprodukowalności | Wewnętrzny termin zakończenia |
| 28–31 grudnia | Rezerwa na odbiór i pakowanie pracy/aplikacji | Nie planować eksperymentów |
| 1 stycznia 2027 | Nieprzekraczalny termin oddania | Bezwzględny |

Bramka końcowa: raporty muszą zachować rozdział walidacji, zamrożonego testu, eksploracji i pomiarów wydajności; kopia artefaktów ma być zweryfikowana SHA-256, bez PostgreSQL i indywidualnych ocen. Jeżeli błąd nie blokuje poprawności ani odtworzenia, odnotować go jako ograniczenie zamiast rozpoczynać nowe badanie.
