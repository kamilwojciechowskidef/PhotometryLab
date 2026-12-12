# Zamrożenie PhotometryLab — v1.0.0-thesis

**Stan:** odbiór techniczny i użytkowy zakończony; wersja zamrożona 12 grudnia 2026 r.
**Gałąź:** `integration/ml-audit-20261208` (bez scalania do `main`).
**Zakres:** aplikacja lokalna badawcza; modele z zapisanych artefaktów; brak zmian PostgreSQL i zamrożonej puli wyszukiwania 2 000.

## Zawartość

- Klasyczne porównanie fotometrii pozostaje dostępne.
- Fourier-PCA-32 generuje pulę kandydatów, po czym dokładny ranking porównuje rzeczywiste rozsyły i dopuszczone obroty C.
- MiniBatchKMeans/Fourier-PCA-32 pokazuje identyfikator klastra, rzut embeddingów i zweryfikowane rzeczywiste reprezentanty.
- Isolation Forest/Fourier-PCA-32 pokazuje wynik nietypowości; wynik nie jest werdyktem jakości ani błędu.
- Zapisane manifesty kontrolują SHA-256, wersje cech i biblioteki. PCA grupowania i PCA detektora są odrębne.
- CLI i aplikacja wywołują tę samą ścieżkę inferencji; ładowanie modeli nie wykonuje treningu.
- Wykresy reprezentanta normalizują cztery przekroje C wspólnym maksimum dla danego rozsyłu. Bieżące cechy reprezentantów są sprawdzane przed prezentacją.
- Historyczne PCA jest dostępne wyłącznie w zwijanym archiwum eksperymentalnym.

## Odbiór końcowy

1. Pełna regresja: 362 testy zaliczone; osobne testy obejmują awarię brakującego modelu/indeksu i niedostępnego katalogu.
2. Manifesty modeli, pełny indeks oraz 635-elementowa lokalna kopia zapasowa zweryfikowane SHA-256.
3. Rzeczywisty odczytowy smoke UI i oba wyszukiwania wykonane na bieżącej bazie; Fourier-PCA użył zamrożonej puli 2 000.
4. Końcowe materiały i mapę do rozdziałów 3–8 sprawdzono; eksploracja, testy, walidacja i wydajność są opisane oddzielnie.
5. Zatwierdzony stan oznacza tag `v1.0.0-thesis` na końcowym commicie gałęzi integracyjnej; bez merge do `main`.

## Znane ograniczenia zamrożonej wersji

- Indeks opisuje migawkę 441 413 deduplikowanych kształtów. Wyszukiwanie kontroluje wybrane rekordy, nie całą bazę przy każdym żądaniu.
- Grupy i wyniki IF są eksploracyjne; progu syntetycznego nie używa się jako kryterium błędu.
- Ekspercka ocena obejmuje 500 par jednej oceniającej, a żadne zapytanie nie ma pełnego ocenionego top-10.
- Autoenkoder nie został zintegrowany, ponieważ nie wykazał mierzalnej przewagi.
- Nie jest to certyfikowane oprogramowanie do projektowania oświetlenia ani automatycznego zatwierdzania zamienników.

SHA-256 plików, modeli i raportów znajduje się w [ml_final_artifact_manifest.json](ml_final_artifact_manifest.json). Wersję commitową kandydata podaje historia Git po końcowym commitcie.
