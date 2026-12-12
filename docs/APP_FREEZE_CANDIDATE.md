# Kandydat zamrożenia PhotometryLab

**Stan:** kandydat do odbioru końcowego, 12 grudnia 2026 r.  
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

## Odbiór wymagany przed wydaniem

1. Uruchomić regresję całego repozytorium i testy integracyjne opisane w `AGENTS.md`.
2. Sprawdzić model i indeks za pomocą instrukcji [ML_DEPLOYMENT.md](ML_DEPLOYMENT.md) oraz zweryfikować lokalną kopię manifestem SHA-256.
3. Przejrzeć `ML_FINAL_RESULTS.md` i podpisy tabel/wykresów. Nie zamieniać wyniku eksploracyjnego lub syntetycznego w twierdzenie o jakości całej populacji.
4. Wykonać ręczny smoke test UI na bieżącym katalogu w trybie read-only; porównać cechy reprezentantów z manifestem eksportu.
5. Jeżeli powyższe kontrole przejdą, zapisać końcowy commit na gałęzi integracyjnej. Zmiany po 24 grudnia ograniczyć do poprawek blokujących.

## Znane ograniczenia kandydata

- Indeks opisuje migawkę 441 413 deduplikowanych kształtów. Wyszukiwanie kontroluje wybrane rekordy, nie całą bazę przy każdym żądaniu.
- Grupy i wyniki IF są eksploracyjne; progu syntetycznego nie używa się jako kryterium błędu.
- Ekspercka ocena obejmuje 500 par jednej oceniającej, a żadne zapytanie nie ma pełnego ocenionego top-10.
- Autoenkoder nie został zintegrowany, ponieważ nie wykazał mierzalnej przewagi.
- Nie jest to certyfikowane oprogramowanie do projektowania oświetlenia ani automatycznego zatwierdzania zamienników.

SHA-256 plików, modeli i raportów znajduje się w [ml_final_artifact_manifest.json](ml_final_artifact_manifest.json). Wersję commitową kandydata podaje historia Git po końcowym commitcie.
