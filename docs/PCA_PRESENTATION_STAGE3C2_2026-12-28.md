# Prezentacja PCA — etap 3C.2

Punkt odniesienia: `18051a2`, gałąź `perf/final-optimization`, 28 grudnia 2026.

Adapter `pca_figure` przyjmuje rzeczywistą tabelę ML i osobne, unikalne ID
punktów w kolejności wierszy. Usunięto parametr `labels`. Nazwy plików,
score i indeks DataFrame mogą się powtarzać; nie służą do identyfikacji.
Panel nadaje wierszom ID `input-N`, ważne w obrębie danej projekcji, a nie
trwałe ID katalogowe. ID trafia do Plotly `ids` i pierwszej kolumny
`customdata`; następne pola to nazwa, score i jakość.

Kolory są przypisane na stałe do ID klastrów 0–7; legenda jest uporządkowana
według ID i pokazuje tylko obecne klastry. Hover zawiera identyfikator punktu,
nazwę, klaster, PC1/PC2, anomaly score i niezależną jakość danych. Poprawiono
tytuł, opisy osi, marginesy i siatkę. Przezroczyste tła i dziedziczony kolor
tekstu pozwalają korzystać z motywu Streamlit; wizualny odbiór jasnego/ciemnego
motywu pozostaje do 3C.3.

Istniejąca projekcja zawiera wyłącznie analizowane oprawy, bez tła.
Nie dodano danych ani osobnych warstw powielających punkty. Opcjonalne
`selected_ids` wyróżniają rombem, rozmiarem i przezroczystością wybrane punkty
wyłącznie przy obecności także punktów niewybranych. Panel nie włącza takiego
wyróżnienia. Podpis wyjaśnia utratę informacji w projekcji dwóch z 32 składowych
i brak podstaw do wnioskowania o równoważności opraw na podstawie bliskości.

Adapter działa w istniejącym `_ml_figure_cache`; prefiks `pca-3c2` odświeża
samą figurę po aktualizacji kodu, bez unieważniania predykcji i CSV.
Nie dodano kluczy zależnych od motywu ani odczytów i inferencji. Dane tabeli i CSV nie są
modyfikowane. Prezentacja score z 3C.1, reprezentanci, modele, algorytmy,
artefakty, baza i zabezpieczenia bez zmian. Funnel pozostaje wyłączony.

## Weryfikacja lokalna

- Testy wyjściowe ML: **28 passed**.
- Testy adaptera, ML UI, AppTest i smoke skryptu aplikacji: **57 passed**, 10,89 s.
  Zgodność wszystkich współrzędnych, liczby punktów, przypisań i CSV;
  osiem kolorów, zmiana kolejności i podzbiory, pusta projekcja, powtarzające
  się nazwy/score/indeksy, selekcja po ID i brak IO w adapterze.
- AppTest: jedna budowa PCA i jedna inferencja mimo ponownego renderowania;
  brak kolejnych odczytów fotometrii przy stabilnej rewizji katalogu.
  Fixture otrzymał stabilny token rewizji, aby testować istniejący cache
  bez połączenia z bazą. Bez tokenu dotychczasowy mechanizm celowo odczytuje
  katalog ponownie; zachowania tego nie zmieniano.
- `docker build -t photometrylab:stage3c2 .`: PASS.
- `scripts/smoke_ml_presentation.py` w Docker: PASS z rzeczywistym modelem,
  syntetycznym IES, porównaniem tablic predykcji, PC1/PC2, koloru i CSV bajt
  po bajcie oraz ponownym renderowaniem z cache. Skrypt i model skopiowano
  do tymczasowego kontenera; brak sieci i połączenia z bazą. Kontener usunięto.

Pełny odbiór przeglądarkowy, pomiary na rzeczywistych sesjach i pełna regresja
pozostają do 3C.3. Smoke nie zastępuje testu produkcyjnego entrypointu.
