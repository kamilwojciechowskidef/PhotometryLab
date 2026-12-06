# PhotometryLab – dalszy rozwój modułu ML i realizacja badań

Kontynuujemy rozwój PhotometryLab na potrzeby pracy magisterskiej. Dotychczasowy kierunek projektu został zaakceptowany. Zachowujemy istniejącą architekturę, bazę PostgreSQL, Python, Streamlit oraz dotychczasowe mechanizmy analizy fotometrycznej.

Od teraz głównym priorytetem jest **opracowanie docelowego modułu uczenia maszynowego oraz przeprowadzenie rzetelnych, odtwarzalnych badań eksperymentalnych**, a nie dalsza rozbudowa interfejsu.

## 1. Przygotowanie do pracy

Przed rozpoczęciem implementacji:

- Przeanalizuj aktualny stan repozytorium i istniejące zmiany.
- Zapoznaj się z `AGENTS.md`, `README.md`, dokumentacją w `docs/`, protokołem ML oraz wynikami pilotażu.
- Uwzględnij założenia z `ML_SPEC_AGENT.md`, jeżeli dokument znajduje się w projekcie.
- Sprawdź strukturę lokalnej bazy danych i dostępność przygotowanych cech.
- Zweryfikuj istniejące testy oraz zależności.
- Przygotuj szczegółowy plan dalszej implementacji i zapisz go w `docs/ML_ROADMAP.md`.

Nie twórz ponownie mechanizmów, które już istnieją i działają prawidłowo. Wykorzystuj obecny kod.

## 2. Główny cel modułu ML

System powinien realizować cztery podstawowe zadania:

1. Uczenie reprezentacji charakterystyk fotometrycznych.
2. Automatyczne grupowanie podobnych rozsyłów światłości.
3. Wykrywanie nietypowych charakterystyk fotometrycznych.
4. Efektywne wyszukiwanie opraw o podobnych właściwościach fotometrycznych.

Głównym eksperymentem badawczym będzie porównanie klasycznych metod wyszukiwania z podejściami wykorzystującymi uczenie maszynowe.

Nie zakładaj z góry, że ML okaże się skuteczniejsze od metod klasycznych. Wyniki mają wynikać z eksperymentów.

## 3. Etap I – audyt i poprawność istniejącego rozwiązania

W pierwszej kolejności:

- Zweryfikuj poprawność parserów IES/LDT, interpolacji, normalizacji oraz wag wynikających z kąta bryłowego.
- Sprawdź zgodność deklarowanych zależności z kodem, szczególnie wykorzystanie `np.trapezoid()` i minimalną wersję NumPy.
- Zweryfikuj spójność uwzględniania orientacji i obrotu rozsyłów pomiędzy klasycznymi metodami, LSH i ML.
- Zbadaj stabilność kanonicznej reprezentacji rozsyłu przy niewielkich zmianach danych.
- Zapewnij możliwość wykluczania oprawy referencyjnej, identycznych rozsyłów oraz wariantów tego samego produktu z wyników wyszukiwania.
- Uzupełnij brakujące testy numeryczne i regresyjne.

Obecna reprezentacja 684 wartości obejmuje dolną półprzestrzeń, czyli C od 0° do 350° oraz γ od 0° do 90°. Zachowaj ją jako podstawowy wariant badawczy.

Nie zmieniaj masowo istniejącego indeksu cech. Ewentualna reprezentacja pełnej bryły fotometrycznej powinna stanowić osobny, wersjonowany wariant dla plików posiadających odpowiedni zakres pomiarów.

## 4. Etap II – przygotowanie zbioru ML

Opracuj mechanizm odtwarzalnego przygotowania zbioru treningowego, walidacyjnego i testowego.

Według dotychczasowego audytu baza zawiera około 1,55 mln unikalnych plików, 1,49 mln wektorów cech oraz 441 tys. różnych skrótów znormalizowanych kształtów. Zweryfikuj aktualność tych wartości.

Wymagania:

- Deduplikacja plików według SHA-256.
- Deduplikacja reprezentacji fotometrycznych według `feature_digest`.
- Uwzględnienie identycznych i niemal identycznych rozsyłów.
- Grupowanie wariantów tego samego produktu.
- Zabezpieczenie przed przeciekiem danych pomiędzy zbiorami.
- Zachowanie informacji o producencie, identyfikatorze produktu, formacie i pochodzeniu danych.
- Analiza rozkładu producentów oraz dostępnych charakterystyk.
- Eksport danych w formacie odpowiednim dla dużych zbiorów, np. Parquet lub NumPy memmap.
- Przetwarzanie partiami, bez konieczności jednoczesnego ładowania całej bazy do pamięci RAM.

Nie wykorzystuj nazwy producenta, nazwy produktu ani numeru katalogowego jako cech wejściowych modelu oceniającego podobieństwo fotometryczne.

Przygotuj trzy warianty reprezentacji:

A. Ujednolicone, znormalizowane i ważone wartości światłości.

B. Wyznaczone deskryptory fotometryczne, takie jak szerokość wiązki, symetria, kierunek maksimum oraz udziały strumienia w strefach kątowych.

C. Połączenie reprezentacji rozsyłu i wybranych deskryptorów.

Parametry bezwzględne, takie jak strumień świetlny czy moc, powinny być traktowane oddzielnie od analizy samego kształtu rozsyłu lub stanowić jawnie zdefiniowany wariant eksperymentalny.

## 5. Etap III – architektura modułu ML

Zaproponuj modularną strukturę zbliżoną do poniższej:

```text
photolab/
    ml/
        __init__.py
        dataset.py
        preprocessing.py
        reduction.py
        clustering.py
        anomaly.py
        retrieval.py
        autoencoder.py
        evaluation.py
        train.py
        inference.py
```

Dostosuj strukturę do istniejącego kodu. Nie wymuszaj podziału na pliki, jeżeli prowadziłoby to do zbędnego powielania logiki.

Rozdziel:

- przygotowanie danych,
- trening modeli,
- walidację i ewaluację,
- zapisywanie artefaktów,
- inferencję,
- integrację z aplikacją.

Trening modeli powinien odbywać się poza Streamlit, przez niezależne polecenia CLI.

Streamlit powinien korzystać z gotowych, wytrenowanych i wersjonowanych modeli.

## 6. Etap IV – implementacja modeli

### PCA i IncrementalPCA

Pierwszy podstawowy model reprezentacji danych.

Zbadaj różne liczby składowych, przykładowo 8, 16, 32, 64 i 128, oraz warianty zachowujące 90%, 95% i 99% wariancji.

Oceniaj nie tylko wyjaśnioną wariancję, ale również jakość rekonstrukcji, skuteczność wyszukiwania, czas przetwarzania oraz zużycie pamięci.

Nie ograniczaj docelowego modelu do dwóch składowych. PCA 2D powinno służyć głównie wizualizacji.

### Nearest Neighbors

Wykorzystaj reprezentacje PCA do wyszukiwania podobnych charakterystyk fotometrycznych.

Zaimplementuj mechanizm hybrydowy:

1. Przetworzenie oprawy referencyjnej.
2. Transformacja do wyuczonej przestrzeni cech.
3. Wyszukanie najbliższych kandydatów.
4. Dokładne porównanie kandydatów metodami fotometrycznymi.
5. Utworzenie końcowego rankingu.

Zachowaj istniejący mechanizm LSH jako niezależną metodę porównawczą.

W przypadku problemów wydajnościowych rozważ FAISS lub inne rozwiązanie indeksowania wektorowego, ale dopiero po wykonaniu benchmarków prostszego podejścia.

### K-Means i MiniBatchKMeans

Zaimplementuj grupowanie charakterystyk fotometrycznych.

Zbadaj różne liczby klastrów, współczynnik Silhouette, stabilność grupowania oraz fotometryczne znaczenie otrzymanych grup.

Dla dużych zbiorów preferuj MiniBatchKMeans.

Przygotuj reprezentatywne przykłady rozsyłów z każdego klastra.

### HDBSCAN

Wykorzystaj jako alternatywę dla K-Means.

Zbadaj, czy rozsyły fotometryczne tworzą naturalne skupiska bez narzucania ich liczby.

Ze względu na wymagania obliczeniowe rozpocznij eksperymenty na reprezentatywnych podzbiorach.

Nie traktuj obserwacji nieprzypisanych do klastra automatycznie jako uszkodzonych danych.

### Isolation Forest

Zaimplementuj wykrywanie nietypowych charakterystyk na podstawie reprezentatywnego zbioru treningowego.

Zwracaj ciągłą ocenę nietypowości, a nie wyłącznie flagę binarną.

Zbadaj wpływ hiperparametrów i progu decyzyjnego. Nie przyjmuj arbitralnie, że określony procent wszystkich opraw jest błędny.

### Local Outlier Factor

Zaimplementuj jako metodę porównawczą dla Isolation Forest.

Uwzględnij wymagania pamięciowe oraz różnicę między wykrywaniem obserwacji odstających w zbiorze treningowym a oceną nowych obserwacji.

### Autoencoder

Po zakończeniu eksperymentów z PCA opracuj autoenkoder w PyTorch.

Początkowa proponowana architektura:

```text
684 → 256 → 64 → 32 → 64 → 256 → 684
```

Traktuj ją jako punkt wyjścia, a nie ostateczny wybór.

Zbadaj różne rozmiary przestrzeni latentnej i porównaj autoenkoder z PCA.

Wyuczone reprezentacje wykorzystaj do wyszukiwania, grupowania i wykrywania anomalii. Oceń również przydatność błędu rekonstrukcji.

### t-SNE

Wykorzystaj do eksploracyjnej wizualizacji reprezentatywnych podzbiorów danych.

Nie wykorzystuj odległości na wykresie t-SNE jako podstawowej miary podobieństwa fotometrycznego.

## 7. Etap V – eksperymenty badawcze

Najważniejsze porównanie powinno obejmować:

1. Pełne przeszukiwanie z wykorzystaniem klasycznych miar fotometrycznych.
2. LSH + dokładne porównanie fotometryczne.
3. PCA + Nearest Neighbors + dokładne porównanie fotometryczne.
4. Autoencoder + Nearest Neighbors + dokładne porównanie fotometryczne.

Wszystkie metody porównuj na tych samych zapytaniach i zbiorach kandydatów, przy spójnych zasadach normalizacji i uwzględniania obrotu.

Rozdziel ocenę:

- jakości reprezentacji,
- skuteczności wyszukiwania kandydatów,
- zgodności z ocenami ekspertów,
- czasu budowy indeksu,
- czasu wyszukiwania,
- czasu treningu,
- zużycia pamięci,
- skalowalności.

Dla wyszukiwania kandydatów można obliczać Recall@K względem pełnego rankingu klasycznego. Nie należy utożsamiać tej metryki ze zgodnością z oceną ekspercką.

Precision@K, Recall@K i nDCG@K względem ocen człowieka wykorzystuj wyłącznie wtedy, gdy sposób przygotowania zbioru referencyjnego uzasadnia ich interpretację.

Dla grupowania wykorzystaj m.in. Silhouette Score, stabilność oraz interpretację fotometryczną klastrów.

Dla wykrywania anomalii wykorzystaj zweryfikowane przypadki rzeczywiste oraz kontrolowane zaburzenia danych. Raportuj wyniki oddzielnie dla obu rodzajów przypadków.

## 8. Ocena ekspercka

Zachowaj dotychczasowy pilotaż 96 ocenionych par oraz przygotowaną próbę testową 128 par.

Nie modyfikuj zamrożonych zbiorów ani ocen bez wyraźnego uzasadnienia i wersjonowania.

Przygotuj mechanizmy pozwalające na dalsze rozszerzanie zbioru ocen eksperckich.

Docelowo rozważ 50–100 zapytań i 500–1000 ocenianych par, zależnie od dostępności osób oceniających i wyników pilotażu.

Umożliw niezależną ocenę tych samych par przez więcej niż jedną osobę, ukrywając metodę doboru kandydatów, wyniki algorytmów oraz inne informacje mogące wpływać na ocenę.

Nie generuj fikcyjnych ocen eksperckich. Jeżeli potrzebujesz mojej ręcznej oceny, przygotuj dane i wskaż dokładnie, jakie czynności mam wykonać.

## 9. Odtwarzalność badań

Każdy eksperyment powinien zapisywać:

- wersję kodu,
- wersję reprezentacji danych,
- identyfikatory zbiorów,
- parametry modeli,
- ziarno losowości,
- wersje bibliotek,
- konfigurację sprzętową,
- czas wykonania,
- wyniki i metryki,
- ostrzeżenia oraz błędy.

Zapisuj wyniki w formatach umożliwiających późniejsze wykorzystanie w pracy magisterskiej, np. CSV, JSON oraz wykresy PNG/SVG.

Modele i duże artefakty treningowe przechowuj lokalnie, poza publicznym repozytorium.

Nie deklaruj poprawy skuteczności, jeżeli nie została potwierdzona eksperymentalnie.

## 10. Zasady Twojej pracy jako agenta

Pracuj samodzielnie, etapami i w sposób uporządkowany.

- Przed zmianami analizuj istniejące rozwiązanie.
- Nie ograniczaj się do przygotowywania planów. Implementuj, testuj i dokumentuj.
- Preferuj prostsze rozwiązania, jeżeli spełniają wymagania.
- Nie przebudowuj działającej architektury bez uzasadnienia.
- Nie dodawaj zbędnych zależności.
- Nie usuwaj istniejących danych, modeli, ocen, indeksów ani plików użytkownika.
- Nie wykonuj destrukcyjnych migracji bazy danych.
- Nie uruchamiaj wielogodzinnych lub kosztownych operacji na całej bazie bez wcześniejszego pilotażu i oszacowania zasobów.
- Nie zakładaj nieograniczonej pamięci RAM ani dostępności GPU.
- Nie zastępuj rzeczywistych danych syntetycznymi w badaniach końcowych.
- Nie ukrywaj nieudanych eksperymentów.
- Dodawaj testy do każdej istotnej funkcjonalności.
- Dbaj o kompatybilność z istniejącą aplikacją.
- Aktualizuj dokumentację wraz z kodem.
- Wykonuj małe, logicznie wydzielone zmiany.
- Komunikuj się ze mną po polsku.

Nie pytaj mnie o drobne decyzje techniczne, które możesz rozstrzygnąć samodzielnie. Pytaj natomiast o decyzje wpływające na zakres pracy magisterskiej, interpretację wyników, bezpieczeństwo danych oraz istotne koszty obliczeniowe.

Jeżeli zauważysz lepsze rozwiązanie niż opisane w tej specyfikacji, przedstaw jego uzasadnienie, zalety, ograniczenia i wpływ na metodykę badawczą.

## 11. Raportowanie postępów

Po zakończeniu każdego etapu przedstaw:

1. Co zostało wykonane.
2. Jakie pliki zostały utworzone lub zmodyfikowane.
3. Jakie decyzje techniczne podjęto i dlaczego.
4. Jakie testy przeprowadzono i jakie były ich wyniki.
5. Jakie problemy lub ograniczenia wykryto.
6. Jakie wyniki mogą zostać wykorzystane w magisterce.
7. Co należy wykonać dalej.

Prowadź aktualizowany dziennik eksperymentów w `docs/ML_EXPERIMENTS.md`.

Wyraźnie rozróżniaj funkcjonalności zaplanowane, zaimplementowane, przetestowane oraz zwalidowane eksperymentalnie.

## 12. Czego obecnie nie robimy

Nie rozwijamy dużych nowych funkcjonalności interfejsu, mikroserwisów, integracji z modelami językowymi ani infrastruktury chmurowej.

Nie implementujemy Random Forest, XGBoost, LSTM ani innych modeli bez jasno zdefiniowanego problemu badawczego uzasadniającego ich zastosowanie.

Nie utożsamiamy podobieństwa kształtu rozsyłu z pełną zamiennością opraw.

## 13. Pierwsze zadanie do wykonania teraz

Rozpocznij od audytu aktualnego stanu projektu i przygotowania infrastruktury docelowego modułu ML.

Następnie:

1. Usuń zidentyfikowane niespójności techniczne w bezpieczny sposób.
2. Opracuj eksport deduplikowanego zbioru cech z PostgreSQL.
3. Przygotuj odtwarzalny podział zbioru z zabezpieczeniem przed przeciekiem danych.
4. Zaimplementuj pierwszy niezależny pipeline treningowy PCA.
5. Przeprowadź pilotaż na reprezentatywnym podzbiorze rzeczywistych danych.
6. Zapisz model, konfigurację, metryki i wyniki.
7. Przygotuj podstawę do porównania PCA + Nearest Neighbors z istniejącym LSH oraz klasycznym rankingiem fotometrycznym.

Nie implementuj wszystkich modeli jednocześnie. Najpierw doprowadź pierwszy pipeline ML do stanu poprawnego, przetestowanego i odtwarzalnego. Następnie rozwijaj kolejne modele zgodnie z uzyskanymi wynikami.

**Priorytetem jest jakość naukowa, poprawność fotometryczna, odtwarzalność eksperymentów oraz praktyczna użyteczność narzędzia.**

Rozpocznij realizację.