# Protokół pierwszego eksperymentu ML

## Korekta protokołu porównania ocen — 8 grudnia 2026

Audyt migawek wykrył trzy pary bliskich rozsyłów między pilotem a holdout, obejmujące rekordy holdout `892215` i `1241937`. W analizie wrażliwości wyłącza się całe pule zapytań `646876` i `900731`; pozostaje 14 zapytań i 112 ocenionych par. Oryginalnych plików par i ocen nie zmienia się. Jest to ponowna analiza wcześniej oglądanej próby, nie nowy niezależny test. Powiększenie liczby ocenianych par wymaga nowych rzeczywistych ocen człowieka.

Obie migawki i bieżący stan bazy są sprawdzane w tej samej transakcji tylko do odczytu. Z 1600 potencjalnych treningowych wektorów wyklucza się grupy połączone ze wszystkimi rozsyłami pilota i holdout przy odległości `1e-4` po obrocie; wykluczenia dokładnych skrótów obu prób obowiązują wcześniej. To nie gwarantuje wykluczenia nieznanych wariantów produktów. Powiązanie produktów zależy od dostępnych metadanych.

RMSE i cosinus z `_scores` wybierają najlepsze z 36 cyklicznych obrotów C; wariant `pca16_rotation` stosuje tę samą liczbę obrotów zapytania i wybiera najmniejszą odległość w przestrzeni PCA. Fourier-PCA korzysta z modułów FFT niezmienniczych względem tych przesunięć; LSH używa kanonicznego ustawienia i nie wykonuje 36 prób, więc jego selekcja może zachowywać się inaczej przy niestabilnym ustawieniu kanonicznym. Końcowy dokładny ranking kandydatów LSH uwzględnia obrót. Miara `_scores` jest normą ważonej różnicy siatek, określaną we wcześniejszych raportach jako ważony RMSE. Testy syntetyczne sprawdzają przypadek dokładnego obrotu; nie dowodzą równoważności wszystkich metod dla rzeczywistych danych.

Status: plan eksperymentu, bez wyników empirycznych.

## Cel

Sprawdzić, czy reprezentacja uczona na rzeczywistych rozsyłach poprawia wyszukiwanie podobnych kształtów względem istniejącego ważonego RMSE i cosinusa. Grupowanie i wykrywanie anomalii oceniać oddzielnie. Podobieństwo kształtu nie oznacza zamienności opraw.

## Zbiór badawczy

1. Zapisz pochodzenie, warunki wykorzystania, identyfikator pliku SHA-256, producenta, identyfikator produktu, format i wynik kontroli jakości.
2. Do porównań kształtu dopuszczaj tylko pliki z pełnym zakresem wymaganym przez siatkę C 0–350° co 10° i γ 0–90° co 5°, które przechodzą parser i `shape_matrix`. Raportuj liczbę odrzuconych plików według przyczyny. Nie uzupełniaj brakujących pomiarów.
3. Usuń identyczne pliki po SHA-256. Wykryj też powtarzające się rozsyły po wersjonowanym `feature.digest`; zachowaj ich metadane do audytu, ale nie licz kopii jako niezależnych przykładów w ocenie.
4. Oddziel próbę do projektowania i strojenia od zamrożonej próby testowej. Grupuj warianty tego samego produktu i powtarzające się rozsyły po jednej stronie podziału. Raportuj liczbę producentów i produktów w każdym podzbiorze. Jeśli badamy przenoszenie między producentami, zastosuj dodatkowy podział według producenta.

## Reprezentacja i metody

- Punkt odniesienia: istniejący ważony RMSE i cosinus z opcjonalnym obrotem C. Zapisz ustawienie obrotu oraz wersję siatki.
- Pierwsza reprezentacja ML: obecny 684-wymiarowy wektor `weighted_shape_vector`; porównaj z wariantem redukcji PCA i odległością w przestrzeni PCA. Liczbę składowych dobierz wyłącznie na próbie do strojenia. PCA jest metodą nienadzorowaną, a samo jej użycie nie dowodzi poprawy rankingu.
- KMeans i Isolation Forest traktuj jako osobne zadania eksploracyjne. Nie używaj etykiet klastrów jako prawdy odniesienia dla wyszukiwania.
- Obecny indeks LSH jest filtrem kandydatów przed dokładnym rankingiem, a nie modelem oceny podobieństwa. Mierz jego recall względem pełnego rankingu osobno od trafności rankingu.

## Prawda odniesienia i metryki

Przygotuj oceniony przez człowieka zestaw zapytań i kandydatów, z definicją skali podobieństwa kształtu. Zapisz również przypadki sporne i sposób ich rozstrzygnięcia. Dopiero wtedy licz Precision@k, Recall@k lub nDCG@k. Bez ocenionych par raportuj tylko rozkłady odległości, stabilność, czas i przykłady jakościowe, bez deklarowania trafności.

Dla każdego zapytania wyklucz ten sam plik, powtórzenia tego samego rozsyłu oraz warianty tego samego produktu, jeśli nie są przedmiotem pytania badawczego. Porównuj metody na tych samych zapytaniach i zbiorze kandydatów. Raportuj średnią, rozrzut po zapytaniach i przypadki błędów. Czas mierz osobno dla budowy cech, indeksowania i zapytania.

## Odtwarzalność

Zapisz wersję kodu, wersję cech, listę identyfikatorów próby, kryteria filtracji, seed, parametry modeli, wersje bibliotek i konfigurację sprzętu. Próbki `examples/DEMO_*` służą wyłącznie do testów technicznych.

## Warunek rozpoczęcia pomiaru skuteczności

Potwierdzony zbiór rzeczywistych plików, działający eksport identyfikatorów i cech oraz oznaczone zapytania z ocenami ekspertów. Bez tych elementów można uruchomić pilotaż techniczny, ale nie badanie skuteczności.

## Audyt katalogu lokalnego, 6 grudnia 2026

Zapytania tylko do odczytu wykazały 1 551 720 unikalnych plików po SHA-256, 1 491 513 zapisanych fotometrii i 1 486 853 cech bieżącej wersji. Statusy jakości: 1 180 439 `valid`, 306 414 `valid with limitations`, 4 692 `incomplete`, 515 `unsupported`, 59 660 `damaged`. Wszystkie rekordy z cechą mają status dopuszczający porównanie kształtu: 1 314 990 IES oraz 171 863 LDT. W tabeli cech jest 441 413 różnych skrótów znormalizowanego kształtu. Oznacza to wiele powtarzających się reprezentacji i konieczność grupowania ich przy podziale danych. Liczby opisują stan bazy w chwili audytu; nie potwierdzają niezależności produktów ani poprawności etykiet.

Pierwszą, deterministyczną próbkę zapytań eksportuje `python -m photolab.ml_sample --per-format 8 --output benchmark/ml_query_sample.csv`. Skrypt używa tylko odczytu, wybiera jeden plik na skrót kształtu i zapisuje identyfikatory oraz dostępne metadane. Katalog `benchmark/` jest ignorowany przez Git ze względu na dane producentów. Ta próbka służy do ręcznego doboru kandydatów i ocen; samych zapytań nie można użyć do obliczenia Precision@k.

## Pilotaż oceny par

To samo polecenie zapisuje `benchmark/ml_candidate_pairs.csv`: sześć par na zapytanie (dwie bliskie, dwie środkowe i dwie z końca ograniczonej puli LSH). Powtarzające się skróty kształtu i skróty wszystkich zapytań są wykluczone. Kolumna `screening_distance` opisuje odległość używaną do doboru, a nie ocenę ekspercką. Pula LSH jest przybliżona, więc kategoria `pool_edge` nie oznacza odległego sąsiada w całej bazie. Przy ręcznej ocenie warto ukryć `selection_band` i `screening_distance` przed oceniającym.

Proponowana skala pola `human_shape_rating`: 0 — wyraźnie różny kształt, 1 — częściowe podobieństwo, 2 — duże podobieństwo, 3 — praktycznie ten sam kształt rozsyłu. Puste pole oznacza brak oceny, a nie zero. W `review_notes` zapisuj przyczyny wątpliwości, zwłaszcza orientację, asymetrię lub brak metadanych. Przed obliczaniem metryk rankingowych trzeba uzgodnić próg trafności i rozstrzygnąć sporne pary.

## Lokalny ekran oceny

Uruchom w katalogu projektu: `.venv\Scripts\python.exe -m streamlit run review_app.py`. Ekran czyta `benchmark/ml_candidate_pairs.csv` i fotometrie z lokalnej bazy PostgreSQL. Pokazuje dwa wykresy przekrojów C oraz pełne mapy C × γ; obrót kandydata służy wyłącznie oglądaniu. Kategorie doboru i odległość przesiewowa nie są pokazywane oceniającemu. Oceny są zapisywane atomowo do `benchmark/ml_human_ratings.csv`, bez zmiany pliku źródłowego par lub bazy. Ekran wznawia pierwszą nieocenioną parę i pozwala poprawić wcześniejsze wpisy. Zachowaj kopię pliku ocen przed zmianą lub ponownym wygenerowaniem próbki.

## Próba testowa po pilotażu

Po zakończeniu pilotażu przygotowano oddzielną, nieocenioną próbkę: `benchmark/ml_holdout_queries.csv` i `benchmark/ml_holdout_pairs.csv`. Skrypt `python -m photolab.ml_test_sample` wybrał 16 nowych zapytań (8 IES, 8 LDT) oraz po 8 kandydatów na zapytanie. Wykluczył wszystkie skróty kształtu z pilotażu i powtórzenia kształtu w obrębie jednego zapytania. Nie nadpisuje istniejących plików próby.

Na każde zapytanie przypadają 2 kandydaci o najmniejszym ważonym RMSE, 2 o największym cosinusie w deterministycznej puli 1370 rekordów, 2 z puli LSH oraz 2 pseudolosowe kontrole z puli 1370 rekordów. RMSE i cosinus uwzględniają obrót C co 10°; selekcja w puli LSH wykorzystuje dwa pasma indeksu. Dobór nie jest pełnym przeszukaniem 1,5 mln plików. Cztery grupy służą zgromadzeniu zróżnicowanych ocen; ich etykiety są ukryte w ekranie. Po selekcji zweryfikowano: 128 par, 0 wspólnych skrótów z pilotażem, 0 par o identycznym kształcie oraz 0 par o tym samym oznaczeniu produktu.

W ekranie wybierz **Próba testowa**. Oceny zapiszą się osobno do `benchmark/ml_holdout_ratings.csv`. Zamrożone pliki mają SHA-256: zapytania `deea7439e295bc8d482f7cae008ceedde85db6f4ed654e093e90364f7005fc49`, pary `4e41b274e41592655ebda4179c9629117970bbd2dddd8439dedf1ad2bf14ffef`. Ponieważ kandydaci są zebrani przez kilka metod, późniejsza ocena rankingu jest możliwa **w obrębie tych ośmiu ocenionych kandydatów na zapytanie**. Nie utożsamiaj jej z Precision@k ani Recall@k dla całego katalogu; pełna ocena wymaga osobnego protokołu anotacji wyników z całej bazy.

## Zaplanowany przebieg zatłoczenia na walidacji

Ustalone przed pomiarem: 100 zapytań walidacyjnych równomiernie po ID; korpus treningowy i walidacyjny, identyczne wykluczenia, dokładny ranking kształtów po 36 obrotach. Porównanie: stałe 100, adaptacja 100/400 według względnego rozrzutu odległości 0,1, 100 reprezentantów istniejących grup i rozwinięcie tych grup do kształtów. Warianty rodzin porównywane są jako selektory kształtów, nie jako ranking rodzin. Żadne zapytanie testowe nie jest oceniane, a próg 0,1 ma charakter pilotażowy. Wybór metody wymaga później niezależnej próby testowej. Szczegóły i zakres czasów: `ML_EXPERIMENTS.md`.

## Eksploracja trudnych zapytań w indeksie 100 000 — 9 grudnia 2026

Przed pomiarem: korpus to oryginalny zamrożony indeks 100 000, z weryfikacją sum eksportu, modelu, indeksu i kolejności ID. Zapytania walidacyjne: trzy wcześniej niepełne `197720`, `991396`, `1360795` i dwie pierwsze kontrole z recall 1,0 `1932`, `12069`. Dobór celowy oznacza, że wyniki nie szacują średniej populacyjnej. Korpus większego eksportu nie został odseparowany od wszystkich kształtów testowych; zapytaniami są wyłącznie rekordy walidacyjne, a wyniki służą wyłącznie eksploracji, nie niezależnemu testowi końcowemu.

Metryka porównuje top-10 pojedynczych kształtów według ważonego RMSE po 36 obrotach i tej samej polityki wykluczeń. Metody: pule Fourier-PCA 100, 400, 2000; adaptacja 100/400 zgodnie z poprzednią regułą względnego rozrzutu 0,1; oraz zachłanna selekcja 100 reprezentantów w pierwszych 2000 dopuszczonych wyników z progiem odległości po obrocie 0,001, z osobnym wariantem rozwinięcia reprezentowanych grup tylko w tej puli 2000. Reprezentanci i rozwijanie nie zmieniają jednostki rankingu referencyjnego. Próg 0,001 to eksperymentalna granica grupowania, nie próg zamienności; grupy są zależne od kolejności i nie są pełnymi składowymi grafu.

Źródłowy eksport to ok. 386 MiB na dysku, indeks ok. 12 MiB. Oszacowanie RAM 1–1,5 GiB, wyniki poniżej 1 MiB, czas kilku minut; odczytano ok. 19 GiB dostępnej pamięci. Przed pełnym przebiegiem wykonać pilota 991396 i sprawdzić czas oraz rzeczywisty szczyt pamięci procesu. Dane i modele nie są modyfikowane. Sposób pomiaru czasu: lokalny RAM, filtr, transformacja i sortowanie wspólnie jako lookup, osobno grupowanie, pełny dokładny ranking i ponowny ranking puli; brak PostgreSQL i ekstrakcji cech.

## Porównanie na 100 nowych grupach walidacyjnych — protokół przed pomiarem

Zapytania wybiera `photolab.ml_validation_sample`, bez użycia wyników wyszukiwania: sortowanie według SHA-256 `large-validation-20261209-v1:file_id`, maksymalnie jeden rekord z grupy. Wyłączono całe grupy zawierające 566 różnych zapytań z wcześniejszych plików `comparison-500q-postfix-20261208/per_query.csv`, `crowding-validation-100q-20261209/per_query.csv`, `crowding-validation-pilot-20261209/per_query.csv` i `large-index-100k-100q-20261207/per_query.csv`. Pozostało 1076 rekordów w 947 grupach; wybrano 100. Szczegółowa lista, ziarno i sumy plików wykluczeń pozostają lokalne w `experiments/runs/large-validation-query-sample-100-20261209.json`; suma tego pliku SHA-256 `9366d01bd24ffcd4360bae275e82b1e50338837c23817790ef3bb6b875bbadb6`, suma uporządkowanych ID `834a462c207931e211f971906c25093baacdc9a4eae01f630ca39fac49b6944e`.

Przed pomiarem przyjęto ten sam zamrożony indeks 100 000 i sześć strategii oraz parametry opisane w poprzedniej sekcji. `ml_large_crowding` weryfikuje sumę listy i zgodność z podziałem, a także przynależność wszystkich zapytań do walidacji. Metody i próg były już analizowane na innych zapytaniach walidacyjnych; ten pomiar nadal służy walidacji i nie zastępuje niezależnego testu końcowego. Wykluczenia dotyczą wymienionych prób i ich grup, nie gwarantują niezależności od wszystkich wcześniejszych analiz ani brakujących metadanych. W większym korpusie mogą być kształty ze zbioru testowego; zapytaniami nie będą rekordy testowe.

Pilot pięciu zapytań trwał około 15 s, ze szczytem pamięci 1,08 GiB. Szacunkowy czas 100 zapytań 3–6 minut, RAM 1–1,5 GiB plus narzut, pliki wynikowe poniżej kilku MiB. Metryki i zakres czasów jak w poprzedniej sekcji; raportować także medianę, p95 i maksimum czasu oraz rozkład Recall@10. Nie uruchamiać treningu ani zapytań do PostgreSQL.

## Diagnostyka siedmiu znanych błędów — protokół przed pomiarem

Zapytania walidacyjne: `630990`, `689169`, `639191`, `1215937`, `12620`, `1395661` oraz wcześniej zbadane `991396`. Korpus, indeks, model i wykluczenia są takie jak w badaniu 100 000; nie wybieramy hiperparametrów ani nie oceniamy zapytań testowych. Dla każdej pozycji dokładnego top-10 zapisz pozycję w pełnym FFT i Fourier-PCA, minimalną pulę potrzebną do odzyskania top-10, odległość po odbiciu C i po obrotach oraz dostępność kluczy produktów. Zatłoczenie: liczba z pierwszych 2000 kandydatów odległych nie więcej niż 0,001 od pierwszego sąsiada po obrocie; nie jest to liczba klastrów. Porównanie z odbiciem wskazuje ograniczenia informacji o fazie, lecz samo nie ustala przyczyny błędu rankingu.

To celowo dobrane niepowodzenia, więc nie szacują średniej skuteczności. W większym korpusie mogą być kształty części testowej; zapytania są wyłącznie walidacyjne. Szacowane zasoby: macierz wektorów ok. 261 MiB, pełne FFT ok. 138 MiB, indeks 12 MiB, cały proces około 1,5 GiB; czas poniżej kilku minut. Wyniki lokalne CSV i JSON, bez danych producentów w Git.

## Ograniczony pilot porównania z odczytem PostgreSQL — przed pomiarem

Pierwszych pięć ID z zamrożonej listy `large-validation-query-sample-100-20261209.json`; korpus treningowy + walidacyjny z eksportu 11 211 (8840 rekordów przed wykluczeniami), jeden wspólny filtr identycznego kształtu i znanego produktu. Metody: pełny ranking po pobraniu wszystkich dopuszczonych zapisanych wektorów z PostgreSQL, LSH, PCA-16 i Fourier-PCA-32 z pulą 400 i pobraniem wektorów kandydatów z PostgreSQL. Te trzy selektory korzystają z indeksów/cech już w pamięci, także LSH; to nie jest pomiar rzeczywistej kwerendy indeksu LSH PostgreSQL. Ranking wszystkich metod korzysta z tych samych wersjonowanych wektorów i 36 obrotów. Każdy pobrany wektor i skrót musi zgadzać się bitowo z zamrożonym korpusem, w przeciwnym razie przebieg kończy się błędem.

Jedna współdzielona transakcja `REPEATABLE READ READ ONLY`; odczyt i ekstrakcja cechy zapytania oraz filtrowanie są mierzone raz i doliczane do każdej metody. Raportowane osobno transformacja/selekcja, pobranie danych, dokładny ranking i suma; referencja wykonywana jest przed metodami w stałej kolejności, co może wpływać na cache. Pomiar nie obejmuje otwarcia połączenia, budowy lub ładowania indeksu ani odczytu pliku wejściowego. To pilot wykonalności i pomiarów, nie pełny benchmark online ani podstawa wyboru wariantu. Brak strojenia, uczenia i oceny zapytań testowych. Szacowane zasoby: poniżej 1,5 GiB RAM, pięć skanów po około 8840 wektorów oraz kilkanaście małych odczytów kandydatów; czas kilka minut lub mniej. Najpierw uruchomić dwa zapytania pilotażowe.

Po pilocie dwóch i pięciu zapytań rozszerza się identyczny pomiar do pierwszych 20 ID z tej samej zamrożonej listy, bez zmian metod, puli ani wykluczeń. Są to powtórzone walidacyjne przykłady, nie niezależny test. Pilot pięciu zapytań zakończył się w około 9 s wraz z uruchomieniem; dla 20 szacowany czas poniżej kilku minut. Mediany i p95 opisują tylko 20 obserwacji w opisanej wyżej konfiguracji i nie stanowią produkcyjnego SLA.

### Rozszerzenie pilota do 100 000 kształtów — przed pomiarem

Ten sam pilot porównania rozszerza się na zweryfikowany indeks 100 000; lista zapytań i polityka wykluczeń pozostają bez zmian. PCA-16 jest transformowany dla kształtów dużego eksportu bez ponownego uczenia; Fourier-PCA używa istniejącego indeksu, a pasma LSH są przygotowane w RAM. Baza dostarcza oryginalną fotometrię zapytania i zapisane wektory kandydatów; dla klasycznej referencji pobierane są wszystkie dopuszczone wektory partiami. Wszystkie pobrane wektory są porównywane z eksportem. Query ID może nie występować w korpusie — filtr jest liczony względem jego metadanych. Najpierw pilot jednego zapytania, następnie — o ile koszt jest rozsądny — pierwsze 20 zapytań tej samej walidacyjnej listy. Z powodu innego korpusu wyniki nie są bezpośrednio porównaniem szybkości wyłącznie w funkcji rozmiaru.

Przewidywany szczyt około 2 GiB oraz 2 mln pobranych wektorów dla 20 zapytań; przed dłuższym przebiegiem ocenić pilot i dostępne zasoby. Nadal nie mierzymy rzeczywistej kwerendy LSH PostgreSQL, transmisji oryginalnych fotometrii wszystkich kandydatów, ani UI; pomiar nie jest kompletnym benchmarkiem produkcyjnym. Budowę tymczasowych reprezentacji i wczytanie dużego eksportu rejestruje `offline_setup_seconds`, oddzielnie od sumy czasu zapytania.

### Rzeczywista kwerenda LSH PostgreSQL na tym samym korpusie — pilot przed pomiarem

Po zakończeniu bieżącego pomiaru bez współbieżnego obciążenia wykonać pilotaż jednego, a następnie maksymalnie 20 pierwszych zapytań z tej samej walidacyjnej listy. Kwerenda SELECT w trybie read-only ogranicza ID do tych samych dopuszczonych 100 000 kształtów przed sortowaniem według liczby zgodnych pasm i obcięciem do 400. Porównuje wynik ID z obliczeniem LSH w pamięci na tym samym korpusie i zgłasza błąd przy rozbieżności. Mierzy samą kwerendę SQL wraz z przesłaniem listy dopuszczonych ID; nie obejmuje ekstrakcji zapytania, filtrowania, pobrania wektorów ani ponownego rankingu. Ustawiony statement timeout 30 sekund ogranicza koszt. Ten wariant jest kwerendą ograniczoną do korpusu badawczego, a nie automatycznie reprezentatywnym pomiarem produkcyjnego wyszukiwania w całym katalogu. Nie wybierać parametrów ani nie oceniać testowych zapytań na podstawie pilota.

### Koszt puli 2000 na tym samym korpusie — przed pomiarem

Powtórzyć pomiar 20 tych samych zapytań i czterech metod na 100 000 kształtów przy `pool=2000`, bez ponownego treningu. Cel: porównanie kosztu puli z poprzednim przebiegiem `pool=400`, nie wybór progu na zbiorze testowym. Pomiar powtarza pełny ranking bazy dla każdego zapytania; pilot dla puli 400 wskazał około 14 s na zapytanie i 1,24 GiB szczytu, więc szacowany czas to około 5 minut plus odczyt większych pul. Kolejność metod, cache i obciążenie bazy mogą różnić się między przebiegami; różnice czasów są orientacyjne i nie stanowią produkcyjnego benchmarku. Zapytania są walidacyjne, a corpus może zawierać kształty części testowej.

### Pomiar klasycznego porównania pełnych fotometrii — przed pilotażem

Dla tego samego katalogowego zapytania z zamrożonej listy porównać pule Fourier-PCA 400 i 2000 przy odczycie pełnych fotometrii kandydatów z PostgreSQL i użyciu `photolab.analysis.compare`, a nie jedynie zapisanych wektorów. Każdy pomiar obejmuje odczyt i ekstrakcję zapytania, filtrowanie, transformację i selekcję, pobranie pełnych fotometrii i klasyczny ranking; wyłącza otwarcie połączenia, ładowanie indeksu i interfejs. Obie pule przetwarzane są kolejno w tej samej transakcji read-only, dlatego cache może wpływać na wynik. Najpierw jeden przykład z obu pul, potem oszacować zasoby i ewentualnie wykonać większy przebieg. Wyniki służą wyłącznie pomiarowi kosztu, nie strojeniu ani ocenie testowej.

Po pilotażu jednego zapytania (0,73 s dla puli 400, 2,74 s dla 2000; około 1,08 GiB szczytu) rozszerzyć ten sam pomiar do pierwszych 20 zapytań z tej samej walidacyjnej listy. Przewidywany koszt około 1–3 minut; obie pule są wykonywane w stałej kolejności na tym samym połączeniu, więc wyniki nie eliminują wpływu cache. Nie wybierać parametrów na zbiorze testowym.

### Pełny ranking z odczytem fotometrii — ograniczony pilot przed pomiarem

Dla pierwszego zapytania ze zamrożonej listy wykonać pełny ranking klasyczny wszystkich dopuszczonych kształtów z indeksu 100 000: pobrać pełną zapisaną fotometrię z PostgreSQL w partiach 200, obliczać `analysis.compare` i utrzymywać top-10 bez przechowywania wszystkich danych w RAM. Zmierzyć osobno odczyt, porównanie i całkowity czas, w transakcji `REPEATABLE READ READ ONLY`. Połączenie i wczytanie korpusu poza czasem; bez UI i bez oryginalnego uploadu. Według pilota puli 2000 klasyczny ranking trwał ok. 1,58 s, a odczyt 1,03 s; liniowa ekstrapolacja dla 100 000 daje rząd 80–130 s na zapytanie, ale zależy od danych i cache. Jeden pilot przed decyzją o kosztownym wielozapytaniowym benchmarku. Nie są to zapytania testowe, a przebieg nie wybiera modelu.

### Pełny benchmark klasyczny — 20 zapytań przed pomiarem

Użytkownik zatwierdził pełny przebieg po przedstawieniu pilota 105,4 s na zapytanie i prognozy około 35 minut. Używamy pierwszych 20 zapytań tej samej zamrożonej listy, korpusu 100 000 i kryteriów wykluczenia jak w pomiarze Fourier-PCA. Dla każdego zapytania pobieramy pełną fotometrię wszystkich dopuszczonych kandydatów partiami po 200 i wykonujemy pełny klasyczny ranking `compare` w transakcji `REPEATABLE READ READ ONLY`. Po każdym ukończonym zapytaniu zapisywany jest lokalny plik postępu; brak raportu końcowego oznacza niepełny przebieg. Raportować medianę, p95, zakres, składowe czasu i pamięć; wynik nie obejmuje otwarcia połączenia, ładowania korpusu, oryginalnego uploadu ani UI. Korpus może zawierać kształty części testowej, lecz wszystkie zapytania są walidacyjne. Nie trenować modelu ani nie stroić na wynikach testu.

## Pilot wykonalności nowej próby zapytań — przed pomiarem

Pilot `photolab.ml_independence_screen` nie ocenia modelu ani nie zamraża zbioru testowego. Sprawdza możliwość odseparowania zapytań z 24 023 nieindeksowanych pozycji eksportu 124 023 kształtów od użytego indeksu 100 000, całego pierwotnego eksportu 11 211 oraz obu zweryfikowanych migawek prób eksperckich. Relacje grupowe obejmują identyczny ID, SHA-256, skrót cechy, znaną parę producent + numer i odległość ważonych kształtów po dowolnym z 36 obrotów C nie większą niż `1e-4`, ze związkami przechodnimi również przez rekordy nieindeksowane. Moduły FFT stanowią tylko filtr dolnego ograniczenia; pary przy filtrze są sprawdzane dokładnie, z marginesem numerycznym. To próg zapobiegający przeciekowi, nie próg zamienności.

Kolejność kandydatów deterministyczna według SHA-256 `isolation-feasibility-20261209-v1:file_id`; kandydaci bez pełnego klucza produktu nie są proponowani. Pilot bada maksymalnie 100 kandydatów do uzyskania 10 odseparowanych grup; przeszukiwanie jednej składowej jest ograniczone do 500 węzłów, po czym jest ona nierozstrzygnięta i niekwalifikowana. Test obejmuje dane i metadane dostępne w migawkach, nie wykrywa nieznanych rodzin, innych aliasów ani podobieństw ponad promień. Materiał pozostaje z tej samej ogólnej populacji, nie jest niezależnym źródłem zewnętrznym. Wyniki pilota nie są oceną wyszukiwania i nie należy wykorzystywać ich do strojenia modelu.

Szacunkowy RAM 1,5–2,5 GiB dla wektorów i sygnatur, zapis wyników poniżej kilku MiB; czas nieznany i ustalany pilotem przed szerszym przebiegiem. Używać jednego wątku BLAS, danych lokalnych i bez zapisu bazy lub artefaktów historycznych.

### Rozszerzenie kontroli wykonalności — przed przebiegiem

Pilot sprawdził 42 kandydatów: 32 miały połączenie z referencjami, 10 znalezionych składowych było od nich odseparowanych według tej definicji. Trwał 4,76 s, szczyt roboczej pamięci 1 302 175 744 bajty. Nie badano trafności żadnej metody. Dalszy przebieg ma za cel znalezienie 100 kandydatów po maksymalnie 1000 sprawdzeniach, z nowym ziarnem `isolation-candidates-20261209-v2` oraz wykluczeniem wszystkich rekordów przejrzanych w pilocie wraz z ich składowymi. Pozostałe warunki, w tym limit 500 węzłów i odrzucanie wyników nierozstrzygniętych, pozostają bez zmian. Szacunkowy czas poniżej kilku minut na podstawie pilota, pamięć około 1,5 GiB. To nadal materiał kandydacki, nie zamrożony test; przed jego użyciem potrzebna jest weryfikacja bieżącej bazy i metadanych oraz osobne zamrożenie protokołu, z zaznaczeniem nieznanych rodzin i wspólnej populacji źródłowej.

## Kandydat do niezależniejszej oceny — decyzja przed wynikami

Po zakończonych porównaniach walidacyjnych jako **kandydata do oceny**, nie zatwierdzony model produkcyjny, wybiera się istniejący Fourier-PCA-32 z niezmienionym modelem, stałą pulą 2000 dopuszczonych kształtów i dokładnym rankingiem RMSE po 36 obrotach. Uzasadnienie: prosty przepływ, odzyskanie trudnego `991396` i brak utraty top-10 w dotychczasowym ograniczonym porównaniu walidacyjnym. Koszt pełnych fotometrii jest wyższy: mediana 2,079 s wobec 0,519 s dla puli 400 w odrębnym pilocie. Te wyniki nie gwarantują skuteczności w całym katalogu, a wybór nie jest twierdzeniem o zamienności opraw. W trakcie poniższego testu nie zmieniać modelu, puli ani progów pod wpływem wyników.

Rozszerzona kontrola izolacji znalazła 100 kandydatów po sprawdzeniu 506 rekordów (406 połączonych z referencjami, 100 odseparowanych według protokołu). Używała nowego ziarna i wykluczyła grupy wszystkich 42 rekordów sprawdzonych w pilocie. Przed zamrożeniem listy powtórzyć odtwarzalnym narzędziem `ml_candidate_db_audit` sprawdzenie bieżących ID, skrótów, wektorów, wersji, metadanych i jakości. Sam fakt odseparowania od znanych danych przy promieniu `1e-4` nie wykrywa nieznanych rodzin ani dalszych podobieństw; materiał pochodzi z tej samej populacji źródłowej. Ocena na tej liście będzie nowym grupowo odseparowanym sprawdzianem na dostępnych danych, a nie zewnętrzną walidacją producentów. Nie używać poprzednich zamrożonych zapytań testowych do doboru puli ani parametrów.

### Zamrożony sprawdzian kandydata — przed pierwszym pomiarem

Zamrożono 100 zapytań z przebiegu `isolation-candidates-20261209-v2` po odtwarzalnym audycie bieżącej bazy: 100/100 identyfikatorów, skrótów, wektorów ponownie obliczonych z fotometrii, wersji i porównywanych metadanych/klas jakości zgodnych z eksportem. Suma manifestu `candidate-evaluation-frozen-100-20261209.json`: `44bfccd0e48583f6bc36963c1e7f423c4671a6198b993dac541768985be266f7`; suma uporządkowanych ID: `1540277fdf208bce9c85e023ef635df6ee83b91cc8a9fc31cabe5ef7a105366b`. Zapytania nie występują w użytym korpusie 100 000; ich składowe według znanych identyfikatorów, produktów i promienia po obrocie są rozłączne z indeksem, źródłowym eksportem, dwiema próbami ocen i rekordami pilota. Weryfikacja obejmuje znane dane w grafie i próg, nie wyklucza nieznanych rodzin ani podobieństw ponad `1e-4`.

Jednorazowo ocenić tylko wcześniej wybrany model Fourier-PCA-32 i stałą pulę 2000, bez porównywania alternatywnych pul na tej liście. Pełny referencyjny ranking pojedynczych kształtów ważonym RMSE po 36 obrotach z tymi samymi wykluczeniami; korpus i model bez zmian. Zapisać Recall@10 puli i po ponownym rankingu, wyniki per zapytanie, liczbę niepełnych przypadków, rozkład czasu i pamięć. Wynik nie służy do ponownego strojenia parametrów na tej samej próbie. Wcześniejsze badanie 100 zapytań / 100 000 w pamięci trwało 207 s i wymagało około 1,08 GiB; przy większej puli oszacowanie 3–6 minut i do 2 GiB. Bez PostgreSQL podczas porównania, bez ponownego treningu, odtwarzalne artefakty lokalne.

Ta próba jest grupowo odseparowana w dostępnych danych, lecz pochodzi z tej samej populacji i jest obciążona metodą doboru oraz wykluczeniem bliskich rodzin; nie jest zewnętrznym badaniem ani oceną ekspercką. Jej wynik opisuje odtwarzanie rankingu klasycznego, nie zamienność opraw. W razie zmiany metody lub strojenia na wynikach konieczna jest nowa niezależna próba.

## Przygotowanie zapytań do nowej oceny eksperckiej — przed doborem

Po zakończeniu zamrożonego sprawdzianu kandydata przygotować osobną próbę 50 zapytań do oceny ludzi. Dla kontroli przenikania wykorzystać tę samą definicję przechodnich grup `1e-4` i oba raporty sprawdzonych wcześniej kandydatów: wszystkie rekordy obejrzane w pilocie i w przygotowaniu 100 zapytań sprawdzianu traktować jako referencje wraz z ich składowymi. Nadal wykluczać indeks 100 000, źródłowy eksport 11 211 i migawki wcześniejszych ocen; wymagać pełnego znanego klucza produktu. Nowe ziarno `expert-query-candidates-20261209-v1`; maksymalnie 1000 kandydatów w poszukiwaniu 50 grup, limit 500 węzłów na składową, nierozstrzygnięte składowe odrzucane. To osobne zapytania w tej samej populacji, nie niezależne źródło zewnętrzne. Nie ma jeszcze par ani ocen. Przed tworzeniem par ponownie sprawdzić bieżącą bazę; pary mają zachować zasady wykluczeń i ukrycia metod w ekranie.

### Dobór par do oceny eksperckiej — protokół przed generowaniem

Na każde z 50 uprzednio sprawdzonych zapytań dobrać 10 par z tego samego korpusu 100 000: sześć różnych grup przez przeplatanie rankingów pełnego RMSE, Fourier-PCA-32 z pulą 2000 i LSH z pulą 2000, a następnie cztery grupowo różne kontrole z okolic 10., 35., 65. i 90. percentyla dokładnego rankingu. Gdy grupa jest niedopuszczona, przejść do następnego kandydata w danym rankingu; wcześniejsze źródła mogą mieć wspólne wyniki, zatem liczby wniesione przez każdą metodę nie są gwarantowane. Pary i kolejność losować deterministycznie ziarnem 20261209; metody i odległości zapisać tylko w osobnym prywatnym pliku audytowym, nie w widocznym pliku par.

Grupy kandydatów sprawdzić przechodnio po ID, SHA-256, skrócie, znanym produkcie i kształcie po obrocie z promieniem `1e-4`; wykluczyć składowe pierwotnego eksportu, wcześniejszych ocen oraz wszystkich przejrzanych kandydatów pilota i zamrożonego sprawdzianu. Wykluczyć również grupy wszystkich nowych 50 zapytań, niekompletne znane klucze produktów kandydatów i składowe nierozstrzygnięte po 500 węzłach. W obrębie jednego zapytania nie powtarzać grupy. Pozostaje ryzyko nieznanych rodzin i podobieństw ponad promień. Przygotować próbę bez jakichkolwiek ocen; do oceny potrzebny jest człowiek. Dobór jest obciążony metodami i kontrolami, a ocena metryk musi pozostać ograniczona do tej puli.

Najpierw ograniczony pilot jednego z 50 zapytań w osobnym katalogu, z oszacowaniem czasu i pamięci; brak ocen i brak wyboru parametrów na podstawie ocen. Następnie, jeśli koszt jest rozsądny, pełne 50 zapytań. Przed udostępnieniem ekranu zweryfikować bieżące dane par i zabezpieczyć migawkę; nie nadpisywać starszych prób ani ocen.

Pilot jednego zapytania utworzył 10 pustych par w 14,99 s i osiągnął szczyt 2 278 522 880 bajtów pamięci roboczej. Dla pełnego doboru 50 zapytań szacuje się kilka minut, pesymistycznie kilkanaście, przy pamięci około 2–3 GiB; cache grup może zmniejszać koszt kolejnych zapytań. Dane pilota nie są ocenione i nie posłużyły do zmiany parametrów. Pełny przebieg zapisuje nowe pliki w osobnym katalogu.

### Zabezpieczenie ręcznej oceny — przed udostępnieniem

Nowa próba używa własnego katalogu i nie nadpisuje par ani ocen pilotażu lub holdout. Po utworzeniu 500 par `ml_expert_snapshot` w jednej transakcji read-only sprawdza historyczne ID i skróty z plików par, ponownie oblicza zapisane wektory i weryfikuje znane klucze produktów względem eksportu; wyłącznie po pomyślnej kontroli tworzy migawkę. Przy każdym wyświetleniu pary ekran sprawdza bieżący stan fotometrii, cechy i jakości względem migawki, a przy rozbieżności blokuje wyświetlenie. Ekran nie ujawnia sposobu doboru, odległości ani tożsamości producenta. Każdy oceniający używa innego kodu; zapisy trafiają do osobnych lokalnych plików CSV, ze skalą 0–3 i miejscem na uwagi. Kod, pliki par i migawkę należy zachować razem; nie generować ocen automatycznie.

Migawka nowej próby przechowuje także znormalizowane klucze produktów. Ekran ponownie pobiera je razem z fotometrią każdej wyświetlanej pary i wstrzymuje ocenę, jeśli znana tożsamość produktu zmieniła się od zamrożenia; nie eliminuje to ryzyka nieznanych aliasów.

Po wygenerowaniu par należy osobno sprawdzić, które pary należą do top-10 lub puli każdej z metod; zbieżność wyników może sprawić, że metoda nie wniesie pary unikalnej, mimo że współtworzy wspólną pulę. Audyt przynależności i źródła par pozostają prywatne i nie są pokazywane w ekranie. Nie zawierają ocen ludzi i nie służą do strojenia modelu.

Prywatny audyt kandydatów zachowuje także pozycję dokładną, pozycję w puli i po ponownym rankingu każdej metody; brak pozycji oznacza kandydata spoza danej puli, nie ocenę 0. Dane te są przeznaczone do późniejszej analizy rzeczywistych ocen i pozostają ukryte w ekranie. Po zebraniu ocen należy jasno określić mianownik Precision@K oraz brakujące oceny; nie zakładać kompletnej prawdy odniesienia poza ocenioną pulą.


## Analiza próby eksperckiej v1 — przygotowanie

Użytkownik wykonuje 500 ocen samodzielnie. Po zapisaniu ocen można uruchomić `python -m photolab.ml_expert_analysis --pairs benchmark/ml_expert_v1/pairs.csv --membership benchmark/ml_expert_v1/membership_private_v2.json --ratings benchmark/ml_expert_v1/ratings_<kod>/vNNNNNN.csv --output <nowy-prywatny-katalog>`, wybierając ostatnią wersję pliku. Wyniki zawierają skróty danych wejściowych, pokrycie pozycji top-10 i tabelę dla zapytań. Pliki członkostwa i wyniki pozostają lokalne.

Opisowa reguła trafności to ocena 2 lub 3 w skali 0–3. Precision@10 jest liczone wyłącznie dla zapytania i metody z ocenami wszystkich dziesięciu pozycji; pozostałych ocen nie zastępuje się zerami. Średnia oraz percentylowy bootstrap 95% po zapytaniach dotyczą wyłącznie tak wybranej podgrupy i nie są nieobciążonym oszacowaniem dla całości. Przedziały wymagają co najmniej dwóch pełnych zapytań. Jeden oceniający nie pozwala obliczyć zgodności między ekspertami. nDCG i wnioski porównawcze wymagają osobnego określenia ograniczeń niepełnych ocen; nie są dotąd policzone.

Kontrola członkostwa przed ujawnieniem ocen: z 500 możliwych pozycji top-10 próba obejmuje 224 dla rankingu klasycznego, 224 dla Fourier i 172 dla LSH; żadna z metod nie ma kompletnej dziesiątki dla żadnego zapytania. W związku z tym pełne Precision@10 nie będzie dostępne po ocenie tej próby. Raport dodatkowo podaje średnią ocen dostępnych pozycji w każdym zapytaniu i średnią po zapytaniach oraz przedział bootstrap; są to statystyki celowo wyselekcjonowanych, ocenionych pozycji, a nie metryki pełnego rankingu.

Oceny 500/500 otrzymano i przeanalizowano 10 grudnia. `ml_expert_report` odtwarza tabele, raport i samodzielny lokalny wykres HTML; szczegóły, sumy oraz wyniki podano w [dzienniku eksperymentów](ML_EXPERIMENTS.md).
