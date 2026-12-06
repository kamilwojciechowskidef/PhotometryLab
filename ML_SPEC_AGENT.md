# Specyfikacja modułu ML – analiza plików fotometrycznych

## 1. Kontekst i cel projektu

Praca magisterska: **Analiza porównawcza plików fotometrycznych różnych producentów z wykorzystaniem sztucznej inteligencji i implementacją autorskiego narzędzia informatycznego**.

Celem modułu jest automatyczna analiza rozsyłów światłości opraw oświetleniowych zapisanych w plikach IES i LDT. System ma wspierać projektanta oświetlenia w analizie dużych zbiorów danych i wyszukiwaniu potencjalnych zamienników fotometrycznych.

Zaakceptowany kierunek: przede wszystkim uczenie bez nadzoru (unsupervised learning), uzupełnione klasycznymi metodami matematycznymi i fotometrycznymi. Głównym osiągnięciem badawczym ma być porównanie klasycznego wyszukiwania z podejściem hybrydowym, wykorzystującym wyuczoną reprezentację rozsyłu do wyszukania kandydatów i klasyczne miary do ich końcowej oceny.

Moduł powinien realizować cztery zadania:

1. Redukcja wymiarowości i uczenie reprezentacji rozsyłów.
2. Grupowanie podobnych charakterystyk fotometrycznych.
3. Wykrywanie nietypowych charakterystyk.
4. Wyszukiwanie podobnych opraw i potencjalnych zamienników.

Wizualizacja wyników jest funkcją wspierającą, a nie odrębnym celem predykcyjnym.

## 2. Instrukcje dla agenta

- Przed implementacją przeanalizuj istniejące repozytorium, pipeline przetwarzania danych, format przechowywania charakterystyk oraz istniejące miary podobieństwa. Wykorzystaj istniejące moduły zamiast je bez potrzeby przepisywać.
- Rozdziel przetwarzanie danych, trening, inferencję, wyszukiwanie, ewaluację i interfejs użytkownika.
- Nie trenuj modeli przy każdym zapytaniu użytkownika. Trening wykonuj offline, zapisuj artefakty i wykorzystuj je przy inferencji.
- Nie zakładaj dostępności etykiet klas, anomalii ani zamienników. Jeżeli są dostępne, najpierw sprawdź ich pochodzenie i wiarygodność.
- Nie używaj producenta, identyfikatora produktu ani nazwy oprawy jako cech modelu podobieństwa fotometrycznego. Używaj ich jako metadanych i filtrów.
- Nie wymyślaj wyników badań, parametrów istniejącej bazy ani uzyskanych czasów wykonania. Wszystkie wartości eksperymentalne muszą pochodzić z rzeczywistych uruchomień.
- Ustalaj hiperparametry na podstawie eksperymentów, a nie arbitralnych założeń. Wartości podane niżej są punktami startowymi, nie wymaganymi wynikami.
- Utrzymuj powtarzalność eksperymentów, wersjonowanie konfiguracji, zbioru danych i artefaktów oraz testy poprawności.
- Nie modyfikuj niepowiązanych części projektu i nie dodawaj modeli wyłącznie w celu zwiększenia ich liczby.

## 3. Dane wejściowe

Według aktualnej wersji pracy każda ujednolicona macierz światłości zawiera 684 wartości. Przed implementacją sprawdź rzeczywisty kontrakt danych w repozytorium: układ i kolejność współrzędnych kątowych, jednostki, konwencję orientacji, sposób normalizacji oraz reprezentację brakujących wartości.

W pracy wskazano około 1,5 mln pozyskanych pozycji katalogowych. Nie jest to potwierdzona liczba unikalnych, prawidłowych rozsyłów. Liczebność zbioru do treningu i eksperymentów należy ustalić po walidacji, deduplikacji i kwalifikacji danych.

### 3.1. Przygotowanie charakterystyk

- Odczyt IES/LDT i sprawdzenie poprawności danych.
- Ujednolicenie układu współrzędnych, orientacji, jednostek i siatki kątowej; rozwinięcie zadeklarowanych symetrii.
- Interpolacja zgodna z przyjętą metodyką; nie zastępuj nieznanych obszarów zerami bez uzasadnienia fizycznego.
- Rozdzielenie bezwzględnych wartości światłości od reprezentacji opisującej sam kształt rozsyłu.
- Normalizacja kształtu względem strumienia świetlnego, jeżeli jest poprawnie wyznaczalny; zachowaj strumień i pozostałe parametry bezwzględne oddzielnie. Charakterystyki umożliwiające tylko porównanie kształtu odpowiednio oznacz.
- Uwzględnienie wag kąta bryłowego. Dla odległości euklidesowej odpowiadającej ważonej sumie kwadratów różnic stosuj wektor z elementami `sqrt(w_i) * I_norm_i`, gdzie `w_i` jest kątem bryłowym komórki siatki lub odpowiednią wagą kwadratury. Nie licz dwukrotnie kierunków równoważnych na biegunach lub na granicy okresowości.
- Deduplikacja identycznych rozsyłów i identyfikacja rodzin niemal identycznych charakterystyk, bez utraty powiązań z produktami katalogowymi.
- Zachowanie informacji o jakości i pochodzeniu danych.

Rozróżnij porównanie w ustalonej orientacji montażowej od opcjonalnego porównania po dopuszczonym obrocie. Nie obracaj automatycznie rozsyłów w sposób usuwający istotną asymetrię użytkową.

### 3.2. Warianty reprezentacji do porównania

| Wariant | Reprezentacja |
| --- | --- |
| A | 684 ujednolicone i znormalizowane wartości światłości, z uwzględnieniem wag przestrzennych |
| B | Wektor parametrów fotometrycznych wyznaczonych z charakterystyki |
| C | Reprezentacja rozsyłu (np. PCA lub autoenkoder) połączona z wybranymi parametrami fotometrycznymi |

Przykładowe parametry fotometryczne: strumień świetlny, maksymalna światłość, kierunek maksimum, kąty rozsyłu w zdefiniowanych przekrojach, wskaźniki symetrii, udział strumienia w dolnej i górnej półprzestrzeni, udziały strumienia w strefach kątowych.

Dla rozsyłów wielomodalnych lub asymetrycznych nie narzucaj jednej wartości kąta rozsyłu bez określenia metody i jej ograniczeń. Parametry bezwzględne i opisujące kształt analizuj oddzielnie lub łącz z jawnie określonymi wagami. Dopasuj skalowanie cech wyłącznie na zbiorze treningowym; nie stosuj automatycznie standaryzacji każdego punktu kątowego, jeśli zmienia to znaczenie fizyczne odległości.

## 4. Zestaw metod i modeli

| Metoda | Rola | Priorytet | Implementacja proponowana |
| --- | --- | --- | --- |
| PCA | Liniowa redukcja wymiarowości | Podstawowy | scikit-learn: PCA / IncrementalPCA |
| K-Means | Grupowanie | Podstawowy | scikit-learn: KMeans / MiniBatchKMeans |
| HDBSCAN | Grupowanie gęstościowe | Podstawowy, z ograniczeniem skali | scikit-learn: HDBSCAN |
| Isolation Forest | Wykrywanie anomalii | Podstawowy | scikit-learn: IsolationForest |
| Local Outlier Factor | Lokalne anomalie | Porównawczy | scikit-learn: LocalOutlierFactor |
| Nearest Neighbors | Wyszukiwanie podobnych opraw | Podstawowy | scikit-learn: NearestNeighbors; opcjonalnie FAISS |
| Autoencoder | Nieliniowe uczenie reprezentacji | Rozszerzenie badawcze | PyTorch |
| PCA 2D, t-SNE | Wizualizacja | Uzupełniający | scikit-learn |

PCA i t-SNE są metodami transformacji danych, a Nearest Neighbors w tym zastosowaniu jest algorytmem wyszukiwania sąsiadów, nie nadzorowanym klasyfikatorem k-NN. Nie przedstawiaj wszystkich metod jako modeli predykcyjnych.

### 4.1. PCA – redukcja wymiarowości

**Cel:** wyuczenie skompresowanej, liniowej reprezentacji kształtu rozsyłu, przydatnej do grupowania, wyszukiwania i analizy anomalii.

- Wejście: przygotowany wektor rozsyłu lub inna badana reprezentacja.
- Wyjście: wektor składowych głównych (embedding).
- Zbadaj warianty zachowujące 90%, 95% oraz 99% wariancji, a także ustaloną liczbę składowych (np. 32), o ile jest uzasadniona danymi.
- Zapisuj liczbę składowych, wyjaśnioną wariancję, parametry transformacji oraz metryki zachowania sąsiedztwa.
- Przy dużej bazie zastosuj IncrementalPCA lub dopasowanie na reprezentatywnej próbce, następnie transformuj dane partiami.
- Nie utożsamiaj wysokiej wyjaśnionej wariancji z gwarancją zachowania fotometrycznie istotnych różnic. Weryfikuj jakość wyszukiwania i błąd rekonstrukcji.

### 4.2. K-Means – grupowanie rozsyłów

**Cel:** automatyczne wydzielanie grup opraw o podobnych charakterystykach.

- Wejście: PCA, autoenkoder lub parametry fotometryczne.
- Wyjście: identyfikator klastra, centroid, odległość od centroidu; przykładowe rzeczywiste rozsyły najbliższe centroidowi.
- Eksperymentalnie dobierz liczbę klastrów `k`.
- Oceniaj Silhouette Score, stabilność względem inicjalizacji i próbkowania oraz interpretowalność fotometryczną.
- Dla dużych zbiorów porównaj MiniBatchKMeans z klasycznym KMeans na podzbiorze.
- Nazwy grup (np. wąskie, szerokie, asymetryczne, batwing) nadawaj dopiero po analizie wyników. Nie zakładaj, że takie klastry na pewno powstaną.

### 4.3. HDBSCAN – grupowanie gęstościowe

**Cel:** identyfikacja naturalnych skupisk bez uprzedniego ustalania liczby grup.

- Wejście: przygotowane wektory w przestrzeni cech.
- Wyjście: etykiety klastrów, obserwacje nieprzypisane (szum), dostępne miary przynależności.
- Zbadaj wpływ `min_cluster_size`, `min_samples` i reprezentacji wejściowej.
- Porównaj wyniki z K-Means: liczba klastrów, stabilność, interpretacja, odsetek obserwacji nieprzypisanych i jakość skupień.
- Nie interpretuj automatycznie etykiety szumu jako błędu pliku.
- Rozpocznij od reprezentatywnych podzbiorów. Nie uruchamiaj na całej bazie bez pomiarów pamięci i czasu.
- Standardowy HDBSCAN w scikit-learn nie zapewnia typowej metody `predict` dla nowych punktów. Grupowanie może być wykonywane offline; jeśli wymagane jest przypisywanie nowych opraw, zaprojektuj i zweryfikuj osobną strategię lub odpowiednią implementację umożliwiającą przybliżone przypisanie.

### 4.4. Isolation Forest – wykrywanie nietypowych charakterystyk

**Cel:** ustalenie, które rozsyły odbiegają od dominujących wzorców w bazie.

- Wejście: przygotowane cechy rozsyłu, PCA lub autoenkoder.
- Wyjście: wynik nietypowości (anomaly score), opcjonalnie flaga przekroczenia progu.
- Zbadaj wpływ liczby drzew, wielkości próbki oraz sposobu ustalania progu.
- Ujednolić kierunek wyniku w API: większy wynik powinien oznaczać większą nietypowość. Uwzględnij konwencję `score_samples` w scikit-learn.
- Przedstaw użytkownikowi rozsył, wynik, charakterystyki porównawcze oraz ewentualne flagi walidacyjne.
- Nie usuwaj automatycznie obserwacji uznanych przez model za nietypowe. Nietypowa optyka może być poprawna i wartościowa.

Walidacja strukturalna i fizyczna pliku (np. błędne jednostki, brak danych, niedopuszczalne wartości) pozostaje osobnym mechanizmem, niezależnym od wyniku ML.

### 4.5. Local Outlier Factor – lokalne anomalie

**Cel:** identyfikacja rozsyłów o mniejszej lokalnej gęstości niż ich sąsiedzi.

- Stosuj jako metodę porównawczą dla Isolation Forest.
- Zbadaj wpływ liczby sąsiadów i metryki odległości.
- Porównuj jakość detekcji na tych samych przypadkach referencyjnych.
- Jeśli model ma oceniać nowe, niewidziane wcześniej oprawy, użyj odpowiedniego trybu `novelty=True` i nie oceniaj w tym trybie jakości predykcji na danych treningowych tak, jak na nowych danych.
- Ze względu na koszt wyszukiwania sąsiadów rozpocznij od ograniczonych podzbiorów.

### 4.6. Nearest Neighbors – wyszukiwanie podobnych opraw

**Cel:** najważniejsza funkcja użytkowa systemu: wgranie charakterystyki referencyjnej i uzyskanie rankingu potencjalnych zamienników.

Porównywane podejścia:

1. Klasyczne wyszukiwanie: dokładne porównanie charakterystyki referencyjnej z zakwalifikowanymi charakterystykami bazy za pomocą ustalonej miary fotometrycznej.
2. PCA + Nearest Neighbors: wyszukanie sąsiadów w wyuczonej przestrzeni liniowej.
3. Autoencoder + Nearest Neighbors: wyszukanie sąsiadów w wyuczonej przestrzeni nieliniowej.
4. Podejście hybrydowe: wyszukanie kandydatów w przestrzeni PCA lub autoenkodera i ponowne uszeregowanie według klasycznych miar na pełnych rozsyłach.

Przebieg zapytania hybrydowego:

1. Wczytaj plik IES/LDT i przygotuj go identycznie jak dane treningowe.
2. Zastosuj zapisaną transformację PCA lub enkoder.
3. Wyszukaj `M` kandydatów (początkowo np. 100; dobierz eksperymentalnie).
4. Uwzględnij filtry użytkownika, np. innych producentów, zakres strumienia świetlnego, moc, dostępność wymaganych danych.
5. Oblicz dokładną miarę podobieństwa pełnych rozsyłów dla kandydatów.
6. Zwróć najlepsze `K` wyników wraz z metadanymi, wartościami miar i wizualizacją różnic.

Filtry stosuj przed wyszukiwaniem lub rozszerzaj pulę kandydatów, aby filtrowanie nie usuwało wszystkich właściwych wyników. Nie ograniczaj wyszukiwania sztywno do jednego klastra, ponieważ potencjalne zamienniki mogą leżeć na granicy grup.

Warianty miar klasycznych: ważona RMSE, podobieństwo cosinusowe, korelacja oraz miary opisane przez Bergena i Gassmanna. Wykorzystaj istniejące implementacje po sprawdzeniu zgodności ze źródłami; jawnie określ normalizację, orientację i znaczenie skali wyniku.

Przy dużej bazie rozważ FAISS lub inny indeks wektorowy dopiero po wykonaniu benchmarku. Porównaj koszt budowy indeksu, pamięć, opóźnienie i utratę trafności wyników. Nie zakładaj, że redukcja wymiarów automatycznie przyspieszy cały pipeline.

Wynik podobieństwa nie jest prawdopodobieństwem zamienności. Jeżeli prezentowana jest skala procentowa, musi wynikać z określonej miary i mieć udokumentowaną interpretację.

### 4.7. Autoencoder – nieliniowa reprezentacja rozsyłu

**Cel:** sprawdzenie, czy sieć neuronowa uczy się reprezentacji bardziej użytecznej dla analizy fotometrycznej niż PCA.

Proponowana architektura startowa MLP:

```text
Encoder: 684 -> 256 -> 64 -> 32
Decoder: 32 -> 64 -> 256 -> 684
```

Wymiar latentny: 32 jako punkt startowy. Porównuj z PCA o takiej samej liczbie wymiarów oraz z wariantami PCA dobranymi według wyjaśnionej wariancji.

- Trenuj model do rekonstrukcji przygotowanego wektora rozsyłu.
- Stosuj MSE na wektorach już przemnożonych przez pierwiastek wag kąta bryłowego albo równoważną ważoną funkcję straty na niezważonych wektorach. Nie stosuj tych wag dwukrotnie.
- Zapisuj najlepszy model według walidacyjnej funkcji straty; stosuj kontrolę przeuczenia, np. early stopping.
- Zapisuj sam enkoder do inferencji, konfigurację modelu oraz wymagane transformacje danych.
- Używaj embeddingu do wyszukiwania i grupowania, a błędu rekonstrukcji jako dodatkowej miary nietypowości.
- Oceń oddzielnie jakość rekonstrukcji oraz jakość sąsiedztwa. Niski błąd rekonstrukcji nie gwarantuje prawidłowego rankingu opraw.
- Nie zakładaj przewagi autoenkodera nad PCA. W przypadku braku poprawy prostszy model może być preferowany.

Jeżeli zasoby obliczeniowe lub liczebność zbioru okażą się niewystarczające, traktuj autoenkoder jako rozszerzenie eksperymentalne, a nie warunek ukończenia podstawowej aplikacji.

### 4.8. PCA 2D i t-SNE – wizualizacja

**Cel:** prezentacja struktury zbioru, klastrów i obserwacji nietypowych na mapie 2D.

- Koloruj punkty według klastrów, opcjonalnie producenta, parametrów lub stopnia nietypowości.
- Umożliwiaj podgląd charakterystyki wskazanej oprawy.
- t-SNE obliczaj offline na reprezentatywnej próbce.
- Nie wykorzystuj współrzędnych t-SNE jako głównej reprezentacji do wyszukiwania, grupowania lub mierzenia odległości fotometrycznych.
- Nie interpretuj odległości pomiędzy odległymi skupiskami t-SNE jako obiektywnej miary różnic rozsyłów.

## 5. Architektura logiczna

```mermaid
flowchart TD
    A[Baza IES i LDT] --> B[Walidacja, interpolacja, normalizacja]
    B --> C[Pełny rozsył i parametry fotometryczne]
    C --> D[PCA]
    C --> E[Autoencoder]
    C --> F[Klasyczne miary fotometryczne]
    D --> G[Wektory cech]
    E --> G
    G --> H[K-Means i HDBSCAN]
    G --> I[Isolation Forest i LOF]
    G --> J[Nearest Neighbors]
    J --> K[Lista kandydatów]
    F --> L[Dokładny ranking]
    K --> L
    H --> M[Interfejs i raporty]
    I --> M
    L --> M
    G --> N[PCA 2D i t-SNE]
    N --> M
```

### 5.1. Tryb offline

Przygotowanie zbioru, deduplikacja, podział danych, trening PCA/autoenkodera, trening modeli grupowania i anomalii, obliczenie embeddingów katalogu, budowa indeksu sąsiadów, obliczenie wizualizacji oraz ewaluacja.

### 5.2. Tryb online

Walidacja zapytania użytkownika, zastosowanie zapisanej transformacji, ocena nietypowości, wyszukanie kandydatów, dokładny ranking, prezentacja i porównanie charakterystyk. Nie wymagaj dostępności modeli eksperymentalnych do uruchomienia klasycznych funkcji aplikacji.

### 5.3. Artefakty i kontrakty

Każdy zapisany model/indeks powinien posiadać metadane obejmujące wersję danych, konfigurację przygotowania charakterystyk, wersję formatu wejściowego, hiperparametry, wymiar wektora, metrykę odległości, wersję biblioteki i identyfikator eksperymentu. Nie ładuj niespójnych wersji transformacji i indeksu.

Proponowane wyniki API (dopasuj do istniejącej architektury):

- Wynik wyszukiwania: ID oprawy, producent, metadane, odległość wektorowa, klasyczna miara podobieństwa, różnica strumienia, pozycja w rankingu.
- Wynik grupowania: ID oprawy, metoda, ID klastra, informacja o szumie, dostępne miary odległości lub przynależności.
- Wynik anomalii: ID oprawy, metoda, anomaly score, próg, flaga nietypowości, niezależne flagi jakości danych.

## 6. Metodyka badań eksperymentalnych

| Problem | Porównywane metody | Kryteria oceny |
| --- | --- | --- |
| Redukcja wymiarowości | PCA vs autoenkoder | Błąd rekonstrukcji, zachowanie sąsiedztwa, czas, pamięć |
| Grupowanie | K-Means vs HDBSCAN | Silhouette Score, stabilność, interpretacja fotometryczna, udział szumu |
| Anomalie | Isolation Forest vs LOF vs błąd rekonstrukcji autoenkodera | Precision, Recall, F1, opcjonalnie PR-AUC na oznaczonym zbiorze |
| Wyszukiwanie | Klasyczne vs PCA+NN vs autoenkoder+NN vs hybrydowe | Recall@K, Precision@K, czas wyszukiwania, pamięć |
| Skalowalność | Dokładne vs zredukowane/indeksowane wyszukiwanie | Opóźnienie, czas budowy indeksu, zużycie pamięci, przepustowość |

### 6.1. Podział danych i zapobieganie przeciekowi informacji

- Rozdziel dane treningowe, walidacyjne i testowe przed dopasowaniem transformacji oraz doborem hiperparametrów.
- Utrzymuj warianty tej samej rodziny opraw oraz identyczne i niemal identyczne rozsyły w tej samej części podziału, gdy celem jest ocena generalizacji.
- Rozważ dodatkowy scenariusz z producentem niewidzianym podczas treningu, jeśli dane na to pozwalają.
- Przy wyszukiwaniu rozdziel zapytania od referencyjnego katalogu, wyklucz dopasowanie pliku do samego siebie. Zdefiniuj jawnie, czy wyszukiwanie duplikatów jest osobnym scenariuszem.
- Fit PCA, skalowania i modeli wykonuj wyłącznie na odpowiednich danych treningowych. Katalog może zawierać nowe oprawy transformowane już zamrożonym modelem.
- Zapisuj ziarna losowe, identyfikatory podziałów i wersje danych.

### 6.2. Ocena wyszukiwania

Dwa odrębne punkty odniesienia:

- **Zgodność z klasycznym wyszukiwaniem:** dokładny ranking uzyskany na pełnych rozsyłach. Recall@K mierzy, na ile metoda zredukowana lub hybrydowa odtwarza klasyczne top-K. Dodatkowo mierz, ile elementów dokładnego top-K znajduje się w puli M kandydatów przed ponownym rankingiem.
- **Przydatność praktyczna:** niezależnie zweryfikowane pary opraw lub zestawy istotnych wyników (ocena ekspercka bądź zdefiniowane scenariusze fotometryczne). Precision@K i Recall@K obliczaj tylko względem zdefiniowanych etykiet istotności. Jeżeli oceniono tylko część kandydatów, udokumentuj ograniczenie kompletności etykiet.

Zgodność z metodą klasyczną nie jest dowodem rzeczywistej zamienności. Badanie powinno pokazać kompromis pomiędzy jakością i kosztem wyszukiwania. Dla końcowego rankingu wykorzystującego tę samą miarę co baseline nie oczekuj przewagi nad dokładnym rankingiem według tej miary; potencjalną korzyścią jest szybkość przy zachowaniu trafności.

### 6.3. Ocena grupowania

Oblicz Silhouette Score dla porównywalnej przestrzeni i metryki. Przy HDBSCAN podaj osobno udział punktów odrzuconych jako szum i jasno określ, czy zostały wyłączone z obliczeń. Dla dużych zbiorów użyj zdefiniowanej, powtarzalnej próbki. Weryfikuj klastry także poprzez rzeczywiste krzywe fotometryczne, rozkłady cech oraz stabilność; sam wysoki Silhouette Score nie potwierdza sensu fotometrycznego grup.

### 6.4. Ocena wykrywania anomalii

Przygotuj mniejszy zbiór zweryfikowanych przypadków oraz kontrolowane anomalie syntetyczne (np. lokalne zaburzenie wartości światłości, nieuzasadnione skoki lub zmiana części charakterystyki). Oddziel dane niepoprawne technicznie od poprawnych, ale rzadkich rozsyłów. Nie oceniaj modelu wyłącznie na syntetycznych zakłóceniach ani nie traktuj jego własnych wskazań jako prawdziwych etykiet.

### 6.5. Benchmarki

Mierz trening i inferencję osobno. Podaj rozmiar danych, sprzęt, konfigurację, czas budowy indeksu, pamięć i czasy zapytań (np. mediana i p95). Używaj tych samych zapytań i filtrów dla porównywanych metod. Raportuj również koszt dokładnego ponownego rankingu.

## 7. Kolejność implementacji

### Etap 1 – działający baseline

- [ ] Audyt istniejącej reprezentacji 684 wartości i pipeline danych.
- [ ] Walidacja, deduplikacja i przygotowanie zbioru eksperymentalnego.
- [ ] Implementacja lub weryfikacja klasycznych miar podobieństwa.
- [ ] Dokładne wyszukiwanie top-K i pomiar kosztu.

### Etap 2 – podstawowy moduł ML

- [ ] PCA / IncrementalPCA i zapis transformacji.
- [ ] Nearest Neighbors w przestrzeni PCA.
- [ ] Hybrydowe wyszukiwanie z dokładnym ponownym rankingiem.
- [ ] K-Means / MiniBatchKMeans.
- [ ] Isolation Forest.
- [ ] Podstawowa ewaluacja i integracja z aplikacją.

### Etap 3 – metody porównawcze i wizualizacja

- [ ] HDBSCAN na reprezentatywnych podzbiorach.
- [ ] LOF i porównanie z Isolation Forest.
- [ ] Wizualizacja PCA 2D oraz t-SNE.
- [ ] Porównanie reprezentacji A/B/C.

### Etap 4 – rozszerzenie neuronowe i skalowanie

- [ ] Autoencoder w PyTorch.
- [ ] Porównanie embeddingów PCA i autoenkodera.
- [ ] Ocena błędu rekonstrukcji w detekcji anomalii.
- [ ] Benchmark i ewentualne wdrożenie FAISS, jeżeli skala danych tego wymaga.
- [ ] Końcowe eksperymenty, raporty i udokumentowanie ograniczeń.

## 8. Kryteria akceptacji

- [ ] Wszystkie porównywane metody korzystają z jawnie opisanych, powtarzalnych reprezentacji danych.
- [ ] System potrafi wczytać nową oprawę i zwrócić ranking podobnych charakterystyk bez ponownego treningu.
- [ ] Dostępna jest klasyczna metoda referencyjna oraz co najmniej wariant hybrydowy PCA + NN + dokładny ranking.
- [ ] Grupowanie i detekcja nietypowości są dostępne niezależnie od wyszukiwania.
- [ ] Model nie utożsamia nietypowości z błędem danych, a podobieństwa z gwarancją zamienności.
- [ ] Zapisane modele i indeksy są odtwarzalne i zgodne z aktualnym kontraktem danych.
- [ ] Testy sprawdzają m.in. kształt macierzy, spójność transformacji, identyczne rozsyły, zmianę skali strumienia, obsługę orientacji, brakujące lub błędne dane i wykluczenie dopasowania do samego siebie.
- [ ] Wyniki eksperymentów są zapisane z konfiguracją oraz umożliwiają porównanie jakości, czasu i pamięci.
- [ ] Ostateczne modele wybiera się na podstawie wyników badań; brak poprawy względem metod klasycznych jest dopuszczalnym wynikiem naukowym.

## 9. Zakres wyłączony i ograniczenia

Nie wprowadzać na obecnym etapie Random Forest, XGBoost, LSTM ani dużych modeli językowych: przyjęte problemy nie uzasadniają ich stosowania bez nowych danych, etykiet lub wymagań.

System rekomenduje **potencjalne zamienniki fotometryczne**, nie potwierdza pełnej zamienności produktu. Pełna ocena wymaga dodatkowych parametrów (m.in. strumień, moc, wymiary, montaż, właściwości elektryczne) i w razie potrzeby obliczeń dla konkretnej instalacji oświetleniowej.

Główne ryzyka: brak etykiet, niezrównoważony udział producentów, powielone rozsyły w katalogu, ograniczenia rozdzielczości kątowej, różnice orientacji, koszt pamięci i obliczeń, utrata lokalnych cech przy redukcji wymiarowości oraz niejednoznaczność pojęcia anomalii.

## 10. Powiązanie z pracą magisterską

- 5.1. Reprezentacja danych na potrzeby uczenia maszynowego: warianty A/B/C, PCA i autoenkoder.
- 5.2. Grupowanie charakterystyk fotometrycznych: K-Means i HDBSCAN.
- 5.3. Wykrywanie nietypowych charakterystyk: Isolation Forest, LOF, opcjonalnie błąd rekonstrukcji autoenkodera.
- 5.4. Wyszukiwanie podobnych opraw: Nearest Neighbors i podejście hybrydowe.
- 5.5. Porównanie podejścia klasycznego i uczenia maszynowego: metryki, założenia i metodyka.
- Rozdział 6: architektura, implementacja, interfejs i testy aplikacji.
- Rozdział 7: rzeczywiste wyniki eksperymentów, porównanie metod, użyteczność i ograniczenia.

## 11. Literatura projektowa

Materiały dostępne w projekcie, które należy wykorzystać przy opracowaniu teorii i metodyki:

- `Temat_Pracy.docx` – uzgodniony cel i ramowy zakres pracy.
- `Plan_pracy_magisterskiej.docx` – struktura rozdziałów, zwłaszcza 5–7.
- `Praca_Magisterska_Wojciechowski_Kamil.docx` – aktualny stan pracy i opis przygotowania danych.
- Bergen, A. S. J. (2012). *A practical method of comparing luminous intensity distributions*.
- Gassmann, F., Krueger, U., Bergen, T., Schmidt, F. (2017). *Comparison of luminous intensity distributions* (publikacja online w 2015 r.).
- James, G. i in. (2023). *An Introduction to Statistical Learning with Applications in Python*.
- Hastie, T., Tibshirani, R., Friedman, J. *The Elements of Statistical Learning*, wyd. 2.
- Müller, A. C., Guido, S. (2016). *Introduction to Machine Learning with Python*.
- Rousseeuw, P. J. (1987). *Silhouettes: a graphical aid to the interpretation and validation of cluster analysis*.
- van der Maaten, L., Hinton, G. (2008). *Visualizing Data using t-SNE*.
- Pedregosa, F. i in. (2011). *Scikit-learn: Machine Learning in Python*.

Przed cytowaniem konkretnych twierdzeń lub wzorów sprawdź odpowiednie fragmenty źródeł. Dla Isolation Forest, LOF, HDBSCAN i autoenkoderów uzupełnij literaturę o publikacje właściwe dla zastosowanych metod oraz dokumentację użytej wersji bibliotek. Nie przypisuj powyższym źródłom twierdzeń, których nie potwierdzają.

## 12. Status ustaleń

Kierunek i zestaw metod zostały zaakceptowane przez autora pracy w rozmowie projektowej. Nie jest to potwierdzenie odrębnej akceptacji promotora. Szczegóły architektury, wartości hiperparametrów, kolejność etapów, kontrakty API i kryteria techniczne są propozycją implementacyjną dla agenta, do zweryfikowania po analizie repozytorium i danych. Specyfikacja nie stwierdza, że jakikolwiek model został już zaimplementowany lub wytrenowany.
