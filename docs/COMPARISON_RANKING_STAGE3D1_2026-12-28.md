# Comparison and ranking — etap 3D.1

28 grudnia 2026; baseline `2d027b9`, gałąź `perf/final-optimization`.

Renderer zachowuje jeden fragment i istniejącą referencję, a widok rozdziela
na **4.1 Local comparison** oraz **4.2 Catalogue similarity search**.
Pierwsza część zawiera lokalny ranking, wybór kandydata, metryki i wszystkie
dotychczasowe wykresy porównania; druga — metodę, kontrolki indeksu, jawne
wyszukiwanie, jego status, wyniki i eksport. Angielskie opisy wyjaśniają zakres
obu funkcji i dwa etapy wyszukiwania: candidate selection, następnie exact ranking.

Lokalne porównanie wymaga dwóch prawidłowych opraw; katalog jednej referencji.
`Align C rotation` nadal steruje lokalnym rankingiem i LSH. Fourier zachowuje
włączoną rotację i istniejącą pulę 2000 kandydatów. Liczebność zapisanej próbki
Fourier pochodzi ze zwróconego manifestu; liczba przeanalizowanych kandydatów
z wyniku wyszukiwania. LSH nie zwraca liczebności indeksu — UI informuje o braku
tej liczby, bez dodatkowego SQL ani odczytu indeksu.

Nowy sesyjny `indexed_catalogue_status` opisuje: not searched, results available,
outdated results, no matches i unavailable index/error. Dotychczasowy klucz
ważności wyników oraz mechanizmy rewizji i cache pozostają zachowane.
Po unieważnieniu wyniki i ich eksport są ukrywane; status wymaga ponownego
jawnego wyszukania. Błąd pozostaje widoczny do ponowienia albo zmiany kontekstu.
Wynik bez potwierdzonej rewizji jest dostępny w przebiegu, który go obliczył,
a przy kolejnym renderowaniu ma stan outdated. Błąd konfiguracji katalogu
nie blokuje lokalnego porównania.

Eksporty: **Download local comparison CSV** i **Download catalogue search CSV**.
Nazwy plików, kolumny, kolejność, separator, kodowanie i wartości CSV bez zmian.
Nie zmieniano metod, parametrów naukowych, modeli, indeksów, SQL, artefaktów,
zabezpieczeń ani sekcji 3A–3C. Zmiany aplikacji ograniczono do
`app.py::_render_ranking_tab`.

## Weryfikacja implementacyjna

- Testy wyjściowe: **41 passed**.
- Testy zakresu: **59 passed**. AppTest dla 1/2/4 opraw; zgodność surowych
  cosine/RMSE/rotacji i kolejności, CSV bajt po bajcie, brak wyszukiwania
  przed kliknięciem, nieaktualność po zmianie referencji, rotacji, rewizji,
  metody, ścieżki lub podpisu artefaktów, no matches, error/retry, brak rewizji,
  brak konfiguracji demo i izolacja dwóch sesji. Zmiany dystansu, przekroju
  oraz skali mapy nie uruchamiają ponownie rankingu.
- `docker build -t photometrylab:stage3d1 .`: PASS.
- Pełny pytest po zmianach: **538 passed, 8 skipped**, 27,71 s.
- Krótki AppTest w Docker bez sieci: renderer i jego bezpośrednie helpery
  stanu wyodrębnione z baseline/aktualnej wersji; 1/2/4 oprawy i obie metody.
  Identyczne wyniki, kolejność, surowe metryki, rotacje, CSV i argumenty wywołań
  wyszukiwania; cache zachowany. Obliczenia podobieństwa rzeczywiste, dane
  syntetyczne, wybór kandydatów katalogu kontrolowany przez fixture.
  Nie jest to pomiar na rzeczywistym indeksie ani odbiór przeglądarkowy.

Prywatne dowody: `deploy/private/stage3d_smoke.py`,
`stage3d-smoke-payload.py`, `stage3d-smoke.stdout` i `stage3d-smoke.stderr`.
Kontener smoke używa `--rm`; nie uruchamiano usług ani nie publikowano portów.
Pełna macierz przeglądarkowa i odbiór rzeczywistego katalogu pozostają do
**3D.2**. Funnel pozostaje wyłączony. Bez merge do `main`.
