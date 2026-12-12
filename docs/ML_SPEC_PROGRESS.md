# Wdrożenie specyfikacji modułu ML — pierwszy eksperyment offline

Stan: 6 grudnia 2026. Ten dokument zapisuje wykonany przyrost i granice jego interpretacji; nie oznacza ukończenia całej specyfikacji `ML_SPEC_AGENT.md`.

**Korekta późniejsza:** Opisany poniżej podział `pca32-v5` grupował bliskie wektory w zapisanym obrocie kanonicznym. Audyt z 6 grudnia 2026 wykrył 48 grup niemal identycznych po obrocie C, które przekraczały granicę trening–walidacja. Wartości walidacyjne `v5` są historyczne i nie powinny służyć jako ocena generalizacji. Aktualny podział uwzględniający obrót i nowe wyniki opisuje `ML_EXPERIMENTS.md`.

## Kontrakt danych

Źródłem modelu jest istniejąca wersja cechy `shape-v2-c36-g19-maxnorm-weighted-canonical-centered-lsh96`: 684 wartości w kolejności C × γ, C=0–350° co 10°, γ=0–90° co 5°. Parser rozwija zadeklarowaną symetrię, interpoluje bez ekstrapolacji wymaganych kątów γ, dzieli rozsył przez jego maksimum w dolnej półprzestrzeni i mnoży przez pierwiastek z istniejących wag `sin(γ)` znormalizowanych do sumy 1. Jest to **normalizacja maksimum, a nie strumienia**. Strumień i pozostałe wartości bezwzględne pozostają poza modelem kształtu. Biegun γ=0 ma wagę zero; granica C=360° nie jest próbkowana dwukrotnie. Kierunki C są kanonizowane przez obrót co 10°; wpływ tego wyboru na znaczenie asymetrii wymaga osobnego badania.

Zmiana na normalizację strumieniem lub wagi komórkowego kąta bryłowego wymaga nowej wersji cechy i ponownego zbudowania indeksu; nie została wprowadzona ukradkiem do wersji `shape-v2`.

## Wykonane moduły

- `photolab.ml_train`: odczyt tylko do czytania z PostgreSQL, deterministyczna próbka, jeden rekord na skrót kształtu, wykluczenie wszystkich kształtów z ocenianego pilotażu i próby testowej, trening PCA offline i podział 80/20.
- `photolab.ml_pipeline`: zapis liczbowego artefaktu NPZ i manifestu JSON bez pickle; kontrola wersji cechy oraz skrótów kodu kontraktu; transformacja nowej oprawy i Nearest Neighbors w PCA, następnie dokładne ponowne uszeregowanie ważonym RMSE z dopasowaniem C. Indeks jest tworzony raz przy załadowaniu, nie przy każdym zapytaniu.
- `photolab.ml_explore`: KMeans z wyborem spośród k=2,4,8,16 przez Silhouette Score na stałej próbce; HDBSCAN; Isolation Forest i LOF z wynikiem zorientowanym „większy = bardziej nietypowy”. Wyniki eksploracji są zapisywane osobno i nie służą jako etykiety prawdy odniesienia.
- `photolab.ml_benchmark`: porównuje odzyskanie dokładnego top-10 RMSE przez kandydatów PCA na 20 zapytaniach z części walidacyjnej. Nie używa ręcznych etykiet podobieństwa.
- `photolab.ml_search`: przyjmuje nowy lokalny plik IES/LDT, ładuje zapisany artefakt i zwraca ranking z podzbiorowego indeksu bez treningu. Przykład: `python -m photolab.ml_search --help` opisuje opcje; źródłowy plik IES/LDT należy podać jako argument.

Archiwa w `experiments/runs/` zawierają dane producentów i są ignorowane przez Git. Modele nie są jeszcze indeksem całego katalogu ani integralną częścią głównego interfejsu.

## Pierwsze pomiary na lokalnej bazie

Zbiór: 2000 różnych skrótów kształtu zakwalifikowanych rekordów, 1600 do dopasowania PCA i 400 do walidacji. `random_state=42`. Z próbki wykluczono skróty wszystkich zapytań i kandydatów z dwóch ręcznie ocenionych zbiorów; kontrola wykazała 0 wspólnych skrótów. Po scaleniu dashboardu przebudowano artefakt na aktualnym kodzie obliczeń: `experiments/runs/pca32-v4`. PCA-32: walidacyjny błąd rekonstrukcji wektora ważonego 0,00133409. KMeans na 1600 wektorach PCA-32 wybrał k=2 spośród badanych wartości, z Silhouette Score 0,3607 na 500-punktowej próbce. HDBSCAN dał 2 klastry i 16,0% punktów nieprzypisanych. To nie jest ocena sensu fotometrycznego tych grup ani detekcji anomalii. Starsze artefakty `pca32-v2`/`pca32-v3` nie powinny służyć do bieżącej oceny: pierwszy obejmował kształty z ocenianej próby, drugi ma inny skrót kontraktu kodu.

Warianty PCA-15/PCA-46 stanowią bliskie punkty odniesienia dla progów 95% i 99% wariancji oraz 32 składowe jako punkt startowy. Sonda 128 składowych na poprawionej próbie wskazała progi: 90% — 8, 95% — 14, 99% — 45 składowych. Trzeba jeszcze zweryfikować te progi na większym zbiorze.

| Składowe PCA | Walidacyjny błąd rekonstrukcji | Recall dokładnego top-10 przy M=25 | M=100 | M=200 |
|---|---:|---:|---:|---:|
| 15 | 0,00210276 | 0,715 | 0,780 | 0,865 |
| 32 | 0,00133409 | 0,680 | 0,755 | 0,820 |
| 46 | 0,00103675 | 0,670 | 0,760 | 0,825 |

Recall w tej tabeli oznacza udział elementów **dokładnego rankingu RMSE** znalezionych w puli PCA. Nie oznacza zgodności z ocenami człowieka ani trafności zamienników. Niższy błąd rekonstrukcji nie przełożył się tu na lepsze odzyskanie sąsiadów. Pomiar dotyczy małej próby 2000 kształtów i 20 zapytań; czasy na tej skali nie pozwalają prognozować wydajności dla 1,5 mln plików. Ponowny ranking i przygotowanie pliku wejściowego nie są wliczone do czasu samego wyszukania PCA.

## Następne bramki

1. Sprawdzić reprezentatywność próbki: format, producent, rodziny produktów, niemal identyczne rozsyły i jakość. Obecny podział grupuje identyczny skrót, lecz nie gwarantuje rozdzielenia rodzin niemal identycznych produktów.
2. Porównać warianty reprezentacji A/B/C, w tym deskryptory fotometryczne, bez mieszania jednostek i skali bez jawnej definicji.
3. Ocenić stabilność KMeans/HDBSCAN i obejrzeć rzeczywiste rozsyły reprezentantów; przygotować niezależne przypadki referencyjne dla anomalii. Wynik HDBSCAN „szum” nie oznacza błędu pliku.
4. Zmierzyć pełny koszt hybrydy oraz recall na znacznie większym, deduplikowanym katalogu. Dopiero po tych pomiarach zdecydować o indeksie skalowalnym i integracji z aplikacją.
5. Autoenkoder i FAISS pozostają rozszerzeniami warunkowymi. PyTorch nie jest zainstalowany w obecnym środowisku; nie zakładamy przewagi sieci nad PCA bez eksperymentu.

## Stabilność grupowania na aktualnym artefakcie

`python -m photolab.ml_stability --artifact experiments/runs/pca32-v4` porównał bazowe etykiety z pięcioma uruchomieniami KMeans o innych ziarnach oraz z pięcioma próbami obejmującymi 80% punktów. Adjusted Rand Index (ARI) uwzględnia etykietę szumu HDBSCAN jako osobną klasę. KMeans k=2: ARI względem innych inicjalizacji 1,000 w każdym uruchomieniu, ARI po próbkowaniu 0,981–0,997. HDBSCAN: ARI po próbkowaniu 0,863–0,966; udział szumu w podpróbkach 17,4–18,9% wobec 16,0% na pełnej próbie. Są to miary stabilności **na jednej próbce**, nie dowód sensu fotometrycznego grup.

Reprezentanci najbliżsi środkom grup mają identyfikatory: KMeans `1457462`, `155036`; HDBSCAN `508870`, `867389`. W odczytanych charakterystykach maksimum pierwszych trzech leży przy γ=0–5°, natomiast oprawa `867389` ma maksimum przy γ=70°. Te cztery przypadki warto obejrzeć na wykresach przed nazwaniem grup. Wyniki szczegółowe znajdują się w ignorowanym przez Git pliku `experiments/runs/pca32-v4/stability.json`.

## Audyt próbki i ryzyko przecieku między częściami podziału

`python -m photolab.ml_sample_audit --artifact experiments/runs/pca32-v4 --output experiments/runs/pca32-v4/sample_audit.json` odczytuje identyfikatory z zamrożonego artefaktu i metadane z bazy tylko do odczytu. Wśród 2000 kształtów jest 1802 IES i 198 LDT; 1559 rekordów ma status `valid`, a 441 `valid with limitations`. Metadane producenta są obecne dla 1988 rekordów, numer katalogowy dla 1928; zapisano 129 różnych niepustych nazw producentów. Część treningowa obejmuje 1600, walidacyjna 400 rekordów. Nie znaleziono identycznej pary producent + numer katalogowy po obu stronach podziału, ale brak takich metadanych lub różne nazwy nie wykluczają wspólnej rodziny produktu.

Najbliższy sąsiad z treningu dla rekordu walidacyjnego ma odległość euklidesową 7,14×10⁻⁷ na zapisanych, ważonych wektorach 684D; 5. percentyl tych odległości wynosi 1,06×10⁻⁵, mediana 0,0361. Unikalność skrótów cech nie oznacza zatem braku prawie identycznych rozsyłów między treningiem i walidacją. Te odległości nie są progami zamienności. Przed traktowaniem obecnego błędu rekonstrukcji i recall jako miar generalizacji trzeba zdefiniować rodziny bliskich rozsyłów, obejrzeć przykłady graniczne i zbudować podział grupowy. Audyt nie porównuje jeszcze próbki z pełnym katalogiem, więc reprezentatywność całej bazy pozostaje niepotwierdzona.

## Robocza definicja rodziny bliskich rozsyłów i podział grupowy

Od wersji `pca32-v5` rodzina do podziału danych to spójna składowa grafu, w którym łączymy dwa rekordy, gdy odległość euklidesowa ich zapisanych, ważonych wektorów 684D wynosi najwyżej `1e-4` **lub** gdy mają ten sam niepusty zestaw producent + numer katalogowy (po usunięciu białych znaków na brzegach i ujednoliceniu wielkości liter). Połączenie jest przechodnie. Próg wybrano jako konserwatywną granicę grupowania prawie identycznych kształtów w tej próbce: najbliższego sąsiada poniżej `1e-4` miało 225/2000 rekordów, a poniżej `1e-3` 251/2000. Nie jest to definicja zamienności ani zweryfikowany próg podobieństwa fotometrycznego; pary przy granicy wymagają oględzin. Metadane katalogowe mogą być niepełne, więc definicja nie wykrywa wszystkich rodzin produktów.

Na niezmienionej próbce 2000 skrótów utworzono 1857 grup. `GroupShuffleSplit`, ziarno 42, przydzielił całe grupy: 1612 rekordów do treningu i 388 do walidacji. Artefakt zapisano jako `experiments/runs/pca32-v5`. Najmniejsza odległość między walidacją a treningiem wynosi 0,00010043; żadna para między częściami nie spełnia przyjętego warunku połączenia. Nie stwierdzono powtórzenia tej samej pary producent + numer katalogowy po obu stronach. Walidacyjny błąd rekonstrukcji PCA-32 to 0,00136317.

Nowy benchmark na 20 zapytaniach walidacyjnych daje odzyskanie dokładnego top-10 RMSE w puli PCA: M=25: 0,560; M=50: 0,615; M=100: 0,675; M=200: 0,725. Zapytania walidacyjne zmieniły się względem `v4`, dlatego różnica wyników nie mierzy wyłącznie skutku usunięcia przecieku. KMeans wybrał k=2, Silhouette Score 0,3571; HDBSCAN: 2 klastry, 16,5% szumu. Stabilność HDBSCAN na jednej z pięciu podpróbek była niska (ARI 0,157, udział szumu 41,9%); pozostałe cztery ARI wyniosły 0,956–0,962. Interpretacja klastrów wymaga zatem szczególnej ostrożności. Wyniki szczegółowe są w ignorowanym katalogu `experiments/runs/pca32-v5/`.

## Korekta precyzji dokładnej miary dla niemal identycznych plików

Dla wzorca ID 1 i kandydata ID 7831 wcześniejsza postać obliczenia `sqrt(||a||² + ||b||² - 2a·b)` na `float32` zwracała RMSE 0 i cosinus >1 przez utratę precyzji. Bezpośrednie odejmowanie wektorów po dopuszczonym obrocie daje RMSE 0,0000089909; cosinus jest ograniczony do przedziału [-1, 1]. Dla małych odległości (`<0,001` według szybkiej postaci) algorytm przelicza reszty bezpośrednio. W tabeli aplikacji RMSE jest wyświetlany z ośmioma miejscami po przecinku i obok identyfikatora pokazuje nazwę pliku. Ponowny benchmark na `pca32-v5` zachował recall dla M=25/50/100/200: 0,560/0,615/0,675/0,725; zmierzone czasy nie są porównywalne z poprzednim uruchomieniem, ponieważ zmieniła się implementacja dokładnego obliczenia.

## Testy regresyjne wyników ML

Dodano niezależny numeryczny punkt odniesienia dla RMSE po obrotach C, kontrolę zakresu cosinusa, transytywności grup bliskich rozsyłów, izolacji zbioru walidacyjnego od dopasowania PCA, kompletności wyników po wykluczeniu samego wzorca, dokładnego Recall@K na prostej geometrii oraz kierunku wyników Isolation Forest i LOF na kontrolowanej obserwacji odstającej. Testy ujawniły dwa błędy: obliczanie RMSE z iloczynu skalarnego w `float32` zniekształcało także niezerowe odległości około 0,03, a wzorzec zużywał jedno miejsce w puli kandydatów. Obliczenia iloczynów skalarnych używają teraz `float64`, a zapytanie pobiera dodatkowego sąsiada, gdy wzorzec jest w indeksie. Są to testy poprawności obliczeń i kontraktów na danych syntetycznych; nie zastępują eksperckiej oceny trafności zamienników na rzeczywistych plikach. Ponowny benchmark `pca32-v5` zachował recall M=25/50/100/200: 0,560/0,615/0,675/0,725.

## Porównanie próbki z zakwalifikowanym katalogiem

Rozszerzony audyt `photolab.ml_sample_audit` odczytał 1 486 853 rekordy plików z bieżącą wersją cechy i statusem `valid` albo `valid with limitations` (stan lokalnej bazy z 6 grudnia 2026 r.). Wśród tych rekordów jest 1 314 990 IES (88,44%) i 171 863 LDT (11,56%); status `valid with limitations` ma 306 414 (20,61%). W próbce 2000 unikalnych skrótów rozsyłu IES stanowią 90,10%, LDT 9,90%, a status `valid with limitations` 22,05%. Różnica udziału LDT wynosi -1,66 punktu procentowego, a udziału ograniczonej jakości +1,44 punktu procentowego względem wszystkich zakwalifikowanych plików.

To kontrola składu według **plików**, nie dowód reprezentatywności kształtów: próbka liczy jednego reprezentanta na wybrany skrót cechy i wyklucza ręcznie oceniane rozsyły, natomiast katalog obejmuje także powtórzenia. Porównanie nie obejmuje jeszcze rodzin produktów, rozkładu producentów ani przestrzeni deskryptorów fotometrycznych. Szczegóły zapisano lokalnie w `experiments/runs/pca32-v5/population_audit.json`; dane katalogowe nie są dodawane do Git.
