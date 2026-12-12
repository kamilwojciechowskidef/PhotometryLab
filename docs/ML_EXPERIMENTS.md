# Dziennik eksperymentów ML

## 12 grudnia 2026 — wdrożeniowe manifesty i pełny scoring

Odtworzenie modeli, SHA-256 manifestów, eksportu, wyników i checkpointu oraz instrukcja UI/CLI znajdują się w [ML_DEPLOYMENT.md](ML_DEPLOYMENT.md). W skrócie: bundle klasteryzacji i IF ma niezależne PCA; pełna partia 441 413 kształtów zajęła 46,07 s i 211 808 256 B peak RSS. Etykiety klastrów są zgodne w 100% z zapisanym pełnym wynikiem. Wyniki IF pozostają punktacją statystycznej nietypowości; syntetyczny próg nie oznacza błędu jakościowego.

## 12 grudnia 2026 — Isolation Forest i LOF dla anomalii fotometrycznych

> **UNIEWAŻNIONE METODOLOGICZNIE:** tabele i artefakty `benchmark/anomaly-20261212` zachowano wyłącznie jako ślad audytowy. Generator zaburzeń użył nieznormalizowanych wag `sqrt(sin γ)`, podczas gdy normalne wektory używają `sqrt(analysis._angular_weights())`; klasy różniły się skalą około 20,743×. Poprawione badanie, nowy podział grupowy i wybór metody są opisane w sekcji audytu z 12 grudnia poniżej.

### Dane, protokół i zabezpieczenie przecieku

Wykorzystano istniejącą próbę 12 000 oryginalnych wektorów z `benchmark/clustering-20261212/representations.npz` oraz pełny eksport 441 413 kształtów jako źródło tej próby; nie zmieniano bazy, indeksu wyszukiwania, wyników grupowania ani ocen eksperckich. Ziarno `20261215` rozdzieliło oryginalne ID grupowo: 7200 train, 2400 tune, 2400 test. Oryginał i jego wariant syntetyczny zawsze należą do jednego podzbioru; nie ma wspólnych ID między train/tune/test. W każdej części tune i test przydzielono po jednym zaburzeniu na korzeń: cztery typy × trzy poziomy, zrównoważone i przemieszane niezależnymi ziarnami 20261226 i 20261227, aby wariant nie korelował z kolejnością ID. Każda część ma 2400 oryginałów i 2400 zaburzonych odpowiedników; test zawiera 600 na typ i 800 na poziom.

Zaburzenia generuje `photolab.ml_anomaly_study.corrupt`; są deterministyczne przy ziarnie i nie modyfikują źródła: lokalny wzrost intensywności w sektorze C–γ, szum, lokalne wyzerowanie wycinka oraz przesunięcie próbek gamma w wybranych płaszczyznach C (szerokości 2/5/9, przesunięcie 1/3/6 próbek po osi gamma). Opis osi w tym historycznym przebiegu nie zgadzał się z `np.roll(axis=0)`, które przesuwało płaszczyzny C. Szczegóły poprawy są w audycie niżej. Są to kontrolowane błędy siatki wejściowej, a nie etykiety błędu nadane oryginalnym plikom.

PCA-32 i Fourier-PCA-32 dopasowano wyłącznie na 7200 normalnych rekordach treningowych. Algorytmy: Isolation Forest, 200 drzew, contamination `auto`, n_jobs=1; LOF k=20, novelty=True dla tune/test. Wynik wyższy oznacza większą nietypowość. Dla każdego modelu wybrano próg maksymalizujący F1 wyłącznie na 2400 normalnych i 2400 zaburzonych obserwacjach tune; remisy rozstrzyga wyższy próg. Test pozostał nietknięty. ROC-AUC i AP są niezależne od progu. Czas dotyczy fit oraz scoringu testu (4800 rekordów), bez generowania zaburzeń i dopasowania PCA.

### Wyniki testowe

| Reprezentacja | Metoda | ROC-AUC | AP | Precision | Recall | F1 | Fit (s) | Score testu (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Ważone 684D | Isolation Forest | 0,956 | 0,960 | 0,917 | 0,862 | 0,889 | 0,374 | 0,131 |
| Ważone 684D | LOF novelty | 0,973 | 0,919 | 0,968 | 0,999 | 0,984 | 0,579 | 0,276 |
| PCA-32 | Isolation Forest | 1,000 | 1,000 | 0,999 | 0,999 | 0,999 | 0,320 | 0,079 |
| PCA-32 | LOF novelty | 0,967 | 0,911 | 0,956 | 1,000 | 0,977 | 0,134 | 0,068 |
| Fourier-PCA-32 | Isolation Forest | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 | 0,308 | 0,075 |
| Fourier-PCA-32 | LOF novelty | 0,938 | 0,845 | 0,936 | 0,997 | 0,966 | 0,128 | 0,065 |

Test per typ: Isolation Forest w 684D uzyskał ROC-AUC 0,934 lokalne skoki, 0,949 dropout, 0,941 niespójność kątowa i 0,997 szum; w PCA-32 i Fourier-PCA-32 wynik dla każdego typu wyniósł około 1,000. LOF novelty uzyskał dla typów odpowiednio około 0,973/0,973/0,973/0,971 (684D), 0,968/0,970/0,970/0,962 (PCA) i 0,938/0,939/0,940/0,932 (Fourier). ROC-AUC według poziomów pozostawał podobny w ramach każdego modelu (np. 0,951–0,962 dla IF 684D). Dokładne zestawienia typ × poziom: `severity_comparison.csv`; pełny raport i progi: `balanced-run/results.json`.

### Stabilność, obrót i dane rzeczywiste

Ponowiono fit dla ziaren 20261216–20261218; użyto tego samego progu wyznaczonego bazowym ziarnem na tune. AUC IF wahało się 0,955–0,961 (684D), 0,99999–1,000 (PCA) i 1,000 (Fourier); korelacja rang wyników z bazowym ziarnem wyniosła średnio odpowiednio 0,992, 0,984 i 0,939. LOF jest deterministyczny przy tym samym zbiorze treningowym; AUC nie zmieniło się między powtórzeniami, korelacja rang 1,000.

Test obrotu niezależnie wylosował obrót C 0–350° dla każdego testowego oryginału i odpowiadającego mu wariantu. Korelacja rang wyników przed i po obrocie: IF 0,995 (684D), 0,976 (PCA), 1,000 (Fourier); LOF 0,978, 0,979 i 1,000. AUC po obrocie pozostało w granicach około 0,001 od pierwotnego; moduł Fouriera jest cyklicznie niezmienniczy. Kontrolowany test weryfikuje zachowanie przy tych przesunięciach, nie wszystkie błędy orientacji fizycznej.

LOF outlier-mode wylicza `negative_outlier_factor_` dla dopasowanych rekordów i nie obsługuje scoringu nowych próbek. Jego percentyle na train zapisano osobno w `balanced-run/results.json`; nie wykorzystano ich jako testu. Novelty-mode używa `score_samples` dla tune/test i jest właściwym wariantem z tej pary do nowych rekordów.

Na oryginałach tune/test bez syntetycznych etykiet wyznaczono top-30 wyników dla każdej kombinacji reprezentacji i metody. Łącznie 37 unikalnych rekordów zweryfikowano względem obecnej bazy i eksportu (SHA, digest oraz ponownie obliczony feature). Galerie prawdziwych rozsyłów: `real_anomalies_isolation_forest.html`, `real_anomalies_lof.html`; lista z wynikami i statusem kontroli: `real_gallery_manifest.csv`. To obserwacje statystycznie nietypowe, nie potwierdzone błędy. Wymagają eksperckiej interpretacji domenowej; mogą być poprawnymi, rzadkimi oprawami.

### Wybór, zasoby i ograniczenia

Historyczny wybór Isolation Forest Fourier-PCA-32 powstał na unieważnionych metrykach i nie jest już podstawą wniosku. Skorygowany wybór opisano niżej; nawet on dotyczy wyłącznie oznaczonych, syntetycznych zaburzeń.

Fit 7200 wektorów 32D trwał około 0,31 s, a scoring 4800 około 0,08 s. To wskazuje, że batchowy scoring Fourier-PCA-32 na katalogu 441 413 może być technicznie wykonalny, ale nie wykonano go: wymaga zamrożenia modelu/treningowego PCA i pomiaru pamięci, czasu całej transformacji oraz driftu względem train. LOF wymaga porównań z sąsiadami treningowymi i jego koszt dla pełnego katalogu jest znacznie większy; nie zastosowano go na pełnych danych.

Protokół i checkpointy poza Git są w `benchmark/anomaly-20261212/`; istniejący pełny eksport/grupowanie pozostają bez zmian. `ml_anomaly_benchmark.prepare` oraz `run` pozwalają odtworzyć podział, generowanie i raport, a wyniki zapisywane są po każdym fitcie. Wersje: Python 3.12.16, NumPy 2.5.5, scikit-learn 1.9.1. Testy syntetyczne sprawdzają deterministyczność/prywatność źródła zaburzeń, podział grup, dobór progu i kontrakt LOF outlier/novelty. Wyniki to benchmark kontrolowanych zaburzeń i eksploracja nieoznaczonych rekordów, nie certyfikacja jakości fotometrii.

## 12 grudnia 2026 — porównanie grupowania rozsyłów fotometrycznych

### Protokół

Użyto istniejącego, deduplikowanego pełnego eksportu 441 413 kształtów; eksportu ani indeksu wyszukiwania nie przebudowywano w ramach badania grupowania. Wspólną próbę stanowi 12 000 rekordów o równomiernie rozłożonych pozycjach w uporządkowanym po ID eksporcie, ziarno selekcji i modeli `20261212`. Artefakty prywatne leżą w `benchmark/clustering-20261212/`. Porównane reprezentacje: ważone wektory `shape-v2` (684D), PCA-32 dopasowane na tej próbie oraz Fourier-magnitude-PCA-32 dopasowane na tej próbie. Dwie ostatnie przestrzenie są wymiarowo zgodne, ale ich PCA nie używało etykiet; PCA dopasowano wyłącznie do tej próbki, więc wnioski są eksploracyjne. Nie użyto zamrożonych testów wyszukiwania ani ocen 500 par.

KMeans: `k=8`, `n_init=10`, Lloyd, seed 20261212. MiniBatchKMeans: `k=8`, `n_init=3`, batch 1024, maks. 200 iteracji, seed 20261212. HDBSCAN ze scikit-learn `1.9.1`: `min_cluster_size=60`, `min_samples=15`, euklidesowo, `n_jobs=1`; silhouette liczono na losowej, wspólnej próbce 2000, seed 20261212. Dla HDBSCAN wykluczono etykietę szumu `-1`, a liczebność pozostawionych obserwacji jawnie podano; dodatkowo zestawiono silhouette na tej samej wspólnej podpróbie, na której obie reprezentacje nie są szumem. Stabilność KMeans/MiniBatch: ARI względem trzech dopasowań z innymi ziarnami i trzech fitów na 80% obserwacji, ARI tylko na wspólnych ID. HDBSCAN: trzy losowe podpróby 80%, seed 20261212+r, ARI na obserwacjach wspólnych z etykietami pełnej próbki. Czas oznacza fit modelu, bez ekstrakcji danych, PCA i silhouette.

### Wyniki

| Model | Reprezentacja | Fit (s) | Klastry | Silhouette, n=2000 | Szum | Najmniejszy–największy klaster | ARI: inne ziarno | ARI: 80% wspólnych ID |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| KMeans | ważone 684D | 6,04 | 8 | 0,298 | 0% | 522–2693 | 0,811 | 0,794 |
| KMeans | PCA-32 | 0,23 | 8 | 0,318 | 0% | 524–3179 | 0,929 | 0,855 |
| KMeans | Fourier-PCA-32 | 0,24 | 8 | 0,391 | 0% | 479–3061 | 0,943 | 0,920 |
| MiniBatchKMeans | ważone 684D | 0,63 | 8 | 0,359 | 0% | 359–3827 | 0,674 | 0,628 |
| MiniBatchKMeans | PCA-32 | 0,26 | 8 | 0,315 | 0% | 705–3212 | 0,683 | 0,695 |
| MiniBatchKMeans | Fourier-PCA-32 | 0,17 | 8 | 0,355 | 0% | 519–3213 | 0,837 | 0,662 |
| HDBSCAN | PCA-32 | 3,56 | 27 | 0,303 (988/2000) | 50,9% | 62–1931 | — | 0,787 średnio |
| HDBSCAN | Fourier-PCA-32 | 3,24 | 46 | 0,452 (1046/2000) | 47,6% | 60–713 | — | 0,763 średnio |

**Korekta audytu ARI (12 grudnia):** raw `kmeans_results.json` przechowuje tylko jeden zestaw trzech powtórzeń stabilności; porównanie jego tablic z etykietami MiniBatchKMeans potwierdza, że należą one do MiniBatchKMeans. `comparison.csv` skopiował ich średnią do obu wierszy metod. KMeans w tabeli powyżej przeliczono dla tych samych alternatywnych seedów `[20261213, 20261214, 20261215]`, a obie metody ponownie porównano na wspólnych ID trzech niezależnych podprób 80% (pozycje losowane seedami 20261213–15; estimator seed 20261212). Zestawienia per powtórzenie są w prywatnym `ari-audit.json`. Dawne subsample arrays nie zawierały zapisanych pozycji i nie dało się ich wiernie odtworzyć; tabela używa jawnego, odtwarzalnego protokołu audytu. KMeans ma wyższą stabilność w tych próbach, a MiniBatch pozostaje wyborem do etykietowania pełnego katalogu z powodu czasu i już istniejącego, zweryfikowanego fitu; wcześniejsze twierdzenie o jego przewadze stabilności było błędne. W HDBSCAN silhouette wyliczono bez szumu; na identycznych 832 wspólnych punktach bezszumowych silhouette wyniosło 0,334 dla PCA i 0,485 dla Fourier. Silhouette między reprezentacjami ma ograniczoną porównywalność, bo odległości liczy się w ich odmiennych metrykach i bazach PCA.

HDBSCAN na ważonym 684D przy 12 000 rekordów nie zakończył się szybko i został przerwany; czasu ani pamięci nie podajemy jako wyniku. Nie uruchamiano HDBSCAN na pełnym katalogu. Zmierzone HDBSCAN 32D trwało około 3,2–3,6 s; nie ekstrapolujemy tego wprost na 441 tys. punktów, bo gęstościowe i przestrzenne koszty zależą od danych oraz implementacji.

### Obrót, pełny katalog i interpretacja

Właściwy test orientacji losowo obracał każdy z 12 000 kształtów niezależnie o wielokrotność 10°; wcześniej wyuczone centroidy MiniBatch przypisywały etykiety ponownie. ARI wyniosło 0,923 dla 684D i 0,909 dla PCA-32, z 15,2% i 15,5% zmienionych etykiet. Fourier-PCA-32 zachowało etykiety dokładnie (ARI 1,000; 0% zmian), zgodnie z niezmienniczością modułu FFT względem cyklicznego obrotu. Globalny wspólny obrót wszystkich punktów dawał pozornie stabilne klastery dzięki izometrii; nie traktuje się go jako dowodu odporności na różne orientacje pojedynczych opraw.

Zastosowano MiniBatchKMeans Fourier-PCA-32 (`k=8`) do wszystkich 441 413 reprezentantów: ustalona baza PCA pochodzi z porównawczej próbki; klastery pełnego eksportu przypisano przez centroidy MiniBatch dopasowane na próbce. Pełne liczebności wyniosły `[56 720, 118 455, 73 669, 35 254, 42 131, 64 301, 32 400, 18 483]`. To użyteczna eksploracyjna klasyfikacja całego eksportu, ale nie ponowny pełny fit; wymaga replikacji, jeśli baza zmieni się lub PCA będzie trenowane na innym korpusie.

Wybrano MiniBatchKMeans Fourier-PCA-32 do pełnego eksploracyjnego podziału katalogu: ma najkrótszy fit w próbie (0,17 s), silhouette 0,355 i dokładną niezmienność etykiet na obrót indywidualnych próbek. Audyt koryguje wcześniejsze twierdzenie o przewadze jego stabilności: KMeans było stabilniejsze w powtórzeniach, a MiniBatch ma umiarkowane ARI. Pełnego katalogu nie ponownie klastrowano. HDBSCAN Fourier-PCA-32 dawał wyższą silhouette wśród punktów przypisanych, ale oznaczył 47,6% jako szum, tworzył 46 skupień o różnych rozmiarach i miał umiarkowaną stabilność (średni ARI 0,763); jest przydatny do wskazania gęstych rodzin, nie jako pełny podział katalogu. KMeans Fourier ma wyższą silhouette 0,391, ale jego niespełna wielomilionowe skalowanie nie było sprawdzane. Wybór pozostaje warunkowy i nie oznacza typologii producenta.

Interpretacja fotometryczna: reprezentanci to rzeczywiste pliki z bazy, najbliższe centroidom; 97 ID i rozmiary klastrów są w `representatives.csv`. Galerie polarne dla Fourier KMeans i HDBSCAN oraz PCA 2D są lokalnymi HTML w tym katalogu. Tabela `cluster_photometric_summary.csv` podaje pomocniczy medianowy kąt energii i udział maksimum płaszczyzn C po odwróceniu wag z cechy. Są to deskryptory znormalizowanego kształtu z siatki próbkowanej, nie strumień w lumenach, rzeczywiste całkowanie producenta ani kryterium użytkowe. Grupy dzielą się częściowo na skupione ku osi i szersze rozsyły, ale nakładają się; interpretacja jest jakościowa i wymaga przeglądu reprezentantów, nie etykiet eksperta.

Biblioteki: Python 3.12.16, NumPy 2.5.5, scikit-learn 1.9.1. Artefakty tabel i modeli są w prywatnym katalogu `benchmark/clustering-20261212/`, nie są wersjonowane. Testy: regresja pełnego projektu po zmianach opisana w commicie.

## 12 grudnia 2026 — pełny eksport i indeks katalogowy

Eksport wykonany w transakcji `REPEATABLE READ READ ONLY` objął 1 486 853 plików o statusie `valid` lub `valid with limitations`, wszystkie z zapisaną fotometrią i cechami `shape-v2`. Po deduplikacji według skrótu kształtu pozostało 441 413 reprezentantów. Liczba przeskanowanych rekordów zgadza się z licznikiem kwalifikujących się cech w tej samej migawce; 0 plików bez cech oraz 0 bez rekordu fotometrii. Manifest eksportu ma SHA-256 `ff14048e2bd814259c49bc700f02a81dca338519678b3c1ebe8bac0a833123d2`. Nie jest to dowód poprawności oryginalnych bajtów ani wszystkich zapisanych wektorów.

Zbudowano lokalny indeks Fourier dla wszystkich 441 413 reprezentantów, bez ponownego trenowania: czas budowy 184,68 s, rozmiar plików 228 091 829 bajtów. Manifest indeksu ma SHA-256 `dc88057ccc0ac042650c7ebae878ccaa6347bb684f91b70641fcfa6238abe696`. Artefakty pozostają w `benchmark/full-catalogue-export-20261210/` i `benchmark/full-fourier-index-20261212/`, poza Git.

Bieżące liczniki kwalifikujących się plików, cech i fotometrii ponownie wyniosły po 1 486 853. Dodatkowy audyt `ml_catalogue_audit`, wykonany na jednej migawce read-only, sprawdził wszystkie 441 413 rekordów reprezentantów: 0 rozbieżności skrótów plików, skrótów cech i kluczy produktów, 0 niekwalifikujących się statusów oraz 0 brakujących rekordów fotometrii; czas 41,73 s. Raport pozostaje lokalnie w `benchmark/full-fourier-index-audit-20261212.json`. Audyt nie przelicza fotometrii ani wektorów, nie sprawdza oryginalnych plików i nie dowodzi niezmienności rekordów niebędących reprezentantami; zgodność liczników nie wyklucza zmian w ich składzie.

Kontrola przepływu na jednym wcześniej użytym zapytaniu walidacyjnym `689169`: 2000 pobranych i sprawdzonych kandydatów, 10 zwróconych wyników, 22,307 s dla pojedynczego wywołania. To kontrola działania, nie benchmark jakości, test zewnętrzny ani gwarancja czasu innych zapytań. Katalog indeksu jest migawką, więc kolejne zmiany bazy wymagają odrębnej kontroli i przebudowy; wyszukiwanie sprawdza bieżącą fotometrię i cechy wybranych kandydatów, nie wszystkich możliwych kandydatów.

## 10 grudnia 2026 — kontrola integracji wyszukiwania Fourier

Jedno zapytanie walidacyjne `689169` uruchomiono na lokalnym indeksie 124 023 kształtów z poprzedniej sekcji. Wyszukiwanie wybrało 2000 kandydatów, odczytało ich fotometrie z PostgreSQL, sprawdziło zgodność skrótów, kluczy produktów, jakości i ponownie wyznaczonych cech oraz zwróciło 10 wyników po dokładnym porównaniu. Czas pojedynczego wywołania wyniósł 14,747 s; nie jest to reprezentatywny benchmark ani pełny czas aplikacji. Baza była użyta tylko do odczytu. Do kontroli nie wykorzystywano zamrożonego zbioru testowego ani ocen do strojenia.

Filtr tożsamości produktu opiera się na dostępnych metadanych zapytania i indeksu; różnice źródeł metadanych i ich braki mogą uniemożliwić identyfikację wariantów. Kontrola bieżącej bazy obejmuje wybranych kandydatów, nie wszystkie rekordy indeksu ani rekordy nieobecne w eksporcie. Próba nie dowodzi kompletności katalogu ani wydajności dla innych zapytań. Weryfikacja obliczeń i obsługi błędów jest także objęta testami syntetycznymi; trwa dalsza integracja i walidacja całej aplikacji.

## 10 grudnia 2026 — rzeczywista ocena 500 par

Jedna osoba oceniła wszystkie 500 zaślepionych par dla 50 zapytań w skali 0–3. Plik ocen `ratings_1/v000501.csv` ma SHA-256 `89d490f42cd98938946d15ab6ffc653c81f1da3096e57aa80707ea55d88fb698`; zweryfikowano zgodność ocen z parami i prywatnym zapisem pozycji metod. Przedziały poniżej wyliczono percentylowym bootstrapem z 10 000 powtórzeń, losując zapytania ze zwracaniem (ziarno 20261209). Wyniki i prywatne tabele znajdują się w `benchmark/ml_expert_v1/report-20261210/`; odtwarza je `python -m photolab.ml_expert_report --pairs <pairs.csv> --membership <membership_private_v2.json> --ratings <plik-ocen.csv> --output <nowy-katalog>`.

Rozkład całej wybranej próby: 0 — 147 (29,4%), 1 — 62 (12,4%), 2 — 76 (15,2%), 3 — 215 (43,0%). Udziały dotyczą celowo dobranej mieszanki kandydatów i kontroli; nie opisują częstości podobnych par w całym katalogu.

| Metoda | Ocenione pozycje top-10 z 500 możliwych | Zapytania z co najmniej jedną oceną | Średnia ocen w zapytaniu, następnie średnia po zapytaniach | Bootstrap 95% |
|---|---:|---:|---:|---:|
| Klasyczna | 224 | 48 | 2,556 | 2,367–2,731 |
| Fourier-PCA-32, pula 2000 | 224 | 48 | 2,556 | 2,367–2,731 |
| LSH | 172 | 48 | 2,365 | 2,125–2,588 |

Wszystkie 224 ocenione pozycje top-10 klasycznej metody i Fourier dotyczą tych samych par. Przedziały dla tych samych wartości mogą minimalnie różnić się na dalszych miejscach z powodu niezależnego losowania bootstrap. LSH i ranking klasyczny współdzielą 134 ocenione pary; pozostałe obserwacje nie są identyczne. Średnie są opisem dostępnych, nierównomiernie dobranych pozycji, a nie pełnego rankingu; ich porównanie nie dowodzi przewagi metody. Przedziały opisują niepewność tego warunkowego zestawu, nie naprawiają obciążenia doboru. Nie liczono pełnego Precision@10 ani nDCG: żadna metoda nie ma kompletnie ocenionego top-10 dla żadnego zapytania. Jedna osoba nie pozwala mierzyć zgodności między oceniającymi. Wyniki dotyczą tej samej populacji źródłowej, z możliwymi nieznanymi aliasami produktów; podobieństwo kształtu nie potwierdza zamienności opraw.

## 10 grudnia 2026 — budowa indeksu z eksportu 124 023 kształtów

Generator `ml_catalogue_index` przelicza porcjami zapisany, zamrożony Fourier-PCA-32 bez ponownego trenowania. Sprawdza łańcuch pochodzenia modelu, skrót modelu `168385aa925f9720ddd8bd7d4e45290e3a65bc1115efcd433dd0c71947de165e`, sumy metadanych i wszystkich części eksportu oraz unikalność ID, skrótu kształtu i pliku w SQLite. Wytwarza pliki `.npy` z embeddingami i ID, bazę metadanych oraz końcowy manifest; brak manifestu oznacza nieukończoną budowę.

Lokalny przebieg na istniejącym eksporcie warstwowym `export-strata-32x8500-20261207`: 124 023 kształty, 32 części, rozmiar porcji 512, czas generatora 13,76 s; pliki embeddingów i ID 16 875 320 bajtów, SQLite 46 833 664 bajty. Pliki pozostają lokalnie w `benchmark/fourier-index-124k-20261210/`. Porównanie wszystkich 100 000 wspólnych rekordów z wcześniejszym indeksem badawczym: maksymalna różnica bezwzględna współrzędnej 4,18 × 10⁻⁷, średnia 1,97 × 10⁻⁹. Różnice wyników zmiennoprzecinkowych należy uwzględnić przy remisach i późniejszej weryfikacji rankingu; kontrola nie jest eksperymentem skuteczności.

Ten eksport jest próbką z 272 000 plików, a nie pełnym aktualnym katalogiem. Czas nie obejmuje tworzenia eksportu, weryfikacji bieżącego stanu bazy, pobierania fotometrii ani wyszukiwania. Nie mierzono szczytu pamięci tego przebiegu. Odczyt indeksu i dokładny ranking w aplikacji oraz pełny eksport i kontrola jego aktualności pozostają zadaniami otwartymi. Zmiana dodająca kontrolę skończoności wynikowych embeddingów nastąpiła po tym przebiegu; wszystkie wynikowe embeddingi sprawdzono następnie osobno i były skończone.

**Uwaga dotycząca jakości danych:** po zgłoszeniu błędnych wartości w bazie wyniki zależne od bazy lub eksportów wymagają weryfikacji zakresu wpływu. Użytkownik zgłosił zakończenie korekty 8 grudnia 2026; poniższy audyt obejmuje istniejące próby oraz ograniczoną próbkę eksportu, nie całą bazę.

## 2026-12-08 — audyt migawek po korekcie danych

### Rozszerzenie kontroli i oceny obrotu

Kontrolę większego eksportu rozszerzono z 128 do **2048 rekordów** (1935 IES, 113 LDT), równomiernie po uporządkowanych ID z eksportu 124 023 kształtów. W jednej transakcji odczytu wszystkie identyfikatory plików i skróty cech odpowiadały eksportowi; wszystkie 2048 ponownie obliczonych wektorów i skrótów odpowiadało bazie. Wyniki per rekord zapisano w `benchmark/ml_export_consistency_2048_20261208.json`. Jest to większa próba kontroli danych, nie nowa pula ocen eksperckich ani dowód dla całej bazy.

Trzy pary przecinające pilot i holdout objęły dwa rekordy holdout, występujące w pulach zapytań `646876` i `900731`. Zgodnie z poprawionym protokołem wyłączono całe obie pule: z 16 zapytań i 128 ocenionych par pozostaje 14 i 112. Pliki źródłowe pozostały bez zmian. Z pierwotnych 1600 potencjalnych wektorów treningowych odrzucono 194 należące do grup bliskich ocenianym rozsyłom; PCA wytrenowano na 1406. Obie migawki sprawdzono względem bazy w tej samej transakcji. Ograniczeniem pozostają nieznane warianty produktów i wcześniejsze wykorzystanie ocen holdout.

W analizie wrażliwości `benchmark/ml_holdout_evaluation_rotation_guard_v2_20261208.json` Precision@1 wyniosło 0,857 dla każdej z metod; nDCG@3 wyniosło 0,904 dla RMSE, 0,895 dla cosinusa i 0,896 dla PCA-16 z 36 obrotami. To ranking w obrębie ośmiu wcześniej ocenionych kandydatów, niewystarczający do stwierdzenia przewagi metody w pełnym katalogu. Zmieniono protokół obrotu PCA i liczbę zapytań, dlatego wyników nie porównuje się bezpośrednio z historycznym raportem PCA.

Powiększono także eksploracyjną próbę wyszukiwania ze 100 do 500 zapytań walidacyjnych, korzystając z istniejącego modelu i eksportu sprzed korekty: `experiments/runs/comparison-500q-postfix-20261208`. Korpus obejmuje 8840 kształtów treningowych i walidacyjnych, pula wynosi 100, a wspólna referencja to dokładny ranking po obrocie. Recall top-10: zwykłe PCA 0,703, LSH 0,5098, Fourier-PCA-32 0,9992. W Fourier-PCA trzy zapytania nie odzyskały pełnego top-10 i brakowało łącznie 4 z 5000 wyników; LSH miało mniej niż 100 dopuszczonych kandydatów dla 61 zapytań. To powiększona walidacja, nie nowy zbiór testowy ani oceny człowieka. Kontrola 2048 rekordów większego eksportu wspiera zgodność danych w próbce, lecz nie gwarantuje aktualności całego użytego tu wcześniejszego eksportu ani niezależności od wcześniej analizowanych zapytań. Starego modelu nie trenowano ponownie.

Wykonano nowe migawki pilot i holdout w osobnych transakcjach tylko do odczytu, odpowiednio `benchmark/ml_pilot_snapshot_postfix_20261208.json` (SHA-256 `6a62cad8e78bfb654f0374b3646ed56b3f8d2be01a061f00ab3946a46147c417`) i `benchmark/ml_holdout_snapshot_postfix_20261208.json` (`4fa872fba68511be6ed49fbfeeb544d5b12f7ce501be3d7a4b3a38508c993a4b`). W obu skróty plików i cech odpowiadają zapisom pierwotnych próbek. Narzędzie `ml_snapshot_audit` weryfikuje sumy migawek, porównuje pola i osobno wylicza cechę obecnym kodem z zapisanej fotometrii. Raporty per rekord są w lokalnym `benchmark/ml_pilot_snapshot_audit_20261208.json` i `benchmark/ml_holdout_snapshot_audit_20261208.json`.

W pilotażu zmieniły się dane fotometryczne i wersja aplikacji w 31 ze 108 rekordów: numer katalogowy w 29, ostrzeżenia w 3. W holdout wersja zmieniła się w 85 ze 138, a treść fotometrii w 82: numer katalogowy w 73, ostrzeżenia w 18, `source_flux_lm` i `to_cd` po jednym (liczby pól mogą dotyczyć tych samych rekordów). We wszystkich **108 + 138** rekordach wektor i skrót cechy ponownie wyliczone z nowszej fotometrii były identyczne z zapisanymi. Zmiany pól bezwzględnych nadal wymagają osobnej interpretacji; zgodność znormalizowanej cechy nie dowodzi poprawności strumienia ani mocy.

Audyt między nowymi migawkami ponownie wykrył te same trzy niemal identyczne pary po obrocie; raport `benchmark/ml_review_independence_postfix_20261208.json`. Identyfikację produktów wykonano na historycznych metadanych w plikach par. Dodatkowe porównanie aktualnych pól producent/numer katalogowy w samej fotometrii również nie wykryło wspólnych znanych kluczy; brakowało ich dla 31 i 18 rekordów. Próby nadal nie są w pełni niezależne.

Ograniczona kontrola wcześniejszego eksportu 124 023 kształtów: po sprawdzeniu sumy metadanych wybrano deterministycznie 128 ID równomiernie po ich kolejności (116 IES i 12 LDT), odczytano bieżącą fotometrię i cechę w jednej transakcji tylko do odczytu. Wszystkie 128 skrótów plików i cech odpowiadało eksportowi, a 128 ponownie obliczonych wektorów i skrótów odpowiadało bieżącej bazie. To kontrola próbki, nie dowód dla pozostałych rekordów ani ocena wcześniej wytrenowanego modelu. Poprzednie wyniki nadal należy interpretować z uwzględnieniem wykrytego przecieku między próbami, zakresu błędu danych oraz zmian metadanych.

## 2026-12-07 — zabezpieczenie aktualnego stanu istniejących ocenianych prób

W read-only transakcjach `REPEATABLE READ` odczytano wyłącznie rekordy już istniejących par: 108 rekordów pilotażu i 138 próby holdout. Lokalne pliki `benchmark/ml_pilot_snapshot_current_20261207.json` i `benchmark/ml_holdout_snapshot_current_20261207.json` zapisują aktualne dane fotometryczne, wektory, wersje, skróty ich zawartości oraz skróty źródłowych plików par i zapytań; są prywatne i wyłączone z Git. SHA-256 migawek wynosi odpowiednio `005cde85dcb971e88b6dc5f219283d78041fd1f5f3f54e75d5d9a845d6a3ee60` i `9dd042144464ff8a5f8f8f964722f0eb082c55cf85739b737109f5055f465084`.

W obu próbach bieżące identyfikatory plików i skróty cech odpowiadały wartościom zapisanym w plikach par; kontrola powtórzona bezpośrednio po zapisie nie wykazała zmian. Migawki wykonano osobnymi transakcjami w trakcie aktualizacji bazy, więc nie tworzą jednego wspólnego punktu w czasie. Zgodność skrótu pliku i cechy nie dowodzi, że pełna fotometria była identyczna przy pierwotnej ocenie ani że bieżące dane są poprawne; brak historycznego skrótu treści fotometrii uniemożliwia takie porównanie. Od chwili wykonania migawki można wykrywać kolejne zmiany jej zawartości, wersji lub skrótu cechy. Ocena holdout wymaga teraz migawki i przerywa pracę przy wykrytej niezgodności.

Wstępny audyt między wszystkimi 108 i 138 aktualnie zapisanymi wektorami obu prób nie wykazał wspólnych ID, skrótów plików, skrótów cech ani znanych par producent/numer katalogowy zapisanych w plikach par. Po sprawdzeniu 36 obrotów C wykryto natomiast **trzy pary** o odległości do `1e-4`: pilot `952044` i holdout `892215` (0,00000539), pilot `990034` i holdout `892215` (0,00000490), pilot `1187049` i holdout `1241937` (0,00002383). Próby nie są więc w pełni niezależne pod względem prawie identycznych rozsyłów. Wniosek opiera się na aktualnych zapisanych cechach, których zgodność z bieżącą poprawioną fotometrią wymaga osobnego sprawdzenia; brak metadanych ogranicza audyt produktów. Żadnych par ani ocen nie zmieniono.

Audyt zautomatyzowano w `photolab.ml_review_independence` i powtórzono offline na tych samych migawkach. Raport `benchmark/ml_review_independence_final_20261207.json` potwierdza trzy pary kształtów i brak wykrytych wspólnych ID, skrótów lub znanych produktów. Klucza produktu brakuje dla 31 ze 108 rekordów pilotażu i 16 ze 138 holdout; brak wykrytej zgodności produktu nie wyklucza zgodności w tych przypadkach. Raport zawiera skróty migawek, plików par i kodu oraz próg `1e-4`. Nie odczytuje bazy i odzwierciedla wyłącznie stan zapisany w migawkach, wykonanych osobno podczas aktualizacji.

**Korekta metodyczna (6 grudnia 2026):** Wyniki podziałów sprzed uwzględnienia obrotu C pozostają zapisem historycznym. Ich trening i walidacja mogły zawierać rozsyły niemal identyczne po obrocie. Do oceny generalizacji używaj podziału `split-strata-rotation-20261206` i późniejszych artefaktów; starych wyników nie porównuj liczbowo z nowymi, ponieważ zmieniły się także zapytania i składy zbiorów.

## 2026-12-06 — audyt kontraktu i zależności

Status: zmiana zaimplementowana i przetestowana na NumPy 2.5.5; wariant NumPy 1.24 wymaga osobnego uruchomienia. Przejrzano istniejący pipeline PCA, raporty pilota, migrację schematu i testy numeryczne. Kod całkowania używał `np.trapezoid`, którego nie ma w dopuszczonym NumPy 1.24. Dodano wybór `np.trapezoid` dla NumPy 2 oraz `np.trapz` dla starszych wersji. Wzory, siatki i jednostki pozostają takie same. Pełny zestaw: 227 testów zaliczonych przed zmianą i 227 po zmianie. Połączenie z lokalną bazą tylko do odczytu działa, tabela `photolab.feature_sets` istnieje. Nie uruchomiono treningu ani importu danych. Wynik nie stanowi nowego pomiaru skuteczności ML.

Wyniki wcześniejszych eksperymentów i ograniczenia: `ML_SPEC_PROGRESS.md`, `ML_PILOT_RESULTS.md`, `ML_HOLDOUT_RESULTS.md`. Następny eksperyment: ograniczony eksport cech z pomiarem czasu, RAM i przestrzeni dyskowej, po weryfikacji stanu bazy.

## 2026-12-06 — pilot eksportu cech

Status: zaimplementowany i przetestowany na 1000 rzeczywistych plikach. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_export --output experiments/runs/export-pilot-20261206 --batch-size 250 --max-files 1000`. Z 1000 zakwalifikowanych rekordów powstało 366 unikalnych `feature_digest`. Dane i manifest pozostają lokalnie w ignorowanym przez Git katalogu `experiments/runs/`. Eksport zapisuje wektory w partiach `.npy` (odczyt `mmap_mode="r"`), metadane w JSONL i rejestr deduplikacji w SQLite. `sha256` pliku jest unikalny w schemacie PostgreSQL. Pierwsze identyfikatory plików nie są próbą reprezentatywną, więc proporcja 366/1000 nie opisuje całej bazy. Nie mierzono jeszcze kosztów pełnego przebiegu ani zgodności rodzin produktów; eksport nie tworzy podziału treningowego.

## 2026-12-06 — podział próbnego eksportu

Status: zaimplementowany i przetestowany na próbce rzeczywistej. Eksport w wersji schematu 2 dopisuje producenta i numer katalogowy z pierwszego powiązanego pakietu ZIP. Nowy eksport 1000 plików dał 366 unikalnych kształtów. `photolab.ml_split` sprawdza sumy kontrolne, łączy rozsyły w promieniu `1e-4` oraz identyczne znane pary producent + numer katalogowy, po czym przydziela całe grupy do treningu, walidacji i testu z ziarnem 42. Po wykluczeniu skrótów z obu zamrożonych zbiorów ocen i całych związanych z nimi grup: trening 211, walidacja 71, test 72, wykluczone 12. Artefakt lokalny: `experiments/runs/split-pilot-20261206`. To pilot techniczny na pierwszych identyfikatorach, bez wniosków o skuteczności ML. Brakujące lub różnie zapisane identyfikatory produktu mogą pozostawić pokrewne produkty w różnych częściach. Próg bliskości jest zabezpieczeniem podziału, nie miarą zamienności. Dla pełnej bazy obecna implementacja grupowania w RAM wymaga zastąpienia metodą skalowalną.

## 2026-12-06 — PCA na zamrożonym podziale eksportu

Status: pipeline zaimplementowany i przetestowany; wynik jest pilotem technicznym. `photolab.ml_train_export` sprawdza sumy eksportu i przypisań, dopasowuje PCA wyłącznie na treningu, liczy błąd rekonstrukcji na walidacji i zapisuje test bez liczenia jego metryk. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_train_export --source experiments/runs/export-pilot-products-20261206 --split experiments/runs/split-pilot-20261206 --output experiments/runs/pca32-export-pilot-run3-20261206 --components 32`. PCA-32: 211 wektorów treningowych, 71 walidacyjnych, 72 testowe; błąd rekonstrukcji walidacji 0,00134762, suma wyjaśnionej wariancji treningowej 0,99358. Lokalny `run.json` zapisuje sumy wejść, skróty kodu, wersje bibliotek, sprzęt, ziarno i czas; pomiar dopasowania i transformacji 0,074 s w tym uruchomieniu, bez odczytu i walidacji danych. Indeks zapisuje również reprezentacje testowe do przyszłego porównania wyszukiwania, ale nie używa ich do dopasowania PCA ani wyboru liczby składowych. Ze względu na kolejność ID w eksporcie oraz małą próbę wynik nie mierzy uogólnienia na cały katalog.

## 2026-12-06 — porównanie liczby składowych PCA

Status: porównanie wykonane na rzeczywistym pilocie; nie jest walidacją dla pełnego katalogu. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_compare_pca --source experiments/runs/export-pilot-products-20261206 --split experiments/runs/split-pilot-20261206 --output experiments/runs/pca-dimensions-final-20261206`. Wszystkie warianty korzystają z tych samych 211 wektorów treningowych, 20 pierwszych zapytań walidacyjnych i katalogu 282 wektorów (trening + walidacja). Test i wykluczone grupy nie uczestniczą w doborze wariantu. Recall oznacza odzyskanie dokładnego top-10 ważonego RMSE z dopasowaniem obrotu C przez pulę sąsiadów PCA; nie jest miarą zgodności z ocenami ekspertów. Wyniki per zapytanie są w lokalnym `per_query.csv`, a modele, sumy kontrolne i konfiguracja w katalogu eksperymentu.

| Składowe | Wyjaśniona wariancja treningu | RMSE rekonstrukcji walidacji | Recall top-10, pula 25 | Pula 50 | Pula 100 |
|---:|---:|---:|---:|---:|---:|
| 8 | 93,35% | 0,002537 | 0,960 | 0,965 | 0,990 |
| 16 | 97,56% | 0,001880 | 0,950 | 0,960 | 0,990 |
| 32 | 99,36% | 0,001348 | 0,950 | 0,960 | 0,985 |
| 64 | 99,96% | 0,000979 | 0,950 | 0,950 | 0,975 |
| 128 | 99,9997% | 0,000664 | 0,950 | 0,960 | 0,975 |

Błąd rekonstrukcji maleje wraz z liczbą składowych, lecz odzyskanie top-10 w tej próbce nie rośnie. Przy puli 25 PCA-8 przewyższyło PCA-128 tylko na 2 z 20 zapytań; na pozostałych 18 wynik był równy. Różnica odpowiada dwóm pozycjom z 200 możliwych i nie uzasadnia wniosku o przewadze PCA-8 w całym katalogu. Krótkich czasów dopasowania (około 0,015–0,085 s) i wyszukania pojedynczego sąsiada nie należy ekstrapolować na większą bazę ani traktować jako stabilnego benchmarku wydajności. Następny krok: większa, zróżnicowana próba i porównanie PCA z LSH oraz rankingiem pełnym na identycznych zapytaniach.

## 2026-12-06 — większa próba z całego zakresu bazy

Status: eksport, podział i porównanie PCA wykonane na rzeczywistych danych; brak końcowej oceny na zbiorze testowym. Baza zawiera około 1 551 555 plików i 1 486 853 bieżących cech (liczby z katalogu PostgreSQL na dzień badania). Dostępne miejsce na dysku przed przebiegiem: 430,89 GiB. Mały pilot 8 × 200 plików z równych przedziałów ID trwał 5,74 s, dał 1431 unikalnych kształtów i około 4,67 MB plików; podział grupowy trwał 3,50 s. Na tej podstawie wykonano przebieg 32 × 500, bez przeglądania całej tabeli wektorów.

Eksport: `.venv/Scripts/python.exe -m photolab.ml_export --output experiments/runs/export-strata-32x500-20261206 --strata 32 --files-per-stratum 500`. W każdym z 32 równych przedziałów ID wybór według `md5(id || 'ml-strata-v1')` jest deterministyczny. Odczytano 16 000 zakwalifikowanych plików w 27,75 s; deduplikacja dała 11 211 kształtów. Zakres ID: 49–1 552 760. Pliki eksportu zajmują około 36,5 MB. Wśród reprezentantów kształtów jest 10 110 IES i 1101 LDT, 8734 ze statusem `valid` i 2477 `valid with limitations`; 11 116 ma niepustą nazwę producenta, odnotowano 249 różnych niepustych nazw, a 10 714 ma numer katalogowy. Proporcje dotyczą reprezentantów kształtów, nie wszystkich plików bazy. Identyfikator produktu pochodzi z pierwszego powiązanego pakietu ZIP i może być niepełny.

Podział: `.venv/Scripts/python.exe -m photolab.ml_split --source experiments/runs/export-strata-32x500-20261206 --output experiments/runs/split-strata-32x500-20261206`. Grupowanie według promienia `1e-4` lub identycznego znanego produktu dało 9184 grupy; trening 6646, walidacja 2228, test 2261, wykluczone 76 kształtów. Czas przebiegu: 4,44 s. Wykluczenia obejmują całe grupy zawierające skróty z zamrożonych par eksperckich. Zbiór testowy pozostaje zamrożony.

Porównanie: `.venv/Scripts/python.exe -m photolab.ml_compare_pca --source experiments/runs/export-strata-32x500-20261206 --split experiments/runs/split-strata-32x500-20261206 --output experiments/runs/pca-dimensions-strata-100q-20261206 --query-count 100`. Wszystkie warianty dopasowano na tych samych 6646 wektorach treningowych. Zapytania wybrano równomiernie z uporządkowanych 2228 walidacyjnych ID. Ranking referencyjny to dokładne, ważone RMSE z dopasowaniem obrotu C w tym samym katalogu 8874 kształtów treningowych i walidacyjnych. Test i grupy wykluczone nie uczestniczyły w ocenie ani doborze wariantu.

| Składowe | Wyjaśniona wariancja treningu | RMSE rekonstrukcji walidacji | Recall top-10, pula 25 | Pula 50 | Pula 100 |
|---:|---:|---:|---:|---:|---:|
| 8 | 90,30% | 0,002877 | 0,562 | 0,640 | 0,699 |
| 16 | 95,52% | 0,001942 | 0,605 | 0,647 | 0,677 |
| 32 | 98,18% | 0,001257 | 0,599 | 0,642 | 0,667 |
| 64 | 99,39% | 0,000725 | 0,596 | 0,637 | 0,661 |
| 128 | 99,84% | 0,000393 | 0,598 | 0,634 | 0,660 |

Przy puli 25 najwyższa średnia wyniosła 0,605 dla PCA-16. Bootstrap 10 000 resamplowań zapytań (ziarno 42) dał orientacyjny przedział 95% [0,531; 0,680] dla tej średniej oraz [-0,009; 0,023] dla sparowanej różnicy PCA-16 minus PCA-32. Przedział różnicy obejmuje zero, więc nie stwierdzono przewagi wariantu. Większa liczba składowych konsekwentnie zmniejsza błąd rekonstrukcji, lecz nie gwarantuje lepszego odzyskania rankingu RMSE. Recall oznacza tylko zgodność z klasyczną miarą, nie z oceną ekspercką ani zamienność opraw.

Ograniczenia: przedziały tworzy ID, a nie producent, rodzina produktu czy rozkład fotometryczny. Stała liczba plików na przedział nie daje idealnej losowej próby całej populacji. Nie zweryfikowano rozkładu producentów względem pełnej bazy ani brakujących powiązań rodzin produktów. Zapisane czasy pojedynczych wyszukań są wrażliwe na obciążenie komputera; pełnego kosztu hybrydowego rankingu i pamięci nie zmierzono. Kolejny eksperyment powinien porównać PCA, LSH i ranking pełny na tej samej próbie oraz uzupełnić audyt reprezentatywności.

## 2026-12-06 — PCA względem LSH i pełnego rankingu na większej próbie

Status: porównanie selekcji kandydatów wykonane na rzeczywistych danych; nie jest oceną ekspercką ani pomiarem zapytania do pełnej bazy. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_compare_retrieval --artifact experiments/runs/pca-dimensions-strata-100q-20261206/pca-16 --output experiments/runs/retrieval-strata-100q-final-20261206 --query-count 100`. Katalog: tych samych 8874 kształtów treningowych i walidacyjnych; 100 tych samych zapytań walidacyjnych rozłożonych po całym zakresie ID. Dokładny punkt odniesienia to pełny ranking ważonego RMSE z dopasowaniem obrotu C. PCA-16 i LSH wybierają odpowiednio 25, 50 lub 100 kandydatów, po czym obie pule są ponownie porządkowane tą samą dokładną miarą. LSH używa zgodnych z istniejącą kwerendą pasm: liczba pasujących pasm malejąco, następnie `file_id` rosnąco; brak pasujących pasm oznacza brak kandydata. Kody wyliczone z eksportu były identyczne z kodami w PostgreSQL dla 20/20 rozproszonych rekordów kontrolnych.

| Metoda | Pula 25: Recall top-10 | Pula 50 | Pula 100 |
|---|---:|---:|---:|
| PCA-16 + dokładny ranking | 0,605 | 0,647 | 0,677 |
| LSH + dokładny ranking | 0,292 | 0,398 | 0,500 |
| Pełny dokładny ranking | 1,000 | 1,000 | 1,000 |

Przy puli 25 sparowana różnica PCA minus LSH wynosi 0,313; bootstrap 10 000 resamplowań 100 zapytań, ziarno 42, dał orientacyjny przedział 95% [0,254; 0,374]. Wynik wspiera PCA jako skuteczniejszą selekcję kandydatów **w tym korpusie i przy tej miarze referencyjnej**. Nie dowodzi zgodności z ocenami ekspertów ani przewagi w całej bazie. Mediana lokalnego pełnego rankingu wyniosła około 0,099 s na zapytanie, mediana wyszukania PCA około 0,0013 s, a lokalnego dopasowania pasm LSH około 0,0022 s przy puli 25; dodatkowy dokładny ranking 25 kandydatów trwał zwykle poniżej 0,001 s. Są to orientacyjne czasy pojedynczego uruchomienia bez odczytu PostgreSQL, ekstrakcji cech, serializacji i części kosztów budowy indeksu; nie należy ich traktować jako porównania produkcyjnej latencji. Dane per zapytanie, rozmiary pul i czasy są w ignorowanym przez Git `per_query.csv`.

Ograniczenia: zredukowany katalog zawiera po jednym reprezentancie `feature_digest`, więc rzeczywista kwerenda LSH na 1,49 mln cech może mieć inną selektywność i czas. Pełny ranking tu oznacza 8874 kształty, a nie całą bazę. Dobór PCA-16 nastąpił na walidacji; część testowa nie była otwierana. Następne kroki: audyt producentów i rodzin względem bazy oraz osobny pomiar online LSH na zamrożonych zapytaniach bez modyfikowania testu.

## 2026-12-06 — audyt kwerendy LSH w PostgreSQL

Status: pomiar wykonany w trybie tylko do odczytu na rzeczywistej bazie; zapytania pochodzą z walidacji, test nie był otwierany. `photolab.ml_lsh_online_audit` używa tych samych ośmiu kodów pasm i kolejności co `candidate_file_ids`, lecz pobiera także `feature_digest` do pomiaru powtórzeń. Polecenia z `--artifact experiments/runs/pca-dimensions-strata-100q-20261206/pca-16 --query-count 30`: osobno `--limit 100 --output experiments/runs/lsh-online-30q-20261206` oraz `--limit 1000 --output experiments/runs/lsh-online-30q-limit1000-20261206`. Wyniki dotyczą 30 zapytań rozłożonych po walidacji i obejmują tylko czas kwerendy po nawiązaniu połączenia.

| Surowy limit | Mediana czasu | 95. percentyl czasu | Mediana różnych kształtów | Minimum różnych kształtów | Zapytania zawierające wzorzec |
|---:|---:|---:|---:|---:|---:|
| 100 | 0,465 s | 1,040 s | 30,5 | 1 | 19/30 |
| 1000 | 0,470 s | 1,109 s | 252,5 | 4 | 27/30 |

Duplikaty `feature_digest` istotnie zajmują pulę wyników pełnego katalogu; zwiększenie limitu nie gwarantuje zadanej liczby różnych kształtów. W `indexing.py` dodano opcję `unique_shapes`, która zachowuje pierwszego reprezentanta skrótu w kolejności LSH i usuwa kształt wzorca. `rank_catalogue` używa jej domyślnie. Odczyt surowy nadal jest dostępny dla dotychczasowych wywołań `candidate_file_ids`. Pierwszy odczyt unikalnego trybu pobiera do dziesięciu razy więcej surowych rekordów; jeśli to za mało, ponawia raz z limitem 20 000. Nadal może zwrócić mniej niż żądany limit. Zmiana nie jest dowodem lepszej trafności fotometrycznej i wymaga osobnego pomiaru latencji aplikacji oraz wpływu na ranking. Nie wykonywano importu ani zapisu do PostgreSQL.

Kontrola rzeczywistego pliku ID `350960`: `candidate_file_ids(..., max_candidates=100, unique_shapes=True)` zwróciło 100 różnych kształtów bez pliku wzorca w 0,331 s. To pojedynczy pomiar po nawiązaniu połączenia i nie zastępuje testu rozkładu czasów dla wielu zapytań.

## 2026-12-06 — adaptacyjne uzupełnianie unikalnej puli LSH

Status: zmiana zaimplementowana, przetestowana i zmierzona na 30 zapytaniach walidacyjnych. Przy pierwszym odczycie 1000 surowych trafień dla trzech zapytań uzyskano mniej niż 100 różnych kształtów. Dla przykładu ID `1275649` miało tylko 4 różne skróty w pierwszym tysiącu, lecz 3512 w pierwszych 20 000 trafień. `candidate_file_ids(..., unique_shapes=True)` ponawia teraz zapytanie z limitem 20 000 tylko wtedy, gdy pierwszy wynik był pełny, a pula unikalnych kształtów jest za mała. Zachowuje kolejność wynikającą z liczby pasujących pasm i ID pliku.

Audyt: `.venv/Scripts/python.exe -m photolab.ml_lsh_online_audit --artifact experiments/runs/pca-dimensions-strata-100q-20261206/pca-16 --output experiments/runs/lsh-online-30q-adaptive-final-20261206 --query-count 30 --limit 100 --unique-shapes`. Wszystkie 30 zapytań uzyskały 100 różnych kandydatów; 3/30 wymagały ponowienia. Mediana czasu samych kwerend wraz z deduplikacją wyniosła 0,462 s, 95. percentyl 1,231 s. Czasy pochodzą z jednego uruchomienia i zależą od obciążenia bazy; nie obejmują połączenia, odczytu fotometrii ani dokładnego rankingu. Bezpośrednie sprawdzenie rzeczywistego pliku ID `1275649` przez `candidate_file_ids` dało 100 kandydatów bez wzorca w 1,039 s. Nadal nie ma gwarancji 100 różnych kształtów dla każdego zapytania, bo odczyt kończy się na 20 000 rekordów.

## 2026-12-06 — koszt pełnego wyszukiwania LSH

Status: pomiar wykonany na 20 rzeczywistych zapytaniach walidacyjnych, rozłożonych po całym zakresie ID; baza tylko do odczytu. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_catalogue_timing --artifact experiments/runs/pca-dimensions-strata-100q-20261206/pca-16 --output experiments/runs/catalogue-timing-20q-20261206 --query-count 20 --candidates 100`. Mierzono kolejno odczyt wzorca, kwerendę LSH z deduplikacją, odczyt 100 fotometrii oraz dokładny ranking z obrotem C. Wszystkie 20 zapytań dostarczyły 100 fotometrii.

Mediana pełnego czasu: **0,870 s**, 95. percentyl **1,311 s**. Mediany części: kwerenda 0,487 s, odczyt kandydatów 0,144 s, dokładny ranking 0,165 s; mediana odczytu wzorca stanowi pozostały koszt. Suma median części nie musi być równa medianie sum. Czasy obejmują połączenia PostgreSQL, ale nie renderowanie Streamlit ani pełną ocenę użyteczności wyników. Są to pojedyncze przebiegi lokalne, wrażliwe na cache i obciążenie komputera. Lokalny `per_query.csv` zachowuje wszystkie pomiary.

## 2026-12-06 — niezależna kontrola składu większej próby

Status: wykonano porównanie dwóch deterministycznych próbek rzeczywistych kształtów. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_population_compare --export experiments/runs/export-strata-32x500-20261206 --output experiments/runs/population-compare-20261206.json`. Punkt odniesienia wybiera około 1/64 zakwalifikowanych plików z całej bazy przez skrót ID z innym ziarnem, nie przenosi wektorów i deduplikuje `feature_digest`, zachowując najniższe ID. Z 23 320 plików uzyskano 15 863 różne kształty; badany eksport ma 11 211 kształtów. To niezależna próba porównawcza, nie spis wszystkich kształtów w bazie.

| Wskaźnik wśród reprezentantów kształtów | Badany eksport | Niezależna próba bazowa |
|---|---:|---:|
| Udział LDT | 9,82% | 9,02% |
| `valid with limitations` | 22,09% | 20,71% |
| Znany producent | 99,15% | 99,29% |
| Różne niepuste nazwy producentów po normalizacji | 234 | 250 |

W badanym eksporcie nie wystąpiły 52 nazwy producentów obecne w niezależnej próbie bazowej. Największy producent w próbie bazowej miał udział 8,40%, a w badanym eksporcie 7,33%; dla innych częstych producentów różnice były rzędu pojedynczych punktów procentowych lub mniejsze. To pozwala wskazać konkretne różnice składu, lecz nie potwierdza reprezentatywności rodzin produktów ani geometrii rozsyłów. Proporcje w obu kolumnach są liczone po deduplikacji kształtów, więc nie należy ich porównywać bezpośrednio z udziałami wszystkich plików katalogu. Szczegółowe liczności nazw zapisano lokalnie w JSON, poza Git.

## 2026-12-06 — wpływ rozmiaru puli kandydatów

Status: porównanie wykonane na tych samych 100 zapytaniach walidacyjnych i 8874 kształtach treningowych oraz walidacyjnych; test pozostaje zamrożony. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_compare_retrieval --artifact experiments/runs/pca-dimensions-strata-100q-20261206/pca-16 --output experiments/runs/retrieval-pools-100q-20261206 --query-count 100 --candidate-sizes 25 50 100 200 500 1000`. Przed przebiegiem 100 zapytań sprawdzono koszt na 20 zapytaniach. Każda pula jest ponownie szeregowana dokładnym RMSE z dopasowaniem obrotu C. Wynik nie używa ocen człowieka i nie dotyczy pełnego katalogu PostgreSQL.

| Pula | PCA-16: Recall top-10 | LSH: Recall top-10 |
|---:|---:|---:|
| 25 | 0,605 | 0,292 |
| 50 | 0,647 | 0,398 |
| 100 | 0,677 | 0,500 |
| 200 | 0,720 | 0,573 |
| 500 | 0,777 | 0,627 |
| 1000 | 0,834 | 0,669 |

Zwiększenie puli do 1000 (11,3% katalogu porównawczego) nadal nie odzyskało całego dokładnego top-10. W LSH dla części zapytań nie istnieje tyle kształtów z choć jednym pasującym pasmem; najmniejsza liczba dostępnych kandydatów w 100 zapytaniach wyniosła 16, choć mediana przy puli 1000 osiągnęła 1000. Lokalne czasy ponownego rankingu dużych pul są niestabilne i nie opisują kosztu odczytu fotometrii z bazy. Wyniki `per_query.csv` zachowują liczbę dostępnych kandydatów i oba pomiary recall.

`photolab.ml_retrieval_subgroups` łączy wynik per zapytanie z metadanymi sprawdzonego eksportu; polecenie: `.venv/Scripts/python.exe -m photolab.ml_retrieval_subgroups --export experiments/runs/export-strata-32x500-20261206 --per-query experiments/runs/retrieval-pools-100q-20261206/per_query.csv --output experiments/runs/retrieval-pools-100q-20261206/subgroups.csv`. Wśród 100 zapytań jest 91 IES i 9 LDT, 77 `valid` i 23 `valid with limitations`. Przy puli 100 recall PCA wyniósł 0,665 dla IES i 0,800 dla LDT; LSH odpowiednio 0,511 i 0,389. Liczność LDT jest zbyt mała do wniosku o różnicy między formatami. Przy puli 1000 LSH miało dla LDT 0,711 i IES 0,665, więc kierunek różnicy zmienia się wraz z pulą. Przed interpretacją podgrup potrzebna jest większa liczba zapytań każdego formatu i analiza trudnych przypadków.

## 2026-12-06 — korekta podziału grup po obrocie C

Status: błąd metodyczny wykryty, poprawiony i zweryfikowany testem numerycznym oraz nowym podziałem rzeczywistych danych. Dla zapytania ID `948180` dokładny RMSE po obrocie do kandydata `980681` wynosi około `1e-6`, a odległość ich zapisanych wektorów bez obrotu około `0,271`. W starej implementacji `shape_groups` takie pary nie były łączone. Analogiczny przypadek występuje dla ID `1139719` i `1029508`: około `6e-6` po obrocie wobec `0,362` bez obrotu. Przyczyną jest niestabilność wybranego obrotu kanonicznego wobec niewielkich zmian danych. Dotychczasowy podział oparty wyłącznie na odległości zapisanych wektorów nie zabezpieczał przed tym przeciekiem.

Nowe grupowanie używa modułów współczynników FFT po kierunku C jako niezmiennika obrotu do znalezienia możliwych bliskich par, a następnie sprawdza każdą parę dokładną odległością euklidesową po 36 dopuszczonych obrotach. Nierówność Parsevala i nierówność `||a|-|b|| ≤ |a-b|` gwarantują, że para w promieniu `1e-4` po obrocie nie zostanie odrzucona na etapie FFT. Połączenia po identyfikatorze produktu i przechodniość grup pozostają zachowane. Nie zmieniono cechy `shape-v2` ani indeksu w bazie.

W starej próbie 11 211 kształtów było 9184 grup; nowe grupowanie daje 7108. **523 nowe grupy**, obejmujące **2928 rekordów**, zawierały w starym podziale jednocześnie trening i walidację lub test. W starszym artefakcie `pca32-v5` z 2000 kształtów wykryto 48 grup przecinających trening i walidację. Stare wyniki rekonstrukcji i recall zachowano wyłącznie jako historię wykrycia problemu; nie są miarą generalizacji.

Nowy podział: `.venv/Scripts/python.exe -m photolab.ml_split --source experiments/runs/export-strata-32x500-20261206 --output experiments/runs/split-strata-rotation-20261206`. Czas 7,4 s; 6768 kształtów w treningu, 2072 w walidacji, 2259 w teście, 112 wykluczonych wraz z grupami. Wykluczone pozostają skróty z zamrożonych par eksperckich. Zestaw testowy nie był oceniany.

Na nowym podziale odtworzono `.venv/Scripts/python.exe -m photolab.ml_compare_pca --source experiments/runs/export-strata-32x500-20261206 --split experiments/runs/split-strata-rotation-20261206 --output experiments/runs/pca-dimensions-rotation-100q-20261206 --query-count 100`. Walidacyjny błąd rekonstrukcji PCA-16 wynosi 0,002031, a suma wyjaśnionej wariancji treningu 95,66%. Dla PCA-8/16/32/64/128 Recall dokładnego top-10 przy puli 25 wyniósł odpowiednio 0,611/0,624/0,612/0,614/0,615. Nie wybiera to jednoznacznego modelu. Zapytania walidacyjne są inne niż w starej próbie; różnic wartości nie wolno interpretować jako samego efektu poprawki grupowania.

Porównanie PCA-16 z LSH po poprawce: `.venv/Scripts/python.exe -m photolab.ml_compare_retrieval --artifact experiments/runs/pca-dimensions-rotation-100q-20261206/pca-16 --output experiments/runs/retrieval-rotation-100q-20261206 --query-count 100 --candidate-sizes 25 50 100 200 500 1000`. Korpus obejmuje 8840 kształtów treningowych i walidacyjnych. Przy puli 25 Recall top-10 wyniósł 0,624 dla PCA i 0,351 dla LSH; przy puli 100 odpowiednio 0,695 i 0,520, a przy puli 1000 odpowiednio 0,825 i 0,651. Punkt odniesienia to pełny ranking ważonego RMSE w tej próbce, nie oceny ekspertów ani pełny katalog. Pełne wyniki per zapytanie i czasy są w lokalnym katalogu eksperymentu.

## 2026-12-06 — PCA z przeszukaniem obrotów zapytania

Status: wariant badawczy zaimplementowany i przetestowany na walidacji; nie jest jeszcze modelem docelowym ani funkcją wyszukiwania w pełnej bazie. Źródłem hipotezy były trudne zapytania, w których niemal identyczny kształt po obrocie miał dużą odległość w kanonicznym ustawieniu PCA. Nowy wariant rzutuje 36 cyklicznych obrotów wektora zapytania do tego samego, wcześniej wytrenowanego PCA-16. Dla każdego kandydata bierze najmniejszą odległość w przestrzeni PCA, a potem stosuje dotychczasowy dokładny ranking z obrotem C. Obliczenia kandydatów odbywają się partiami po 4096, bez jednoczesnego tworzenia macierzy odległości dla całego katalogu. Nie zmieniono cechy `shape-v2`, modelu PCA ani indeksu w PostgreSQL.

Polecenie: `.venv/Scripts/python.exe -m photolab.ml_compare_retrieval --artifact experiments/runs/pca-dimensions-rotation-100q-20261206/pca-16 --output experiments/runs/retrieval-rotation-aware-100q-20261206 --query-count 100 --candidate-sizes 25 50 100 200 500 --rotation-pca`. Korpus 8840 kształtów oraz 100 zapytań walidacyjnych są identyczne dla trzech metod. Test i grupy wykluczone pozostają poza eksperymentem.

| Pula | PCA-16 bez obrotów | PCA-16 z 36 obrotami | LSH |
|---:|---:|---:|---:|
| 25 | 0,624 | 0,965 | 0,351 |
| 50 | 0,660 | 0,991 | 0,434 |
| 100 | 0,695 | 0,999 | 0,520 |
| 200 | 0,729 | 1,000 | 0,588 |
| 500 | 0,777 | 1,000 | 0,628 |

Wartości oznaczają średni Recall dokładnego top-10 ważonego RMSE, nie zgodność z ocenami ekspertów. Przy puli 25 wariant obrotowy poprawił wynik na 53 zapytaniach, dał taki sam na 46 i gorszy na 1. Sparowana różnica względem PCA bez obrotów wyniosła 0,341; orientacyjny bootstrap 10 000 resamplowań zapytań z ziarnem 42 dał przedział 95% [0,268; 0,415]. Ponieważ hipoteza powstała po oględzinach tych danych walidacyjnych, przedział jest opisowy i nie stanowi niezależnego potwierdzenia skuteczności.

Mediana lokalnego wyszukania kandydatów: około 0,040 s dla wariantu z obrotami, 0,005 s dla PCA bez obrotów i 0,002 s dla LSH; mediana pełnego dokładnego rankingu 8840 wektorów w tym uruchomieniu około 0,091 s. Czasy nie obejmują odczytu PostgreSQL ani ekstrakcji cech, a skanowanie 36 obrotów ma koszt rosnący liniowo z liczbą kandydatów. Nie wolno przenosić tej relacji czasów na bazę 1,49 mln cech bez osobnego benchmarku. Następny krok: ustalić wariant i protokół oceny na niezależnym zbiorze testowym, a przed wdrożeniem pełnego katalogu ocenić skalowalność lub indeksowanie obrotów.

## 2026-12-06 — koszt skanowania PCA z obrotami przy większej liczbie embeddingów

Status: pomiar kosztu obliczeń na powtórzonych rzeczywistych embeddingach, **bez oceny trafności**. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_rotation_scaling --artifact experiments/runs/pca-dimensions-rotation-100q-20261206/pca-16 --output experiments/runs/rotation-scaling-3q-20261206 --query-count 3`. Wzięto embeddingi 8840 rzeczywistych kształtów i powielono je w pamięci, aby uzyskać większe tablice; zapytania pozostały trzema rzeczywistymi wektorami walidacyjnymi. Limit bezpieczeństwa ogranicza tablicę embeddingów do 128 MiB. Czas obejmuje 36 rzutowań zapytania, porcjowane obliczenie odległości i sortowanie wszystkich kandydatów, ale nie utworzenie tablicy, odczyt bazy, dokładny ranking ani ekstrakcję cechy.

| Wiersze tablicy | Pamięć samych embeddingów | Mediana czasu z 3 zapytań |
|---:|---:|---:|
| 8840 | 0,54 MiB | 0,040 s |
| 35 360 | 2,16 MiB | 0,164 s |
| 141 440 | 8,63 MiB | 0,629 s |
| 565 760 | 34,53 MiB | 2,531 s |
| 1 486 853 | 90,75 MiB | 6,676 s |

Wzrost jest bliski liniowemu dla tego algorytmu i tych tablic. Pojedynczy wcześniejszy pomiar dla 1 486 853 powtórzonych embeddingów dał 2,452 s, więc nawet koszt samego skanu jest wrażliwy na warunki uruchomienia. Pamięć w tabeli obejmuje tylko embeddingi, bez tablic pomocniczych, identyfikatorów i procesu Pythona. Powtórzone embeddingi nie odtwarzają struktury ani selektywności rzeczywistej bazy; liczby nie są benchmarkiem produkcyjnym. Na tej podstawie pełne skanowanie 36 obrotów dla każdego zapytania wymaga dalszej optymalizacji lub indeksowania przed integracją z katalogiem 1,49 mln cech. Zbioru testowego nie otwierano.

## 2026-12-07 — trening PCA na niezmienniczych modułach Fouriera

Status: nowy wariant reprezentacji zaimplementowany, przetestowany i porównany na walidacji; nie jest jeszcze modelem docelowym ani pomiarem pełnej bazy. Po zmianie kontraktu `analysis.py` w commicie `c74c1a3` stary artefakt PCA odmawiał załadowania. Przebudowano PCA-16 na niezmienionym eksporcie i poprawionym podziale: `.venv/Scripts/python.exe -m photolab.ml_train_export --source experiments/runs/export-strata-32x500-20261206 --split experiments/runs/split-strata-rotation-20261206 --output experiments/runs/pca16-rotation-current-20261207 --components 16`. Nowsza zmiana `analysis.py` dodaje odrzucanie zerowej normy, bez zmiany wartości poprawnych wektorów. Starych artefaktów nie ładowano z pominięciem kontroli zgodności.

Reprezentacja `fourier-magnitude-rfft-c36-g19-ortho-v1`: dla każdego z 19 kątów γ oblicza moduł 19 współczynników rzeczywistego FFT po 36 płaszczyznach C, z normalizacją ortogonalną. Daje to 361 wartości na plik. Wejście stanowią istniejące wektory `shape-v2`, już znormalizowane do maksimum i ważone. Moduł FFT jest niezmienniczy względem cyklicznego obrotu C, ale **traci informację o fazie**: odbicia lustrzane mogą mieć identyczną reprezentację mimo różnego rozsyłu po dopuszczonych obrotach. Dlatego jest to cecha do wyboru kandydatów, po której nadal potrzebny jest dokładny ranking fotometryczny. Nie zmieniono indeksu cech PostgreSQL.

Polecenie treningu i porównania: `.venv/Scripts/python.exe -m photolab.ml_fourier_pca --artifact experiments/runs/pca16-rotation-current-20261207 --output experiments/runs/fourier-pca-100q-final2-20261207 --query-count 100`. PCA-8/16/32/64/128 dopasowano wyłącznie na tych samych 6768 kształtach treningowych. Walidacja obejmuje 2072 kształty; 100 zapytań rozłożono po jej zakresie ID. Katalog dokładnego rankingu obejmuje 8840 kształtów treningowych i walidacyjnych. 2259 kształtów testowych nie użyto do dopasowania, doboru wariantu ani obliczania metryk. Każdy model jest zapisany bez pickle w NPZ; `run.json` zawiera wersję reprezentacji, skróty źródła i modeli, parametry, ziarno, wersje bibliotek i środowisko.

| Składowe Fourier-PCA | Wariancja w przestrzeni Fouriera | RMSE rekonstrukcji Fouriera | Recall top-10, pula 25 | Pula 50 | Pula 100 |
|---:|---:|---:|---:|---:|---:|
| 8 | 97,09% | 0,002138 | 0,916 | 0,972 | 0,994 |
| 16 | 99,08% | 0,001232 | 0,963 | 0,997 | 1,000 |
| 32 | 99,75% | 0,000671 | 0,982 | 0,999 | 1,000 |
| 64 | 99,94% | 0,000336 | 0,987 | 1,000 | 1,000 |
| 128 | 99,99% | 0,000152 | 0,990 | 1,000 | 1,000 |

Recall oznacza udział dokładnego top-10 ważonego RMSE z dopasowaniem obrotu C odzyskany przez pulę sąsiadów Fourier-PCA; nie mierzy zgodności z ocenami ekspertów. RMSE rekonstrukcji w tabeli dotyczy **modułów FFT**, nie pierwotnego rozsyłu 684D, więc nie należy porównywać go liczbowo z RMSE rekonstrukcji zwykłego PCA. Mediana lokalnego wyszukania Fourier-PCA-32 wyniosła około 0,0015 s na tym indeksie; czas nie obejmuje PostgreSQL, ekstrakcji cechy ani dokładnego ponownego rankingu. Trening tego wariantu trwał około 0,34 s, bez pełnego kosztu odczytu i zapisu artefaktów.

Na identycznych 100 zapytaniach Fourier-PCA-32 uzyskało przy puli 25 wynik 0,982, a wcześniejszy wariant PCA-16 sprawdzający 36 obrotów zapytania 0,965. Sparowana różnica 0,017 ma orientacyjny przedział bootstrap 95% [-0,006; 0,044] (10 000 resamplowań zapytań, ziarno 42), więc przewaga nie została potwierdzona. Obie metody powstały po analizie tej walidacji. Wariant Fourier jest obiecujący pod względem kosztu wyszukania, ale wymaga sprawdzenia kolizji fazowych, skalowalności indeksu i niezależnej oceny testowej przed wyborem modelu końcowego.

### Rozkład błędów w 100 zapytaniach walidacyjnych

Ponowna analiza `per_query.csv` pokazuje, ile zapytań nie odzyskało całego dokładnego top-10. Liczba brakujących sąsiadów dotyczy łącznie 1000 pozycji odniesienia.

| Składowe | Pula 25: zapytania z brakami / brakujący sąsiedzi | Pula 50: zapytania z brakami / brakujący sąsiedzi | Pula 100: zapytania z brakami / brakujący sąsiedzi |
|---:|---:|---:|---:|
| 8 | 25 / 84 | 11 / 28 | 3 / 6 |
| 16 | 13 / 37 | 3 / 3 | 0 / 0 |
| 32 | 10 / 18 | 1 / 1 | 0 / 0 |
| 64 | 7 / 13 | 0 / 0 | 0 / 0 |
| 128 | 5 / 10 | 0 / 0 | 0 / 0 |

Dla 32 składowych najtrudniejsze zapytanie (file_id 643634) odzyskało 6 z 10 sąsiadów przy puli 25, a wszystkich przy puli 50. Jedyny brak przy puli 50 dotyczył file_id 1038767; przy puli 100 odzyskano całe top-10. Pula 100 wymaga jednak dokładnego porównania większej liczby kandydatów. Wyniki opisują wyłącznie tę próbę walidacyjną; same nie rozstrzygają, czy źródłem błędów jest utrata fazy, redukcja PCA czy ograniczenie puli. Te przypadki należy zbadać przed zamrożeniem protokołu i oceną testową.

### Audyt dziesięciu zapytań z brakami

Dla dziesięciu zapytań z brakami przy puli 25 porównano pozycje tych samych dokładnych sąsiadów w pełnej przestrzeni 361 modułów FFT i w zapisanym Fourier-PCA-32. Korpus i dokładny ranking są takie same jak wyżej; w obu przestrzeniach użyto odległości euklidesowej i rozstrzygania remisów według ID. To analiza walidacyjna, bez użycia testu.

| ID zapytania | Braki w top-10 przy puli 25: pełny FFT | Braki: PCA-32 | Najdalsza pozycja w FFT / PCA |
|---:|---:|---:|---:|
| 197720 | 0 | 1 | 25 / 27 |
| 356589 | 0 | 1 | 25 / 28 |
| 612889 | 1 | 1 | 39 / 40 |
| 643634 | 4 | 4 | 32 / 37 |
| 654662 | 0 | 3 | 21 / 32 |
| 842716 | 1 | 1 | 27 / 28 |
| 856866 | 1 | 1 | 26 / 26 |
| 1038767 | 2 | 2 | 50 / 51 |
| 1360795 | 0 | 1 | 11 / 28 |
| 1460722 | 2 | 3 | 46 / 44 |

Pełny FFT daje 11 braków, PCA-32 daje 18. W czterech zapytaniach pełny FFT odzyskuje całe top-10 przy puli 25, a PCA nie; w pozostałych błędy występują już przed redukcją. Sama różnica odległości FFT i dokładnego RMSE nie dowodzi kolizji fazowej konkretnej pary. Pula 100 odzyskuje w tej próbie komplet także po PCA, lecz wymaga dalszej niezależnej oceny i pomiaru kosztu.

### Pilot wspólnych wykluczeń na walidacji

Wprowadzono wspólną regułę wykluczającą samo zapytanie, identyczny `feature_digest` i znany produkt o tej samej parze producent/numer katalogowy. Brak któregokolwiek pola produktu nie jest uznawany za dopasowanie i jest zliczany. Filtr działa przed ograniczeniem puli, również w pełnym rankingu odniesienia; sprawdzana jest zgodność identyfikatorów i skrótów z metadanymi. Ta sama reguła jest dostępna w funkcjach porównania PCA/LSH oraz Fourier-PCA, ale nie jest jeszcze podłączona do ich CLI.

Pilotaż na zweryfikowanym eksporcie i trzech dotychczasowych zapytaniach walidacyjnych: spośród 8840 pozycji korpusu 411 nie ma kompletnej pary pól produktu; jedno z trzech zapytań również ma niepełne dane. Żadne z trzech nie miało w korpusie znanego wariantu tego samego produktu. Dla puli 100 recall wyniósł 1,0 dla PCA i Fourier-PCA oraz 0,767 dla LSH. Trzy zapytania służą wyłącznie kontroli działania, a nie porównaniu jakości. Test pozostaje nieoceniony. Z powodu braków metadanych nie da się zagwarantować usunięcia wszystkich wariantów produktów.

Wspólne polecenie walidacyjne: `.venv/Scripts/python.exe -m photolab.ml_validation_comparison --source experiments/runs/export-strata-32x500-20261206 --split experiments/runs/split-strata-rotation-20261206 --artifact experiments/runs/pca16-rotation-current-20261207 --fourier experiments/runs/fourier-pca-100q-final2-20261207 --output experiments/runs/comparison-shared-policy-10q-20261207 --query-count 10`. Raport zapisuje parametry, skróty danych, podziału, modeli i kodu, środowisko oraz CSV per zapytanie. Dla 10 walidacyjnych zapytań i puli 100 recall kandydatów wyniósł PCA 0,79, LSH 0,66, Fourier-PCA 1,0. Jest to pilot działania na małej próbie, bez niezależnej oceny testowej. Fourier mierzy tu recall kandydatów bez osobnego pomiaru czasu ich ponownego rankingu; czasy pełnego sortowania w RAM nie są pomiarem pracy z bazą.

### Dokładny ranking Fourier-PCA i pomiar walidacyjny 100 zapytań

Wersja z dokładnym rankingiem wybranych kandydatów: to samo polecenie z `--output experiments/runs/comparison-shared-rerank-100q-20261207 --query-count 100`. Dla 8840 kształtów treningowych i walidacyjnych, puli do 100 oraz wspólnych wykluczeń uzyskano recall końcowego top-10: PCA 0,695, LSH 0,520 i Fourier-PCA-32 1,000. Recall końcowy jest równy recall puli dla wszystkich zapytań; 11 zapytań LSH miało mniej niż 100 dostępnych kandydatów. Nie jest to ocena ekspercka ani niezależna ocena testowa.

Mediana dokładnego rankingu puli Fourier-PCA to 0,00154 s; mediana lokalnego wyszukiwania wraz z filtrowaniem to 0,00909 s. Utworzenie obiektu wyszukiwania zajęło 0,00152 s, a tablica 8840 embeddingów Fourier-PCA-32 zajmuje 1 131 520 bajtów. Liczba bajtów nie obejmuje indeksu, danych wejściowych, tablic pomocniczych ani pamięci procesu. Pomiar dotyczy pełnego sortowania w RAM, bez PostgreSQL i ekstrakcji; czasy metod nie są w pełni porównywalne, ponieważ dla PCA pomiar wyszukania nie obejmuje filtrowania. Wartości zależą od sprzętu i obciążenia i nie są benchmarkiem całego katalogu.

## 2026-12-07 — niezależna ocena testowa wyszukiwania

Protokół oraz kod zamrożono przed wykonaniem oceny w commicie `cf0e864`. Polecenie: `.venv/Scripts/python.exe -m photolab.ml_validation_comparison --source experiments/runs/export-strata-32x500-20261206 --split experiments/runs/split-strata-rotation-20261206 --artifact experiments/runs/pca16-rotation-current-20261207 --fourier experiments/runs/fourier-pca-100q-final2-20261207 --output experiments/runs/comparison-frozen-test-100q-20261207 --partition test`. Wybrano 100 zapytań równomiernie po uporządkowanych ID ze zbioru testowego; korpus liczył 11 099 kształtów treningowych, walidacyjnych i testowych, bez 112 wykluczonych rekordów. Modele nie były ponownie dopasowane. Raport i wyniki per zapytanie są lokalnie; SHA-256 listy ID zapytań to `fda3093e3ad8eb163459c2ff3b71dacbde5d4e67479969e04c8aa4fa40992a5a`.

| Metoda | Średni recall końcowego top-10 | Zapytania bez pełnego top-10 | Zapytania z pulą poniżej 100 |
|---|---:|---:|---:|
| PCA | 0,765 | 40 | 0 |
| LSH | 0,526 | 74 | 8 |
| Fourier-PCA-32 | 1,000 | 0 | 0 |

Punkt odniesienia to pełny ranking ważonego RMSE po 36 obrotach na tym samym korpusie, a nie oceny ekspertów. Wynik końcowy i recall kandydatów były jednakowe dla wszystkich zapytań. Znane warianty produktów, identyczne skróty i zapytanie wykluczano przed ograniczeniem puli. W korpusie 516 pozycji nie miało kompletnych metadanych produktu, podobnie jak 6 zapytań; dlatego nie można zagwarantować wykluczenia wszystkich wariantów. Korpus zawiera pozostałe pozycje testowe, w tym potencjalnie bliskie kształty z tej samej grupy; wynik opisuje wyszukiwanie w tym korpusie, nie generalizację do całego katalogu.

Mediana lokalnego wyszukiwania Fourier-PCA wraz z filtrowaniem wyniosła 0,01023 s, a dokładnego rankingu puli 0,00156 s. Tablica 11 099 embeddingów zajmuje 1 420 672 bajty. Nie są to pełne pomiary pamięci ani czasu zapytania do PostgreSQL; metody mają różny zakres pomiaru filtrowania. Oceny eksperckiej ani osobnej próby 128 par nie użyto. Kolejny etap to pomiar na większym rzeczywistym indeksie i kompletna integracja, bez dostrajania modelu do tego testu.

## 2026-12-07 — rzeczywisty indeks 50 000 kształtów

Mały eksport 32 × 1000 plików dał 20 567 unikalnych kształtów; pilot indeksu 20 000 na 5 zapytaniach uzyskał recall 1,0, a utworzenie reprezentacji i obiektu wyszukiwania trwało 0,228 s. Następnie eksport 32 × 3200 zwrócił 55 352 unikalne kształty ze 102 400 plików. Z nich wybrano 50 000 równomiernie po uporządkowanych ID i zapisano indeks embeddingów z identyfikatorami, bez pickle: `experiments/runs/large-index-50k-100q-20261207/index.npz`. Źródłowy eksport i model mają sumy kontrolne w lokalnym `report.json`.

Przebieg `photolab.ml_large_index` używa wcześniej wytrenowanego i sprawdzonego Fourier-PCA-32, bez ponownego trenowania. Dla 100 dotychczasowych zapytań walidacyjnych pełny ranking odniesienia obliczono porcjami dla każdego z 50 000 kształtów, po wykluczeniu zapytania, identycznych skrótów i znanych wariantów produktu. Recall top-10 przy puli 100 wyniósł **0,996**; trzy zapytania nie odzyskały pełnego top-10. To porównanie eksploracyjne na wcześniej analizowanych zapytaniach, nie nowy test ani ocena ekspercka. W indeksie 2247 pozycji nie ma kompletnej pary producent/numer katalogowy, co ogranicza skuteczność wykluczania wariantów.

Nowego eksportu nie podzielono ponownie na grupy i może on zawierać rozsyły niemal identyczne z zapytaniami lub danymi treningowymi. Indeks służy pomiarowi wyszukiwania w powiększonym korpusie, a nie niezależnej ocenie generalizacji ani nowemu treningowi.

Przygotowanie embeddingów i obiektu wyszukiwania trwało 0,590 s; mediana lokalnego pobrania i filtrowania puli wyniosła 0,0393 s, a powtórnego rankingu 0,00393 s. Same tablice zajmują 6 400 000 bajtów dla embeddingów i 136 800 000 bajtów dla wektorów źródłowych. Pomiary nie obejmują pobrania z PostgreSQL, ekstrakcji ani pełnej pamięci procesu, a wyszukiwanie wykonuje pełne sortowanie w RAM. Ranking wzorcowy jest liczony osobno i porcjami.

## 2026-12-07 — rzeczywisty indeks 100 000 kształtów

Eksport 32 × 8500 plików dał 124 023 unikalne kształty ze 272 000 plików. Wybrano 100 000 równomiernie po uporządkowanych ID, korzystając z tego samego zamrożonego modelu i 100 zapytań walidacyjnych co wyżej; zapisany indeks znajduje się w `experiments/runs/large-index-100k-100q-20261207/index.npz`. Przy puli 100 średni recall top-10 wyniósł **0,995**, z trzema niepełnymi zapytaniami. Zawartość powiększonego korpusu jest inna niż w pomiarze 50 000, więc różnica nie opisuje wyłącznie liczby rekordów. W indeksie 4377 pozycji ma niekompletne metadane produktu. Wcześniejsze zastrzeżenia dotyczące znanych zapytań i braku ponownego grupowania obowiązują również tutaj.

Przygotowanie embeddingów i obiektu wyszukiwania trwało 1,239 s; mediana wyszukania i filtrowania 0,0616 s, mediana dokładnego rankingu 0,00478 s. Same tablice embeddingów i wektorów zajmują odpowiednio 12 800 000 i 273 600 000 bajtów. W trakcie obliczeń odnotowano jednorazowy bieżący odczyt pamięci roboczej procesu około 0,72 GiB; nie jest to pomiar szczytu. Czasy nie obejmują odczytu PostgreSQL ani ekstrakcji cech, a wyszukiwanie sortuje pełną tablicę w RAM.

Dla trzech zapytań z brakami przy puli 100 ponownie wyznaczono pełny ranking i porównano pozycje jego top-10 z pierwszymi 200 i 500 dopuszczonymi sąsiadami Fourier-PCA. Pozostałe 97 zapytań miały już pełny recall przy puli 100. W efekcie średni recall na tych samych 100 zapytaniach wyniósł: dla indeksu 50 000 — 0,996 / 0,998 / 0,998; dla 100 000 — 0,995 / 0,995 / 0,997, odpowiednio dla pul 100 / 200 / 500. Przy indeksie 100 000 najtrudniejsze zapytanie `991396` odzyskało tylko 7 z 10 nawet w puli 500. Diagnoza jest eksploracyjna; indywidualne wyniki zapisano w `larger_pools_diagnostic.json` obok odpowiednich indeksów. Czasu ponownego rankingu większych pul nie zmierzono.

### Analiza zapytania 991396

Porównano pozycje dokładnego top-10 w pełnej przestrzeni 361 modułów FFT oraz w zapisanym indeksie Fourier-PCA-32. Korpus, filtr wykluczeń i ważona odległość z dopasowaniem 36 obrotów C są takie same jak w eksperymencie 100 000; sumę indeksu i kolejność ID sprawdzono przed analizą. Trzy pominięte pozycje wyglądają następująco:

| Pozycja w dokładnym rankingu | ID kandydata | Odległość dokładna | Pozycja w pełnym FFT | Pozycja w Fourier-PCA-32 |
|---:|---:|---:|---:|---:|
| 3 | 99857 | 0,020273 | 1604 | 1604 |
| 4 | 204084 | 0,020366 | 1594 | 1594 |
| 5 | 505212 | 0,020601 | 1597 | 1597 |

**W tym przypadku problem występuje już przed redukcją PCA.** Wśród pierwszych 1600 dopuszczonych kandydatów Fourier-PCA aż 1591 znajduje się w odległości co najwyżej `1e-3` od kandydata `1024981` po optymalnym obrocie; 115 jest w odległości co najwyżej `1e-4`. W pierwszych 500 takich bardzo bliskich kandydatów względem tego samego wzorca jest 114 przy progu `1e-4`. Są to odległości względem jednego wzorca, a nie liczby niezależnie wyznaczonych grup. Ich odległość od zapytania skupia się wokół 0,02072–0,02073; trzech pominiętych kandydatów ma nieco mniejsze odległości dokładne, lecz zostaje wyprzedzonych w reprezentacji Fouriera.

Odbicie każdego kandydata z dokładnego top-10 dało w tym przypadku tę samą odległość od zapytania z dokładnością numeryczną. Nie ustala to przyczyny kolejności ani nie dowodzi konkretnej kolizji fazowej; wynik wskazuje na zatłoczenie puli licznymi podobnymi kształtami oraz różnicę między odległością FFT i dokładną miarą. Zapytanie jest oznaczone `valid with limitations`; ze względu na braki metadanych produktu filtr nie gwarantuje wykluczenia wszystkich wariantów. Wyniki szczegółowe zapisano lokalnie w `query-991396-analysis.json` i `query-991396-crowding.json` obok indeksu 100 000.

Następny eksperyment powinien sprawdzić dobór kandydatów uwzględniający powtarzające się podobne kształty, zachowując istniejący dokładny ranking jako punkt odniesienia i mierząc również koszt. Sama deduplikacja względem wybranego wzorca lub podniesienie progu `1e-4` nie gwarantuje zachowania wszystkich pozycji dokładnego top-10 i nie może być automatycznie uznana za równoważność fotometryczną.

## 2026-12-09 — audyt pełnego eksportu po integracji

W read-only porównano wszystkie 11 211 kształtów (w tym 6768 treningowych) z bieżącą bazą i ponownie obliczono cechy. Wszystkie skróty, wektory i metadane produktu były zgodne z eksportem; jeden rekord zmienił status jakości. Historia wskazuje zmiany `to_cd` dla 87 rekordów i strumienia źródła dla 85; nie odtworzono stanu strumieni z chwili eksportu. Pełne wyniki, metodyka i ograniczenia: [audyt techniczny](ML_TECHNICAL_AUDIT_20261209.md). Testy regresyjne po zmianach: 290 passed w 23,26 s. Nie zmieniono modeli, eksportów ani ocen.

W pierwszej fazie kontrola sum potwierdziła integralność modelu Fourier-PCA-32 i indeksu źródłowego, lecz loader odrzucał indeks z powodu zmienionego skrótu `analysis.py`. Późniejsze, jawne dopuszczenie jednego konkretnego artefaktu opisano niżej; nie zmieniono historycznych plików.

## 2026-12-09 — kontrola oryginałów ZIP

Po wskazaniu `E:\zip` sprawdzono 587 oryginałów: wszystkie 87 rekordów ze zmienionymi parametrami bezwzględnymi oraz 500 innych rekordów równomiernie w zakresie ID. Wszystkie przeszły kontrolę rozmiaru i SHA-256 i dały fotometrię, cechy i status jakości zgodne z bieżącą bazą. Próba jest celowa, a nie reprezentatywna dla katalogu. Szczegóły i ograniczenia: [audyt techniczny](ML_TECHNICAL_AUDIT_20261209.md).

Pełna kontrola ZIP objęła 11 211/11 211 oryginałów: wszystkie spełniły kontrolę rozmiaru i SHA-256, a ponowne parsowanie potwierdziło zgodność fotometrii, cech i statusu jakości. Dwanaście oddzielnych transakcji read-only; szczegóły i ograniczenia w [audycie technicznym](ML_TECHNICAL_AUDIT_20261209.md).

## 2026-12-09 — kontrola zgodności kodu i zachowanego modelu

`pca16-rotation-integration-20261209-v1` dopuszcza wyłącznie określony indeks PCA-16 po kontroli sum obu plików artefaktu oraz starego i nowego kontraktu kodu. Loader ostrzega o zastosowanym dopuszczeniu; zmieniony artefakt lub inny kod są odrzucane. Dalsza kontrola pochodzenia modelu Fourier-PCA-32 potwierdziła podział i indeks 11 099 kształtów; maksymalna różnica ponownie obliczonych embeddingów wyniosła 6,1094761e-7. Wynik nie dowodzi identycznej kolejności w pobliżu remisów. Nie oceniano ani nie strojono na zamrożonym teście. Pełny zakres i ograniczenia: [audyt techniczny](ML_TECHNICAL_AUDIT_20261209.md). Testy regresyjne: 293 passed w 23,00 s.

## Pilotaż strategii zatłoczenia — walidacja, 9 grudnia 2026

`photolab.ml_crowding_validation` używa tylko zapytań walidacyjnych oraz korpusu trening + walidacja, tego samego dokładnego rankingu kształtów i identycznych wykluczeń. Nie trenuje modelu, nie ocenia testu. Rodziny to istniejące grupy podziału, obejmujące bliskie rozsyły po obrocie i znane produkty; nie są definicją zamienności. Punkt odniesienia: 100 najbliższych Fourier-PCA-32. Eksploracyjna reguła adaptacyjna: pula 400 zamiast 100, gdy `(d100-d1)/max(d100,1e-12) < 0,1`; to ustalona reguła techniczna, nie zoptymalizowany próg. Pozostałe warianty wybierają pierwszych 100 różnych grup: tylko reprezentantów albo wszystkich dostępnych członków po rozwinięciu. We wszystkich wariantach jakość mierzy odzyskanie dokładnego top-10 **pojedynczych kształtów**, również po rozwinięciu rodzin. To nie jest ocena rankingu rodzin.

Pilot na 10 zapytaniach walidacyjnych: średni Recall@10 stałej puli 1,0; adaptacyjnej 1,0; samych reprezentantów 0,56; rodzin po rozwinięciu 1,0. Maksymalna wielkość puli po rozwinięciu rodzin wyniosła 301, mediana 138,5. Próba jest zbyt mała do wyboru metody. Pomiary w pamięci nie zawierają PostgreSQL ani ekstrakcji; czas selekcji liczony jest łącznie dla wszystkich strategii. Raport szczegółowy i identyfikatory są lokalne w `experiments/runs/crowding-validation-pilot-20261209`. Pilot nie zawiera zapytania 991396, którego nie ma w tym eksporcie; wymaga ono osobnej analizy większego indeksu.

Przed kolejnym przebiegiem ustalono 100 zapytań wybieranych równomiernie z uporządkowanych ID walidacyjnych, korpus 8840 kształtów, tę samą regułę, ranking i modele. Macierz float32 8840 × 684 zajmuje około 23,1 MiB, embedding 8840 × 32 około 1,08 MiB; całkowite zużycie procesu będzie większe. Pilot trwał około 6 s wraz z uruchomieniem; dla 100 zapytań koszt szacunkowo poniżej kilku minut. Dane historyczne i model pozostaną bez zmian.

### Wynik z góry ustalonego przebiegu 100 zapytań walidacyjnych

Kod i protokół zapisano przed uruchomieniem w commicie `c64024b`. Te same 100 zapytań z części walidacyjnej i ten sam korpus 8840 kształtów porównano ze wspólnym dokładnym rankingiem kształtów. SHA-256 listy zapytań: `5cae4ae0e2f386cb361f7c0505902cff766bdcbfc07a643c6be25a30d29c9bb5`. Szczegóły per zapytanie, CSV, parametry i sumy wejść zapisano w prywatnym katalogu `experiments/runs/crowding-validation-100q-20261209`.

| Strategia | Średni Recall@10 | Niepełne zapytania | Mediana / maksimum liczby kandydatów |
|---|---:|---:|---:|
| Stała pula 100 | 1,000 | 0 | 100 / 100 |
| Adaptacja 100 lub 400 | 1,000 | 0 | 100 / 400 |
| 100 reprezentantów grup | 0,633 | 78 | 100 / 100 |
| 100 grup z rozwinięciem do kształtów | 1,000 | 0 | 162,5 / 301 |

Adaptacja zwiększyła pulę dla jednego zapytania. W każdym zapytaniu recall puli i po ponownym rankingu były jednakowe. Reprezentanci tracą istotne elementy referencyjnego rankingu *kształtów*, ponieważ wiele z nich należy do tej samej grupy; rozwijanie grup je przywraca, lecz podnosi liczbę dokładnych porównań. Sam fakt, że rozwinięcie uzyskało ten sam recall co punkt odniesienia, nie dowodzi jego przewagi. Wyniki dotyczą wybranej walidacji, nie oceny eksperckiej ani całego katalogu. Z 500 wcześniejszych zapytań walidacyjnych uzyskano wcześniej recall 0,9992 dla puli 100, a więc wynik 1,0 na obecnych 100 nie oznacza braku trudnych przypadków.

Czas selekcji liczony jest łącznie dla wszystkich strategii, a czas ponownego rankingu tylko lokalnie w RAM; nie można na tej podstawie wyciągać wniosków o pełnej latencji. Badanie nie obejmuje PostgreSQL, ekstrakcji ani pomiaru szczytu pamięci. Przypadek 991396 pozostaje poza tym korpusem i musi zostać sprawdzony osobno na 100 tys. kształtów. Nie użyto zamrożonej części testowej do strojenia ani wyboru progu.

## 2026-12-09 — zatłoczenie kandydatów w indeksie 100 000: trzy trudne zapytania i dwie kontrole

Protokół i kod zamrożono przed pomiarem w commicie `db5df25` ([protokół](ML_PROTOCOL.md)). Wykorzystano istniejący model Fourier-PCA-32 bez treningu, zweryfikowany eksport i 100-tysięczny indeks. Pięć zapytań walidacyjnych wybrano celowo: trzy uprzednio niepełne `197720`, `991396`, `1360795`, a także pierwsze dwie kontrole z pełnym recall `1932`, `12069`. To badanie trudnych przypadków, nie reprezentatywna próba i nie niezależny test. Większy korpus nie jest odseparowany od wszystkich kształtów zbioru testowego; same zapytania należą do walidacji. Zapytanie kontrolne `12069` nie ma kompletnej tożsamości produktu, więc nie wszystkie warianty można wykluczyć.

Punkt odniesienia to pełny ranking pojedynczych kształtów według ważonego RMSE po 36 obrotach z tą samą polityką wykluczeń. Metody: Fourier-PCA z pulą 100, 400 i 2000; adaptacja 100/400 na podstawie ustalonego wcześniej progu względnego rozrzutu 0,1; 100 zachłannych reprezentantów w pierwszych 2000 sąsiadach; oraz rozwinięcie ich grup w granicach tych 2000. Grupa powstaje przez porównanie do wcześniej wybranego reprezentanta w odległości po obrocie najwyżej 0,001, z filtrem dolnego ograniczenia FFT. Jest zależna od kolejności, nie jest pełną składową grafu ani deklaracją zamienności. Dla każdej metody końcowa miara nadal dotyczy top-10 kształtów.

| Zapytanie | Pula 100 | Pula 400 | Pula 2000 | Adaptacja | Reprezentanci | Rozwinięcie grup (liczba kształtów) |
|---|---:|---:|---:|---:|---:|---:|
| 197720 | 0,9 | 1,0 | 1,0 | 0,9 | 0,8 | 1,0 (830) |
| 991396 | 0,7 | 0,7 | 1,0 | 0,7 | 0,6 | 1,0 (2000) |
| 1360795 | 0,9 | 1,0 | 1,0 | 0,9 | 0,6 | 1,0 (683) |
| 1932 | 1,0 | 1,0 | 1,0 | 1,0 | 0,7 | 1,0 (441) |
| 12069 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 (111) |

W każdej komórce jest Recall@10 po dokładnym rankingu; recall puli był taki sam. Średnie na tej celowej piątce wynoszą odpowiednio 0,90 / 0,94 / 1,00 / 0,90 / 0,74 / 1,00, lecz nie należy uogólniać ich na katalog. Dla `991396` próg adaptacji nie zwiększył puli; po przejrzeniu 2000 kandydatów znaleziono 94 reprezentantów, a rozwinięcie objęło całe 2000. Sama różnorodność reprezentantów utraciła 4 pozycje dokładnego top-10. Pula 2000 odzyskała całość dla wszystkich badanych zapytań, ale nie jest to dowód, że wystarczy dla innych zapytań.

Mediany lokalnego filtrowania i wyszukania/sortowania wyniosły 0,1873 s i 0,0381 s na zapytanie. Mediany ponownego rankingu: pula 100 — 0,00176 s, 400 — 0,00619 s, 2000 — 0,02880 s, rozwinięte grupy — 0,00995 s. Obliczenie grup dla obu wariantów kosztowało medianowo dodatkowo 0,509 s; dla `991396` ok. 1,1 s. Pełny przebieg, łącznie z ładowaniem i kontrolą danych, trwał 14,78 s; szczyt roboczej pamięci procesu Windows wyniósł 1 156 407 296 bajtów. Wartości są lokalnymi pomiarami w RAM; nie obejmują PostgreSQL ani ekstrakcji cech, nie są benchmarkiem end-to-end. Pięć obserwacji nie uzasadnia wnioskowania o p95.

Raport i wejścia: lokalny `experiments/runs/large-crowding-validation-5q-20261209/` zawiera `report.json`, `per_query.csv`, `summary.csv` i `recall_heatmap.svg`. Raport zapisuje identyfikatory, sumy źródeł i kodu, wersje bibliotek i środowisko; SHA-256 szczegółowego CSV: `c1e4db93854e2f8133ae466f49a7428ed2ddce0fd93c40c66a0178008d21444e`. Model `pca-32.npz`: `168385aa925f9720ddd8bd7d4e45290e3a65bc1115efcd433dd0c71947de165e`; indeks: `9b0aeae494baa8c43dec1ba599a7ef97f8473430f4199705d0470d69127b9939`. Pilot `991396` jest osobnym lokalnym artefaktem. To analiza odzyskiwania rankingu, nie ocena ekspertów ani przydatności opraw jako zamienników.

## 2026-12-09 — porównanie sześciu strategii na 100 nowych grupach walidacyjnych

Protokół doboru, ustalone metody i sumę listy zapytań zapisano przed pomiarem w commicie `f86449d` ([protokół](ML_PROTOCOL.md)). Z 1076 dopuszczonych rekordów w 947 grupach wybrano deterministycznie 100 zapytań, po wykluczeniu grup 566 zapytań z czterech wymienionych wcześniejszych pomiarów. Sortowanie skrótów odbywa się po rekordach, a następnie wybierany jest jeden rekord z grupy: większe grupy mogą mieć większą szansę wyboru. To nie jest losowanie jednostajne grup, pełnej populacji ani niezależna próba testowa. Wyłączenie dotyczy wskazanych poprzednich prób; nie dowodzi niezależności od wszystkich wcześniejszych analiz ani od nieznanych rodzin produktów.

Korpus: ten sam wcześniejszy indeks 100 000 rzeczywistych kształtów i zamrożony Fourier-PCA-32. Referencja: pełny ranking pojedynczych kształtów ważonym RMSE po 36 obrotach z identycznym filtrem. Korpus może zawierać kształty ze zbioru testowego; wszystkie nowe zapytania pochodzą z walidacji. Metody i progi opisano w poprzednim eksperymencie. W 14/100 zapytaniach brakowało pełnego klucza produktu; w indeksie 4377 pozycji miało niekompletne metadane. Nie zweryfikowano ponownie wszystkich 100 000 rekordów większego eksportu po korekcie danych; wcześniejszy pełny audyt dotyczył 11 211 kształtów źródłowej próby.

| Strategia | Średni Recall@10 | Niepełne zapytania | Najgorszy recall | Mediana / maksimum liczby kandydatów |
|---|---:|---:|---:|---:|
| Stała pula 100 | 0,989 | 6 | 0,5 | 100 / 100 |
| Stała pula 400 | 1,000 | 0 | 1,0 | 400 / 400 |
| Stała pula 2000 | 1,000 | 0 | 1,0 | 2000 / 2000 |
| Adaptacja 100/400 | 0,989 | 6 | 0,5 | 100 / 100 |
| 100 reprezentantów | 0,483 | 87 | 0,0 | 100 / 100 |
| Grupy rozwinięte w puli 2000 | 0,999 | 1 | 0,9 | 303,5 / 2000 |

Reguła adaptacyjna nie zwiększyła puli w żadnym zapytaniu. Dla każdej metody i zapytania recall puli był zgodny z recall po ponownym rankingu. Pula 100 nie odzyskała pełnego top-10 dla sześciu zapytań; najgorsze `689169` odzyskało 5/10. Pula 400 odzyskała pełne top-10 w tej próbie, ale wynik nie gwarantuje tego dla innych zapytań: wcześniejsze zapytanie `991396` miało recall 0,7 nawet przy puli 400. Same reprezentanty pomijały wiele elementów rankingu kształtów; wariant rozwinięty ograniczył tę stratę kosztem grupowania i większej zmiennej puli. Nie należy utożsamiać tego wyniku z rankingiem rodzin.

Czas lokalny poniżej to suma osobno zmierzonych etapów filtrowania, transformacji z sortowaniem, grupowania (jeśli występuje) i ponownego rankingu; pełny dokładny ranking odniesienia był liczony pomiędzy nimi. Nie obejmuje PostgreSQL, odczytu pliku wejściowego, ekstrakcji cech, ładowania indeksu ani pomiarów online. Kolejność przebiegu może wpływać na pamięć podręczną; nie jest to pełna latencja produkcyjna. Mediana / p95 / maksimum tego lokalnego czasu, w sekundach: pula 100: 0,226 / 0,232 / 0,253; pula 400: 0,230 / 0,240 / 0,258; pula 2000: 0,253 / 0,263 / 0,280; adaptacja: 0,226 / 0,232 / 0,253; reprezentanci: 0,557 / 0,899 / 1,358; rozwinięte grupy: 0,561 / 0,914 / 1,392. Mediana czasu samego ponownego rankingu puli 100/400/2000 wyniosła odpowiednio 0,00189 / 0,00636 / 0,02900 s. Pełny ranking referencyjny: mediana / p95 / maksimum 1,361 / 1,387 / 1,427 s. Cały przebieg trwał 207,0 s; szczyt roboczej pamięci procesu Windows 1 157 021 696 bajtów.

Prywatny katalog `experiments/runs/large-crowding-validation-new-100q-20261209/` zawiera `report.json`, `per_query.csv`, `summary.csv`, `summary.json` i `recall_summary.svg`. Sumy listy zapytań i wyników per zapytanie sprawdzono względem raportu, a kolejność 100 ID względem zamrożonej listy. Raport zawiera sumy danych, modelu i kodu oraz wersje bibliotek i konfigurację platformy. Model nie był ponownie uczony. Testy po zmianach: 298 passed w 22,82 s. Wnioski dotyczą zgodności z rankingiem klasycznym, nie ocen ekspertów ani zamienności opraw.

## 2026-12-09 — diagnostyka siedmiu niepełnych zapytań walidacyjnych

Kod i protokół zapisano przed analizą w commicie `696ab0e`. Na tym samym indeksie 100 000 porównano pozycje dokładnego top-10 w pełnych 361 modułach FFT i w Fourier-PCA-32. Lista dotyczy sześciu niepowodzeń nowej próby oraz wcześniej znanego `991396`; jest celowa, więc nie szacuje skuteczności populacyjnej. Zapisano lokalnie `experiments/runs/hard-query-audit-7q-20261209/`: szczegóły wszystkich 70 par w CSV i raport z sumami kodu, modelu, indeksu i wejść.

| Zapytanie | Minimalna pula FFT dla top-10 | Minimalna pula Fourier-PCA dla top-10 |
|---|---:|---:|
| 630990 | 165 | 204 |
| 689169 | 344 | 353 |
| 639191 | 143 | 156 |
| 1215937 | 111 | 102 |
| 12620 | 125 | 131 |
| 1395661 | 152 | 266 |
| 991396 | 1604 | 1604 |

Dla wszystkich siedmiu co najmniej jedna pozycja dokładnego top-10 wykracza poza pierwszą setkę już w pełnych modułach FFT; redukcja PCA może zmienić jej pozycję w obie strony. Przy `689169` pięć pominiętych pozycji ma rangi FFT 340–344 i PCA 349–353. Przy `991396` maksymalna ranga 1604 potwierdza wcześniejszą obserwację. Takie porównanie nie rozstrzyga, czy faza jest jedyną przyczyną błędu: także geometria odległości FFT różni się od dokładnego RMSE.

Odbicie sześciu z siedmiu kwerend C→−C po najlepszym dozwolonym obrocie ma w tych danych odległość numerycznie 0, natomiast dla `1215937` wynosi około 0,00912. Jedna z jej pominiętych pozycji (`1182805`) miała niezerową odległość od własnego odbicia około 0,00176; same te obserwacje nie wyjaśniają jej rangi. W teście skupienia wokół *pierwszego* sąsiada PCA liczba rekordów w promieniu 0,001 w pierwszych 2000 wyniosła od 1 do 2. Nie przeczy to wcześniejszemu wynikowi dla `991396`, gdzie punktem odniesienia był inny wskazany kandydat (`1024981`); pojedynczy wybrany środek nie opisuje wszystkich zatłoczonych podgrup. Brak pełnego klucza produktu ogranicza wykluczenia w części zapytań i w 4377 kandydatach indeksu.

Przebieg trwał 9,34 s, szczyt roboczej pamięci Windows wyniósł 1 158 008 832 bajty. Nie trenowano modelu, nie strojono progu, nie oceniano zapytań testowych ani nie mierzono latencji online. Rangi opisują historyczny większy eksport; jego pełna zgodność z bieżącą bazą wymaga osobnego audytu. Odbicie FFT traci fazę, ale wyniki nie stanowią dowodu rzeczywistej kolizji fazowej dla każdej pary.

## 2026-12-09 — audyt zgodności 100 000 kształtów po korekcie

Rozszerzony `ml_export_audit` odtworzył ten sam wybór 100 000 pozycji z eksportu 124 023 kształtów, sprawdził sumy eksportu i indeksu oraz kolejność ID. W jednej transakcji `REPEATABLE READ READ ONLY` porównano bazę partiami po 100; pilot 100 pozycji poprzedził pełne odczyty. Wszystkie 100 000 rekordów miały zgodne identyfikatory SHA-256, skróty cech, wektory eksportu i bazy, wektory i skróty przeliczone z bieżącej zapisanej fotometrii, format oraz porównywane metadane produktu. Jest to porównanie skrótu pliku zapisanego w bazie i eksporcie — oryginalnych bajtów tych 100 000 plików nie odczytywano w tym przebiegu.

Dla 24 rekordów status zmienił się z `valid` na `valid with limitations`; wszystkie 24 mają obecnie `to_cd=null`, a obie klasy jakości dopuszczają porównanie kształtu i były uwzględniane w eksporcie. W całym korpusie 125 rekordów nie ma wiarygodnego `to_cd`, 81 942 nie ma `source_flux_lm`, a 4377 nie ma pełnego klucza produktu. Dane bezwzględne i kompletność tożsamości produktu ograniczają więc inne zastosowania; nie oznacza to niezgodności potwierdzonych wektorów kształtu. Dla 24 zmian nie odtworzono stanu oceny eksperckiej ani wszystkich historycznych konwersji.

Pełny odczyt i przeliczenie trwały 110,89 s po wczytaniu wejść; raport i prywatne CSV per rekord: `experiments/runs/large-export-audit-100k-20261209/`. Nie zmieniano bazy, eksportów ani indeksu. Zgodność bieżącej fotometrii z cechami nie jest niezależnym potwierdzeniem poprawności surowych plików producentów ani dowodem, że wszystkie warianty produktów są wykluczane.

## 2026-12-09 — pilotaż porównania z odczytem PostgreSQL na 8840 kształtach

Przed pomiarem zapisano protokół w `a73dd6e` i rozszerzenie z 5 do 20 zapytań w `004fc92`. Te same pierwsze 20 zapytań walidacyjnych z zamrożonej listy, ta sama polityka wykluczeń i korpus trening + walidacja (8840 rekordów przed wykluczeniem) posłużyły do porównania pełnego rankingu po pobraniu bieżących wektorów z PostgreSQL z LSH, PCA-16 i Fourier-PCA-32. Trzy przybliżone metody używały selekcji w RAM, a następnie pobrania wektorów kandydatów z bazy i dokładnego rankingu; zadany limit puli wynosił 400. Oryginalną fotometrię zapytania pobierano i przeliczano z bazy; zgodność wszystkich pobranych wektorów ze sprawdzonym eksportem była warunkiem wykonania.

| Metoda | Średni Recall@10 | Zapytania niepełne | Mediana czasu lokalnego | p95 | Maksimum |
|---|---:|---:|---:|---:|---:|
| Pełny ranking z odczytem PostgreSQL | 1,000 | 0 | 1,248 s | 1,280 s | 1,322 s |
| LSH — selekcja w RAM | 0,465 | 15 | 0,0626 s | 0,0664 s | 0,0677 s |
| PCA — selekcja w RAM | 0,735 | 10 | 0,0619 s | 0,0644 s | 0,0656 s |
| Fourier-PCA — selekcja w RAM | 1,000 | 0 | 0,0621 s | 0,0677 s | 0,0724 s |

Ograniczone pasma LSH zwróciły co najmniej 25 i medianowo 400 dopuszczonych kandydatów. Dane opisują tę próbę i odzyskanie dokładnego rankingu, nie trafność ekspercką. Czas oznacza sumę zmierzonych etapów: wspólny odczyt i ekstrakcja zapytania oraz filtr, selekcja, pobranie wektorów z PostgreSQL i dokładny ranking; pomiar referencyjny wykonano jako pierwszy, a metody w stałej kolejności. Nie obejmuje otwarcia połączenia, budowy i ładowania indeksu, oryginalnego pliku wejściowego ani UI. LSH nie korzysta tu z faktycznej kwerendy indeksowej PostgreSQL, a PCA i Fourier mają indeksy w pamięci, więc wynik nie jest kompletną latencją wdrożenia. p95 z 20 zapytań jest opisowy, bez interpretacji SLA. Szczyt roboczej pamięci Windows wyniósł 400 371 712 bajtów. Wyniki i sumy wejść: prywatny `experiments/runs/online-compare-20q-20261209/`; pilotaż dwóch zapytań zapisano osobno. Modelów nie trenowano.

## 2026-12-09 — pilot odczytu PostgreSQL dla 100 000 kształtów

Zgodnie z protokołem `13fc14b` przeprowadzono pilot jednego, a następnie 20 zapytań walidacyjnych z tej samej zamrożonej listy co poprzednio. Wspólny korpus to zweryfikowane 100 000 kształtów; zapytania nie są rekordami testowymi, lecz korpus może zawierać kształty części testowej. Pełny ranking odczytywał bieżące zapisane wektory PostgreSQL; LSH, PCA-16 i Fourier-PCA-32 wybierały do 400 kandydatów w RAM, po czym pobierały ich wektory z tej samej bazy i stosowały ten sam dokładny ranking. Wszystkie pobrane wektory i skróty sprawdzono względem zamrożonego eksportu. Nie pobierano oryginalnych fotometrii wszystkich kandydatów ani nie wykonywano treningu.

| Metoda | Średni Recall@10 | Niepełne zapytania | Mediana czasu | p95 | Maksimum |
|---|---:|---:|---:|---:|---:|
| Pełny ranking z odczytem PostgreSQL | 1,000 | 0 | 14,396 s | 14,806 s | 15,001 s |
| LSH — selekcja w RAM | 0,350 | 18 | 0,177 s | 0,189 s | 0,203 s |
| PCA — selekcja w RAM | 0,620 | 12 | 0,169 s | 0,181 s | 0,183 s |
| Fourier-PCA — selekcja w RAM | 1,000 | 0 | 0,168 s | 0,187 s | 0,188 s |

LSH zwróciło minimum 318 i medianowo 400 kandydatów; dla pozostałych metod zawsze 400. To nie jest pełna latencja wdrożenia: suma etapów obejmuje współdzielony odczyt i ekstrakcję zapytania, filtrowanie, selekcję, pobranie wektorów i ranking; nie obejmuje otwarcia połączenia, odczytu oryginalnego pliku zapytania, UI ani tworzenia indeksu. Referencję wykonano przed innymi metodami, a metody w stałej kolejności, co może wpływać na cache. Selekcja LSH/PCA/Fourier odbywa się w pamięci, więc nie należy mylić tego wariantu LSH z kwerendą PostgreSQL opisaną niżej. p95 z 20 obserwacji jest opisowy. Tworzenie tymczasowego PCA i pasm LSH oraz wczytanie dużego eksportu trwało 1,95 s; szczyt roboczej pamięci Windows wyniósł 1 329 868 800 bajtów. Wcześniejszy trening Fourier-PCA-32 w istniejącym eksperymencie trwał 0,336 s, a budowa indeksu 100 000 1,239 s; to historyczne, osobne przebiegi i nie są składnikami obecnego czasu. Zapisany plik modelu ma 1 430 815 bajtów, a indeksu 12 211 891 bajtów.

Następnie na tych samych 20 zapytaniach wykonano osobną rzeczywistą kwerendę LSH w PostgreSQL, ograniczoną do tej samej dopuszczonej setki tysięcy przed `LIMIT 400`. Wszystkie kolejności identyfikatorów zgadzały się z selekcją LSH w RAM. Mediana / p95 / maksimum samego SQL z przesłaniem listy dopuszczonych ID: 0,876 / 0,915 / 0,917 s; zwracano 318–400 ID. Wynik SQL nie obejmuje ekstrakcji zapytania, wyliczenia wykluczeń, pobrania wektorów ani ponownego rankingu. Nie należy dodawać go do czasów innych przebiegów jako bezpośrednio zmierzonej pełnej latencji. Kwerenda obejmuje korpus badawczy, nie pełen katalog PostgreSQL.

Prywatne raporty: `experiments/runs/online-compare-100k-20q-20261209/` oraz `experiments/runs/lsh-sql-100k-20q-20261209/`. Szczegółowe czasy są w CSV, konfiguracja i sumy wejść w JSON. Wyniki 20 zapytań nie dowodzą skuteczności całej populacji ani zgodności z ocenami ekspertów; wcześniejsze `991396` nie odzyskało pełnego top-10 przy puli 400. Pełny benchmark nadal wymaga m.in. porównania produkcyjnych przepływów, wariantów zimnego cache, kosztu połączeń, pierwotnych plików wejściowych i aktualnych pomiarów budowy/ładowania wszystkich indeksów.

### Porównanie kosztu puli 400 i 2000 przy odczycie PostgreSQL

Po zapisaniu protokołu `d0790da` powtórzono poprzedni pomiar na tych samych 20 zapytaniach i tym samym korpusie 100 000, zmieniając maksymalną pulę do 2000. Metody i pomiary jak wyżej; pliki `experiments/runs/online-compare-100k-20q-pool2000-20261209/`. Dla Fourier-PCA średni Recall@10 był 1,000 w obu przebiegach. Pula 400: mediana / p95 / maksimum lokalnego czasu 0,168 / 0,187 / 0,188 s; pula 2000: 0,390 / 0,428 / 0,496 s. Mediana pobrania wektorów kandydatów wyniosła odpowiednio 0,056 i 0,272 s, a mediana dokładnego rankingu puli 0,003 i 0,015 s. To dwa kolejne przebiegi i mogą różnić się stanem cache i obciążeniem; żadna z sum nie obejmuje połączenia, odczytu pliku wejściowego ani UI.

Dla porządku, w przebiegu puli 2000 średni recall LSH wyniósł 0,490 (14 niepełnych zapytań), a PCA-16 0,685 (10 niepełnych); LSH mogło zwrócić mniej niż 2000, minimum 318 kandydatów. Mediana pełnego rankingu z pobraniem wektorów wyniosła 14,315 s; szczyt roboczej pamięci 1 334 640 640 bajtów. W tych 20 zapytaniach większa pula Fourier-PCA nie poprawiła recall, ale osobna diagnostyka `991396` wykazała 0,7 przy 400 i 1,0 przy 2000. Porównanie pozostaje walidacyjne, a 100% na tej próbce nie gwarantuje wyniku w katalogu. Nie wybierano ani nie dostrajano wariantu na wynikach testowych.

### Odczyt pełnych fotometrii i klasyczny ranking — 20 zapytań

Po zapisaniu protokołu `ceeec20` i rozszerzenia `fc3e6c9` zmierzono na tych samych 20 zapytaniach walidacyjnych oraz korpusie 100 000 rzeczywistych kształtów przepływ katalogowy: odczyt zapisanej fotometrii zapytania z PostgreSQL, ekstrakcję cechy, filtrowanie, transformację i selekcję Fourier-PCA z indeksu w RAM, pobranie pełnych fotometrii kandydatów i porównanie `analysis.compare` po 36 obrotach. Baza była tylko do odczytu; modele nie były uczone. Pilot 1 zapytania poprzedził pomiar 20. Nie obliczano tutaj recall; skuteczność obu pul w tej próbie opisuje oddzielny pomiar wektorowy powyżej.

| Pula | Mediana całości | p95 | Maksimum | Mediana pobrania fotometrii | Mediana klasycznego rankingu |
|---|---:|---:|---:|---:|---:|
| 400 | 0,519 s | 0,866 s | 1,160 s | 0,074 s | 0,306 s |
| 2000 | 2,079 s | 2,996 s | 3,034 s | 0,430 s | 1,548 s |

Mediana ekstrakcji cechy zapytania wyniosła około 0,0005 s, a filtrowania około 0,09 s dla obu pul. Szczyt roboczej pamięci Windows wyniósł 1 159 270 400 bajtów. W każdym zapytaniu wykonywano najpierw pulę 400, potem 2000, na współdzielonym połączeniu i w jednej transakcji `REPEATABLE READ READ ONLY`; stan cache oraz obciążenie wpływają na porównanie. Czas całkowity nie obejmuje otwarcia połączenia, ładowania indeksu, źródłowego pliku IES/LDT ani renderowania UI. p95 z 20 przykładów jest opisowy. Dane znajdują się lokalnie w `experiments/runs/photometry-timing-100k-20q-20261209/`; raport JSON zawiera sumy danych i kodu, a CSV czasy per zapytanie. Pełen ranking klasyczny po pobraniu wszystkich *fotometrii* z bazy nie został tu zmierzony; wcześniejszy pomiar referencyjny pobierał zapisane wektory, więc nie należy traktować tych dwóch czasów jako bezpośrednio równoważnych całych przepływów.

### Pełny klasyczny ranking 99 999 fotometrii — pilot jednego zapytania

Zgodnie z protokołem `8d37cd9` dla pierwszego zapytania `110974` odczytano pełne fotometrie 99 999 dopuszczonych kandydatów z PostgreSQL w partiach po 200 i utrzymywano dokładny top-10 według `analysis.compare`. Czas całkowity wyniósł 105,442 s, w tym 25,229 s odczytu fotometrii, 80,060 s porównań, 0,108 s filtrowania, 0,0043 s odczytu zapytania i 0,0012 s ekstrakcji cechy; reszta to narzut. To jeden pomiar lokalny, bez otwarcia połączenia, ładowania korpusu i UI. Szczyt roboczej pamięci Windows wyniósł 1 158 471 680 bajtów. Dane były pobierane w transakcji read-only; skan nie przechowywał wszystkich fotometrii jednocześnie.

Dziesięć pierwszych ID wraz z kolejnością zgadza się z osobno wyznaczonym rankingiem zapisanych wektorów dla tego samego zapytania i korpusu; nie dowodzi to identyczności dla wszystkich zapytań lub przypadków remisów. Pilot opisuje jedno zapytanie i nie pozwala obliczyć mediany ani p95 pełnej metody. Liniowa ekstrapolacja 20 zapytań daje około 35 minut, bez gwarancji rzeczywistego czasu i z istotnym obciążeniem bazy. Prywatne dane: `experiments/runs/full-photometry-100k-pilot-20261209/`; niezależne sprawdzenie rankingu: `experiments/runs/full-photometry-reference-check-20261209/`. Testy po zmianach: 305 passed w 14,60 s.

## Pełny benchmark klasyczny — 20 zapytań walidacyjnych

Po zgodzie użytkownika wykonano protokół zapisany przed pomiarem w `6673244`: 20 pierwszych zapytań tej samej zamrożonej listy, ta sama polityka wykluczeń i indeks 100 000 co w pomiarze Fourier-PCA. Dla każdego zapytania pobierano pełną fotometrię wszystkich 99 999 lub 100 000 dopuszczonych kandydatów z PostgreSQL, partiami po 200, i liczono ranking `analysis.compare`. Baza pozostawała w jednej transakcji `REPEATABLE READ READ ONLY`. Wyniki każdego zapytania zapisywano w `checkpoint.jsonl`; potwierdzono sumy kontrolne, kompletność 20 wierszy i kolejność ID względem listy zapytań.

| Przepływ katalogowy | Średni czas | Mediana | p95 | Maksimum |
|---|---:|---:|---:|---:|
| Pełny klasyczny ranking fotometrii | 102,010 s | 98,322 s | 119,108 s | 121,066 s |
| Fourier-PCA, pula 400 | 0,600 s | 0,519 s | 0,866 s | 1,160 s |
| Fourier-PCA, pula 2000 | 2,181 s | 2,079 s | 2,996 s | 3,034 s |

Klasyczny ranking: mediana pobrania fotometrii 23,148 s, mediana samych porównań 74,937 s, mediana filtrowania 0,088 s. Szczyt roboczej pamięci procesu Windows wyniósł 1 158 189 056 bajtów. We wszystkich 20 przypadkach lista 10 pierwszych ID oraz ich kolejność były identyczne z niezależnie obliczonym rankingiem zapisanych wektorów (`full-photometry-reference-check-20q-20261209`); nie gwarantuje to identyczności dla innych zapytań i remisów. Wcześniejszy pomiar wektorowy na tych samych 20 zapytaniach dał Fourier-PCA z pulą 400 i 2000 średni Recall@10 równy 1,000, ale nie jest niezależnym testem końcowym. Znany przypadek `991396` nie odzyskał pełnego top-10 przy puli 400.

Czasy Fourier-PCA pochodzą z osobnego wcześniejszego przebiegu: pobierano pełne fotometrie tylko wybranych kandydatów, a selekcję wykonywano na gotowym indeksie w RAM. Zmiany cache, obciążenia i kolejności uruchomień mogą wpływać na różnice; nie jest to losowane, naprzemienne porównanie. Żaden pomiar nie obejmuje otwarcia połączenia, ładowania indeksu, źródłowego uploadu ani renderowania UI. p95 z 20 obserwacji jest opisowy, bez interpretacji SLA. Pomiar ogranicza się do lokalnego katalogu; pełny koszt budowy, zimny cache i produkcyjny przepływ nie zostały zmierzone w tych samych warunkach.

Środowisko: Windows 11 `10.0.26300`, procesor zgłaszany jako Intel64 Family 6 Model 198 Stepping 2, 20 logicznych CPU, Python 3.12.16, NumPy 2.5.5, `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`. Suma listy zapytań: `9366d01bd24ffcd4360bae275e82b1e50338837c23817790ef3bb6b875bbadb6`; eksport 100 000: `8c8065b65032975605b7e120e73ddfeecbaba45c3cca9451318c3a1da38c4369`; indeks: `9b0aeae494baa8c43dec1ba599a7ef97f8473430f4199705d0470d69127b9939`; kod pomiaru: `a352f11ae3ebb5abfd3c45821ceaf5530ccaa44d8bf9bd54ecec6ccf13f6626d`; CSV per zapytanie: `930f6cd57dcac454af8032d1013a0411b662841a1e11de991c88cd41d296e79d`. Odtwarzalne prywatne artefakty w `experiments/runs/full-photometry-100k-20q-20261209/`: manifest, checkpoint, raport JSON, szczegóły i podsumowanie CSV, weryfikacja rankingów JSON i wykres SVG. Pełne testy regresyjne po pomiarze: 305 passed w 12,76 s.

## 2026-12-09 — zamrożony kandydat Fourier-PCA-32, pula 2000: nowa grupa zapytań

Przed pomiarem w `146d981` wybrano wyłącznie Fourier-PCA-32 z pulą 2000 i dokładnym rankingiem, uzasadniając wybór wcześniejszymi wynikami walidacyjnymi i kosztem. Próg i model nie były dostrajane według poniższego wyniku. Protokół, listę zapytań i kod pomiaru zamrożono przed oceną w `66e9d1c`; SHA-256 manifestu listy `44bfccd0e48583f6bc36963c1e7f423c4671a6198b993dac541768985be266f7`. Historycznych 100 zapytań testowych nie wykorzystano do strojenia.

Nowa lista obejmuje 100 zapytań spośród nieindeksowanych pozycji eksportu 124 023 kształtów. W grafie obejmującym cały ten eksport, pierwotny eksport 11 211 oraz dwie migawki prób eksperckich sprawdzono przechodnie relacje ID, SHA-256, skrótu cechy, znanego produktu i odległości po obrocie do `1e-4`; wykluczono też składowe przejrzane w pilocie. Wybrano 100 odseparowanych składowych po sprawdzeniu 506 kandydatów; grup nierozstrzygniętych nie dopuszczano. Przed zamrożeniem audyt read-only potwierdził 100/100 zgodności ID, skrótów, zapisanych i ponownie obliczonych wektorów, wersji, porównywanych metadanych i jakości. Nie sprawdzono bajtów oryginałów tych 100 zapytań. Wszystkie miały pełny porównywany klucz produktu.

Jednorazowy sprawdzian ustalonego wariantu względem pełnego rankingu klasycznego 100 000 kształtów: średni, minimalny i maksymalny Recall@10 puli i po ponownym rankingu **1,000**; 100/100 zapytań odzyskało pełne top-10. Suma listy i obu plików szczegółowych została zweryfikowana; przebieg trwał 78,36 s, szczyt roboczej pamięci Windows 1 157 976 064 bajty. Mediana / p95 / maksimum samej selekcji w RAM: 0,0162 / 0,0190 / 0,0300 s; ponownego rankingu: 0,0143 / 0,0187 / 0,0226 s. Nie są to czasy end-to-end ani wyniki eksperckie.

To nowa próba grupowo odseparowana **w zakresie dostępnych danych i przyjętego progu**, pochodząca z tej samej populacji i wybrana z obciążeniem wynikającym z wykluczenia rodzin oraz dostępności metadanych. Brakujące aliasy mogą ukrywać relacje; kształty podobne bardziej niż `1e-4` pozostają dopuszczone, a wybór nie jest losowaniem niezależnym od źródła. Wynik nie dowodzi skuteczności całego katalogu ani zgodności z ocenami ekspertów. W razie zmiany puli/metody nie używać tej samej próby do ponownego strojenia. Manifest, audyt, CSV per zapytanie, JSON, checkpoint i SVG pozostają lokalne w `experiments/runs/`; SHA-256 manifestu i plików wynikowych zapisano w raporcie. Dalsza ocena wymaga nowej próby do rzeczywistej oceny ekspertów.

## 2026-12-09 — przygotowanie zaślepionej próby eksperckiej v1

Po zakończeniu zamrożonego sprawdzianu przygotowano osobne 50 zapytań z tej samej populacji. Kontrola `1e-4` z przechodnimi powiązaniami ID, skrótu, znanego produktu i kształtu po obrocie wykluczała indeks, pierwotny eksport, wcześniejsze próbki ocen oraz grupy wszystkich kandydatów sprawdzanych w pilocie i przygotowaniu 100 zapytań sprawdzianu. Z 205 sprawdzonych rekordów 155 było powiązanych z referencjami, a 50 należało do odseparowanych składowych według przyjętej definicji. Weryfikacja read-only potwierdziła zgodność wszystkich 50 zapytań z bieżącą bazą i eksportem.

Zgodnie z protokołem `fb2c2f0` wygenerowano 500 nieocenionych, różnych par: po 10 na każde zapytanie, w deterministycznie przemieszanej kolejności. Sześć na zapytanie pochodziło ze wspólnej puli klasycznej, Fourier-PCA i LSH, a cztery były kontrolami z określonych części pełnego rankingu. Wykluczono powtórzenie grupy w obrębie zapytania, składowe wcześniejszych prób, brak znanego klucza produktu oraz grupy nierozstrzygnięte po 500 węzłach. Znane źródła i odległości zapisano osobno; widoczny CSV par nie zawiera metody, rankingu ani oceny.

W zapisie pierwszego źródła 198 par pochodziło z kolejki klasycznej i 102 z kolejki LSH; Fourier-PCA nie wniósł wtedy dodatkowej grupy przed nimi. Nie oznacza to braku udziału Fourier-PCA: osobny audyt wykazał, że 300 par należy do jego puli 2000, a 224 z nich do top-10 zarówno Fourier-PCA, jak i rankingu klasycznego. Ta zbieżność oraz priorytet przeplatania ograniczają możliwość badania przypadków specyficznych wyłącznie dla Fourier-PCA w obecnej próbie; nie wolno traktować jej jako bezstronnego obrazu całego katalogu. Z 500 par wykorzystano 491 różnych kandydatów — niektórzy występują przy więcej niż jednym zapytaniu.

Przed oceną w jednej transakcji read-only sprawdzono 541 różnych rekordów par: zgodne ID i skróty z zamrożonych plików, 541/541 zgodnych ponownie obliczonych wektorów oraz zgodne znane klucze produktów. Utworzono `snapshot.json`; ekran sprawdza aktualny stan każdej pary i jej klucze przed wyświetleniem. Plik zapytań SHA-256 `c9c6e18b29598e2452401feed4ceaf24de2d8fe7c66ad86dc800d915e462642f`, par `6fe390202d1aa537cf3e5ed6b0e70d5a5ab24d592d67c983cef4acc935e030ed`, migawki `534240f65d571fb1665f6bd8e9d7b10a476be615537f4ca581c2556c926524c6`. Prywatne artefakty znajdują się w `benchmark/ml_expert_v1/` katalogu integracyjnego. Dobór trwał 415,14 s, szczyt roboczej pamięci 2 277 224 448 bajtów.

W ekranie każdy oceniający używa innego kodu; każdy zapis tworzy nową niezmienną wersję jego pliku CSV. Interfejs nie pokazuje metod, odległości, producentów ani ocen innych kodów, ale lokalne pliki nie są systemem kontroli dostępu. Skala 0–3 i uwagi są zachowane. Test Streamlit otworzył parę i wykresy bez błędów oraz bez zapisania oceny. W chwili przygotowania próby ocen wynosi zero; nie wygenerowano żadnych etykiet. Wyniki będą mogły opisywać wyłącznie ocenioną pulę i będą ograniczone nieznanymi aliasami, tym samym źródłem danych i metodą doboru. Do metryk potrzebne są rzeczywiste oceny, a do zgodności między oceniającymi — niezależne oceny tych samych par przez więcej niż jedną osobę.\n\n## 12 grudnia 2026 — ograniczone porównanie autoenkodera 32D

### Audyt anomalii

Kontrola kodu i artefaktów `benchmark/anomaly-20261212` potwierdza, że oryginały i ich perturbacje pozostały w podziale tego samego `file_id`. Przydział 12 typów i poziomów był zrównoważony, z osobnym przemieszaniem dla tune/test. PCA dopasowano na normalnych rekordach treningowych, progi wyłącznie na tune. Nie znaleziono przecieku etykiet ani dopasowania preprocessingu do testu.

Jest jednak ograniczenie podziału: korzenie losowano po ID, bez grupowania podobnych oryginalnych rozsyłów. Audyt wszystkich 12 000 oryginałów istniejącą regułą grupowania (FFT-magnituda/obrót C, promień `1e-4`, bez metadanych produktu) znalazł 5 957 grup; 627 współdzieliło train/tune, 630 train/test, 399 tune/test. W 2 732/4 163/4 117 wierszach train/tune/test grupa miała reprezentantów w innym podzbiorze. Warianty syntetyczne nie przeciekają między podziałami, ale rodziny podobnych oryginałów mogą. Ponadto test miał sztuczną prevalencję 50%, równy udział znanych perturbacji i ponowną normalizację po zaburzeniu. Wyniki opisują kontrolowane perturbacje, a nie trafność na nowych rodzinach, błędach producentów ani częstość błędów w katalogu. Badania anomalii nie zmieniano ani nie powtarzano.

### Protokół

Użyto istniejącego eksportu 11 211 kształtów `export-strata-32x500-20261206` i jego grupowego podziału po podobieństwie z uwzględnieniem obrotu C i znanych wariantów produktu (`split-strata-rotation-20261206`): 6 768 train, 2 072 validation, 2 259 zamrożonego testu i 112 wykluczonych. Loader zweryfikował manifesty i zgodność modelu Fourier-PCA z podziałem. Testu nie użyto do strojenia ani oceny. Istniejący deduplikowany eksport 441 413 kształtów wykorzystano do pomiaru transformacji pełnego katalogu; eksportu ani indeksu nie budowano ponownie.

Wejście AE to 361 modułów magnitudy RFFT po osi 36 płaszczyzn C istniejącej ważonej cechy 684D. Magnituda zachowuje rozkład składowych gamma i jest niezmiennicza na cykliczny obrót C. Architektura `361 → 128 → 32 → 128 → 361`, ReLU w warstwach ukrytych, liniowa rekonstrukcja, MSE, Adam, learning rate `0,001`, batch 256, L2 `1e-4`, seed `20261218`, jeden wątek. Standaryzator dopasowano wyłącznie na treningu. Wczesne zatrzymanie monitorowało grupowy holdout z outer train (650 kształtów), patience 10, limit 100 epok; najlepszy checkpoint w epoce 97. Trening osiągnął limit epok przed wyczerpaniem patience. Model końcowy wytrenowano od nowa na całym outer train przez 97 epok. Łączny fit: 61,34 s.

PCA-32 dopasowano na outer train w przestrzeni 684D. Fourier-PCA-32 to istniejący model 32D z tego samego train; nie zmieniano jego artefaktu. Retrieval porównano na tych samych 50 deterministycznych zapytaniach validation, względem outer train (6 768 kształtów), pula 2 000, z wykluczeniem własnego ID i dostępnego klucza produktu. Referencją było top-10 ważonego RMSE w orientacji kanonicznej, bez rankingu po 36 obrotach. 500 ocen eksperckich użyto wyłącznie opisowo: średnia korelacja Spearmana w 50 zestawach po 10 ocenionych par i AUC dla reguły `ocena ≥ 2`. Oceny nie brały udziału w treningu ani wyborze epoki.

### Wyniki

| Metoda | Fit (s) | RMSE walidacji | Recall@10, pula 2000 | Spearman ocen | AUC ocen ≥2 (500 par) | Inferencja 50 zapytań | Transformacja 441 413 kształtów |
|---|---:|---:|---:|---:|---:|---:|---:|
| PCA-32, ważone 684D | 0,326 | 0,001323 (684D) | 1,000 | 0,697 | 0,918 | 0,00122 s | 6,73 s |
| Fourier-PCA-32, magnituda 361D | 0,304* | 0,000671 (361D) | 1,000 | 0,784 | 0,951 | 0,00079 s | 13,97 s |
| Autoencoder-32, magnituda 361D | 61,336 | 0,522532 (wejście standaryzowane) | 0,940 | 0,718 | 0,915 | 0,00126 s | 16,88 s |

`*` Czas Fourier-PCA zmierzono przez jednorazowe odtworzenie tego samego `PCA(32)` na outer train, aby uzupełnić brak w istniejącym raporcie; modelu nie zmieniano ani nie zapisywano. Czasy fit PCA pomijają ekstrakcję cech; fit AE obejmuje standaryzację, trening early-stop i refit na całym train. Są to pojedyncze lokalne pomiary.

RMSE z różnych przestrzeni wejściowych nie jest bezpośrednio porównywalny. Pula 2 000 to blisko 30% korpusu train i nasyca recall PCA/Fourier w tej małej próbie. Maksymalny dryf latentny po 36 obrotach, dla 10 zapytań: PCA 0,290, Fourier-PCA `2,1e-7`, AE `8,4e-5`. Resztkowy dryf AE wynika z precyzji numerycznej.

AE nie wniósł mierzalnej wartości względem Fourier-PCA-32: ma niższy Recall@10 (0,94 vs 1,00), słabszą zgodność z ocenami (Spearman 0,718 vs 0,784; AUC 0,915 vs 0,951), około 200× dłuższy fit i najdłuższą transformację pełnego eksportu. Nie integruje się go z aplikacją.

Ograniczenia: jeden katalog i podział, 50 zapytań, kanoniczny RMSE zamiast produkcyjnego rankingu po obrotach, pula duża względem train, 500 ocenionych par pochodzi z wcześniejszego doboru kandydatów metod i jedna osoba je oceniła. Wynik nie dowodzi zamienności opraw ani jakości detekcji na nieoznaczonych błędach. Nie oceniano zamrożonego testu.

Środowisko: Python 3.12.16, NumPy 2.5.5, scikit-learn 1.9.1, Windows 11. Sumy i konfigurację zapisano w `benchmark/autoencoder-study-20261212/report.json`. Prywatne artefakty ignorowane przez Git: model i checkpoint AE, PCA-32, embeddingi pełnego katalogu, krzywa uczenia CSV/SVG, wyniki per-query, obrót i metryki ocen.

## 12 grudnia 2026 — korekta anomalii, ARI i ocen eksperckich

### Anomalie: potwierdzenie błędu i protokół korekty

W starym generatorze `corrupt()` skala `sqrt(sin(gamma))` była większa od `sqrt(_angular_weights())` o czynnik `sqrt(36 * sum(sin(gamma))) = 20,7429`. Czyste obserwacje zachowywały poprawne wagi, a syntetyczne były około 20,743× większe. Wagi są teraz pobierane bezpośrednio z `analysis._angular_weights()`. Wartość gamma=0 ma wagę zero i jest nieodwracalnie utracona w 684D; rekonstrukcja ustawia ją na zero, a zarówno czyste, jak zaburzone wektory przechodzą przez ten sam odzysk widocznej intensywności, normalizację maksimum i ponowne ważenie. Perturbacja kątowa przesuwa próbki gamma (`axis=1`) w wybranych sąsiednich płaszczyznach C; wcześniej `axis=0` przesuwało C, przeciwnie do opisu.

Protokół zamrożono przed scoringiem testu: 12 000 oryginalnych wektorów z istniejącej próby; grupy kształtów po rotacji C według `shape_groups`, promień `1e-4`; grupowy split 60/20/20 seed `20261215`; 5 957 grup, bez przecięć między 3 574/1 191/1 192 grupami train/tune/test. Liczby korzeni: 7 104/2 351/2 545. Dla tune i test przydzielono po jednej z 12 kombinacji perturbacji i poziomu, z niezależnym przemieszaniem seedami 20261226/20261227. Każdy podział zawiera tyle oryginałów, co wariantów. PCA dopasowano na normalnym train, progi wyłącznie na tune; sześć metod/reprezentacji określono przed testem. Protokół powtórzono po dodaniu kontroli sum przygotowanych plików; jego SHA-256: `e246fba66b9978a8160b987c242f1b35a54803f31bfe96af205fe596fe57106d`. Test i pliki wariantów są weryfikowane względem tych sum przed fitowaniem.

| Reprezentacja | Detektor | ROC-AUC | AP | Precision | Recall | F1 | Fit (s) | Score testu (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Ważone 684D | Isolation Forest | 0,669 | 0,609 | 0,588 | 0,870 | 0,702 | 0,402 | 0,148 |
| Ważone 684D | LOF novelty | 0,713 | 0,649 | 0,655 | 0,757 | 0,702 | 0,523 | 0,278 |
| PCA-32 | Isolation Forest | 0,661 | 0,638 | 0,552 | 0,911 | 0,688 | 0,361 | 0,080 |
| PCA-32 | LOF novelty | 0,675 | 0,616 | 0,564 | 0,876 | 0,686 | 0,108 | 0,069 |
| Fourier-PCA-32 | Isolation Forest | **0,718** | **0,651** | 0,606 | **0,945** | **0,739** | 0,306 | 0,085 |
| Fourier-PCA-32 | LOF novelty | 0,632 | 0,567 | 0,570 | 0,886 | 0,694 | 0,092 | 0,063 |

Metodę wybrano na podstawie wyłącznie tune: Isolation Forest Fourier-PCA-32 miał najwyższe tune F1 `0,740` (próg `0,3561`), a następnie na zamrożonym teście uzyskał F1 `0,739`. Zostaje warunkowym wyborem do dalszego eksperymentu na kontrolowanych perturbacjach; nie jest zatwierdzonym detektorem błędów. Test AP/ROC-AUC nie zależą od progu. Każdy z czterech typów i trzech poziomów był reprezentowany; szczegóły per typ/poziom, progi, wersje i czasy są w prywatnym `benchmark/anomaly-corrected-20261212/corrected-run/results.json`.

Stare raporty pod `benchmark/anomaly-20261212/` pozostają bez zmian, lokalnie i ignorowane przez Git, ale powyżej oznaczono je jako metodologicznie unieważnione. Współdzielenie podobnych rodzin przez pierwotny root-ID split również wykryto: obecny eksperyment używa już grup po podobieństwie z uwzględnieniem obrotu. Ograniczenia: gamma=0 nie do odtworzenia; próba 12k; prevalencja testowa 50%; syntetyczne klasy i poziomy; wynik nie mówi o częstości ani poprawności realnych opraw. Końcowy odtworzony przebieg i jego agregat zapisano lokalnie w `benchmark/anomaly-corrected-final-20261212/`; skróty sum oraz zagregowane metryki bez danych wejściowych są śledzone w [`ml_audit_results_20261212.json`](ml_audit_results_20261212.json).

### Grupowanie: audyt ARI i odtworzenie

Plik `comparison.csv` wykazywał identyczne średnie ARI „inne ziarno” dla KMeans i MiniBatchKMeans. Raw `kmeans_results.json` zawiera tablice powtórzeń, które po odtworzeniu seedami `20261213–20261215` dokładnie odpowiadają MiniBatchKMeans, nie KMeans. Wartość MiniBatch została skopiowana do wiersza KMeans. Wykonano tylko brakujący audyt stabilności; nie powtarzano silhouette, cluster assignments ani pełnego fitu katalogowego.

| Reprezentacja | KMeans: inne ziarno | KMeans: podpróba 80% | MiniBatch: inne ziarno | MiniBatch: podpróba 80% |
|---|---:|---:|---:|---:|
| Ważone 684D | 0,811 | 0,794 | 0,674 | 0,628 |
| PCA-32 | 0,929 | 0,855 | 0,683 | 0,695 |
| Fourier-PCA-32 | 0,943 | 0,920 | 0,837 | 0,662 |

Powtórzenia seedowe porównano z etykietami bazowymi `20261212`; podpróby to niezależne, bez zwracania wybrane 80% obserwacji, a ARI liczy się tylko na wspólnych ID. Zachowano oryginalne dopasowania, rozmiary klastrów i pełny eksport. MiniBatchKMeans Fourier-PCA-32 pozostaje warunkowym wyborem dla istniejącego podziału katalogu ze względu na fit `0,17 s`, pełny istniejący fit i niezmienność przy niezależnym obrocie; nie przypisuje mu się już przewagi stabilności. Reprodukcja audytu: `python -m photolab.ml_clustering_study --source benchmark/clustering-20261212/representations.npz --raw-dir benchmark/clustering-20261212 --output benchmark/clustering-20261212/ari-audit.json`.

### Autoencoder: zatwierdzona migawka i pule

`v000500.csv` i zatwierdzone `v000501.csv` są bajtowo identyczne (SHA-256 obu: `89d490f42cd98938946d15ab6ffc653c81f1da3096e57aa80707ea55d88fb698`). Obejmują dokładnie te same 500 unikalnych par, wszystkie ocenione; zapisane embeddingi mają pokrycie 500/500 dla PCA-32, Fourier-PCA-32 i autoencodera. Przeliczenie metryk nie było potrzebne. Audyt puli w zamrożonym zestawie par potwierdza: classic top-10 224, Fourier top-10 224, Fourier pool-2000 300, LSH top-10 172, LSH pool-2000 208. W porównaniu retrieval AE z 50 zapytaniami każdy z trzech modeli zwrócił faktycznie 2 000 kandydatów na każde zapytanie (min/mediana/max `2000/2000/2000`). Nie zmieniono wyników ani nie trenowano ponownie AE. Read-only weryfikacja: `python -m photolab.ml_autoencoder_audit --expert-dir benchmark/ml_expert_v1 --study-dir benchmark/autoencoder-study-20261212 --output benchmark/autoencoder-study-20261212/audit.json`.

## 12 grudnia 2026 — zamknięcie badań i kandydat aplikacji

Końcowe tabele/wykresy wyprowadzono z zatwierdzonych agregatów bez fitowania modeli, dostępu do bazy ani ponawiania eksperymentów. Jedno źródło syntezy wyników i mapę materiałów na rozdziały 5–8 zawiera [ML_FINAL_RESULTS.md](ML_FINAL_RESULTS.md); manifest SHA-256, konfiguracje, wersje i polecenia odtworzenia: [ml_final_artifact_manifest.json](ml_final_artifact_manifest.json). Dziennik pozostaje rejestrem metod i korekt, nie skrótem końcowych wniosków.

Zakończono weryfikację ośmiu rzeczywistych reprezentantów w bazie read-only: wszystkie bieżące cechy pasują do digestów eksportu i model przypisał każdy do zapisanego ID klastra. Wspólny mianownik wykresów obejmuje cztery przekroje C każdego rozsyłu. Widok tabeli ML pokazuje ID modelu, nie numer z kolejności listy. Historyczny PCA przeniesiono do zwijanego archiwum. Peak RSS pełnego scoringu jest szczytowym Windows Peak Working Set; zmierzona wartość 211 808 256 B pochodzi z istniejącego scoringu i nie wymagała jego powtórzenia.

Przygotowano [kandydata zamrożenia](APP_FREEZE_CANDIDATE.md), pełny lokalny backup artefaktów (bez PostgreSQL i surowych ocen) oraz finalne CSV i figury PNG/SVG. Backup obejmuje też zamrożony Fourier-PCA-32 `pca-32.npz` z konfiguracją `run.json`; sprawdzono 635 sum SHA-256, w tym hash modelu zgodny z manifestem indeksu. Powtórzenie niezmienionych eksperymentów nie jest elementem kolejnych etapów; plan po zamknięciu i terminy opisuje końcowa sekcja [ML_ROADMAP.md](ML_ROADMAP.md).
