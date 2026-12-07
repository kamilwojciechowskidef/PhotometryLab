# Ocena rankingów na drugiej próbce par

**Status po zgłoszeniu błędnych danych:** wyniki wymagają ponownej weryfikacji po ustaleniu zakresu błędu w bazie. Migawka sporządzona później zabezpiecza bieżący stan, ale nie potwierdza historycznej zawartości fotometrii użytej przy ocenianiu.

**Audyt niezależności prób:** na aktualnie zapisanych wektorach wykryto trzy pary niemal identycznych kształtów po obrocie między pilotażem a holdout. Ogranicza to niezależność porównania; szczegóły i identyfikatory podaje `ML_EXPERIMENTS.md`. Ocen i par nie zmieniono.

**Uwaga po audycie obrotu C (6 grudnia 2026):** Wcześniejszy dobór puli treningowej PCA wykluczał dokładne skróty z próby testowej, lecz nie gwarantował wykluczenia rozsyłów niemal identycznych po obrocie. Zamrożonych par i ocen nie zmieniono. Liczby poniżej pozostają historycznym wynikiem pilota, a interpretacja generalizacji PCA wymaga ponownego audytu izolacji względem rodzin obrotowych.

Stan: 6 grudnia 2026. Oceny wykonała jedna osoba. Wynik dotyczy wyłącznie rankingu wśród ośmiu ocenionych kandydatów na każde z 16 zapytań.

## Dane i odtwarzalność

- 128/128 par ocenionych; oceny 0: 42, 1: 19, 2: 24, 3: 43. Brak uwag tekstowych.
- Przy roboczym progu ocena ≥2 jako „podobne” jest 67 par. Trzy zapytania nie mają żadnego kandydata z oceną ≥2 w swojej ośmioelementowej puli.
- SHA-256: zapytania `deea7439e295bc8d482f7cae008ceedde85db6f4ed654e093e90364f7005fc49`; pary `4e41b274e41592655ebda4179c9629117970bbd2dddd8439dedf1ad2bf14ffef`; zamrożone oceny `d3db4946a26bb3eb0a314cfbd8064db4b7c63854fafe728e84c742201da80934`.
- Zamrożona kopia ocen: `benchmark/ml_holdout_ratings_frozen.csv`. Wyniki per zapytanie i parametry: `benchmark/ml_holdout_evaluation.json` (SHA-256 `5ad0f13ecb6c2cda317a094d81e32fc43ff956667d0799486472b5d858d979cc`). Pliki w `benchmark/` są prywatne i ignorowane przez Git.
- Odtworzenie: `python -m photolab.ml_evaluate` z bieżącą wersją cech `shape-v2-c36-g19-maxnorm-weighted-canonical-centered-lsh96`.

## Metody

RMSE i cosinus wykorzystują zapisane 684-wymiarowe ważone wektory z dopasowaniem obrotu C co 10°. PCA ma 16 składowych, `random_state=42` i została dopasowana bez etykiet na oddzielnej deterministycznej puli 1445 wektorów, bez skrótów kształtu z próby testowej. Składowe wyjaśniają łącznie około 96,1% wariancji puli uczącej. Ranking PCA używa odległości euklidesowej w przestrzeni składowych. Parametrów nie dobierano według ocen tej próbki.

Precision@k oznacza średni udział kandydatów z oceną ≥2 w pierwszych k pozycjach każdego z 16 rankingów. nDCG@k wykorzystuje stopniowaną ocenę 0–3 i zysk `2^ocena − 1`. Średnie są liczone po zapytaniach; nie opisują trafności przeszukania całego katalogu.

| Metoda | Precision@1 | Precision@3 | Precision@5 | nDCG@3 | nDCG@5 |
|---|---:|---:|---:|---:|---:|
| Ważone RMSE | 0,8125 | 0,7500 | 0,6750 | 0,8533 | 0,8783 |
| Ważony cosinus | 0,8125 | 0,7292 | 0,6625 | 0,8454 | 0,8505 |
| PCA-16 | 0,8125 | 0,6875 | 0,6625 | 0,7971 | 0,8501 |

## Interpretacja i ograniczenie doboru

Maksimum Precision@1, @3 i @5 przy faktycznej liczbie ocen dodatnich w tych pulach wynosi odpowiednio 0,8125, 0,7500 i 0,6750. RMSE osiągnął każde z tych maksimów. Jest to **wynik w tej konkretnej puli**, a nie dowód przewagi w bazie 1,5 mln plików: część kandydatów została wybrana przez RMSE, część przez cosinus i LSH, a tylko dwie pozycje na zapytanie są kontrolami pseudolosowymi. Dobór daje metodom współtworzącym pulę przewagę i może ukryć istotne błędy wyszukiwania. Trzy zapytania bez żadnego podobnego kandydata dodatkowo obniżają maksymalną osiągalną Precision@k.

Próbka jest wartościowa do analizy zgodności ocen i wykrywania trudnych par, lecz nie wystarcza do końcowego twierdzenia, że ML poprawia lub pogarsza wyszukiwanie w całym katalogu. Następny eksperyment powinien ocenić wyniki metod na zamrożonych zapytaniach z pełnego katalogu, z niezależnym protokołem wyboru kandydatów do oceny i jawnie policzonym kosztem anotacji. Porównanie PCA-16 jest tylko pierwszym punktem odniesienia ML, nie optymalizowanym modelem.
